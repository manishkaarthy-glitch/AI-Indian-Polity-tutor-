from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.models import StudentTestAttempt
from app.db.session import get_db
from app.schemas.pyq import (
    PracticeFilterOptionsOut,
    StartTestRequest,
    SubmitAnswerRequest,
    SubmitAnswerResponse,
    TestAttemptOut,
)
from app.services.practice_service import (
    complete_practice_attempt,
    create_practice_attempt,
    get_attempt_detail,
    get_practice_filter_options,
    submit_attempt_answer,
)

router = APIRouter(prefix="/practice", tags=["Student PYQ Practice Tests"])


@router.get("/filters", response_model=PracticeFilterOptionsOut)
def get_filters(db: Session = Depends(get_db)):
    return get_practice_filter_options(db)


@router.post("/attempts", response_model=TestAttemptOut, status_code=status.HTTP_201_CREATED)
def start_attempt(payload: StartTestRequest, db: Session = Depends(get_db)):
    try:
        return create_practice_attempt(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/attempts", response_model=list[TestAttemptOut])
def list_attempts(
    client_id: str = Query(..., min_length=4, max_length=128),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(StudentTestAttempt)
        .filter(StudentTestAttempt.client_id == client_id)
        .order_by(StudentTestAttempt.started_at.desc())
        .limit(20)
        .all()
    )
    return [get_attempt_detail(db, r.id) for r in rows]


@router.get("/attempts/{attempt_id}", response_model=TestAttemptOut)
def read_attempt(attempt_id: UUID, db: Session = Depends(get_db)):
    try:
        return get_attempt_detail(db, attempt_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/attempts/{attempt_id}/answer", response_model=SubmitAnswerResponse)
def submit_answer(
    attempt_id: UUID,
    payload: SubmitAnswerRequest,
    db: Session = Depends(get_db),
):
    try:
        return submit_attempt_answer(
            db,
            attempt_id=attempt_id,
            question_id=payload.question_id,
            selected_option=payload.selected_option,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/attempts/{attempt_id}/complete", response_model=TestAttemptOut)
def finish_attempt(attempt_id: UUID, db: Session = Depends(get_db)):
    try:
        return complete_practice_attempt(db, attempt_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
