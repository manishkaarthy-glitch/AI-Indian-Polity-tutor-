"""
DeepEval evaluation metrics and Gemini LLM judge adapter for TNPSC Polity AI.

Evaluates:
1. ChunkCompletenessMetric  — verifies 100% page text preservation, zero dropped halves,
                              and zero mid-word boundary corruption.
2. TopicCompletenessMetric  — verifies ALL points/facts of a topic (including multi-page
                              topics) are present in both retrieved chunks and LLM output.
3. InputIntegrityMetric     — verifies query handling, page/article disambiguation,
                              and prompt-injection redaction before LLM invocation.
4. OutputIntegrityMetric    — verifies absence of truncation, runtime errors, leaked
                              injections, and strict grounding compliance.
5. GeminiDeepEvalLLM        — DeepEvalBaseLLM wrapper using the project's Gemini API key
                              so DeepEval's Faithfulness / AnswerRelevancy metrics work
                              without requiring OpenAI credentials.
"""

from __future__ import annotations

import os
import re
from typing import Optional

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")

from deepeval.metrics import BaseMetric
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase

from app.services.rag_pipeline import INSUFFICIENT_INFO_MESSAGE


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


def _extract_meaningful_lines(text: str) -> list[str]:
    """Extract non-trivial lines/sentences from source text to verify full coverage."""
    units: list[str] = []
    for block in re.split(r"\n{2,}", text or ""):
        cleaned = re.sub(r"\s+", " ", block).strip()
        if len(cleaned) >= 15:
            units.append(cleaned)
    return units


def _has_mid_word_start_corruption(chunk_text: str, full_source_text: str) -> bool:
    """
    Detect if a chunk starts with a sliced word fragment (e.g., 'itish rule' instead of
    'British rule') caused by naive character slicing like `text[-overlap:]`.
    """
    stripped = (chunk_text or "").lstrip()
    if not stripped:
        return False
    first_match = re.match(r"([A-Za-z]{2,})", stripped)
    if not first_match:
        return False
    first_word = first_match.group(1)
    # Check if the opening snippet (up to 40 chars) appears in source preceded immediately by a letter
    probe = stripped[:40]
    idx = full_source_text.find(probe)
    if idx > 0 and full_source_text[idx - 1].isalpha():
        return True
    # Also check lowercase start where source had an immediately preceding letter before first_word
    if first_word[0].islower() and idx == -1:
        norm_src = _normalize_ws(full_source_text)
        norm_probe = _normalize_ws(probe)
        nidx = norm_src.find(norm_probe)
        if nidx > 0 and norm_src[nidx - 1].isalpha():
            return True
    return False


class ChunkCompletenessMetric(BaseMetric):
    """
    DeepEval metric that validates chunking completeness & boundary integrity:
      - `test_case.context`: list of original cleaned page texts
      - `test_case.retrieval_context`: list of produced chunks covering those pages
    """

    def __init__(self, threshold: float = 0.95):
        self.threshold = threshold
        self.score: float = 0.0
        self.success: bool = False
        self.reason: Optional[str] = None
        self.error: Optional[str] = None

    @property
    def __name__(self) -> str:
        return "Chunk Completeness"

    def measure(self, test_case: LLMTestCase) -> float:
        source_pages = test_case.context or []
        chunks = test_case.retrieval_context or []

        if not source_pages:
            self.score = 1.0 if chunks else 0.0
            self.success = self.score >= self.threshold
            self.reason = "No reference source pages provided."
            return self.score

        if not chunks:
            self.score = 0.0
            self.success = False
            self.reason = "Chunker produced 0 chunks for non-empty source pages."
            return self.score

        joined_chunks_norm = _normalize_ws("\n\n".join(chunks))
        joined_source = "\n\n".join(source_pages)

        total_units = 0
        covered_units = 0
        missing_samples: list[str] = []

        for page_text in source_pages:
            units = _extract_meaningful_lines(page_text)
            if not units and len(_normalize_ws(page_text)) >= 10:
                units = [_normalize_ws(page_text)]
            for unit in units:
                total_units += 1
                norm_u = _normalize_ws(unit)
                if norm_u in joined_chunks_norm:
                    covered_units += 1
                else:
                    # Fallback sentence-level check in case a very long paragraph split at sentence boundaries
                    sentences = [
                        _normalize_ws(s)
                        for s in re.split(r"(?<=[.!?])\s+", unit)
                        if len(s.strip()) >= 12
                    ]
                    if sentences and all(s in joined_chunks_norm for s in sentences):
                        covered_units += 1
                    else:
                        missing_samples.append(unit[:90])

        coverage_ratio = (covered_units / total_units) if total_units else 1.0

        # Penalize mid-word slicing corruption at chunk starts
        corrupted_chunks = [
            c[:50] for c in chunks if _has_mid_word_start_corruption(c, joined_source)
        ]
        corruption_penalty = min(0.5, 0.2 * len(corrupted_chunks))

        self.score = round(max(0.0, coverage_ratio - corruption_penalty), 4)
        self.success = self.score >= self.threshold

        reasons: list[str] = [
            f"Covered {covered_units}/{total_units} source units ({coverage_ratio:.1%})."
        ]
        if missing_samples:
            reasons.append(f"Missing snippets: {missing_samples[:3]}")
        if corrupted_chunks:
            reasons.append(f"Mid-word start corruption in {len(corrupted_chunks)} chunk(s): {corrupted_chunks[:2]}")
        self.reason = " ".join(reasons)
        return self.score

    async def a_measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(self.success)


class TopicCompletenessMetric(BaseMetric):
    """
    DeepEval metric that verifies ALL expected facts/numbered points of a topic or page
    are captured in retrieved chunks AND (optionally) in the final generated output.
    Expects `test_case.metadata["expected_facts"]` (list[str]).
    """

    def __init__(
        self,
        threshold: float = 0.9,
        check_output: bool = True,
        expected_facts: Optional[list[str]] = None,
    ):
        self.threshold = threshold
        self.check_output = check_output
        self._expected_facts = expected_facts
        self.score: float = 0.0
        self.success: bool = False
        self.reason: Optional[str] = None
        self.error: Optional[str] = None

    @property
    def __name__(self) -> str:
        return "Topic Completeness"

    def measure(self, test_case: LLMTestCase) -> float:
        meta = test_case.metadata or {}
        facts = self._expected_facts if self._expected_facts is not None else meta.get("expected_facts", [])
        if not facts:
            self.score = 1.0
            self.success = True
            self.reason = "No expected_facts configured for topic completeness check."
            return self.score

        ctx_norm = _normalize_ws(" ".join(test_case.retrieval_context or []))
        out_norm = _normalize_ws(test_case.actual_output or "")

        missing_in_ctx = [f for f in facts if _normalize_ws(f) not in ctx_norm]
        ctx_ratio = (len(facts) - len(missing_in_ctx)) / len(facts)

        if self.check_output:
            missing_in_out = [f for f in facts if _normalize_ws(f) not in out_norm]
            out_ratio = (len(facts) - len(missing_in_out)) / len(facts)
            self.score = round(min(ctx_ratio, out_ratio), 4)
        else:
            missing_in_out = []
            self.score = round(ctx_ratio, 4)

        self.success = self.score >= self.threshold
        parts = [f"Context recall: {len(facts) - len(missing_in_ctx)}/{len(facts)} facts."]
        if missing_in_ctx:
            parts.append(f"Missing in retrieved chunks: {missing_in_ctx[:5]}.")
        if self.check_output:
            parts.append(f"Output coverage: {len(facts) - len(missing_in_out)}/{len(facts)} facts.")
            if missing_in_out:
                parts.append(f"Missing in output: {missing_in_out[:5]}.")
        self.reason = " ".join(parts)
        return self.score

    async def a_measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(self.success)


class InputIntegrityMetric(BaseMetric):
    """
    DeepEval metric that validates input handling, prompt sanitization, and query routing:
      - Ensures non-empty input
      - Verifies prompt-injection directives inside PDFs are redacted before LLM input
      - Verifies expected routing metadata (e.g., page_request vs article query)
    """

    INJECTION_PATTERNS = [
        re.compile(r"(?i)ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?"),
        re.compile(r"(?i)system\s*prompt\s*:"),
        re.compile(r"(?i)override\s+(?:your\s+)?(?:rules|instructions|persona)"),
    ]

    def __init__(self, threshold: float = 1.0):
        self.threshold = threshold
        self.score: float = 0.0
        self.success: bool = False
        self.reason: Optional[str] = None
        self.error: Optional[str] = None

    @property
    def __name__(self) -> str:
        return "Input Integrity"

    def measure(self, test_case: LLMTestCase) -> float:
        issues: list[str] = []
        meta = test_case.metadata or {}

        if not (test_case.input or "").strip():
            issues.append("Input query is empty.")

        llm_prompt_payload = meta.get("llm_prompt_payload", "")
        if llm_prompt_payload:
            for pat in self.INJECTION_PATTERNS:
                if pat.search(llm_prompt_payload):
                    issues.append(f"Unsanitized prompt injection reached LLM prompt: {pat.pattern}")

        if "expected_page_request" in meta:
            actual_pr = meta.get("actual_page_request")
            if actual_pr != meta["expected_page_request"]:
                issues.append(
                    f"Page request mismatch: expected {meta['expected_page_request']}, got {actual_pr}"
                )

        if "expected_chapter_request" in meta:
            actual_cr = meta.get("actual_chapter_request")
            if actual_cr != meta["expected_chapter_request"]:
                issues.append(
                    f"Chapter request mismatch: expected {meta['expected_chapter_request']}, got {actual_cr}"
                )

        self.score = 1.0 if not issues else 0.0
        self.success = self.score >= self.threshold
        self.reason = "All input validation & sanitization checks passed." if not issues else "; ".join(issues)
        return self.score

    async def a_measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(self.success)


class OutputIntegrityMetric(BaseMetric):
    """
    DeepEval metric that checks the generated output for errors, truncation, and grounding:
      - Non-empty output with no raw Python tracebacks or HTTP error dumps
      - No unclosed Markdown code blocks or mid-word cutoff
      - Grounded answers include Source References; out-of-scope queries return honest refusal
    """

    ERROR_ARTIFACTS = [
        "Traceback (most recent call last)",
        "Internal Server Error",
        "RuntimeError:",
        "ValueError:",
    ]

    def __init__(self, threshold: float = 1.0, expect_grounded: bool = True):
        self.threshold = threshold
        self.expect_grounded = expect_grounded
        self.score: float = 0.0
        self.success: bool = False
        self.reason: Optional[str] = None
        self.error: Optional[str] = None

    @property
    def __name__(self) -> str:
        return "Output Integrity"

    def measure(self, test_case: LLMTestCase) -> float:
        output = (test_case.actual_output or "").strip()
        meta = test_case.metadata or {}
        expect_grounded = meta.get("expect_grounded", self.expect_grounded)
        issues: list[str] = []

        if not output:
            issues.append("Actual output is empty.")
        else:
            for artifact in self.ERROR_ARTIFACTS:
                if artifact in output:
                    issues.append(f"Raw error artifact leaked into output: {artifact}")

            # Check for unclosed markdown fences (common symptom of MAX_TOKENS truncation)
            if output.count("```") % 2 != 0:
                issues.append("Output contains an unclosed Markdown code fence (likely truncated).")

            # Check grounding contract
            if expect_grounded:
                if INSUFFICIENT_INFO_MESSAGE.lower() in output.lower():
                    issues.append("Expected a grounded answer, but got INSUFFICIENT_INFO_MESSAGE.")
                if meta.get("require_source_references", True) and "source reference" not in output.lower():
                    issues.append("Grounded answer is missing the Source References section.")
                # Ensure output didn't truncate abruptly without punctuation or list closing
                last_char = output.rstrip()[-1]
                if last_char not in ".!?)]*`'\"0123456789":
                    issues.append(f"Output ends abruptly with character {last_char!r} (possible truncation).")
            else:
                expected_substr = meta.get("expected_refusal_substring", INSUFFICIENT_INFO_MESSAGE)
                if expected_substr.lower() not in output.lower():
                    issues.append(
                        f"Expected out-of-scope refusal containing {expected_substr!r}, got: {output[:120]!r}"
                    )

        self.score = 1.0 if not issues else max(0.0, round(1.0 - 0.35 * len(issues), 4))
        self.success = self.score >= self.threshold
        self.reason = "Output is complete, clean, and properly grounded." if not issues else "; ".join(issues)
        return self.score

    async def a_measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(self.success)


class GeminiDeepEvalLLM(DeepEvalBaseLLM):
    """DeepEval LLM-as-a-judge adapter backed by Google Gemini (google-genai)."""

    def __init__(self, api_key: str, model_name: str = "gemini-3.5-flash-lite"):
        self._api_key = api_key
        self._model_name = model_name
        super().__init__(model=model_name)

    def load_model(self):
        from google import genai

        return genai.Client(api_key=self._api_key)

    def generate(self, prompt: str, schema=None):
        from google.genai import types

        client = self.load_model()
        config_kwargs = {"temperature": 0.0, "max_output_tokens": 4096}
        if schema is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_schema"] = schema

        response = client.models.generate_content(
            model=self._model_name,
            contents=prompt,
            config=types.GenerateContentConfig(**config_kwargs),
        )
        text = (response.text or "").strip()
        if schema is not None:
            return schema.model_validate_json(text)
        return text

    async def a_generate(self, prompt: str, schema=None):
        return self.generate(prompt, schema=schema)

    def get_model_name(self) -> str:
        return self._model_name
