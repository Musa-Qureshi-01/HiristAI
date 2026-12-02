import io
import os
from pathlib import PurePath
from zipfile import ZipFile

from defusedxml import ElementTree as ET
from fastapi import HTTPException, Request
from hiristai_database.storage import create_storage_client
from pypdf import PdfReader

from .config import required

LIMIT = 5 * 1024 * 1024
PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
DOCUMENT = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
STRICT_DOCUMENT = "http://purl.oclc.org/ooxml/wordprocessingml/main"


def storage_client():
    return create_storage_client(os.environ)


def resume_storage(request: Request):
    with request.app.state.storage_lock:
        if request.app.state.storage is None:
            try:
                bucket = required("RESUME_BUCKET")
                client = storage_client()
            except RuntimeError:
                raise HTTPException(
                    503,
                    "Résumé uploads are unavailable while storage is being configured.",
                ) from None
            request.app.state.bucket = bucket
            request.app.state.storage = client
    return request.app.state.storage, request.app.state.bucket


def validate_resume(data: bytes, filename: str, media_type: str) -> None:
    if len(data) > LIMIT:
        raise HTTPException(413, "The résumé exceeds 5 MiB.")
    extension = PurePath(filename).suffix.lower()
    if {".docx": DOCX, ".pdf": PDF}.get(extension) != media_type:
        raise HTTPException(415, "Choose a PDF or DOCX résumé.")
    try:
        if extension == ".pdf":
            if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-1024:]:
                raise ValueError
            reader = PdfReader(io.BytesIO(data), strict=True)
            if (
                reader.is_encrypted
                or reader.root_object.get("/Type") != "/Catalog"
                or "/Pages" not in reader.root_object
            ):
                raise ValueError
        else:
            with ZipFile(io.BytesIO(data)) as archive:
                files = archive.infolist()
                if (
                    len(files) > 2000
                    or sum(f.file_size for f in files) > 50 * 1024 * 1024
                ):
                    raise ValueError
                if len(set(archive.namelist())) != len(files):
                    raise ValueError
                types = ET.fromstring(archive.read("[Content_Types].xml"))
                document = ET.fromstring(archive.read("word/document.xml"))
                content_type = DOCX + ".main+xml"
                if not any(
                    el.get("PartName") == "/word/document.xml"
                    and el.get("ContentType") == content_type
                    for el in types
                ):
                    raise ValueError
                if not any(
                    document.tag == f"{{{namespace}}}document"
                    and document.find(f"{{{namespace}}}body") is not None
                    for namespace in (DOCUMENT, STRICT_DOCUMENT)
                ):
                    raise ValueError
    except Exception as exc:
        raise HTTPException(
            422, "The file could not be verified as a readable PDF or DOCX."
        ) from exc
