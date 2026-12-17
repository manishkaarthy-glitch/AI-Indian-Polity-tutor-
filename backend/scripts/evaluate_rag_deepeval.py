"""
CLI DeepEval Evaluation Runner for TNPSC Polity AI.

Usage:
    # Fast deterministic chunking + input/output integrity audit (offline, zero API cost):
    python scripts/evaluate_rag_deepeval.py

    # Full live evaluation with Gemini + DeepEval LLM-as-a-Judge (Faithfulness & AnswerRelevancy):
    python scripts/evaluate_rag_deepeval.py --live-llm
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from deepeval.test_case import LLMTestCase

from app.core.config import get_settings
from app.evaluation.deepeval_metrics import (
    ChunkCompletenessMetric,
    GeminiDeepEvalLLM,
    InputIntegrityMetric,
    OutputIntegrityMetric,
    TopicCompletenessMetric,
)
from app.services.chunker import chunk_extracted_pages
from app.services.pdf_extractor import extract_pdf_pages
from app.services.search_service import extract_page_request


def evaluate_pdf_chunking(pdf_path: Path) -> bool:
    settings = get_settings()
    print(f"\n[1/2] Auditing PDF chunking with DeepEval on: {pdf_path.name}")
    pages = extract_pdf_pages(pdf_path)
    chunks = chunk_extracted_pages(
        pages,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    non_empty = [p for p in pages if len((p.cleaned_text or "").strip()) >= 10]
    complete_pages = sum(1 for c in chunks if c.is_complete_page)

    print(
        f"  Pages: {len(pages)} total | {len(non_empty)} non-empty | "
        f"{len(chunks)} chunks | {complete_pages} complete single-page chunks "
        f"(chunk_size={settings.chunk_size}, overlap={settings.chunk_overlap})"
    )

    page_map = {p.page_number: p for p in pages}
    chunk_by_page = {c.page_start: c for c in chunks}
    spot_pages = [p for p in (25, 26, 27, 85, 127, 128, 174, 198, 276) if p in chunk_by_page]

    tc = LLMTestCase(
        input="Chunk all pages completely without dropping the second half of any page or topic.",
        actual_output="\n\n".join(chunk_by_page[p].content for p in spot_pages),
        context=[page_map[p].cleaned_text for p in spot_pages],
        retrieval_context=[chunk_by_page[p].content for p in spot_pages],
    )
    metric = ChunkCompletenessMetric(threshold=0.98)
    metric.measure(tc)
    status = "PASS" if metric.is_successful() else "FAIL"
    print(f"  DeepEval ChunkCompletenessMetric: [{status}] score={metric.score:.4f} — {metric.reason}")
    return metric.is_successful()


def evaluate_live_rag() -> bool:
    from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
    from app.db.models import ChatSession
    from app.db.session import get_session_factory
    from app.services.rag_pipeline import run_rag_query

    settings = get_settings()
    print(f"\n[2/2] Running live RAG + DeepEval LLM-as-a-Judge evaluation (model={settings.gemini_chat_model})")
    judge = GeminiDeepEvalLLM(
        api_key=settings.gemini_api_key,
        model_name=settings.gemini_chat_model,
    )
    db = get_session_factory()()
    all_ok = True
    try:
        session = ChatSession(client_id="deepeval-cli-runner", title="DeepEval Audit")
        db.add(session)
        db.commit()
        db.refresh(session)

        cases = [
            {
                "query": "Explain page 25 of Laxmikanth Indian Polity completely.",
                "expected_facts": [
                    "Regulating Act of 1773",
                    "Warren Hastings",
                    "Supreme Court",
                    "Court of Directors",
                ],
                "expect_grounded": True,
                "expected_page_request": (25, 25),
            },
            {
                "query": "Explain Features of Fundamental Rights completely.",
                "expected_facts": [
                    "justiciable",
                    "Article 32",
                    "reasonable restrictions",
                ],
                "expect_grounded": True,
                "expected_page_request": None,
            },
            {
                "query": "Explain quantum gravity and string theory.",
                "expected_facts": [],
                "expect_grounded": False,
                "expected_page_request": None,
            },
        ]

        for case in cases:
            res = run_rag_query(db, session=session, user_query=case["query"], include_pyqs=False)
            retrieval_ctx = [s.excerpt or "" for s in res.sources]
            tc = LLMTestCase(
                input=case["query"],
                actual_output=res.answer,
                retrieval_context=retrieval_ctx,
                metadata={
                    "expected_facts": case["expected_facts"],
                    "expect_grounded": case["expect_grounded"],
                    "expected_page_request": case["expected_page_request"],
                    "actual_page_request": extract_page_request(case["query"]),
                },
            )
            metrics = [
                InputIntegrityMetric(threshold=1.0),
                OutputIntegrityMetric(threshold=1.0, expect_grounded=case["expect_grounded"]),
            ]
            if case["expect_grounded"]:
                metrics.append(TopicCompletenessMetric(threshold=0.8, check_output=True))
                metrics.append(FaithfulnessMetric(threshold=0.7, model=judge, include_reason=True))
                metrics.append(AnswerRelevancyMetric(threshold=0.7, model=judge, include_reason=True))

            print(f"\n  Query: {case['query']}")
            for m in metrics:
                m.measure(tc)
                ok = m.is_successful()
                all_ok = all_ok and ok
                print(f"    - {m.__name__}: [{'PASS' if ok else 'FAIL'}] score={m.score:.4f} | {m.reason}")

        db.delete(session)
        db.commit()
    finally:
        db.close()
    return all_ok


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DeepEval chunking & RAG integrity checks.")
    parser.add_argument(
        "--pdf",
        default=None,
        help="Path to PDF to audit (defaults to first PDF in backend/storage/books).",
    )
    parser.add_argument(
        "--live-llm",
        action="store_true",
        help="Also run live RAG queries against the configured DB + Gemini with DeepEval LLM judge.",
    )
    args = parser.parse_args()

    ok = True
    if args.pdf:
        pdf_path = Path(args.pdf)
    else:
        books_dir = Path(__file__).resolve().parents[1] / "storage" / "books"
        pdfs = sorted(books_dir.glob("*.pdf"))
        pdf_path = pdfs[0] if pdfs else None

    if pdf_path and pdf_path.exists():
        ok = evaluate_pdf_chunking(pdf_path) and ok
    else:
        print("No local PDF found in backend/storage/books; skipping local PDF chunking audit.")

    if args.live_llm:
        ok = evaluate_live_rag() and ok
    else:
        print("\n[2/2] Skipping live LLM judge (pass --live-llm to run against live DB + Gemini).")

    print(f"\nOverall DeepEval Result: {'ALL PASSED' if ok else 'FAILED'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
