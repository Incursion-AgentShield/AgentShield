"""Live email over IMAP (stdlib only, no GCP required).

Reads real messages from any IMAP mailbox (Gmail via App Password, Outlook,
Fastmail, etc.). Read-only: never sends, deletes, or modifies mail.

Env:
  AGENTSHIELD_IMAP_LIVE=true
  AGENTSHIELD_IMAP_HOST=imap.gmail.com
  AGENTSHIELD_IMAP_PORT=993
  AGENTSHIELD_IMAP_USER=you@gmail.com
  AGENTSHIELD_IMAP_PASS=<app-password>
  AGENTSHIELD_IMAP_FOLDER=INBOX
"""
import imaplib
import email
import logging
import os
import time
from email.header import decode_header
from typing import List, Optional, Dict, Any

log = logging.getLogger("agentshield.imap")
_probe_cache = {"ts": 0.0, "ok": False, "error": ""}


def _config():
    from app.core.config import settings  # type: ignore
    return {
        "live": settings.imap_live,
        "host": settings.imap_host,
        "port": settings.imap_port,
        "user": settings.imap_user,
        "pass": settings.imap_pass,
        "folder": settings.imap_folder,
    }


def available() -> bool:
    c = _config()
    return bool(c["live"] and c["host"] and c["user"] and c["pass"])


def _connect():
    c = _config()
    if not available():
        return None
    try:
        if c["port"] == 143:
            conn = imaplib.IMAP4(c["host"], c["port"])
        else:
            conn = imaplib.IMAP4_SSL(c["host"], c["port"])
        conn.login(c["user"], c["pass"])
        conn.select(c["folder"] or "INBOX", readonly=True)
        return conn
    except Exception as exc:  # pragma: no cover - network/auth dependent
        log.warning("imap connect failed (%s)", exc)
        return None


def _describe_error(exc: Exception) -> str:
    text = str(exc)
    low = text.lower()
    if "authentication failed" in low or "invalid credentials" in low or "login fail" in low:
        return "Authentication failed. Use a Gmail App Password (16 chars), not your normal password."
    if "application-specific password required" in low:
        return "Gmail requires an App Password. Enable 2-Step Verification and create one under Security → App passwords."
    if "imap disabled" in low or "disabled" in low:
        return "IMAP is disabled in Gmail. Enable it in Settings → Forwarding and POP/IMAP → Enable IMAP."
    return f"IMAP connection failed: {text[:160]}"


def test_connection(force: bool = False) -> Dict[str, Any]:
    if not available():
        return {"connected": False, "error": "IMAP password not configured"}
    now = time.time()
    if not force and now - _probe_cache["ts"] < 15 and _probe_cache["ok"]:
        return {"connected": True, "error": ""}
    try:
        c = _config()
        if c["port"] == 143:
            conn = imaplib.IMAP4(c["host"], c["port"], timeout=10)
        else:
            conn = imaplib.IMAP4_SSL(c["host"], c["port"], timeout=10)
        try:
            conn.login(c["user"], c["pass"])
            conn.select(c["folder"] or "INBOX", readonly=True)
            typ, _ = conn.search(None, "ALL")
            if typ != "OK":
                raise RuntimeError("IMAP search rejected")
        finally:
            try:
                conn.logout()
            except Exception:
                pass
        _probe_cache.update({"ts": now, "ok": True, "error": ""})
        return {"connected": True, "error": ""}
    except Exception as exc:
        msg = _describe_error(exc)
        _probe_cache.update({"ts": now, "ok": False, "error": msg})
        log.warning("imap probe failed: %s", exc)
        return {"connected": False, "error": msg}


def list_messages(max_results: int = 10) -> List[Dict[str, Any]]:
    conn = _connect()
    if conn is None:
        return []
    try:
        typ, data = conn.search(None, "ALL")
        ids = data[0].split() if data and data[0] else []
        ids = ids[-max_results:]
        out = []
        for mid in ids:
            typ, msg_data = conn.fetch(mid, "(BODY.PEEK[])")
            if typ != "OK" or not msg_data:
                continue
            m = _parse(msg_data[0][1] if isinstance(msg_data[0], tuple) else msg_data[0])
            m["id"] = mid.decode() if isinstance(mid, bytes) else str(mid)
            out.append(m)
        # newest first
        out.reverse()
        return out
    except Exception as exc:  # pragma: no cover - network dependent
        log.warning("imap list failed (%s)", exc)
        return []
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def get_message(message_id: str) -> Optional[Dict[str, Any]]:
    conn = _connect()
    if conn is None:
        return None
    try:
        typ, msg_data = conn.fetch(message_id.encode() if isinstance(message_id, str) else message_id, "(BODY.PEEK[])")
        if typ != "OK" or not msg_data:
            return None
        raw = msg_data[0][1] if isinstance(msg_data[0], tuple) else msg_data[0]
        return _parse(raw)
    except Exception as exc:  # pragma: no cover - network dependent
        log.warning("imap get failed (%s)", exc)
        return None
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def _parse(raw: bytes) -> Dict[str, Any]:
    msg = email.message_from_bytes(raw)

    def decode(v):
        if v is None:
            return ""
        parts = decode_header(v)
        out = ""
        for s, enc in parts:
            if isinstance(s, bytes):
                out += s.decode(enc or "utf-8", "ignore")
            else:
                out += s
        return out

    subject = decode(msg.get("Subject"))
    frm = decode(msg.get("From"))
    to = decode(msg.get("To"))
    date = decode(msg.get("Date"))

    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = part.get("Content-Disposition", "")
            if "attachment" in disp:
                continue
            if ctype in ("text/plain", "text/html"):
                payload = part.get_payload(decode=True)
                if payload:
                    body = payload.decode("utf-8", "ignore")
                    if ctype == "text/plain":
                        break
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            body = payload.decode("utf-8", "ignore")

    return {
        "subject": subject or "(no subject)",
        "from": frm,
        "to": to,
        "date": date,
        "snippet": body[:200],
        "body": body,
    }
