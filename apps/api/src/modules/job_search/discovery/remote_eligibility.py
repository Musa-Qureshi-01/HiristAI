"""Evidence-based India screening for staged remote-feed observations."""

from __future__ import annotations

import re
from dataclasses import dataclass
from hashlib import sha256

from ..providers.contracts import RawJobPosting
from ..security import sanitize_external_html
from .company_classification import assess_india, role_category

_INDIA = {"india", "in", "ind"}
_WORLDWIDE = {"anywhere", "anywhere in the world", "worldwide", "world wide", "global", "remote worldwide"}
_REGIONS = {"asia", "apac", "asia pacific", "asia-pacific", "south asia", "south asian", "asia & pacific"}
_FOREIGN = {
    "us", "usa", "united states", "united states of america", "uk", "united kingdom", "canada",
    "europe", "eu", "emea", "latin america", "latam", "north america", "south america", "africa",
    "australia", "new zealand", "singapore", "germany", "france", "spain", "italy", "poland",
    "netherlands", "ireland", "sweden", "portugal", "brazil", "argentina", "mexico", "japan",
    "china", "hong kong", "philippines", "thailand", "vietnam", "malaysia", "indonesia",
    "pakistan", "bangladesh", "sri lanka", "nepal", "uae", "united arab emirates", "south africa",
}
_EXCLUDE_INDIA = re.compile(
    r"\b(?:excluding|except(?: for)?|not (?:in|from)|no (?:applicants|candidates) from) india\b"
    r"|\bindia\b[^.!?;\n]{0,45}\b(?:ineligible|not eligible|not accepted|excluded)\b",
    re.IGNORECASE,
)
_FOREIGN_WORK_AUTH = re.compile(
    r"\b(?:must (?:already )?(?:have (?:the )?right to work|be authori[sz]ed to work)|"
    r"(?:valid )?work authori[sz]ation (?:is )?required) (?:in|for) (?:the )?"
    r"(?:united states|u\.?s\.?a?\.?|united kingdom|u\.?k\.?|canada|eu|singapore|australia)\b",
    re.IGNORECASE,
)
_FOREIGN_ONLY = re.compile(
    r"\bonly (?:in|from|within) (?:the )?(?:united states|u\.?s\.?a?\.?|united kingdom|u\.?k\.?|"
    r"canada|europe|eu|singapore|australia)\b",
    re.IGNORECASE,
)


def _key(value):
    return " ".join(value.casefold().split()) if isinstance(value, str) else ""


def _region_tokens(value):
    entries = value if isinstance(value, list) else [value]
    return sorted({
        re.sub(r"\s+only$", "", re.sub(r"^only\s+|^remote\s*[-:]\s*", "", _key(token))).strip()
        for entry in entries if isinstance(entry, str)
        for token in re.split(r"[,;|/]|\s+(?:or|and)\s+", entry)
        if _key(token)
    })


@dataclass(frozen=True)
class Geography:
    status: str
    reason: str
    tokens: tuple[str, ...] = ()

    @property
    def scope_key(self):
        if self.status != "eligible" or not self.tokens:
            return None
        tokens = ("worldwide",) if any(token in _WORLDWIDE for token in self.tokens) else self.tokens
        return "remote:" + sha256("|".join(tokens).encode()).hexdigest()


def _geography(value):
    raw = " ".join(value) if isinstance(value, list) and all(isinstance(v, str) for v in value) else _key(value)
    if _EXCLUDE_INDIA.search(raw):
        return Geography("ineligible", "explicit_india_exclusion")
    tokens = tuple(_region_tokens(value))
    if not tokens:
        return Geography("unknown", "missing_geography")
    # An explicit named country or worldwide scope is positive only for a
    # structured eligibility field; a regional label alone remains provisional.
    normalized = tuple(sorted({"india" if token in _INDIA else token for token in tokens}))
    if any(token in _INDIA or token in _WORLDWIDE for token in tokens):
        return Geography("eligible", "explicit_india_or_worldwide", normalized)
    if all(token in _FOREIGN for token in tokens):
        return Geography("ineligible", "explicit_foreign_geography", normalized)
    if any(token in _REGIONS for token in tokens):
        return Geography("unknown", "regional_india_possible", normalized)
    return Geography("unknown", "unrecognized_geography", normalized)


def provider_geography(source_id, posting):
    metadata = posting.raw_metadata
    if source_id != "himalayas":
        return _geography(metadata.get("geography"))
    countries = metadata.get("country_restrictions")
    offsets = metadata.get("timezone_restrictions")
    if isinstance(countries, list) and all(isinstance(v, str) and v.strip() for v in countries):
        country = _geography(countries) if countries else Geography("eligible", "unrestricted_countries", ("worldwide",))
        # Himalayas returns an explicit country allowlist. Omission of India
        # from a valid country list excludes applicants in India.
        if countries and country.status == "unknown" and not any(token in _REGIONS for token in country.tokens):
            country = Geography("ineligible", "india_absent_from_country_allowlist", country.tokens)
    else:
        country = Geography("unknown", "missing_country_restrictions")
    if country.status == "ineligible":
        return country
    if not isinstance(offsets, list) or not all(type(v) in (int, float) and -12 <= v <= 14 for v in offsets):
        return Geography("unknown", "missing_timezone_restrictions", country.tokens)
    if offsets and 5.5 not in offsets:
        return Geography("ineligible", "ist_not_allowed", country.tokens)
    if country.status != "eligible":
        return country
    return Geography("eligible", "india_and_ist_allowed", country.tokens)


def page_geography(data):
    """Use applicant restrictions, not the employer office's address."""
    if not isinstance(data, dict) or _key(data.get("jobLocationType")) != "telecommute":
        return Geography("unknown", "missing_remote_applicant_scope")
    values = data.get("applicantLocationRequirements")
    entries = values if isinstance(values, list) else [values]
    names = []
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            return Geography("unknown", "missing_remote_applicant_scope")
        names.append(entry["name"])
    return _geography(names)


def _text_evidence(posting, description):
    value = sanitize_external_html(description[:64_000]) if isinstance(description, str) else ""
    text = assess_india(posting.model_copy(update={
        "description_html_or_text": value, "location_raw": None, "raw_metadata": {},
    }))
    restriction = bool(text.get("location_restriction") or _EXCLUDE_INDIA.search(value) or _FOREIGN_ONLY.search(value))
    work_auth = bool(_FOREIGN_WORK_AUTH.search(value))
    positive = text["status"] == "eligible" or (
        text["status"] == "unknown" and restriction and len(text.get("evidence", [])) > 1
    )
    return {**text, "foreign_work_authorization": work_auth, "explicit_negative": restriction or work_auth,
            "explicit_positive": positive}


def assess_remote_india(source_id, posting: RawJobPosting, *, listing_data=None, employer_data=None,
                        application_data=None) -> dict:
    """Keep provider, listing, employer and description evidence separately."""
    provider = provider_geography(source_id, posting)
    listing = page_geography(listing_data)
    employer = page_geography(employer_data)
    application = page_geography(application_data)
    descriptions = {
        "description": _text_evidence(posting, f"{posting.title}\n{posting.description_html_or_text}"),
        "listing_description": _text_evidence(posting, (listing_data or {}).get("description")),
        "employer_description": _text_evidence(posting, (employer_data or {}).get("description")),
        "application_description": _text_evidence(posting, (application_data or {}).get("description")),
    }
    geographies = (provider, listing, employer, application)
    positive = any(item["explicit_positive"] for item in descriptions.values()) or any(item.status == "eligible" for item in geographies)
    excluded = any(item["explicit_negative"] for item in descriptions.values()) or any(item.status == "ineligible" for item in geographies)
    if positive and excluded:
        status, reason = "unknown", "conflicting_eligibility_evidence"
    elif excluded:
        status, reason = "ineligible", "explicit_restriction"
    elif positive:
        # Himalayas explicitly requires both country and timezone evidence.
        if source_id == "himalayas" and provider.status != "eligible":
            status, reason = "unknown", "incomplete_himalayas_restrictions"
        else:
            status, reason = "eligible", "explicit_eligibility"
    else:
        status, reason = "unknown", "insufficient_eligibility_evidence"
    return {
        "status": status, "reason": reason, "role_category": role_category(posting.title),
        "provider": {"status": provider.status, "reason": provider.reason, "tokens": list(provider.tokens)},
        "listing": {"status": listing.status, "reason": listing.reason, "tokens": list(listing.tokens)},
        "employer": {"status": employer.status, "reason": employer.reason, "tokens": list(employer.tokens)},
        "application": {"status": application.status, "reason": application.reason, "tokens": list(application.tokens)},
        **descriptions,
        "foreign_work_authorization": any(item["foreign_work_authorization"] for item in descriptions.values()),
    }

