import asyncio
import base64
import email.utils
import hashlib
import hmac
import json
from typing import Any
from urllib.parse import quote, urlencode

import httpx

from ._json import error_envelope

# Duo Admin API request signing (sig_version 5), ported directly from the
# official duo_client_python reference implementation
# (https://github.com/duosecurity/duo_client_python/blob/master/duo_client/client.py)
# to guarantee byte-for-byte compatibility with Duo's server-side signature
# verification — this is HMAC signing, so any deviation (quoting, key
# ordering, hash of the wrong body) produces a silent 401 with no useful
# diagnostic, not a helpful validation error.

_EMPTY_HEADERS_HASH = hashlib.sha512(b"").hexdigest()

# Only POST/PUT/PATCH carry their params as a JSON request body; GET/DELETE
# send them as a signed, url-encoded query string. This matches the
# reference client's `params_go_in_body` rule exactly.
_METHODS_WITH_BODY_PARAMS = ("POST", "PUT", "PATCH")

_TIMEOUT = httpx.Timeout(connect=5.0, read=30.0, write=10.0, pool=5.0)
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
_MAX_RETRIES = 3
_MAX_BACKOFF_SECONDS = 20.0

# One shared connection pool for the process lifetime. It carries no auth
# state of its own — ikey/skey are only ever read, per request, inside
# DuoClient.request() to compute a fresh Authorization header — so sharing
# it across concurrent tenants is safe (see server.py's contextvar-based
# credential isolation, which is what actually keeps tenants apart).
_http_client: httpx.AsyncClient | None = None


def _get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True)
    return _http_client


# status_code -> (error code, retryable). status_code 0 means a network/
# connection-level failure (no response at all).
_STATUS_TO_CODE: dict[int, tuple[str, bool]] = {
    0: ("upstream_error", True),
    400: ("invalid_argument", False),
    401: ("unauthorized", False),
    403: ("unauthorized", False),
    404: ("not_found", False),
    422: ("invalid_argument", False),
    429: ("rate_limited", True),
}


def _classify(status_code: int) -> tuple[str, bool]:
    if status_code in _STATUS_TO_CODE:
        return _STATUS_TO_CODE[status_code]
    if status_code >= 500:
        return "upstream_error", True
    return "invalid_argument", False


class DuoError(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(f"Duo API error {status_code}: {message}")

    def to_envelope(self) -> str:
        code, retryable = _classify(self.status_code)
        return error_envelope(code, self.message, retryable)


class DuoWriteError(DuoError):
    """A failed change made by a generated tool.

    refused: Duo is known not to have changed anything (a refusal, a 429, or a request that was never sent).
    A failed change is never reported as retryable, except a 429, which means it was not carried out.
    """

    def __init__(self, status_code: int, message: str, *, refused: bool):
        super().__init__(status_code, message)
        self.refused = refused
        self.retryable = status_code == 429

    def to_envelope(self) -> str:
        return error_envelope(_classify(self.status_code)[0], self.message, self.retryable)


_UNKNOWN = (
    "Result unknown: {what}. The change may already have been carried out. "
    "Check in Duo first; do not run it again before that."
)
_RATE_LIMITED = "Not carried out: Duo is rate limiting. Wait a moment, then send it again."
_NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)


def _unknown(status_code: int, what: str) -> DuoWriteError:
    return DuoWriteError(status_code, _UNKNOWN.format(what=what), refused=False)


def _canon_params(params: dict[str, Any]) -> str:
    """Canonical query-string form of params, per Duo's OAuth1.0-style
    percent-encoding (safe='~') and lexicographic (key, value) sort."""
    pairs = []
    for key, value in (params or {}).items():
        if value is None:
            continue
        pairs.append((quote(str(key), safe="~"), quote(str(value), safe="~")))
    pairs.sort()
    return "&".join(f"{k}={v}" for k, v in pairs)


def _canon_json(params: dict[str, Any]) -> str:
    return json.dumps(params, sort_keys=True, separators=(",", ":"))


class DuoClient:
    """Async httpx client wrapping the Cisco Duo Admin API (sig_version 5).

    Auth is per-request HMAC-SHA512 request signing with an integration key
    (ikey) and secret key (skey) — never a simple bearer token. Credentials
    are held only for the lifetime of a single request/response cycle, same
    as every other tool in this server. Uses the shared module-level
    connection pool (see _get_http_client) rather than opening a new
    connection per request.
    """

    def __init__(self, ikey: str, skey: str, host: str):
        self._ikey = ikey
        self._skey = skey
        host = host.strip()
        for prefix in ("https://", "http://"):
            if host.startswith(prefix):
                host = host[len(prefix) :]
        self._host = host.rstrip("/")

    def _sign(self, method: str, path: str, sig_params: dict, body: str, date: str) -> str:
        canonical = "\n".join(
            [
                date,
                method.upper(),
                self._host.lower(),
                path,
                _canon_params(sig_params),
                hashlib.sha512(body.encode("utf-8")).hexdigest(),
                _EMPTY_HEADERS_HASH,
            ]
        )
        digest = hmac.new(
            self._skey.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha512
        )
        auth = f"{self._ikey}:{digest.hexdigest()}"
        return "Basic " + base64.b64encode(auth.encode("utf-8")).decode("utf-8")

    async def request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        retry: bool = True,
        with_metadata: bool = False,
        write: bool = False,
    ) -> Any:
        """Sign and send a single Duo Admin API request, with limited retry.

        `params` becomes a signed, url-encoded query string for GET/DELETE,
        or the entire signed JSON request body for POST/PUT/PATCH — exactly
        matching the reference client's behavior. Callers never need to pick
        which transport a given param uses; the HTTP method decides it.

        Retries on 429/5xx (respecting Retry-After, capped exponential
        backoff, 3 attempts max) re-sign from scratch on every attempt: the
        canonical string that gets HMAC-signed includes the `Date` header,
        so naively reusing the first attempt's Authorization header on a
        retry would carry a stale timestamp and Duo would reject it with a
        401. Each loop iteration below generates a fresh `date` and calls
        `_sign` again, so every attempt is independently valid.
        """
        method = method.upper()
        clean_params = {k: v for k, v in (params or {}).items() if v is not None}
        params_go_in_body = method in _METHODS_WITH_BODY_PARAMS
        client = _get_http_client()

        last_exc: Exception | None = None
        max_retries = _MAX_RETRIES if retry and not write else 0  # retry=False or write=True: sent exactly once
        for attempt in range(max_retries + 1):
            date = email.utils.formatdate()  # RFC 2822, UTC ("-0000" offset)

            if params_go_in_body:
                body = _canon_json(clean_params)
                sig_params: dict[str, Any] = {}
                request_path = path
            else:
                body = ""
                sig_params = clean_params
                query = urlencode(clean_params)
                request_path = f"{path}?{query}" if query else path

            auth_header = self._sign(method, path, sig_params, body, date)
            headers = {
                "Authorization": auth_header,
                "Date": date,
                "User-Agent": "mspbots-duo-mcp/0.1",
            }
            if params_go_in_body:
                headers["Content-Type"] = "application/json"

            url = f"https://{self._host}{request_path}"
            try:
                resp = await client.request(
                    method,
                    url,
                    headers=headers,
                    content=body if params_go_in_body else None,
                    **({"follow_redirects": False} if write else {}),  # a change is sent once, never to a redirect target
                )
            except httpx.RequestError as e:
                if write:
                    if isinstance(e, _NOT_SENT):
                        raise DuoWriteError(0, "Could not connect to Duo. The request was not sent.", refused=True) from e
                    raise _unknown(0, "Duo did not answer") from e
                last_exc = e
                if attempt < max_retries:
                    await asyncio.sleep(min(2**attempt, _MAX_BACKOFF_SECONDS))
                    continue
                raise DuoError(0, f"{e or type(e).__name__}") from e

            if resp.status_code in _RETRYABLE_STATUS and attempt < max_retries:
                await asyncio.sleep(self._retry_delay(resp, attempt))
                continue

            if write:
                return self._parse_write(resp)
            return self._parse(resp, with_metadata)

        # Unreachable in practice (loop always returns or raises above), but
        # keeps type checkers happy and guards against future edits.
        if last_exc:
            raise DuoError(0, f"{last_exc}") from last_exc
        raise DuoError(0, "request failed with no response")

    def _retry_delay(self, resp: httpx.Response, attempt: int) -> float:
        retry_after = resp.headers.get("Retry-After")
        if retry_after:
            try:
                return min(float(retry_after), _MAX_BACKOFF_SECONDS)
            except ValueError:
                pass
        return min(2**attempt, _MAX_BACKOFF_SECONDS)

    def _parse_write(self, resp: httpx.Response) -> Any:
        """Only a clear 200 {"stat": "OK"} confirms a change; anything else is a refusal or an unknown result."""
        status = resp.status_code
        try:
            data = resp.json()
        except ValueError:
            data = None
        if status == 429:
            raise DuoWriteError(429, _RATE_LIMITED, refused=True)
        if status >= 500 or status == 408 or 201 <= status < 400:
            detail = f" ({str(data.get('message'))[:200]})" if isinstance(data, dict) and data.get("message") else ""
            raise _unknown(status, f"Duo answered HTTP {status}{detail}")
        if status != 200 or (isinstance(data, dict) and data.get("stat") == "FAIL"):
            if isinstance(data, dict):
                msg = str(data.get("message") or f"HTTP {status}")
                if data.get("message_detail"):
                    msg = f"{msg} ({data['message_detail']})"
            else:
                msg = resp.text[:300] or f"HTTP {status}"
            raise DuoWriteError(status if status != 200 else 400, msg, refused=True)
        if not isinstance(data, dict) or data.get("stat") != "OK":
            raise _unknown(status, "Duo's answer was not a clear confirmation")
        response = data.get("response")
        return {"ok": True} if response in (None, "", [], {}) else response

    def _parse(self, resp: httpx.Response, with_metadata: bool = False) -> Any:
        try:
            data = resp.json()
        except ValueError:
            data = None

        if resp.status_code != 200 or (isinstance(data, dict) and data.get("stat") == "FAIL"):
            if isinstance(data, dict):
                msg = data.get("message") or f"HTTP {resp.status_code}"
                detail = data.get("message_detail")
                if detail:
                    msg = f"{msg} ({detail})"
            else:
                msg = resp.text
            raise DuoError(resp.status_code, str(msg))

        if isinstance(data, dict) and "response" in data:
            if with_metadata and data.get("metadata") is not None:
                return {"response": data["response"], "metadata": data["metadata"]}  # keeps next_offset for paging
            return data["response"]
        return data


_SECRET_KEYS = {"secret_key", "skey", "client_secret"}


def _redact_secrets(o: Any) -> Any:
    """Secret keys (e.g. returned by create/modify integration) never reach the model context."""
    if isinstance(o, dict):
        return {k: ("[redacted]" if k in _SECRET_KEYS and v else _redact_secrets(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [_redact_secrets(x) for x in o]
    return o


# Methods whose parameters Duo takes in the JSON body (see _METHODS_WITH_BODY_PARAMS); the rest use the signed query string.


class GeneratedClient:
    """Adapter for spec-generated tools (tools/generated.py): one generic signed request.

    Parameters follow Duo's rule: POST/PUT/PATCH send path-independent params as the JSON body
    (the generated tools pass them in `body`), GET/DELETE as the signed query string. Only GET is
    retried (429/5xx/network); every other method is sent exactly once, so a write never runs twice. A change
    (strict_write) is also sent without following redirects, and only a clear {"stat": "OK"} answer confirms it.
    """

    def __init__(self, client: "DuoClient") -> None:
        self._client = client

    async def request(self, method: str, path: str, *, params=None, json_body=None, headers=None,
                      strict_write: bool = False, plain_secret: bool = False, **_unused: Any) -> Any:
        if not path.startswith("/"):
            raise DuoError(400, "Invalid path")
        method = method.upper()
        merged: dict[str, Any] = {k: v for k, v in (params or {}).items() if v is not None}
        if method in _METHODS_WITH_BODY_PARAMS and isinstance(json_body, dict):
            merged.update({k: v for k, v in json_body.items() if v is not None})
        # strict_write is set for every tool that changes data: sent once, no redirects, only a clear answer confirms it.
        # Only GET is retried (429/5xx/network).
        data = await self._client.request(method, path, merged, retry=(method == "GET"), with_metadata=True, write=strict_write)
        return data if plain_secret else _redact_secrets(data)  # only the tools made to hand out a secret keep it
