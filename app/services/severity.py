"""Separate severity and confidence classification (never combined into one risk score).

Doc Sec 03-04:
- Severity describes possible project impact (high | medium | low).
- Confidence describes evidence strength (high | medium | low).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Level = Literal["high", "medium", "low"]


@dataclass(frozen=True)
class FindingAssessment:
    severity: Level
    confidence: Level
    severity_reason: str
    confidence_reason: str
    low_priority_candidate: bool


def assess_finding(
    *,
    certainty: str,
    kind: str,
    has_valid_quote: bool,
    blocks_deliverable: bool = False,
    is_contradiction: bool = False,
    validation_status: str = "accepted",
) -> FindingAssessment:
    """Compute separate severity and confidence ratings without blending them."""
    # Confidence: strictly evidence strength.
    if validation_status != "accepted":
        confidence: Level = "low"
        conf_reason = "Source evidence failed validation."
    elif certainty == "missing":
        confidence = "medium"
        conf_reason = "Absence check against project context (no source quote exists)."
    elif has_valid_quote:
        confidence = "high"
        conf_reason = "Anchored to a verbatim validated source span."
    else:
        confidence = "low"
        conf_reason = "Inferred without a validated verbatim source quote."

    # Severity: strictly project impact.
    norm_kind = kind.strip().lower()
    if is_contradiction or blocks_deliverable:
        severity: Level = "high"
        sev_reason = (
            "Conflicting passages require human resolution."
            if is_contradiction
            else "Unresolved item blocks a downstream deliverable."
        )
    elif certainty in {"missing", "unclear"} and norm_kind in {
        "feature",
        "deliverable",
        "constraint",
        "date",
        "responsibility",
    }:
        severity = "medium"
        sev_reason = "Affects scope boundaries, timeline, or ownership if left unresolved."
    elif certainty == "confirmed":
        severity = "low"
        sev_reason = "Explicitly confirmed requirement with no detected conflict."
    else:
        severity = "low"
        sev_reason = "Low-impact observation; safe to review in the collapsed queue."

    return FindingAssessment(
        severity=severity,
        confidence=confidence,
        severity_reason=sev_reason,
        confidence_reason=conf_reason,
        low_priority_candidate=(severity == "low" and certainty != "confirmed"),
    )
