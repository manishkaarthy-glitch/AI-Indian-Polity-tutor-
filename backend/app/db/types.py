import json
from typing import Any, Optional

from sqlalchemy import JSON, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator, UserDefinedType


class PgVector(UserDefinedType):
    """PostgreSQL pgvector type installed in the `extensions` schema."""

    cache_ok = True

    def __init__(self, dim: int = 768):
        self.dim = dim

    def get_col_spec(self, **kw: Any) -> str:
        return f"extensions.vector({self.dim})"


class EmbeddingVector(TypeDecorator):
    """
    Cross-dialect vector column:
    - On PostgreSQL: native `extensions.vector(dim)` (pgvector)
    - On SQLite (offline tests): JSON-encoded float array in TEXT
    """

    impl = Text
    cache_ok = True

    def __init__(self, dim: int = 768):
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PgVector(self.dim))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: Optional[list[float]], dialect):
        if value is None:
            return None
        floats = [float(v) for v in value]
        if dialect.name == "postgresql":
            return "[" + ",".join(f"{v:.8f}" for v in floats) + "]"
        return json.dumps(floats)

    def process_result_value(self, value: Any, dialect) -> Optional[list[float]]:
        if value is None:
            return None
        if isinstance(value, list):
            return [float(v) for v in value]
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                try:
                    return [float(v) for v in json.loads(stripped)]
                except Exception:
                    parts = [p.strip() for p in stripped[1:-1].split(",") if p.strip()]
                    return [float(p) for p in parts]
        return None


class JSONDict(TypeDecorator):
    """Uses JSONB on PostgreSQL and JSON on SQLite."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSON())
