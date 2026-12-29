"""Gmail OAuth2 (read-only) using stdlib only.

Credentials come from backend/credentials.json (Google Cloud Console -> Credentials
-> OAuth 2.0 Client ID -> Download JSON) or from AGENTSHIELD_GOOGLE_CLIENT_ID /
AGENTSHIELD_GOOGLE_CLIENT_SECRET in backend/.env.

Redirect URI registered in Google Cloud Console:
    http://localhost:8000/api/gmail/oauth/callback
"""
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional, Dict, Any

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REDIRECT_URI = os.getenv(
    "AGENTSHIELD_OAUTH_REDIRECT_URI",
    "http://localhost:8000/api/gmail/oauth/callback",
)

_states: Dict[str, float] = {}


def _paths():
    from app.core.config import settings  # type: ignore
    return settings.base_dir, settings.gmail_credentials_path, settings.gmail_token_path


def credentials_config() -> Dict[str, str]:
    base, cred_path, _ = _paths()
    out = {"client_id": "", "client_secret": ""}
    if cred_path and os.path.exists(cred_path):
        try:
            with open(cred_path, encoding="utf-8") as f:
                data = json.load(f)
            cfg = data.get("installed") or data.get("web") or data
            out["client_id"] = str(cfg.get("client_id", ""))
            out["client_secret"] = str(cfg.get("client_secret", ""))
        except Exception:
            pass
    out["client_id"] = os.getenv("AGENTSHIELD_GOOGLE_CLIENT_ID") or out["client_id"]
    out["client_secret"] = os.getenv("AGENTSHIELD_GOOGLE_CLIENT_SECRET") or out["client_secret"]
    return out


def save_credentials(client_id: str, client_secret: str) -> None:
    base, cred_path, _ = _paths()
    path = cred_path or os.path.join(base, "credentials.json")
    existing = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = {}
    cfg = dict(existing.get("installed") or {})
    cfg.update({
        "client_id": client_id,
        "client_secret": client_secret,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "redirect_uris": [REDIRECT_URI],
    })
    existing["installed"] = cfg
    with open(path, "w", encoding="utf-8") as f:
        json.dump(existing, f, indent=2)
    from app.core.config import save_env_updates, settings  # type: ignore
    save_env_updates({
        "AGENTSHIELD_GOOGLE_CLIENT_ID": client_id,
        "AGENTSHIELD_GOOGLE_CLIENT_SECRET": client_secret,
    })


def configured() -> bool:
    c = credentials_config()
    return bool(c["client_id"] and c["client_secret"])


def authorization_url() -> str:
    c = credentials_config()
    if not configured():
        raise RuntimeError("Missing Google OAuth client_secret. Add it in the Live Email tab or backend/credentials.json.")
    state = secrets.token_urlsafe(24)
    _states[state] = time.time() + 600
    now = time.time()
    for k, exp in list(_states.items()):
        if exp < now:
            _states.pop(k, None)
    params = {
        "client_id": c["client_id"],
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return AUTH_URL + "?" + urllib.parse.urlencode(params)


def _post_token(fields: Dict[str, str]) -> Dict[str, Any]:
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(
        TOKEN_URL,
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "ignore")
        try:
            err = json.loads(raw)
            msg = err.get("error_description") or err.get("error") or raw[:200]
        except Exception:
            msg = raw[:200]
        if "invalid_client" in msg or "client secret" in msg.lower():
            msg = "OAuth client_secret does not match this Client ID. Add a new secret in Google Cloud Console and paste it again."
        raise RuntimeError(msg) from exc


def _token_path() -> str:
    _, _, path = _paths()
    return path or os.path.join(_paths()[0], "token.json")


def exchange_code(code: str, state: str = "") -> Dict[str, Any]:
    if state and _states.pop(state, None) is None:
        raise RuntimeError("OAuth state expired or invalid. Restart authorization.")
    c = credentials_config()
    if not configured():
        raise RuntimeError("Missing Google OAuth client_secret.")
    data = _post_token({
        "code": code,
        "client_id": c["client_id"],
        "client_secret": c["client_secret"],
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
    })
    data["expires_at"] = time.time() + int(data.get("expires_in", 3600))
    data["client_id"] = c["client_id"]
    data["client_secret"] = c["client_secret"]
    with open(_token_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    from app.core.config import save_env_updates  # type: ignore
    save_env_updates({"AGENTSHIELD_GMAIL_LIVE": "true"})
    return data


def access_token() -> Optional[str]:
    path = _token_path()
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            tok = json.load(f)
    except Exception:
        return None
    c = credentials_config()
    if c["client_id"]:
        tok["client_id"] = c["client_id"]
    if c["client_secret"]:
        tok["client_secret"] = c["client_secret"]
    if tok.get("access_token") and float(tok.get("expires_at", 0)) > time.time() + 60:
        return tok["access_token"]
    refresh = tok.get("refresh_token")
    if not refresh or not tok.get("client_id") or not tok.get("client_secret"):
        return None
    try:
        data = _post_token({
            "refresh_token": refresh,
            "client_id": tok["client_id"],
            "client_secret": tok["client_secret"],
            "grant_type": "refresh_token",
        })
        tok["access_token"] = data["access_token"]
        tok["expires_at"] = time.time() + int(data.get("expires_in", 3600))
        with open(path, "w", encoding="utf-8") as f:
            json.dump(tok, f, indent=2)
        return tok["access_token"]
    except Exception:
        return None


def token_present() -> bool:
    return os.path.exists(_token_path())
