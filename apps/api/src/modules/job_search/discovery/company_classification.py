"""Conservative company listing taxonomy and evidence-based India eligibility."""

import re

from ..security import sanitize_external_html
from .normalization import infer_remote_type

_ADJACENT = re.compile(
    r"\b(?:technical (?:product|program|project) manager|technical writer|ux designer|ui designer|"
    r"ux researcher|product designer|solutions architect|developer advocate)\b", re.IGNORECASE,
)
_TECHNICAL = re.compile(
    r"\b(?:(?:software|frontend|front end|backend|back end|full stack|fullstack|platform|data|"
    r"security|cloud|infrastructure|machine learning|qa|test automation|site reliability|"
    r"devops|network|mobile|embedded|systems) (?:engineer|developer|architect)|"
    r"(?:software|web|mobile|iOS|Android|Python|Java|JavaScript|React|Golang|Rust) developer|"
    r"data scientist|cybersecurity analyst|database administrator|engineering manager|"
    r"software (?:development|test) engineer|machine learning scientist)\b", re.IGNORECASE,
)
_EXCLUDED = re.compile(r"\b(?:recruiter|talent acquisition|sales|account executive|marketing|human resources)\b", re.IGNORECASE)
_INDIA = re.compile(
    r"\b(?:india|bengaluru|bangalore|hyderabad|chennai|pune|mumbai|delhi|noida|gurugram|gurgaon|kolkata|ahmedabad)\b"
    r"|,\s*(?:IN|IND)(?=\s*(?:$|[;,/)]))", re.IGNORECASE,
)
_INDIA_EXCLUDED = re.compile(
    r"\b(?:excluding|except) india\b|\bindia\b[^.!?;\n]{0,45}\b(?:ineligible|not eligible|not considered|not accepted|excluded)\b", re.IGNORECASE,
)
_INDIA_ACCEPTED = re.compile(
    r"\b(?:applicants?|candidates?) (?:based in|from|in) india\b[^.!?;\n]{0,45}\b(?:eligible|welcome|accepted|may apply)\b|"
    r"\b(?:open to|eligible to|welcome) (?:applicants?|candidates?) (?:from|in|based in) india\b", re.IGNORECASE,
)
_WORLDWIDE_ACCEPTED = re.compile(
    r"\b(?:open to (?:applicants|candidates) worldwide|(?:applicants|candidates) worldwide (?:welcome|may apply)|"
    r"work from anywhere in the world)\b", re.IGNORECASE,
)
_NEGATED_ACCESS = re.compile(r"\b(?:not|never|cannot|can't|no longer)\b", re.IGNORECASE)
_FOREIGN = r"(?:the )?(?:united states(?: of america)?|u\.?s\.?a?\.?|united kingdom|u\.?k\.?|canada|european union|eu|australia|germany|singapore)"
_FOREIGN_ONLY = re.compile(
    rf"\b{_FOREIGN}\s+only\b|\bmust (?:currently )?(?:be based|reside|be located|live) in {_FOREIGN}(?=\s*(?:$|[.!?;\n]))", re.IGNORECASE,
)
_WORK_AUTH = re.compile(r"\b(?:work authori[sz]ation|right to work|authori[sz]ed to work)\b", re.IGNORECASE)
_NO_VISA = re.compile(r"\b(?:no|without) (?:work )?visa sponsorship\b|\b(?:visa sponsorship|sponsorship) (?:is )?not (?:available|offered|provided)\b|\b(?:cannot|unable to|do not) sponsor\b", re.IGNORECASE)
_VISA = re.compile(r"\b(?:visa sponsorship (?:is )?(?:available|offered|provided)|(?:we (?:can|will) sponsor|visa sponsorship is supported))\b", re.IGNORECASE)
_NO_RELOCATION = re.compile(r"\bno relocation (?:assistance|support)\b|\brelocation (?:assistance |support )?(?:is )?not (?:available|provided|offered)\b", re.IGNORECASE)
_RELOCATION = re.compile(r"\brelocation (?:assistance |support |package )?(?:is )?(?:available|provided|offered)\b", re.IGNORECASE)


def role_category(title: str) -> str:
    title = " ".join(re.sub(r"[^\w]+", " ", title.lower()).split())
    if _EXCLUDED.search(title):
        return "other"
    if _ADJACENT.search(title):
        return "adjacent"
    return "technical" if _TECHNICAL.search(title) else "other"


def _support(lines, positive, negative):
    yes = next((line for line in lines if positive.search(line) and not negative.search(line)), None)
    no = next((line for line in lines if negative.search(line)), None)
    if bool(yes) != bool(no):
        return {"status": "yes" if yes else "no", "evidence": (yes or no)[:240]}
    if yes and no:
        return {"status": "unknown", "evidence": [yes[:240], no[:240]]}
    return None


def assess_india(posting, *, india_based_only=False):
    text = sanitize_external_html(posting.description_html_or_text[:64_000])
    lines = [line.strip() for line in re.split(r"[!?;\n]|(?<=\.)\s+", text) if line.strip()]
    location = (posting.location_raw or "").strip()[:240]
    country = str(posting.raw_metadata.get("work_location_country") or "").strip()[:120]
    remote = infer_remote_type(posting.remote_hint, location, posting.title) == "remote"
    positive = next((line for line in lines if not _NEGATED_ACCESS.search(line) and (
        (_INDIA_ACCEPTED.search(line) and (not india_based_only or remote))
        or (not india_based_only and _WORLDWIDE_ACCEPTED.search(line))
    )), None)
    if not positive and _INDIA.search(location) and not _INDIA_EXCLUDED.search(location):
        positive = location
    elif not positive and country.casefold() in {"in", "ind", "india"}:
        positive = f"Structured work location country: {country}"
    negative = next((line for line in [location, *lines] if _INDIA_EXCLUDED.search(line) or _FOREIGN_ONLY.search(line)), None)
    status = "unknown"
    if bool(positive) != bool(negative):
        status = "eligible" if positive else "ineligible"
    result = {"status": status, "evidence": [entry[:240] for entry in (positive, negative) if entry]}
    if location:
        result["advertised_location"] = location
    if negative:
        result["location_restriction"] = negative[:240]
    work_auth = next((line for line in lines if _WORK_AUTH.search(line)), None)
    if work_auth:
        result["work_authorization"] = work_auth[:240]
    for key, yes, no in (("visa_sponsorship", _VISA, _NO_VISA), ("relocation", _RELOCATION, _NO_RELOCATION)):
        value = _support(lines, yes, no)
        if value is not None:
            result[key] = value
    return result
