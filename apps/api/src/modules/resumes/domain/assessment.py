"""Deterministic ATS alignment & readability assessment.

Adapted from Resume-Matcher (Apache-2.0, commit 959e4587dab33d7ff849d822b8182e11e7669dfc):
apps/backend/app/services/ats.py
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

ATS_POLICY_VERSION = "v1"

WEIGHTS: dict[str, float] = {
    "keyword_coverage": 0.40,
    "skills_coverage": 0.20,
    "title_match": 0.15,
    "section_completeness": 0.15,
    "date_consistency": 0.10,
}

_YEAR = r"(?:19|20)\d{2}"
_MONTH = (
    r"(?i:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?"
    r"|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_DATE_PATTERN = re.compile(
    rf"(?P<iso>\b{_YEAR}[-/]\d{{1,2}}\b)"
    rf"|(?P<numeric>\b\d{{1,2}}[/.-]{_YEAR}\b)"
    rf"|(?P<name_year>\b{_MONTH}\.?,?\s+{_YEAR}\b)"
    rf"|(?P<year>\b{_YEAR}\b)"
)


@dataclass(frozen=True)
class ATSAssessmentResult:
    keyword_coverage: float | None
    skills_coverage: float | None
    title_match: float | None
    section_completeness: float
    date_consistency: float | None
    overall_alignment: float
    matched_keywords: list[str]
    missing_keywords: list[str]
    readability_issues: list[str]


def flatten_resume_text(content: dict[str, Any]) -> str:
    parts: list[str] = []

    def _walk(obj: Any) -> None:
        if isinstance(obj, str):
            clean = re.sub(r"<[^>]+>", " ", obj).strip()
            if clean:
                parts.append(clean)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("metadata", "picture"):
                    continue
                _walk(v)

    _walk(content)
    return " ".join(parts)


def assess_resume_ats(
    *,
    content_json: dict[str, Any],
    job_title: str | None = None,
    job_skills: list[str] | None = None,
    job_description: str | None = None,
) -> ATSAssessmentResult:
    """Compute deterministic ATS alignment breakdown without fabricating employer guarantees."""
    full_text = flatten_resume_text(content_json)
    low_text = full_text.lower()
    issues: list[str] = []

    # 1. Section completeness (15%)
    basics = content_json.get("basics") or {}
    sections = content_json.get("sections") or {}
    checks = [
        bool((basics.get("name") or "").strip()),
        bool((basics.get("email") or "").strip()),
        bool(((content_json.get("summary") or {}).get("content") or "").strip()),
        bool(((sections.get("experience") or {}).get("items")) or ((sections.get("projects") or {}).get("items"))),
        bool((sections.get("education") or {}).get("items")),
        bool((sections.get("skills") or {}).get("items")),
    ]
    if not checks[0] or not checks[1]:
        issues.append("Missing contact name or email in basics section.")
    if not checks[2]:
        issues.append("Professional summary is empty.")
    if not checks[5]:
        issues.append("Skills section has no listed items.")
    section_completeness = round(sum(1 for c in checks if c) / len(checks), 4)

    # 2. Date consistency (10%)
    date_styles: list[str] = []
    for bucket in ("experience", "education", "projects"):
        for item in (sections.get(bucket) or {}).get("items") or []:
            period = str(item.get("period") or item.get("date") or "").strip()
            if not period:
                continue
            m = _DATE_PATTERN.search(period)
            if m and m.lastgroup:
                date_styles.append(m.lastgroup)
    if len(date_styles) >= 2:
        dominant = max(date_styles.count(s) for s in set(date_styles))
        date_consistency: float | None = round(dominant / len(date_styles), 4)
        if date_consistency < 0.8:
            issues.append("Mixed date formats across experience/education entries.")
    else:
        date_consistency = None

    # 3. Skills coverage (20%) & Keyword coverage (40%)
    skills_list = [s.strip() for s in (job_skills or []) if s and s.strip()]
    matched_kw: list[str] = []
    missing_kw: list[str] = []
    if skills_list:
        for sk in skills_list:
            if sk.lower() in low_text:
                matched_kw.append(sk)
            else:
                missing_kw.append(sk)
        skills_coverage: float | None = round(len(matched_kw) / len(skills_list), 4)
    else:
        skills_coverage = None

    if job_description:
        stopwords = {
            "and", "the", "with", "for", "you", "our", "that", "this", "will", "are", "from",
            "have", "has", "your", "about", "who", "what", "when", "where", "how", "can", "all",
            "more", "work", "team", "role", "join", "including", "such", "their", "they", "them",
        }
        freq: dict[str, int] = {}
        for tok in re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]{2,}", job_description.lower()):
            if tok not in stopwords:
                freq[tok] = freq.get(tok, 0) + 1
        top_tokens = [k for k, _ in sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:25]]
        if top_tokens:
            hits = sum(1 for tok in top_tokens if tok in low_text)
            keyword_coverage: float | None = round(hits / len(top_tokens), 4)
        else:
            keyword_coverage = None
    else:
        keyword_coverage = skills_coverage

    # 4. Title match (15%)
    if job_title:
        headline = str(basics.get("headline") or "").lower()
        summary = str((content_json.get("summary") or {}).get("content") or "").lower()
        jt = job_title.lower().strip()
        if jt in headline:
            title_match: float | None = 1.0
        elif jt in summary:
            title_match = 0.75
        else:
            words = [w for w in re.findall(r"[a-z0-9]+", jt) if len(w) > 2]
            overlap = sum(1 for w in words if w in low_text) / max(len(words), 1)
            title_match = round(min(0.6, overlap * 0.6), 4)
    else:
        title_match = None

    # Composite score re-normalized over available dimensions
    dim_map = {
        "keyword_coverage": keyword_coverage,
        "skills_coverage": skills_coverage,
        "title_match": title_match,
        "section_completeness": section_completeness,
        "date_consistency": date_consistency,
    }
    total_w = sum(WEIGHTS[k] for k, v in dim_map.items() if v is not None)
    overall = (
        sum(WEIGHTS[k] * v for k, v in dim_map.items() if v is not None) / total_w
        if total_w > 0
        else section_completeness
    )

    return ATSAssessmentResult(
        keyword_coverage=keyword_coverage,
        skills_coverage=skills_coverage,
        title_match=title_match,
        section_completeness=section_completeness,
        date_consistency=date_consistency,
        overall_alignment=round(overall, 4),
        matched_keywords=matched_kw,
        missing_keywords=missing_kw,
        readability_issues=issues,
    )
