from functools import lru_cache
import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


_BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "TNPSC Polity AI"
    environment: str = "development"
    debug: bool = True
    api_prefix: str = "/api"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database (PostgreSQL + pgvector)
    database_url: str = "sqlite:///./dev_local.db"

    # Security & Auth (loaded from env; never hardcode production secrets)
    jwt_secret_key: str = "dev-only-change-in-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480

    # Initial Admin Seeding (no public admin registration)
    admin_email: str = "admin@tnpscpolity.com"
    admin_password: str = "ChangeThisStrongAdminPassword!2026"
    admin_name: str = "TNPSC Polity Admin"

    # Modular AI Providers
    llm_provider: str = "gemini"
    embedding_provider: str = "gemini"

    # Gemini
    gemini_api_key: str = ""
    gemini_chat_model: str = "gemini-3.1-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    local_embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimensions: int = 768

    # Optional OpenAI fallback
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    # RAG Tuning (Complete Page & Topic Chunking + Generous Context/Output Budgets)
    chunk_size: int = 4500
    chunk_overlap: int = 300
    textbook_top_k: int = 10
    textbook_min_similarity: float = 0.35
    max_context_chunks: int = 24
    max_context_chars: int = 140000
    pyq_top_k: int = 5
    pyq_min_similarity: float = 0.38

    # LLM Output Token Limits & Auto-Continuation
    llm_max_output_tokens: int = 32768
    llm_auto_continue: bool = True
    llm_max_continuations: int = 5

    # Storage & Validation
    upload_dir: str = "storage"
    max_upload_size_mb: int = 50

    # Rate limits
    rate_limit_chat: str = "30/minute"
    rate_limit_admin: str = "60/minute"
    rate_limit_login: str = "10/minute"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def upload_path(self) -> Path:
        if os.environ.get("VERCEL"):
            base = Path("/tmp") / "storage"
        else:
            base = Path(self.upload_dir)
            if not base.is_absolute():
                base = Path(__file__).resolve().parents[2] / base
        base.mkdir(parents=True, exist_ok=True)
        return base

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
