"""Offline tests for the prepared (not served) change, delete and restricted-read tools: a change is sent once, an unclear
answer says the result is unknown, withheld secrets never come back, and every description says what it does."""
import json

import httpx
import pytest
from mcp.server.fastmcp import FastMCP

import duo_mcp.api_client as ac
from duo_mcp.api_client import DuoClient, GeneratedClient
from duo_mcp.tools import generated as G
from duo_mcp.tools import generated_notes, generated_shape
from duo_mcp.tools.generated_ops import OPS

BY = {o["name"]: o for o in OPS}
CHANGES = [o for o in OPS if o["cls"] in ("write", "high_risk")]
ALL = ("read", "restricted_read", "write", "high_risk")
CALLS: list = []
HANDLER = {"fn": None}


def _factory():
    return GeneratedClient(DuoClient("DIXXXXXXXXXXXXXXXXXX", "skey", "api-test.duosecurity.com"))


APP = FastMCP("t")
G.register(APP, _factory, check_grant=lambda n: True, served=ALL, shape=generated_shape.shape)


@pytest.fixture(autouse=True)
def _http(monkeypatch):
    CALLS.clear()

    def handler(req):
        CALLS.append(req)
        return HANDLER["fn"](req)

    ac._http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    async def fast(*a, **k):
        return None

    monkeypatch.setattr(ac.asyncio, "sleep", fast)
    yield
    ac._http_client = None


def _args(op):
    a = {}
    for p in op["params"]:
        if p["req"]:
            a[p["py"]] = p["enum"][0] if p.get("enum") else {"integer": 1, "number": 1, "boolean": True}.get(p["type"], "x1")
    if op["body"] and op["body"]["req"]:
        a["body"] = {"k": "v"}
    return a


async def _run(name, **extra):
    res = await APP.call_tool(name, {**_args(BY[name]), **extra})
    content = res[0] if isinstance(res, tuple) else res
    return "\n".join(c.text for c in content)


def test_all_four_classes_are_served():
    assert G.SERVED == ("read", "restricted_read", "write", "high_risk")


PLAIN = sorted(generated_notes.PLAIN_SECRET_TOOLS)


def test_secret_tools_are_registered_and_the_rest_of_the_list_is_empty():
    assert len(PLAIN) == 10 and not generated_notes.NEVER_SERVED and not G.NEVER_SERVED
    for name in PLAIN:
        assert name in BY and APP._tool_manager.get_tool(name).meta["requiresExplicitGrant"] is True


@pytest.mark.parametrize("name", PLAIN)
def test_secret_tool_says_it_returns_a_secret_first(name):
    tool = APP._tool_manager.get_tool(name)
    assert tool.description.startswith("Returns a password / secret in plain text"), tool.description
    assert "[not yet tested with a live account]" in tool.description
    if BY[name]["cls"] == "high_risk":
        assert tool.annotations.readOnlyHint is False
    else:
        assert tool.annotations.readOnlyHint is True


@pytest.mark.asyncio
@pytest.mark.parametrize("name", PLAIN)
async def test_secret_tool_returns_the_secret_only_in_its_own_answer(name):
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": {"client_secret": "SEKRET-1", "skey": "SEKRET-2", "codes": ["123456"]}})
    text = await _run(name)
    assert "SEKRET-1" in text and "SEKRET-2" in text and "123456" in text


@pytest.mark.asyncio
@pytest.mark.parametrize("name", PLAIN)
async def test_secret_never_appears_in_an_error(name):
    for st in (400, 500):
        HANDLER["fn"] = lambda req, st=st: httpx.Response(st, json={"stat": "FAIL", "message": "no", "response": {"client_secret": "SEKRET-1"}})
        assert "SEKRET-1" not in await _run(name)


@pytest.mark.asyncio
async def test_ordinary_tools_still_withhold_what_the_secret_tools_return():
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": {"integration_key": "DI1", "name": "keep", "skey": "SEKRET-2", "client_secret": "SEKRET-1"}})
    for name in ("duo_retrieve_integration_by_integration_key", "duo_modify_integration"):
        text = await _run(name)
        assert "SEKRET" not in text and "keep" in text


@pytest.mark.parametrize("op", CHANGES, ids=lambda o: o["name"])
def test_every_change_says_what_it_does(op):
    note = generated_notes.EFFECTS.get(op["name"])
    assert note and len(note) > 40, op["name"]
    assert "confirm" not in {p["py"] for p in op["params"]}


@pytest.mark.parametrize("op", [o for o in OPS if o["cls"] != "read"], ids=lambda o: o["name"])
def test_description_marks_untested_and_effects(op):
    tool = APP._tool_manager.get_tool(op["name"])
    assert "[not yet tested with a live account]" in tool.description
    if op["cls"] in ("write", "high_risk"):
        assert generated_notes.EFFECTS[op["name"]] in tool.description
        assert "[write: changes data]" in tool.description or "[high risk:" in tool.description
    assert tool.meta["requiresExplicitGrant"] is True


def test_all_tools_marked_untested():
    assert all("[not yet tested with a live account]" in APP._tool_manager.get_tool(o["name"]).description for o in OPS)


@pytest.mark.asyncio
@pytest.mark.parametrize("op", CHANGES, ids=lambda o: o["name"])
async def test_change_sent_once_whatever_the_answer(op):
    for answer in (httpx.Response(500, json={"stat": "FAIL", "message": "x"}),
                   httpx.Response(429, json={"stat": "FAIL", "message": "slow"}),
                   httpx.Response(302, headers={"Location": "https://api-test.duosecurity.com/elsewhere"}),
                   httpx.Response(200, text=""),
                   httpx.Response(204),
                   httpx.Response(200, text="<html>")):
        CALLS.clear()
        HANDLER["fn"] = lambda req, a=answer: a
        out = json.loads(await _run(op["name"]))
        assert len(CALLS) == 1, (answer.status_code, len(CALLS))
        err = out["error"]
        if answer.status_code == 429:
            assert err["retryable"] is True and "Not carried out" in err["message"]
        else:
            assert err["retryable"] is False and "may already have been carried out" in err["message"], err


@pytest.mark.asyncio
async def test_redirect_is_not_followed_and_not_a_confirmation():
    HANDLER["fn"] = lambda req: httpx.Response(307, headers={"Location": "https://evil.example/x"}) if req.url.host != "evil.example" else httpx.Response(200, json={"stat": "OK", "response": ""})
    out = json.loads(await _run("duo_delete_group"))
    assert [r.url.host for r in CALLS] == ["api-test.duosecurity.com"]
    assert out["error"]["retryable"] is False and "may already" in out["error"]["message"]


@pytest.mark.asyncio
async def test_refusal_gives_duos_reason_and_is_not_retryable():
    HANDLER["fn"] = lambda req: httpx.Response(400, json={"stat": "FAIL", "code": 40002, "message": "Invalid request parameters", "message_detail": "username"})
    out = json.loads(await _run("duo_create_user"))
    assert out["error"]["code"] == "invalid_argument" and out["error"]["retryable"] is False
    assert "Invalid request parameters" in out["error"]["message"] and "username" in out["error"]["message"]
    assert len(CALLS) == 1


@pytest.mark.asyncio
async def test_stat_fail_inside_a_200_is_a_refusal():
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "FAIL", "message": "nope"})
    out = json.loads(await _run("duo_create_user"))
    assert out["error"]["message"] == "nope" and out["error"]["retryable"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("exc,unknown", [(httpx.ReadTimeout, True), (httpx.RemoteProtocolError, True), (httpx.ConnectError, False)])
async def test_network_failure_of_a_change(exc, unknown):
    def boom(req):
        raise exc("boom", request=req)

    HANDLER["fn"] = boom
    out = json.loads(await _run("duo_modify_user"))
    assert len(CALLS) == 1 and out["error"]["retryable"] is False
    assert ("may already have been carried out" in out["error"]["message"]) is unknown


@pytest.mark.asyncio
async def test_confirmed_change_returns_ok_or_the_record():
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": ""})
    assert json.loads(await _run("duo_delete_group")) == {"ok": True}
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": {"group_id": "DG1", "name": "g"}})
    assert json.loads(await _run("duo_create_group"))["group_id"] == "DG1"


@pytest.mark.asyncio
async def test_change_body_and_signature():
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": {"user_id": "DU1"}})
    await APP.call_tool("duo_create_user", {"body": {"username": "bob", "email": None}})
    r = CALLS[0]
    assert r.method == "POST" and json.loads(r.content) == {"username": "bob"} and r.headers["Authorization"].startswith("Basic ")


@pytest.mark.asyncio
async def test_delete_params_are_signed_query():
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": ""})
    await APP.call_tool("duo_unblock_devices", {"registered_device_key_list": "a,b"})
    assert CALLS[0].method == "DELETE" and CALLS[0].url.params.get("registered_device_key_list")


SECRETS = {"secret_key": "S1", "skey": "S2", "client_secret": "S3", "secret": "S4", "totp_secret": "S5", "password": "S6", "passcode": "S7",
           "passcodes": ["S8"], "access_code": "S9", "activation_url": "https://x/S10", "activation_barcode": "S11", "activation_code": "S12",
           "activation_msg": "S13", "activation_link": "S14", "enroll_portal_url": "S15", "trusted_device_token": "S16", "bypass_code": "S17"}


def _no_secret(text):
    assert not any(f"S{i}" in text for i in range(1, 18)), text
    for k in SECRETS:
        assert f'"{k}"' not in text, k


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["duo_create_integration", "duo_create_activation_code", "duo_auth_enroll", "duo_create_administrator_activation_link",
                                  "duo_modify_integration", "duo_auth_auth_status", "duo_auth_preauth", "duo_retrieve_integrations",
                                  "duo_start_identity_verification_with_an_access_code", "duo_retrieve_integration_by_integration_key"])
async def test_secrets_never_come_back(name):
    rows = {"integration_key": "DI1", "name": "keep", **SECRETS, "nested": [{"x": 1, **SECRETS}]}
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": [rows] if name == "duo_retrieve_integrations" else rows})
    text = await _run(name)
    _no_secret(text)
    assert "keep" in text or "DI1" in text


@pytest.mark.asyncio
async def test_secret_inside_a_log_description_is_removed():
    desc = json.dumps({"passcode": "S7", "note": "ok", "inner": {"secret_key": "S1"}})
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": [{"timestamp": 1, "description": desc, "action": "x"}]})
    text = await _run("duo_administrator_logs", mintime=0)
    _no_secret(text)
    assert "ok" in text


def test_no_read_parameter_can_ask_for_or_filter_on_a_withheld_field():
    drop = set(G.DROP_FIELDS)
    for o in OPS:
        if o["cls"] in ("write", "high_risk"):
            continue
        for p in o["params"]:
            assert p["wire"].lower() not in drop and not any(d in p["wire"].lower() for d in ("secret", "passcode", "activation")), (o["name"], p["wire"])


def test_class_counts():
    n = {c: sum(o["cls"] == c for o in OPS) for c in ALL}
    assert n == {"read": 21, "restricted_read": 69, "write": 15, "high_risk": 83}, n
    assert sum(o["method"] == "DELETE" for o in OPS) == 25


@pytest.mark.asyncio
async def test_paging_next_offset_and_cut():
    rows = [{"user_id": f"U{i}"} for i in range(80)]
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": rows, "metadata": {"next_offset": 100, "total_objects": 500}})
    out = json.loads(await _run("duo_retrieve_users", limit=100))
    assert "limit=25" in out["paging"] and "offset=100" in out["paging"]
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": {"authlogs": [{"txid": "t"}], "metadata": {"next_offset": ["1532951962000", "af0b"]}}})
    out = json.loads(await _run("duo_authentication_logs", mintime=1, maxtime=2))
    assert "next_offset=1532951962000,af0b" in out["paging"]


@pytest.mark.asyncio
async def test_v1_log_window_continues_from_the_last_shown_row():
    rows = [{"timestamp": 1000 + i, "action": "a"} for i in range(300)]
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": rows})
    out = json.loads(await _run("duo_administrator_logs", mintime=1000))
    assert "mintime=1050" in out["paging"]


@pytest.mark.asyncio
async def test_read_post_is_not_called_a_change():
    HANDLER["fn"] = lambda req: httpx.Response(500, json={"stat": "FAIL", "message": "down"})
    out = json.loads(await _run("duo_retrieve_subaccounts"))
    assert "may already" not in out["error"]["message"]


@pytest.mark.asyncio
async def test_odd_key_spellings_and_padded_json_text_are_withheld():
    rows = {"integration_key": "DI1", "name": "keep", "clientSecret": "S1", "client-secret": "S2", "secretKey": "S3",
            "note": ' {"skey":"S4"}', "n2": '\n[{"skey":"S5"}]'}
    HANDLER["fn"] = lambda req: httpx.Response(200, json={"stat": "OK", "response": rows})
    text = await _run("duo_retrieve_integration_by_integration_key")
    assert "keep" in text and not any(f"S{i}" in text for i in range(1, 6)), text


@pytest.mark.asyncio
async def test_error_without_message_does_not_echo_the_body():
    HANDLER["fn"] = lambda req: httpx.Response(400, json={"stat": "FAIL", "response": {"client_secret": "SEKRET-1"}})
    assert "SEKRET-1" not in await _run("duo_retrieve_secret_key")
    assert "SEKRET-1" not in await _run("duo_reset_client_secret_for_an_oidc_integration")
