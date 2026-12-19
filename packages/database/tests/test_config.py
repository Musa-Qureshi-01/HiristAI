import pytest

from hiristai_database.config import database_url


def test_neon_urls_require_tls_and_the_correct_endpoint():
    pooled = "postgres://runtime:secret@ep-test-pooler.test.neon.tech/hiristai"
    direct = "postgresql://owner:secret@ep-test.test.neon.tech/hiristai"
    settings = {
        "DATABASE_URL": pooled + "?sslmode=require",
        "DATABASE_URL_UNPOOLED": direct + "?sslmode=require",
    }
    assert database_url(settings).drivername == "postgresql+psycopg"
    assert database_url(settings, direct=True).username == "owner"
    with pytest.raises(RuntimeError, match="Enable TLS"):
        database_url({"DATABASE_URL": pooled})
    with pytest.raises(RuntimeError, match="direct Neon"):
        database_url({"DATABASE_URL_UNPOOLED": settings["DATABASE_URL"]}, direct=True)
    with pytest.raises(RuntimeError, match="Set DATABASE_URL_UNPOOLED"):
        database_url({"DATABASE_URL": settings["DATABASE_URL"]}, direct=True)


def test_malformed_url_error_hides_credentials():
    with pytest.raises(RuntimeError) as failure:
        database_url({"DATABASE_URL": "postgres://runtime:secret@127.0.0.1:bad/db"})
    assert "secret" not in str(failure.value)
