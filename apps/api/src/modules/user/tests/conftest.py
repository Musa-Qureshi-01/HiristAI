import asyncio
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from time import time
from uuid import uuid4

import boto3
import jwt
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from moto import mock_aws
from src import main
from src.modules.user import resumes


@pytest.fixture(scope="session")
def database(tmp_path_factory):
    """Create and migrate an isolated PostgreSQL cluster. Never connect to a developer database."""
    temporary = tmp_path_factory.mktemp("profile-postgres")
    folder = os.environ.get("PGBIN")
    initdb = str(Path(folder) / "initdb") if folder else shutil.which("initdb")
    if not initdb:
        pytest.fail(
            "Set PGBIN to the directory containing PostgreSQL initdb and pg_ctl."
        )
    cluster = temporary / "data"
    password = uuid4().hex
    password_file = temporary / "pg-pass"
    password_file.write_text(password)
    subprocess.run(
        [
            initdb,
            "-D",
            cluster,
            "-U",
            "tester",
            "-A",
            "scram-sha-256",
            "--pwfile",
            password_file,
            "--no-locale",
            "-E",
            "UTF8",
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    password_file.unlink()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    ctl = str(Path(initdb).with_name("pg_ctl"))
    subprocess.run(
        [
            ctl,
            "-D",
            cluster,
            "-l",
            temporary / "pg.log",
            "-o",
            f"-h 127.0.0.1 -p {port}",
            "-w",
            "start",
        ],
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        timeout=65,
    )
    try:
        url = f"postgresql://tester:{password}@127.0.0.1:{port}/postgres"
        with pytest.MonkeyPatch.context() as env:
            env.setenv("DATABASE_URL", url)
            command.upgrade(
                Config(str(Path(__file__).resolve().parents[4] / "alembic.ini")), "head"
            )
        yield url
    finally:
        subprocess.run(
            [ctl, "-D", cluster, "-m", "fast", "-w", "stop"],
            check=True,
            capture_output=True,
        )


@pytest.fixture
def signing_key():
    return Ed25519PrivateKey.generate()


@pytest.fixture
def headers(signing_key):
    def issue(owner="user_candidate", **changes):
        claims = {
            "sub": owner,
            "sid": "sess_test",
            "scope": ["user:request"],
            "iss": "gateway",
            "aud": "core",
            "exp": int(time()) + 120,
            "iat": int(time()),
            "jti": str(uuid4()),
        }
        claims.update(changes)
        token = jwt.encode(
            claims, signing_key, algorithm="EdDSA", headers={"kid": "test"}
        )
        return {"Authorization": "Bearer " + token}

    return issue


@pytest.fixture
def client(database, monkeypatch, signing_key):
    config = {
        "DATABASE_URL": database,
        "INTERNAL_JWKS_URL": "http://127.0.0.1:1/keys",
        "INTERNAL_JWT_ISSUER": "gateway",
        "INTERNAL_JWT_AUDIENCE": "core",
        "RESUME_BUCKET": "candidate-files",
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_REGION": "us-east-1",
    }
    for name, value in config.items():
        monkeypatch.setenv(name, value)
    # Exercise PyJWT's real JWKS selection and signature/claim verification using an in-memory public JWKS.
    public = jwt.algorithms.OKPAlgorithm.to_jwk(signing_key.public_key(), as_dict=True)
    monkeypatch.setattr(
        jwt.PyJWKClient,
        "fetch_data",
        lambda self: {"keys": [dict(public, kid="test", use="sig", alg="EdDSA")]},
    )
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=config["RESUME_BUCKET"])
        monkeypatch.setattr(resumes, "storage_client", lambda: s3)
        options = (
            {"loop_factory": asyncio.SelectorEventLoop}
            if sys.platform == "win32"
            else {}
        )
        with TestClient(main.app, backend_options=options) as client:
            yield client
