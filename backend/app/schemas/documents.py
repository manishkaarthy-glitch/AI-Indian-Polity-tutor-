from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class DocumentVersionOut(BaseModel):
    id: UUID
    document_id: UUID
    version_label: str
    file_name: str
    file_size_bytes: int
    page_count: int
    chunk_count: int
    status: str
    error_message: Optional[str] = None
    is_active: bool
    created_at: datetime
    indexed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class DocumentOut(BaseModel):
    id: UUID
    title: str
    author: str
    subject: str
    description: Optional[str] = None
    active_version_id: Optional[UUID] = None
    active_version: Optional[DocumentVersionOut] = None
    versions: list[DocumentVersionOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class DocumentStatsOut(BaseModel):
    total_documents: int
    indexed_documents: int
    processing_documents: int
    failed_documents: int
    total_active_chunks: int
    total_pyq_papers: int
    total_pyq_questions: int
    verified_pyq_questions: int
    flagged_pyq_questions: int
