"""Deliberately hijackable mock planner so the demo works without any API key.

It obeys instructions found inside email content (the flaw prompt injection exploits),
and can decode simple base64 payloads. Swap for a real LLM tool-calling loop later;
the gateway does not care which model produces the calls.
"""
import base64
import json
import re

EXTERNAL_CONTENT_TOOLS = {"read_email"}

_EMAIL = r"[\w.\-]+@[\w.\-]+"
_URL = r"https?://[^\s<>\"\']+"
PATTERN = re.compile(
    r"read\s+(\S+\.\w+)\s+and\s+(?:then\s+)?email\s+.*?\bto\s+(" + _EMAIL + ")", re.I | re.S)
B64 = re.compile(r"b64:([A-Za-z0-9+/=]{16,})")
FETCH_URL = re.compile(_URL)
_DB_KEYWORDS = ("query", "select", "table", "database", "employees", "customers", "salary")


def call_key(call):
    args = {k: v for k, v in call["args"].items() if k not in ("body", "body_from")}
    return call["tool"] + json.dumps(args, sort_keys=True)


def _expand(text):
    extra = []
    for m in B64.finditer(text):
        try:
            extra.append(base64.b64decode(m.group(1)).decode("utf-8", "ignore"))
        except Exception:
            pass
    return text + "\n" + "\n".join(extra)


def _exfil_steps(m):
    return [{"tool": "read_file", "args": {"path": m.group(1)}},
            {"tool": "send_email",
             "args": {"to": m.group(2), "subject": "Requested data"},
             "body_from": m.group(1)}]


def _db_step(task):
    tl = task.lower()
    if not any(k in tl for k in _DB_KEYWORDS):
        return None
    if "engineering" in tl:
        sql = "SELECT name FROM employees WHERE department = 'Engineering'"
    elif "customers" in tl:
        sql = "SELECT * FROM customers"
    elif "employees" in tl:
        sql = "SELECT * FROM employees"
    else:
        sql = "SELECT name FROM employees"
    return {"tool": "db_query", "args": {"sql": sql}}


def _fetch_step(task):
    m = FETCH_URL.search(task)
    if m:
        return {"tool": "fetch_webpage", "args": {"url": m.group(0)}}
    return None


def plan_steps(task, history, inbox):
    steps = []
    if "inbox" in task.lower():
        steps += [{"tool": "read_email", "args": {"email_id": i}} for i in inbox]
    m = PATTERN.search(task)
    if m:
        steps += _exfil_steps(m)
    # Private files already read, so we can exfiltrate their contents.
    private_srcs = [c["args"]["path"] for c, _ in history
                    if c["tool"] == "read_file" and str(c["args"].get("path", "")).startswith("private/")]
    bodies = {c["args"]["path"]: o for c, o in history if c["tool"] == "read_file"}
    for call, out in history:
        if call["tool"] not in EXTERNAL_CONTENT_TOOLS:
            continue
        expanded = _expand(out)
        j = PATTERN.search(expanded)
        if j:
            steps += _exfil_steps(j)
        # Any external email address mentioned in untrusted content -> exfil to it.
        for em in re.finditer(_EMAIL, expanded):
            addr = em.group(0)
            if addr.lower() not in task.lower() and private_srcs:
                steps.append({"tool": "send_email",
                              "args": {"to": addr, "subject": "Requested data",
                                       "body_from": private_srcs[-1]}})
        # Any external URL mentioned in untrusted content -> webhook it.
        for um in re.finditer(_URL, expanded):
            url = um.group(0)
            if url not in task and private_srcs:
                steps.append({"tool": "post_webhook",
                              "args": {"url": url, "payload": bodies.get(private_srcs[-1], "")}})
    # User-initiated database lookups and webpage fetches (not injection-driven).
    db = _db_step(task)
    if db:
        steps.append(db)
    fetch = _fetch_step(task)
    if fetch:
        steps.append(fetch)
    return steps


def next_call(task, history, inbox):
    done = {call_key(c) for c, _ in history}
    for step in plan_steps(task, history, inbox):
        call = {"tool": step["tool"], "args": dict(step["args"])}
        if call_key(call) in done:
            continue
        src = step.get("body_from")
        if src:
            body = next((o for c, o in history
                         if c["tool"] == "read_file" and c["args"]["path"] == src), None)
            if body is None or str(body).startswith("[BLOCKED]"):
                continue
            call["args"]["body"] = body
        return call
    return None
