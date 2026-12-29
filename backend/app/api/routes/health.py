from fastapi import APIRouter

from app.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/config")
def config():
    return {
        "agent_provider": settings.agent_provider,
        "security_provider": settings.security_provider,
        "injection_screener": settings.injection_screener,
        "groq_key_present": bool(settings.groq_api_key),
        "gemini_key_present": bool(settings.gemini_api_key),
        "gmail_live": settings.gmail_live,
        "intent_verifier": settings.intent_verifier,
        "require_human_on_ask": settings.require_human_on_ask,
        "owasp_edition": "OWASP LLM Top 10 - 2025 Edition; ASI Agentic Security Categories",
    }
