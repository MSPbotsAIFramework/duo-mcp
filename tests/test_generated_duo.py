"""Offline tests for the Duo GeneratedClient adapter (httpx.MockTransport only; no network, no credentials)."""
import json

import httpx
import pytest

import duo_mcp.api_client as ac
from duo_mcp.api_client import DuoClient, DuoError, GeneratedClient


def _client(handler):
    ac._http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return GeneratedClient(DuoClient("DIXXXXXXXXXXXXXXXXXX", "skey", "api-test.duosecurity.com"))


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    async def fast(*a, **k):
        return None

    monkeypatch.setattr(ac.asyncio, "sleep", fast)
    yield
    ac._http_client = None


@pytest.mark.asyncio
async def test_get_params_in_signed_query_and_metadata_kept():
    seen = []

    def h(req):
        seen.append(req)
        return httpx.Response(200, json={"stat": "OK", "response": [{"a": 1}], "metadata": {"next_offset": 5}})

    out = await _client(h).request("GET", "/admin/v1/users", params={"limit": 2, "offset": None})
    r = seen[0]
    assert r.method == "GET" and r.url.path == "/admin/v1/users" and dict(r.url.params) == {"limit": "2"}
    assert r.headers["Authorization"].startswith("Basic ") and r.headers["Date"]
    assert out == {"response": [{"a": 1}], "metadata": {"next_offset": 5}}


@pytest.mark.asyncio
async def test_post_params_go_in_json_body_not_query():
    seen = []

    def h(req):
        seen.append(req)
        return httpx.Response(200, json={"stat": "OK", "response": {"ok": 1}})

    out = await _client(h).request("POST", "/admin/v1/users", json_body={"username": "u", "email": None})
    r = seen[0]
    assert r.method == "POST" and not r.url.query and r.headers["Content-Type"] == "application/json"
    assert json.loads(r.content) == {"username": "u"}
    assert out == {"ok": 1}


@pytest.mark.asyncio
async def test_write_is_never_retried_but_get_is():
    calls = {"n": 0}

    def h(req):
        calls["n"] += 1
        return httpx.Response(503, json={"stat": "FAIL", "message": "busy"})

    with pytest.raises(DuoError) as e:
        await _client(h).request("DELETE", "/admin/v1/users/DU1")
    assert e.value.status_code == 503 and calls["n"] == 1
    calls["n"] = 0
    with pytest.raises(DuoError):
        await _client(h).request("GET", "/admin/v1/users")
    assert calls["n"] == ac._MAX_RETRIES + 1


@pytest.mark.asyncio
async def test_error_envelope_and_invalid_path():
    def h(req):
        return httpx.Response(400, json={"stat": "FAIL", "code": 40002, "message": "Invalid request parameters", "message_detail": "username"})

    with pytest.raises(DuoError) as e:
        await _client(h).request("POST", "/admin/v1/users", json_body={})
    assert e.value.status_code == 400 and "username" in e.value.message
    with pytest.raises(DuoError):
        await _client(h).request("GET", "admin/v1/users")


@pytest.mark.asyncio
async def test_existing_request_signature_unchanged():
    def h(req):
        return httpx.Response(200, json={"stat": "OK", "response": {"x": 1}, "metadata": {"next_offset": 1}})

    ac._http_client = httpx.AsyncClient(transport=httpx.MockTransport(h))
    assert await DuoClient("k", "s", "h.example").request("GET", "/admin/v1/users", params={}) == {"x": 1}


@pytest.mark.asyncio
async def test_secret_key_in_response_is_redacted():
    def h(req):
        return httpx.Response(200, json={"stat": "OK", "response": {"integration_key": "DI1", "secret_key": "TOPSECRET", "list": [{"skey": "x"}]}})

    out = await _client(h).request("POST", "/admin/v3/integrations", json_body={"name": "n", "type": "t"})
    assert out["integration_key"] == "DI1" and out["secret_key"] == "[redacted]" and out["list"][0]["skey"] == "[redacted]"
    assert "TOPSECRET" not in json.dumps(out)
