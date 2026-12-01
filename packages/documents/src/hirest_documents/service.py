"""High-level document parsing service for Hirest workers."""

from __future__ import annotations

from pathlib import PurePath

from hirest_documents.contracts import (
    DocumentFormat,
    DocumentParseError,
    DocumentParser,
    ParsedDocument,
)
from hirest_documents.docling_adapter import DoclingParser

_EXTENSION_MAP: dict[str, DocumentFormat] = {
    ".pdf": DocumentFormat.PDF,
    ".docx": DocumentFormat.DOCX,
}


def detect_format(filename: str) -> DocumentFormat:
    """Resolve DocumentFormat from filename extension."""
    ext = PurePath(filename).suffix.lower()
    if ext not in _EXTENSION_MAP:
        raise DocumentParseError(f"Unsupported document extension '{ext}' for '{filename}'.")
    return _EXTENSION_MAP[ext]


class DocumentParsingService:
    """Facade wrapping a DocumentParser port with format validation."""

    def __init__(self, *, parser: DocumentParser | None = None, enable_ocr: bool = False) -> None:
        self._parser: DocumentParser = parser or DoclingParser(enable_ocr=enable_ocr)

    def parse_bytes(self, data: bytes, *, filename: str) -> ParsedDocument:
        """Validate format and parse raw PDF/DOCX bytes."""
        fmt = detect_format(filename)
        if not data:
            raise DocumentParseError(f"Cannot parse empty file: {filename}")
        return self._parser.parse(data, filename=filename, fmt=fmt)
