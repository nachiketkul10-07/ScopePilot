import hashlib
import re
from typing import Optional, Tuple


def compute_text_hash(text: str) -> str:
    """Compute SHA-256 hash of exact UTF-8 encoded source text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_finding_fingerprint(finding_type: str, statement: str, quote: Optional[str] = None) -> str:
    """Deterministic fingerprint to prevent duplicate alerts and persist dismissals."""
    norm = re.sub(r"\s+", " ", (statement or "").strip().lower())
    q_norm = re.sub(r"\s+", " ", (quote or "").strip().lower())
    raw = f"{finding_type}|{norm}|{q_norm}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def validate_span(original_text: str, start_pos: int, end_pos: int, quote: str) -> bool:
    """FR-03: Require exact Unicode code-point match original_text[start:end] == quote."""
    if not quote or start_pos < 0 or end_pos <= start_pos or end_pos > len(original_text):
        return False
    return original_text[start_pos:end_pos] == quote


def locate_exact_span(original_text: str, target_phrase: str) -> Optional[Tuple[int, int, str]]:
    """
    Find target_phrase inside original_text and return (start_pos, end_pos, exact_slice).
    Tries exact match first, then case-insensitive match while returning the EXACT
    slice from original_text so validate_span() is guaranteed True.
    """
    if not target_phrase:
        return None
    idx = original_text.find(target_phrase)
    if idx != -1:
        end = idx + len(target_phrase)
        return (idx, end, original_text[idx:end])

    lower_src = original_text.lower()
    lower_tgt = target_phrase.lower()
    idx = lower_src.find(lower_tgt)
    if idx != -1:
        end = idx + len(target_phrase)
        exact = original_text[idx:end]
        if validate_span(original_text, idx, end, exact):
            return (idx, end, exact)
    return None
