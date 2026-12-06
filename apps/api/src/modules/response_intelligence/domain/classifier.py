"""Deterministic-first recruitment email classifier with optional AIGateway fallback."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Literal

from hirest_ai import AIGateway, ModelTier, wrap_untrusted_text
from hirest_integrations import NormalizedMessage, extract_safe_links
from pydantic import BaseModel, Field

ResponseCategory = Literal[
    "acknowledgement",
    "recruiter_outreach",
    "status_update",
    "shortlisted",
    "assessment",
    "interview_invite",
    "interview_reschedule",
    "document_request",
    "rejection",
    "offer",
    "withdrawn",
    "unrelated",
]

_REQ_ID_RE = re.compile(r"\b(?:req(?:uisition)?|job\s*id|ref(?:erence)?)\s*[:#-]?\s*([A-Z0-9\-]{4,24})\b", re.IGNORECASE)
_CONF_ID_RE = re.compile(r"\b(?:confirmation|receipt|application)\s*(?:id|number|#|no\.?)\s*[:#-]?\s*([A-Z0-9\-]{5,24})\b", re.IGNORECASE)
_MEETING_URL_RE = re.compile(r"https?://(?:[\w.-]+\.)?(?:zoom\.us|meet\.google\.com|teams\.microsoft\.com|calendly\.com|webex\.com)[^\s<>'\"]*", re.IGNORECASE)


class ExtractedResponse(BaseModel):
    category: ResponseCategory
    employer_name: str = ""
    job_title: str = ""
    requisition_id: str = ""
    confirmation_id: str = ""
    deadline_at: datetime | None = None
    interview_at: datetime | None = None
    interview_timezone: str = ""
    meeting_url: str = ""
    requested_action: str = ""
    evidence_refs: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    needs_review: bool = True
    classification_source: str = "deterministic"
    classifier_version: str = "det-v1"


def _deterministic_classify(msg: NormalizedMessage, safe_links: list[str]) -> ExtractedResponse:
    text = f"{msg.subject}\n{msg.snippet}\n{msg.body_text[:2500]}"
    low = text.lower()

    req_match = _REQ_ID_RE.search(text)
    conf_match = _CONF_ID_RE.search(text)
    meeting_url = ""
    for link in safe_links:
        if _MEETING_URL_RE.match(link):
            meeting_url = link
            break
    if not meeting_url:
        m = _MEETING_URL_RE.search(text)
        if m:
            meeting_url = m.group(0)

    employer = msg.sender_name.split(" via ")[0].split(" at ")[-1].strip() if msg.sender_name else ""
    if not employer and msg.sender_domain and not any(
        ats in msg.sender_domain for ats in ("greenhouse.io", "lever.co", "ashbyhq.com", "workday.com")
    ):
        employer = msg.sender_domain.split(".")[0].capitalize()

    evidence: list[str] = []
    category: ResponseCategory = "unrelated"
    confidence = 0.35
    requested_action = ""

    rules: list[tuple[ResponseCategory, tuple[str, ...], float, str]] = [
        ("offer", ("offer letter", "pleased to offer", "formal offer", "job offer", "compensation package"), 0.94, "Review and respond to offer."),
        ("interview_reschedule", ("reschedule", "updated interview", "new interview time", "moved your interview"), 0.91, "Confirm updated interview time."),
        ("interview_invite", ("interview invitation", "invite you to interview", "schedule an interview", "technical interview", "book a time", "phone screen"), 0.90, "Select or confirm interview slot."),
        ("assessment", ("coding challenge", "online assessment", "technical assessment", "hackerrank", "codility", "codesignal", "take-home"), 0.89, "Complete online assessment before deadline."),
        ("rejection", ("unfortunately", "not moving forward", "decided not to proceed", "other candidates", "not selected", "position has been filled"), 0.90, ""),
        ("withdrawn", ("role has been closed", "position has been cancelled", "requisition closed", "withdrawn"), 0.86, ""),
        ("document_request", ("additional documents", "please send your", "transcript", "work authorization document", "references", "upload your"), 0.84, "Provide requested documents."),
        ("shortlisted", ("shortlisted", "moved to the next stage", "advancing to", "next round"), 0.86, "Watch for scheduling follow-up."),
        ("acknowledgement", ("thank you for applying", "application received", "we received your application", "thanks for your application"), 0.92, ""),
        ("recruiter_outreach", ("reached out", "your background", "open role", "opportunity at", "recruiter"), 0.78, "Review outreach and reply if interested."),
        ("status_update", ("application status", "update on your application", "under review"), 0.76, ""),
    ]

    for cat, terms, base_conf, action in rules:
        matched = [t for t in terms if t in low]
        if matched:
            category = cat
            confidence = min(0.98, base_conf + 0.02 * (len(matched) - 1))
            requested_action = action
            evidence = [f"matched:{t}" for t in matched[:3]]
            break

    return ExtractedResponse(
        category=category,
        employer_name=employer[:255],
        job_title="",
        requisition_id=req_match.group(1) if req_match else "",
        confirmation_id=conf_match.group(1) if conf_match else "",
        meeting_url=meeting_url[:1024],
        requested_action=requested_action,
        evidence_refs=evidence,
        confidence=confidence,
        needs_review=confidence < 0.80 or category in ("unrelated", "status_update", "recruiter_outreach"),
        classification_source="deterministic",
        classifier_version="det-v1",
    )


def classify_recruitment_message(
    msg: NormalizedMessage,
    *,
    gateway: AIGateway | None = None,
    allow_ai: bool | None = None,
) -> ExtractedResponse:
    """Classify a normalized email deterministically first; invoke AIGateway only when permitted & uncertain."""
    safe_links = extract_safe_links(msg.raw_html, msg.body_text)
    det = _deterministic_classify(msg, safe_links)

    ai_allowed = (
        allow_ai
        if allow_ai is not None
        else os.getenv("ALLOW_EXTERNAL_AI_EMAIL_CLASSIFICATION", "false").lower() == "true"
    )
    if det.confidence >= 0.82 or not ai_allowed or gateway is None:
        return det

    try:
        resp = gateway.run_prompt(
            prompt_id="response_classify",
            version="v1",
            variables={
                "sender_email": msg.sender_email,
                "sender_domain": msg.sender_domain,
                "subject": msg.subject,
                "safe_links_json": json.dumps(safe_links[:8]),
                "untrusted_email": wrap_untrusted_text(
                    "untrusted_email", f"{msg.subject}\n\n{msg.body_text[:2500] or msg.snippet}"
                ),
            },
            response_schema=ExtractedResponse,
            tier=ModelTier.FAST,
        )
        out = resp.data
        out.classification_source = "ai_gateway"
        out.classifier_version = "ai-v1"
        out.needs_review = out.confidence < 0.80
        return out
    except Exception:
        return det

