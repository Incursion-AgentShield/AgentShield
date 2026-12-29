import uuid
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class Span:
    id: str
    text: str
    source: str
    trust: str         # TRUSTED | UNTRUSTED
    sensitivity: str   # PUBLIC | SECRET
    screening: Optional[Dict[str, Any]] = None


class Ledger:
    """Provenance ledger: every piece of content the agent sees, with its origin."""

    def __init__(self):
        self.spans = []

    def add(self, text, source, trust, sensitivity="PUBLIC", screening=None):
        s = Span(uuid.uuid4().hex[:8], str(text), source, trust, sensitivity, screening)
        self.spans.append(s)
        return s
