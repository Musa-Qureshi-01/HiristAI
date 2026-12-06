"""ESCO-aligned skill taxonomy, alias normalization, and related-not-equivalent rules."""

from __future__ import annotations

from rapidfuzz import fuzz

TAXONOMY_VERSION = "v1"

# Canonical skill -> (category, aliases, related_non_equivalent)
SKILL_CATALOG: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "Python": ("language", ("python3", "py", "cpython"), ("Ruby", "Go")),
    "FastAPI": ("framework", ("fast-api", "fast api"), ("Django", "Flask", "Express")),
    "Django": ("framework", ("django rest framework", "drf"), ("FastAPI", "Flask")),
    "PostgreSQL": ("database", ("postgres", "psql", "pg", "pgvector"), ("MySQL", "SQLite")),
    "SQL": ("database", ("structured query language", "tsql", "plpgsql"), ("NoSQL",)),
    "Redis": ("datastore", ("valkey", "redis cache"), ("Memcached", "RabbitMQ")),
    "Celery": ("distributed", ("celery beat", "celery workers"), ("RQ", "Dramatiq")),
    "TypeScript": ("language", ("ts",), ("JavaScript",)),
    "JavaScript": ("language", ("js", "ecmascript", "es6"), ("TypeScript",)),
    "React": ("frontend", ("reactjs", "react.js"), ("Next.js", "Vue")),
    "Next.js": ("frontend", ("nextjs", "next"), ("React", "Remix")),
    "Node.js": ("runtime", ("nodejs", "node"), ("Deno", "Bun")),
    "Go": ("language", ("golang",), ("Rust", "Python")),
    "Rust": ("language", ("rustlang",), ("Go", "C++")),
    "Java": ("language", ("jvm", "jdk"), ("Kotlin", "C#")),
    "Docker": ("devops", ("containers", "dockerfile"), ("Podman", "Kubernetes")),
    "Kubernetes": ("devops", ("k8s", "eks", "gke"), ("Docker", "ECS")),
    "Terraform": ("devops", ("iac", "opentofu"), ("Pulumi", "CloudFormation")),
    "AWS": ("cloud", ("amazon web services", "ec2", "s3", "ecs", "lambda"), ("GCP", "Azure")),
    "GCP": ("cloud", ("google cloud", "google cloud platform"), ("AWS", "Azure")),
    "Azure": ("cloud", ("microsoft azure",), ("AWS", "GCP")),
    "Pytest": ("testing", ("py.test",), ("unittest", "Vitest")),
    "Playwright": ("testing", ("playwright-python",), ("Selenium", "Cypress")),
    "LLM": ("ai", ("large language models", "genai", "litellm"), ("ML", "RAG")),
    "RAG": ("ai", ("retrieval augmented generation", "vector search"), ("LLM",)),
    "Git": ("tooling", ("github", "gitlab"), ()),
}

_ALIAS_INDEX: dict[str, str] = {}
for _canon, (_cat, _aliases, _rel) in SKILL_CATALOG.items():
    _ALIAS_INDEX[_canon.lower()] = _canon
    for _alias in _aliases:
        _ALIAS_INDEX[_alias.lower()] = _canon


def normalize_skill(raw: str) -> str:
    """Normalize a skill string to its canonical taxonomy name using exact + RapidFuzz alias lookup."""
    cleaned = raw.strip()
    if not cleaned:
        return ""
    low = cleaned.lower()
    if low in _ALIAS_INDEX:
        return _ALIAS_INDEX[low]

    best_match = ""
    best_score = 0.0
    for alias, canon in _ALIAS_INDEX.items():
        if len(alias) < 3 or len(low) < 3:
            continue
        score = fuzz.ratio(low, alias)
        if score >= 90.0 and score > best_score:
            best_score = score
            best_match = canon
    return best_match or cleaned


def normalize_skills(items: list[str]) -> list[str]:
    """Normalize and deduplicate a list of skills preserving order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        norm = normalize_skill(item)
        if norm and norm.lower() not in seen:
            seen.add(norm.lower())
            out.append(norm)
    return out


def related_skills_for(canonical_skill: str) -> list[str]:
    """Return related-but-not-equivalent skills for partial credit / gap explanation."""
    entry = SKILL_CATALOG.get(canonical_skill)
    return list(entry[2]) if entry else []
