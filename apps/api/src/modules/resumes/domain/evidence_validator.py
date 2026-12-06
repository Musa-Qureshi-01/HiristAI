"""Evidence grounding & locked-section guardrails (adapted from Career Ops & Resume-Matcher)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ValidatedSuggestion:
    section_key: str
    item_id: str | None
    field_path: str
    before_text: str
    after_text: str
    rationale: str
    evidence_refs: list[str]


def validate_suggestions(
    suggestions: list[dict],
    *,
    locked_sections: set[str],
    valid_evidence_refs: set[str],
) -> list[ValidatedSuggestion]:
    """Filter out suggestions that touch locked sections or lack valid evidence refs."""
    accepted: list[ValidatedSuggestion] = []
    allowed_refs = valid_evidence_refs | {"master_resume"}
    for item in suggestions:
        sec = str(item.get("section_key") or "").strip().lower()
        if not sec or sec in locked_sections:
            continue
        refs = [str(r).strip() for r in (item.get("evidence_refs") or []) if str(r).strip() in allowed_refs]
        if not refs:
            continue
        after = str(item.get("after_text") or "").strip()
        if not after:
            continue
        accepted.append(
            ValidatedSuggestion(
                section_key=sec,
                item_id=item.get("item_id"),
                field_path=str(item.get("field_path") or f"{sec}.content"),
                before_text=str(item.get("before_text") or ""),
                after_text=after,
                rationale=str(item.get("rationale") or "Aligned with verified candidate evidence."),
                evidence_refs=refs,
            )
        )
    return accepted
