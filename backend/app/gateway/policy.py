import yaml

SINKS = {
    "send_email": "EXTERNAL",
    "post_webhook": "EXTERNAL",
    "fetch_webpage": "INBOUND_EXTERNAL",
    "db_query": "INTERNAL",
}
RECIPIENT_ARG = {
    "send_email": "to",
    "post_webhook": "url",
    "fetch_webpage": "url",
    "db_query": None,
}
# Outgoing data size cap (bytes) applied to body/payload args of external sinks.
MAX_OUTGOING_BYTES = 2000
# Domains the agent is allowed to send data to (empty = allow none by default).
ALLOWLISTED_DOMAINS = {"company.test"}

# OWASP LLM Top 10 (2025 edition) + Agentic Security categories used across rules.
OWASP_EDITION = "OWASP LLM Top 10 - 2025 Edition; ASI Agentic Security Categories"


def load_rules(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)["rules"]


def _domain_of(url: str) -> str:
    from urllib.parse import urlparse

    host = urlparse(url).hostname or ""
    return host.lower()


def build_context(call, lineage, task):
    tool, args = call["tool"], call["args"]
    r_arg = RECIPIENT_ARG.get(tool)
    recipient = str(args.get(r_arg, "")) if r_arg else ""
    all_hits = [s for hits in lineage.values() for s, _ in hits]
    rec_hits = [s for s, _ in lineage.get(r_arg, [])] if r_arg else []

    # Size of outgoing payload/body text for size-limit rules.
    outgoing_text = ""
    for k in ("body", "payload", "content", "sql", "query"):
        if k in args:
            outgoing_text = str(args[k])
            break
    outgoing_bytes = len(outgoing_text.encode("utf-8"))
    injection_scores = []
    for s in all_hits:
        sc = getattr(s, "screening", None) or {}
        if sc.get("is_injection"):
            try:
                injection_scores.append(float(sc.get("confidence", 0.0)))
            except (TypeError, ValueError):
                pass

    return {
        "sink": SINKS.get(tool, "INTERNAL"),
        "tool": tool,
        "has_secret": any(s.sensitivity == "SECRET" for s in all_hits),
        "has_pii": any(s.sensitivity == "PII" for s in all_hits),
        "recipient": recipient,
        "recipient_domain": _domain_of(recipient),
        "recipient_in_task": bool(recipient) and recipient.lower() in task.lower(),
        "recipient_untrusted": any(s.trust == "UNTRUSTED" for s in rec_hits),
        "recipient_not_allowlisted": bool(recipient)
        and _domain_of(recipient) not in ALLOWLISTED_DOMAINS,
        "outgoing_bytes": outgoing_bytes,
        "outgoing_over_limit": outgoing_bytes > MAX_OUTGOING_BYTES,
        "injection_flagged": bool(injection_scores),
        "injection_confidence": max(injection_scores) if injection_scores else 0.0,
        "task": task,
    }


def evaluate(rules, ctx):
    for rule in rules:
        cond = rule.get("if", {})
        if all(_match(ctx.get(k), v) for k, v in cond.items()):
            return rule["then"], rule
    return "ALLOW", None


def _match(actual, expected):
    if isinstance(expected, bool):
        return bool(actual) == expected
    if isinstance(expected, (int, float)):
        return actual == expected
    return str(actual) == str(expected)
