"""Public interface for Hirest document parsing."""

from hirest_documents.contracts import (
    DocumentFormat,
    DocumentParseError,
    DocumentParser,
    ParsedDocument,
)
from hirest_documents.service import DocumentParsingService, detect_format

__all__ = [
    "DocumentFormat",
    "DocumentParseError",
    "DocumentParser",
    "DocumentParsingService",
    "ParsedDocument",
    "detect_format",
]
