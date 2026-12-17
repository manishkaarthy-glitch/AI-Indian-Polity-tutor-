import re
from typing import Optional

from sqlalchemy import func, text as sql_text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Document, DocumentChunk, DocumentVersion
from app.schemas.search import (
    ChapterSummaryOut,
    KeywordHitOut,
    KeywordSearchResponse,
    PageContentOut,
)

# Match page range requests: "pages 127 to 129", "page 25-27", "p. 127-128"
PAGE_RANGE_RE = re.compile(
    r"(?i)\b(?:pages?|pgs?\.?|pp\.?)\s*(?:no\.?|number)?\s*(\d{1,4})\s*(?:to|-|–|—|and)\s*(\d{1,4})\b"
)

# Match single page requests: "page 20", "page 20th", "page no. 127", "pg 85", "p. 198"
PAGE_AFTER_WORD_RE = re.compile(
    r"(?i)\b(?:page|pg\.?|p\.)\s*(?:no\.?|number|#)?\s*(\d{1,4})(?:st|nd|rd|th)?\b"
)

# Match ordinal before page: "20th page", "1st page", "127th page", "page 20th"
PAGE_ORDINAL_BEFORE_RE = re.compile(
    r"(?i)\b(\d{1,4})\s*(?:st|nd|rd|th)\s+page\b"
)

# Match explicit chapter lookup: "explain chapter 8", "chapter 12 summary"
CHAPTER_NUMBER_RE = re.compile(
    r"(?i)\b(?:chapter|ch\.?)\s*(?:no\.?|number)?\s*(\d{1,3})\b"
)

SEARCH_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "into", "about", "what",
    "which", "when", "where", "explain", "tell", "give", "find", "search", "in",
    "of", "to", "is", "are", "was", "were", "on", "at", "by", "or", "an", "a",
}


def extract_page_request(query: str) -> Optional[tuple[int, int]]:
    """
    Detect explicit page or page-range requests in natural language queries.
    Examples:
      - 'Explain me the 20th page in Laxmikanth' -> (20, 20)
      - 'Explain page 127' -> (127, 127)
      - 'Summarize pages 127 to 129' -> (127, 129)
    Never matches Constitutional Articles like 'Article 21' or '42nd Amendment'.
    """
    q = (query or "").strip()
    if not q:
        return None

    m_range = PAGE_RANGE_RE.search(q)
    if m_range:
        start = int(m_range.group(1))
        end = int(m_range.group(2))
        if 1 <= start <= 5000 and 1 <= end <= 5000:
            if end < start:
                start, end = end, start
            # Cap single explanation to at most 15 pages so LLM output stays thorough
            end = min(end, start + 14)
            return start, end

    m_ord = PAGE_ORDINAL_BEFORE_RE.search(q)
    if m_ord:
        num = int(m_ord.group(1))
        if 1 <= num <= 5000:
            return num, num

    m_single = PAGE_AFTER_WORD_RE.search(q)
    if m_single:
        num = int(m_single.group(1))
        if 1 <= num <= 5000:
            return num, num

    return None


def extract_chapter_request(query: str) -> Optional[int]:
    """Detect explicit chapter number requests like 'Explain Chapter 8'."""
    q = (query or "").strip()
    if not q:
        return None
    # Only trigger chapter-wide lookup when the user isn't asking for a specific page
    if extract_page_request(q):
        return None
    m = CHAPTER_NUMBER_RE.search(q)
    if m:
        num = int(m.group(1))
        if 1 <= num <= 200:
            return num
    return None


def _extract_terms(query: str) -> list[str]:
    raw_tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]*", query or "")
    terms: list[str] = []
    seen: set[str] = set()
    for tok in raw_tokens:
        low = tok.lower()
        if len(low) >= 2 and low not in SEARCH_STOPWORDS and low not in seen:
            seen.add(low)
            terms.append(tok)
    return terms


def _build_snippet(content: str, query: str, terms: list[str], max_len: int = 340) -> str:
    clean = re.sub(r"\s+", " ", content or "").strip()
    if len(clean) <= max_len:
        return clean

    lower_clean = clean.lower()
    pos = lower_clean.find((query or "").strip().lower())
    if pos < 0:
        for term in terms:
            idx = lower_clean.find(term.lower())
            if idx >= 0:
                pos = idx
                break

    if pos < 0:
        return clean[:max_len].rstrip() + "..."

    start = max(0, pos - 90)
    end = min(len(clean), start + max_len)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(clean) else ""
    return f"{prefix}{clean[start:end].strip()}{suffix}"


def _dedupe_overlapping_chunks(contents: list[str]) -> str:
    """Join sequential chunks on the same page cleanly while trimming overlap repeats."""
    if not contents:
        return ""
    merged = contents[0].strip()
    for nxt in contents[1:]:
        nxt_clean = nxt.strip()
        if not nxt_clean:
            continue
        # Detect overlap between end of merged and start of next chunk
        overlap_found = 0
        max_check = min(220, len(merged), len(nxt_clean))
        for size in range(max_check, 24, -1):
            if merged[-size:] == nxt_clean[:size]:
                overlap_found = size
                break
        if overlap_found:
            merged = merged + nxt_clean[overlap_found:]
        else:
            merged = merged + "\n\n" + nxt_clean
    return merged


def get_indexed_page_bounds(
    db: Session,
    subject_filter: Optional[str] = None,
) -> dict:
    """Return active indexed book metadata and available page bounds."""
    query = (
        db.query(
            func.min(DocumentChunk.page_start),
            func.max(DocumentChunk.page_end),
            func.count(DocumentChunk.id),
        )
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(DocumentVersion.is_active.is_(True), DocumentVersion.status == "indexed")
    )
    if subject_filter:
        query = query.filter(Document.subject.ilike(subject_filter))

    row = query.first()
    min_p = int(row[0]) if row and row[0] is not None else 1
    max_p = int(row[1]) if row and row[1] is not None else 1
    total_chunks = int(row[2]) if row and row[2] is not None else 0

    first_chap = (
        db.query(DocumentChunk.page_start, DocumentChunk.chapter_name, Document.title, DocumentVersion.version_label, Document.subject)
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(
            DocumentVersion.is_active.is_(True),
            DocumentVersion.status == "indexed",
            DocumentChunk.chapter_name.isnot(None),
        )
        .order_by(DocumentChunk.page_start.asc(), DocumentChunk.chunk_index.asc())
        .first()
    )

    return {
        "min_page": min_p,
        "max_page": max_p,
        "total_chunks": total_chunks,
        "first_chapter_page": int(first_chap[0]) if first_chap else min_p,
        "first_chapter_name": first_chap[1] if first_chap else None,
        "book_name": first_chap[2] if first_chap else "Indian Polity",
        "edition": first_chap[3] if first_chap else "8th Edition",
        "subject": first_chap[4] if first_chap else "Indian Polity",
    }


def fetch_page_range_rows(
    db: Session,
    page_start: int,
    page_end: int,
    subject_filter: Optional[str] = None,
) -> list[tuple[DocumentChunk, Document, DocumentVersion]]:
    """
    Fetch active indexed chunks covering [page_start, page_end] in exact reading order.
    Excludes wide front-matter bridging chunks (span > 5 pages) when looking up a page
    strictly inside a blank/image-only TOC gap.
    """
    query = (
        db.query(DocumentChunk, Document, DocumentVersion)
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(
            DocumentVersion.is_active.is_(True),
            DocumentVersion.status == "indexed",
            DocumentChunk.page_start <= page_end,
            DocumentChunk.page_end >= page_start,
        )
    )
    if subject_filter:
        query = query.filter(Document.subject.ilike(subject_filter))

    raw_rows = (
        query.order_by(DocumentChunk.page_start.asc(), DocumentChunk.chunk_index.asc())
        .limit(100)
        .all()
    )

    filtered: list[tuple[DocumentChunk, Document, DocumentVersion]] = []
    for chunk, doc, ver in raw_rows:
        span = chunk.page_end - chunk.page_start
        # If a single chunk spans > 5 pages (e.g. bridging empty scanned TOC pages 8..24),
        # only include it when the user asked for its exact start or end page.
        if span > 5 and not (
            page_start <= chunk.page_start <= page_end
            or page_start <= chunk.page_end <= page_end
        ):
            continue
        filtered.append((chunk, doc, ver))

    return filtered


def fetch_chapter_number_rows(
    db: Session,
    chapter_number: int,
    subject_filter: Optional[str] = None,
    limit: int = 100,
) -> list[tuple[DocumentChunk, Document, DocumentVersion]]:
    """Fetch sequential chunks belonging to a specific chapter number (e.g. Chapter 8)."""
    prefix_space = f"CHAPTER {chapter_number} %"
    prefix_colon = f"CHAPTER {chapter_number}:%"
    prefix_dash = f"CHAPTER {chapter_number}-%"
    query = (
        db.query(DocumentChunk, Document, DocumentVersion)
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(
            DocumentVersion.is_active.is_(True),
            DocumentVersion.status == "indexed",
            (
                DocumentChunk.chapter_name.ilike(prefix_space)
                | DocumentChunk.chapter_name.ilike(prefix_colon)
                | DocumentChunk.chapter_name.ilike(prefix_dash)
            ),
        )
    )
    if subject_filter:
        query = query.filter(Document.subject.ilike(subject_filter))

    return (
        query.order_by(DocumentChunk.page_start.asc(), DocumentChunk.chunk_index.asc())
        .limit(limit)
        .all()
    )


def fetch_chapter_title_rows(
    db: Session,
    title_phrases: list[str],
    subject_filter: Optional[str] = None,
    max_per_chapter: int = 16,
    total_limit: int = 24,
) -> list[tuple[DocumentChunk, Document, DocumentVersion]]:
    """
    Fetch sequential chunks for one or more indexed chapters matched by chapter title
    (e.g. ['Historical Background', 'Making of the Constitution']), preserving exact
    reading order and capping per chapter when combining multiple chapters so each
    chapter gets complete core coverage within the context budget.
    """
    if not title_phrases:
        return []

    collected: list[tuple[DocumentChunk, Document, DocumentVersion]] = []
    seen_ids: set = set()
    for phrase in title_phrases:
        clean = (phrase or "").strip()
        if not clean:
            continue
        query = (
            db.query(DocumentChunk, Document, DocumentVersion)
            .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(
                DocumentVersion.is_active.is_(True),
                DocumentVersion.status == "indexed",
                DocumentChunk.chapter_name.ilike(f"%{clean}%"),
            )
        )
        if subject_filter:
            query = query.filter(Document.subject.ilike(subject_filter))

        rows = (
            query.order_by(DocumentChunk.page_start.asc(), DocumentChunk.chunk_index.asc())
            .limit(max_per_chapter)
            .all()
        )
        for row in rows:
            if row[0].id not in seen_ids:
                seen_ids.add(row[0].id)
                collected.append(row)
                if len(collected) >= total_limit:
                    return collected
    return collected


def fetch_neighbor_and_page_chunks(
    db: Session,
    *,
    version_id,
    page_numbers: set[int],
    neighbor_indices: set[int],
) -> list[tuple[DocumentChunk, Document, DocumentVersion]]:
    """
    Fetch sibling chunks on the same page(s) and neighbor chunk indices
    within the same active DocumentVersion so neither pages nor multi-page topics
    are ever truncated halfway during retrieval.
    """
    if not page_numbers and not neighbor_indices:
        return []

    conditions = []
    if page_numbers:
        conditions.append(DocumentChunk.page_start.in_(page_numbers))
    if neighbor_indices:
        conditions.append(DocumentChunk.chunk_index.in_(neighbor_indices))

    filter_expr = conditions[0] if len(conditions) == 1 else (conditions[0] | conditions[1])

    return (
        db.query(DocumentChunk, Document, DocumentVersion)
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(
            DocumentVersion.id == version_id,
            DocumentVersion.is_active.is_(True),
            DocumentVersion.status == "indexed",
            filter_expr,
        )
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )


def fetch_same_chapter_window_chunks(
    db: Session,
    *,
    version_id,
    chapter_name: Optional[str],
    min_index: int,
    max_index: int,
) -> list[tuple[DocumentChunk, Document, DocumentVersion]]:
    """
    Fetch a contiguous window of chunks within the same DocumentVersion and chapter
    so multi-page topics spanning 2-10+ pages can be walked end-to-end without missing a line.
    """
    query = (
        db.query(DocumentChunk, Document, DocumentVersion)
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(
            DocumentVersion.id == version_id,
            DocumentVersion.is_active.is_(True),
            DocumentVersion.status == "indexed",
            DocumentChunk.chunk_index >= max(0, min_index),
            DocumentChunk.chunk_index <= max_index,
        )
    )
    if chapter_name:
        query = query.filter(DocumentChunk.chapter_name.ilike(chapter_name))
    return query.order_by(DocumentChunk.chunk_index.asc()).all()


_TOPIC_QUERY_STRIP_RE = re.compile(
    r"(?i)^(?:please\s+)?(?:explain|describe|tell\s+me\s+about|what\s+(?:is|are)|"
    r"give\s+(?:me\s+)?(?:complete\s+|full\s+|detailed\s+)?(?:notes|explanation|summary|information)\s+(?:on|about|of|for)|"
    r"(?:check\s+)?(?:complete\s+|full\s+)?information\s+(?:for|on|about|of)|"
    r"write\s+(?:about|on)|elaborate\s+(?:on)?|discuss|check)\s+"
)
_TOPIC_QUERY_TAIL_RE = re.compile(
    r"(?i)\s+(?:completely|in\s+detail|in\s+full|thoroughly|topic|from\s+(?:the\s+)?(?:book|laxmikanth).*|"
    r"in\s+(?:the\s+)?(?:book|laxmikanth).*|from\s+indian\s+polity.*|with\s+key\s+tnpsc\s+points.*)[?.!]*$"
)

_TOPIC_STEM_STOPWORDS = {
    "of", "the", "in", "to", "for", "and", "or", "a", "an", "on", "at", "by", "from", "with", "under", "about",
}


def _normalize_topic_stem(word: str) -> str:
    """Normalize British/American suffixes (-isation/-ization/-ise/-ize) and plurals for heading matching."""
    w = re.sub(r"[^a-z0-9]", "", (word or "").lower())
    # Normalize common morphological & UK/US spelling variants
    for suffix in ("isations", "izations", "isation", "ization", "ising", "izing", "ised", "ized", "ises", "izes", "ise", "ize"):
        if len(w) > len(suffix) + 3 and w.endswith(suffix):
            return w[: -len(suffix)]
    if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _topic_stems(text: str) -> list[str]:
    tokens = re.findall(r"[A-Za-z0-9]+", (text or "").lower())
    stems = [_normalize_topic_stem(t) for t in tokens if len(t) >= 2 and t not in _TOPIC_STEM_STOPWORDS]
    return [s for s in stems if len(s) >= 3]


def extract_clean_topic_phrase(query: str) -> str:
    """Extract the core topic phrase from a natural-language question."""
    text = (query or "").strip().strip("?.!\"' ")
    text = _TOPIC_QUERY_STRIP_RE.sub("", text).strip()
    # Strip trailing qualifiers repeatedly (e.g. "completely from Laxmikanth")
    for _ in range(3):
        updated = _TOPIC_QUERY_TAIL_RE.sub("", text).strip()
        if updated == text:
            break
        text = updated
    text = re.sub(r"^(?:the|a|an)\s+", "", text, flags=re.IGNORECASE).strip()
    return text


def _heading_matches_topic(phrase_low: str, query_stems: list[str], heading_text: str) -> bool:
    h = re.sub(r"\s+", " ", (heading_text or "")).strip().lower()
    if not h:
        return False
    if phrase_low == h or (len(phrase_low) >= 6 and phrase_low in h):
        return True
    if len(query_stems) >= 2:
        h_stems = set(_topic_stems(h))
        if h_stems and all(qs in h_stems for qs in query_stems):
            return True
    return False


def fetch_exact_topic_heading_rows(
    db: Session,
    query_text: str,
    subject_filter: Optional[str] = None,
    limit: int = 24,
) -> list[tuple[DocumentChunk, Document, DocumentVersion]]:
    """
    Find active indexed chunks whose detected `topic_headings` or `active_topic`
    match the requested topic phrase — including UK/US spelling & morphological variants
    (e.g. 'Reorganisation of States' / 'Reorganization of States' -> 'PARLIAMENT'S POWER
    TO REORGANISE THE STATES') — returning them in exact sequential reading order.
    """
    topic_phrase = extract_clean_topic_phrase(query_text)
    if len(topic_phrase) < 4:
        return []
    # Skip comparison queries here so comparison dual-side retrieval handles both sides
    if re.search(r"(?i)\b(?:difference|compare|versus|vs\.?|distinguish)\b", query_text):
        return []

    settings = get_settings()
    phrase_low = re.sub(r"\s+", " ", topic_phrase).strip().lower()
    query_stems = _topic_stems(topic_phrase)
    # Anchor stem for fast SQL pre-filtering (longest distinctive stem, e.g. 'reorgan')
    anchor_stem = max(query_stems, key=len) if query_stems else phrase_low[:8]

    candidate_ids: list = []
    if settings.is_postgres:
        subject_clause = "AND LOWER(d.subject) = LOWER(:subject)" if subject_filter else ""
        stmt = sql_text(
            f"""
            SELECT c.id, c.metadata
            FROM public.document_chunks c
            JOIN public.document_versions v ON v.id = c.version_id
            JOIN public.documents d ON d.id = c.document_id
            WHERE v.is_active = true
              AND v.status = 'indexed'
              AND (c.metadata::text ILIKE :phrase_like OR c.metadata::text ILIKE :stem_like)
              {subject_clause}
            ORDER BY c.chunk_index ASC
            LIMIT :scan_limit
            """
        )
        params: dict = {
            "phrase_like": f"%{phrase_low}%",
            "stem_like": f"%{anchor_stem}%",
            "scan_limit": limit * 4,
        }
        if subject_filter:
            params["subject"] = subject_filter
        rows = db.execute(stmt, params).mappings().all()
        for row in rows:
            meta = row["metadata"] if isinstance(row["metadata"], dict) else {}
            active_topic = str(meta.get("active_topic") or "")
            headings = [str(h) for h in (meta.get("topic_headings") or []) if h]
            if _heading_matches_topic(phrase_low, query_stems, active_topic) or any(
                _heading_matches_topic(phrase_low, query_stems, h) for h in headings
            ):
                candidate_ids.append(row["id"])
                if len(candidate_ids) >= limit:
                    break
    else:
        q_light = (
            db.query(DocumentChunk.id, DocumentChunk.chunk_metadata)
            .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(DocumentVersion.is_active.is_(True), DocumentVersion.status == "indexed")
        )
        if subject_filter:
            q_light = q_light.filter(Document.subject.ilike(subject_filter))
        for cid, meta in q_light.order_by(DocumentChunk.chunk_index.asc()).all():
            meta_dict = meta if isinstance(meta, dict) else {}
            active_topic = str(meta_dict.get("active_topic") or "")
            headings = [str(h) for h in (meta_dict.get("topic_headings") or []) if h]
            if _heading_matches_topic(phrase_low, query_stems, active_topic) or any(
                _heading_matches_topic(phrase_low, query_stems, h) for h in headings
            ):
                candidate_ids.append(cid)
                if len(candidate_ids) >= limit:
                    break

    if not candidate_ids:
        return []

    return (
        db.query(DocumentChunk, Document, DocumentVersion)
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(DocumentChunk.id.in_(candidate_ids))
        .order_by(DocumentChunk.chunk_index.asc())
        .all()
    )


def get_page_details(
    db: Session,
    page_number: int,
    subject_filter: Optional[str] = None,
) -> PageContentOut:
    """Return full extracted text and navigation metadata for a specific PDF page."""
    bounds = get_indexed_page_bounds(db, subject_filter=subject_filter)
    rows = fetch_page_range_rows(db, page_number, page_number, subject_filter=subject_filter)

    # Neighboring available pages for clean Prev / Next browsing
    prev_row = (
        db.query(func.max(DocumentChunk.page_start))
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .filter(
            DocumentVersion.is_active.is_(True),
            DocumentVersion.status == "indexed",
            DocumentChunk.page_start < page_number,
        )
        .scalar()
    )
    next_row = (
        db.query(func.min(DocumentChunk.page_start))
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .filter(
            DocumentVersion.is_active.is_(True),
            DocumentVersion.status == "indexed",
            DocumentChunk.page_start > page_number,
        )
        .scalar()
    )

    if not rows:
        notice = (
            f"PDF Page {page_number} of {bounds['book_name']} ({bounds['edition']}) does not contain "
            f"extractable text (front-matter/blank/scanned pages have no text layer). "
            f"Indexed pages span Page {bounds['min_page']} to Page {bounds['max_page']}, "
            f"with Chapter 1 starting at Page {bounds['first_chapter_page']}."
        )
        return PageContentOut(
            book_name=bounds["book_name"],
            edition=bounds["edition"],
            subject=bounds["subject"],
            page_number=page_number,
            chapter_name=None,
            has_content=False,
            content="",
            chunks_count=0,
            notice=notice,
            min_page=bounds["min_page"],
            max_page=bounds["max_page"],
            prev_page=int(prev_row) if prev_row is not None else None,
            next_page=int(next_row) if next_row is not None else None,
        )

    first_chunk, doc, ver = rows[0]
    chapters = [c.chapter_name for c, _d, _v in rows if c.chapter_name]
    chapter_name = chapters[0] if chapters else first_chunk.chapter_name
    merged_text = _dedupe_overlapping_chunks([c.content for c, _d, _v in rows])

    return PageContentOut(
        book_name=doc.title,
        edition=ver.version_label,
        subject=doc.subject,
        page_number=page_number,
        chapter_name=chapter_name,
        has_content=True,
        content=merged_text,
        chunks_count=len(rows),
        notice=None,
        min_page=bounds["min_page"],
        max_page=bounds["max_page"],
        prev_page=int(prev_row) if prev_row is not None else None,
        next_page=int(next_row) if next_row is not None else None,
    )


def keyword_search_chunks(
    db: Session,
    query: str,
    *,
    subject_filter: Optional[str] = None,
    page_from: Optional[int] = None,
    page_to: Optional[int] = None,
    limit: int = 20,
) -> KeywordSearchResponse:
    """
    Fast keyword & exact phrase search across all active indexed textbook chunks.
    Uses PostgreSQL Full-Text Search (`websearch_to_tsquery` + `ILIKE` phrase boost)
    on Supabase/Postgres, and clean substring/term scoring on SQLite (tests).
    """
    clean_q = (query or "").strip()
    if not clean_q:
        return KeywordSearchResponse(query="", total_hits=0, results=[])

    settings = get_settings()
    terms = _extract_terms(clean_q)
    hits: list[KeywordHitOut] = []

    if settings.is_postgres:
        filters = ["v.is_active = true", "v.status = 'indexed'"]
        params: dict = {
            "q": clean_q,
            "phrase_like": f"%{clean_q}%",
            "limit": limit,
        }
        if subject_filter:
            filters.append("LOWER(d.subject) = LOWER(:subject)")
            params["subject"] = subject_filter
        if page_from is not None:
            filters.append("c.page_end >= :page_from")
            params["page_from"] = page_from
        if page_to is not None:
            filters.append("c.page_start <= :page_to")
            params["page_to"] = page_to

        where_base = " AND ".join(filters)
        stmt = sql_text(
            f"""
            WITH doc_matches AS (
                SELECT
                    c.id AS chunk_id,
                    c.document_id,
                    c.version_id,
                    d.title AS book_name,
                    v.version_label AS edition,
                    d.subject,
                    c.chapter_name,
                    c.page_start,
                    c.page_end,
                    c.content,
                    ts_rank_cd(
                        to_tsvector('english', coalesce(c.chapter_name, '') || ' ' || coalesce(c.content, '')),
                        websearch_to_tsquery('english', :q)
                    ) AS fts_score,
                    CASE
                        WHEN c.content ILIKE :phrase_like OR coalesce(c.chapter_name, '') ILIKE :phrase_like
                        THEN 0.65
                        ELSE 0.0
                    END AS phrase_bonus
                FROM public.document_chunks c
                JOIN public.document_versions v ON v.id = c.version_id
                JOIN public.documents d ON d.id = c.document_id
                WHERE {where_base}
                  AND (
                      to_tsvector('english', coalesce(c.chapter_name, '') || ' ' || coalesce(c.content, ''))
                          @@ websearch_to_tsquery('english', :q)
                      OR c.content ILIKE :phrase_like
                      OR coalesce(c.chapter_name, '') ILIKE :phrase_like
                  )
            )
            SELECT
                *,
                COUNT(*) OVER() AS total_matches
            FROM doc_matches
            ORDER BY (fts_score + phrase_bonus) DESC, page_start ASC
            LIMIT :limit
            """
        )
        rows = db.execute(stmt, params).mappings().all()
        total_hits = int(rows[0]["total_matches"]) if rows else 0
        for row in rows:
            score = min(1.0, round(float(row["fts_score"] or 0.0) + float(row["phrase_bonus"] or 0.0), 4))
            haystack = f"{row['chapter_name'] or ''} {row['content']}".lower()
            matched_terms = [t for t in terms if t.lower() in haystack]
            hits.append(
                KeywordHitOut(
                    chunk_id=row["chunk_id"],
                    document_id=row["document_id"],
                    version_id=row["version_id"],
                    book_name=row["book_name"],
                    edition=row["edition"],
                    subject=row["subject"],
                    chapter_name=row["chapter_name"],
                    page_start=row["page_start"],
                    page_end=row["page_end"],
                    snippet=_build_snippet(row["content"], clean_q, terms),
                    content=row["content"],
                    match_score=score,
                    matched_terms=matched_terms,
                )
            )
        return KeywordSearchResponse(query=clean_q, total_hits=total_hits, results=hits)

    # SQLite fallback (used in offline pytest suite)
    q_orm = (
        db.query(DocumentChunk, Document, DocumentVersion)
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(DocumentVersion.is_active.is_(True), DocumentVersion.status == "indexed")
    )
    if subject_filter:
        q_orm = q_orm.filter(Document.subject.ilike(subject_filter))
    if page_from is not None:
        q_orm = q_orm.filter(DocumentChunk.page_end >= page_from)
    if page_to is not None:
        q_orm = q_orm.filter(DocumentChunk.page_start <= page_to)

    lower_phrase = clean_q.lower()
    scored: list[tuple[float, KeywordHitOut]] = []
    for chunk, doc, ver in q_orm.all():
        haystack = f"{chunk.chapter_name or ''} {chunk.content}".lower()
        phrase_hit = lower_phrase in haystack
        matched = [t for t in terms if t.lower() in haystack]
        if not phrase_hit and not matched:
            continue
        term_ratio = len(matched) / max(1, len(terms))
        if not phrase_hit and term_ratio < 0.5:
            continue
        score = round(min(1.0, (0.65 if phrase_hit else 0.0) + 0.35 * term_ratio), 4)
        scored.append(
            (
                score,
                KeywordHitOut(
                    chunk_id=chunk.id,
                    document_id=doc.id,
                    version_id=ver.id,
                    book_name=doc.title,
                    edition=ver.version_label,
                    subject=doc.subject,
                    chapter_name=chunk.chapter_name,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    snippet=_build_snippet(chunk.content, clean_q, terms),
                    content=chunk.content,
                    match_score=score,
                    matched_terms=matched,
                ),
            )
        )

    scored.sort(key=lambda pair: (-pair[0], pair[1].page_start))
    return KeywordSearchResponse(
        query=clean_q,
        total_hits=len(scored),
        results=[item for _s, item in scored[:limit]],
    )


def list_indexed_chapters(
    db: Session,
    subject_filter: Optional[str] = None,
) -> list[ChapterSummaryOut]:
    """Return all indexed chapters in page order directly from active document chunks."""
    query = (
        db.query(
            DocumentChunk.chapter_name,
            Document.title,
            DocumentVersion.version_label,
            Document.subject,
            func.min(DocumentChunk.page_start).label("p_start"),
            func.max(DocumentChunk.page_end).label("p_end"),
            func.count(DocumentChunk.id).label("c_count"),
        )
        .join(DocumentVersion, DocumentChunk.version_id == DocumentVersion.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(
            DocumentVersion.is_active.is_(True),
            DocumentVersion.status == "indexed",
            DocumentChunk.chapter_name.isnot(None),
        )
    )
    if subject_filter:
        query = query.filter(Document.subject.ilike(subject_filter))

    rows = (
        query.group_by(
            DocumentChunk.chapter_name,
            Document.title,
            DocumentVersion.version_label,
            Document.subject,
        )
        .order_by(func.min(DocumentChunk.page_start).asc())
        .all()
    )
    return [
        ChapterSummaryOut(
            chapter_name=r[0],
            book_name=r[1],
            edition=r[2],
            subject=r[3],
            page_start=int(r[4]),
            page_end=int(r[5]),
            chunk_count=int(r[6]),
        )
        for r in rows
        if r[0]
    ]
