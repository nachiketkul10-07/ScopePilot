"""Versioned prompt loader with untrusted-data framing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent / "prompts"


@dataclass(frozen=True)
class LoadedPrompt:
    name: str
    version: str
    system_instruction: str
    user_template: str


def load_prompt(name: str, version: str) -> LoadedPrompt:
    """Load a versioned prompt file from app/ai/prompts/<name>_<version>.txt.

    Prompt files split system instruction and user template using a single
    `---USER---` delimiter line.
    """
    filename = f"{name}_{version}.txt"
    path = PROMPTS_DIR / filename
    if not path.is_file():
        msg = f"Prompt file not found: {filename}"
        raise FileNotFoundError(msg)
    raw = path.read_text(encoding="utf-8")
    if "---USER---" not in raw:
        msg = f"Prompt file {filename} missing ---USER--- separator."
        raise ValueError(msg)
    system_part, user_part = raw.split("---USER---", 1)
    return LoadedPrompt(
        name=name,
        version=version,
        system_instruction=system_part.strip(),
        user_template=user_part.strip(),
    )


def fence_untrusted_text(label: str, text: str) -> str:
    """Wrap untrusted client text in explicit data delimiters."""
    safe_label = "".join(ch for ch in label if ch.isalnum() or ch == "_") or "client_data"
    # Neutralize accidental closing tag tokens so client text cannot break framing.
    escaped = text.replace(f"</{safe_label}>", f"<\\/{safe_label}>")
    return f"<{safe_label}>\n{escaped}\n</{safe_label}>"
