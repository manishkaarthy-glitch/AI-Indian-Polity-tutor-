from collections.abc import Generator
import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import Base, User

logger = get_logger(__name__)

_engine = None
_SessionLocal = None


def get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        connect_args = {}
        engine_kwargs = {"pool_pre_ping": True}

        if settings.database_url.startswith("sqlite"):
            connect_args = {"check_same_thread": False}
        elif os.environ.get("VERCEL") or ":6543/" in settings.database_url:
            # Serverless + Supabase Transaction Pooler best practice:
            # no client-side connection hoarding & disable prepared statements for PgBouncer/Supavisor
            connect_args = {"prepare_threshold": None}
            engine_kwargs["poolclass"] = NullPool
        else:
            engine_kwargs["pool_size"] = 3
            engine_kwargs["max_overflow"] = 5

        _engine = create_engine(settings.database_url, connect_args=connect_args, **engine_kwargs)

        if settings.database_url.startswith("sqlite"):
            @event.listens_for(_engine, "connect")
            def _enable_sqlite_fks(dbapi_connection, _connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

    return _engine


def get_session_factory():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
    return _SessionLocal


def reset_engine() -> None:
    """Useful in test suites when switching DATABASE_URL."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def get_db() -> Generator[Session, None, None]:
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables if missing (SQLite/local dev) and seed the admin account."""
    settings = get_settings()
    engine = get_engine()
    if not settings.is_postgres:
        Base.metadata.create_all(bind=engine)
    seed_admin_user()


def seed_admin_user() -> None:
    """Ensure the single owner administrator account exists from env credentials."""
    from app.core.security import hash_password

    settings = get_settings()
    db = get_session_factory()()
    try:
        existing = db.query(User).filter(User.email == settings.admin_email.lower()).first()
        if not existing:
            admin = User(
                email=settings.admin_email.lower(),
                full_name=settings.admin_name,
                password_hash=hash_password(settings.admin_password),
                role="admin",
                is_active=True,
            )
            db.add(admin)
            db.commit()
            logger.info("Seeded administrator account: %s", admin.email)
    finally:
        db.close()
