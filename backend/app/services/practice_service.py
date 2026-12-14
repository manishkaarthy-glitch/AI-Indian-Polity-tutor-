import random
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from app.db.models import (
    PYQQuestion,
    QuestionTopic,
    StudentTestAttempt,
    StudentTestResponse,
)
from app.schemas.chat import PYQOptionOut
from app.schemas.pyq import (
    PracticeFilterOptionsOut,
    PracticeQuestionItemOut,
    StartTestRequest,
    SubmitAnswerResponse,
    TestAttemptOut,
)


def get_practice_filter_options(db: Session) -> PracticeFilterOptionsOut:
    exams = sorted(
        {r[0] for r in db.query(PYQQuestion.exam_name).distinct().all() if r[0]}
    )
    years = sorted(
        {r[0] for r in db.query(PYQQuestion.exam_year).distinct().all() if r[0]},
        reverse=True,
    )
    subjects = sorted(
        {r[0] for r in db.query(QuestionTopic.subject).distinct().all() if r[0]}
    )
    topics = sorted(
        {r[0] for r in db.query(QuestionTopic.topic).distinct().all() if r[0]}
    )
    total = db.query(PYQQuestion).count()
    return PracticeFilterOptionsOut(
        exams=exams,
        years=years,
        subjects=subjects,
        topics=topics,
        total_questions=total,
    )


def _format_answer_display(q: PYQQuestion) -> tuple[Optional[str], str]:
    ans = q.answer
    if ans and ans.has_conflict:
        return None, "Answer conflict — pending admin review"
    if ans and ans.correct_option and ans.is_verified:
        return ans.correct_option, f"Option ({ans.correct_option}) — Verified"
    if ans and ans.correct_option:
        return ans.correct_option, f"Option ({ans.correct_option}) — Unverified"
    return None, "Answer not verified"


def serialize_attempt(attempt: StudentTestAttempt) -> TestAttemptOut:
    items: list[PracticeQuestionItemOut] = []
    for resp in attempt.responses:
        q = resp.question
        reveal = attempt.status == "completed" or resp.selected_option is not None
        correct_opt, ans_display = _format_answer_display(q)
        items.append(
            PracticeQuestionItemOut(
                question_id=q.id,
                question_order=resp.question_order,
                exam_name=q.exam_name,
                exam_stage=q.exam_stage,
                exam_year=q.exam_year,
                question_number=q.question_number,
                question_text=q.question_text,
                options=[
                    PYQOptionOut(
                        option_label=o.option_label,
                        option_text=o.option_text,
                        option_order=o.option_order,
                    )
                    for o in q.options
                ],
                subject=q.topic_info.subject if q.topic_info else "General Studies",
                topic=q.topic_info.topic if q.topic_info else "Uncategorized",
                subtopic=q.topic_info.subtopic if q.topic_info else None,
                is_authentic_pyq=q.is_authentic_pyq,
                verification_status=q.verification_status,
                source_document_name=q.source_info.source_document_name if q.source_info else None,
                original_page_number=q.source_info.original_page_number if q.source_info else None,
                selected_option=resp.selected_option,
                is_correct=resp.is_correct if reveal else None,
                correct_option=correct_opt if reveal else None,
                answer_display=ans_display if reveal else None,
                explanation=(q.answer.explanation if q.answer else None) if reveal else None,
            )
        )

    return TestAttemptOut(
        id=attempt.id,
        client_id=attempt.client_id,
        mode=attempt.mode,
        title=attempt.title,
        filter_criteria=attempt.filter_criteria or {},
        total_questions=attempt.total_questions,
        answered_count=attempt.answered_count,
        correct_count=attempt.correct_count,
        score_percentage=attempt.score_percentage,
        status=attempt.status,
        started_at=attempt.started_at,
        completed_at=attempt.completed_at,
        questions=items,
    )


def create_practice_attempt(db: Session, payload: StartTestRequest) -> TestAttemptOut:
    query = (
        db.query(PYQQuestion)
        .options(
            joinedload(PYQQuestion.options),
            joinedload(PYQQuestion.answer),
            joinedload(PYQQuestion.topic_info),
            joinedload(PYQQuestion.source_info),
        )
    )

    if payload.question_ids:
        query = query.filter(PYQQuestion.id.in_(payload.question_ids))
    else:
        if payload.exam_name:
            query = query.filter(PYQQuestion.exam_name.ilike(payload.exam_name))
        if payload.exam_year:
            query = query.filter(PYQQuestion.exam_year == payload.exam_year)
        if payload.subject or payload.topic:
            query = query.join(QuestionTopic, QuestionTopic.question_id == PYQQuestion.id)
            if payload.subject:
                query = query.filter(QuestionTopic.subject.ilike(payload.subject))
            if payload.topic:
                query = query.filter(QuestionTopic.topic.ilike(f"%{payload.topic}%"))

    questions = query.all()
    if not questions:
        raise ValueError("No authentic previous-year questions matched the selected filters.")

    if payload.randomize and not payload.question_ids:
        random.shuffle(questions)

    limit = 1 if payload.mode == "single_practice" else payload.limit
    selected = questions[:limit]

    title_parts = [
        payload.exam_name or "TNPSC PYQ",
        str(payload.exam_year) if payload.exam_year else None,
        payload.topic or payload.subject,
    ]
    title = " — ".join(p for p in title_parts if p)

    attempt = StudentTestAttempt(
        client_id=payload.client_id,
        mode=payload.mode,
        title=title or "TNPSC PYQ Practice Test",
        filter_criteria={
            "exam_name": payload.exam_name,
            "exam_year": payload.exam_year,
            "subject": payload.subject,
            "topic": payload.topic,
            "randomize": payload.randomize,
        },
        total_questions=len(selected),
        answered_count=0,
        correct_count=0,
        score_percentage=0.0,
        status="in_progress",
    )
    db.add(attempt)
    db.flush()

    for idx, q in enumerate(selected, start=1):
        db.add(
            StudentTestResponse(
                attempt_id=attempt.id,
                question_id=q.id,
                question_order=idx,
            )
        )
    db.commit()

    return get_attempt_detail(db, attempt.id)


def get_attempt_detail(db: Session, attempt_id: UUID) -> TestAttemptOut:
    attempt = (
        db.query(StudentTestAttempt)
        .options(
            joinedload(StudentTestAttempt.responses)
            .joinedload(StudentTestResponse.question)
            .joinedload(PYQQuestion.options),
            joinedload(StudentTestAttempt.responses)
            .joinedload(StudentTestResponse.question)
            .joinedload(PYQQuestion.answer),
            joinedload(StudentTestAttempt.responses)
            .joinedload(StudentTestResponse.question)
            .joinedload(PYQQuestion.topic_info),
            joinedload(StudentTestAttempt.responses)
            .joinedload(StudentTestResponse.question)
            .joinedload(PYQQuestion.source_info),
        )
        .filter(StudentTestAttempt.id == attempt_id)
        .first()
    )
    if not attempt:
        raise ValueError("Practice test attempt not found.")
    return serialize_attempt(attempt)


def submit_attempt_answer(
    db: Session,
    *,
    attempt_id: UUID,
    question_id: UUID,
    selected_option: str,
) -> SubmitAnswerResponse:
    attempt = db.query(StudentTestAttempt).filter(StudentTestAttempt.id == attempt_id).first()
    if not attempt:
        raise ValueError("Practice test attempt not found.")

    response = (
        db.query(StudentTestResponse)
        .options(
            joinedload(StudentTestResponse.question).joinedload(PYQQuestion.answer)
        )
        .filter(
            StudentTestResponse.attempt_id == attempt_id,
            StudentTestResponse.question_id == question_id,
        )
        .first()
    )
    if not response:
        raise ValueError("Question is not part of this test attempt.")

    normalized_choice = selected_option.strip().upper()
    q = response.question
    correct_opt, ans_display = _format_answer_display(q)

    is_correct: Optional[bool] = None
    if correct_opt is not None:
        is_correct = normalized_choice == correct_opt.upper()

    response.selected_option = normalized_choice
    response.is_correct = is_correct
    response.answered_at = datetime.now(timezone.utc)
    db.flush()

    all_responses = (
        db.query(StudentTestResponse)
        .filter(StudentTestResponse.attempt_id == attempt_id)
        .all()
    )
    answered_count = sum(1 for r in all_responses if r.selected_option is not None)
    gradable_count = sum(1 for r in all_responses if r.is_correct is not None)
    correct_count = sum(1 for r in all_responses if r.is_correct is True)
    score_pct = round((correct_count / gradable_count) * 100.0, 2) if gradable_count > 0 else 0.0

    attempt.answered_count = answered_count
    attempt.correct_count = correct_count
    attempt.score_percentage = score_pct
    if attempt.mode == "single_practice" and answered_count >= attempt.total_questions:
        attempt.status = "completed"
        attempt.completed_at = datetime.now(timezone.utc)

    db.commit()

    return SubmitAnswerResponse(
        attempt_id=attempt.id,
        question_id=q.id,
        selected_option=normalized_choice,
        is_correct=is_correct,
        correct_option=correct_opt,
        answer_display=ans_display,
        explanation=q.answer.explanation if q.answer else None,
        answered_count=answered_count,
        correct_count=correct_count,
        score_percentage=score_pct,
    )


def complete_practice_attempt(db: Session, attempt_id: UUID) -> TestAttemptOut:
    attempt = db.query(StudentTestAttempt).filter(StudentTestAttempt.id == attempt_id).first()
    if not attempt:
        raise ValueError("Practice test attempt not found.")
    attempt.status = "completed"
    attempt.completed_at = datetime.now(timezone.utc)
    db.commit()
    return get_attempt_detail(db, attempt_id)
