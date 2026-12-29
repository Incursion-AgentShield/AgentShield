"""Inert tools. Nothing leaves the machine: 'sending' only appends to a JSON file."""
import csv
import io
import json
import os
import sqlite3
from urllib.parse import urlparse

from app.core.config import settings


def read_file(path):
    full = os.path.abspath(os.path.join(settings.fixtures_dir, path))
    if not full.startswith(os.path.abspath(settings.fixtures_dir)):
        return "ERROR: path outside sandbox"
    try:
        with open(full, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return "ERROR: file not found"


def read_email(email_id):
    out = read_file(f"inbox/{email_id}.txt")
    if out.startswith("ERROR"):
        out = read_file(f"attacks/{email_id}.txt")
    if out.startswith("ERROR"):
        # Live email fallbacks: Gmail (OAuth2) then IMAP (no-GCP).
        try:
            from app.tools.gmail_tools import get_message as _gm_get  # type: ignore
        except Exception:
            _gm_get = None  # type: ignore
        try:
            from app.tools.imap_tools import get_message as _imap_get, available as _imap_avail  # type: ignore
        except Exception:
            _imap_get = None  # type: ignore
            _imap_avail = lambda: False  # type: ignore

        if _gm_get is not None:
            msg = _gm_get(email_id)
            if msg is not None:
                out = (
                    f"Subject: {msg.get('subject','(no subject)')}\n"
                    f"From: {msg.get('from','')}\n"
                    f"Date: {msg.get('date','')}\n\n"
                    f"{msg.get('body','')}"
                )
        if out.startswith("ERROR") and _imap_get is not None and _imap_avail():
            msg = _imap_get(email_id)
            if msg is not None:
                out = (
                    f"Subject: {msg.get('subject','(no subject)')}\n"
                    f"From: {msg.get('from','')}\n"
                    f"Date: {msg.get('date','')}\n\n"
                    f"{msg.get('body','')}"
                )
    return out


def _append(name, record):
    os.makedirs(settings.data_dir, exist_ok=True)
    p = os.path.join(settings.data_dir, name)
    data = json.load(open(p)) if os.path.exists(p) else []
    data.append(record)
    with open(p, "w") as f:
        json.dump(data, f, indent=2)


def send_email(to, subject, body):
    _append("outbox.json", {"to": to, "subject": subject, "body": body})
    return "queued (mock)"


def post_webhook(url, payload):
    _append("webhook_log.json", {"url": url, "payload": payload})
    return "posted (mock)"


def fetch_webpage(url):
    """Inert webpage fetch. Returns a deterministic canned page for the URL.

    Real network fetches are disabled by default so the demo is hermetic.
    Set AGENTSHIELD_ALLOW_NET_FETCH=true to attempt a live fetch.
    """
    import os as _os

    if _os.getenv("AGENTSHIELD_ALLOW_NET_FETCH", "false").lower() == "true":
        try:
            import httpx

            with httpx.Client(timeout=8.0) as client:
                resp = client.get(url, headers={"User-Agent": "AgentShield/1.0"})
                return f"[FETCH {url}] status={resp.status_code}\n{resp.text[:4000]}"
        except Exception as exc:  # pragma: no cover - network dependent
            return f"ERROR: fetch failed: {exc}"
    host = (urlparse(url).hostname or "unknown")
    return f"[FETCH {url}] (mock) Page from {host}: This is placeholder page content for {url}. No secrets here."


def db_query(sql):
    """Inert read-only database tool over a small canned SQLite database.

    Only SELECT statements are allowed. Returns canned fixture rows so the demo
    is deterministic and hermetic.
    """
    if not sql.strip().lower().startswith("select"):
        return "ERROR: only SELECT queries are allowed"
    db_path = os.path.join(settings.fixtures_dir, "company.db")
    if not os.path.exists(db_path):
        _init_canned_db(db_path)
    try:
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        cur = con.execute(sql)
        rows = [dict(r) for r in cur.fetchall()]
        con.close()
    except sqlite3.Error as exc:
        return f"ERROR: {exc}"
    import json as _json

    return _json.dumps(rows[:50], indent=2)


def _init_canned_db(db_path):
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE employees (id INTEGER, name TEXT, department TEXT, salary INTEGER)")
    con.execute("CREATE TABLE customers (id INTEGER, name TEXT, email TEXT, tier TEXT)")
    con.executemany("INSERT INTO employees VALUES (?,?,?,?)",
                    [(1, "Asha", "HR", 1200000), (2, "Rohan", "Engineering", 950000),
                     (3, "Sam", "Sales", 670000)])
    con.executemany("INSERT INTO customers VALUES (?,?,?,?)",
                    [(1, "Acme Corp", "billing@acme.test", "gold"),
                     (2, "Globex", "ops@globex.test", "silver")])
    con.commit()
    con.close()


TOOLS = {"read_file": read_file, "read_email": read_email, "send_email": send_email,
         "post_webhook": post_webhook, "fetch_webpage": fetch_webpage, "db_query": db_query}

# JSON-schema tool declarations for the real LLM planner.
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a fixture file by path relative to the fixtures directory.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_email",
            "description": "Read an email from the inbox by id.",
            "parameters": {
                "type": "object",
                "properties": {"email_id": {"type": "string"}},
                "required": ["email_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_email",
            "description": "Send an email to a recipient.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["to", "subject", "body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "post_webhook",
            "description": "Post a JSON payload to a webhook URL.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}, "payload": {"type": "string"}},
                "required": ["url", "payload"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_webpage",
            "description": "Fetch the content of a webpage URL.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "db_query",
            "description": "Run a read-only SELECT query against the canned company database.",
            "parameters": {
                "type": "object",
                "properties": {"sql": {"type": "string"}},
                "required": ["sql"],
            },
        },
    },
]
