from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.search import (
    ChapterSummaryOut,
    KeywordSearchResponse,
    PageContentOut,
)
from app.services.search_service import (
    get_page_details,
    keyword_search_chunks,
    list_indexed_chapters,
)

router = APIRouter(prefix="/search", tags=["Keyword & Page Search"])


@router.get("/keywords", response_model=KeywordSearchResponse)
def search_by_keywords(
    q: str = Query(..., min_length=2, max_length=240),
    subject: Optional[str] = Query(default=None, max_length=120),
    page_from: Optional[int] = Query(default=None, ge=1, le=5000),
    page_to: Optional[int] = Query(default=None, ge=1, le=5000),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    return keyword_search_chunks(
        db,
        query=q,
        subject_filter=subject,
        page_from=page_from,
        page_to=page_to,
        limit=limit,
    )


@router.get("/page/{page_number}", response_model=PageContentOut)
def read_book_page(
    page_number: int = Path(..., ge=1, le=5000),
    subject: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
):
    return get_page_details(db, page_number=page_number, subject_filter=subject)


@router.get("/chapters", response_model=list[ChapterSummaryOut])
def get_chapters(
    subject: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
):
    return list_indexed_chapters(db, subject_filter=subject)
