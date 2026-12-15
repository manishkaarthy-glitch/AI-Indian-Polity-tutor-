from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class KeywordHitOut(BaseModel):
    chunk_id: UUID
    document_id: UUID
    version_id: UUID
    book_name: str
    edition: str
    subject: str
    chapter_name: Optional[str] = None
    page_start: int
    page_end: int
    snippet: str
    content: str
    match_score: float
    matched_terms: list[str] = Field(default_factory=list)


class KeywordSearchResponse(BaseModel):
    query: str
    total_hits: int
    results: list[KeywordHitOut] = Field(default_factory=list)


class PageContentOut(BaseModel):
    book_name: str
    edition: str
    subject: str
    page_number: int
    chapter_name: Optional[str] = None
    has_content: bool
    content: str
    chunks_count: int
    notice: Optional[str] = None
    min_page: int = 1
    max_page: int = 1
    prev_page: Optional[int] = None
    next_page: Optional[int] = None


class ChapterSummaryOut(BaseModel):
    chapter_name: str
    book_name: str
    edition: str
    subject: str
    page_start: int
    page_end: int
    chunk_count: int
