import asyncio

import httpx
import pytest

from src.modules.job_search import security
from src.modules.jobs import security as legacy_security


@pytest.fixture
def transport(monkeypatch):
    original = httpx.AsyncClient

    def install(handler, resolve=lambda _host, _port: ("93.184.216.34",)):
        monkeypatch.setattr(security, "_resolve_host_ips", resolve)

        def client(**kwargs):
            assert kwargs["trust_env"] is False
            return original(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(security.httpx, "AsyncClient", client)

    return install


def test_pins_connection_and_retains_http_and_tls_authority(transport):
    def handler(request):
        assert request.url.host == "93.184.216.34"
        assert request.headers["host"] == "jobs.example.com"
        assert request.extensions["sni_hostname"] == "jobs.example.com"
        return httpx.Response(200, json={"jobs": []})

    transport(handler)
    response = security.safe_http_get("https://jobs.example.com/jobs")
    assert response.json() == {"jobs": []}
    assert response.url.host == "jobs.example.com"
    assert legacy_security.safe_http_get is security.safe_http_get


def test_redirect_revalidates_without_connecting_to_denied_destination(transport):
    sent = []

    def handler(request):
        sent.append(request.headers["host"])
        return httpx.Response(302, headers={"Location": "https://other.example.com/jobs"})

    transport(handler, lambda host, _: (
        ("93.184.216.34",) if host == "jobs.example.com" else ("10.0.0.1",)
    ))
    with pytest.raises(security.UnsafeUrlError):
        security.safe_http_get("https://jobs.example.com/jobs")
    assert sent == ["jobs.example.com"]


class Chunks(httpx.AsyncByteStream):
    def __init__(self):
        self.closed = False

    async def __aiter__(self):
        yield b"1234"
        yield b"5678"

    async def aclose(self):
        self.closed = True


def test_stream_size_limit_closes_response(transport):
    stream = Chunks()
    transport(lambda _: httpx.Response(200, stream=stream))
    with pytest.raises(ValueError, match="size limit"):
        security.safe_http_get("https://jobs.example.com/jobs", max_bytes=5)
    assert stream.closed


def test_total_timeout_includes_http_wait(transport):
    async def handler(_):
        await asyncio.sleep(1)
        return httpx.Response(200)

    transport(handler)
    with pytest.raises(TimeoutError):
        security.safe_http_get("https://jobs.example.com/jobs", timeout=0.1)


def test_fetch_capacity_rejects_before_network(transport, monkeypatch):
    from threading import BoundedSemaphore

    slots = BoundedSemaphore(1)
    monkeypatch.setattr(security, "_FETCH_SLOTS", slots)
    transport(lambda _: pytest.fail("capacity denial must precede HTTP"))
    with slots, pytest.raises(security.UnsafeUrlError, match="concurrency limit"):
        security.safe_http_get("https://jobs.example.com/jobs")


def test_approved_hosts_are_enforced_before_resolving_redirect(transport):
    resolved = []

    def resolve(host, _port):
        resolved.append(host)
        return ("93.184.216.34",)

    transport(lambda _: httpx.Response(302, headers={"Location": "https://unapproved.example.com/"}), resolve)
    with pytest.raises(security.UnsafeUrlError, match="approved HTTPS hosts"):
        security.safe_http_get("https://jobs.example.com/jobs", allowed_hosts=frozenset({"jobs.example.com"}))
    assert resolved == ["jobs.example.com"]
