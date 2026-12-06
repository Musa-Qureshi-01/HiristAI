"""Adapter invoking Reactive Resume's @hiristai/resume-renderer CLI (DOCX/PDF) with safe fallback."""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[6]
RENDERER_CLI = REPO_ROOT / "packages" / "resume-renderer" / "src" / "cli.ts"
RENDERER_TSCONFIG = REPO_ROOT / "packages" / "resume-renderer" / "tsconfig.json"


def _minimal_pdf_from_text(lines: list[str]) -> bytes:
    """Pure-Python valid PDF-1.4 fallback when Node font subsetting/CDN is unavailable."""
    safe_lines = []
    for raw in lines[:45]:
        cleaned = re.sub(r"[^\x20-\x7E]", " ", raw).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if cleaned.strip():
            safe_lines.append(cleaned[:95])

    stream_cmds = ["BT", "/F1 11 Tf", "50 760 Td", "14 TL"]
    for idx, line in enumerate(safe_lines):
        if idx == 0:
            stream_cmds.append(f"({line}) Tj")
        else:
            stream_cmds.append(f"T* ({line}) Tj")
    stream_cmds.append("ET")
    stream = "\n".join(stream_cmds).encode("latin-1", errors="ignore")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode() + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    return bytes(out)


def _resume_lines(content_json: dict[str, Any]) -> list[str]:
    basics = content_json.get("basics") or {}
    lines = [
        str(basics.get("name") or "Candidate Resume"),
        " | ".join(p for p in (basics.get("headline"), basics.get("email"), basics.get("location")) if p),
        "",
    ]
    summary = (content_json.get("summary") or {}).get("content") or ""
    if summary:
        lines.extend(["SUMMARY", re.sub(r"<[^>]+>", " ", str(summary)).strip(), ""])
    sections = content_json.get("sections") or {}
    skills = [it.get("name", "") for it in (sections.get("skills") or {}).get("items") or [] if it.get("name")]
    if skills:
        lines.extend(["SKILLS", ", ".join(skills), ""])
    for sec_key in ("experience", "projects", "education"):
        items = (sections.get(sec_key) or {}).get("items") or []
        if items:
            lines.append(sec_key.upper())
            for it in items:
                title = it.get("position") or it.get("name") or it.get("institution") or ""
                org = it.get("company") or it.get("degree") or ""
                lines.append(f"- {title} ({org})".strip())
                desc = re.sub(r"<[^>]+>", " ", str(it.get("description") or "")).strip()
                if desc:
                    lines.append(f"  {desc[:180]}")
            lines.append("")
    return lines


def render_resume_bytes(content_json: dict[str, Any], fmt: str) -> bytes:
    """Render Reactive Resume JSON to DOCX or PDF bytes."""
    with tempfile.TemporaryDirectory() as tmp:
        in_path = Path(tmp) / "resume.json"
        out_path = Path(tmp) / f"resume.{fmt}"
        in_path.write_text(json.dumps(content_json), encoding="utf-8")

        npx_bin = shutil.which("npx") or "npx"
        try:
            proc = subprocess.run(
                [
                    npx_bin,
                    "tsx",
                    "--tsconfig",
                    str(RENDERER_TSCONFIG),
                    str(RENDERER_CLI),
                    fmt,
                    str(in_path),
                    str(out_path),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                timeout=20,
                check=False,
            )
            if proc.returncode == 0 and out_path.exists() and out_path.stat().st_size > 0:
                return out_path.read_bytes()
            logger.warning("Renderer CLI returned %s for %s; using fallback", proc.returncode, fmt)
        except (OSError, subprocess.SubprocessError) as exc:
            logger.warning("Renderer CLI failed (%s) for %s; using fallback", type(exc).__name__, fmt)

    if fmt == "pdf":
        return _minimal_pdf_from_text(_resume_lines(content_json))
    raise RuntimeError("DOCX rendering failed via @hiristai/resume-renderer")


def render_cover_letter_pdf(title: str, body_text: str) -> bytes:
    lines = [title, ""] + body_text.splitlines()
    return _minimal_pdf_from_text(lines)
