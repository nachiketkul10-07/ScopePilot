import type {
  AlignmentSession,
  AuditEvent,
  BriefData,
  DecisionsWorkspace,
  Finding,
  JobStatus,
  QuestionPackResponse,
  RequestSummary,
  ScopeChange,
  ScopeVersion,
  TokenResponse,
} from '../types/api';

const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string) || '/api/v1';
const TOKEN_KEY = 'scopepilot_token';

export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let resp: Response;
  try {
    resp = await fetch(`${BASE_URL}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiError(0, 'network_error', 'Unable to reach ScopePilot API server. Verify the backend is running.');
  }

  if (resp.status === 204) {
    return undefined as T;
  }

  let body: Record<string, unknown> | null = null;
  try {
    body = await resp.json();
  } catch {
    body = null;
  }

  if (!resp.ok) {
    const problem = (body?.error as Record<string, unknown> | undefined) ?? body;
    const code = typeof problem?.code === 'string' ? problem.code : 'api_error';
    const message = typeof problem?.message === 'string' ? problem.message : `Request failed (${resp.status})`;
    const details = (problem?.details as Record<string, unknown>) || {};
    throw new ApiError(resp.status, code, message, details);
  }

  return body as T;
}

export const api = {
  logout: () => request<void>('/auth/logout', { method: 'POST' }),
  login: (payload: { email: string; password: string }) =>
    request<TokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  emailSettings: () => request<{enabled:boolean; preview:boolean}>('/auth/email-settings'),
  emailCode: (email:string, purpose:'register'|'reset') =>
    request<void>('/auth/email-code', { method:'POST', body: JSON.stringify({email,purpose}) }),
  resetPassword: (email:string, code:string, password:string) =>
    request<void>('/auth/reset-password', { method:'POST', body: JSON.stringify({email,code,password}) }),
  register: (payload: { code?: string; name: string; email: string; password: string }) =>
    request<TokenResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  demoSession: () => request<TokenResponse>('/auth/demo', { method: 'POST' }),
  resetDemo: () => request<RequestSummary>('/demo/reset', { method: 'POST' }),
  health: () => request<{ status: string; database: string; llm_configured: boolean }>('/health'),

  listRequests: () => request<RequestSummary[]>('/requests'),
  getRequest: (id: string) => request<RequestSummary>(`/requests/${id}`),
  createRequest: (payload: { title?: string; client_name?: string; text: string; profile: string }) =>
    request<{ id: string; title: string; text_hash: string; profile: string; status: string }>('/requests', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteRequest: (id: string) => request<void>(`/requests/${id}`, { method: 'DELETE' }),
  analyseRequest: (id: string) => request<JobStatus>(`/requests/${id}/analyse?progressive=true`, { method: 'POST' }),
  decisionProgress: (id: string, jobId: string) =>
    request<{ status: string; stage: string; updated_at: string }>(`/projects/${id}/jobs/${jobId}`),
  retryQuestions: (id: string) =>
    request<{ status: string }>(`/requests/${id}/decisions/retry`, { method: 'POST' }),

  listFindings: (requestId: string) => request<Finding[]>(`/requests/${requestId}/findings`),
  addManualFinding: (
    requestId: string,
    payload: { type: string; status: string; statement: string; explanation?: string; quote?: string },
  ) =>
    request<Finding>(`/requests/${requestId}/findings`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  reviewFinding: (
    findingId: string,
    payload: {
      action: 'confirm' | 'edit' | 'dismiss' | 'reject' | 'reopen';
      row_version: number;
      statement?: string;
      explanation?: string;
      status?: string;
      type?: string;
    },
  ) =>
    request<Finding>(`/findings/${findingId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  getDecisions: (requestId: string) => request<DecisionsWorkspace>(`/requests/${requestId}/decisions`),
  suggestDecisionAnswer: (decisionId: string, draftAnswer: string) => request<{ answer: string }>(`/decisions/${decisionId}/suggest-answer`, {
    method: 'POST',
    body: JSON.stringify({ draft_answer: draftAnswer }),
  }),
  updateDecision: (
    decisionId: string,
    payload: { action: 'answer' | 'dismiss' | 'reopen'; answer?: string; row_version: number },
  ) =>
    request<DecisionsWorkspace>(`/decisions/${decisionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  getBrief: (requestId: string) => request<BriefData>(`/requests/${requestId}/brief`),
  approveBaseline: (
    requestId: string,
    payload: {
      title?: string;
      objective?: string;
      assumptions?: string[];
      scope_constraints?: string[];
      non_functional_requirements?: string[];
      acceptance_criteria?: {
        finding_id?: string | null;
        finding_code?: string | null;
        given_text: string;
        when_text: string;
        then_text: string;
        status?: string;
      }[];
      confirm: boolean;
    },
  ) =>
    request<ScopeVersion>(`/requests/${requestId}/baselines`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listVersions: (requestId: string) => request<ScopeVersion[]>(`/requests/${requestId}/versions`),

  listChanges: (requestId: string) => request<ScopeChange[]>(`/requests/${requestId}/changes`),
  compareFollowup: (baselineId: string, message: string) =>
    request<ScopeChange[]>(`/baselines/${baselineId}/compare`, {
      method: 'POST',
      body: JSON.stringify({ message }),
    }),
  reviewChange: (
    changeId: string,
    payload: {
      verdict: 'accepted' | 'rejected' | 'deferred' | 'proposed';
      rationale?: string;
      timeline_note?: string;
      budget_note?: string;
      row_version: number;
    },
  ) =>
    request<ScopeChange>(`/changes/${changeId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  applyChanges: (requestId: string, changeIds: string[], summary?: string) =>
    request<ScopeVersion>('/changes/apply', {
      method: 'POST',
      body: JSON.stringify({ request_id: requestId, change_ids: changeIds, summary }),
    }),

  listAudit: (requestId?: string) =>
    request<AuditEvent[]>(requestId ? `/audit?request_id=${encodeURIComponent(requestId)}` : '/audit'),

  getQuestionPack: (requestId: string) =>
    request<QuestionPackResponse>(`/requests/${requestId}/alignment/question-pack`),
  getAlignment: (requestId: string) =>
    request<{ session: AlignmentSession | null }>(`/requests/${requestId}/alignment`),
  createAlignment: (requestId: string, expiresInHours = 72, questionIds?: string[]) =>
    request<{ session: AlignmentSession }>(`/requests/${requestId}/alignment`, {
      method: 'POST',
      body: JSON.stringify({
        expires_in_hours: expiresInHours,
        ...(questionIds && questionIds.length > 0 ? { question_ids: questionIds.slice(0, 3) } : {}),
      }),
    }),
  submitFreelancerAlignment: (
    requestId: string,
    answers: { question_id: string; choice_key: string; free_text?: string }[],
  ) =>
    request<{ session: AlignmentSession }>(`/requests/${requestId}/alignment/freelancer-answers`, {
      method: 'POST',
      body: JSON.stringify({ answers }),
    }),
  resolveAlignmentMismatch: (requestId: string, questionId: string, resolutionText: string) =>
    request<{ session: AlignmentSession }>(`/requests/${requestId}/alignment/resolve`, {
      method: 'POST',
      body: JSON.stringify({ question_id: questionId, resolution_text: resolutionText }),
    }),

  clientGetAlignment: (token: string) =>
    request<{ session: AlignmentSession }>(`/align/${encodeURIComponent(token)}`),
  clientSubmitAlignment: (
    token: string,
    answers: { question_id: string; choice_key: string; free_text?: string }[],
  ) =>
    request<{ session: AlignmentSession }>(`/align/${encodeURIComponent(token)}/answers`, {
      method: 'POST',
      body: JSON.stringify({ answers }),
    }),
  clientApproveResolution: (token: string, questionId: string, resolutionText: string) =>
    request<{ session: AlignmentSession }>(`/align/${encodeURIComponent(token)}/approve`, {
      method: 'POST',
      body: JSON.stringify({ question_id: questionId, resolution_text: resolutionText }),
    }),
};
