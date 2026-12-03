"""Typed contracts and exceptions for Hirest document parsing."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal, Protocol

from pydantic import BaseModel, Field


class DocumentFormat(StrEnum):
    """Supported resume document formats."""

    PDF = "pdf"
    DOCX = "docx"


class ParsedDocument(BaseModel):
    """Normalized structured output returned by a DocumentParser."""

    filename: str
    format: DocumentFormat
    markdown: str
    plain_text: str
    plain_text_format: Literal["plain_text", "markdown"] = "plain_text"
    page_count: int | None = None
    parser_used: str
    warnings: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0


class DocumentParseError(Exception):
    """Raised when a document cannot be parsed or is unsupported."""


class DocumentParser(Protocol):
    """Port implemented by concrete document parsers (e.g. DoclingParser)."""

    def parse(self, data: bytes, *, filename: str, fmt: DocumentFormat) -> ParsedDocument:
        """Parse raw PDF or DOCX bytes into structured text and markdown."""
        ...
