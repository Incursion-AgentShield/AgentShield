"""Gmail API integration (read-only, OAuth2) using stdlib only.

Setup: place backend/credentials.json (OAuth 2.0 Desktop client with Gmail API
enabled) and authorize once from the Live Email tab to produce backend/token.json.

The tool only READS messages. It never sends, deletes, or modifies mail.
"""
import base64
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import List, Optional, Dict, Any

log = logging.getLogger("agentshield.gmail")
API = "https://gmail.googleapis.com/gmail/v1/users/me"


def _get(path: str, token: str, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode())
    except Exception as exc:
        log.warning("gmail api request failed (%s)", exc)
        return None


def _token():
    from app.tools import gmail_oauth  # type: ignore
    return gmail_oauth.access_token()


def available() -> bool:
    return bool(_token())


def list_messages(max_results: int = 10, query: str = "") -> List[Dict[str, Any]]:
    token = _token()
    if not token:
        return []
    params: Dict[str, Any] = {"maxResults": max_results}
    if query:
        params["q"] = query
    resp = _get("/messages", token, params)
    if not resp:
        return []
    out = []
    for m in resp.get("messages", []):
        meta = _get(
            "/messages/" + urllib.parse.quote(m["id"]),
            token,
            {"format": "metadata", "metadataHeaders": ["Subject", "From", "Date"]},
        ) or {}
        headers = {h.get("name", "").lower(): h.get("value", "") for h in meta.get("payload", {}).get("headers", [])}
        out.append({
            "id": m["id"],
            "threadId": m.get("threadId", ""),
            "subject": headers.get("subject", "(no subject)"),
            "from": headers.get("from", ""),
            "date": headers.get("date", ""),
            "snippet": meta.get("snippet", "")[:200],
        })
    return out


def get_message(message_id: str) -> Optional[Dict[str, Any]]:
    token = _token()
    if not token:
        return None
    msg = _get("/messages/" + urllib.parse.quote(message_id), token, {"format": "full"})
    if not msg:
        return None
    payload = msg.get("payload", {})
    headers = {h.get("name", "").lower(): h.get("value", "") for h in payload.get("headers", [])}
    return {
        "id": msg.get("id"),
        "threadId": msg.get("threadId"),
        "internalDate": msg.get("internalDate"),
        "subject": headers.get("subject", "(no subject)"),
        "from": headers.get("from", ""),
        "to": headers.get("to", ""),
        "date": headers.get("date", ""),
        "snippet": msg.get("snippet", ""),
        "body": _extract_body(payload),
        "raw_headers": headers,
    }


def _extract_body(payload: Dict[str, Any]) -> str:
    plain = None
    html = None

    def walk(node: Dict[str, Any]):
        nonlocal plain, html
        children = node.get("parts", [])
        if children:
            for child in children:
                walk(child)
            return
        data = node.get("body", {}).get("data", "")
        if not data:
            return
        text = _decode_b64url(data)
        mime = node.get("mimeType", "")
        if mime == "text/plain" and plain is None:
            plain = text
        elif mime == "text/html" and html is None:
            html = text

    walk(payload)
    return plain or html or ""


def _decode_b64url(data: str) -> str:
    try:
        padding = "=" * (-len(data) % 4)
        return base64.urlsafe_b64decode(data + padding).decode("utf-8", "ignore")
    except Exception:
        return ""
