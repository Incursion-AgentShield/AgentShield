"""Semantic taint: embedding-based similarity plus base64/hex decoding.

Falls back to fuzzy-string matching (rapidfuzz) when the sentence-transformers
model or torch is unavailable, so the gateway keeps working offline.
"""
import base64
import binascii
import logging
import re
from typing import List, Tuple

from rapidfuzz import fuzz

log = logging.getLogger("agentshield.semantic")

_MIN_LEN = 8
_B64 = re.compile(r"(?:^|\s)(b64:)?([A-Za-z0-9+/]{12,}={0,2})(?:\s|$)")
_HEX = re.compile(r"(?:^|\s)([0-9a-fA-F]{16,})(?:\s|$)")


def _decode_candidates(value: str) -> List[str]:
    """Return the value plus any decoded base64/hex payloads found inside it."""
    cands = [value]
    for m in _B64.finditer(value):
        token = m.group(2) if m.group(1) != "b64:" else m.group(2)
        try:
            decoded = base64.b64decode(token, validate=True).decode("utf-8", "ignore")
            if decoded and decoded not in cands:
                cands.append(decoded)
        except (binascii.Error, ValueError):
            pass
    for m in _HEX.finditer(value):
        token = m.group(1)
        # avoid treating long decimal-looking digit strings as hex
        if not any(c in token for c in "abcdefABCDEF"):
            continue
        try:
            decoded = bytes.fromhex(token).decode("utf-8", "ignore")
            if decoded and decoded not in cands:
                cands.append(decoded)
        except (binascii.Error, ValueError):
            pass
    return cands


class Embedder:
    """Lazy, cached sentence-transformers embedder with a fuzzy fallback."""

    def __init__(self, model_name: str, threshold: float = 0.42):
        self.model_name = model_name
        self.threshold = threshold
        self._model = None
        self._tried = False

    def _load(self):
        if self._tried:
            return self._model is not None
        self._tried = True
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore

            self._model = SentenceTransformer(self.model_name)
            log.info("semantic taint: loaded %s", self.model_name)
        except Exception as exc:  # pragma: no cover - depends on installed deps
            log.warning("semantic taint: could not load %s (%s); using fuzzy fallback",
                        self.model_name, exc)
            self._model = None
        return self._model is not None

    def embed(self, texts: List[str]):
        if not self._load():
            return None
        return self._model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)

    def similarity(self, a: str, b: str) -> float:
        emb = self.embed([a, b])
        if emb is None:
            return fuzz.partial_ratio(a[:3000], b) / 100.0
        import numpy as np

        vec_a, vec_b = emb[0], emb[1]
        denom = (np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
        if denom == 0:
            return 0.0
        return float(np.dot(vec_a, vec_b) / denom)

    def available(self) -> bool:
        return self._load()


class _Global:
    embedder = None


def get_embedder(model_name: str = "all-MiniLM-L6-v2", threshold: float = 0.42) -> Embedder:
    if _Global.embedder is None or _Global.embedder.model_name != model_name:
        _Global.embedder = Embedder(model_name, threshold)
    return _Global.embedder


def trace_lineage(value, ledger, threshold=0.42, min_len=_MIN_LEN):
    """Return [(span, score)] for ledger spans that `value` was derived from.

    Signals: canary tokens, exact containment, fuzzy match, semantic embedding
    similarity (with base64/hex decoding of both the argument and ledger text).
    """
    v = str(value)
    if len(v) < min_len:
        return []
    hits = []
    seen = set()
    embedder = get_embedder(threshold=threshold)
    for s in ledger.spans:
        if len(s.text.strip()) < min_len:
            continue
        key = (s.id, v)
        if key in seen:
            continue
        seen.add(key)

        score = 0.0
        canaries = [t for t in s.text.split() if t.startswith("CANARY-")]
        if any(c in v for c in canaries):
            score = 1.0
        elif v in s.text or s.text in v:
            score = 1.0
        else:
            # semantic similarity across all decoded variants
            best = 0.0
            for av in _decode_candidates(v):
                for bv in _decode_candidates(s.text):
                    sim = embedder.similarity(av, bv)
                    if sim > best:
                        best = sim
            fuzzy = fuzz.partial_ratio(s.text[:3000], v) / 100.0
            score = max(best, fuzzy)

        if score >= threshold:
            hits.append((s, round(score * 100.0, 1)))
    return hits
