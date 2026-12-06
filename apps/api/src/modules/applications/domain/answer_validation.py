"""Ordered 5-tier screening question answer resolution (no fabrication of sensitive claims)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ResolvedAnswer:
    proposed_answer: str
    answer_source: str  # profile | answer_bank | evidence | ai_draft | unanswered
    evidence_refs: list[str]
    confidence: float
    requires_confirmation: bool


def resolve_question_answer(
    *,
    field_key: str,
    label: str,
    sensitive_category: str | None,
    profile_email: str | None,
    profile_prefs: dict[str, Any],
    answer_bank: dict[str, str],
    evidence_skills: list[str],
    valid_refs: set[str],
) -> ResolvedAnswer:
    """Resolve an application field deterministically across tiers 1-3 before AI/human."""
    key_low = field_key.lower()
    lbl_low = label.lower()

    # Sensitive categories ALWAYS require explicit candidate confirmation if not in Answer Bank
    if sensitive_category in ("work_authorization", "compensation", "eeoc_demographic", "availability"):
        bank_hit = answer_bank.get(key_low) or answer_bank.get(sensitive_category)
        if bank_hit:
            return ResolvedAnswer(
                proposed_answer=bank_hit,
                answer_source="answer_bank",
                evidence_refs=[],
                confidence=0.95,
                requires_confirmation=True,
            )
        return ResolvedAnswer(
            proposed_answer="",
            answer_source="unanswered",
            evidence_refs=[],
            confidence=0.0,
            requires_confirmation=True,
        )

    # Tier 1: Confirmed profile basics
    full_name = str(profile_prefs.get("full_name") or "").strip()
    if ("first_name" in key_low or "first name" in lbl_low) and full_name:
        return ResolvedAnswer(full_name.split()[0], "profile", [], 1.0, False)
    if ("last_name" in key_low or "last name" in lbl_low) and full_name:
        parts = full_name.split()
        return ResolvedAnswer(parts[-1] if len(parts) > 1 else full_name, "profile", [], 1.0, False)
    if ("name" in key_low or "full name" in lbl_low) and full_name:
        return ResolvedAnswer(full_name, "profile", [], 1.0, False)
    if ("email" in key_low or "email" in lbl_low) and profile_email:
        return ResolvedAnswer(profile_email, "profile", [], 1.0, False)

    # Tier 2: Candidate Answer Bank
    for bank_key, bank_val in answer_bank.items():
        if bank_key == key_low or bank_key in lbl_low:
            return ResolvedAnswer(bank_val, "answer_bank", [], 0.9, False)

    # Tier 3: Verified CandidateEvidence
    if any(k in lbl_low for k in ("skill", "technologies", "stack")) and evidence_skills:
        return ResolvedAnswer(
            ", ".join(evidence_skills[:10]),
            "evidence",
            sorted(valid_refs)[:3],
            0.85,
            False,
        )

    # Tier 5: Require candidate intervention rather than guessing
    return ResolvedAnswer("", "unanswered", [], 0.0, True)
