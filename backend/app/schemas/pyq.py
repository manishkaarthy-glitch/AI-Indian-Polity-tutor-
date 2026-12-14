from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.chat import PYQOptionOut


class QuestionPaperOut(BaseModel):
    id: UUID
    title: str
    exam_name: str
    exam_stage: str
    exam_year: int
    file_name: str
    file_size_bytes: int
    page_count: int
    total_questions: int
    verified_questions: int
    flagged_questions: int
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    indexed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class PYQQuestionDetailOut(BaseModel):
    id: UUID
    question_paper_id: UUID
    exam_name: str
    exam_stage: str
    exam_year: int
    question_number: str
    question_text: str
    verification_status: str
    review_notes: Optional[str] = None
    is_authentic_pyq: bool = True
    options: list[PYQOptionOut] = Field(default_factory=list)
    correct_option: Optional[str] = None
    answer_display: str = "Answer not verified"
    explanation: Optional[str] = None
    answer_source: Optional[str] = None
    is_answer_verified: bool = False
    has_conflict: bool = False
    conflict_details: Optional[str] = None
    subject: str = "General Studies"
    topic: str = "Uncategorized"
    subtopic: Optional[str] = None
    is_topic_verified: bool = False
    source_document_name: Optional[str] = None
    original_page_number: Optional[int] = None
    created_at: datetime
    updated_at: datetime


class PYQOptionUpdate(BaseModel):
    option_label: str = Field(..., min_length=1, max_length=16)
    option_text: str = Field(..., min_length=1, max_length=2000)


class PYQQuestionUpdateRequest(BaseModel):
    question_text: Optional[str] = Field(default=None, min_length=5, max_length=5000)
    question_number: Optional[str] = Field(default=None, max_length=32)
    options: Optional[list[PYQOptionUpdate]] = None
    correct_option: Optional[str] = Field(default=None, max_length=16)
    explanation: Optional[str] = Field(default=None, max_length=5000)
    answer_source: Optional[str] = Field(default=None, max_length=255)
    is_answer_verified: Optional[bool] = None
    subject: Optional[str] = Field(default=None, max_length=120)
    topic: Optional[str] = Field(default=None, max_length=120)
    subtopic: Optional[str] = Field(default=None, max_length=120)
    verification_status: Optional[str] = Field(
        default=None, pattern="^(verified|unverified|needs_review|conflict)$"
    )
    review_notes: Optional[str] = Field(default=None, max_length=1000)


class PracticeFilterOptionsOut(BaseModel):
    exams: list[str]
    years: list[int]
    subjects: list[str]
    topics: list[str]
    total_questions: int


class StartTestRequest(BaseModel):
    client_id: str = Field(..., min_length=4, max_length=128)
    mode: str = Field(default="multi_test", pattern="^(single_practice|multi_test)$")
    exam_name: Optional[str] = None
    exam_year: Optional[int] = None
    subject: Optional[str] = None
    topic: Optional[str] = None
    question_ids: Optional[list[UUID]] = None
    limit: int = Field(default=10, ge=1, le=100)
    randomize: bool = True


class PracticeQuestionItemOut(BaseModel):
    question_id: UUID
    question_order: int
    exam_name: str
    exam_stage: str
    exam_year: int
    question_number: str
    question_text: str
    options: list[PYQOptionOut]
    subject: str
    topic: str
    subtopic: Optional[str] = None
    is_authentic_pyq: bool = True
    verification_status: str
    source_document_name: Optional[str] = None
    original_page_number: Optional[int] = None
    selected_option: Optional[str] = None
    is_correct: Optional[bool] = None
    correct_option: Optional[str] = None
    answer_display: Optional[str] = None
    explanation: Optional[str] = None


class TestAttemptOut(BaseModel):
    id: UUID
    client_id: str
    mode: str
    title: str
    filter_criteria: dict
    total_questions: int
    answered_count: int
    correct_count: int
    score_percentage: float
    status: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    questions: list[PracticeQuestionItemOut] = Field(default_factory=list)


class SubmitAnswerRequest(BaseModel):
    question_id: UUID
    selected_option: str = Field(..., min_length=1, max_length=16)


class SubmitAnswerResponse(BaseModel):
    attempt_id: UUID
    question_id: UUID
    selected_option: str
    is_correct: Optional[bool] = None
    correct_option: Optional[str] = None
    answer_display: str
    explanation: Optional[str] = None
    answered_count: int
    correct_count: int
    score_percentage: float
