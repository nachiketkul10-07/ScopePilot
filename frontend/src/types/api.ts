export interface User {
  id: string;
  email: string;
  name: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface RequestCounts {
  findings_total: number;
  reviewed?: number;
  confirmed: number;
  unclear: number;
  missing: number;
  open_decisions: number;
  decisions_total: number;
  safe_deliverables: number;
  blocked_deliverables: number;
  conditional_deliverables: number;
  scope_changes: number;
  pending_changes: number;
}

export interface RequestSummary {
  decision_job_id?: string;
  id: string;
  title: string;
  client_name: string;
  original_text: string;
  text_hash: string;
  profile: string | null;
  status: string;
  engine_label: string;
  is_demo: boolean;
  created_at: string;
  latest_version_number: number | null;
  counts: RequestCounts;
}

export interface EvidenceSpan {
  id: string;
  start_pos: number;
  end_pos: number;
  quote: string;
  is_valid: boolean;
}

export interface TechnicalSpecificityItem {
  term: string;
  state: 'mentioned' | 'underspecified' | 'technically_validated' | 'not_verified';
  missing_details: string[];
  note: string;
}

export interface Finding {
  id: string;
  request_id: string;
  code: string;
  type: 'objective' | 'deliverable' | 'feature' | 'constraint' | 'date' | 'responsibility';
  status: 'confirmed' | 'unclear' | 'missing';
  statement: string;
  explanation: string | null;
  basis: string;
  review_state: 'suggested' | 'confirmed' | 'edited' | 'dismissed' | 'rejected';
  contradiction: boolean;
  contradiction_note: string | null;
  severity?: 'high' | 'medium' | 'low';
  confidence?: 'high' | 'medium' | 'low';
  severity_reason?: string;
  confidence_reason?: string;
  low_priority_candidate?: boolean;
  technical_specificity?: TechnicalSpecificityItem[];
  fingerprint: string;
  row_version: number;
  created_at: string;
  spans: EvidenceSpan[];
}

export interface DecisionOption {
  key: string;
  label: string;
  description: string;
  impact_summary: string;
  deliverable_effects: Record<string, string>;
}

export interface Decision {
  id: string;
  request_id: string;
  code: string;
  question: string;
  why_it_matters: string;
  options: DecisionOption[];
  basis: string;
  priority: number;
  review_state: 'candidate' | 'open' | 'answered' | 'dismissed' | 'not_applicable';
  answer: string | null;
  row_version: number;
  trigger_finding_ids: string[];
  trigger_finding_codes: string[];
  affected_deliverables: string[];
  from_gap?: boolean;
  clarification_details?: { id: string; code: string; statement: string; explanation?: string | null }[];
  answer_mode?: 'text' | 'options';
  example_answer?: string;
}

export interface Deliverable {
  id: string;
  request_id: string;
  code: string;
  name: string;
  description: string;
  readiness: 'safe' | 'on_hold' | 'conditional';
  blocked_reason: string | null;
  active_workflow_note: string | null;
  blocking_decisions: string[];
  answers_to_review?: { id: string; code: string; answer: string }[];
}

export interface Dependency {
  id: string;
  decision_id: string;
  decision_code: string;
  deliverable_id: string;
  deliverable_name: string;
  basis: string;
  rule_version: string;
  blocks_when_open: boolean;
  effect_summary: string;
  effect_by_option: Record<string, { readiness?: string; note?: string }>;
}

export interface WDESummary {
  abstained: boolean;
  abstain_reason: string | null;
  total_combinations: number;
  cap: number;
  safe_core: string[];
  conditional_artifacts: string[];
}

export interface DecisionsWorkspace {
  clarification_coverage?: { total: number; covered: number };
  request_id: string;
  profile: string | null;
  pack_version: string;
  pack_supported: boolean;
  valid_workflow_count: number;
  workflow_cap: number;
  wde_summary?: WDESummary;
  website_research?: { category: string; status: string; sources: string[] } | null;
  decisions: Decision[];
  deliverables: Deliverable[];
  dependencies: Dependency[];
  safe_core: Deliverable[];
  on_hold: Deliverable[];
  conditional: Deliverable[];
}

export interface AcceptanceCriterion {
  id?: string | null;
  finding_id?: string | null;
  finding_code?: string | null;
  decision_id?: string | null;
  decision_code?: string | null;
  given_text: string;
  when_text: string;
  then_text: string;
  status: string;
}

export interface BriefFindingItem {
  id: string;
  code: string;
  type: string;
  status: string;
  review_state: string;
  statement: string;
  raw_statement: string;
  quote: string | null;
}

export interface UnresolvedQuestion {
  id: string;
  code: string;
  kind?: 'decision' | 'finding';
  question: string;
  why_it_matters: string;
  status: string;
}

export interface BriefContradiction {
  id: string;
  code: string;
  statement: string;
  note: string;
  passages: string[];
}

export interface BriefData {
  request_id: string;
  project_title: string;
  client_name: string;
  objective: string;
  confirmed_requirements: BriefFindingItem[];
  functional_requirements: BriefFindingItem[];
  non_functional_requirements: { label: string; value: string }[];
  constraints: BriefFindingItem[];
  contradictions?: BriefContradiction[];
  scope_constraints: string[];
  assumptions: string[];
  unresolved_questions: UnresolvedQuestion[];
  deferred_open_questions?: UnresolvedQuestion[];
  client_question_cap?: number;
  decisions: {
    id: string;
    code: string;
    question: string;
    review_state: string;
    answer: string | null;
    answer_label: string;
    basis: string;
  }[];
  deliverables: {
    id: string;
    code: string;
    name: string;
    description: string;
    readiness: string;
    blocked_reason: string | null;
    active_workflow_note: string | null;
  }[];
  acceptance_criteria: AcceptanceCriterion[];
  open_item_count: number;
  latest_version_number: number | null;
  latest_version_id: string | null;
  latest_version_status: string | null;
}

export interface ScopeVersion {
  id: string;
  request_id: string;
  number: number;
  title: string;
  summary: string;
  status: 'approved' | 'superseded';
  items: Record<string, unknown> & {
    objective?: string;
    confirmed_requirements?: BriefFindingItem[];
    applied_changes?: string[];
  };
  approved_by: string;
  approver_name: string;
  approved_at: string;
  created_at: string;
  acceptance_criteria: AcceptanceCriterion[];
}

export interface AffectedDeliverable {
  id: string;
  code: string;
  name: string;
  readiness: string;
  blocked_reason?: string | null;
}

export interface AffectedDependency {
  decision_code: string;
  deliverable_code: string;
  deliverable_name: string;
  basis: string;
  rule_version: string;
  blocks_when_open: boolean;
  effect_summary: string;
}

export interface ScopeChange {
  id: string;
  request_id: string;
  base_version_id: string;
  message: string;
  kind: 'addition' | 'modification' | 'removal' | 'unchanged';
  title: string;
  description: string;
  before_text: string | null;
  after_text: string | null;
  evidence: {
    quote?: string;
    start_pos?: number;
    end_pos?: number;
    is_valid?: boolean;
    note?: string;
    affected_deliverables?: AffectedDeliverable[];
    affected_dependencies?: AffectedDependency[];
    impact_prompt?: string;
    timeline_note?: string;
    budget_note?: string;
  };
  verdict: 'proposed' | 'accepted' | 'rejected' | 'deferred';
  rationale: string | null;
  applied_in_version: number | null;
  row_version: number;
  created_at: string;
}

export interface AuditEvent {
  id: string;
  actor_id: string;
  request_id: string | null;
  entity: string;
  entity_id: string;
  action: string;
  summary: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  created_at: string;
}

export interface JobStatus {
  project?: RequestSummary;
  findings?: Finding[];
  id: string;
  request_id: string;
  status: string;
  step: string;
  error: string | null;
  created_at: string;
}

export interface AlignmentOption {
  key: string;
  label: string;
}

export interface AlignmentAnswer {
  choice_key: string;
  free_text?: string;
  submitted_at?: string;
}

export interface AlignmentResolution {
  freelancer_text?: string | null;
  freelancer_approved_at?: string | null;
  client_text?: string | null;
  client_approved_at?: string | null;
}

export interface AlignmentQuestion {
  id: string;
  code: string;
  question: string;
  version: number;
  options: AlignmentOption[];
  state: 'pending' | 'match' | 'conflict' | 'needs_review' | 'agreed_by_both';
  explanation: string;
  freelancer_answer: AlignmentAnswer | null;
  client_answer: AlignmentAnswer | null;
  resolution: AlignmentResolution | null;
}

export interface QuestionPackSection {
  key: 'frontend' | 'payments' | 'services' | 'auth' | 'operations' | 'general';
  label: string;
  count: number;
}

export interface QuestionPackGate {
  key: 'payments' | 'accounts' | 'integrations' | 'delivery' | 'mobile';
  label: string;
  description: string;
  count: number;
}

export interface QuestionPackItem {
  id: string;
  code: string;
  group: 'must_answer' | 'conflict' | 'can_confirm_later';
  category?: QuestionPackSection['key'];
  category_label?: string;
  gate_key?: QuestionPackGate['key'] | null;
  question: string;
  why_it_matters: string;
  options: AlignmentOption[];
  version: number;
  wave: number;
}

export interface QuestionPackResponse {
  questions: QuestionPackItem[];
  sections?: QuestionPackSection[];
  gates?: QuestionPackGate[];
  counts: {
    total: number;
    must_answer: number;
    conflict: number;
    can_confirm_later: number;
    waves: number;
  };
  wave_size: number;
}

export interface AlignmentSession {
  session_id: string;
  project_title: string;
  client_name: string;
  status: 'sealed' | 'revealed' | 'expired';
  expired: boolean;
  expires_at: string | null;
  created_at: string | null;
  freelancer_submitted: boolean;
  client_submitted: boolean;
  both_submitted: boolean;
  provenance_notice: string;
  match_disclaimer: string;
  share_path?: string | null;
  share_link_active?: boolean;
  counts: {
    pending: number;
    match: number;
    conflict: number;
    needs_review: number;
    agreed_by_both: number;
  };
  questions: AlignmentQuestion[];
}
