from types import SimpleNamespace

from app.services.chunker import chunk_extracted_pages, semantic_split_paragraphs
from app.services.pdf_extractor import ExtractedPage
from app.services.rag_pipeline import (
    _build_system_prompt,
    _detect_response_style,
    build_contextual_search_query,
    classify_followup_intent,
)


def _msg(role: str, content: str):
    return SimpleNamespace(role=role, content=content)


def test_memory_style_elaboration_followup_anchors_to_previous_topic():
    history = [
        _msg("user", "Explain the reorganisation of states"),
        _msg("assistant", "The reorganisation of states began with the Dhar Commission..."),
    ]
    followup = "explain the concepts in detail and in a more simple version"

    assert classify_followup_intent(followup, history) == "style_elaboration"
    rewritten = build_contextual_search_query(followup, history)
    assert rewritten == "Explain the reorganisation of states"

    _, _, _, wants_simple_detailed = _detect_response_style(followup)
    assert wants_simple_detailed is True
    prompt = _build_system_prompt(False, False, False, wants_simple_detailed=True)
    assert "DETAILED + SIMPLE EXPLANATION MODE" in prompt


def test_memory_standalone_new_topic_does_not_pollute_search_query():
    history = [
        _msg("user", "Explain the reorganisation of states"),
        _msg("assistant", "The reorganisation of states began with the Dhar Commission..."),
    ]
    new_q = "list the first 20 articles"

    assert classify_followup_intent(new_q, history) == "standalone_new_topic"
    rewritten = build_contextual_search_query(new_q, history)
    assert rewritten == "list the first 20 articles"
    assert "reorganisation" not in rewritten.lower()


def test_memory_pronoun_followup_retains_anchor():
    history = [
        _msg("user", "Explain Fundamental Rights"),
        _msg("assistant", "Fundamental Rights are in Part III..."),
    ]
    followup = "what are its exceptions?"

    assert classify_followup_intent(followup, history) == "contextual_followup"
    rewritten = build_contextual_search_query(followup, history)
    assert "Fundamental Rights" in rewritten
    assert "exceptions" in rewritten


def test_semantic_split_paragraphs_splits_at_topic_shift():
    paragraphs = [
        "Dhar Commission examined linguistic reorganisation of states in 1948. " * 4,
        "Fazl Ali Commission recommended creation of 16 states and 3 union territories. " * 4,
        "Fundamental Rights under Part III include Right to Equality under Articles 14 to 18. " * 4,
        "Article 32 provides constitutional remedies including Habeas Corpus and Mandamus. " * 4,
    ]

    # Deterministic topic vectors: first 2 paragraphs on Topic A [1, 0], last 2 on Topic B [0, 1]
    def mock_embed(texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            if "commission" in t.lower() or "reorganisation" in t.lower():
                out.append([1.0, 0.0])
            else:
                out.append([0.0, 1.0])
        return out

    groups = semantic_split_paragraphs(
        paragraphs,
        mock_embed,
        max_chars=1000,
        similarity_threshold=0.62,
    )
    assert len(groups) == 2
    assert len(groups[0]) == 2
    assert len(groups[1]) == 2
    assert "Dhar Commission" in groups[0][0]
    assert "Fundamental Rights" in groups[1][0]


def test_chunk_extracted_pages_uses_semantic_splitting_on_oversized_page():
    long_text = "\n\n".join(
        [
            "Dhar Commission examined linguistic reorganisation of states in 1948. " * 8,
            "Fazl Ali Commission recommended linguistic states in 1955. " * 8,
            "Fundamental Rights under Part III guarantee Right to Equality in Articles 14 to 18. " * 8,
            "Article 32 grants constitutional remedies including Habeas Corpus and Mandamus. " * 8,
        ]
    )
    page = ExtractedPage(
        page_number=97,
        raw_text=long_text,
        cleaned_text=long_text,
        chapter_name="Chapter 6: Union and Its Territory",
        topic_headings=[],
    )

    def mock_embed(texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] if "commission" in t.lower() else [0.0, 1.0] for t in texts]

    chunks = chunk_extracted_pages(
        [page],
        chunk_size=1200,
        chunk_overlap=100,
        embed_fn=mock_embed,
        semantic_threshold=0.62,
    )
    assert len(chunks) >= 2
    assert "Dhar Commission" in chunks[0].content
    assert "Fundamental Rights" not in chunks[0].content
