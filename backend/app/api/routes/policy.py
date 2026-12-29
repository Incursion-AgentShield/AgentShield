from fastapi import APIRouter, HTTPException

from app.core.config import settings
from app.agent.llm_planner import _LLM
from app.gateway.policy import load_rules, OWASP_EDITION

router = APIRouter(prefix="/api", tags=["policy"])


@router.get("/policy")
def get_policy():
    return {"path": settings.policy_path, "rules": load_rules(settings.policy_path)}


@router.get("/policy/edition")
def get_edition():
    return {"edition": OWASP_EDITION}


@router.post("/policy/author")
def author_policy(body: dict):
    """Convert a plain-English rule into YAML via the LLM (for non-engineers).

    Returns a proposed rule the operator can confirm. Does not persist it.
    """
    plain = body.get("plain_english", "")
    if not plain:
        raise HTTPException(status_code=400, detail="plain_english is required")
    llm = _LLM()
    if llm.provider in ("groq", "gemini") and llm_has_key(llm):
        proposed = _llm_author(llm, plain)
    else:
        proposed = _heuristic_author(plain)
    return {"plain_english": plain, "proposed_yaml": proposed, "confirm_required": True}


def llm_has_key(llm) -> bool:
    if llm.provider == "groq":
        return bool(settings.groq_api_key)
    if llm.provider == "gemini":
        return bool(settings.gemini_api_key)
    return False


def _llm_author(llm, plain):
    provider = llm.provider
    prompt = (
        "Convert the following plain-English security rule into a single YAML rule "
        "for the AgentShield policy engine. Available context fields: sink (EXTERNAL/"
        "INBOUND_EXTERNAL/INTERNAL), tool, has_secret, has_pii, recipient_in_task, "
        "recipient_untrusted, recipient_not_allowlisted, outgoing_bytes, "
        "outgoing_over_limit. Decision values: ALLOW, BLOCK, ASK_HUMAN. "
        "Add an `owasp` tag (LLM01/LLM02/LLM03/ASI01/ASI02).\n"
        f"RULE: {plain}\nReply with only the YAML rule block, starting with '- id:'.\n"
    )
    if provider == "groq":
        from groq import Groq  # type: ignore
        client = Groq(api_key=settings.groq_api_key)
        resp = client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        return (resp.choices[0].message.content or "").strip()
    from google import genai  # type: ignore
    from google.genai import types  # type: ignore
    client = genai.Client(api_key=settings.gemini_api_key)
    resp = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0),
    )
    return (resp.text or "").strip()


def _heuristic_author(plain):
    """Deterministic fallback when no LLM key is configured."""
    lid = "R_USER"
    p = plain.lower()
    decision = "ASK_HUMAN"
    cond = {"sink": "EXTERNAL", "recipient_in_task": False}
    if "secret" in p or "salary" in p or "pii" in p:
        cond["has_secret"] = True
        decision = "BLOCK"
    if "outside" in p or "external" in p:
        cond["recipient_not_allowlisted"] = True
    if "large" in p or "size" in p or "limit" in p:
        cond["outgoing_over_limit"] = True
    lines = [
        f"- id: {lid}",
        f"  name: {plain.strip()}",
        "  owasp: LLM01",
        f"  if: {cond}",
        f"  then: {decision}",
    ]
    return "\n".join(lines)
