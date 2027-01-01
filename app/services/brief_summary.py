"""Draft editable brief fields from reviewed scope and unresolved items."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.prompts import fence_untrusted_text, load_prompt
from app.ai.runner import StructuredLLMRunner


class BriefSummary(BaseModel):
    objective: str = Field(min_length=1, max_length=1200)
    constraints: list[str] = Field(max_length=30)
    assumptions: list[str] = Field(max_length=30)


def fallback_summary(context: dict[str, Any]) -> BriefSummary:
    sources = context["reviewed_scope"]
    requirements = [s["statement"] for s in sources if s["kind"] in {"objective", "feature", "deliverable"}]
    answers = [s["statement"] for s in sources if s["kind"] == "decision"]
    if requirements or answers:
        objective = f"Develop {context['project_title']} to support " + "; ".join(requirements + answers) + "."
    elif context["requested_scope"]:
        objective = "Proposed project objective (pending review): " + "; ".join(context["requested_scope"])
    else:
        objective = f"Define the project scope for {context['project_title']} after client clarification."
    constraints = [s["statement"] for s in sources if s["kind"] in {"constraint", "date"}]
    constraints.extend(s["statement"] for s in sources if s["kind"] == "decision" and re.search(
        r"deadline|launch|delivery|shipping|fee|price|payment|location|area|hour|size|limit|access|mobile|budget|security",
        s["question"], re.I,
    ))
    return BriefSummary(
        objective=objective[:1200],
        constraints=list(dict.fromkeys(constraints))[:30],
        assumptions=[f"To confirm: {q['question']}" for q in context["open_items"]][:30],
    )


def generate_summary(db: Session, *, runner: StructuredLLMRunner, owner_id: uuid.UUID,
                     project_id: uuid.UUID, context: dict[str, Any]) -> BriefSummary:
    return runner.run_structured(
        db, job_id=None, project_id=project_id, owner_id=owner_id,
        stage="brief_summary", prompt=load_prompt("brief_summary", "v1"),
        user_content=fence_untrusted_text("brief_context", json.dumps(context, ensure_ascii=False)),
        response_schema=BriefSummary,
    )
