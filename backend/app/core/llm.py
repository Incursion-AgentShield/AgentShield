"""Stdlib JSON-only LLM helper for the security judges (Groq / Gemini).

All security calls use temperature 0 and JSON-only output. No third-party SDKs
are required; requests go over urllib so the backend works with just stdlib.
"""
import json
import logging
import re
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from app.core.config import settings

log = logging.getLogger("agentshield.llm")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"


def _has_key(provider: str) -> bool:
    if provider == "groq":
        return bool(settings.groq_api_key)
    if provider == "gemini":
        return bool(settings.gemini_api_key)
    return False


def resolve_provider(provider: Optional[str] = None) -> str:
    """Pick the provider for a security judge call.

    An explicit groq/gemini override wins when it has a key; otherwise use
    AGENTSHIELD_SECURITY_PROVIDER. "mock" disables LLM judges (offline fallback).
    """
    p = (provider or "").lower()
    if p in ("groq", "gemini") and _has_key(p):
        return p
    sp = (settings.security_provider or "mock").lower()
    if sp in ("groq", "gemini") and _has_key(sp):
        return sp
    return "mock"


def _parse_json(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    raw = text.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(raw[start:end + 1])
            return obj if isinstance(obj, dict) else None
        except Exception:
            pass
    return None


def _post_json(url: str, body: Dict[str, Any], headers: Dict[str, str], timeout: int = 45) -> Optional[Dict[str, Any]]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "ignore"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "ignore")
        log.warning("llm http %s: %s", exc.code, raw[:200])
        return None
    except Exception as exc:  # pragma: no cover - network dependent
        log.warning("llm request failed: %s", type(exc).__name__)
        return None


def _groq_chat(system: str, user: str) -> Optional[Dict[str, Any]]:
    resp = _post_json(
        GROQ_URL,
        {
            "model": settings.groq_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        },
        {
            "Authorization": f"Bearer {settings.groq_api_key}",
            "User-Agent": "Mozilla/5.0 AgentShield",
        },
    )
    if not resp:
        return None
    try:
        content = resp["choices"][0]["message"]["content"] or ""
    except Exception:
        return None
    return _parse_json(content)


def _gemini_chat(system: str, user: str) -> Optional[Dict[str, Any]]:
    url = GEMINI_URL.format(model=settings.gemini_model, key=settings.gemini_api_key)
    resp = _post_json(
        url,
        {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
            },
        },
        {},
    )
    if not resp:
        return None
    try:
        parts = resp["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    except Exception:
        return None
    return _parse_json(text)


def chat_json(system: str, user: str, provider: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Run one JSON-only, temperature-0 security judge call.

    Returns the parsed JSON object, or None when no provider/key is configured
    or the call fails (callers fall back to deterministic logic).
    """
    primary = resolve_provider(provider)
    if primary == "mock":
        return None
    order = [primary]
    other = "gemini" if primary == "groq" else "groq"
    if _has_key(other):
        order.append(other)
    for p in order:
        obj = _groq_chat(system, user) if p == "groq" else _gemini_chat(system, user)
        if obj is not None:
            return obj
    return None
