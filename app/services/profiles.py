"""Loader for optional project profile checklists and curated domain rules (JSON)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.errors import NotFoundError

PROFILES_DIR = Path(__file__).parent.parent / "data" / "profiles"


@dataclass(frozen=True)
class DomainRule:
    id: str
    decision: str
    options: tuple[str, ...]
    why_it_matters: str
    affects: tuple[str, ...]
    blocking: bool
    trigger_keywords: tuple[str, ...]


@dataclass(frozen=True)
class WorkflowAlternative:
    name: str
    common_elements: tuple[str, ...]
    distinct_elements: tuple[str, ...]


@dataclass(frozen=True)
class ProjectProfile:
    key: str
    name: str
    description: str
    checklist: tuple[str, ...]
    domain_rules: tuple[DomainRule, ...]
    workflow_alternatives: tuple[WorkflowAlternative, ...]


@lru_cache(maxsize=1)
def load_all_profiles() -> dict[str, ProjectProfile]:
    """Load all JSON profile files from app/data/profiles/."""
    profiles: dict[str, ProjectProfile] = {}
    for path in sorted(PROFILES_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        rules = tuple(
            DomainRule(
                id=str(r["id"]),
                decision=str(r["decision"]),
                options=tuple(str(o) for o in r["options"]),
                why_it_matters=str(r["why_it_matters"]),
                affects=tuple(str(a) for a in r["affects"]),
                blocking=bool(r["blocking"]),
                trigger_keywords=tuple(str(k).lower() for k in r["trigger_keywords"]),
            )
            for r in data.get("domain_rules", [])
        )
        workflows = tuple(
            WorkflowAlternative(
                name=str(w["name"]),
                common_elements=tuple(str(c) for c in w.get("common_elements", [])),
                distinct_elements=tuple(str(d) for d in w.get("distinct_elements", [])),
            )
            for w in data.get("workflow_alternatives", [])
        )
        profile = ProjectProfile(
            key=str(data["key"]),
            name=str(data["name"]),
            description=str(data["description"]),
            checklist=tuple(str(item) for item in data.get("checklist", [])),
            domain_rules=rules,
            workflow_alternatives=workflows,
        )
        profiles[profile.key] = profile
    return profiles


def get_profile(key: str | None) -> ProjectProfile | None:
    if not key:
        return None
    profiles = load_all_profiles()
    profile = profiles.get(key)
    if profile is None:
        raise NotFoundError("Project profile")
    return profile


def format_profile_context(profile: ProjectProfile | None) -> str:
    if profile is None:
        return "Project profile: none (general request)."
    lines = [
        f"Optional project profile: {profile.name} ({profile.key})",
        "Checklist reminders (do NOT assume the client asked for these):",
    ]
    for item in profile.checklist:
        lines.append(f"- {item}")
    return "\n".join(lines)
