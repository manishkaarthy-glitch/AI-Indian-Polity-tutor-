import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text
from app.core.logging import setup_logging
from app.db.models import DocumentChunk
from app.db.session import get_session_factory
from app.providers.factory import get_embedding_provider
from app.services.vector_math import format_pgvector

setup_logging(debug=False)
db = get_session_factory()()
try:
    rows = db.query(DocumentChunk.id, DocumentChunk.chapter_name, DocumentChunk.content).all()
    print(f"Loaded {len(rows)} chunks from Supabase for bge-small-en-v1.5 re-embedding...")
    texts = [
        f"{f'Chapter: {chap}. ' if chap else ''}{content}"
        for _cid, chap, content in rows
    ]
    embedder = get_embedding_provider()
    vectors = embedder.embed_texts(texts, task_type="RETRIEVAL_DOCUMENT")

    batch = 250
    for start in range(0, len(rows), batch):
        end = min(start + batch, len(rows))
        for (cid, _chap, _content), vec in zip(rows[start:end], vectors[start:end]):
            db.execute(
                text(
                    "UPDATE public.document_chunks "
                    "SET embedding = CAST(:vec AS extensions.vector) "
                    "WHERE id = :cid"
                ),
                {"vec": format_pgvector(vec), "cid": cid},
            )
        db.commit()
        print(f"Updated {end}/{len(rows)} chunk embeddings in Supabase")
    print("RE-EMBEDDING COMPLETE!")
finally:
    db.close()
