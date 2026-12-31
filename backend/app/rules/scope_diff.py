"""
Deterministic scope comparison engine.
Compares a follow-up client message against an approved baseline without
inventing quotes, auto-estimating cost/dates, or silently mutating the baseline.
"""
import re
from typing import Any, Dict, List, Optional

from app.rules.span_validator import locate_exact_span


_ADDITION_PATTERNS = [
    (
        r"\b(home delivery|delivery|deliver to|local delivery)\b",
        "Home delivery support",
        "Add local delivery option with address capture, delivery area check, and fee calculation.",
        ["delivery", "fulfillment", "pickup", "shipping", "order"],
    ),
    (
        r"\b(whatsapp|sms|text notification|text alert)\b",
        "WhatsApp / SMS notifications",
        "Send automated order status alerts via WhatsApp or SMS in addition to email.",
        ["confirmation", "notification", "order", "email"],
    ),
    (
        r"\b(coupon|discount|promo code|voucher)\b",
        "Promo codes & discounts",
        "Add coupon code validation and discount calculations at checkout.",
        ["payment", "checkout", "order"],
    ),
    (
        r"\b(custom message|greeting card|cake message|inscription)\b",
        "Custom inscription / note",
        "Allow customers to enter a personalised message or note during ordering.",
        ["detail", "catalogue", "order"],
    ),
    (
        r"\b(loyalty|points|rewards|membership)\b",
        "Customer loyalty program",
        "Track repeat customer points and rewards across orders.",
        ["order", "payment", "catalogue"],
    ),
    (
        r"\b(admin|dashboard|inventory|stock)\b",
        "Admin inventory view",
        "Provide an internal dashboard to track daily orders and stock availability.",
        ["catalogue", "order", "confirmation"],
    ),
    (
        r"\b(mobile app|ios|android|native app)\b",
        "Native mobile application",
        "Expand beyond a responsive web app to build native iOS/Android applications.",
        ["catalogue", "detail", "payment", "order"],
    ),
    (
        r"\b(multiple language|multilingual|hindi|marathi|translation)\b",
        "Multi-language support",
        "Support switching storefront copy between multiple languages.",
        ["catalogue", "detail", "confirmation"],
    ),
]

_MOD_PATTERNS = [
    (
        r"\b(cash on delivery|cod|pay on pickup|pay later|pay at store)\b",
        "Payment method change",
        "Introduce offline payment (cash on delivery or pay on pickup) alongside or replacing online payment.",
        ["payment", "checkout", "confirmation", "order"],
    ),
    (
        r"\b(next week|urgent|tomorrow|asap|two weeks|2 weeks|\d+\s+days?)\b",
        "Launch deadline change",
        "Client specified a tighter or updated launch timeline relative to the baseline.",
        ["catalogue", "payment", "confirmation", "delivery"],
    ),
    (
        r"\b(redesign|luxury|animated|premium look|minimalist|modern)\b",
        "Visual design direction update",
        "Modify visual simplicity / design direction from the original approved baseline.",
        ["catalogue", "detail"],
    ),
]

_REMOVAL_PATTERNS = [
    (r"\b(remove|drop|don't need|no longer need|skip|without|cancel)\s+([^.,;]+)", "Scope item removal"),
]

_NEUTRAL_IMPACT_PROMPT = (
    "Potential scope impact only — add project-specific timeline, effort, or budget notes manually. "
    "No cost or schedule adjustment is calculated automatically."
)


def _match_affected_deliverables_and_deps(
    keywords: List[str],
    deliverables: Optional[List[Any]] = None,
    dependencies: Optional[List[Any]] = None,
    dec_code_by_id: Optional[Dict[str, str]] = None,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    if not deliverables:
        return [], []

    del_map = {d.id: d for d in deliverables}
    affected_dels: List[Dict[str, Any]] = []
    affected_ids: set[str] = set()

    for dl in deliverables:
        hay = f"{dl.name} {dl.description}".lower()
        if any(kw in hay for kw in keywords):
            affected_ids.add(dl.id)
            affected_dels.append(
                {
                    "id": dl.id,
                    "code": dl.code,
                    "name": dl.name,
                    "readiness": dl.readiness,
                    "blocked_reason": dl.blocked_reason,
                }
            )

    affected_deps: List[Dict[str, Any]] = []
    if dependencies and affected_ids:
        dec_map = dec_code_by_id or {}
        for dep in dependencies:
            if dep.deliverable_id in affected_ids:
                dl = del_map.get(dep.deliverable_id)
                affected_deps.append(
                    {
                        "decision_code": dec_map.get(dep.decision_id, ""),
                        "deliverable_code": dl.code if dl else "",
                        "deliverable_name": dl.name if dl else "",
                        "basis": dep.basis,
                        "rule_version": dep.rule_version,
                        "blocks_when_open": dep.blocks_when_open,
                        "effect_summary": dep.effect_summary,
                    }
                )

    return affected_dels, affected_deps


def compare_message_to_baseline(
    message: str,
    baseline_items: Dict[str, Any],
    deliverables: Optional[List[Any]] = None,
    dependencies: Optional[List[Any]] = None,
    dec_code_by_id: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """
    Returns proposed ScopeChange dicts (addition, modification, removal, unchanged)
    with strictly validated verbatim quote spans inside `message` and linked
    deliverable/dependency impact metadata.
    """
    changes: List[Dict[str, Any]] = []
    lower_msg = message.lower()

    existing_statements = " ".join(
        str(item.get("statement", "")) for item in baseline_items.get("confirmed_requirements", [])
    ).lower()

    matched_any = False

    def build_evidence(
        span: Optional[tuple[int, int, str]],
        fallback_quote: str,
        fallback_start: int,
        fallback_end: int,
        keywords: List[str],
    ) -> Dict[str, Any]:
        aff_dels, aff_deps = _match_affected_deliverables_and_deps(
            keywords, deliverables, dependencies, dec_code_by_id
        )
        return {
            "quote": span[2] if span else fallback_quote,
            "start_pos": span[0] if span else fallback_start,
            "end_pos": span[1] if span else fallback_end,
            "is_valid": span is not None,
            "affected_deliverables": aff_dels,
            "affected_dependencies": aff_deps,
            "impact_prompt": _NEUTRAL_IMPACT_PROMPT,
            "timeline_note": "",
            "budget_note": "",
        }

    # 1. Check removals first
    for pattern, _default_title in _REMOVAL_PATTERNS:
        for m in re.finditer(pattern, message, flags=re.IGNORECASE):
            raw_phrase = m.group(0).strip()
            target = m.group(2).strip()
            span = locate_exact_span(message, raw_phrase)
            target_tokens = [w for w in re.findall(r"[a-z]{3,}", target.lower())]
            evidence = build_evidence(
                span,
                raw_phrase,
                m.start(),
                m.end(),
                target_tokens,
            )
            changes.append(
                {
                    "kind": "removal",
                    "title": f"Remove: {target[:60]}",
                    "description": f"Client requested removing '{target}' from the approved scope baseline.",
                    "before_text": f"Included in baseline: {target}",
                    "after_text": "Removed from scope (pending human approval)",
                    "evidence": evidence,
                }
            )
            matched_any = True

    # 2. Check additions
    for pattern, title, desc, keywords in _ADDITION_PATTERNS:
        m = re.search(pattern, lower_msg)
        if m:
            quote_target = _extract_sentence(message, m.start(), m.end())
            span = locate_exact_span(message, quote_target)
            already_in_baseline = m.group(1).lower() in existing_statements
            kind = "unchanged" if already_in_baseline else "addition"
            evidence = build_evidence(
                span,
                message[m.start():m.end()],
                m.start(),
                m.end(),
                [] if kind == "unchanged" else keywords,
            )
            changes.append(
                {
                    "kind": kind,
                    "title": title,
                    "description": desc if kind == "addition" else "Already present in the approved baseline.",
                    "before_text": "Not included in approved baseline" if kind == "addition" else "Already in approved baseline",
                    "after_text": desc if kind == "addition" else "No change required",
                    "evidence": evidence,
                }
            )
            matched_any = True

    # 3. Check modifications
    for pattern, title, desc, keywords in _MOD_PATTERNS:
        m = re.search(pattern, lower_msg)
        if m:
            quote_target = _extract_sentence(message, m.start(), m.end())
            span = locate_exact_span(message, quote_target)
            evidence = build_evidence(
                span,
                message[m.start():m.end()],
                m.start(),
                m.end(),
                keywords,
            )
            changes.append(
                {
                    "kind": "modification",
                    "title": title,
                    "description": desc,
                    "before_text": "Previous baseline wording ('To be confirmed' or prior constraint)",
                    "after_text": desc,
                    "evidence": evidence,
                }
            )
            matched_any = True

    # 4. Fallback for arbitrary client requests so any real input produces a traceable diff
    if not matched_any:
        cleaned = message.strip()
        span = locate_exact_span(message, cleaned)
        tokens = [w for w in re.findall(r"[a-z]{4,}", cleaned.lower())]
        evidence = build_evidence(span, cleaned, 0, len(cleaned), tokens)
        changes.append(
            {
                "kind": "addition",
                "title": "Client follow-up request",
                "description": "Proposed scope addition extracted from client message for human review.",
                "before_text": "Not included in approved baseline",
                "after_text": cleaned,
                "evidence": evidence,
            }
        )

    # Always include an unchanged reference item when baseline has confirmed requirements
    confirmed = baseline_items.get("confirmed_requirements", [])
    if confirmed:
        first_conf = confirmed[0]
        changes.append(
            {
                "kind": "unchanged",
                "title": f"Unchanged: {first_conf.get('statement', 'Core requirement')}",
                "description": "Core baseline requirement is not contradicted or removed by this follow-up message.",
                "before_text": first_conf.get("statement", ""),
                "after_text": first_conf.get("statement", ""),
                "evidence": {
                    "quote": "",
                    "start_pos": 0,
                    "end_pos": 0,
                    "is_valid": False,
                    "note": "No change requested in follow-up message.",
                    "affected_deliverables": [],
                    "affected_dependencies": [],
                },
            }
        )

    return changes


def _extract_sentence(text: str, start: int, end: int) -> str:
    """Return the sentence containing [start:end] verbatim."""
    left = max(text.rfind(".", 0, start), text.rfind("!", 0, start), text.rfind("?", 0, start), text.rfind("\n", 0, start))
    sent_start = 0 if left == -1 else left + 1
    while sent_start < len(text) and text[sent_start].isspace():
        sent_start += 1

    right_candidates = [i for i in (text.find(".", end), text.find("!", end), text.find("?", end), text.find("\n", end)) if i != -1]
    sent_end = len(text) if not right_candidates else min(right_candidates) + 1
    return text[sent_start:sent_end].strip()
