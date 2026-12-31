from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


# ---------- Auth ----------
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    name: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    name: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- Evidence / Findings ----------
class EvidenceSpanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    start_pos: int
    end_pos: int
    quote: str
    is_valid: bool


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    request_id: str
    code: str
    type: str
    status: str
    statement: str
    explanation: Optional[str] = None
    basis: str
    review_state: str
    contradiction: bool
    contradiction_note: Optional[str] = None
    fingerprint: str
    row_version: int
    created_at: datetime
    spans: List[EvidenceSpanOut] = Field(default_factory=list)


class FindingCreateManual(BaseModel):
    type: str = Field(pattern="^(objective|deliverable|feature|constraint|date|responsibility)$")
    status: str = Field(pattern="^(confirmed|unclear|missing)$")
    statement: str = Field(min_length=3, max_length=1000)
    explanation: Optional[str] = Field(default=None, max_length=1000)
    quote: Optional[str] = Field(default=None, max_length=1000)


class FindingPatch(BaseModel):
    action: str = Field(pattern="^(confirm|edit|dismiss|reject|reopen)$")
    row_version: int = Field(ge=1)
    statement: Optional[str] = Field(default=None, min_length=3, max_length=1000)
    explanation: Optional[str] = Field(default=None, max_length=1000)
    status: Optional[str] = Field(default=None, pattern="^(confirmed|unclear|missing)$")
    type: Optional[str] = Field(default=None, pattern="^(objective|deliverable|feature|constraint|date|responsibility)$")


# ---------- Decisions & Dependencies ----------
class DecisionOption(BaseModel):
    key: str
    label: str
    description: str
    impact_summary: str
    deliverable_effects: dict[str, str] = Field(default_factory=dict)


class DependencyOut(BaseModel):
    id: str
    decision_id: str
    decision_code: str
    deliverable_id: str
    deliverable_name: str
    basis: str
    rule_version: str
    blocks_when_open: bool
    effect_summary: str
    effect_by_option: dict[str, Any] = Field(default_factory=dict)


class DeliverableOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    request_id: str
    code: str
    name: str
    description: str
    readiness: str
    blocked_reason: Optional[str] = None
    active_workflow_note: Optional[str] = None
    blocking_decisions: List[str] = Field(default_factory=list)


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    request_id: str
    code: str
    question: str
    why_it_matters: str
    options: List[dict[str, Any]]
    basis: str
    priority: int
    review_state: str
    answer: Optional[str] = None
    row_version: int
    trigger_finding_ids: List[str] = Field(default_factory=list)
    trigger_finding_codes: List[str] = Field(default_factory=list)
    affected_deliverables: List[str] = Field(default_factory=list)


class DecisionPatch(BaseModel):
    action: str = Field(pattern="^(answer|dismiss|reopen)$")
    answer: Optional[str] = None
    row_version: int = Field(ge=1)


class DecisionsWorkspaceOut(BaseModel):
    request_id: str
    profile: Optional[str]
    pack_version: str
    pack_supported: bool
    valid_workflow_count: int
    workflow_cap: int
    decisions: List[DecisionOut]
    deliverables: List[DeliverableOut]
    dependencies: List[DependencyOut]
    safe_core: List[DeliverableOut]
    on_hold: List[DeliverableOut]
    conditional: List[DeliverableOut]


# ---------- Requests ----------
class RequestCreate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=240)
    client_name: Optional[str] = Field(default="Client", max_length=200)
    text: str = Field(min_length=1, max_length=20000)
    profile: Optional[str] = Field(default="ecommerce", pattern="^(general|ecommerce|booking)$")


class RequestSummaryOut(BaseModel):
    id: str
    title: str
    client_name: str
    original_text: str
    text_hash: str
    profile: Optional[str]
    status: str
    engine_label: str
    is_demo: bool
    created_at: datetime
    counts: dict[str, int] = Field(default_factory=dict)
    latest_version_number: Optional[int] = None


class RequestCreatedOut(BaseModel):
    id: str
    title: str
    text_hash: str
    profile: Optional[str]
    status: str


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    request_id: str
    status: str
    step: str
    error: Optional[str] = None
    created_at: datetime


# ---------- Brief & Versions ----------
class AcceptanceCriterionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: Optional[str] = None
    finding_id: Optional[str] = None
    finding_code: Optional[str] = None
    given_text: str
    when_text: str
    then_text: str
    status: str


class AcceptanceCriterionInput(BaseModel):
    finding_id: Optional[str] = None
    finding_code: Optional[str] = None
    given_text: str = Field(max_length=1000)
    when_text: str = Field(max_length=1000)
    then_text: str = Field(max_length=1000)
    status: Optional[str] = Field(default=None, pattern="^(confirmed|to_be_confirmed)$")


class BriefOut(BaseModel):
    request_id: str
    project_title: str
    client_name: str
    objective: str
    confirmed_requirements: List[dict[str, Any]]
    functional_requirements: List[dict[str, Any]]
    non_functional_requirements: List[dict[str, Any]]
    constraints: List[dict[str, Any]]
    assumptions: List[str]
    unresolved_questions: List[dict[str, Any]]
    deferred_open_questions: List[dict[str, Any]] = Field(default_factory=list)
    client_question_cap: int = 3
    decisions: List[dict[str, Any]]
    deliverables: List[dict[str, Any]]
    acceptance_criteria: List[AcceptanceCriterionOut]
    open_item_count: int
    latest_version_number: Optional[int] = None
    latest_version_id: Optional[str] = None
    latest_version_status: Optional[str] = None


class BaselineApproveRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    objective: Optional[str] = Field(default=None, max_length=2000)
    assumptions: Optional[List[str]] = None
    non_functional_requirements: Optional[List[str]] = None
    acceptance_criteria: Optional[List[AcceptanceCriterionInput]] = None
    items: Optional[List[str]] = None  # finding IDs
    confirm: bool = True


class ScopeVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    request_id: str
    number: int
    title: str
    summary: str
    status: str
    items: dict[str, Any]
    approved_by: str
    approver_name: str
    approved_at: datetime
    created_at: datetime
    acceptance_criteria: List[AcceptanceCriterionOut] = Field(default_factory=list)


# ---------- Scope Comparison & Changes ----------
class CompareRequest(BaseModel):
    message: str = Field(min_length=3, max_length=20000)


class ScopeChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    request_id: str
    base_version_id: str
    message: str
    kind: str
    title: str
    description: str
    before_text: Optional[str] = None
    after_text: Optional[str] = None
    evidence: dict[str, Any]
    verdict: str
    rationale: Optional[str] = None
    applied_in_version: Optional[int] = None
    row_version: int
    created_at: datetime


class ChangeVerdictPatch(BaseModel):
    verdict: str = Field(pattern="^(accepted|rejected|deferred|proposed)$")
    rationale: Optional[str] = Field(default=None, max_length=1000)
    timeline_note: Optional[str] = Field(default=None, max_length=500)
    budget_note: Optional[str] = Field(default=None, max_length=500)
    row_version: int = Field(ge=1)


class ApplyChangesRequest(BaseModel):
    request_id: str
    change_ids: List[str] = Field(min_length=1)
    summary: Optional[str] = None


# ---------- Audit ----------
class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    actor_id: str
    request_id: Optional[str]
    entity: str
    entity_id: str
    action: str
    summary: str
    before: Optional[dict[str, Any]] = None
    after: Optional[dict[str, Any]] = None
    created_at: datetime
