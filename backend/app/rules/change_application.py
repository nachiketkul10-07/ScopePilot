import re
from typing import Any


def normalize(text: str) -> str:
    return " ".join(text.casefold().split()).strip(" .,:;!?")


def find_removal_match(
    requirements: list[dict[str, Any]],
    target: str,
) -> dict[str, Any]:
    target = normalize(target)

    if not target:
        raise ValueError("Removal target cannot be empty.")

    # Prefer exact matches across existing requirement fields.
    exact = []
    for item in requirements:
        fields = [
            item.get("statement", ""),
            item.get("raw_statement", ""),
            item.get("title", ""),
        ]
        if any(normalize(str(f)) == target for f in fields if f):
            exact.append(item)

    if len(exact) == 1:
        return exact[0]

    if len(exact) > 1:
        raise ValueError("Ambiguous removal target.")

    # Allow a unique whole-phrase match when wording differs.
    pattern = re.compile(
        r"(?<!\w)" + re.escape(target) + r"(?!\w)"
    )
    partial = [
        item for item in requirements
        if pattern.search(normalize(str(item.get("statement", ""))))
    ]

    if len(partial) == 1:
        return partial[0]

    if len(partial) > 1:
        raise ValueError("Ambiguous removal target.")

    raise ValueError("Removal target not found.")
