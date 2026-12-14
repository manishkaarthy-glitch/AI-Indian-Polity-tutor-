import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pymupdf


@dataclass
class ExtractedPage:
    page_number: int
    raw_text: str
    cleaned_text: str
    chapter_name: Optional[str] = None


CHAPTER_PATTERNS = [
    re.compile(r"^(?:CHAPTER|Chapter)\s+(\d+|[IVXLCDM]+)\s*[:.\-–—]?\s*(.+)$", re.MULTILINE),
    re.compile(r"^(?:PART|Part)\s+([IVXLCDM]+)\s*[:.\-–—]\s*(.+)$", re.MULTILINE),
]

NOISE_LINE_PATTERNS = [
    re.compile(r"^\s*\d+\s*$"),  # standalone page number line
    re.compile(r"^\s*(?:Indian Polity|M\.?\s*Laxmikanth)\s*\d*\s*$", re.IGNORECASE),
]


def validate_pdf_bytes(content: bytes, max_bytes: int) -> None:
    if not content:
        raise ValueError("Uploaded file is empty.")
    if len(content) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"File exceeds maximum allowed size of {max_mb} MB.")
    if not content[:5].startswith(b"%PDF-"):
        raise ValueError("Invalid PDF file. Only genuine PDF documents are accepted.")


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def clean_extracted_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\x00", "")
    # Rejoin words broken across line endings with hyphens
    text = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", text)
    lines = text.splitlines()
    cleaned_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            cleaned_lines.append("")
            continue
        if any(pat.match(stripped) for pat in NOISE_LINE_PATTERNS):
            continue
        # Collapse excessive internal spaces
        cleaned_lines.append(re.sub(r"[ \t]{2,}", " ", stripped))

    merged = "\n".join(cleaned_lines)
    # Collapse 3+ consecutive newlines to paragraph break
    merged = re.sub(r"\n{3,}", "\n\n", merged)
    return merged.strip()


def _build_toc_chapter_map(doc: pymupdf.Document) -> dict[int, str]:
    """Map page numbers to chapter titles using PDF bookmarks/TOC when present."""
    toc_map: dict[int, str] = {}
    try:
        toc = doc.get_toc(simple=True)
    except Exception:
        return toc_map

    for level, title, page_num in toc:
        if page_num and page_num > 0 and level <= 2:
            clean_title = re.sub(r"\s+", " ", (title or "").strip())
            if clean_title and len(clean_title) <= 180:
                toc_map[page_num] = clean_title
    return toc_map


def _detect_heading_in_text(text: str) -> Optional[str]:
    lines = [l.strip() for l in text.splitlines()[:12] if l.strip()]
    top_slice = "\n".join(lines)
    for pattern in CHAPTER_PATTERNS:
        match = pattern.search(top_slice)
        if match:
            title = re.sub(r"\s+", " ", match.group(0).strip())
            if 5 <= len(title) <= 160:
                return title
    # Handle split-line headings like "CHAPTER 8" followed by "Fundamental Rights"
    for idx, line in enumerate(lines[:6]):
        m = re.match(r"^(?:CHAPTER|Chapter)\s+(\d+|[IVXLCDM]+)\s*$", line)
        if m and idx + 1 < len(lines):
            combined = f"Chapter {m.group(1)}: {lines[idx + 1]}"
            if 5 <= len(combined) <= 160:
                return combined
    return None


def extract_pdf_pages(pdf_path: Path) -> list[ExtractedPage]:
    """Extract and clean text page-by-page while propagating chapter metadata."""
    pages: list[ExtractedPage] = []
    with pymupdf.open(str(pdf_path)) as doc:
        toc_map = _build_toc_chapter_map(doc)
        current_chapter: Optional[str] = None

        for index in range(len(doc)):
            page_num = index + 1
            if page_num in toc_map:
                current_chapter = toc_map[page_num]

            page = doc[index]
            raw_text = page.get_text("text") or ""
            cleaned = clean_extracted_text(raw_text)

            detected = _detect_heading_in_text(cleaned)
            if detected and page_num not in toc_map:
                current_chapter = detected

            pages.append(
                ExtractedPage(
                    page_number=page_num,
                    raw_text=raw_text,
                    cleaned_text=cleaned,
                    chapter_name=current_chapter,
                )
            )
    return pages
