"""Deterministic normalization, URL canonicalization, and skill/experience extraction."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_TRACKING_PARAMS = {"gh_src", "ref", "source", "trk", "fbclid", "gclid"}

_COUNTRY_REGION_MAP: list[tuple[tuple[str, ...], str, str]] = [
    (("india", "bengaluru", "bangalore", "mumbai", "delhi", "hyderabad", "pune", "chennai", "noida", "gurgaon"), "IN", "india"),
    (("united states", "usa", "san francisco", "new york", "seattle", "austin", "boston", "canada", "toronto", "vancouver"), "US/CA", "north_america"),
    (("sweden", "stockholm", "norway", "oslo", "denmark", "copenhagen", "finland", "helsinki", "iceland"), "NORDICS", "nordics"),
    (("united kingdom", "uk", "london", "germany", "berlin", "munich", "france", "paris", "netherlands", "amsterdam", "ireland", "dublin", "spain", "poland"), "EU/UK", "europe"),
    (("uae", "dubai", "abu dhabi", "saudi", "riyadh", "qatar", "doha", "israel", "tel aviv"), "MENA", "middle_east"),
    (("singapore", "australia", "sydney", "melbourne", "japan", "tokyo", "korea", "seoul", "indonesia", "vietnam"), "APAC", "apac"),
]

_KNOWN_SKILLS = [
    "Python", "FastAPI", "Django", "Flask", "SQLAlchemy", "PostgreSQL", "pgvector",
    "Redis", "Celery", "TypeScript", "JavaScript", "React", "Next.js", "Node.js",
    "Go", "Rust", "Java", "Spring Boot", "Kotlin", "C++", "C#", ".NET",
    "Docker", "Kubernetes", "Terraform", "AWS", "GCP", "Azure", "Linux",
    "GraphQL", "REST", "gRPC", "Kafka", "Playwright", "Pytest", "PyTorch",
    "TensorFlow", "LLM", "RAG", "LangChain", "SQL", "NoSQL", "MongoDB", "Git",
]

_EXPERIENCE_RE = re.compile(r"\b(\d{1,2})\s*(?:\+|to|-|–)?\s*(?:\d{1,2}\s*)?years?\s+(?:of\s+)?experience\b", re.IGNORECASE)


def canonicalize_url(raw_url: str) -> str:
    """Normalize URL and strip tracking query parameters."""
    parsed = urlparse(raw_url.strip())
    kept_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    ]
    clean_path = parsed.path.rstrip("/") or "/"
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            clean_path,
            "",
            urlencode(sorted(kept_params)),
            "",
        )
    )


def normalize_text_key(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", value.lower())).strip()


def infer_region_and_country(location_raw: str | None, fallback_region: str = "unknown") -> tuple[str | None, str]:
    if not location_raw:
        return None, fallback_region
    low = location_raw.lower()
    for tokens, country, region in _COUNTRY_REGION_MAP:
        if any(tok in low for tok in tokens):
            return country, region
    return None, fallback_region


def infer_remote_type(remote_hint: str | None, location_raw: str | None, title: str) -> str:
    combined = " ".join(p for p in (remote_hint, location_raw, title) if p).lower()
    if "hybrid" in combined:
        return "hybrid"
    if "remote" in combined or "work from home" in combined or "wfh" in combined:
        return "remote"
    if "on-site" in combined or "onsite" in combined or "in-office" in combined:
        return "onsite"
    return "unknown"


def infer_employment_type(hint: str | None, title: str) -> str:
    combined = " ".join(p for p in (hint, title) if p).lower()
    if "intern" in combined:
        return "internship"
    if "contract" in combined or "freelance" in combined:
        return "contract"
    if "part-time" in combined or "part time" in combined:
        return "part_time"
    if "full-time" in combined or "full time" in combined or "permanent" in combined:
        return "full_time"
    return "unknown"


def infer_seniority(title: str) -> str:
    low = title.lower()
    if "intern" in low:
        return "intern"
    if "principal" in low or "staff" in low:
        return "staff"
    if "lead" in low or "manager" in low or "head" in low:
        return "lead"
    if "senior" in low or "sr." in low or "sr " in low:
        return "senior"
    if "junior" in low or "jr." in low or "entry" in low or "graduate" in low:
        return "entry"
    if "engineer" in low or "developer" in low or "analyst" in low:
        return "mid"
    return "unknown"


def extract_skills_deterministic(text: str) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    for skill in _KNOWN_SKILLS:
        pattern = rf"(?<!\w){re.escape(skill)}(?!\w)"
        if re.search(pattern, text, re.IGNORECASE):
            found.append(skill)
    return found


def extract_experience_years(text: str) -> float | None:
    if not text:
        return None
    matches = [int(m.group(1)) for m in _EXPERIENCE_RE.finditer(text) if int(m.group(1)) <= 25]
    return float(min(matches)) if matches else None


def compute_content_hash(description_text: str) -> str:
    return hashlib.sha256(description_text.encode("utf-8")).hexdigest()


def compute_fingerprint(company_name: str, title: str, country_or_region: str) -> str:
    base = "|".join(
        [
            normalize_text_key(company_name),
            normalize_text_key(title),
            normalize_text_key(country_or_region),
        ]
    )
    return hashlib.sha256(base.encode("utf-8")).hexdigest()
