from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.security import require_admin
from app.db.models import (
    Document,
    DocumentChunk,
    DocumentVersion,
    PYQQuestion,
    QuestionPaper,
    User,
)
from app.db.session import get_db
from app.schemas.documents import DocumentOut, DocumentStatsOut, DocumentVersionOut
from app.services.book_ingestion import (
    delete_document_and_files,
    ingest_textbook_pdf,
    process_document_version,
)

router = APIRouter(prefix="/admin", tags=["Admin - Knowledge Base"])
settings = get_settings()


def _serialize_document(doc: Document) -> DocumentOut:
    versions = [DocumentVersionOut.model_validate(v) for v in doc.versions]
    active_ver = next((v for v in versions if v.id == doc.active_version_id), None)
    if active_ver is None:
        active_ver = next((v for v in versions if v.is_active), versions[0] if versions else None)
    return DocumentOut(
        id=doc.id,
        title=doc.title,
        author=doc.author,
        subject=doc.subject,
        description=doc.description,
        active_version_id=doc.active_version_id,
        active_version=active_ver,
        versions=versions,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.get("/stats", response_model=DocumentStatsOut)
def get_admin_stats(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    docs = db.query(Document).options(joinedload(Document.versions)).all()
    indexed = 0
    processing = 0
    failed = 0
    for doc in docs:
        latest = next((v for v in doc.versions if v.is_active), doc.versions[0] if doc.versions else None)
        if not latest:
            continue
        if latest.status == "indexed":
            indexed += 1
        elif latest.status in ("pending", "processing"):
            processing += 1
        elif latest.status == "failed":
            failed += 1

    active_chunks = (
        db.query(func.count(DocumentChunk.id))
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .filter(DocumentVersion.is_active.is_(True), DocumentVersion.status == "indexed")
        .scalar()
        or 0
    )

    total_papers = db.query(func.count(QuestionPaper.id)).scalar() or 0
    total_pyqs = db.query(func.count(PYQQuestion.id)).scalar() or 0
    verified_pyqs = (
        db.query(func.count(PYQQuestion.id))
        .filter(PYQQuestion.verification_status == "verified")
        .scalar()
        or 0
    )
    flagged_pyqs = (
        db.query(func.count(PYQQuestion.id))
        .filter(PYQQuestion.verification_status.in_(["needs_review", "conflict"]))
        .scalar()
        or 0
    )

    return DocumentStatsOut(
        total_documents=len(docs),
        indexed_documents=indexed,
        processing_documents=processing,
        failed_documents=failed,
        total_active_chunks=int(active_chunks),
        total_pyq_papers=int(total_papers),
        total_pyq_questions=int(total_pyqs),
        verified_pyq_questions=int(verified_pyqs),
        flagged_pyq_questions=int(flagged_pyqs),
    )


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    docs = (
        db.query(Document)
        .options(joinedload(Document.versions))
        .order_by(Document.updated_at.desc())
        .all()
    )
    return [_serialize_document(doc) for doc in docs]


@router.post("/documents/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
@limiter.limit(settings.rate_limit_admin)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(..., min_length=2, max_length=240),
    author: str = Form(default="M. Laxmikanth", max_length=160),
    subject: str = Form(default="Indian Polity", max_length=120),
    version_label: str = Form(default="7th Edition", max_length=80),
    description: Optional[str] = Form(default=None, max_length=1000),
    document_id: Optional[UUID] = Form(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    filename = file.filename or "document.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    content = await file.read()
    try:
        doc, _version = ingest_textbook_pdf(
            db,
            file_bytes=content,
            original_filename=filename,
            title=title,
            author=author,
            subject=subject,
            version_label=version_label,
            description=description,
            uploaded_by=admin,
            document_id=document_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    loaded = (
        db.query(Document)
        .options(joinedload(Document.versions))
        .filter(Document.id == doc.id)
        .first()
    )
    return _serialize_document(loaded)


@router.post(
    "/documents/{document_id}/versions/{version_id}/reprocess",
    response_model=DocumentOut,
)
def reprocess_document(
    document_id: UUID,
    version_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    version = (
        db.query(DocumentVersion)
        .filter(DocumentVersion.id == version_id, DocumentVersion.document_id == document_id)
        .first()
    )
    if not version:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document version not found.")

    process_document_version(db, version)
    loaded = (
        db.query(Document)
        .options(joinedload(Document.versions))
        .filter(Document.id == document_id)
        .first()
    )
    return _serialize_document(loaded)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    doc = (
        db.query(Document)
        .options(joinedload(Document.versions))
        .filter(Document.id == document_id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    delete_document_and_files(db, doc)
    return None
