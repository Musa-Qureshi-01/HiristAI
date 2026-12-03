"""Docling adapter — the ONLY module allowed to import docling."""

from __future__ import annotations

import io
import time

from docling.datamodel.base_models import DocumentStream, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from hirest_documents.contracts import (
    DocumentFormat,
    DocumentParseError,
    DocumentParser,
    ParsedDocument,
)


class DoclingParser(DocumentParser):
    """Concrete DocumentParser backed by docling-project/docling."""

    def __init__(self, *, enable_ocr: bool = False) -> None:
        pdf_options = PdfPipelineOptions(do_ocr=enable_ocr)
        self._converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pdf_options),
            }
        )

    def parse(self, data: bytes, *, filename: str, fmt: DocumentFormat) -> ParsedDocument:
        """Parse PDF or DOCX bytes in-memory using Docling."""
        if not data:
            raise DocumentParseError(f"Cannot parse empty file: {filename}")

        started = time.perf_counter()
        stream = DocumentStream(name=filename, stream=io.BytesIO(data))
        try:
            result = self._converter.convert(stream)
            doc = result.document
            markdown = doc.export_to_markdown()
            exporter = getattr(doc, "export_to_text", None)
            plain_text = exporter() if exporter else markdown
            page_count = len(doc.pages) if getattr(doc, "pages", None) else None
        except Exception as exc:
            raise DocumentParseError(f"Docling failed to parse '{filename}': {exc}") from exc

        latency_ms = (time.perf_counter() - started) * 1000.0
        return ParsedDocument(
            filename=filename,
            format=fmt,
            markdown=markdown.strip(),
            plain_text=plain_text.strip(),
            plain_text_format="plain_text" if exporter else "markdown",
            page_count=page_count,
            parser_used="docling",
            latency_ms=latency_ms,
        )
