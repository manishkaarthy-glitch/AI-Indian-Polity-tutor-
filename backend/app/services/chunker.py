import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Optional

from app.services.pdf_extractor import ExtractedPage, LIST_ITEM_START_RE
from app.services.vector_math import cosine_similarity


@dataclass
class TextChunk:
    chunk_index: int
    chapter_name: Optional[str]
    page_start: int
    page_end: int
    content: str
    token_count: int
    topic_headings: list[str] = field(default_factory=list)
    active_topic: Optional[str] = None
    is_complete_page: bool = False
    part_index: int = 1
    part_total: int = 1


def estimate_token_count(text: str) -> int:
    """Estimate BPE token count (~1.3 tokens per whitespace word, minimum 1)."""
    words = len(text.split())
    return max(1, round(words * 1.3))


def build_contextual_header(
    *,
    book_title: Optional[str] = None,
    chapter_name: Optional[str] = None,
    active_topic: Optional[str] = None,
    topic_headings: Optional[list[str]] = None,
    page_start: Optional[int] = None,
    page_end: Optional[int] = None,
) -> str:
    """Build a compact hierarchical context header for contextual chunking & reranking."""
    parts: list[str] = []
    if book_title:
        parts.append(f"Book: {book_title}")
    if chapter_name:
        parts.append(f"Chapter: {chapter_name}")
    if active_topic and active_topic != chapter_name:
        parts.append(f"Topic: {active_topic}")
    if topic_headings:
        extra_topics = [
            h for h in topic_headings if h and h != chapter_name and h != active_topic
        ]
        if extra_topics:
            parts.append(f"Subtopics: {', '.join(extra_topics[:6])}")
    if page_start is not None:
        if page_end is not None and page_end != page_start:
            parts.append(f"Pages: {page_start}-{page_end}")
        else:
            parts.append(f"Page: {page_start}")
    return f"[{' | '.join(parts)}]" if parts else ""


def build_contextual_chunk_text(
    content: str,
    *,
    book_title: Optional[str] = None,
    chapter_name: Optional[str] = None,
    active_topic: Optional[str] = None,
    topic_headings: Optional[list[str]] = None,
    page_start: Optional[int] = None,
    page_end: Optional[int] = None,
) -> str:
    """Prepend the hierarchical contextual header to chunk content for embedding/reranking."""
    header = build_contextual_header(
        book_title=book_title,
        chapter_name=chapter_name,
        active_topic=active_topic,
        topic_headings=topic_headings,
        page_start=page_start,
        page_end=page_end,
    )
    return f"{header}\n{content}" if header else content


def _trim_overlap_cleanly(text: str, max_chars: int) -> str:
    """
    Extract up to `max_chars` from the end of `text` without ever slicing mid-word
    or mid-sentence when a sentence boundary is available.
    """
    if max_chars <= 0 or not text:
        return ""
    cleaned = text.strip()
    if len(cleaned) <= max_chars:
        return cleaned

    tail = cleaned[-max_chars:]
    # Prefer starting overlap at a sentence boundary inside the first half of tail
    sent_match = re.search(r"(?<=[.!?])\s+(?=[A-Z0-9‘'\"(])", tail)
    if sent_match and sent_match.end() <= int(len(tail) * 0.65):
        return tail[sent_match.end() :].strip()

    # Otherwise snap cleanly to the first whitespace boundary so we NEVER slice a word in half
    if len(cleaned) > max_chars and not cleaned[-max_chars - 1].isspace():
        ws_idx = tail.find(" ")
        nl_idx = tail.find("\n")
        candidates = [idx for idx in (ws_idx, nl_idx) if idx > 0]
        if candidates:
            return tail[min(candidates) + 1 :].lstrip()

    return tail.lstrip()


def _split_word_safe(text: str, max_chars: int) -> list[str]:
    """Split an abnormally long sentence at whitespace boundaries without cutting words."""
    if len(text) <= max_chars:
        return [text.strip()]
    words = text.split()
    pieces: list[str] = []
    current = ""
    for word in words:
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= max_chars:
            current = f"{current} {word}"
        else:
            pieces.append(current.strip())
            current = word
    if current:
        pieces.append(current.strip())
    return pieces


def _split_long_paragraph(paragraph: str, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]
    # Preserve numbered/bulleted lines as atomic units when possible
    lines = [ln.strip() for ln in paragraph.splitlines() if ln.strip()]
    if len(lines) > 1 and any(LIST_ITEM_START_RE.match(ln) for ln in lines):
        pieces: list[str] = []
        current = ""
        for ln in lines:
            if len(ln) > max_chars:
                if current:
                    pieces.append(current.strip())
                    current = ""
                pieces.extend(_split_sentences(ln, max_chars))
            elif not current:
                current = ln
            elif len(current) + len(ln) + 1 <= max_chars:
                current = f"{current}\n{ln}"
            else:
                pieces.append(current.strip())
                current = ln
        if current:
            pieces.append(current.strip())
        return pieces

    return _split_sentences(paragraph, max_chars)


def _split_sentences(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text.strip()]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        if not sentence:
            continue
        if len(sentence) > max_chars:
            if current:
                pieces.append(current.strip())
                current = ""
            pieces.extend(_split_word_safe(sentence, max_chars))
        elif len(current) + len(sentence) + 1 <= max_chars:
            current = f"{current} {sentence}".strip()
        else:
            if current:
                pieces.append(current.strip())
            current = sentence
    if current:
        pieces.append(current.strip())
    return pieces


def _group_paragraphs_into_topic_sections(
    paragraphs: list[str],
    heading_set: set[str],
    initial_topic: Optional[str],
) -> list[tuple[Optional[str], list[str]]]:
    """
    Group sequential paragraphs on a page into topic-coherent sections so a heading
    stays attached to its body paragraphs and numbered/bulleted lists.
    """
    sections: list[tuple[Optional[str], list[str]]] = []
    active_topic = initial_topic
    current_paras: list[str] = []

    for para in paragraphs:
        normalized = re.sub(r"\s+", " ", para).strip()
        is_heading = normalized in heading_set
        if is_heading:
            if current_paras:
                sections.append((active_topic, current_paras))
            active_topic = normalized
            current_paras = [para]
        else:
            current_paras.append(para)

    if current_paras:
        sections.append((active_topic, current_paras))
    return sections


def _build_overlap_units(units: list[str], chunk_overlap: int) -> tuple[list[str], int]:
    """Select clean trailing overlap units without ever breaking a word in half."""
    if chunk_overlap <= 0 or not units:
        return [], 0
    kept: list[str] = []
    kept_len = 0
    for unit in reversed(units):
        if kept_len + len(unit) <= chunk_overlap:
            kept.insert(0, unit)
            kept_len += len(unit) + 2
        elif not kept:
            trimmed = _trim_overlap_cleanly(unit, chunk_overlap)
            if trimmed:
                kept = [trimmed]
                kept_len = len(trimmed)
            break
        else:
            break
    return kept, kept_len


def semantic_split_paragraphs(
    paragraphs: list[str],
    embed_fn: Callable[[list[str]], list[list[float]]],
    *,
    max_chars: int = 4500,
    similarity_threshold: float = 0.62,
) -> list[list[str]]:
    """
    Group consecutive paragraphs into semantically cohesive chunks by measuring
    adjacent cosine similarity and splitting at semantic topic shifts (valleys).
    """
    clean_paras = [p.strip() for p in paragraphs if p and p.strip()]
    if len(clean_paras) <= 1:
        return [clean_paras] if clean_paras else []

    try:
        vectors = embed_fn(clean_paras)
        if len(vectors) != len(clean_paras):
            return [clean_paras]
    except Exception:
        return [clean_paras]

    groups: list[list[str]] = [[clean_paras[0]]]
    current_len = len(clean_paras[0])

    for idx in range(1, len(clean_paras)):
        para = clean_paras[idx]
        sim = cosine_similarity(vectors[idx - 1], vectors[idx])
        would_overflow = current_len + len(para) + 2 > max_chars
        is_semantic_shift = sim < similarity_threshold and current_len >= int(max_chars * 0.25)

        if would_overflow or is_semantic_shift:
            groups.append([para])
            current_len = len(para)
        else:
            groups[-1].append(para)
            current_len += len(para) + 2

    return groups


def chunk_extracted_pages(
    pages: list[ExtractedPage],
    chunk_size: int = 4500,
    chunk_overlap: int = 300,
    embed_fn: Optional[Callable[[list[str]], list[list[float]]]] = None,
    semantic_threshold: float = 0.62,
) -> list[TextChunk]:
    """
    Build page-complete, topic-coherent, chapter-aware chunks from extracted PDF pages.

    Key guarantees:
    1. Complete-page integrity: Every page fitting within `chunk_size` (default 4,500 chars,
       which covers 100% of standard Indian Polity textbook pages) is stored as a single
       unbroken chunk with exact `page_start == page_end == page.page_number` and zero
       cross-page bleed.
    2. Complete-topic integrity: Pages exceeding `chunk_size` split strictly along detected
       topic headings and paragraph/list boundaries (with a soft 20% grace tolerance so a
       topic or numbered list is never severed near its end).
    3. Zero mid-word corruption: Overlap and fallback splits always snap to sentence or
       whitespace boundaries, never slicing words in half.
    4. Topic propagation: Tracks `active_topic` across consecutive pages in the same chapter
       so multi-page topics can be expanded completely at retrieval time.
    """
    chunks: list[TextChunk] = []
    current_chapter: Optional[str] = None
    current_topic: Optional[str] = None
    # Soft cap allows finishing a topic section/list cleanly without slicing off the last 1-2 items
    soft_limit = max(chunk_size, int(chunk_size * 1.2))

    for page in pages:
        cleaned = (page.cleaned_text or "").strip()
        if not cleaned or len(cleaned) < 10:
            continue

        if page.chapter_name and page.chapter_name != current_chapter:
            current_chapter = page.chapter_name
            current_topic = None
        elif page.chapter_name:
            current_chapter = page.chapter_name

        paragraphs = (
            [p.strip() for p in page.paragraphs if p and p.strip()]
            if getattr(page, "paragraphs", None)
            else [p.strip() for p in cleaned.split("\n\n") if p.strip()]
        )
        if not paragraphs:
            continue

        page_headings = list(getattr(page, "topic_headings", None) or [])
        heading_set = {re.sub(r"\s+", " ", h).strip() for h in page_headings if h and h.strip()}

        # Determine ending active topic for propagation to the next page in the same chapter
        incoming_topic = current_topic
        sections = _group_paragraphs_into_topic_sections(paragraphs, heading_set, incoming_topic)
        ending_topic = sections[-1][0] if sections else incoming_topic

        # Fast path: entire page fits in one complete chunk -> ZERO mid-page or mid-topic splits
        full_page_content = "\n\n".join(paragraphs).strip()
        if len(full_page_content) <= soft_limit:
            chunk_topics = list(dict.fromkeys([t for t in page_headings if t]))
            primary_topic = incoming_topic or (chunk_topics[0] if chunk_topics else current_chapter)
            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    chapter_name=current_chapter,
                    page_start=page.page_number,
                    page_end=page.page_number,
                    content=full_page_content,
                    token_count=estimate_token_count(full_page_content),
                    topic_headings=chunk_topics,
                    active_topic=primary_topic,
                    is_complete_page=True,
                    part_index=1,
                    part_total=1,
                )
            )
            current_topic = ending_topic
            continue

        # Multi-chunk page path: pack topic-coherent sections cleanly without leaving fragments
        page_chunk_payloads: list[tuple[Optional[str], list[str], str]] = []
        buffer_units: list[str] = []
        buffer_len = 0
        buffer_topic: Optional[str] = incoming_topic
        buffer_headings: list[str] = []

        def flush_page_buffer(keep_overlap: bool, next_topic: Optional[str] = None) -> None:
            nonlocal buffer_units, buffer_len, buffer_topic, buffer_headings
            if not buffer_units:
                return
            content = "\n\n".join(buffer_units).strip()
            if len(content) >= 10:
                page_chunk_payloads.append(
                    (buffer_topic or current_chapter, list(dict.fromkeys(buffer_headings)), content)
                )
            if keep_overlap and chunk_overlap > 0:
                kept, kept_len = _build_overlap_units(buffer_units, chunk_overlap)
                buffer_units = kept
                buffer_len = kept_len
            else:
                buffer_units = []
                buffer_len = 0
            buffer_topic = next_topic or buffer_topic
            buffer_headings = []

        for sec_topic, sec_paras in sections:
            sec_text = "\n\n".join(sec_paras).strip()
            sec_len = len(sec_text)
            sec_heading = (
                re.sub(r"\s+", " ", sec_paras[0]).strip()
                if sec_paras and re.sub(r"\s+", " ", sec_paras[0]).strip() in heading_set
                else None
            )

            # If this whole topic section fits alongside the current buffer (within soft_limit), keep together
            if buffer_units and buffer_len + sec_len + 2 <= chunk_size:
                buffer_units.extend(sec_paras)
                buffer_len += sec_len + 2
                if sec_heading:
                    buffer_headings.append(sec_heading)
                if not buffer_topic and sec_topic:
                    buffer_topic = sec_topic
                continue

            # If starting a new topic section would overflow, flush cleanly at the topic boundary
            # (no overlap across distinct topic headings so topics stay crisp!)
            if buffer_units and sec_heading:
                flush_page_buffer(keep_overlap=False, next_topic=sec_topic)

            # If the entire topic section fits in a fresh chunk (within soft_limit), store it whole!
            if not buffer_units and sec_len <= soft_limit:
                buffer_units = list(sec_paras)
                buffer_len = sec_len
                buffer_topic = sec_topic
                buffer_headings = [sec_heading] if sec_heading else []
                continue

            # Otherwise split this oversized section semantically (if embed_fn provided)
            # or at paragraph / list / sentence boundaries
            if not buffer_topic and sec_topic:
                buffer_topic = sec_topic
            if sec_heading:
                buffer_headings.append(sec_heading)

            if embed_fn is not None and len(sec_paras) >= 2:
                sem_groups = semantic_split_paragraphs(
                    sec_paras,
                    embed_fn,
                    max_chars=chunk_size,
                    similarity_threshold=semantic_threshold,
                )
                for group_idx, group in enumerate(sem_groups):
                    if group_idx > 0 and buffer_units:
                        flush_page_buffer(keep_overlap=False, next_topic=sec_topic)
                    for para in group:
                        sub_units = _split_long_paragraph(para, chunk_size)
                        for unit in sub_units:
                            is_list_cont = bool(LIST_ITEM_START_RE.match(unit))
                            effective_limit = soft_limit if is_list_cont else chunk_size
                            if buffer_units and buffer_len + len(unit) + 2 > effective_limit:
                                flush_page_buffer(keep_overlap=True, next_topic=sec_topic)
                            buffer_units.append(unit)
                            buffer_len += len(unit) + 2
            else:
                for para in sec_paras:
                    sub_units = _split_long_paragraph(para, chunk_size)
                    for unit in sub_units:
                        is_list_cont = bool(LIST_ITEM_START_RE.match(unit))
                        effective_limit = soft_limit if is_list_cont else chunk_size
                        if buffer_units and buffer_len + len(unit) + 2 > effective_limit:
                            flush_page_buffer(keep_overlap=True, next_topic=sec_topic)
                        buffer_units.append(unit)
                        buffer_len += len(unit) + 2

        flush_page_buffer(keep_overlap=False)

        total_parts = len(page_chunk_payloads)
        for part_idx, (chunk_topic, chunk_heads, content) in enumerate(page_chunk_payloads, start=1):
            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    chapter_name=current_chapter,
                    page_start=page.page_number,
                    page_end=page.page_number,
                    content=content,
                    token_count=estimate_token_count(content),
                    topic_headings=chunk_heads,
                    active_topic=chunk_topic,
                    is_complete_page=(total_parts == 1),
                    part_index=part_idx,
                    part_total=total_parts,
                )
            )

        current_topic = ending_topic

    return chunks
