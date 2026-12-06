"""Structured ResumeData builder, Docling importer, and immutable suggestion applier."""

from __future__ import annotations

import copy
from typing import Any
from uuid import uuid4


def default_resume_content(
    *,
    name: str = "",
    email: str = "",
    headline: str = "",
    summary: str = "",
    skills: list[str] | None = None,
    template: str = "onyx",
) -> dict[str, Any]:
    """Build a Reactive Resume v5-compatible document payload."""
    def _sec(icon: str) -> dict[str, Any]:
        return {
            "title": "",
            "icon": icon,
            "columns": 1,
            "hidden": False,
            "showHeading": True,
            "keepTogether": False,
            "startOnNewPage": False,
            "items": [],
        }

    skill_items = [
        {
            "id": str(uuid4()),
            "hidden": False,
            "icon": "",
            "name": s,
            "proficiency": "",
            "level": 0,
            "keywords": [],
        }
        for s in (skills or [])
    ]

    return {
        "picture": {
            "hidden": True,
            "fit": "cover",
            "url": "",
            "size": 80,
            "rotation": 0,
            "aspectRatio": 1,
            "borderRadius": 0,
            "borderColor": "rgba(0, 0, 0, 0.5)",
            "borderWidth": 0,
            "shadowColor": "rgba(0, 0, 0, 0.5)",
            "shadowWidth": 0,
        },
        "basics": {
            "name": name,
            "headline": headline,
            "email": email,
            "phone": "",
            "location": "",
            "website": {"url": "", "label": ""},
            "customFields": [],
        },
        "summary": {
            "title": "Summary",
            "icon": "article",
            "columns": 1,
            "hidden": False,
            "showHeading": True,
            "keepTogether": False,
            "startOnNewPage": False,
            "content": summary,
        },
        "sections": {
            "profiles": _sec("messenger-logo"),
            "experience": _sec("briefcase"),
            "education": _sec("graduation-cap"),
            "projects": _sec("code-simple"),
            "skills": {
                **_sec("compass-tool"),
                "layout": "default",
                "keywordLayout": "inline",
                "items": skill_items,
            },
            "languages": _sec("translate"),
            "interests": _sec("football"),
            "awards": _sec("trophy"),
            "certifications": _sec("certificate"),
            "publications": _sec("books"),
            "volunteer": _sec("hand-heart"),
            "references": _sec("phone"),
        },
        "customSections": [],
        "metadata": {
            "template": template,
            "layout": {
                "sidebarWidth": 35,
                "pages": [
                    {
                        "fullWidth": False,
                        "main": ["summary", "experience", "education", "projects", "volunteer", "references", "profiles"],
                        "sidebar": ["skills", "certifications", "awards", "languages", "interests", "publications"],
                    }
                ],
            },
            "page": {
                "gapX": 4,
                "gapY": 6,
                "marginX": 14,
                "marginY": 12,
                "format": "a4",
                "locale": "en-US",
                "dateFormat": "short",
                "hideLinkUnderline": False,
                "hideIcons": False,
                "hideSectionIcons": True,
            },
            "design": {
                "colors": {
                    "primary": "rgba(40, 3, 15, 1)",
                    "text": "rgba(0, 0, 0, 1)",
                    "background": "rgba(255, 255, 255, 1)",
                },
                "level": {"icon": "star", "type": "circle"},
                "entry": {"layout": "stacked", "lead": "organization", "accent": "none"},
            },
            "typography": {
                "body": {"fontFamily": "Inter", "fontWeights": ["400", "600"], "fontSize": 10, "lineHeight": 1.5},
                "heading": {"fontFamily": "Inter", "fontWeights": ["600", "700"], "fontSize": 14, "lineHeight": 1.4},
            },
            "notes": "",
        },
    }


def apply_accepted_suggestions(
    content_json: dict[str, Any],
    suggestions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Apply accepted/edited suggestions onto a deep copy of content_json."""
    updated = copy.deepcopy(content_json)
    for sug in suggestions:
        text = (sug.get("edited_text") or sug.get("after_text") or "").strip()
        if not text:
            continue
        sec = sug.get("section_key")
        if sec == "summary":
            updated.setdefault("summary", {})["content"] = text
        elif sec == "headline":
            updated.setdefault("basics", {})["headline"] = text
        elif sec == "skills":
            skills_sec = updated.setdefault("sections", {}).setdefault("skills", {})
            items = skills_sec.setdefault("items", [])
            existing = {str(it.get("name", "")).lower() for it in items}
            for token in [t.strip() for t in text.split(",") if t.strip()]:
                if token.lower() not in existing:
                    items.append(
                        {
                            "id": str(uuid4()),
                            "hidden": False,
                            "icon": "",
                            "name": token,
                            "proficiency": "",
                            "level": 0,
                            "keywords": [],
                        }
                    )
                    existing.add(token.lower())
        elif sec in ("experience", "projects"):
            sec_obj = updated.setdefault("sections", {}).setdefault(sec, {})
            items = sec_obj.setdefault("items", [])
            item_id = sug.get("item_id")
            matched = next((it for it in items if it.get("id") == item_id), None) if item_id else None
            if matched is not None:
                matched["description"] = text
            elif items:
                items[0]["description"] = text
    return updated
