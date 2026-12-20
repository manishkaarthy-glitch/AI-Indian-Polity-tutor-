from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.security import require_admin
from app.db.models import ChatMessage, ChatSession, MessageFeedback, User
from app.db.session import get_db

router = APIRouter(prefix="/admin/observability", tags=["Admin Observability"])


class ObservabilitySummaryOut(BaseModel):
    total_queries: int
    total_responses: int
    thumbs_up_count: int
    thumbs_down_count: int
    satisfaction_rate: float
    mistake_reports_count: int


class ObservabilityLogItemOut(BaseModel):
    message_id: UUID
    session_id: UUID
    client_id: str
    user_query: Optional[str] = None
    assistant_response: str
    is_grounded: bool = True
    source_count: int = 0
    retrieval_scores: list[dict] = []
    rating: Optional[str] = None
    comment: Optional[str] = None
    feedback_updated_at: Optional[datetime] = None
    created_at: datetime


class ObservabilityLogsResponse(BaseModel):
    total: int
    items: list[ObservabilityLogItemOut]


@router.get("/summary", response_model=ObservabilitySummaryOut)
def get_observability_summary(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    total_queries = db.query(func.count(ChatMessage.id)).filter(ChatMessage.role == "user").scalar() or 0
    total_responses = db.query(func.count(ChatMessage.id)).filter(ChatMessage.role == "assistant").scalar() or 0
    thumbs_up = db.query(func.count(MessageFeedback.id)).filter(MessageFeedback.rating == "up").scalar() or 0
    thumbs_down = db.query(func.count(MessageFeedback.id)).filter(MessageFeedback.rating == "down").scalar() or 0
    mistake_reports = (
        db.query(func.count(MessageFeedback.id))
        .filter(MessageFeedback.comment.isnot(None), MessageFeedback.comment != "")
        .scalar()
        or 0
    )

    total_rated = thumbs_up + thumbs_down
    satisfaction_rate = round((thumbs_up / total_rated) * 100.0, 1) if total_rated > 0 else 0.0

    return ObservabilitySummaryOut(
        total_queries=total_queries,
        total_responses=total_responses,
        thumbs_up_count=thumbs_up,
        thumbs_down_count=thumbs_down,
        satisfaction_rate=satisfaction_rate,
        mistake_reports_count=mistake_reports,
    )


@router.get("/logs", response_model=ObservabilityLogsResponse)
def get_observability_logs(
    rating_filter: Literal["all", "up", "down", "with_comments"] = Query(default="all"),
    search: Optional[str] = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    query = (
        db.query(ChatMessage)
        .options(
            joinedload(ChatMessage.session),
            joinedload(ChatMessage.feedback),
            joinedload(ChatMessage.source_references),
        )
        .filter(ChatMessage.role == "assistant")
    )

    if rating_filter == "up":
        query = query.join(MessageFeedback, MessageFeedback.message_id == ChatMessage.id).filter(
            MessageFeedback.rating == "up"
        )
    elif rating_filter == "down":
        query = query.join(MessageFeedback, MessageFeedback.message_id == ChatMessage.id).filter(
            MessageFeedback.rating == "down"
        )
    elif rating_filter == "with_comments":
        query = query.join(MessageFeedback, MessageFeedback.message_id == ChatMessage.id).filter(
            MessageFeedback.comment.isnot(None), MessageFeedback.comment != ""
        )

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.outerjoin(MessageFeedback, MessageFeedback.message_id == ChatMessage.id).filter(
            ChatMessage.content.ilike(term) | MessageFeedback.comment.ilike(term)
        )

    total = query.count()
    assistant_msgs = (
        query.order_by(ChatMessage.created_at.desc()).offset(offset).limit(limit).all()
    )

    items: list[ObservabilityLogItemOut] = []
    for msg in assistant_msgs:
        prev_user_msg = (
            db.query(ChatMessage)
            .filter(
                ChatMessage.session_id == msg.session_id,
                ChatMessage.role == "user",
                ChatMessage.created_at <= msg.created_at,
            )
            .order_by(ChatMessage.created_at.desc())
            .first()
        )
        payload = msg.structured_payload or {}
        retrieval_scores = payload.get("retrieval_scores", [])
        if not isinstance(retrieval_scores, list):
            retrieval_scores = []

        items.append(
            ObservabilityLogItemOut(
                message_id=msg.id,
                session_id=msg.session_id,
                client_id=msg.session.client_id if msg.session else "unknown",
                user_query=prev_user_msg.content if prev_user_msg else None,
                assistant_response=msg.content,
                is_grounded=bool(payload.get("is_grounded", True)),
                source_count=len(msg.source_references or []),
                retrieval_scores=retrieval_scores,
                rating=msg.feedback.rating if msg.feedback else None,
                comment=msg.feedback.comment if msg.feedback else None,
                feedback_updated_at=msg.feedback.updated_at if msg.feedback else None,
                created_at=msg.created_at,
            )
        )

    return ObservabilityLogsResponse(total=total, items=items)
