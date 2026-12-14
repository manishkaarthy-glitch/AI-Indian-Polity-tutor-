from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.security import require_admin
from app.db.models import (
    PYQQuestion,
    QuestionAnswer,
    QuestionOption,
    QuestionPaper,
    QuestionTopic,
    User,
)
from app.db.session import get_db
from app.providers.factory import get_embedding_provider
from app.schemas.chat import PYQOptionOut
from app.schemas.pyq import PYQQuestionDetailOut, PYQQuestionUpdateRequest, QuestionPaperOut
from app.services.pyq_ingestion import (
    delete_question_paper_and_file,
    ingest_pyq_pdf,
    process_question_paper,
    recompute_paper_counts,
)
from app.services.pyq_parser import compute_question_hash

router = APIRouter(prefix="/admin/pyqs", tags=["Admin - PYQ Knowledge Base"])
settings = get_settings()


def _serialize_pyq_detail(q: PYQQuestion) -> PYQQuestionDetailOut:
    ans = q.answer
    if ans and ans.has_conflict:
        ans_display = "Answer conflict — review required"
    elif ans and ans.correct_option and ans.is_verified:
        ans_display = f"Option ({ans.correct_option}) — Verified"
    elif ans and ans.correct_option:
        ans_display = f"Option ({ans.correct_option}) — Unverified"
    else:
        ans_display = "Answer not verified"

    return PYQQuestionDetailOut(
        id=q.id,
        question_paper_id=q.question_paper_id,
        exam_name=q.exam_name,
        exam_stage=q.exam_stage,
        exam_year=q.exam_year,
        question_number=q.question_number,
        question_text=q.question_text,
        verification_status=q.verification_status,
        review_notes=q.review_notes,
        is_authentic_pyq=q.is_authentic_pyq,
        options=[
            PYQOptionOut(
                option_label=o.option_label,
                option_text=o.option_text,
                option_order=o.option_order,
            )
            for o in q.options
        ],
        correct_option=ans.correct_option if ans else None,
        answer_display=ans_display,
        explanation=ans.explanation if ans else None,
        answer_source=ans.answer_source if ans else None,
        is_answer_verified=ans.is_verified if ans else False,
        has_conflict=ans.has_conflict if ans else False,
        conflict_details=ans.conflict_details if ans else None,
        subject=q.topic_info.subject if q.topic_info else "General Studies",
        topic=q.topic_info.topic if q.topic_info else "Uncategorized",
        subtopic=q.topic_info.subtopic if q.topic_info else None,
        is_topic_verified=q.topic_info.is_admin_verified if q.topic_info else False,
        source_document_name=q.source_info.source_document_name if q.source_info else None,
        original_page_number=q.source_info.original_page_number if q.source_info else None,
        created_at=q.created_at,
        updated_at=q.updated_at,
    )


@router.get("/papers", response_model=list[QuestionPaperOut])
def list_pyq_papers(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    papers = db.query(QuestionPaper).order_by(QuestionPaper.exam_year.desc(), QuestionPaper.created_at.desc()).all()
    return [QuestionPaperOut.model_validate(p) for p in papers]


@router.post("/papers/upload", response_model=QuestionPaperOut, status_code=status.HTTP_201_CREATED)
@limiter.limit(settings.rate_limit_admin)
async def upload_pyq_paper(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(..., min_length=2, max_length=240),
    exam_name: str = Form(default="TNPSC Group 1", max_length=120),
    exam_stage: str = Form(default="Prelims", max_length=80),
    exam_year: int = Form(..., ge=1990, le=2035),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    filename = file.filename or "pyq_paper.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    content = await file.read()
    try:
        paper = ingest_pyq_pdf(
            db,
            file_bytes=content,
            original_filename=filename,
            title=title,
            exam_name=exam_name,
            exam_stage=exam_stage,
            exam_year=exam_year,
            uploaded_by=admin,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return QuestionPaperOut.model_validate(paper)


@router.post("/papers/{paper_id}/reprocess", response_model=QuestionPaperOut)
def reprocess_pyq_paper(
    paper_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    paper = db.query(QuestionPaper).filter(QuestionPaper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question paper not found.")
    updated = process_question_paper(db, paper)
    return QuestionPaperOut.model_validate(updated)


@router.delete("/papers/{paper_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pyq_paper(
    paper_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    paper = db.query(QuestionPaper).filter(QuestionPaper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question paper not found.")
    delete_question_paper_and_file(db, paper)
    return None


@router.get("/questions", response_model=list[PYQQuestionDetailOut])
def list_pyq_questions(
    paper_id: Optional[UUID] = Query(default=None),
    exam_name: Optional[str] = Query(default=None),
    exam_year: Optional[int] = Query(default=None),
    subject: Optional[str] = Query(default=None),
    topic: Optional[str] = Query(default=None),
    verification_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    query = db.query(PYQQuestion).options(
        joinedload(PYQQuestion.options),
        joinedload(PYQQuestion.answer),
        joinedload(PYQQuestion.topic_info),
        joinedload(PYQQuestion.source_info),
    )

    if paper_id:
        query = query.filter(PYQQuestion.question_paper_id == paper_id)
    if exam_name:
        query = query.filter(PYQQuestion.exam_name.ilike(exam_name))
    if exam_year:
        query = query.filter(PYQQuestion.exam_year == exam_year)
    if verification_status:
        query = query.filter(PYQQuestion.verification_status == verification_status)
    if search:
        query = query.filter(PYQQuestion.question_text.ilike(f"%{search}%"))
    if subject or topic:
        query = query.join(QuestionTopic, QuestionTopic.question_id == PYQQuestion.id)
        if subject:
            query = query.filter(QuestionTopic.subject.ilike(subject))
        if topic:
            query = query.filter(QuestionTopic.topic.ilike(f"%{topic}%"))

    rows = (
        query.order_by(PYQQuestion.exam_year.desc(), PYQQuestion.created_at.desc())
        .limit(limit)
        .all()
    )
    return [_serialize_pyq_detail(q) for q in rows]


@router.patch("/questions/{question_id}", response_model=PYQQuestionDetailOut)
def update_pyq_question(
    question_id: UUID,
    payload: PYQQuestionUpdateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    q = (
        db.query(PYQQuestion)
        .options(
            joinedload(PYQQuestion.options),
            joinedload(PYQQuestion.answer),
            joinedload(PYQQuestion.topic_info),
            joinedload(PYQQuestion.source_info),
        )
        .filter(PYQQuestion.id == question_id)
        .first()
    )
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PYQ question not found.")

    needs_reembed = False

    if payload.question_text is not None:
        q.question_text = payload.question_text.strip()
        q.content_hash = compute_question_hash(q.question_text)
        needs_reembed = True
    if payload.question_number is not None:
        q.question_number = payload.question_number.strip()
    if payload.review_notes is not None:
        q.review_notes = payload.review_notes

    if payload.options is not None:
        db.query(QuestionOption).filter(QuestionOption.question_id == q.id).delete()
        db.flush()
        for idx, opt in enumerate(payload.options):
            db.add(
                QuestionOption(
                    question_id=q.id,
                    option_label=opt.option_label.strip().upper(),
                    option_text=opt.option_text.strip(),
                    option_order=idx,
                )
            )
        needs_reembed = True

    if (
        payload.correct_option is not None
        or payload.explanation is not None
        or payload.answer_source is not None
        or payload.is_answer_verified is not None
    ):
        if q.answer is None:
            q.answer = QuestionAnswer(question_id=q.id)
            db.add(q.answer)
        if payload.correct_option is not None:
            q.answer.correct_option = payload.correct_option.strip().upper() or None
            q.answer.has_conflict = False
            q.answer.conflict_details = None
        if payload.explanation is not None:
            q.answer.explanation = payload.explanation.strip() or None
        if payload.answer_source is not None:
            q.answer.answer_source = payload.answer_source.strip() or None
        if payload.is_answer_verified is not None:
            q.answer.is_verified = payload.is_answer_verified
            if payload.is_answer_verified:
                q.answer.verified_by = admin.id
                q.verification_status = "verified"

    if payload.subject is not None or payload.topic is not None or payload.subtopic is not None:
        if q.topic_info is None:
            q.topic_info = QuestionTopic(question_id=q.id)
            db.add(q.topic_info)
        if payload.subject is not None:
            q.topic_info.subject = payload.subject.strip()
        if payload.topic is not None:
            q.topic_info.topic = payload.topic.strip()
        if payload.subtopic is not None:
            q.topic_info.subtopic = payload.subtopic.strip() or None
        q.topic_info.is_admin_verified = True
        q.topic_info.confidence = 1.0
        needs_reembed = True

    if payload.verification_status is not None:
        q.verification_status = payload.verification_status
        if payload.verification_status == "verified" and q.answer and q.answer.correct_option:
            q.answer.is_verified = True
            q.answer.has_conflict = False
            q.answer.verified_by = admin.id

    q.updated_at = datetime.now(timezone.utc)
    db.flush()

    if needs_reembed:
        try:
            db.refresh(q)
            opts_text = " ".join(f"({o.option_label}) {o.option_text}" for o in q.options)
            embed_text = (
                f"Subject: {q.topic_info.subject if q.topic_info else 'General Studies'}. "
                f"Topic: {q.topic_info.topic if q.topic_info else 'Uncategorized'}. "
                f"Exam: {q.exam_name} {q.exam_year}. Question: {q.question_text} {opts_text}"
            )
            q.embedding = get_embedding_provider().embed_texts([embed_text])[0]
        except Exception:
            # Keep manual admin edits even if embedding provider is momentarily unavailable
            pass

    db.commit()
    recompute_paper_counts(db, q.question_paper_id)

    refreshed = (
        db.query(PYQQuestion)
        .options(
            joinedload(PYQQuestion.options),
            joinedload(PYQQuestion.answer),
            joinedload(PYQQuestion.topic_info),
            joinedload(PYQQuestion.source_info),
        )
        .filter(PYQQuestion.id == question_id)
        .first()
    )
    return _serialize_pyq_detail(refreshed)


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pyq_question(
    question_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    q = db.query(PYQQuestion).filter(PYQQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PYQ question not found.")
    paper_id = q.question_paper_id
    db.delete(q)
    db.commit()
    recompute_paper_counts(db, paper_id)
    return None
