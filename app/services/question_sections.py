"""Section-wise categorization and dynamic conditional gate assignment for client questions.

Design rules:
- Every question is deterministically assigned to a clear section
  (frontend, payments, services, auth, operations, general).
- Questions depending on optional modules carry a `gate_key`
  (payments, accounts, integrations, delivery, mobile) so turning a module OFF
  hides its follow-up questions without deleting them.
"""

from __future__ import annotations

import re
from typing import Any, Literal

CategoryKey = Literal["frontend", "payments", "services", "auth", "operations", "general"]
GateKey = Literal["payments", "accounts", "integrations", "delivery", "mobile"]

SECTION_META: tuple[tuple[CategoryKey, str], ...] = (
    ("frontend", "Frontend & UI"),
    ("payments", "Payments & Checkout"),
    ("services", "Services & Integrations"),
    ("auth", "Auth & Security"),
    ("operations", "Delivery & Operations"),
    ("general", "Scope & Content"),
)

SECTION_LABELS: dict[str, str] = dict(SECTION_META)

GATE_META: dict[str, dict[str, str]] = {
    "payments": {
        "key": "payments",
        "label": "Online Payments",
        "description": "Payment gateway, checkout capture, refunds, subscriptions, invoices.",
    },
    "accounts": {
        "key": "accounts",
        "label": "User Accounts & Auth",
        "description": "Registration, login, OTP/SSO, roles, personalized dashboards.",
    },
    "integrations": {
        "key": "integrations",
        "label": "Third-Party Services & AI",
        "description": "WhatsApp/SMS, email alerts, AI APIs, external webhooks/services.",
    },
    "delivery": {
        "key": "delivery",
        "label": "Delivery & Tracking",
        "description": "Local delivery zones, pickup vs delivery, live order tracking.",
    },
    "mobile": {
        "key": "mobile",
        "label": "Mobile App",
        "description": "Native iOS/Android or installable app expectations.",
    },
}

_CATEGORY_RULES: tuple[tuple[CategoryKey, str], ...] = (
    (
        "payments",
        r"\b(pay|payment|gateway|stripe|razorpay|checkout|refund|subscription|membership|"
        r"invoice|pricing|deposit|cod|cash on delivery|billing|transaction)\b",
    ),
    (
        "auth",
        r"\b(login|log in|register|sign ?up|account|password|otp|oauth|sso|auth|"
        r"security|role|admin|permission|privacy|gdpr|hipaa|verification)\b",
    ),
    (
        "services",
        r"\b(whatsapp|sms|email|notification|alert|api|webhook|chatgpt|ai feature|"
        r"third[- ]party|integration|analytics|recommendation|crm|calendar sync)\b",
    ),
    (
        "operations",
        r"\b(delivery|deliver|pickup|shipping|tracking|courier|hosting|scalab|timeline|"
        r"deadline|tomorrow|launch|phase|maintenance|storage|backup|deploy)\b",
    ),
    (
        "frontend",
        r"\b(design|ui|ux|theme|color|logo|brand|animation|minimal|modern|responsive|"
        r"mobile|ios|android|native app|language|multilingual|page|catalogue|catalog|"
        r"gallery|dashboard|layout|competitor|unique|apple|instagram)\b",
    ),
)

_GATE_RULES: tuple[tuple[GateKey, str], ...] = (
    (
        "payments",
        r"\b(pay|payment|gateway|stripe|razorpay|checkout|refund|subscription|membership|"
        r"invoice|deposit|cod|cash on delivery|billing|transaction)\b",
    ),
    (
        "accounts",
        r"\b(login|log in|register|sign ?up|account|password|otp|oauth|sso|auth|"
        r"personalized dashboard|role|permission)\b",
    ),
    (
        "integrations",
        r"\b(whatsapp|sms|notification|webhook|chatgpt|ai feature|third[- ]party|"
        r"integration|crm|calendar sync|api)\b",
    ),
    (
        "delivery",
        r"\b(delivery|deliver|shipping|tracking|courier|fulfillment|zone|radius)\b",
    ),
    (
        "mobile",
        r"\b(mobile app|ios|android|native app|app store|play store)\b",
    ),
)


def classify_question(
    question: str,
    why_it_matters: str = "",
) -> tuple[CategoryKey, GateKey | None]:
    """Return deterministic (category_key, optional_gate_key) for a question."""
    haystack = f"{question} {why_it_matters}".lower()

    category: CategoryKey = "general"
    for key, pattern in _CATEGORY_RULES:
        if re.search(pattern, haystack, flags=re.IGNORECASE):
            category = key
            break

    gate: GateKey | None = None
    for g_key, pattern in _GATE_RULES:
        if re.search(pattern, haystack, flags=re.IGNORECASE):
            gate = g_key
            break

    return category, gate


def enrich_question_pack_with_sections(
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Attach section/gate metadata and return (rows, sections_summary, active_gates)."""
    section_counts: dict[str, int] = {key: 0 for key, _ in SECTION_META}
    gate_counts: dict[str, int] = {}

    enriched: list[dict[str, Any]] = []
    for row in rows:
        cat, gate = classify_question(
            str(row.get("question") or ""),
            str(row.get("why_it_matters") or ""),
        )
        section_counts[cat] = section_counts.get(cat, 0) + 1
        if gate:
            gate_counts[gate] = gate_counts.get(gate, 0) + 1
        enriched.append(
            {
                **row,
                "category": cat,
                "category_label": SECTION_LABELS[cat],
                "gate_key": gate,
            }
        )

    sections = [
        {"key": key, "label": label, "count": section_counts[key]}
        for key, label in SECTION_META
        if section_counts[key] > 0
    ]
    gates = [
        {**GATE_META[g_key], "count": gate_counts[g_key]}
        for g_key in ("payments", "accounts", "integrations", "delivery", "mobile")
        if gate_counts.get(g_key, 0) > 0
    ]
    return enriched, sections, gates
