import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import Document, DocumentChunk, DocumentVersion, User
from app.providers.factory import get_embedding_provider
from app.services.chunker import (
    build_contextual_chunk_text,
    build_contextual_header,
    chunk_extracted_pages,
)
from app.services.pdf_extractor import compute_sha256, extract_pdf_pages, validate_pdf_bytes

logger = get_logger(__name__)


def _sanitize_filename(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name)
    return clean or "document.pdf"


def save_uploaded_pdf(content: bytes, original_filename: str, subdir: str) -> tuple[str, Path]:
    settings = get_settings()
    validate_pdf_bytes(content, settings.max_upload_size_bytes)
    safe_name = _sanitize_filename(original_filename)
    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    target_dir = settings.upload_path / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / unique_name
    target_path.write_bytes(content)
    return safe_name, target_path


def process_document_version(db: Session, version: DocumentVersion) -> DocumentVersion:
    """
    Execute the complete PDF ingestion pipeline for a DocumentVersion:
    Extract -> Clean -> Chapter-aware Chunk -> Embed -> Store -> Activate atomically.
    Never marks a version as indexed if any step fails.
    """
    settings = get_settings()
    version.status = "processing"
    version.error_message = None
    db.commit()

    try:
        pdf_path = Path(version.storage_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"Stored PDF file missing at {pdf_path}")

        pages = extract_pdf_pages(pdf_path)
        if not pages:
            raise ValueError("PDF contains 0 pages.")

        embedding_provider = get_embedding_provider()
        chunks = chunk_extracted_pages(
            pages,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            embed_fn=lambda texts: embedding_provider.embed_texts(texts, task_type="RETRIEVAL_DOCUMENT"),
        )
        if not chunks:
            raise ValueError(
                "No extractable text found in PDF. If this is a scanned PDF, OCR it before uploading."
            )

        doc_row = db.query(Document).filter(Document.id == version.document_id).first()
        book_title = doc_row.title if doc_row else None

        contextual_headers: list[str] = []
        texts_to_embed: list[str] = []
        for c in chunks:
            header = build_contextual_header(
                book_title=book_title,
                chapter_name=c.chapter_name,
                active_topic=c.active_topic,
                topic_headings=c.topic_headings,
                page_start=c.page_start,
                page_end=c.page_end,
            )
            contextual_headers.append(header)
            texts_to_embed.append(
                build_contextual_chunk_text(
                    c.content,
                    book_title=book_title,
                    chapter_name=c.chapter_name,
                    active_topic=c.active_topic,
                    topic_headings=c.topic_headings,
                    page_start=c.page_start,
                    page_end=c.page_end,
                )
            )
        embeddings = embedding_provider.embed_texts(texts_to_embed, task_type="RETRIEVAL_DOCUMENT")

        if len(embeddings) != len(chunks):
            raise RuntimeError("Embedding count mismatch during document ingestion.")

        # Clear any previous chunks for this version (supports clean reprocessing)
        db.query(DocumentChunk).filter(DocumentChunk.version_id == version.id).delete()
        db.flush()

        # Insert chunks in clean batches of 250 to avoid oversized network payloads
        db_batch_size = 250
        for start in range(0, len(chunks), db_batch_size):
            batch_rows = [
                DocumentChunk(
                    document_id=version.document_id,
                    version_id=version.id,
                    chunk_index=chunk.chunk_index,
                    chapter_name=chunk.chapter_name,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    embedding=vector,
                    chunk_metadata={
                        "edition": version.version_label,
                        "file_name": version.file_name,
                        "active_topic": chunk.active_topic,
                        "topic_headings": chunk.topic_headings,
                        "is_complete_page": chunk.is_complete_page,
                        "part_index": chunk.part_index,
                        "part_total": chunk.part_total,
                        "contextual_header": header,
                        "chunk_strategy": "semantic_contextual_page_topic",
                    },
                )
                for chunk, vector, header in zip(
                    chunks[start : start + db_batch_size],
                    embeddings[start : start + db_batch_size],
                    contextual_headers[start : start + db_batch_size],
                )
            ]
            db.bulk_save_objects(batch_rows)
            db.flush()
            logger.info(
                "Stored %d/%d chunks for version=%s",
                min(start + db_batch_size, len(chunks)),
                len(chunks),
                version.id,
            )

        # Atomically deactivate older editions so outdated chunks are NEVER mixed with new edition
        db.query(DocumentVersion).filter(
            DocumentVersion.document_id == version.document_id,
            DocumentVersion.id != version.id,
            DocumentVersion.is_active.is_(True),
        ).update({"is_active": False}, synchronize_session=False)

        version.page_count = len(pages)
        version.chunk_count = len(chunks)
        version.status = "indexed"
        version.is_active = True
        version.error_message = None
        version.indexed_at = datetime.now(timezone.utc)

        doc = db.query(Document).filter(Document.id == version.document_id).first()
        if doc:
            doc.active_version_id = version.id
            doc.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(version)
        logger.info(
            "Indexed document_version=%s (%d pages, %d chunks)",
            version.id,
            version.page_count,
            version.chunk_count,
        )
        return version

    except Exception as exc:
        logger.exception("Document ingestion failed for version=%s", version.id)
        db.rollback()
        failed_version = db.query(DocumentVersion).filter(DocumentVersion.id == version.id).first()
        if failed_version:
            failed_version.status = "failed"
            failed_version.is_active = False
            failed_version.error_message = str(exc)[:1000]
            db.commit()
            db.refresh(failed_version)
            return failed_version
        raise


def ingest_textbook_pdf(
    db: Session,
    *,
    file_bytes: bytes,
    original_filename: str,
    title: str,
    author: str,
    subject: str,
    version_label: str,
    description: Optional[str],
    uploaded_by: User,
    document_id: Optional[uuid.UUID] = None,
) -> tuple[Document, DocumentVersion]:
    """Upload a new textbook or a new edition of an existing document and run full ingestion."""
    safe_name, saved_path = save_uploaded_pdf(file_bytes, original_filename, subdir="books")
    file_hash = compute_sha256(file_bytes)

    if document_id:
        document = db.query(Document).filter(Document.id == document_id).first()
        if not document:
            raise ValueError("Target document not found for new edition upload.")
        document.title = title or document.title
        document.author = author or document.author
        document.subject = subject or document.subject
        if description is not None:
            document.description = description
        document.updated_at = datetime.now(timezone.utc)
    else:
        document = Document(
            title=title.strip(),
            author=(author or "M. Laxmikanth").strip(),
            subject=(subject or "Indian Polity").strip(),
            description=description,
        )
        db.add(document)
        db.flush()

    version = DocumentVersion(
        document_id=document.id,
        version_label=version_label.strip(),
        file_name=safe_name,
        storage_path=str(saved_path),
        file_size_bytes=len(file_bytes),
        file_hash=file_hash,
        status="pending",
        is_active=False,  # stays inactive until indexing succeeds!
        uploaded_by=uploaded_by.id,
    )
    db.add(version)
    db.commit()
    db.refresh(document)
    db.refresh(version)

    version = process_document_version(db, version)
    db.refresh(document)
    return document, version


def delete_document_and_files(db: Session, document: Document) -> None:
    paths = [Path(v.storage_path) for v in document.versions if v.storage_path]
    document.active_version_id = None
    db.flush()
    db.delete(document)
    db.commit()
    for path in paths:
        try:
            if path.exists():
                path.unlink()
        except OSError:
            logger.warning("Could not delete stored file: %s", path)
