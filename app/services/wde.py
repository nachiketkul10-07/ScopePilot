"""Bounded dynamic Workflow Divergence Engine (WDE) (Doc Sec 02 Stage 6 & Sec 11).

- Takes approved decision variable bindings (only human-resolved values prune workflows).
- Enforces an explicit combination cap (default 64) and abstains when exceeded.
- Safe-to-build core = artifacts common to EVERY remaining valid workflow (intersection).
- Conditional work = artifacts needed in SOME remaining valid workflows (union - intersection).
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product


@dataclass(frozen=True)
class WDEVariable:
    key: str
    options: tuple[str, ...]
    resolved_value: str | None = None
    artifacts_by_option: dict[str, tuple[str, ...]] | None = None


@dataclass(frozen=True)
class WorkflowPath:
    bindings: dict[str, str]
    artifacts: frozenset[str]


@dataclass(frozen=True)
class WDEResult:
    abstained: bool
    abstain_reason: str | None
    total_combinations: int
    cap: int
    valid_workflows: list[WorkflowPath]
    safe_core: list[str]
    conditional_artifacts: list[str]


def evaluate_workflow_divergence(
    variables: list[WDEVariable],
    *,
    base_artifacts: tuple[str, ...] = (),
    cap: int = 64,
) -> WDEResult:
    """Enumerate valid workflows within a strict cap and intersect required artifacts."""
    if not variables:
        core = sorted(set(base_artifacts))
        return WDEResult(
            abstained=False,
            abstain_reason=None,
            total_combinations=1,
            cap=cap,
            valid_workflows=[WorkflowPath(bindings={}, artifacts=frozenset(core))],
            safe_core=core,
            conditional_artifacts=[],
        )

    choices_per_var: list[list[str]] = []
    total = 1
    for var in variables:
        if var.resolved_value is not None and var.resolved_value in var.options:
            opts = [var.resolved_value]
        elif var.options:
            opts = list(var.options)
        else:
            return WDEResult(
                abstained=True,
                abstain_reason=f"Variable '{var.key}' has no declared options in domain pack.",
                total_combinations=0,
                cap=cap,
                valid_workflows=[],
                safe_core=sorted(set(base_artifacts)),
                conditional_artifacts=[],
            )
        choices_per_var.append(opts)
        total *= len(opts)

    if total > cap:
        return WDEResult(
            abstained=True,
            abstain_reason=(
                f"Workflow space ({total}) exceeds bounded cap ({cap}). "
                "Resolve high-impact decisions before enumerating all combinations."
            ),
            total_combinations=total,
            cap=cap,
            valid_workflows=[],
            safe_core=sorted(set(base_artifacts)),
            conditional_artifacts=[],
        )

    workflows: list[WorkflowPath] = []
    for combo in product(*choices_per_var):
        bindings: dict[str, str] = {}
        artifacts = set(base_artifacts)
        for var, chosen in zip(variables, combo, strict=True):
            bindings[var.key] = chosen
            if var.artifacts_by_option and chosen in var.artifacts_by_option:
                artifacts.update(var.artifacts_by_option[chosen])
        workflows.append(WorkflowPath(bindings=bindings, artifacts=frozenset(artifacts)))

    intersection = set(workflows[0].artifacts)
    union = set(workflows[0].artifacts)
    for wf in workflows[1:]:
        intersection &= wf.artifacts
        union |= wf.artifacts

    return WDEResult(
        abstained=False,
        abstain_reason=None,
        total_combinations=len(workflows),
        cap=cap,
        valid_workflows=workflows,
        safe_core=sorted(intersection),
        conditional_artifacts=sorted(union - intersection),
    )
