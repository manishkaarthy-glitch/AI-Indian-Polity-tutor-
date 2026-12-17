import hashlib
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pymupdf


@dataclass
class ExtractedPage:
    page_number: int
    raw_text: str
    cleaned_text: str
    chapter_name: Optional[str] = None
    topic_headings: list[str] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)


CHAPTER_PATTERNS = [
    re.compile(r"^(?:CHAPTER|Chapter)\s+(\d+|[IVXLCDM]+)\s*[:.\-–—]?\s*(.+)$", re.MULTILINE),
    re.compile(r"^(?:PART|Part)\s+([IVXLCDM]+)\s*[:.\-–—]\s*([A-Za-z][A-Za-z0-9\s,&'()\-–—]{2,70})$", re.MULTILINE),
]

NOISE_LINE_PATTERNS = [
    re.compile(r"^\s*(?:Indian Polity|M\.?\s*Laxmikanth)\s*\d*\s*$", re.IGNORECASE),
]

STANDALONE_INT_RE = re.compile(r"^\s*\d{1,4}\s*$")

LIST_ITEM_START_RE = re.compile(
    r"^(?:\d{1,3}[.)]\s+|[(\[]?[a-zivx]{1,4}[)\]]\s+|[•●▪◦\-–—]\s+)",
    re.IGNORECASE,
)

TOPIC_TEXT_HEADING_RE = re.compile(
    r"^(?:(?:CHAPTER|Chapter)\s+\d+|(?:Article|Articles)\s+\d+[A-Z]?(?:\s*[-–—to]+\s*\d+[A-Z]?)?|"
    r"[A-Z][A-Z0-9\s,&'()\-–—]{4,90})$"
)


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


def _rejoin_hyphenated_breaks(text: str) -> str:
    # Rejoin broken lowercase word wraps: "organisa-\ntion" -> "organisation"
    text = re.sub(r"([A-Za-z])-\s*\n\s*([a-z])", r"\1\2", text)
    # Rejoin capitalized compound wraps cleanly: "Governor-\nGeneral" -> "Governor-General"
    text = re.sub(r"([A-Za-z])-\s*\n\s*([A-Z])", r"\1-\2", text)
    return text


def clean_extracted_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\x00", "")
    text = _rejoin_hyphenated_breaks(text)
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


def _clean_block_text(raw_block: str) -> str:
    """Clean a single PDF layout block while preserving intentional list/line structure."""
    if not raw_block:
        return ""
    text = raw_block.replace("\x00", "")
    text = _rejoin_hyphenated_breaks(text)
    raw_lines = [re.sub(r"[ \t]{2,}", " ", ln.strip()) for ln in text.splitlines()]
    lines = [ln for ln in raw_lines if ln and not any(pat.match(ln) for pat in NOISE_LINE_PATTERNS)]
    if not lines:
        return ""
    if len(lines) == 1:
        return lines[0]

    # Join soft-wrapped prose lines within the same paragraph block, but preserve
    # hard line breaks before list items or sub-headings so structure stays crisp.
    merged_lines: list[str] = [lines[0]]
    for ln in lines[1:]:
        prev = merged_lines[-1]
        if LIST_ITEM_START_RE.match(ln) or prev.endswith(":"):
            merged_lines.append(ln)
        elif prev.endswith("-") and len(prev) >= 2 and prev[-2].isalpha():
            # Compound hyphenated word wrapped without newline already handled above,
            # but handle trailing hyphen cleanly if still present.
            merged_lines[-1] = f"{prev}{ln}"
        else:
            merged_lines[-1] = f"{prev} {ln}"
    return "\n".join(merged_lines).strip()


def _is_topic_heading_block(text: str, *, is_bold_or_large: bool) -> bool:
    """Identify chapter/section/topic headings without misclassifying body sentences or drop caps."""
    single_line = re.sub(r"\s+", " ", text).strip()
    if len(single_line) < 3 or len(single_line) > 140:
        return False
    if "\n" in text:
        return False
    if any(pat.match(single_line) for pat in NOISE_LINE_PATTERNS):
        return False
    if LIST_ITEM_START_RE.match(single_line):
        return False
    # Exclude sentences or intro prompts ending in period/colon/semicolon/comma
    if single_line[-1] in ".,;:?!":
        return False
    if is_bold_or_large:
        return True
    if TOPIC_TEXT_HEADING_RE.match(single_line) and any(ch.isalpha() for ch in single_line):
        return True
    return False


def _is_margin_page_number(
    text: str,
    bbox: tuple[float, float, float, float],
    page_height: float,
    page_num: int,
) -> bool:
    """
    Only strip standalone integers that sit in the extreme top/bottom page margin
    (header/footer page numbers), NEVER table values, years, seat counts, or article numbers.
    """
    stripped = (text or "").strip()
    if not STANDALONE_INT_RE.match(stripped):
        return False
    if page_height <= 0:
        return False
    y0, y1 = bbox[1], bbox[3]
    in_top_margin = y1 <= page_height * 0.06
    in_bottom_margin = y0 >= page_height * 0.93
    if not (in_top_margin or in_bottom_margin):
        return False
    val = int(stripped)
    # Strip ONLY if it matches the exact PDF page number in the extreme header/footer margin
    return val == page_num


def _extract_structured_page_content(
    page: pymupdf.Page,
    raw_text: str,
    page_num: int = 0,
) -> tuple[str, list[str], list[str]]:
    """
    Extract layout-aware paragraphs and topic headings from a PDF page using PyMuPDF dict blocks.
    Guarantees zero text loss by preserving every table cell, year, article number, and line.
    """
    try:
        page_dict = page.get_text("dict", sort=True)
    except Exception:
        cleaned = clean_extracted_text(raw_text)
        paras = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
        return cleaned, paras, []

    page_height = float(page.rect.height) if getattr(page, "rect", None) else 0.0
    blocks = [b for b in page_dict.get("blocks", []) if b.get("type") == 0 and b.get("lines")]
    if not blocks:
        cleaned = clean_extracted_text(raw_text)
        paras = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
        return cleaned, paras, []

    # Estimate dominant body font size on the page
    span_sizes: list[float] = []
    for blk in blocks:
        for ln in blk.get("lines", []):
            for sp in ln.get("spans", []):
                txt = (sp.get("text") or "").strip()
                if len(txt) >= 3 and sp.get("size"):
                    span_sizes.append(float(sp["size"]))
    body_size = statistics.median(span_sizes) if span_sizes else 11.0

    paragraphs: list[str] = []
    topic_headings: list[str] = []

    for blk in blocks:
        blk_lines: list[str] = []
        total_alpha = 0
        bold_or_large_alpha = 0

        for ln in blk.get("lines", []):
            parts: list[str] = []
            for sp in ln.get("spans", []):
                stext = sp.get("text") or ""
                if not stext:
                    continue
                parts.append(stext)
                alpha_count = sum(1 for ch in stext if ch.isalpha())
                total_alpha += alpha_count
                flags = int(sp.get("flags", 0))
                size = float(sp.get("size", body_size))
                is_bold = bool(flags & 16)
                is_italic = bool(flags & 2)
                is_large = size >= body_size + 1.5
                # Treat bold-non-italic or larger-than-body text as heading styling
                if (is_bold and not is_italic) or is_large:
                    bold_or_large_alpha += alpha_count
            line_text = "".join(parts).strip()
            if line_text:
                blk_lines.append(line_text)

        if not blk_lines:
            continue

        cleaned_block = _clean_block_text("\n".join(blk_lines))
        if not cleaned_block:
            continue

        # Strip ONLY true header/footer page numbers in extreme page margins
        bbox = tuple(blk.get("bbox", (0.0, 0.0, 0.0, 0.0)))
        if page_num > 0 and _is_margin_page_number(cleaned_block, bbox, page_height, page_num):
            continue

        # Handle synthetic single-block PDFs (e.g., ReportLab beginText) that put the whole page
        # into one block with blank lines separating paragraphs.
        if len(blocks) == 1 and "\n\n" in clean_extracted_text(raw_text):
            fallback_cleaned = clean_extracted_text(raw_text)
            fallback_paras = [p.strip() for p in fallback_cleaned.split("\n\n") if p.strip()]
            for fp in fallback_paras:
                first_line = fp.splitlines()[0].strip()
                if _is_topic_heading_block(first_line, is_bold_or_large=False):
                    topic_headings.append(first_line)
            return fallback_cleaned, fallback_paras, topic_headings

        paragraphs.append(cleaned_block)

        is_styled_heading = total_alpha > 0 and (bold_or_large_alpha / total_alpha) >= 0.8
        if _is_topic_heading_block(cleaned_block, is_bold_or_large=is_styled_heading):
            normalized_heading = re.sub(r"\s+", " ", cleaned_block).strip()
            if normalized_heading not in topic_headings:
                topic_headings.append(normalized_heading)

    if not paragraphs:
        cleaned = clean_extracted_text(raw_text)
        paras = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
        return cleaned, paras, []

    cleaned_joined = "\n\n".join(paragraphs).strip()
    return cleaned_joined, paragraphs, topic_headings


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
            combined = re.sub(r"\s+", " ", f"Chapter {m.group(1)}: {lines[idx + 1]}".strip())
            if 5 <= len(combined) <= 160:
                return combined
    return None


def extract_pdf_pages(pdf_path: Path) -> list[ExtractedPage]:
    """Extract and clean text page-by-page while preserving paragraphs, topic headings, and chapter metadata."""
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
            cleaned, paragraphs, topic_headings = _extract_structured_page_content(
                page, raw_text, page_num=page_num
            )

            detected = _detect_heading_in_text(cleaned)
            if detected and page_num not in toc_map:
                current_chapter = detected

            pages.append(
                ExtractedPage(
                    page_number=page_num,
                    raw_text=raw_text,
                    cleaned_text=cleaned,
                    chapter_name=current_chapter,
                    topic_headings=topic_headings,
                    paragraphs=paragraphs,
                )
            )
    return pages
