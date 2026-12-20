import json
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.limiter import limiter
from app.db.models import ChatMessage, ChatSession, MessageFeedback, MessageSourceReference, PYQQuestion
from app.db.session import get_db
from app.providers.factory import get_llm_provider
from app.schemas.chat import (
    ChatAskRequest,
    ChatAskResponse,
    ChatMessageOut,
    ChatSessionCreate,
    ChatSessionOut,
    ExternalPYQTopicOut,
    MessageFeedbackOut,
    MessageFeedbackRequest,
    SourceReferenceOut,
)
from app.services.rag_pipeline import (
    INSUFFICIENT_INFO_MESSAGE,
    NO_PYQ_MESSAGE,
    RAGResult,
    prepare_rag_context,
    pyq_to_summary,
    run_rag_query,
)

router = APIRouter(prefix="/chat", tags=["Student Chatbot"])
settings = get_settings()


def _serialize_message(db: Session, msg: ChatMessage) -> ChatMessageOut:
    sources = [SourceReferenceOut.model_validate(ref) for ref in msg.source_references]
    related_pyqs = []
    pyq_ids = msg.related_pyq_ids or []
    if pyq_ids:
        uuid_ids = []
        for raw_id in pyq_ids:
            try:
                uuid_ids.append(UUID(str(raw_id)))
            except ValueError:
                continue
        if uuid_ids:
            rows = (
                db.query(PYQQuestion)
                .options(
                    joinedload(PYQQuestion.options),
                    joinedload(PYQQuestion.answer),
                    joinedload(PYQQuestion.topic_info),
                    joinedload(PYQQuestion.source_info),
                )
                .filter(PYQQuestion.id.in_(uuid_ids))
                .all()
            )
            lookup = {str(r.id): r for r in rows}
            for raw_id in pyq_ids:
                row = lookup.get(str(raw_id))
                if row:
                    related_pyqs.append(pyq_to_summary(row))

    payload = msg.structured_payload or {}
    ext_topics = [
        ExternalPYQTopicOut(**t) for t in payload.get("external_pyq_topics", []) if isinstance(t, dict)
    ]
    return ChatMessageOut(
        id=msg.id,
        session_id=msg.session_id,
        role=msg.role,
        content=msg.content,
        source_references=sources,
        related_pyqs=related_pyqs,
        external_pyq_topics=ext_topics,
        pyq_notice=payload.get("pyq_notice"),
        is_grounded=payload.get("is_grounded", True),
        feedback=MessageFeedbackOut.model_validate(msg.feedback) if msg.feedback else None,
        created_at=msg.created_at,
    )


@router.post("/messages/{message_id}/feedback", response_model=MessageFeedbackOut)
def submit_message_feedback(
    message_id: UUID,
    payload: MessageFeedbackRequest,
    db: Session = Depends(get_db),
):
    msg = db.query(ChatMessage).filter(ChatMessage.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
    if msg.role != "assistant":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Feedback can only be submitted for assistant responses.",
        )

    cleaned_comment = payload.comment.strip() if payload.comment else None
    if cleaned_comment == "":
        cleaned_comment = None

    existing = db.query(MessageFeedback).filter(MessageFeedback.message_id == message_id).first()
    if existing:
        existing.rating = payload.rating
        if payload.comment is not None:
            existing.comment = cleaned_comment
        db.commit()
        db.refresh(existing)
        return MessageFeedbackOut.model_validate(existing)

    fb = MessageFeedback(
        message_id=message_id,
        rating=payload.rating,
        comment=cleaned_comment,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return MessageFeedbackOut.model_validate(fb)


@router.get("/sessions", response_model=list[ChatSessionOut])
def list_sessions(
    client_id: str = Query(..., min_length=4, max_length=128),
    db: Session = Depends(get_db),
):
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.client_id == client_id)
        .order_by(ChatSession.updated_at.desc())
        .limit(50)
        .all()
    )
    return [ChatSessionOut.model_validate(s) for s in sessions]


@router.post("/sessions", response_model=ChatSessionOut, status_code=status.HTTP_201_CREATED)
def create_session(payload: ChatSessionCreate, db: Session = Depends(get_db)):
    session = ChatSession(
        client_id=payload.client_id,
        title=(payload.title or "New Polity Chat").strip()[:160],
        subject_filter=payload.subject_filter,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return ChatSessionOut.model_validate(session)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: UUID,
    client_id: str = Query(..., min_length=4, max_length=128),
    db: Session = Depends(get_db),
):
    session = (
        db.query(ChatSession)
        .filter(ChatSession.id == session_id, ChatSession.client_id == client_id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    db.delete(session)
    db.commit()
    return None


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageOut])
def get_session_messages(
    session_id: UUID,
    client_id: str = Query(..., min_length=4, max_length=128),
    db: Session = Depends(get_db),
):
    session = (
        db.query(ChatSession)
        .filter(ChatSession.id == session_id, ChatSession.client_id == client_id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")

    messages = (
        db.query(ChatMessage)
        .options(joinedload(ChatMessage.source_references))
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return [_serialize_message(db, m) for m in messages]


@router.post("/ask", response_model=ChatAskResponse)
@limiter.limit(settings.rate_limit_chat)
def ask_question(request: Request, payload: ChatAskRequest, db: Session = Depends(get_db)):
    if payload.session_id:
        session = (
            db.query(ChatSession)
            .filter(ChatSession.id == payload.session_id, ChatSession.client_id == payload.client_id)
            .first()
        )
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    else:
        title = payload.message.strip()[:72]
        if len(payload.message.strip()) > 72:
            title += "..."
        session = ChatSession(
            client_id=payload.client_id,
            title=title or "New Polity Chat",
            subject_filter=payload.subject_filter,
        )
        db.add(session)
        db.commit()
        db.refresh(session)

    # Auto-title newly created empty session from first user question
    if session.title == "New Polity Chat":
        trimmed = payload.message.strip()
        session.title = trimmed[:72] + ("..." if len(trimmed) > 72 else "")

    try:
        rag_result = run_rag_query(
            db,
            session=session,
            user_query=payload.message.strip(),
            subject_filter=payload.subject_filter or session.subject_filter,
            include_pyqs=payload.include_pyqs,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=payload.message.strip(),
    )
    db.add(user_msg)

    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=rag_result.answer,
        structured_payload={
            "is_grounded": rag_result.is_grounded,
            "pyq_notice": rag_result.pyq_notice or (NO_PYQ_MESSAGE if payload.include_pyqs and not rag_result.related_pyqs else None),
            "external_pyq_topics": [t.model_dump() for t in rag_result.external_pyq_topics],
        },
        related_pyq_ids=[str(p.id) for p in rag_result.related_pyqs],
    )
    db.add(assistant_msg)
    db.flush()

    for ref in rag_result.sources:
        db.add(
            MessageSourceReference(
                message_id=assistant_msg.id,
                document_id=ref.document_id,
                version_id=ref.version_id,
                chunk_id=ref.chunk_id,
                book_name=ref.book_name,
                edition=ref.edition,
                chapter_name=ref.chapter_name,
                page_number=ref.page_number,
                excerpt=ref.excerpt,
                relevance_score=ref.relevance_score,
            )
        )

    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return ChatAskResponse(
        session=ChatSessionOut.model_validate(session),
        user_message=ChatMessageOut(
            id=user_msg.id,
            session_id=user_msg.session_id,
            role="user",
            content=user_msg.content,
            source_references=[],
            related_pyqs=[],
            pyq_notice=None,
            is_grounded=True,
            created_at=user_msg.created_at,
        ),
        assistant_message=ChatMessageOut(
            id=assistant_msg.id,
            session_id=assistant_msg.session_id,
            role="assistant",
            content=assistant_msg.content,
            source_references=rag_result.sources,
            related_pyqs=rag_result.related_pyqs,
            external_pyq_topics=rag_result.external_pyq_topics,
            pyq_notice=rag_result.pyq_notice,
            is_grounded=rag_result.is_grounded,
            created_at=assistant_msg.created_at,
        ),
    )


def _persist_chat_turn(
    db: Session,
    *,
    session: ChatSession,
    user_query: str,
    include_pyqs: bool,
    rag_result: RAGResult,
) -> ChatAskResponse:
    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=user_query,
    )
    db.add(user_msg)

    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=rag_result.answer,
        structured_payload={
            "is_grounded": rag_result.is_grounded,
            "pyq_notice": rag_result.pyq_notice
            or (NO_PYQ_MESSAGE if include_pyqs and not rag_result.related_pyqs else None),
            "external_pyq_topics": [t.model_dump() for t in rag_result.external_pyq_topics],
        },
        related_pyq_ids=[str(p.id) for p in rag_result.related_pyqs],
    )
    db.add(assistant_msg)
    db.flush()

    for ref in rag_result.sources:
        db.add(
            MessageSourceReference(
                message_id=assistant_msg.id,
                document_id=ref.document_id,
                version_id=ref.version_id,
                chunk_id=ref.chunk_id,
                book_name=ref.book_name,
                edition=ref.edition,
                chapter_name=ref.chapter_name,
                page_number=ref.page_number,
                excerpt=ref.excerpt,
                relevance_score=ref.relevance_score,
            )
        )

    session.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return ChatAskResponse(
        session=ChatSessionOut.model_validate(session),
        user_message=ChatMessageOut(
            id=user_msg.id,
            session_id=user_msg.session_id,
            role="user",
            content=user_msg.content,
            source_references=[],
            related_pyqs=[],
            pyq_notice=None,
            is_grounded=True,
            created_at=user_msg.created_at,
        ),
        assistant_message=ChatMessageOut(
            id=assistant_msg.id,
            session_id=assistant_msg.session_id,
            role="assistant",
            content=assistant_msg.content,
            source_references=rag_result.sources,
            related_pyqs=rag_result.related_pyqs,
            external_pyq_topics=rag_result.external_pyq_topics,
            pyq_notice=rag_result.pyq_notice,
            is_grounded=rag_result.is_grounded,
            created_at=assistant_msg.created_at,
        ),
    )


def _sse_event(event_name: str, data: dict) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data, default=str)}\n\n"


@router.post("/ask/stream")
@limiter.limit(settings.rate_limit_chat)
def ask_question_stream(request: Request, payload: ChatAskRequest, db: Session = Depends(get_db)):
    """
    Live Server-Sent Events (SSE) endpoint for fast time-to-first-token answers:
      - event: meta  -> session + retrieved sources + PYQs (sent right after retrieval)
      - event: delta -> incremental answer text chunks as the LLM generates them
      - event: done  -> final persisted ChatAskResponse payload
      - event: error -> clean error detail if generation fails
    """
    if payload.session_id:
        session = (
            db.query(ChatSession)
            .filter(ChatSession.id == payload.session_id, ChatSession.client_id == payload.client_id)
            .first()
        )
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    else:
        title = payload.message.strip()[:72]
        if len(payload.message.strip()) > 72:
            title += "..."
        session = ChatSession(
            client_id=payload.client_id,
            title=title or "New Polity Chat",
            subject_filter=payload.subject_filter,
        )
        db.add(session)
        db.commit()
        db.refresh(session)

    if session.title == "New Polity Chat":
        trimmed = payload.message.strip()
        session.title = trimmed[:72] + ("..." if len(trimmed) > 72 else "")

    clean_query = payload.message.strip()
    try:
        prepared = prepare_rag_context(
            db,
            session=session,
            user_query=clean_query,
            subject_filter=payload.subject_filter or session.subject_filter,
            include_pyqs=payload.include_pyqs,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    def event_generator():
        if prepared.immediate_result is not None:
            response_obj = _persist_chat_turn(
                db,
                session=session,
                user_query=clean_query,
                include_pyqs=payload.include_pyqs,
                rag_result=prepared.immediate_result,
            )
            yield _sse_event("done", response_obj.model_dump(mode="json"))
            return

        yield _sse_event(
            "meta",
            {
                "session": ChatSessionOut.model_validate(session).model_dump(mode="json"),
                "source_references": [s.model_dump(mode="json") for s in prepared.sources],
                "related_pyqs": [p.model_dump(mode="json") for p in prepared.related_pyqs],
                "external_pyq_topics": [t.model_dump(mode="json") for t in prepared.external_pyq_topics],
                "pyq_notice": prepared.pyq_notice,
            },
        )

        collected: list[str] = []
        try:
            llm_provider = get_llm_provider()
            for delta in llm_provider.generate_stream(
                system_prompt=prepared.system_prompt,
                messages=prepared.llm_messages,
                temperature=0.15,
            ):
                if delta:
                    collected.append(delta)
                    yield _sse_event("delta", {"text": delta})
        except Exception as exc:
            yield _sse_event("error", {"detail": str(exc)})
            return

        answer = "".join(collected).strip() or INSUFFICIENT_INFO_MESSAGE
        is_grounded = INSUFFICIENT_INFO_MESSAGE.lower() not in answer.lower()
        rag_result = RAGResult(
            answer=answer,
            is_grounded=is_grounded,
            sources=prepared.sources if is_grounded else [],
            related_pyqs=prepared.related_pyqs,
            external_pyq_topics=prepared.external_pyq_topics,
            pyq_notice=prepared.pyq_notice,
        )
        response_obj = _persist_chat_turn(
            db,
            session=session,
            user_query=clean_query,
            include_pyqs=payload.include_pyqs,
            rag_result=rag_result,
        )
        yield _sse_event("done", response_obj.model_dump(mode="json"))

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
