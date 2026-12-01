"""Live integration tests for packages/documents using Docling (no mocks)."""

from __future__ import annotations

import pytest

from hirest_documents import DocumentFormat, DocumentParseError, DocumentParsingService


def _build_sample_pdf_bytes(lines: list[str]) -> bytes:
    """Build a minimal valid single-page PDF containing readable text lines."""
    text_ops = ["BT", "/F1 12 Tf", "72 720 Td"]
    for idx, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx > 0:
            text_ops.append("0 -18 Td")
        text_ops.append(f"({escaped}) Tj")
    text_ops.append("ET")
    stream_bytes = "\n".join(text_ops).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        (
            f"4 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)

    xref_offset = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(buf)


def test_live_docling_parses_pdf_resume() -> None:
    pdf_bytes = _build_sample_pdf_bytes(
        [
            "Jane Doe - Senior Python Engineer",
            "Skills: FastAPI, PostgreSQL, Celery, Docker",
            "Experience: 6 years building backend APIs",
        ]
    )
    service = DocumentParsingService(enable_ocr=False)
    result = service.parse_bytes(pdf_bytes, filename="jane_doe_resume.pdf")

    assert result.format is DocumentFormat.PDF
    assert result.parser_used == "docling"
    assert result.page_count == 1
    assert "Jane Doe" in result.markdown
    assert "FastAPI" in result.plain_text


def test_rejects_unsupported_extension_and_empty_bytes() -> None:
    service = DocumentParsingService(enable_ocr=False)
    with pytest.raises(DocumentParseError):
        service.parse_bytes(b"hello", filename="notes.txt")
    with pytest.raises(DocumentParseError):
        service.parse_bytes(b"", filename="empty.pdf")
