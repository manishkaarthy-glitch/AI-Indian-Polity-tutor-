"""
Re-chunk and re-embed all active indexed textbook versions in the configured database
using the complete-page & topic-coherent chunker and windowed mean-pooling embeddings.

Usage:
    python scripts/rechunk_and_reindex.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.models import Document, DocumentVersion
from app.db.session import get_session_factory
from app.services.book_ingestion import process_document_version


def main() -> None:
    setup_logging(debug=False)
    settings = get_settings()
    print(
        f"Re-indexing active textbooks with chunk_size={settings.chunk_size}, "
        f"chunk_overlap={settings.chunk_overlap}, embedding_provider={settings.embedding_provider}"
    )
    db = get_session_factory()()
    try:
        versions = (
            db.query(DocumentVersion)
            .filter(DocumentVersion.is_active.is_(True))
            .order_by(DocumentVersion.created_at.desc())
            .all()
        )
        if not versions:
            print("No active DocumentVersion records found.")
            return

        for ver in versions:
            doc = db.query(Document).filter(Document.id == ver.document_id).first()
            title = doc.title if doc else str(ver.document_id)
            print(f"Reprocessing '{title}' ({ver.version_label}) from {ver.storage_path}...")
            updated = process_document_version(db, ver)
            print(
                f"  -> status={updated.status}, pages={updated.page_count}, "
                f"chunks={updated.chunk_count}, error={updated.error_message}"
            )
    finally:
        db.close()


if __name__ == "__main__":
    main()
