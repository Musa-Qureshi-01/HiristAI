from collections.abc import Mapping
from urllib.parse import urlsplit

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


def required(settings: Mapping[str, str], name: str) -> str:
    value = settings.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Set {name}.")
    return value


def service_url(settings: Mapping[str, str], name: str) -> str:
    value = required(settings, name)
    try:
        url = urlsplit(value)
        _ = url.port
    except ValueError:
        raise RuntimeError(f"Set a valid endpoint for {name}.") from None
    local = url.hostname in {"127.0.0.1", "localhost", "::1"}
    if (
        not url.hostname
        or url.username
        or url.password
        or not (url.scheme == "https" or (local and url.scheme == "http"))
    ):
        raise RuntimeError(f"Set a trusted HTTPS endpoint for {name}.")
    return value


def database_url(settings: Mapping[str, str], *, direct: bool = False) -> URL:
    name = "DATABASE_URL_UNPOOLED" if direct else "DATABASE_URL"
    value = required(settings, name)
    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise RuntimeError(f"Set a valid PostgreSQL URL in {name}.") from None
    if url.get_backend_name() not in {"postgres", "postgresql"} or not (
        url.host and url.database and url.username
    ):
        raise RuntimeError(f"{name} must specify a PostgreSQL host, database and user.")
    if url.host.endswith(".neon.tech"):
        if ("-pooler." in url.host) == direct:
            raise RuntimeError(
                f"Set the {'direct' if direct else 'pooled'} Neon URL in {name}."
            )
        if url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
            raise RuntimeError(f"Enable TLS in {name}.")
    return url.set(drivername="postgresql+psycopg")
