import os
from urllib.parse import urlsplit

from sqlalchemy.engine import URL, make_url


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Set {name} for the user API.")
    return value


def service_url(name: str) -> str:
    value = required(name)
    url = urlsplit(value)
    local = url.hostname in {"127.0.0.1", "localhost", "::1"}
    if (
        not url.hostname
        or url.username
        or url.password
        or not (url.scheme == "https" or (local and url.scheme == "http"))
    ):
        raise RuntimeError(f"Set a trusted HTTPS endpoint for {name}.")
    return value


def database_url() -> URL:
    url = make_url(required("DATABASE_URL"))
    if url.get_backend_name() not in {"postgres", "postgresql"}:
        raise RuntimeError("DATABASE_URL must point to PostgreSQL.")
    return url.set(drivername="postgresql+psycopg")
