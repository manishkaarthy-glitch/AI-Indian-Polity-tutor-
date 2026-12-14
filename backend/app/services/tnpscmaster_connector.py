"""
TNPSC Master (https://tnpscmaster.in/subjects/indian-polity) Topic-Matched PYQ Connector.

Respects tnpscmaster.in's public boundaries:
- Reads ONLY the publicly accessible Indian Polity syllabus index page (HTTP 200).
- Never bypasses login walls or the 'Join Premium' paywall (Q11+ on tnpscmaster.in).
- Matches student queries to the exact relevant Indian Polity topic URL(s) on tnpscmaster.in
  so students can jump directly to topic-wise PYQs alongside Admin-uploaded in-app PYQs.
"""
from dataclasses import dataclass
import html
import re
import time
from typing import Optional

import httpx

from app.core.logging import get_logger

logger = get_logger(__name__)

TNPSCMASTER_POLITY_INDEX_URL = "https://tnpscmaster.in/subjects/indian-polity"


@dataclass
class ExternalPYQTopic:
    slug: str
    title: str
    url: str
    question_count: int
    source_name: str = "TNPSC Master"
    relevance_score: float = 0.0
    note: str = "Publicly accessible topic page on tnpscmaster.in (10 free preview questions per topic; full bank requires TNPSC Master login)."


# Verified baseline catalog from https://tnpscmaster.in/subjects/indian-polity
# Automatically refreshed from the live public index page when network is available.
DEFAULT_TNPSCMASTER_TOPICS: list[dict] = [
    {
        "slug": "constitution-of-india",
        "title": "Constitution of India",
        "question_count": 204,
        "keywords": ["constitution", "constituent assembly", "drafting committee", "ambedkar", "historical background", "making of the constitution", "cabinet mission", "government of india act"],
    },
    {
        "slug": "preamble-to-the-constitution",
        "title": "Preamble to the Constitution",
        "question_count": 71,
        "keywords": ["preamble", "sovereign", "socialist", "secular", "democratic", "republic", "objectives resolution", "kesavananda", "berubari", "basic structure"],
    },
    {
        "slug": "salient-features-of-the-constitution",
        "title": "Salient Features of the Constitution",
        "question_count": 36,
        "keywords": ["salient feature", "borrowed feature", "written constitution", "rigid", "flexible", "parliamentary form", "unitary", "quasi federal"],
    },
    {
        "slug": "union-state-and-union-territory",
        "title": "Union, State and Union Territory",
        "question_count": 115,
        "keywords": ["union and its territory", "union territory", "states reorganisation", "fazl ali", "dhar commission", "jvp", "article 1", "article 2", "article 3", "article 4", "sikkim"],
    },
    {
        "slug": "citizenship",
        "title": "Citizenship",
        "question_count": 57,
        "keywords": ["citizenship", "article 5", "article 11", "citizenship act 1955", "oci", "pio", "single citizenship", "naturalisation"],
    },
    {
        "slug": "fundamental-rights",
        "title": "Fundamental Rights",
        "question_count": 140,
        "keywords": ["fundamental right", "part iii", "article 12", "article 13", "article 14", "article 15", "article 16", "article 17", "article 19", "article 20", "article 21", "article 22", "article 23", "article 24", "article 25", "article 29", "article 30", "article 32", "writ", "habeas corpus", "mandamus", "certiorari", "quo warranto", "prohibition", "untouchability", "magna carta"],
    },
    {
        "slug": "directive-principles-of-state-policy",
        "title": "Directive Principles of State Policy",
        "question_count": 98,
        "keywords": ["directive principle", "dpsp", "part iv", "article 36", "article 38", "article 39", "article 40", "article 44", "uniform civil code", "welfare state", "gandhian", "article 51", "non-justiciable"],
    },
    {
        "slug": "fundamental-duties",
        "title": "Fundamental Duties",
        "question_count": 47,
        "keywords": ["fundamental dut", "part iv-a", "article 51a", "swaran singh", "42nd amendment", "86th amendment", "11 duties"],
    },
    {
        "slug": "union-executive",
        "title": "Union Executive",
        "question_count": 151,
        "keywords": ["union executive", "president", "vice-president", "prime minister", "council of ministers", "attorney general", "impeachment", "article 61", "ordinance", "article 123", "pardoning", "article 72", "article 74", "article 75", "cabinet"],
    },
    {
        "slug": "union-legislature",
        "title": "Union Legislature",
        "question_count": 212,
        "keywords": ["union legislature", "parliament", "lok sabha", "rajya sabha", "speaker", "money bill", "article 110", "joint sitting", "article 108", "parliamentary committee", "public accounts committee", "estimates committee", "zero hour", "question hour", "anti-defection", "budget"],
    },
    {
        "slug": "state-executive",
        "title": "State Executive",
        "question_count": 101,
        "keywords": ["state executive", "governor", "chief minister", "state council of ministers", "advocate general", "article 153", "article 163", "article 164", "article 213"],
    },
    {
        "slug": "state-legislature",
        "title": "State Legislature",
        "question_count": 88,
        "keywords": ["state legislature", "legislative assembly", "legislative council", "vidhan sabha", "vidhan parishad", "article 168", "article 169", "mla", "mlc"],
    },
    {
        "slug": "local-government-panchayat-raj",
        "title": "Local Government, Panchayat Raj",
        "question_count": 158,
        "keywords": ["local government", "panchayat", "panchayati raj", "municipality", "municipalities", "gram sabha", "73rd", "74th", "balwant rai mehta", "ashok mehta", "eleventh schedule", "twelfth schedule", "nagar panchayat"],
    },
    {
        "slug": "spirit-of-federalism-centre-state-relationship",
        "title": "Spirit of Federalism : Centre-State Relationship",
        "question_count": 140,
        "keywords": ["federal", "centre-state", "center-state", "inter-state", "sarkaria", "punchhi", "rajamannar", "seventh schedule", "union list", "state list", "concurrent list", "article 263", "zonal council", "water dispute", "finance commission", "article 280"],
    },
    {
        "slug": "election",
        "title": "Election",
        "question_count": 165,
        "keywords": ["election", "election commission", "article 324", "evm", "vvpat", "adult suffrage", "article 326", "61st amendment", "representation of the people", "anti-defection", "political parties"],
    },
    {
        "slug": "judiciary-in-india",
        "title": "Judiciary in India",
        "question_count": 189,
        "keywords": ["judiciary", "supreme court", "high court", "judicial review", "judicial activism", "pil", "public interest litigation", "collegium", "article 124", "article 131", "article 136", "article 143", "article 226", "subordinate court", "lok adalat", "tribunal"],
    },
    {
        "slug": "rule-of-law",
        "title": "Rule of Law",
        "question_count": 33,
        "keywords": ["rule of law", "a.v. dicey", "dicey", "equality before law", "natural justice", "due process", "procedure established by law"],
    },
    {
        "slug": "anti-corruption-measures-lokpal-lok-ayukta",
        "title": "Anti-Corruption Measures (Lokpal, Lok Ayukta)",
        "question_count": 129,
        "keywords": ["anti-corruption", "lokpal", "lokayukta", "lok ayukta", "central vigilance commission", "cvc", "cbi", "santhanam committee", "ombudsman"],
    },
    {
        "slug": "rights-to-information-act",
        "title": "Rights to Information Act",
        "question_count": 32,
        "keywords": ["right to information", "rti", "rti act 2005", "central information commission", "cic", "public information officer"],
    },
    {
        "slug": "empowerment-of-women",
        "title": "Empowerment of Women",
        "question_count": 88,
        "keywords": ["women empowerment", "national commission for women", "dowry", "domestic violence", "maternity", "reservation for women", "nari shakti"],
    },
    {
        "slug": "consumer-protection-forums",
        "title": "Consumer Protection Forums",
        "question_count": 67,
        "keywords": ["consumer protection", "consumer forum", "copra", "ncdrc", "consumer rights", "ccpa"],
    },
    {
        "slug": "human-rights-charter",
        "title": "Human Rights Charter",
        "question_count": 170,
        "keywords": ["human rights", "nhrc", "shrc", "udhr", "protection of human rights act", "united nations human rights"],
    },
    {
        "slug": "emergence",
        "title": "Emergency Provisions",
        "question_count": 27,
        "keywords": ["emergency", "national emergency", "president's rule", "financial emergency", "article 352", "article 356", "article 360", "44th amendment"],
    },
    {
        "slug": "amendment-of-the-constitution",
        "title": "Amendment of the Constitution",
        "question_count": 57,
        "keywords": ["amendment", "article 368", "basic structure", "kesavananda", "special majority", "42nd amendment", "44th amendment", "101st amendment", "86th amendment", "constitutional amendment"],
    },
    {
        "slug": "constitutional-and-non-constitutional-bodies",
        "title": "Constitutional and Non-Constitutional Bodies",
        "question_count": 49,
        "keywords": ["constitutional bod", "non-constitutional", "upsc", "tnpsc", "spsc", "cag", "comptroller and auditor general", "article 148", "niti aayog", "finance commission", "gst council", "ncsc", "ncst", "ncbc"],
    },
    {
        "slug": "parts-schedules-of-the-constitution",
        "title": "Parts & Schedules of the Constitution",
        "question_count": 15,
        "keywords": ["parts and schedules", "schedule", "eighth schedule", "ninth schedule", "tenth schedule", "seventh schedule", "twelfth schedule", "official language", "22 languages"],
    },
    {
        "slug": "indias-foreign-policy",
        "title": "India's Foreign Policy",
        "question_count": 26,
        "keywords": ["foreign policy", "panchsheel", "non-aligned", "nam", "gujral doctrine", "look east", "act east", "article 51"],
    },
    {
        "slug": "indias-international-relations",
        "title": "India's International Relations",
        "question_count": 23,
        "keywords": ["international relations", "saarc", "brics", "bimstec", "asean", "united nations", "g20", "sco", "neighbourhood first"],
    },
]

_cached_topics: Optional[list[dict]] = None
_cache_timestamp: float = 0.0
_CACHE_TTL_SECONDS = 6 * 3600


def _refresh_live_topic_counts() -> list[dict]:
    """Fetch public question counts from https://tnpscmaster.in/subjects/indian-polity."""
    global _cached_topics, _cache_timestamp
    now = time.time()
    if _cached_topics is not None and (now - _cache_timestamp) < _CACHE_TTL_SECONDS:
        return _cached_topics

    merged = [dict(item) for item in DEFAULT_TNPSCMASTER_TOPICS]
    try:
        headers = {"User-Agent": "TNPSC-Polity-AI/1.0 (Educational Syllabus Indexer)"}
        with httpx.Client(timeout=6.0, follow_redirects=True, headers=headers) as client:
            resp = client.get(TNPSCMASTER_POLITY_INDEX_URL)
            if resp.status_code == 200:
                body = resp.text
                # Extract live question counts per topic slug from public index HTML
                by_slug = {item["slug"]: item for item in merged}
                pattern = re.compile(
                    r'href="/subjects/indian-polity/([a-z0-9-]+)"[^>]*>(.*?)</a>',
                    flags=re.S | re.I,
                )
                for slug, inner in pattern.findall(body):
                    clean_inner = html.unescape(re.sub(r"<[^>]+>", " ", inner))
                    cnt_match = re.search(r"(\d+)\s*questions", clean_inner, flags=re.I)
                    if slug in by_slug and cnt_match:
                        by_slug[slug]["question_count"] = int(cnt_match.group(1))
    except Exception as exc:
        logger.debug("Using cached tnpscmaster.in topic catalog (live fetch skipped: %s)", exc)

    _cached_topics = merged
    _cache_timestamp = now
    return merged


def match_tnpscmaster_topics(
    query: str,
    retrieved_chapters: Optional[list[str]] = None,
    max_results: int = 3,
    allow_live_refresh: bool = False,
) -> list[ExternalPYQTopic]:
    """
    Match a student's query (plus retrieved Laxmikanth chapter names) to the most
    relevant TNPSC Master Indian Polity PYQ topic pages.
    """
    catalog = _refresh_live_topic_counts() if allow_live_refresh else DEFAULT_TNPSCMASTER_TOPICS
    query_lower = (query or "").lower()
    chapter_lower = " ".join(retrieved_chapters or []).lower()

    scored: list[ExternalPYQTopic] = []
    for entry in catalog:
        score = 0.0
        title_lower = entry["title"].lower()
        if title_lower in query_lower:
            score += 6.0
        if chapter_lower and title_lower in chapter_lower:
            score += 4.0

        for kw in entry["keywords"]:
            kw_l = kw.lower()
            weight = 3.0 if " " in kw_l else 1.5
            if kw_l in query_lower:
                score += weight
            elif chapter_lower and kw_l in chapter_lower:
                score += weight * 0.75

        if score >= 1.5:
            scored.append(
                ExternalPYQTopic(
                    slug=entry["slug"],
                    title=entry["title"],
                    url=f"{TNPSCMASTER_POLITY_INDEX_URL}/{entry['slug']}",
                    question_count=entry["question_count"],
                    relevance_score=round(min(1.0, score / 8.0), 3),
                )
            )

    scored.sort(key=lambda item: (item.relevance_score, item.question_count), reverse=True)
    return scored[:max_results]
