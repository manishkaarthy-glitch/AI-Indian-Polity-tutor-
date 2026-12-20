from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class PYQOptionOut(BaseModel):
    option_label: str
    option_text: str
    option_order: int = 0

    model_config = {"from_attributes": True}


class PYQSummaryOut(BaseModel):
    id: UUID
    exam_name: str
    exam_stage: str
    exam_year: int
    question_number: str
    question_text: str
    options: list[PYQOptionOut] = Field(default_factory=list)
    correct_option: Optional[str] = None
    answer_display: str = "Answer not verified"
    explanation: Optional[str] = None
    subject: str = "General Studies"
    topic: str = "Uncategorized"
    subtopic: Optional[str] = None
    source_document: Optional[str] = None
    original_page_number: Optional[int] = None
    verification_status: str = "unverified"
    is_authentic_pyq: bool = True
    relevance_score: Optional[float] = None


class SourceReferenceOut(BaseModel):
    document_id: Optional[UUID] = None
    version_id: Optional[UUID] = None
    chunk_id: Optional[UUID] = None
    book_name: str
    edition: Optional[str] = None
    chapter_name: Optional[str] = None
    page_number: Optional[int] = None
    excerpt: Optional[str] = None
    relevance_score: Optional[float] = None

    model_config = {"from_attributes": True}


class ChatSessionCreate(BaseModel):
    client_id: str = Field(..., min_length=4, max_length=128)
    title: Optional[str] = Field(default="New Polity Chat", max_length=160)
    subject_filter: Optional[str] = Field(default=None, max_length=100)


class ChatSessionOut(BaseModel):
    id: UUID
    client_id: str
    title: str
    subject_filter: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExternalPYQTopicOut(BaseModel):
    slug: str
    title: str
    url: str
    question_count: int
    source_name: str = "TNPSC Master"
    relevance_score: float = 0.0
    note: str


class MessageFeedbackRequest(BaseModel):
    rating: str = Field(..., pattern="^(up|down)$")
    comment: Optional[str] = Field(default=None, max_length=2000)


class MessageFeedbackOut(BaseModel):
    message_id: UUID
    rating: str
    comment: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ChatMessageOut(BaseModel):
    id: UUID
    session_id: UUID
    role: str
    content: str
    source_references: list[SourceReferenceOut] = Field(default_factory=list)
    related_pyqs: list[PYQSummaryOut] = Field(default_factory=list)
    external_pyq_topics: list[ExternalPYQTopicOut] = Field(default_factory=list)
    pyq_notice: Optional[str] = None
    is_grounded: bool = True
    feedback: Optional[MessageFeedbackOut] = None
    created_at: datetime


class ChatAskRequest(BaseModel):
    client_id: str = Field(..., min_length=4, max_length=128)
    session_id: Optional[UUID] = None
    message: str = Field(..., min_length=2, max_length=2000)
    subject_filter: Optional[str] = Field(default=None, max_length=100)
    include_pyqs: bool = True


class ChatAskResponse(BaseModel):
    session: ChatSessionOut
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut
