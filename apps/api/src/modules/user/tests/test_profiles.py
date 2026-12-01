from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

import pytest
from botocore.exceptions import EndpointConnectionError
from fastapi import HTTPException
from pypdf import PdfWriter
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.orm import Session
from src.modules.user import resumes
from src.modules.user.cleanup import clean
from src.modules.user.config import database_url
from src.modules.user.models import Profile, Upload
from src.modules.user.resumes import DOCX, LIMIT, PDF, storage_client, validate_resume

PREFS = {
    "target_roles": ["Engineer"],
    "experience": "Fresher / first job",
    "arrangements": ["Remote"],
    "remote_country": "India",
}


def pdf():
    out = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(72, 72)
    writer.write(out)
    return out.getvalue()


def docx():
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            f'<Types><Override PartName="/word/document.xml" ContentType="{DOCX}.main+xml"/></Types>',
        )
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>',
        )
    return out.getvalue()


def upload(client, headers, body, name, media, attempt=None, previous=None):
    metadata = {
        "x-upload-id": attempt or str(uuid4()),
        "x-file-name": name,
        "content-type": media,
    }
    if previous:
        metadata["x-previous-resume"] = previous
    return client.post("/profile/resume", content=body, headers=headers | metadata)


@pytest.mark.parametrize("missing", ["RESUME_BUCKET", "AWS_ENDPOINT_URL_S3"])
def test_profiles_work_before_resume_storage_is_configured(
    client, headers, monkeypatch, missing
):
    monkeypatch.setenv(missing, "")
    monkeypatch.setattr(resumes, "storage_client", storage_client)
    assert client.app.state.storage is None
    assert client.get("/health").status_code == 200
    owner = headers("user_storage_pending")
    assert client.post("/profile", json=PREFS, headers=owner).status_code == 200
    assert (
        client.get("/profile", headers=owner).json()["preferences"]["target_roles"]
        == PREFS["target_roles"]
    )
    result = upload(client, owner, pdf(), "resume.pdf", PDF)
    assert result.status_code == 503
    assert result.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert client.app.state.storage is None
    assert client.get("/profile", headers=owner).json()["complete"] is False


def test_flow_and_conflicting_replacements(client, headers, monkeypatch):
    owner = headers("user_flow")
    assert client.get("/profile", headers=owner).json()["complete"] is False
    assert upload(client, owner, pdf(), "resume.pdf", PDF).status_code == 409
    assert client.post("/profile", json=PREFS, headers=owner).status_code == 200
    first = str(uuid4())
    assert upload(client, owner, pdf(), "resume.pdf", PDF, first).json()["complete"]
    assert (
        upload(client, owner, pdf(), "resume.pdf", PDF, first).json()["resume"]["id"]
        == first
    )
    assert (
        client.get("/profile", headers=headers("user_other")).json()["resume"] is None
    )
    assert client.post("/profile", json=PREFS, headers=headers("user_other")).is_success
    assert (
        upload(
            client, headers("user_other"), pdf(), "resume.pdf", PDF, first
        ).status_code
        == 409
    )
    changed = PREFS | {"target_roles": ["Analyst"]}
    assert client.post("/profile", json=changed, headers=owner).json()["complete"]
    assert (
        upload(
            client, owner, b"invalid", "resume.docx", DOCX, previous=first
        ).status_code
        == 422
    )
    s3 = client.app.state.storage

    def offline(**kwargs):
        raise EndpointConnectionError(endpoint_url="storage")

    with monkeypatch.context() as patch:
        patch.setattr(s3, "head_object", offline)
        assert (
            upload(
                client, owner, docx(), "resume.docx", DOCX, previous=first
            ).status_code
            == 503
        )
    assert client.get("/profile", headers=owner).json()["resume"]["id"] == first
    second = upload(client, owner, docx(), "new.docx", DOCX, previous=first).json()
    assert second["resume"]["filename"] == "new.docx"
    assert second["preferences"]["target_roles"] == ["Analyst"]
    assert (
        upload(client, owner, pdf(), "stale.pdf", PDF, previous=first).status_code
        == 409
    )
    # Age only this candidate's attempts in the disposable database.
    engine = create_engine(database_url())
    with engine.begin() as conn:
        conn.execute(
            update(Upload)
            .where(
                Upload.profile_id
                == select(Profile.id)
                .where(Profile.clerk_id == "user_flow")
                .scalar_subquery()
            )
            .values(created_at=datetime.now(UTC) - timedelta(days=1))
        )
    clean(engine, s3, client.app.state.bucket)
    assert s3.list_objects_v2(Bucket=client.app.state.bucket)["KeyCount"] == 1
    engine.dispose()


def test_database_write_failure_preserves_active_resume(client, headers):
    auth = headers("user_dbfailure")
    client.post("/profile", json=PREFS, headers=auth)
    old = upload(client, auth, pdf(), "old.pdf", PDF).json()["resume"]
    engine = create_engine(database_url())
    with engine.begin() as conn:
        conn.execute(
            text("""CREATE FUNCTION fail_profile_switch() RETURNS trigger LANGUAGE plpgsql AS $$
             BEGIN RAISE EXCEPTION 'simulated commit failure'; END $$""")
        )
        conn.execute(
            text("""CREATE TRIGGER fail_switch BEFORE UPDATE OF resume_id ON candidate_profiles
                              FOR EACH ROW EXECUTE FUNCTION fail_profile_switch()""")
        )
    try:
        assert (
            upload(
                client, auth, docx(), "new.docx", DOCX, previous=old["id"]
            ).status_code
            == 503
        )
        assert client.get("/profile", headers=auth).json()["resume"] == old
    finally:
        with engine.begin() as conn:
            conn.execute(text("DROP TRIGGER fail_switch ON candidate_profiles"))
            conn.execute(text("DROP FUNCTION fail_profile_switch()"))
        engine.dispose()


def test_claims_locations_and_tombstones(client, headers):
    owner = "user_webhooks"
    assert client.get("/profile").status_code == 401
    for change in [{"aud": "other"}, {"exp": 1}, {"iss": "other"}]:
        assert (
            client.get("/profile", headers=headers(owner, **change)).status_code == 401
        )
    assert (
        client.get(
            "/profile", headers=headers(owner, scope=["webhooks:clerk:deliver"])
        ).status_code
        == 403
    )
    mixed = PREFS | {"arrangements": ["Remote", "Hybrid"]}
    assert (
        client.post("/profile", json=mixed, headers=headers(owner)).status_code == 422
    )
    assert client.post(
        "/profile", json=mixed | {"open_to_relocation": True}, headers=headers(owner)
    ).is_success

    def event(kind, stamp, delivery, email):
        token = headers(
            "service:hiristai-api-gateway",
            scope=["webhooks:clerk:deliver"],
            event_id=delivery,
        )
        return client.post(
            "/internal/webhooks/clerk",
            headers=token | {"x-clerk-svix-id": delivery},
            json={
                "type": kind,
                "timestamp": stamp,
                "data": {
                    "id": owner,
                    "primary_email_address_id": "id",
                    "email_addresses": [{"id": "id", "email_address": email}],
                },
            },
        )

    for kind, stamp, key, email in [
        ("user.updated", 2, "b", "new@example.com"),
        ("user.created", 1, "a", "old@example.com"),
        ("user.created", 2, "z", "old@example.com"),
        ("user.updated", 2, "b", "new@example.com"),
    ]:
        assert event(kind, stamp, key, email).is_success
    with Session(create_engine(database_url())) as db:
        user = db.scalar(select(Profile).where(Profile.clerk_id == owner))
        assert (
            user.email == "new@example.com" and user.preferences["open_to_relocation"]
        )
    assert event("user.deleted", 3, "c", "").is_success
    assert event("user.created", 1, "a", "old@example.com").is_success
    assert (
        client.post("/profile", json=PREFS, headers=headers(owner)).status_code == 403
    )


@pytest.mark.parametrize(
    "body,name,mime",
    [(pdf(), "cv.docx", DOCX), (docx(), "cv.pdf", PDF), (b"", "cv.pdf", PDF)],
)
def test_content_validation(body, name, mime):
    with pytest.raises(HTTPException):
        validate_resume(body, name, mime)


def test_size_boundary():
    data = pdf()
    data = data.replace(b"%%EOF", b" " * (LIMIT - len(data)) + b"%%EOF")
    validate_resume(data, "cv.pdf", PDF)
    with pytest.raises(HTTPException) as error:
        validate_resume(data + b" ", "cv.pdf", PDF)
    assert error.value.status_code == 413


def test_docx_upload_limit_on_setup_and_replacement(client, headers):
    owner = headers("user_size")
    assert client.post("/profile", json=PREFS, headers=owner).is_success

    # ZIP_STORED gives an exact byte length regardless of the fixture contents.
    def padded_docx(n):
        out = BytesIO(docx())
        with ZipFile(out, "a") as archive:
            archive.writestr("word/media/padding.bin", bytes(n))
        return out.getvalue()

    data = padded_docx(LIMIT - len(padded_docx(0)))
    assert len(data) == LIMIT
    assert upload(client, owner, data + b" ", "cv.docx", DOCX).status_code == 413
    assert not client.get("/profile", headers=owner).json()["complete"]
    current = upload(client, owner, data, "cv.docx", DOCX).json()["resume"]
    assert (
        upload(
            client, owner, data + b" ", "new.docx", DOCX, previous=current["id"]
        ).status_code
        == 413
    )
    assert client.get("/profile", headers=owner).json()["resume"] == current
