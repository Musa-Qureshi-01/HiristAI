"""Opt-in smoke test for an already migrated Neon test branch."""

import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from hiristai_database.config import database_url
from hiristai_database.engine import application_engine
from hiristai_database.migration import expected_revisions
from hiristai_database.models import Profile, Upload
from hiristai_database.storage import create_storage_client


def setting(name):
    value = os.environ.get("NEON_TEST_" + name, "").strip()
    if not value:
        pytest.fail(f"Set NEON_TEST_{name} for the isolated Neon test.")
    return value


def neon_get(path):
    request = Request(
        "https://console.neon.tech/api/v2" + path,
        headers={"Authorization": "Bearer " + setting("API_KEY")},
    )
    try:
        with urlopen(request, timeout=10) as response:
            return json.load(response)
    except URLError:
        pytest.fail("Neon API could not verify the test resources.")


def verified_targets():
    project = setting("PROJECT_ID")
    branch = setting("BRANCH_ID")
    endpoint_id = setting("ENDPOINT_ID")
    for value, pattern in (
        (project, r"[a-z0-9-]+"),
        (branch, r"br-[a-z0-9-]+"),
        (endpoint_id, r"ep-[a-z0-9-]+"),
    ):
        if not re.fullmatch(pattern, value):
            pytest.fail("Invalid Neon test resource ID.")
    cfg = {
        name: setting(name)
        for name in (
            "DATABASE_URL",
            "DATABASE_URL_UNPOOLED",
            "AWS_ENDPOINT_URL_S3",
            "AWS_REGION",
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "RESUME_BUCKET",
        )
    }
    pooled = database_url(cfg)
    direct = database_url(cfg, direct=True)
    if any(set(url.query) - {"sslmode", "channel_binding"} for url in (pooled, direct)):
        pytest.fail(
            "Use standard Neon test connection URLs with no connection overrides."
        )
    if direct.database != pooled.database or direct.username == pooled.username:
        pytest.fail(
            "Use the same test database with separate runtime and migration roles."
        )
    base = f"/projects/{project}"
    branch_path = f"{base}/branches/{branch}"
    metadata = neon_get(branch_path)["branch"]
    if (
        metadata["id"] != branch
        or not metadata.get("parent_id")
        or metadata.get("default") is not False
        or metadata.get("protected") is not False
        or metadata["name"].lower() in {"production", "prod", "main"}
    ):
        pytest.fail("The Neon target must be a dedicated test child branch.")
    endpoint = neon_get(f"{base}/endpoints/{endpoint_id}")["endpoint"]
    label, _, domain = (direct.host or "").partition(".")
    if (
        endpoint["branch_id"] != branch
        or endpoint["host"] != direct.host
        or label != endpoint_id
        or not domain.endswith(".neon.tech")
        or pooled.host != f"{label}-pooler.{domain}"
    ):
        pytest.fail("PostgreSQL endpoints do not match the selected Neon test branch.")
    storage = neon_get(f"{branch_path}/storage")
    if (
        not storage["enabled"]
        or storage["s3_endpoint"] != cfg["AWS_ENDPOINT_URL_S3"]
        or storage["region"] != cfg["AWS_REGION"]
    ):
        pytest.fail(
            "Storage endpoint and region must match the selected Neon test branch."
        )
    bucket = cfg["RESUME_BUCKET"]
    if bucket == "resume" or not any(
        entry["name"] == bucket and entry["access_level"] == "private"
        for entry in neon_get(f"{branch_path}/buckets")["buckets"]
    ):
        pytest.fail("Select a dedicated private test bucket.")
    return pooled, direct, cfg, bucket


@pytest.mark.neon
def test_neon_postgres_and_private_storage():
    if os.environ.get("NEON_TEST_ENABLED") != "1":
        pytest.skip("Set NEON_TEST_ENABLED=1 with dedicated Neon test settings.")
    pooled, direct, settings, bucket = verified_targets()
    migration_engine = create_engine(
        direct,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )
    try:
        with migration_engine.connect() as conn:
            assert (
                set(conn.scalars(text("SELECT version_num FROM alembic_version")))
                == expected_revisions()
            )
    finally:
        migration_engine.dispose()

    engine = application_engine(pooled)
    try:
        with engine.connect() as conn, Session(conn) as db:
            assert not conn.scalar(
                text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")
            )
            identity = uuid4()
            profile = Profile(id=identity, clerk_id=f"user_neon_{identity.hex}")
            db.add(profile)
            db.flush()
            upload = Upload(
                id=uuid4(),
                profile_id=identity,
                filename="smoke.pdf",
                digest="synthetic",
            )
            db.add(upload)
            db.flush()
            profile.resume_id = upload.id
            db.flush()
            assert db.get(Upload, upload.id).profile_id == identity
            # Both sessions close without a commit, leaving no smoke-test rows.
    finally:
        engine.dispose()

    storage = create_storage_client(settings)
    key = f"neon-smoke/{uuid4()}"
    content = b"HiristAI integration check"
    try:
        storage.head_bucket(Bucket=bucket)
        try:
            storage.put_object(Bucket=bucket, Key=key, Body=content)
            signed = storage.generate_presigned_url(
                "get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=60
            )
            with urlopen(signed, timeout=10) as response:
                assert response.read() == content
            with pytest.raises(HTTPError) as denied:
                urlopen(signed.split("?", 1)[0], timeout=10).close()
            assert denied.value.code in {401, 403, 404}
        finally:
            storage.delete_object(Bucket=bucket, Key=key)
        with pytest.raises(ClientError) as deleted:
            storage.head_object(Bucket=bucket, Key=key)
        assert deleted.value.response["ResponseMetadata"]["HTTPStatusCode"] == 404
    finally:
        storage.close()
