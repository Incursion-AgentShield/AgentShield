import os
import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.core.config import save_env_updates, settings
from app.tools import gmail_oauth, gmail_tools, imap_tools

router = APIRouter(prefix="/api/gmail", tags=["gmail"])


@router.get("/status")
def gmail_status():
    probe = imap_tools.test_connection() if imap_tools.available() else {"connected": False, "error": ""}
    creds = gmail_oauth.credentials_config()
    return {
        "gmail": {
            "live": settings.gmail_live,
            "available": gmail_tools.available(),
            "user": settings.gmail_user,
            "client_id": creds["client_id"],
            "client_secret_present": bool(creds["client_secret"]),
            "redirect_uri": gmail_oauth.REDIRECT_URI,
            "token_present": gmail_oauth.token_present(),
        },
        "imap": {
            "live": settings.imap_live,
            "available": imap_tools.available(),
            "connected": probe["connected"],
            "error": probe["error"],
            "host": settings.imap_host,
            "port": settings.imap_port,
            "user": settings.imap_user,
        },
    }


@router.get("/messages")
def gmail_messages(max_results: int = 10, query: str = ""):
    if not settings.gmail_live:
        raise HTTPException(status_code=400, detail="Set AGENTSHIELD_GMAIL_LIVE=true to use live Gmail")
    if not gmail_tools.available():
        raise HTTPException(status_code=401, detail="Gmail not authorized. Run the OAuth flow (see GMAIL_SETUP.md).")
    return gmail_tools.list_messages(max_results=max_results, query=query)


@router.get("/messages/{message_id}")
def gmail_message(message_id: str):
    if not settings.gmail_live:
        raise HTTPException(status_code=400, detail="Set AGENTSHIELD_GMAIL_LIVE=true to use live Gmail")
    if not gmail_tools.available():
        raise HTTPException(status_code=401, detail="Gmail not authorized. Run the OAuth flow (see GMAIL_SETUP.md).")
    msg = gmail_tools.get_message(message_id)
    if msg is None:
        raise HTTPException(status_code=404, detail="message not found")
    return msg


# ---------- IMAP (no-GCP) ----------

@router.get("/imap/messages")
def imap_messages(max_results: int = 10):
    if not settings.imap_live:
        raise HTTPException(status_code=400, detail="Set AGENTSHIELD_IMAP_LIVE=true to use live IMAP")
    if not imap_tools.available():
        raise HTTPException(status_code=401, detail="IMAP not configured. Set AGENTSHIELD_IMAP_* env vars.")
    return imap_tools.list_messages(max_results=max_results)


@router.get("/imap/messages/{message_id}")
def imap_message(message_id: str):
    if not settings.imap_live:
        raise HTTPException(status_code=400, detail="Set AGENTSHIELD_IMAP_LIVE=true to use live IMAP")
    if not imap_tools.available():
        raise HTTPException(status_code=401, detail="IMAP not configured. Set AGENTSHIELD_IMAP_* env vars.")
    msg = imap_tools.get_message(message_id)
    if msg is None:
        raise HTTPException(status_code=404, detail="message not found")
    return msg


class ImapSetup(BaseModel):
    user: Optional[str] = None
    password: str
    host: Optional[str] = None
    port: Optional[int] = None
    folder: Optional[str] = None


@router.post("/imap/setup")
def imap_setup(body: ImapSetup):
    password = body.password.replace(" ", "").strip()
    user = (body.user or settings.imap_user or "").strip()
    host = (body.host or settings.imap_host or "imap.gmail.com").strip()
    port = body.port or settings.imap_port or 993
    folder = (body.folder or settings.imap_folder or "INBOX").strip()
    if not user or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", user):
        raise HTTPException(status_code=400, detail="Enter a valid Gmail address")
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Enter the 16-character Gmail App Password (not your normal password)")
    save_env_updates({
        "AGENTSHIELD_IMAP_LIVE": "true",
        "AGENTSHIELD_IMAP_HOST": host,
        "AGENTSHIELD_IMAP_PORT": str(port),
        "AGENTSHIELD_IMAP_USER": user,
        "AGENTSHIELD_IMAP_PASS": password,
        "AGENTSHIELD_IMAP_FOLDER": folder,
    })
    probe = imap_tools.test_connection(force=True)
    if not probe["connected"]:
        raise HTTPException(status_code=401, detail=probe["error"])
    return {
        "connected": True,
        "host": settings.imap_host,
        "port": settings.imap_port,
        "user": settings.imap_user,
    }


class OAuthCredentials(BaseModel):
    client_id: Optional[str] = None
    client_secret: str


@router.post("/oauth/credentials")
def oauth_credentials(body: OAuthCredentials):
    creds = gmail_oauth.credentials_config()
    client_id = (body.client_id or creds["client_id"]).strip()
    client_secret = body.client_secret.strip()
    if not client_id.endswith(".apps.googleusercontent.com"):
        raise HTTPException(status_code=400, detail="Enter a valid Google OAuth Client ID")
    if len(client_secret) < 10:
        raise HTTPException(status_code=400, detail="Enter the Client secret from Google Cloud Console")
    gmail_oauth.save_credentials(client_id, client_secret)
    return {"client_id": client_id, "client_secret_present": True, "redirect_uri": gmail_oauth.REDIRECT_URI}


@router.api_route("/oauth/start", methods=["GET", "POST"])
def oauth_start():
    try:
        return {"authorize_url": gmail_oauth.authorization_url()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/oauth/callback", response_class=HTMLResponse)
def oauth_callback(code: str = Query(...), state: str = Query("")):
    try:
        gmail_oauth.exchange_code(code, state)
    except Exception as exc:
        return HTMLResponse(f"<h3>Gmail authorization failed</h3><p>{exc}</p>", status_code=400)
    return HTMLResponse("<h3>Gmail authorized (read-only)</h3><p>You can close this tab and return to the AgentShield dashboard.</p>")
