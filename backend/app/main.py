from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api import admin_documents, admin_observability, admin_pyqs, auth, chat, practice, search
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.logging import get_logger, setup_logging
from app.db.session import init_db

settings = get_settings()
setup_logging(debug=settings.debug)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting %s (%s)", settings.app_name, settings.environment)
    init_db()
    yield
    logger.info("Shutting down %s", settings.app_name)


is_prod = settings.environment.lower() == "production"

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="RAG-based TNPSC Indian Polity AI Tutor with Separate Textbook & PYQ Knowledge Bases",
    lifespan=lifespan,
    docs_url=None if is_prod else "/docs",
    redoc_url=None if is_prod else "/redoc",
    openapi_url=None if is_prod else "/openapi.json",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled backend error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please check server logs."},
    )


@app.get(f"{settings.api_prefix}/health", tags=["System"])
def health_check():
    return {
        "status": "ok",
        "app": settings.app_name,
        "llm_provider": settings.llm_provider,
        "embedding_provider": settings.embedding_provider,
        "database_backend": "postgresql+pgvector" if settings.is_postgres else "sqlite",
    }


app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(admin_documents.router, prefix=settings.api_prefix)
app.include_router(admin_observability.router, prefix=settings.api_prefix)
app.include_router(admin_pyqs.router, prefix=settings.api_prefix)
app.include_router(chat.router, prefix=settings.api_prefix)
app.include_router(practice.router, prefix=settings.api_prefix)
app.include_router(search.router, prefix=settings.api_prefix)
