from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.models import (
    PYQQuestion,
    QuestionAnswer,
    QuestionOption,
    QuestionPaper,
    QuestionSource,
    QuestionTopic,
    User,
)
from app.providers.factory import get_embedding_provider
from app.services.book_ingestion import save_uploaded_pdf
from app.services.pdf_extractor import compute_sha256, extract_pdf_pages
from app.services.pyq_parser import ParsedPYQ, parse_pyq_pages

logger = get_logger(__name__)


def _build_pyq_embedding_text(q: ParsedPYQ, exam_name: str, exam_year: int) -> str:
    opts = " ".join(f"({o.label}) {o.text}" for o in q.options)
    return (
        f"Subject: {q.subject}. Topic: {q.topic}. "
        f"Exam: {exam_name} {exam_year}. "
        f"Question: {q.question_text} {opts}"
    ).strip()


def process_question_paper(db: Session, paper: QuestionPaper) -> QuestionPaper:
    """
    Execute full PYQ PDF ingestion:
    Extract -> Parse individual questions -> Categorize -> Deduplicate -> Embed -> Store.
    Never treats the whole paper as one chunk and never fabricates missing options/answers.
    """
    paper.status = "processing"
    paper.error_message = None
    db.commit()

    try:
        pdf_path = Path(paper.storage_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"Stored PYQ PDF missing at {pdf_path}")

        pages = extract_pdf_pages(pdf_path)
        if not pages:
            raise ValueError("PYQ PDF contains 0 pages.")

        parsed_list = parse_pyq_pages(pages)
        if not parsed_list:
            raise ValueError(
                "No structured questions could be extracted from this PDF. "
                "Ensure questions are numbered (e.g. '1. ...') and text is selectable."
            )

        # Clear existing records for THIS paper (supports clean reprocessing)
        db.query(PYQQuestion).filter(PYQQuestion.question_paper_id == paper.id).delete()
        db.flush()

        # Deduplicate against other papers of the same exam/stage/year AND within the same paper
        existing_hashes = {
            row[0]
            for row in db.query(PYQQuestion.content_hash)
            .filter(
                PYQQuestion.exam_name == paper.exam_name,
                PYQQuestion.exam_stage == paper.exam_stage,
                PYQQuestion.exam_year == paper.exam_year,
            )
            .all()
        }

        unique_parsed: list[ParsedPYQ] = []
        seen_in_batch: set[str] = set()
        skipped_duplicates = 0
        for item in parsed_list:
            if item.content_hash in existing_hashes or item.content_hash in seen_in_batch:
                skipped_duplicates += 1
                continue
            seen_in_batch.add(item.content_hash)
            unique_parsed.append(item)

        embeddings: list[list[float]] = []
        if unique_parsed:
            embedding_provider = get_embedding_provider()
            embed_inputs = [
                _build_pyq_embedding_text(item, paper.exam_name, paper.exam_year)
                for item in unique_parsed
            ]
            embeddings = embedding_provider.embed_texts(embed_inputs, task_type="RETRIEVAL_DOCUMENT")

        verified_count = 0
        flagged_count = 0

        for parsed, vector in zip(unique_parsed, embeddings):
            pyq = PYQQuestion(
                question_paper_id=paper.id,
                exam_name=paper.exam_name,
                exam_stage=paper.exam_stage,
                exam_year=paper.exam_year,
                question_number=parsed.question_number,
                question_text=parsed.question_text,
                content_hash=parsed.content_hash,
                verification_status=parsed.verification_status,
                review_notes=parsed.review_notes,
                is_authentic_pyq=True,
                embedding=vector,
            )
            db.add(pyq)
            db.flush()

            for opt in parsed.options:
                db.add(
                    QuestionOption(
                        question_id=pyq.id,
                        option_label=opt.label,
                        option_text=opt.text,
                        option_order=opt.order,
                    )
                )

            db.add(
                QuestionAnswer(
                    question_id=pyq.id,
                    correct_option=parsed.correct_option,
                    explanation=parsed.explanation,
                    answer_source="Extracted from uploaded paper" if parsed.correct_option else None,
                    is_verified=(parsed.verification_status == "verified"),
                    has_conflict=parsed.has_conflict,
                    conflict_details=parsed.conflict_details,
                )
            )

            db.add(
                QuestionTopic(
                    question_id=pyq.id,
                    subject=parsed.subject,
                    topic=parsed.topic,
                    subtopic=parsed.subtopic,
                    confidence=parsed.topic_confidence,
                    is_admin_verified=False,
                )
            )

            db.add(
                QuestionSource(
                    question_id=pyq.id,
                    question_paper_id=paper.id,
                    source_document_name=paper.title,
                    original_page_number=parsed.original_page_number,
                    question_number=parsed.question_number,
                )
            )

            if parsed.verification_status == "verified":
                verified_count += 1
            elif parsed.verification_status in ("needs_review", "conflict"):
                flagged_count += 1

        paper.page_count = len(pages)
        paper.total_questions = len(unique_parsed)
        paper.verified_questions = verified_count
        paper.flagged_questions = flagged_count
        paper.status = "indexed"
        paper.error_message = (
            f"Skipped {skipped_duplicates} duplicate question(s) already in database."
            if skipped_duplicates > 0
            else None
        )
        paper.indexed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(paper)
        logger.info(
            "Indexed PYQ paper=%s (%d questions, %d verified, %d flagged, %d duplicates skipped)",
            paper.id,
            paper.total_questions,
            verified_count,
            flagged_count,
            skipped_duplicates,
        )
        return paper

    except Exception as exc:
        logger.exception("PYQ ingestion failed for paper=%s", paper.id)
        db.rollback()
        failed_paper = db.query(QuestionPaper).filter(QuestionPaper.id == paper.id).first()
        if failed_paper:
            failed_paper.status = "failed"
            failed_paper.error_message = str(exc)[:1000]
            db.commit()
            db.refresh(failed_paper)
            return failed_paper
        raise


def ingest_pyq_pdf(
    db: Session,
    *,
    file_bytes: bytes,
    original_filename: str,
    title: str,
    exam_name: str,
    exam_stage: str,
    exam_year: int,
    uploaded_by: User,
) -> QuestionPaper:
    safe_name, saved_path = save_uploaded_pdf(file_bytes, original_filename, subdir="pyqs")
    paper = QuestionPaper(
        title=title.strip(),
        exam_name=exam_name.strip(),
        exam_stage=exam_stage.strip(),
        exam_year=exam_year,
        file_name=safe_name,
        storage_path=str(saved_path),
        file_size_bytes=len(file_bytes),
        file_hash=compute_sha256(file_bytes),
        status="pending",
        uploaded_by=uploaded_by.id,
    )
    db.add(paper)
    db.commit()
    db.refresh(paper)
    return process_question_paper(db, paper)


def delete_question_paper_and_file(db: Session, paper: QuestionPaper) -> None:
    path = Path(paper.storage_path) if paper.storage_path else None
    db.delete(paper)
    db.commit()
    if path and path.exists():
        try:
            path.unlink()
        except OSError:
            logger.warning("Could not delete stored PYQ PDF: %s", path)


def recompute_paper_counts(db: Session, paper_id) -> None:
    paper = db.query(QuestionPaper).filter(QuestionPaper.id == paper_id).first()
    if not paper:
        return
    questions = db.query(PYQQuestion).filter(PYQQuestion.question_paper_id == paper_id).all()
    paper.total_questions = len(questions)
    paper.verified_questions = sum(1 for q in questions if q.verification_status == "verified")
    paper.flagged_questions = sum(
        1 for q in questions if q.verification_status in ("needs_review", "conflict")
    )
    db.commit()
