import hashlib
import re
from dataclasses import dataclass, field
from typing import Optional

from app.services.pdf_extractor import ExtractedPage


@dataclass
class ParsedOption:
    label: str
    text: str
    order: int


@dataclass
class ParsedPYQ:
    question_number: str
    question_text: str
    options: list[ParsedOption] = field(default_factory=list)
    correct_option: Optional[str] = None
    explanation: Optional[str] = None
    original_page_number: int = 1
    subject: str = "General Studies"
    topic: str = "Uncategorized"
    subtopic: Optional[str] = None
    topic_confidence: float = 0.0
    verification_status: str = "unverified"  # verified | unverified | needs_review | conflict
    has_conflict: bool = False
    conflict_details: Optional[str] = None
    review_notes: Optional[str] = None
    content_hash: str = ""


# Multi-subject keyword taxonomy (never assume every uploaded question is Indian Polity)
SUBJECT_TAXONOMY: dict[str, dict[str, list[str]]] = {
    "Indian Polity": {
        "Fundamental Rights": [
            "fundamental right", "article 12", "article 13", "article 14", "article 15",
            "article 16", "article 17", "article 19", "article 20", "article 21",
            "article 22", "article 23", "article 24", "article 25", "article 29",
            "article 30", "article 32", "habeas corpus", "mandamus", "certiorari",
            "quo warranto", "prohibition writ", "right to equality", "right to freedom",
            "untouchability", "constitutional remedies", "part iii",
        ],
        "DPSP": [
            "directive principle", "dpsp", "part iv", "article 36", "article 39",
            "article 40", "article 44", "uniform civil code", "welfare state",
            "gandhian principle", "socialistic principle", "article 51",
        ],
        "Fundamental Duties": [
            "fundamental dut", "article 51a", "part iv-a", "swaran singh",
            "42nd amendment", "86th amendment",
        ],
        "Preamble": [
            "preamble", "sovereign", "socialist", "secular", "democratic republic",
            "objectives resolution", "kesavananda", "berubari",
        ],
        "Constitution": [
            "constituent assembly", "drafting committee", "b.r. ambedkar", "ambedkar",
            "schedule", "salient feature", "cabinet mission", "government of india act",
            "indian independence act", "basic structure", "citizenship", "article 1",
        ],
        "Parliament": [
            "parliament", "lok sabha", "rajya sabha", "money bill", "article 110",
            "speaker", "joint sitting", "article 108", "no-confidence", "zero hour",
            "question hour", "public accounts committee", "estimates committee",
            "anti-defection", "tenth schedule", "budget", "annual financial statement",
        ],
        "President": [
            "president of india", "impeachment", "article 61", "ordinance",
            "article 123", "pardoning power", "article 72", "electoral college",
            "pocket veto", "suspensive veto", "president's rule", "article 356",
            "national emergency", "article 352", "financial emergency", "article 360",
            "vice-president",
        ],
        "Prime Minister": [
            "prime minister", "council of ministers", "article 74", "article 75",
            "collective responsibility", "cabinet", "niti aayog",
        ],
        "Judiciary": [
            "supreme court", "high court", "judicial review", "collegium",
            "article 124", "article 131", "article 136", "article 143", "article 226",
            "public interest litigation", "pil", "subordinate court", "lok adalat",
            "chief justice",
        ],
        "Constitutional Amendments": [
            "constitutional amendment", "article 368", "42nd amendment", "44th amendment",
            "73rd amendment", "74th amendment", "86th amendment", "101st amendment",
            "gst council", "special majority", "amendment act",
        ],
        "Federalism": [
            "federal", "centre-state", "inter-state", "sarkaria commission",
            "punchhi commission", "seventh schedule", "union list", "state list",
            "concurrent list", "finance commission", "article 280", "residuary power",
            "governor", "article 263",
        ],
        "Local Government": [
            "panchayati raj", "municipality", "municipalities", "gram sabha",
            "balwant rai mehta", "ashok mehta", "eleventh schedule", "twelfth schedule",
            "73rd", "74th", "nagar panchayat", "local self-government",
        ],
        "Constitutional Bodies": [
            "election commission", "article 324", "upsc", "tnpsc", "cag",
            "comptroller and auditor general", "article 148", "attorney general",
            "article 76", "advocate general", "national commission for sc",
        ],
    },
    "History": {
        "Indian National Movement": [
            "quit india", "non-cooperation", "civil disobedience", "gandhi",
            "indian national congress", "sepoy mutiny", "1857", "swadeshi",
            "salt satyagraha", "simon commission", "round table",
        ],
        "Ancient & Medieval India": [
            "harappa", "indus valley", "maurya", "ashoka", "gupta", "mughal",
            "akbar", "delhi sultanate", "vijayanagara", "chola", "pallava", "pandya", "sangam",
        ],
    },
    "Geography": {
        "Indian Geography": [
            "monsoon", "himalaya", "western ghats", "eastern ghats", "cauvery",
            "kaveri", "ganga", "brahmaputra", "soil", "latitude", "longitude",
            "biosphere reserve", "national park", "tropic of cancer",
        ],
    },
    "Economics": {
        "Indian Economy": [
            "gdp", "inflation", "rbi", "reserve bank", "monetary policy",
            "fiscal policy", "five year plan", "repo rate", "poverty",
            "unemployment", "balance of payments", "green revolution", "gst",
        ],
    },
    "General Science": {
        "Physics & Chemistry": [
            "newton", "ohm's law", "isotope", "periodic table", "ph value",
            "acid", "alkali", "refraction", "diffraction", "velocity",
        ],
        "Biology": [
            "mitochondria", "photosynthesis", "dna", "rna", "vitamin",
            "hemoglobin", "chromosome", "hormone", "enzyme", "vaccine",
        ],
    },
}

QUESTION_START_RE = re.compile(
    r"(?m)^\s*(?:Q\.?\s*|Question\s+)?(\d{1,3})\s*[.)\]:]\s+(?=\S)"
)
OPTION_RE = re.compile(
    r"(?:^|\n|\s{2,})\s*\(?([A-Ea-e])\)?[.)\]]\s+"
)
INLINE_ANSWER_RE = re.compile(
    r"(?i)(?:Correct\s+Answer|Answer|Ans|Key)\s*[:\-–]\s*\(?([A-Ea-e])\)?"
)
EXPLANATION_RE = re.compile(
    r"(?is)(?:Explanation|Solution|Note)\s*[:\-–]\s*(.+)$"
)
ANSWER_KEY_ENTRY_RE = re.compile(
    r"(?:^|[\s,;|])(?:Q\.?\s*)?(\d{1,3})\s*[\.\-:)\]]\s*\(?([A-Ea-e])\)?(?=$|[\s,;|])"
)


def normalize_question_text(text: str) -> str:
    lowered = text.lower()
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    lowered = re.sub(r"\s+", " ", lowered).strip()
    return lowered


def compute_question_hash(question_text: str) -> str:
    return hashlib.sha256(normalize_question_text(question_text).encode("utf-8")).hexdigest()


def classify_question(question_text: str, options: list[ParsedOption]) -> tuple[str, str, float]:
    """Rule-based multi-subject & Polity topic categorizer (admin can override anytime)."""
    haystack = (question_text + " " + " ".join(o.text for o in options)).lower()
    best_subject = "General Studies"
    best_topic = "Uncategorized"
    best_score = 0.0

    for subject, topics in SUBJECT_TAXONOMY.items():
        for topic, keywords in topics.items():
            hits = 0
            for kw in keywords:
                if kw in haystack:
                    hits += 2 if " " in kw else 1
            if hits > best_score:
                best_score = float(hits)
                best_subject = subject
                best_topic = topic

    confidence = min(0.95, round(best_score / 4.0, 2)) if best_score > 0 else 0.0
    return best_subject, best_topic, confidence


def _extract_answer_key_section(full_text: str) -> tuple[str, dict[str, set[str]]]:
    """
    Detect a trailing 'Answer Key' section (e.g., '1. A  2. C  3. B') and extract
    a mapping of question_number -> set of candidate options (to catch conflicts!).
    """
    key_map: dict[str, set[str]] = {}
    marker = re.search(r"(?im)^\s*(?:OFFICIAL\s+)?ANSWER\s+KEY\b.*$", full_text)
    if not marker:
        return full_text, key_map

    body = full_text[: marker.start()].strip()
    key_block = full_text[marker.start() :]
    for match in ANSWER_KEY_ENTRY_RE.finditer(key_block):
        qnum = match.group(1).lstrip("0") or "0"
        opt = match.group(2).upper()
        key_map.setdefault(qnum, set()).add(opt)

    return body, key_map


def _parse_single_question_block(
    qnum: str,
    raw_block: str,
    page_number: int,
    key_map: dict[str, set[str]],
) -> ParsedPYQ:
    block = raw_block.strip()
    explanation: Optional[str] = None
    inline_answers: set[str] = set()

    # Extract explanation if present
    exp_match = EXPLANATION_RE.search(block)
    if exp_match:
        explanation = exp_match.group(1).strip()
        block = block[: exp_match.start()].strip()

    # Extract inline answer markers
    for ans_match in INLINE_ANSWER_RE.finditer(block):
        inline_answers.add(ans_match.group(1).upper())
    block = INLINE_ANSWER_RE.sub("", block).strip()

    # Locate options A/B/C/D/(E)
    option_matches = list(OPTION_RE.finditer(block))
    options: list[ParsedOption] = []
    if option_matches:
        question_text = block[: option_matches[0].start()].strip()
        seen_labels: set[str] = set()
        for idx, match in enumerate(option_matches):
            label = match.group(1).upper()
            start = match.end()
            end = option_matches[idx + 1].start() if idx + 1 < len(option_matches) else len(block)
            opt_text = re.sub(r"\s+", " ", block[start:end].strip())
            if label not in seen_labels and opt_text:
                seen_labels.add(label)
                options.append(ParsedOption(label=label, text=opt_text, order=len(options)))
    else:
        question_text = block.strip()

    question_text = re.sub(r"\s+", " ", question_text).strip()

    # Reconcile answers & detect conflicts
    candidate_answers = set(inline_answers) | set(key_map.get(qnum, set()))
    correct_option: Optional[str] = None
    has_conflict = False
    conflict_details: Optional[str] = None
    review_notes: list[str] = []

    if len(candidate_answers) > 1:
        has_conflict = True
        conflict_details = (
            f"Conflicting answer keys detected for Q.{qnum}: {', '.join(sorted(candidate_answers))}."
        )
        review_notes.append(conflict_details)
    elif len(candidate_answers) == 1:
        correct_option = next(iter(candidate_answers))

    # Flag parsing uncertainties instead of silently inventing data
    if len(question_text) < 15:
        review_notes.append("Question stem looks unusually short; verify OCR/parsing.")
    if len(options) < 2:
        review_notes.append("Fewer than 2 answer options were extracted; admin review needed.")
    elif correct_option and options and correct_option not in {o.label for o in options}:
        review_notes.append(
            f"Extracted answer key '{correct_option}' does not match parsed option labels."
        )

    if has_conflict:
        verification_status = "conflict"
    elif review_notes:
        verification_status = "needs_review"
    elif correct_option:
        verification_status = "verified"
    else:
        verification_status = "unverified"

    subject, topic, confidence = classify_question(question_text, options)

    return ParsedPYQ(
        question_number=qnum,
        question_text=question_text,
        options=options,
        correct_option=correct_option,
        explanation=explanation,
        original_page_number=page_number,
        subject=subject,
        topic=topic,
        topic_confidence=confidence,
        verification_status=verification_status,
        has_conflict=has_conflict,
        conflict_details=conflict_details,
        review_notes=" ".join(review_notes) if review_notes else None,
        content_hash=compute_question_hash(question_text),
    )


def parse_pyq_pages(pages: list[ExtractedPage]) -> list[ParsedPYQ]:
    """
    Parse extracted PYQ PDF pages into individual structured PYQ records while
    preserving page numbers, options, answer keys, and uncertainty/conflict flags.
    """
    if not pages:
        return []

    # Build full text with character-offset -> page_number lookup
    parts: list[str] = []
    page_spans: list[tuple[int, int, int]] = []
    cursor = 0
    for page in pages:
        text = page.cleaned_text or ""
        if not text:
            continue
        if parts:
            parts.append("\n\n")
            cursor += 2
        start = cursor
        parts.append(text)
        cursor += len(text)
        page_spans.append((start, cursor, page.page_number))

    full_text = "".join(parts)
    if not full_text.strip():
        return []

    body_text, key_map = _extract_answer_key_section(full_text)

    def page_for_offset(offset: int) -> int:
        for start, end, pnum in page_spans:
            if start <= offset <= end:
                return pnum
        return page_spans[-1][2] if page_spans else 1

    matches = list(QUESTION_START_RE.finditer(body_text))
    if not matches:
        return []

    parsed_questions: list[ParsedPYQ] = []
    for idx, match in enumerate(matches):
        qnum = match.group(1).lstrip("0") or "0"
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body_text)
        block = body_text[start:end].strip()
        if not block:
            continue
        pnum = page_for_offset(match.start())
        parsed = _parse_single_question_block(qnum, block, pnum, key_map)
        if parsed.question_text:
            parsed_questions.append(parsed)

    return parsed_questions
