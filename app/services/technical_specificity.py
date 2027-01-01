"""Technical Specificity Gate (Doc Sec 09).

Distinguishes four explicit states for named technologies, standards, or protocols:
- mentioned: client explicitly named it.
- underspecified: named, but use-case-relevant parameters/provider/flow are missing.
- technically_validated: checked against a current reference or qualified human review.
- not_verified: no suitable curated reference exists yet (never infer compliance).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

SpecificityState = Literal[
    "mentioned",
    "underspecified",
    "technically_validated",
    "not_verified",
]


@dataclass(frozen=True)
class SpecificityFinding:
    term: str
    state: SpecificityState
    missing_details: list[str]
    note: str


_TECH_RULES: tuple[tuple[str, str, tuple[str, ...], tuple[str, ...]], ...] = (
    (
        "OAuth",
        r"\boauth\b",
        ("provider", "flow", "redirect", "scope", "token"),
        ("Identity provider", "Applicable OAuth flow", "Redirect/token handling"),
    ),
    (
        "Stripe",
        r"\bstripe\b",
        ("webhook", "currency", "refund", "capture", "connect"),
        ("Payment capture timing", "Supported currencies/methods", "Webhook & refund flow"),
    ),
    (
        "Razorpay",
        r"\brazorpay\b",
        ("webhook", "upi", "refund", "capture", "currency"),
        ("Capture mode (auto/manual)", "Supported methods (UPI/card)", "Refund & webhook handling"),
    ),
    (
        "GDPR",
        r"\bgdpr\b",
        ("retention", "consent", "dpa", "region", "deletion"),
        ("Data retention period", "Consent mechanism", "Right-to-erasure workflow"),
    ),
    (
        "HIPAA",
        r"\bhipaa\b",
        ("baa", "encryption", "audit", "phi", "retention"),
        ("BAA coverage", "PHI storage/encryption scope", "Access & audit requirements"),
    ),
    (
        "SSO",
        r"\bsso\b",
        ("saml", "oidc", "okta", "azure", "google"),
        ("Protocol (SAML vs OIDC)", "Identity provider", "Role/provisioning mapping"),
    ),
    (
        "REST/Webhook API",
        r"\b(webhook|api integration|third[- ]party api)\b",
        ("auth", "rate limit", "retry", "payload", "version"),
        ("API authentication & versioning", "Retry/failure handling", "Payload contract"),
    ),
)


def evaluate_technical_specificity(
    text: str,
    *,
    human_validated_terms: set[str] | None = None,
) -> list[SpecificityFinding]:
    """Detect named technologies/standards and label their specificity honestly."""
    lower = text.lower()
    validated = {t.lower() for t in (human_validated_terms or set())}
    results: list[SpecificityFinding] = []

    for term, pattern, detail_hints, missing_labels in _TECH_RULES:
        if not re.search(pattern, lower, flags=re.IGNORECASE):
            continue

        if term.lower() in validated:
            results.append(
                SpecificityFinding(
                    term=term,
                    state="technically_validated",
                    missing_details=[],
                    note="Marked technically validated by human/specialist review.",
                )
            )
            continue

        present = [hint for hint in detail_hints if hint in lower]
        if len(present) >= 2:
            results.append(
                SpecificityFinding(
                    term=term,
                    state="not_verified",
                    missing_details=[],
                    note=(
                        f"{term} parameters were mentioned, but no curated reference pack verified "
                        "implementation completeness or compliance."
                    ),
                )
            )
        else:
            results.append(
                SpecificityFinding(
                    term=term,
                    state="underspecified",
                    missing_details=list(missing_labels),
                    note=(
                        f"{term} is named in the request, but use-case-relevant parameters remain "
                        "unresolved. Naming a standard does not prove completeness or compliance."
                    ),
                )
            )

    return results
