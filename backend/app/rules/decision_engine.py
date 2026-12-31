"""
Decision Dependency Engine & Workflow Divergence Engine.

Domain pack: cake_ecommerce_v1 (versioned rules for cake-ordering / e-commerce).
Rules:
- Enumerate valid workflows within the pack (capped at 64 combinations).
- Safe-to-start core = intersection of deliverables available in EVERY remaining valid workflow.
- Unverified AI links (basis == "ai") NEVER block work.
- Human answers to decisions deterministically recalculate deliverable readiness.
"""
from itertools import product
from typing import Any, Dict, List, Tuple

PACK_VERSION = "cake_ecommerce_v1"
WORKFLOW_CAP = 64


def is_pack_supported(profile: str | None) -> bool:
    return (profile or "").lower() in {"ecommerce", "cake_ecommerce"}


def build_default_cake_pack() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Returns (decisions, deliverables, dependencies) definitions for cake_ecommerce_v1.
    """
    deliverables = [
        {
            "code": "DEL-01",
            "name": "Product catalogue",
            "description": "Browse cakes by category, flavour, size, and price with responsive layout.",
            "readiness": "safe",
        },
        {
            "code": "DEL-02",
            "name": "Cake detail pages",
            "description": "Dedicated cake pages displaying descriptions, portion sizes, allergens, and photo gallery slots.",
            "readiness": "safe",
        },
        {
            "code": "DEL-03",
            "name": "Payment processing",
            "description": "Online payment gateway integration, transaction states, receipts, and failure recovery.",
            "readiness": "on_hold",
        },
        {
            "code": "DEL-04",
            "name": "Order confirmation",
            "description": "Customer confirmation flow, order reference generation, and bakery notification emails.",
            "readiness": "on_hold",
        },
        {
            "code": "DEL-05",
            "name": "Delivery & fulfillment options",
            "description": "Pickup scheduling vs local delivery zone check and slot rules.",
            "readiness": "conditional",
        },
    ]

    decisions = [
        {
            "code": "D-01",
            "question": "When should customers pay?",
            "why_it_matters": (
                "Determines whether checkout captures payment immediately or creates a pending "
                "order awaiting manual bakery approval with a follow-up payment link."
            ),
            "basis": "rule",
            "priority": 1,
            "options": [
                {
                    "key": "on_submit",
                    "label": "When submitting an order",
                    "description": "Charge full payment immediately during checkout before the bakery reviews the order.",
                    "impact_summary": "Enables instant order confirmation; requires automated refund handling if the bakery rejects a slot.",
                    "deliverable_effects": {
                        "DEL-03": "Direct checkout charge (immediate capture & webhook)",
                        "DEL-04": "Instant confirmed receipt with slot guarantee",
                    },
                },
                {
                    "key": "after_approval",
                    "label": "After bakery approval",
                    "description": "Submit order request first; bakery confirms availability and sends a payment link.",
                    "impact_summary": "Adds a pending-approval state and expiring payment link flow; avoids premature refunds.",
                    "deliverable_effects": {
                        "DEL-03": "Deferred payment link capture after bakery approval",
                        "DEL-04": "Two-step flow: Request Received -> Approved & Paid",
                    },
                },
            ],
            "trigger_keywords": ["pay", "payment", "order", "online"],
        },
        {
            "code": "D-02",
            "question": "How will customers receive their cakes?",
            "why_it_matters": (
                "Delivery requires service-area validation, delivery fees, and time-slot routing, "
                "while pickup-only keeps checkout simple."
            ),
            "basis": "rule",
            "priority": 2,
            "options": [
                {
                    "key": "pickup_only",
                    "label": "Store pickup only",
                    "description": "Customers select a pickup date and time at the bakery.",
                    "impact_summary": "Keeps scope focused on calendar slot selection with no delivery fee engine.",
                    "deliverable_effects": {
                        "DEL-05": "Pickup time-slot selector only",
                    },
                },
                {
                    "key": "pickup_and_delivery",
                    "label": "Pickup and local delivery",
                    "description": "Support both bakery pickup and local courier/zone-based delivery.",
                    "impact_summary": "Requires delivery radius check, address validation, and fee calculation.",
                    "deliverable_effects": {
                        "DEL-05": "Delivery zone check, address form & fee calculator",
                    },
                },
            ],
            "trigger_keywords": ["delivery", "area", "pickup", "fulfillment", "missing"],
        },
    ]

    dependencies = [
        {
            "decision_code": "D-01",
            "deliverable_code": "DEL-03",
            "basis": "rule",
            "rule_version": PACK_VERSION,
            "blocks_when_open": True,
            "effect_summary": "Payment timing dictates immediate charge vs deferred payment link architecture.",
            "effect_by_option": {
                "on_submit": {"readiness": "safe", "note": "Build direct checkout capture on submit."},
                "after_approval": {"readiness": "safe", "note": "Build approval queue + payment link capture."},
            },
        },
        {
            "decision_code": "D-01",
            "deliverable_code": "DEL-04",
            "basis": "rule",
            "rule_version": PACK_VERSION,
            "blocks_when_open": True,
            "effect_summary": "Order confirmation states differ between single-step paid and two-step approval.",
            "effect_by_option": {
                "on_submit": {"readiness": "safe", "note": "Send instant confirmed order receipt."},
                "after_approval": {"readiness": "safe", "note": "Send 'Request received', then 'Confirmed' after payment."},
            },
        },
        {
            "decision_code": "D-02",
            "deliverable_code": "DEL-05",
            "basis": "ai",  # Demonstrates: unverified AI links NEVER block core work; marked conditional
            "rule_version": PACK_VERSION,
            "blocks_when_open": False,
            "effect_summary": "Fulfillment mode changes whether delivery zones and fee calculation are needed.",
            "effect_by_option": {
                "pickup_only": {"readiness": "safe", "note": "Build store pickup slot selector only."},
                "pickup_and_delivery": {"readiness": "safe", "note": "Build pickup slots + local delivery zone fees."},
            },
        },
    ]

    return decisions, deliverables, dependencies


def evaluate_deliverable_readiness(
    decisions: List[Any],
    deliverables: List[Any],
    dependencies: List[Any],
) -> Tuple[int, List[Dict[str, Any]]]:
    """
    Recomputes deliverable readiness deterministically from current decision states.

    Returns:
      (valid_workflow_count, list of updates dicts for each deliverable)
    """
    dec_by_id = {d.id: d for d in decisions}

    # Count valid workflow combinations across open/answered decisions
    choices_per_decision: List[List[str]] = []
    for d in decisions:
        if d.review_state in {"dismissed", "not_applicable"}:
            continue
        if d.review_state == "answered" and d.answer:
            choices_per_decision.append([d.answer])
        else:
            opt_keys = [o.get("key", "") for o in (d.options or []) if o.get("key")]
            if opt_keys:
                choices_per_decision.append(opt_keys)

    if choices_per_decision:
        total = 1
        for c in choices_per_decision:
            total *= len(c)
        if total > WORKFLOW_CAP:
            valid_workflow_count = WORKFLOW_CAP
        else:
            valid_workflow_count = len(list(product(*choices_per_decision)))
    else:
        valid_workflow_count = 1

    # Group dependencies by deliverable_id
    deps_by_del: Dict[str, List[Any]] = {dl.id: [] for dl in deliverables}
    for dep in dependencies:
        deps_by_del.setdefault(dep.deliverable_id, []).append(dep)

    updates: List[Dict[str, Any]] = []
    for dl in deliverables:
        dl_deps = deps_by_del.get(dl.id, [])
        blocking_codes: List[str] = []
        conditional_codes: List[str] = []
        notes: List[str] = []

        for dep in dl_deps:
            dec = dec_by_id.get(dep.decision_id)
            if not dec or dec.review_state in {"dismissed", "not_applicable"}:
                continue

            if dec.review_state == "answered" and dec.answer:
                opt_info = (dep.effect_by_option or {}).get(dec.answer, {})
                if opt_info.get("note"):
                    notes.append(f"{dec.code}: {opt_info['note']}")
                continue

            # Decision is still open/candidate
            # FR-09 rule: unverified AI links (basis == "ai") NEVER block work
            if dep.basis != "ai" and dep.blocks_when_open:
                blocking_codes.append(dec.code)
            else:
                conditional_codes.append(dec.code)

        if blocking_codes:
            readiness = "on_hold"
            reason = f"Blocked by unresolved decision {', '.join(blocking_codes)} (verified rule dependency)."
        elif conditional_codes:
            readiness = "conditional"
            reason = (
                f"Proceed with caution — linked to open {', '.join(conditional_codes)} "
                "(non-blocking suggestion; confirm before finalising)."
            )
        else:
            readiness = "safe"
            reason = None

        updates.append(
            {
                "deliverable": dl,
                "readiness": readiness,
                "blocked_reason": reason,
                "active_workflow_note": " | ".join(notes) if notes else None,
                "blocking_decisions": blocking_codes + conditional_codes,
            }
        )

    return valid_workflow_count, updates
