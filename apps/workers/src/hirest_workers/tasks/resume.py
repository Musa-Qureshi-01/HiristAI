"""Document-pool Celery tasks (`resume` queue) bridging S3 -> Docling -> AI."""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any

import boto3
from celery import shared_task
from pypdf import PdfReader

from hirest_workers.contracts import ResumeParseInput, TaskResult


def _fetch_resume_bytes(payload: ResumeParseInput) -> bytes:
    if payload.local_path:
        return Path(payload.local_path).read_bytes()
    if payload.s3_key:
        bucket = os.environ["RESUME_BUCKET"]
        s3 = boto3.client(
            "s3",
            endpoint_url=os.getenv("AWS_ENDPOINT_URL_S3"),
            region_name=os.getenv("AWS_REGION", "ap-south-1"),
        )
        obj = s3.get_object(Bucket=bucket, Key=payload.s3_key)
        return obj["Body"].read()
    raise ValueError("Either local_path or s3_key must be provided.")


def _parse_with_docling_or_pypdf(data: bytes, filename: str) -> tuple[str, str]:
    """Use Docling when available; fall back to pure-Python pypdf for PDFs."""
    try:
        from hirest_documents import DocumentParsingService

        parsed = DocumentParsingService(enable_ocr=False).parse_bytes(data, filename=filename)
        return parsed.markdown, parsed.parser_used
    except (ImportError, OSError):
        if filename.lower().endswith(".pdf"):
            reader = PdfReader(io.BytesIO(data))
            text = "\n\n".join((page.extract_text() or "").strip() for page in reader.pages)
            return text.strip(), "pypdf_fallback"
        raise


@shared_task(name="hirest_workers.tasks.resume.parse_resume_artifact")
def parse_resume_artifact(raw_payload: dict[str, Any]) -> dict[str, Any]:
    """Parse an uploaded resume artifact and optionally enqueue AI evidence extraction."""
    payload = ResumeParseInput.model_validate(raw_payload)
    data = _fetch_resume_bytes(payload)
    extracted_text, parser_used = _parse_with_docling_or_pypdf(data, payload.filename)

    if payload.extract_evidence and extracted_text:
        from hirest_workers.tasks.ai import extract_resume_evidence

        extract_resume_evidence.delay(
            {
                "task_id": f"{payload.task_id}:evidence",
                "user_id": payload.user_id,
                "artifact_id": payload.artifact_id,
                "idempotency_key": f"{payload.idempotency_key}:evidence",
                "extracted_text": extracted_text,
            }
        )

    return TaskResult(
        task_id=payload.task_id,
        status="parsed",
        detail=f"Parsed {payload.filename} with {parser_used}.",
        metadata={
            "artifact_id": payload.artifact_id,
            "parser_used": parser_used,
            "char_count": len(extracted_text),
        },
    ).model_dump()
