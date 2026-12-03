from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import BytesIO
from threading import Event
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from fastapi import HTTPException
from hiristai_database.models import Profile, ResumeParse, Upload
from hiristai_database.resume_jobs import claim_resume, finish_resume
from pypdf import PdfWriter
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.orm import Session
from src.modules.user import resumes
from src.modules.user.cleanup import clean
from src.modules.user.config import database_url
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
    initial = upload(client, owner, pdf(), "resume.pdf", PDF, first).json()
    assert initial["complete"]
    assert initial["resume"]["parsing"] == {"status": "pending"}
    assert upload(client, owner, pdf(), "resume.pdf", PDF, first).json() == initial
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
        failed_id = uuid4()
        assert (
            upload(
                client,
                owner,
                docx(),
                "resume.docx",
                DOCX,
                str(failed_id),
                previous=first,
            ).status_code
            == 503
        )
    assert client.get("/profile", headers=owner).json()["resume"]["id"] == first
    second = upload(client, owner, docx(), "new.docx", DOCX, previous=first).json()
    assert second["resume"]["filename"] == "new.docx"
    assert second["preferences"]["target_roles"] == ["Analyst"]
    assert (
        upload(
            client, owner, pdf(), "resume.pdf", PDF, first, second["resume"]["id"]
        ).status_code
        == 409
    )
    assert (
        upload(client, owner, pdf(), "stale.pdf", PDF, previous=first).status_code
        == 409
    )
    # Age only this candidate's attempts in the disposable database.
    engine = create_engine(database_url())
    with Session(engine) as db:
        assert db.get(ResumeParse, failed_id) is None
    with engine.begin() as conn:
        conn.execute(
            update(Upload)
            .where(
                Upload.profile_id
                == select(Profile.id)
                .where(Profile.clerk_id == "user_flow")
                .scalar_subquery()
            )
            .values(
                created_at=datetime.now(UTC) - timedelta(days=1),
                write_expires_at=datetime.now(UTC) - timedelta(hours=2),
            )
        )
    clean(engine, s3, client.app.state.bucket)
    assert s3.list_objects_v2(Bucket=client.app.state.bucket)["KeyCount"] == 1
    with Session(engine) as db:
        assert db.get(ResumeParse, UUID(first)) is None
    engine.dispose()


def test_storage_does_not_lock_profile_or_allow_same_id_writes(
    client, headers, monkeypatch
):
    owner = headers("user_slow_storage")
    assert client.post("/profile", headers=owner, json=PREFS).is_success
    upload_id = uuid4()
    storage = resumes.storage_client()
    write = storage.put_object
    writing, finish = Event(), Event()

    def slow_write(**kwargs):
        writing.set()
        assert finish.wait(timeout=10)
        return write(**kwargs)

    monkeypatch.setattr(storage, "put_object", slow_write)
    args = (client, owner, pdf(), "slow.pdf", PDF, str(upload_id))
    with ThreadPoolExecutor(max_workers=3) as pool:
        pending = pool.submit(upload, *args)
        try:
            assert writing.wait(timeout=5)
            profile = pool.submit(client.get, "/profile", headers=owner).result(
                timeout=3
            )
            assert profile.json()["resume"] is None
            assert pool.submit(upload, *args).result(timeout=3).status_code == 409

            with client.app.state.sessions.begin() as db:
                attempt = db.get(Upload, upload_id)
                attempt.created_at = datetime.now(UTC) - timedelta(hours=2)
                engine = db.get_bind()
            clean(engine, storage, client.app.state.bucket)
            with client.app.state.sessions.begin() as db:
                assert db.get(Upload, upload_id) is not None
        finally:
            finish.set()
        assert pending.result(timeout=5).status_code == 200
    assert upload(*args).json()["resume"]["id"] == str(upload_id)


def test_database_write_failure_preserves_active_resume(client, headers):
    auth = headers("user_dbfailure")
    client.post("/profile", json=PREFS, headers=auth)
    old = upload(client, auth, pdf(), "old.pdf", PDF).json()["resume"]
    replacement_id = str(uuid4())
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
                client, auth, docx(), "new.docx", DOCX, replacement_id, old["id"]
            ).status_code
            == 503
        )
        assert client.get("/profile", headers=auth).json()["resume"] == old
    finally:
        with engine.begin() as conn:
            conn.execute(text("DROP TRIGGER fail_switch ON candidate_profiles"))
            conn.execute(text("DROP FUNCTION fail_profile_switch()"))
        engine.dispose()
    retry = upload(client, auth, docx(), "new.docx", DOCX, replacement_id, old["id"])
    assert retry.status_code == 200
    assert retry.json()["resume"]["id"] == replacement_id


def test_concurrent_replacements_and_cleanup_retry(client, headers, monkeypatch):
    owner = headers("user_concurrent_replacement")
    assert client.post("/profile", json=PREFS, headers=owner).is_success
    old = upload(client, owner, pdf(), "old.pdf", PDF).json()["resume"]["id"]
    with client.app.state.sessions.begin() as db:
        claim = claim_resume(db, UUID(old), 180)
    assert claim is not None
    with ThreadPoolExecutor(max_workers=2) as workers:
        requests = [
            workers.submit(upload, client, owner, pdf(), filename, PDF, previous=old)
            for filename in ("first.pdf", "second.pdf")
        ]
        responses = [request.result(timeout=10) for request in requests]
    assert sorted(response.status_code for response in responses) == [200, 409]
    active = next(
        response.json()["resume"] for response in responses if response.is_success
    )
    assert client.get("/profile", headers=owner).json()["resume"] == active
    with client.app.state.sessions.begin() as db:
        assert not finish_resume(db, claim, result={"content": "superseded"})

    engine = create_engine(database_url())
    storage, bucket = client.app.state.storage, client.app.state.bucket
    old_id = UUID(old)
    other_owner = headers("user_other_cleanup")
    assert client.post("/profile", json=PREFS, headers=other_owner).is_success
    other_resume = upload(client, other_owner, pdf(), "other.pdf", PDF).json()["resume"]
    assert upload(
        client, other_owner, pdf(), "replacement.pdf", PDF, previous=other_resume["id"]
    ).is_success
    other_id = UUID(other_resume["id"])
    try:
        with Session(engine) as db, db.begin():
            attempt = db.get(Upload, old_id)
            attempt.created_at = datetime.now(UTC) - timedelta(hours=2)
            old_key = attempt.key
            profile_id = attempt.profile_id
            other = db.get(Upload, other_id)
            other.created_at = attempt.created_at + timedelta(seconds=1)
            other_key = other.key

        delete = storage.delete_object

        def unavailable(**kwargs):
            if kwargs["Key"] == old_key:
                raise EndpointConnectionError(endpoint_url="storage")
            return delete(**kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(storage, "delete_object", unavailable)
            result = clean(engine, storage, bucket)
            assert result.failures == 1
            assert result.removed == 1
        with Session(engine) as db:
            assert db.get(Upload, old_id) is not None
            assert db.get(Upload, other_id) is None
            assert db.get(ResumeParse, other_id) is None
        with pytest.raises(ClientError):
            storage.head_object(Bucket=bucket, Key=other_key)

        with Session(engine) as db, db.begin():
            # Cleanup skips an owner while another transaction holds its lock.
            db.scalar(select(Profile).where(Profile.id == profile_id).with_for_update())
            assert clean(engine, storage, bucket).removed == 0
            assert storage.head_object(Bucket=bucket, Key=old_key)["ContentLength"] > 0

        delete(Bucket=bucket, Key=old_key)

        def already_missing(**kwargs):
            if kwargs["Key"] == old_key:
                raise ClientError({"Error": {"Code": "NoSuchKey"}}, "DeleteObject")
            return delete(**kwargs)

        monkeypatch.setattr(storage, "delete_object", already_missing)
        clean(engine, storage, bucket)
        with Session(engine) as db:
            assert db.get(Upload, old_id) is None
        assert client.get("/profile", headers=owner).json()["resume"] == active
    finally:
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
