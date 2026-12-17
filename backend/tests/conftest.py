import hashlib
import io
import math
import os
import re
import textwrap
from pathlib import Path

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import User
from app.db.session import get_session_factory, init_db, reset_engine
from app.providers.base import EmbeddingProvider, LLMProvider
from app.providers.factory import clear_provider_overrides, set_provider_overrides


class DeterministicSemanticTestEmbedder(EmbeddingProvider):
    """
    Fast, deterministic bag-of-terms + character-trigram projection embedder for offline
    tests. Produces genuinely high cosine similarity for semantically overlapping Polity
    topics and near-zero similarity for unrelated topics (e.g., quantum physics).
    """

    def __init__(self, dims: int = 768):
        self._dims = dims

    @property
    def dimensions(self) -> int:
        return self._dims

    def _encode(self, text: str) -> list[float]:
        vec = [0.0] * self._dims
        tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
        for tok in tokens:
            if len(tok) < 2:
                continue
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self._dims
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign * (2.0 if len(tok) > 4 else 1.0)
            # Add stemmed prefix for singular/plural matching
            if len(tok) > 5:
                stem = tok[:5]
                s_digest = hashlib.sha256(f"s:{stem}".encode("utf-8")).digest()
                s_idx = int.from_bytes(s_digest[:4], "big") % self._dims
                vec[s_idx] += 0.6

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        return [self._encode(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._encode(query)


class GroundedEchoTestLLM(LLMProvider):
    """Deterministic LLM stub that verifies context grounding & formats TNPSC answers."""

    def __init__(self):
        self.last_system_prompt = ""
        self.last_messages: list[dict[str, str]] = []

    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        self.last_system_prompt = system_prompt
        self.last_messages = messages
        latest = messages[-1]["content"]
        # Pull source metadata tags from <source_chunk ...>
        sources = re.findall(
            r'book="([^"]+)" edition="([^"]+)" chapter="([^"]+)" page="([^"]+)"', latest
        )
        chunks = re.findall(r"<source_chunk[^>]*>\n(.*?)\n</source_chunk>", latest, flags=re.S)
        joined_excerpt = " ".join(c.strip() for c in chunks[:2])[:650]
        src_lines = "\n".join(
            f"- {book} ({edition}), {chap}, Page {pg}" for book, edition, chap, pg in sources
        )

        is_table = "Markdown comparison table" in system_prompt
        table_md = (
            "\n\n| Feature | Fundamental Rights | DPSP |\n"
            "| --- | --- | --- |\n"
            "| Part | Part III | Part IV |\n"
            "| Nature | Justiciable | Non-justiciable |\n"
            if is_table
            else ""
        )
        return (
            f"**Topic:** Indian Polity Concept\n\n"
            f"**Simple Explanation:** Based strictly on the uploaded textbook material: {joined_excerpt[:240]}\n\n"
            f"**Detailed Explanation:** {joined_excerpt}{table_md}\n\n"
            f"**Important Points for TNPSC:**\n- Refer directly to the cited constitutional provisions.\n\n"
            f"**Source References:**\n{src_lines}"
        )


def make_pdf_bytes(pages_text: list[str]) -> bytes:
    """Create a real, valid multi-page PDF in memory using ReportLab."""
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=letter)
    for page_content in pages_text:
        text_obj = pdf.beginText(40, 750)
        text_obj.setFont("Helvetica", 10)
        for line in page_content.splitlines():
            if not line.strip():
                text_obj.textLine("")
                continue
            for wrapped in textwrap.wrap(line, width=92, break_long_words=False):
                text_obj.textLine(wrapped)
        pdf.drawText(text_obj)
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "test_polity.db"
    upload_dir = tmp_path / "uploads"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-for-pytest-only-32chars!")
    monkeypatch.setenv("ADMIN_EMAIL", "admin@tnpscpolity.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass!123")
    monkeypatch.setenv("TEXTBOOK_MIN_SIMILARITY", "0.18")
    monkeypatch.setenv("PYQ_MIN_SIMILARITY", "0.18")

    get_settings.cache_clear()
    reset_engine()
    init_db()

    embedder = DeterministicSemanticTestEmbedder(dims=768)
    llm = GroundedEchoTestLLM()
    set_provider_overrides(embedding_provider=embedder, llm_provider=llm)

    # Create a non-admin student account to verify backend RBAC rejection (403)
    db = get_session_factory()()
    student = User(
        email="student@tnpscpolity.com",
        full_name="Test Student",
        password_hash=hash_password("StudentPass!123"),
        role="student",
        is_active=True,
    )
    db.add(student)
    db.commit()
    db.close()

    from app.main import app

    client = TestClient(app)
    yield {"client": client, "llm": llm, "embedder": embedder, "tmp_path": tmp_path}

    clear_provider_overrides()
    reset_engine()
    get_settings.cache_clear()
