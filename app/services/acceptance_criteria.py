"""Draft testable acceptance criteria from reviewed scope and saved answers."""

from __future__ import annotations

import json
import uuid
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.prompts import fence_untrusted_text, load_prompt
from app.ai.runner import StructuredLLMRunner


class CriterionSuggestion(BaseModel):
    source_id: str
    given_text: str = Field(min_length=1, max_length=600)
    when_text: str = Field(min_length=1, max_length=600)
    then_text: str = Field(min_length=1, max_length=600)


class CriterionSuggestions(BaseModel):
    criteria: list[CriterionSuggestion]


def criterion_status(row: dict[str, Any]) -> str:
    return "to_be_confirmed" if any(
        not str(row.get(field) or "").strip()
        or "to be confirmed" in str(row[field]).casefold()
        for field in ("given_text", "when_text", "then_text")
    ) else "confirmed"


def compose_criteria(
    sources: list[dict[str, Any]], suggestions: list[CriterionSuggestion] | None = None,
) -> list[dict[str, Any]]:
    """Use only known sources; preserve every source even if AI omits it."""
    by_id = {suggestion.source_id: suggestion for suggestion in suggestions or []}
    rows = []
    for source in sources:
        source_id = source["id"]
        is_decision = source["kind"] == "decision"
        statement = source["statement"]
        if is_decision:
            work = ", ".join(source["deliverables"]) or "the relevant workflow"
            fields = {
                "given_text": f"The agreed workflow for {work} is available",
                "when_text": f"A user exercises the workflow described by: {source['question']}",
                "then_text": f"The workflow follows the saved answer: {statement}",
            }
        else:
            fields = {
                "given_text": "The relevant website feature is ready for acceptance testing",
                "when_text": f"The reviewer tests the requirement: {statement}",
                "then_text": f"The observed behavior satisfies the confirmed requirement: {statement}",
            }
        suggested = by_id.get(source_id)
        if suggested:
            candidate = suggested.model_dump(exclude={"source_id"})
            # Incomplete suggestions still need review, and the grounded fallback is available.
            if criterion_status(candidate) == "confirmed":
                fields = candidate
        row = {
            "id": None,
            "finding_id": None if is_decision else source_id,
            "finding_code": None if is_decision else source["code"],
            "decision_id": source_id if is_decision else None,
            "decision_code": source["code"] if is_decision else None,
            **fields,
        }
        row["status"] = criterion_status(row)
        rows.append(row)
    return rows


def generate_criteria(
    db: Session, *, runner: StructuredLLMRunner, owner_id: uuid.UUID,
    project_id: uuid.UUID, sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    result = runner.run_structured(
        db, job_id=None, project_id=project_id, owner_id=owner_id,
        stage="acceptance_criteria", prompt=load_prompt("acceptance_criteria", "v1"),
        user_content=fence_untrusted_text("reviewed_scope", json.dumps(sources, ensure_ascii=False)),
        response_schema=CriterionSuggestions,
    )
    return compose_criteria(sources, result.criteria)
