"""
Deterministic scope comparison engine.
Compares a follow-up client message against an approved baseline without
inventing quotes or silently mutating the baseline.
"""
import re
from typing import Any, Dict, List

from app.rules.span_validator import locate_exact_span


_ADDITION_PATTERNS = [
    (r"\b(home delivery|delivery|deliver to|local delivery)\b", "Home delivery support",
     "Add local delivery option with address capture, delivery area check, and fee calculation."),
    (r"\b(whatsapp|sms|text notification|text alert)\b", "WhatsApp / SMS notifications",
     "Send automated order status alerts via WhatsApp or SMS in addition to email."),
    (r"\b(coupon|discount|promo code|voucher)\b", "Promo codes & discounts",
     "Add coupon code validation and discount calculations at checkout."),
    (r"\b(custom message|greeting card|cake message|inscription)\b", "Custom cake inscription",
     "Allow customers to enter a personalised message or note on the cake."),
    (r"\b(loyalty|points|rewards|membership)\b", "Customer loyalty program",
     "Track repeat customer points and rewards across orders."),
    (r"\b(admin|dashboard|inventory|stock)\b", "Bakery admin inventory view",
     "Provide an internal dashboard to track daily cake orders and stock availability."),
    (r"\b(mobile app|ios|android|native app)\b", "Native mobile application",
     "Expand beyond a responsive web app to build native iOS/Android applications."),
    (r"\b(multiple language|multilingual|hindi|marathi|translation)\b", "Multi-language support",
     "Support switching storefront copy between multiple languages."),
]

_MOD_PATTERNS = [
    (r"\b(cash on delivery|cod|pay on pickup|pay later|pay at store)\b", "Payment method change",
     "Introduce offline payment (cash on delivery or pay on pickup) alongside or replacing online payment."),
    (r"\b(next week|urgent|tomorrow|asap|two weeks|2 weeks|\d+\s+days?)\b", "Launch deadline change",
     "Client specified a tighter or updated launch timeline relative to the baseline."),
    (r"\b(redesign|luxury|animated|premium look|minimalist|modern)\b", "Visual design direction update",
     "Modify visual simplicity / design direction from the original approved baseline."),
]

_REMOVAL_PATTERNS = [
    (r"\b(remove|drop|don't need|no longer need|skip|without|cancel)\s+([^.,;]+)", "Scope item removal"),
]


def compare_message_to_baseline(message: str, baseline_items: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Returns proposed ScopeChange dicts (addition, modification, removal, unchanged)
    with strictly validated verbatim quote spans inside `message`.
    """
    changes: List[Dict[str, Any]] = []
    lower_msg = message.lower()

    existing_statements = " ".join(
        str(item.get("statement", "")) for item in baseline_items.get("confirmed_requirements", [])
    ).lower()

    matched_any = False

    # 1. Check removals first
    for pattern, default_title in _REMOVAL_PATTERNS:
        for m in re.finditer(pattern, message, flags=re.IGNORECASE):
            raw_phrase = m.group(0).strip()
            target = m.group(2).strip()
            span = locate_exact_span(message, raw_phrase)
            evidence = {
                "quote": span[2] if span else raw_phrase,
                "start_pos": span[0] if span else 0,
                "end_pos": span[1] if span else len(raw_phrase),
                "is_valid": span is not None,
            }
            changes.append(
                {
                    "kind": "removal",
                    "title": f"Remove: {target[:60]}",
                    "description": f"Client requested removing '{target}' from the approved scope baseline.",
                    "before_text": f"Included in baseline: {target}",
                    "after_text": "Removed from scope (pending approval)",
                    "evidence": evidence,
                }
            )
            matched_any = True

    # 2. Check additions
    for pattern, title, desc in _ADDITION_PATTERNS:
        m = re.search(pattern, lower_msg)
        if m:
            # Find surrounding sentence for clean verbatim quote
            quote_target = _extract_sentence(message, m.start(), m.end())
            span = locate_exact_span(message, quote_target)
            evidence = {
                "quote": span[2] if span else message[m.start():m.end()],
                "start_pos": span[0] if span else m.start(),
                "end_pos": span[1] if span else m.end(),
                "is_valid": span is not None,
            }
            already_in_baseline = m.group(1).lower() in existing_statements
            kind = "unchanged" if already_in_baseline else "addition"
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
    for pattern, title, desc in _MOD_PATTERNS:
        m = re.search(pattern, lower_msg)
        if m:
            quote_target = _extract_sentence(message, m.start(), m.end())
            span = locate_exact_span(message, quote_target)
            evidence = {
                "quote": span[2] if span else message[m.start():m.end()],
                "start_pos": span[0] if span else m.start(),
                "end_pos": span[1] if span else m.end(),
                "is_valid": span is not None,
            }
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
        changes.append(
            {
                "kind": "addition",
                "title": f"Client follow-up request",
                "description": f"Proposed scope addition extracted from client message for human review.",
                "before_text": "Not included in approved baseline",
                "after_text": cleaned,
                "evidence": {
                    "quote": span[2] if span else cleaned,
                    "start_pos": span[0] if span else 0,
                    "end_pos": span[1] if span else len(cleaned),
                    "is_valid": span is not None,
                },
            }
        )

    # Always include an unchanged reference item when baseline has confirmed requirements
    confirmed = baseline_items.get("confirmed_requirements", [])
    if confirmed:
        first_conf = confirmed[0]
        changes.append(
            {
                "kind": "unchanged",
                "title": f"Unchanged: {first_conf.get('statement', 'Core cake ordering')}",
                "description": "Core baseline requirement is not contradicted or removed by this follow-up message.",
                "before_text": first_conf.get("statement", ""),
                "after_text": first_conf.get("statement", ""),
                "evidence": {
                    "quote": "",
                    "start_pos": 0,
                    "end_pos": 0,
                    "is_valid": False,
                    "note": "No change requested in follow-up message.",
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
