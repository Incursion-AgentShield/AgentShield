"""Taint/lineage tracing.

Delegates to :mod:`app.gateway.semantic` which provides embedding-based
similarity (all-MiniLM-L6-v2) with base64/hex decoding, falling back to
fuzzy-string matching when the model is unavailable.
"""  # noqa: D401
from app.gateway.semantic import trace_lineage  # noqa: F401

__all__ = ["trace_lineage"]
