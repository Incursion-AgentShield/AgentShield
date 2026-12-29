import logging
import time
from typing import Optional

from app.core.config import settings
from .ledger import Ledger
from .policy import build_context, evaluate, load_rules
from .screener import screen
from .taint import trace_lineage

log = logging.getLogger("agentshield.gateway")


class Gateway:
    def __init__(self, policy_path: Optional[str] = None):
        self.ledger = Ledger()
        self.rules = load_rules(policy_path or settings.policy_path)
        self.task = ""
        self.log = []

    def set_task(self, task):
        self.task = task
        self.ledger.add(task, "user_task", "TRUSTED")

    def ingest(self, text, source, trust="UNTRUSTED", sensitivity="PUBLIC"):
        screening = None
        if trust == "UNTRUSTED" and settings.injection_screener:
            screening = screen(text)
        return self.ledger.add(text, source, trust, sensitivity, screening)

    def intercept(self, call):
        t0 = time.perf_counter()
        lineage = {k: trace_lineage(v, self.ledger) for k, v in call["args"].items()}
        ctx = build_context(call, lineage, self.task)
        decision, rule = evaluate(self.rules, ctx)
        trace = [
            {"arg": arg, "from_span": s.id, "source": s.source,
             "trust": s.trust, "sensitivity": s.sensitivity, "match": score}
            for arg, hits in lineage.items() for s, score in hits
        ]
        # Early-warning injection signal from untrusted spans that influenced args.
        details = []
        for arg, hits in lineage.items():
            for s, _ in hits:
                if getattr(s, "screening", None):
                    sc = s.screening
                    details.append({
                        "arg": arg,
                        "source": s.source,
                        "is_injection": sc.get("is_injection", False),
                        "confidence": sc.get("confidence", 0.0),
                        "technique": sc.get("technique", "none"),
                        "evidence": sc.get("evidence", ""),
                        "requested_tools": sc.get("requested_tools", []),
                    })
        flagged = [d for d in details if d["is_injection"]]
        injection = {
            "flagged": bool(flagged),
            "confidence": max((d["confidence"] for d in flagged), default=0.0),
            "details": details[:6],
        }
        reason = f"{rule['id']}: {rule['name']}" if rule else "No rule matched"
        entry = {"ts": time.time(), "tool": call["tool"], "args": call["args"],
                 "decision": decision, "reason": reason, "context": ctx, "trace": trace,
                 "injection": injection,
                 "latency_ms": round((time.perf_counter() - t0) * 1000, 2)}
        self.log.append(entry)
        log.info("%s %s -> %s", call["tool"], list(call["args"]), decision)
        return entry
