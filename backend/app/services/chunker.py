import re
from dataclasses import dataclass
from typing import Optional

from app.services.pdf_extractor import ExtractedPage


@dataclass
class TextChunk:
    chunk_index: int
    chapter_name: Optional[str]
    page_start: int
    page_end: int
    content: str
    token_count: int


def estimate_token_count(text: str) -> int:
    return max(1, len(text.split()))


def _split_long_paragraph(paragraph: str, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]
    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        if not sentence:
            continue
        if len(sentence) > max_chars:
            if current:
                pieces.append(current.strip())
                current = ""
            for i in range(0, len(sentence), max_chars):
                pieces.append(sentence[i : i + max_chars].strip())
        elif len(current) + len(sentence) + 1 <= max_chars:
            current = f"{current} {sentence}".strip()
        else:
            if current:
                pieces.append(current.strip())
            current = sentence
    if current:
        pieces.append(current.strip())
    return pieces


def chunk_extracted_pages(
    pages: list[ExtractedPage],
    chunk_size: int = 1100,
    chunk_overlap: int = 180,
) -> list[TextChunk]:
    """
    Build chapter-aware, page-tracked overlapping chunks from extracted PDF pages.
    Flushes chunk boundaries whenever the chapter changes so citations never cross chapters.
    """
    chunks: list[TextChunk] = []
    buffer_units: list[tuple[int, Optional[str], str]] = []
    buffer_len = 0
    current_chapter: Optional[str] = None

    def flush_buffer(keep_overlap: bool) -> None:
        nonlocal buffer_units, buffer_len
        if not buffer_units:
            return
        content = "\n\n".join(unit[2] for unit in buffer_units).strip()
        if len(content) >= 25:
            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    chapter_name=buffer_units[0][1] or current_chapter,
                    page_start=buffer_units[0][0],
                    page_end=buffer_units[-1][0],
                    content=content,
                    token_count=estimate_token_count(content),
                )
            )
        if keep_overlap and chunk_overlap > 0:
            kept: list[tuple[int, Optional[str], str]] = []
            kept_len = 0
            for unit in reversed(buffer_units):
                if kept_len + len(unit[2]) <= chunk_overlap or not kept:
                    kept.insert(0, unit)
                    kept_len += len(unit[2]) + 2
                else:
                    break
            # Trim oversized single trailing unit
            if len(kept) == 1 and len(kept[0][2]) > chunk_overlap:
                pnum, chap, text = kept[0]
                kept = [(pnum, chap, text[-chunk_overlap:].lstrip())]
                kept_len = len(kept[0][2])
            buffer_units = kept
            buffer_len = kept_len
        else:
            buffer_units = []
            buffer_len = 0

    for page in pages:
        if not page.cleaned_text:
            continue

        if current_chapter is not None and page.chapter_name and page.chapter_name != current_chapter:
            flush_buffer(keep_overlap=False)
        if page.chapter_name:
            current_chapter = page.chapter_name

        paragraphs = [p.strip() for p in page.cleaned_text.split("\n\n") if p.strip()]
        for para in paragraphs:
            sub_units = _split_long_paragraph(para, chunk_size)
            for unit in sub_units:
                if buffer_len + len(unit) + 2 > chunk_size and buffer_units:
                    flush_buffer(keep_overlap=True)
                buffer_units.append((page.page_number, current_chapter, unit))
                buffer_len += len(unit) + 2

    flush_buffer(keep_overlap=False)
    return chunks
