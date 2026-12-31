"""Group equivalent work labels and detect conflicting answers."""

import re


_WORK_ITEM_ALIASES = {
    "product catalogue": "product catalog",
    "shopping cart interface": "shopping cart",
    "cart interface": "shopping cart",
    "booking form design": "booking form",
    "checkout flow": "checkout",
    "admin order management": "order management",
}


def work_item_key(title: str) -> str:
    normalized = " ".join(re.findall(r"\w+", title.casefold()))
    return _WORK_ITEM_ALIASES.get(normalized, normalized)


def _size_choices(answers: list[str]) -> tuple[bool, bool]:
    separate = any(
        re.search(r"\b(?:separate|individual)\b.*\b(?:listing|product|item)s?\b", answer)
        and re.search(r"\bsize", answer)
        for answer in answers
    )
    selectable = any(
        re.search(r"\b(?:selectable|dropdown|selector|dropdowns)\b", answer)
        and re.search(r"\bsize", answer)
        for answer in answers
    )
    return separate, selectable


def conflicting_size_answers(title: str, working_answers: list[str]) -> list[str]:
    if not re.search(r"catalog|cart|product pages?|cake pages", work_item_key(title)):
        return []
    separate, selectable = _size_choices([answer.casefold() for answer in working_answers])
    if separate and selectable:
        return [answer for answer in working_answers if any(_size_choices([answer.casefold()]))]
    return []
