"""Paging text for generated Duo list tools: how to fetch the next page, and what to do when an answer is cut."""
import json
from typing import Any

from . import generated as G


def _meta(data: Any) -> dict:
    """Duo puts paging data in a top-level "metadata", or (v2 logs) inside the response object."""
    if not isinstance(data, dict):
        return {}
    for m in (data.get("metadata"), (data.get("response") or {}).get("metadata") if isinstance(data.get("response"), dict) else None):
        if isinstance(m, dict):
            return m
    return {}


def _rows(data: Any) -> list | None:
    body = data.get("response") if isinstance(data, dict) and "response" in data else data
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for v in body.values():
            if isinstance(v, list):
                return v
    return None


def shape(op: dict, kw: dict, data: Any) -> str | None:
    if op["cls"] in ("write", "high_risk") or op["name"] in G.PLAIN_SECRET_TOOLS or not isinstance(data, (dict, list)):
        return None
    names = {p["py"] for p in op["params"]}
    rows = _rows(data)
    out = json.loads(G.render(data))
    cut = (isinstance(out, dict) and out.get("truncated") is True and "partial" in out) or (rows is not None and len(rows) > G.MAX_ITEMS)
    meta = _meta(data)
    nxt = meta.get("next_offset")
    notes = []
    window = "mintime" in names and "limit" not in names  # v1 logs: up to 1000 rows after mintime, no paging parameter
    if cut and "limit" in names:
        at = " and offset=" + str(kw["offset"]) if kw.get("offset") else ""
        notes.append(f"This answer was cut to fit. Repeat the same call with limit=25{at} to see every row, then continue with the next offset.")
    elif cut and window and rows and isinstance(rows[G.MAX_ITEMS - 1], dict) and rows[G.MAX_ITEMS - 1].get("timestamp") is not None:
        notes.append(f"Only the first {G.MAX_ITEMS} rows are shown. To continue repeat the call with mintime={int(rows[G.MAX_ITEMS - 1]['timestamp']) + 1}.")
    elif cut:
        notes.append("This answer was cut to fit. Narrow it with the filters or a shorter mintime to maxtime window.")
    if nxt not in (None, "", []):
        if isinstance(nxt, (list, tuple)):
            nxt = ",".join(str(x) for x in nxt)
        param = "next_offset" if "next_offset" in names else "offset" if "offset" in names else None
        if param:
            notes.append(f"More rows exist. For the next page repeat the same call with {param}={nxt}.")
    if not notes:
        return None
    if not isinstance(out, dict):
        out = {"response": out}
    out["paging"] = " ".join(notes)
    return json.dumps(out, ensure_ascii=False, separators=(",", ":"))
