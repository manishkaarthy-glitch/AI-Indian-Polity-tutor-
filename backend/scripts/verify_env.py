"""
Quick preflight script to verify backend/.env before ingesting Laxmikanth PDF.
Checks PostgreSQL + pgvector connectivity and Gemini API embedding readiness
without printing any secrets.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_engine, init_db
from app.providers.factory import get_embedding_provider


def main() -> None:
    env_file = Path(__file__).resolve().parents[1] / ".env"
    if not env_file.exists():
        print("FAIL: backend/.env does not exist yet. Copy backend/.env.example to backend/.env first.")
        sys.exit(1)

    settings = get_settings()
    print(f"DB Dialect: {'PostgreSQL + pgvector' if settings.is_postgres else 'SQLite'}")
    try:
        engine = get_engine()
        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version()")).scalar() if settings.is_postgres else "SQLite"
            print(f"DB Connection: OK ({str(ver)[:60]})")
            if settings.is_postgres:
                ext = conn.execute(
                    text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
                ).scalar()
                print(f"pgvector Extension: {'OK' if ext else 'MISSING'}")
        init_db()
        print("Admin Seed Check: OK")
    except Exception as exc:
        print(f"FAIL: Database check failed -> {exc}")
        sys.exit(1)

    try:
        embedder = get_embedding_provider()
        vec = embedder.embed_query("Fundamental Rights Article 32")
        print(f"Embedding Provider ({settings.embedding_provider}): OK (dim={len(vec)})")
    except Exception as exc:
        print(f"FAIL: Embedding provider check failed -> {exc}")
        sys.exit(1)

    print("ALL PREFLIGHT CHECKS PASSED — Ready to ingest Laxmikanth 8th Edition!")


if __name__ == "__main__":
    main()
