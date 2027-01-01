import { useCallback, useEffect, useState, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  FileCheck2,
  Loader2,
  Plus,
  Printer,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import { api } from '../lib/api';
import type { AcceptanceCriterion, BriefData } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';
import { SkeletonList } from '../components/Skeleton';
import { useWorkspace } from '../context/WorkspaceContext';
import {
  getDeliverableEstimate,
  loadEstimateConfig,
  saveEstimateConfig,
  summarizeDeliverables,
  type DeliverableEstimate,
  type ProjectEstimateConfig,
} from '../features/estimates/estimator';
import { EstimateBar } from '../features/estimates/EstimateBar';
import { DeliverableEstimateControl } from '../features/estimates/DeliverableEstimateControl';

function computeCriterionStatus(ac: AcceptanceCriterion): 'confirmed' | 'to_be_confirmed' {
  const fields = [ac.given_text, ac.when_text, ac.then_text].map((s) => (s || '').trim().toLowerCase());
  if (fields.some((f) => !f || f.includes('to be confirmed'))) {
    return 'to_be_confirmed';
  }
  return 'confirmed';
}

export function ProjectBriefPage() {
  const { activeRequest, refreshWorkspace, pushToast } = useWorkspace();
  const [brief, setBrief] = useState<BriefData | null>(null);
  const [preview, setPreview] = useState(false);
  const [objective, setObjective] = useState('');
  const [constraintsText, setConstraintsText] = useState('');
  const [assumptionsText, setAssumptionsText] = useState('');
  const [criteria, setCriteria] = useState<AcceptanceCriterion[]>([]);
  const [title, setTitle] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [approving, setApproving] = useState(false);
  const [copiedMd, setCopiedMd] = useState(false);
  const [showDeferred, setShowDeferred] = useState(false);
  const [estimateConfig, setEstimateConfig] = useState<ProjectEstimateConfig>(() =>
    activeRequest ? loadEstimateConfig(activeRequest.id) : loadEstimateConfig('default'),
  );

  useEffect(() => {
    if (!activeRequest) return;
    setEstimateConfig(loadEstimateConfig(activeRequest.id));
    const sync = (e: Event) => {
      const detail = (e as CustomEvent<{ requestId?: string }>).detail;
      if (!detail || detail.requestId === activeRequest.id) {
        setEstimateConfig(loadEstimateConfig(activeRequest.id));
      }
    };
    window.addEventListener('scopepilot:estimates-updated', sync);
    return () => window.removeEventListener('scopepilot:estimates-updated', sync);
  }, [activeRequest?.id]);

  const updateEstimateConfig = (next: ProjectEstimateConfig) => {
    setEstimateConfig(next);
    if (activeRequest) saveEstimateConfig(activeRequest.id, next);
  };

  const updateDeliverableEstimate = (key: string, next: DeliverableEstimate) => {
    updateEstimateConfig({
      ...estimateConfig,
      deliverables: { ...estimateConfig.deliverables, [key]: next },
    });
  };

  const loadId = useRef(0);
  const loadBrief = useCallback(async () => {
    if (!activeRequest) return;
    const sequence = ++loadId.current;
    setLoading(true);
    setError(null);
    try {
      const data = await api.getBrief(activeRequest.id);
      if (loadId.current !== sequence) return;
      setBrief(data);
      setObjective(data.objective ?? '');
      setConstraintsText((data.scope_constraints ?? []).join('\n'));
      setAssumptionsText((data.assumptions ?? []).join('\n'));
      setCriteria(
        (data.acceptance_criteria ?? []).map((ac) => ({
          ...ac,
          status: computeCriterionStatus(ac),
        })),
      );
      setTitle(`Scope Baseline v${(data.latest_version_number || 0) + 1}`);
    } catch (err) {
      if (loadId.current === sequence) setError(err instanceof Error ? err.message : 'Failed to load brief.');
    } finally {
      if (loadId.current === sequence) setLoading(false);
    }
  }, [activeRequest?.id, activeRequest?.latest_version_number]);

  useEffect(() => {
    setBrief(null);
    setPreview(false);
    setConfirmOpen(false);
    void loadBrief();
    return () => {loadId.current++;};
  }, [loadBrief]);

  const updateCriterion = (idx: number, field: 'given_text' | 'when_text' | 'then_text', value: string) => {
    setCriteria((prev) =>
      prev.map((item, i) => {
        if (i !== idx) return item;
        const next = { ...item, [field]: value };
        next.status = computeCriterionStatus(next);
        return next;
      }),
    );
  };

  const addCriterion = () => {
    setCriteria((prev) => [
      ...prev,
      {
        finding_id: null,
        finding_code: null,
        given_text: '',
        when_text: '',
        then_text: 'To be confirmed',
        status: 'to_be_confirmed',
      },
    ]);
  };

  const removeCriterion = (idx: number) => {
    setCriteria((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleApprove = async () => {
    if (!activeRequest) return;
    setApproving(true);
    try {
      const ver = await api.approveBaseline(activeRequest.id, {
        title: title.trim() || undefined,
        objective: objective.trim(),
        scope_constraints: constraintsText.split('\n').map((s) => s.trim()).filter(Boolean),
        assumptions: assumptionsText
          .split('\n')
          .map((s) => s.trim())
          .filter(Boolean),
        acceptance_criteria: criteria.map((ac) => ({
          finding_id: ac.finding_id ?? null,
          finding_code: ac.finding_code ?? null,
          decision_id: ac.decision_id ?? null,
          decision_code: ac.decision_code ?? null,
          given_text: ac.given_text.trim() || 'To be confirmed',
          when_text: ac.when_text.trim() || 'To be confirmed',
          then_text: ac.then_text.trim() || 'To be confirmed',
          status: computeCriterionStatus(ac),
        })),
        confirm: true,
      });
      setConfirmOpen(false);
      await refreshWorkspace(activeRequest.id);
      pushToast('success', `Approved immutable Baseline v${ver.number}!`);
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Approval failed.');
    } finally {
      setApproving(false);
    }
  };

  const buildMarkdown = () => {
    if (!brief) return '';
    const lines: string[] = [
      `# ${brief.project_title}`,
      `**Client:** ${brief.client_name}`,
      `**Baseline:** ${brief.latest_version_number ? `v${brief.latest_version_number}.0 (Approved)` : 'Draft'}`,
      '',
      '## Project Objective',
      objective || brief.objective,
      '',
      '## Confirmed Requirements',
      ...(brief.confirmed_requirements.length
        ? brief.confirmed_requirements.map(
            (r) => `- **${r.code}:** ${r.raw_statement}${r.quote ? ` *(Source: "${r.quote}")*` : ''}`,
          )
        : ['- None confirmed yet.']),
      '',
      '## Functional Requirements',
      ...brief.functional_requirements.map((r) => `- **${r.code}:** ${r.statement}`),
      '',
      '## Constraints & Non-Functional Requirements',
      ...constraintsText.split('\n').map((s) => s.trim()).filter(Boolean).map((c) => `- ${c}`),
      '',
      '## Assumptions',
      ...assumptionsText
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean)
        .map((a) => `- ${a}`),
      '',
      '## Decisions',
      ...brief.decisions.map((d) => `- **${d.code}:** ${d.question} — **${d.answer_label}**`),
      '',
      '## Deliverables',
      ...brief.deliverables.map((dl) => `- **${dl.name}** — ${dl.readiness.replace('_', ' ')}`),
      '',
      `## Initial Client Clarification (Top ${brief.client_question_cap || 3})`,
      ...(brief.unresolved_questions.length
        ? brief.unresolved_questions.map((q) => `- **${q.code}:** ${q.question} *(To be confirmed)*`)
        : ['- None remaining.']),
      '',
      '## Acceptance Criteria',
      ...criteria.map(
        (ac, i) =>
          `- **${ac.finding_code || ac.decision_code || `AC-${i + 1}`} [${ac.status === 'confirmed' ? 'Ready for review' : 'To be confirmed'}]:** Given ${ac.given_text || 'To be confirmed'}, when ${ac.when_text || 'To be confirmed'}, then ${ac.then_text || 'To be confirmed'}.`,
      ),
    ];
    return lines.join('\n');
  };

  const handleCopyMarkdown = async () => {
    try {
      await navigator.clipboard.writeText(buildMarkdown());
      setCopiedMd(true);
      pushToast('success', 'Project brief copied as Markdown!');
      window.setTimeout(() => setCopiedMd(false), 2000);
    } catch {
      pushToast('error', 'Could not access clipboard. Try Print / PDF instead.');
    }
  };

  const handlePrint = () => {
    window.print();
  };

  if (!activeRequest) {
    return <div className="p-10 text-center text-sm text-ink-muted">Select a project to view its brief.</div>;
  }

  const answers = brief?.decisions.filter(d => d.review_state === 'answered' && d.answer_label) ?? [];
  const deferredQuestions = brief?.deferred_open_questions || [];
  const questionCap = brief?.client_question_cap || 3;

  return (
    <div className="flex flex-col gap-6">
      <div className={preview ? 'no-print flex flex-wrap items-center justify-between gap-3' : 'flex flex-wrap items-center justify-between gap-3'}>
        <div>
          <div className="flex items-center gap-2 mb-1">
            <h1 className="text-2xl font-bold text-navy tracking-tight">Project Brief</h1>
            {brief?.latest_version_number && (
              <StatusBadge variant="approved" labelOverride={`Approved v${brief.latest_version_number}`} />
            )}
          </div>
          <p className="text-sm text-ink-muted">
            {preview ? 'Preview of the current draft. Your edits are still available.' : 'Edit the draft and check the open questions before you approve it.'}
          </p>
        </div>

        <div className="no-print flex flex-wrap items-center gap-2">
          <button type="button" disabled={loading || !brief} onClick={() => setPreview(!preview)}
            className="h-9 px-4 rounded-lg border border-teal-border bg-teal-tint text-teal-dark text-xs font-semibold">
            {preview ? 'Back to editing' : 'Client preview'}
          </button>
          <button
            type="button"
            onClick={handleCopyMarkdown}
            disabled={loading || !brief}
            className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border border-line bg-surface text-navy text-xs font-semibold hover:bg-canvas disabled:opacity-60"
          >
            {copiedMd ? <Check className="w-3.5 h-3.5 text-confirmed" /> : <Copy className="w-3.5 h-3.5" />}
            <span>{copiedMd ? 'Copied!' : 'Copy Markdown'}</span>
          </button>
          <button
            type="button"
            onClick={handlePrint}
            disabled={loading || !brief}
            className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border border-line bg-surface text-navy text-xs font-semibold hover:bg-canvas disabled:opacity-60"
          >
            <Printer className="w-3.5 h-3.5" />
            <span>Print / PDF</span>
          </button>
          {brief?.latest_version_number && (
            <Link
              to="/app/compare"
              className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-line bg-surface text-navy text-xs font-semibold hover:bg-canvas"
            >
              <span>Compare Follow-up</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          )}
          <button
            type="button"
            onClick={() => setConfirmOpen(true)}
            disabled={loading || !brief}
            className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold shadow-sm disabled:opacity-60"
          >
            <FileCheck2 className="w-4 h-4" />
            <span>{brief?.latest_version_number ? `Approve v${brief.latest_version_number + 1}` : 'Approve Baseline v1'}</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-missing-border bg-missing-bg p-4 text-xs text-missing-text">{error}</div>
      )}

      {error && !brief ? <button type="button" className="sp-tab self-start" onClick={() => loadBrief()}>Retry loading brief</button> :
      loading || !brief ? (
        <div role="status" className="space-y-4"><p className="text-sm text-ink-muted">Preparing your draft from reviewed requirements and saved answers…</p><SkeletonList rows={4} /></div>
      ) : preview ? (
        <article className="sp-paper bg-surface border border-line shadow-card rounded-2xl text-sm text-navy leading-relaxed">
          <div className="flex justify-between text-xs font-semibold text-teal-dark uppercase tracking-wider"><span>ScopePilot · Project brief</span><span>Draft for review</span></div>
          <h2 className="text-3xl font-bold tracking-tight mt-6">{brief.project_title}</h2>
          <p className="text-ink-muted mt-2">Prepared for {brief.client_name}</p>
          <h3>Objective</h3><p>{objective.trim() || 'To be confirmed'}</p>
          <h3>Confirmed requirements</h3>
          {!brief.confirmed_requirements.length && <p>None confirmed yet.</p>}
          {brief.confirmed_requirements.map(r => <p key={r.code}><strong>{r.code}</strong> · {r.raw_statement}</p>)}
          {!!answers.length && <><h3>Current answers</h3>
            {answers.map(d => <p key={d.code}><strong>{d.question}</strong><br/>{d.answer_label || 'To be confirmed'}</p>)}</>}
          {!!brief.deliverables.length && <><h3>Work items</h3>
            {brief.deliverables.map((d,i) => <p key={i}>{d.name} · {d.readiness === 'safe' ? 'Ready for now' : d.readiness === 'on_hold' ? 'On hold' : 'Needs review'}</p>)}</>}
          <h3>Constraints</h3><p>{constraintsText.trim() || 'None recorded'}</p>
          <h3>Assumptions to check</h3><p>{assumptionsText.trim() || 'None recorded'}</p>
          {!!criteria.length && <><h3>How we’ll check the result</h3>
          {criteria.map((ac,i) => <p key={i}><strong>Given</strong> {ac.given_text.trim() || 'To be confirmed'}<br/>
            <strong>When</strong> {ac.when_text.trim() || 'To be confirmed'}<br/><strong>Then</strong> {ac.then_text.trim() || 'To be confirmed'}</p>)}</>}
          {!!brief.contradictions?.length && <p className="text-missing-text">{brief.contradictions.length} conflict(s) require review before approval.</p>}
          {!!brief.unresolved_questions.length && <><h3>Questions for you</h3>
            {brief.unresolved_questions.map((q,i) => <p key={q.code}>{i+1}. {q.question}</p>)}</>}
          {!!deferredQuestions.length && <p>{deferredQuestions.length} other open items will need a later review.</p>}
        </article>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Main editable brief sheet */}
          <div className="lg:col-span-8 bg-surface border border-line rounded-2xl p-6 shadow-card flex flex-col gap-6">
            {(brief.contradictions ?? []).length > 0 && (
              <div className="rounded-xl border border-missing-border bg-missing-bg/70 p-4 flex flex-col gap-2.5">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-missing-text">
                    <AlertTriangle className="w-4 h-4 shrink-0" />
                    <span>Conflicts Requiring Resolution ({brief.contradictions!.length})</span>
                  </div>
                  <Link
                    to="/app/evidence"
                    className="text-[11px] font-semibold text-missing-text underline hover:opacity-80"
                  >
                    Review in Evidence
                  </Link>
                </div>
                <div className="flex flex-col gap-2">
                  {brief.contradictions!.map((cf) => (
                    <div key={cf.id} className="rounded-lg bg-surface border border-missing-border p-3 text-xs">
                      <div className="flex items-center gap-2 mb-1">
                        <Link
                          to={`/app/evidence?highlight=${encodeURIComponent(cf.code)}`}
                          className="font-mono text-[10px] font-semibold text-missing-text underline decoration-dotted"
                        >
                          {cf.code}
                        </Link>
                        <span className="font-semibold text-navy">{cf.statement}</span>
                      </div>
                      <p className="text-[11px] text-ink-muted">{cf.note}</p>
                      {cf.passages.length >= 2 && (
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 mt-2">
                          <div className="rounded bg-canvas border border-line px-2 py-1 font-serif italic text-[11px] text-navy">
                            “{cf.passages[0]}”
                          </div>
                          <div className="rounded bg-canvas border border-line px-2 py-1 font-serif italic text-[11px] text-navy">
                            “{cf.passages[1]}”
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                <label htmlFor="brief-objective" className="block text-xs font-semibold uppercase tracking-wider text-teal-dark">
                  Project Objective
                </label>
                {(brief.contradictions ?? []).length > 0 && (
                  <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-unclear-text bg-unclear-bg border border-unclear-border px-2 py-0.5 rounded-full">
                    <AlertTriangle className="w-3 h-3" />
                    Contains conflicting requests — resolve before locking baseline
                  </span>
                )}
              </div>
              <textarea
                id="brief-objective"
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                rows={2}
                className="print:hidden w-full p-3 rounded-xl border border-line bg-canvas text-sm text-navy font-medium focus:bg-white focus:border-teal"
              />
              <div className="hidden print:block w-full p-3 rounded-xl border border-line bg-canvas text-sm text-navy font-medium leading-relaxed whitespace-pre-wrap break-words">
                {objective || 'No objective provided.'}
              </div>
            </div>

            {/* Confirmed Requirements */}
            <div>
              <h2 className="text-xs font-semibold uppercase tracking-wider text-teal-dark mb-2.5">
                Confirmed Requirements ({brief.confirmed_requirements.length})
              </h2>
              <div className="flex flex-col gap-2">
                {brief.confirmed_requirements.map((item) => (
                  <div key={item.id} className="p-3 rounded-xl bg-confirmed-bg/40 border border-confirmed-border flex items-start justify-between gap-3">
                    <div>
                      <div className="text-sm font-semibold text-navy">
                        <Link
                          to={`/app/evidence?highlight=${encodeURIComponent(item.code)}`}
                          className="font-mono text-xs text-confirmed-text underline decoration-dotted hover:text-teal mr-2"
                          title={`Trace ${item.code} → source span & review history`}
                        >
                          {item.code}
                        </Link>
                        {item.raw_statement}
                      </div>
                      {item.quote && (
                        <div className="text-xs font-serif italic text-ink-muted mt-0.5">
                          Source:{' '}
                          <Link
                            to={`/app/evidence?highlight=${encodeURIComponent(item.code)}`}
                            className="hover:text-teal underline decoration-dotted"
                          >
                            “{item.quote}”
                          </Link>
                        </div>
                      )}
                    </div>
                    <StatusBadge variant="confirmed" />
                  </div>
                ))}
                {brief.confirmed_requirements.length === 0 && (
                  <div className="text-xs text-ink-muted">No confirmed requirements yet. Review findings first.</div>
                )}
              </div>
            </div>

            {/* Functional & Constraints */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <h2 className="text-xs font-semibold uppercase tracking-wider text-navy mb-2">Functional Requirements</h2>
                <ul className="space-y-1.5 text-xs text-ink">
                  {brief.functional_requirements.map((r) => {
                    const isConfirmed = r.status === 'confirmed' && r.review_state === 'confirmed';
                    return (
                      <li key={r.id} className="p-2.5 rounded-lg bg-canvas border border-line flex flex-col gap-1">
                        <div className="flex items-center justify-between gap-2">
                          <Link
                            to={`/app/evidence?highlight=${encodeURIComponent(r.code)}`}
                            className="font-mono text-[10px] font-semibold text-teal hover:underline"
                          >
                            {r.code}
                          </Link>
                          <StatusBadge variant={isConfirmed ? 'confirmed' : 'to_be_confirmed'} />
                        </div>
                        <span>{r.statement}</span>
                      </li>
                    );
                  })}
                  {brief.functional_requirements.length === 0 && (
                    <li className="p-2.5 rounded-lg bg-canvas border border-dashed border-line text-ink-muted">
                      No functional requirements extracted yet — review source findings first.
                    </li>
                  )}
                </ul>
              </div>
              <div>
                <label htmlFor="brief-constraints" className="block text-xs font-semibold uppercase tracking-wider text-navy mb-2">Constraints &amp; Non-Functional (one per line)</label>
                <textarea
                  id="brief-constraints"
                  value={constraintsText}
                  onChange={(e) => setConstraintsText(e.target.value)}
                  rows={5}
                  placeholder="No constraints identified yet"
                  className="print:hidden w-full p-3 rounded-xl border border-line bg-canvas text-xs leading-relaxed text-navy focus:bg-white focus:border-teal"
                />
                <div className="hidden print:block w-full p-3 rounded-xl border border-line bg-canvas text-xs leading-relaxed text-navy whitespace-pre-wrap break-words">
                  {constraintsText.trim() ? constraintsText : 'No constraints identified yet'}
                </div>
                {brief.constraints.length > 0 && <p className="text-[11px] text-ink-muted mt-2">Supporting evidence</p>}
                <ul className="space-y-1.5 text-xs text-ink mt-1">
                  {brief.constraints.map((c) => (
                    <li key={c.id} className="p-2.5 rounded-lg bg-canvas border border-line">
                      <Link
                        to={`/app/evidence?highlight=${encodeURIComponent(c.code)}`}
                        className="font-mono text-[10px] font-semibold text-unclear-text hover:underline mr-1.5"
                      >
                        {c.code}
                      </Link>
                      <span>{c.statement}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            {/* Editable Assumptions */}
            <div>
              <label htmlFor="brief-assumptions" className="block text-xs font-semibold uppercase tracking-wider text-navy mb-1.5">
                Assumptions (one per line)
              </label>
              <textarea
                id="brief-assumptions"
                value={assumptionsText}
                onChange={(e) => setAssumptionsText(e.target.value)}
                rows={3}
                className="print:hidden w-full p-3 rounded-xl border border-line bg-canvas text-xs leading-relaxed text-navy focus:bg-white focus:border-teal"
              />
              <div className="hidden print:block w-full p-3 rounded-xl border border-line bg-canvas text-xs leading-relaxed text-navy whitespace-pre-wrap break-words">
                {assumptionsText.trim() ? assumptionsText : 'No assumptions recorded.'}
              </div>
            </div>

            {/* Editable Acceptance Criteria (Given-When-Then) */}
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
                <div>
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-navy">
                    Acceptance Criteria (Editable Given–When–Then)
                  </h2>
                  <p className="text-[11px] text-ink-muted mt-0.5">
                    Drafted from confirmed requirements and saved answers. Review or edit each test before approving the brief. Incomplete fields stay flagged.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={addCriterion}
                  className="no-print inline-flex items-center gap-1 h-7 px-2.5 rounded-lg border border-line bg-canvas text-navy text-[11px] font-semibold hover:border-teal hover:bg-teal-tint/40"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add Criterion</span>
                </button>
              </div>
              <div className="flex flex-col gap-3">
                {criteria.map((ac, idx) => {
                  const status = computeCriterionStatus(ac);
                  return (
                    <div
                      key={`${ac.finding_code || 'custom'}-${idx}`}
                      className={`print:break-inside-avoid p-3.5 rounded-xl border text-xs flex flex-col gap-2 ${
                        status === 'confirmed'
                          ? 'bg-canvas border-line'
                          : 'bg-unclear-bg/35 border-unclear-border'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          {ac.finding_code ? (
                            <Link
                              to={`/app/evidence?highlight=${encodeURIComponent(ac.finding_code)}`}
                              className="font-mono text-[10px] font-semibold text-teal hover:underline"
                              title={`Inspect ${ac.finding_code} source passage`}
                            >
                              {ac.finding_code}
                            </Link>
                          ) : ac.decision_code ? (
                            <Link to={`/app/decisions?question=${encodeURIComponent(ac.decision_id || '')}`} className="font-mono text-[10px] font-semibold text-teal hover:underline" title={`Review answer ${ac.decision_code}`}>
                              {ac.decision_code}
                            </Link>
                          ) : (
                            <span className="font-mono text-[10px] font-semibold text-teal-dark">
                              AC-{idx + 1}
                            </span>
                          )}
                          <StatusBadge variant={status} labelOverride={status === 'confirmed' ? 'Ready for review' : undefined} />
                        </div>
                        <button
                          type="button"
                          onClick={() => removeCriterion(idx)}
                          className="no-print text-ink-muted hover:text-missing-text transition-colors p-1 rounded"
                          title="Remove criterion"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>

                      <div className="grid grid-cols-1 gap-1.5">
                        <label className="flex items-start gap-2">
                          <span className="w-12 pt-1.5 font-semibold text-navy shrink-0">Given</span>
                          <input
                            type="text"
                            value={ac.given_text}
                            onChange={(e) => updateCriterion(idx, 'given_text', e.target.value)}
                            placeholder="Precondition (or To be confirmed)"
                            className="print:hidden flex-1 h-8 px-2.5 rounded-lg border border-line bg-surface text-xs text-navy focus:border-teal"
                          />
                          <div className="hidden print:block flex-1 px-2.5 py-1.5 rounded-lg border border-line bg-surface text-xs text-navy leading-relaxed whitespace-pre-wrap break-words">
                            {ac.given_text || 'To be confirmed'}
                          </div>
                        </label>
                        <label className="flex items-start gap-2">
                          <span className="w-12 pt-1.5 font-semibold text-navy shrink-0">When</span>
                          <input
                            type="text"
                            value={ac.when_text}
                            onChange={(e) => updateCriterion(idx, 'when_text', e.target.value)}
                            placeholder="User or system action"
                            className="print:hidden flex-1 h-8 px-2.5 rounded-lg border border-line bg-surface text-xs text-navy focus:border-teal"
                          />
                          <div className="hidden print:block flex-1 px-2.5 py-1.5 rounded-lg border border-line bg-surface text-xs text-navy leading-relaxed whitespace-pre-wrap break-words">
                            {ac.when_text || 'To be confirmed'}
                          </div>
                        </label>
                        <label className="flex items-start gap-2">
                          <span className="w-12 pt-1.5 font-semibold text-navy shrink-0">Then</span>
                          <input
                            type="text"
                            value={ac.then_text}
                            onChange={(e) => updateCriterion(idx, 'then_text', e.target.value)}
                            placeholder="Expected outcome (or To be confirmed)"
                            className="print:hidden flex-1 h-8 px-2.5 rounded-lg border border-line bg-surface text-xs text-navy focus:border-teal"
                          />
                          <div className="hidden print:block flex-1 px-2.5 py-1.5 rounded-lg border border-line bg-surface text-xs text-navy leading-relaxed whitespace-pre-wrap break-words">
                            {ac.then_text || 'To be confirmed'}
                          </div>
                        </label>
                      </div>
                    </div>
                  );
                })}
                {criteria.length === 0 && (
                  <div className="text-xs text-ink-muted p-4 rounded-xl border border-dashed border-line text-center">
                    No acceptance criteria yet. Add one manually or confirm findings first.
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Right sidebar summary */}
          <div className="lg:col-span-4 flex flex-col gap-4">
            <div className="bg-surface border border-line rounded-2xl p-5 shadow-card">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-navy mb-3">Decisions</h2>
              <div className="flex flex-col gap-2.5">
                {brief.decisions.map((d) => (
                  <Link
                    key={d.id}
                    to={`/app/decisions?question=${encodeURIComponent(d.id)}`}
                    className="block p-3 rounded-xl bg-canvas border border-line hover:border-teal transition-colors text-xs"
                  >
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-mono text-[10px] font-semibold text-teal-dark">{d.code}</span>
                      <StatusBadge variant={d.review_state} />
                    </div>
                    <div className="font-semibold text-navy">{d.question}</div>
                    <div className="text-ink-muted mt-1">Choice: <strong className="text-navy">{d.answer_label}</strong></div>
                  </Link>
                ))}
              </div>
            </div>

            <div className="bg-surface border border-line rounded-2xl p-5 shadow-card">
              <div className="flex items-start justify-between gap-2 mb-2">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-unclear-text flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                  <span>Client Clarification ({brief.unresolved_questions.length}/{questionCap} max)</span>
                </h2>
              </div>
              <p className="text-[11px] text-ink-muted mb-3">
                Showing up to {questionCap} remaining items. Open a question to record the answer or an evidence item to review it.
                {brief.open_item_count > questionCap && ` (${brief.open_item_count} total open items.)`}
              </p>
              <div className="flex flex-col gap-2">
                {brief.unresolved_questions.map((q) => (
                  <Link
                    key={`${q.code}-${q.id}`}
                    to={
                      q.kind === 'decision'
                        ? `/app/decisions?question=${encodeURIComponent(q.id)}`
                        : `/app/evidence?highlight=${encodeURIComponent(q.code)}`
                    }
                    className="block p-2.5 rounded-lg bg-unclear-bg/60 border border-unclear-border hover:border-unclear text-xs transition-colors"
                  >
                    <div className="flex items-center justify-between gap-2 mb-0.5">
                      <span className="font-mono text-[10px] font-semibold text-navy">{q.code}</span>
                      <span className="text-[10px] text-unclear-text font-medium">{q.status}</span>
                    </div>
                    <div className="font-semibold text-navy">{q.question}</div>
                  </Link>
                ))}
                {brief.unresolved_questions.length === 0 && (
                  <div className="text-xs text-confirmed-text flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4" />
                    <span>All items resolved!</span>
                  </div>
                )}
              </div>

              {deferredQuestions.length > 0 && (
                <div className="mt-3 pt-2.5 border-t border-line">
                  <button
                    type="button"
                    onClick={() => setShowDeferred((v) => !v)}
                    className="w-full flex items-center justify-between text-[11px] font-semibold text-ink-muted hover:text-navy"
                  >
                    <span>Inspect {deferredQuestions.length} remaining open item(s)</span>
                    {showDeferred ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                  {showDeferred && (
                    <div className="mt-2 flex flex-col gap-1.5">
                      {deferredQuestions.map((q) => (
                        <Link
                          key={`def-${q.code}-${q.id}`}
                          to={
                            q.kind === 'decision'
                              ? `/app/decisions?question=${encodeURIComponent(q.id)}`
                              : `/app/evidence?highlight=${encodeURIComponent(q.code)}`
                          }
                          className="block p-2 rounded-lg bg-canvas border border-line hover:border-teal text-[11px]"
                        >
                          <span className="font-mono text-[10px] font-semibold text-teal-dark mr-1.5">{q.code}</span>
                          <span className="text-navy">{q.question}</span>
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="bg-surface border border-line rounded-2xl p-5 shadow-card flex flex-col gap-3">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-navy">Deliverables &amp; Estimate</h2>
              {(() => {
                const summary = summarizeDeliverables(brief.deliverables, estimateConfig);
                return (
                  <EstimateBar
                    totalHours={summary.totalHours}
                    totalDays={summary.totalDays}
                    totalCost={summary.totalCost}
                    config={estimateConfig}
                    onChangeConfig={updateEstimateConfig}
                    compact
                  />
                );
              })()}
              <div className="flex flex-col gap-2">
                {brief.deliverables.map((dl) => (
                  <div key={dl.id} className="text-xs py-2 border-b border-line last:border-0">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-navy">{dl.name}</span>
                      <StatusBadge variant={dl.readiness} />
                    </div>
                    <DeliverableEstimateControl
                      estimate={getDeliverableEstimate(estimateConfig, dl.code || dl.id, dl.name)}
                      hourlyRate={estimateConfig.hourlyRate}
                      currency={estimateConfig.currency}
                      onChange={(next) => updateDeliverableEstimate(dl.code || dl.id, next)}
                    />
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Explicit Approval Dialog */}
      {confirmOpen && brief && (
        <div className="fixed inset-0 z-50 bg-navy/50 flex items-center justify-center p-4">
          <div className="bg-surface border border-line rounded-2xl max-w-md w-full p-6 shadow-elevated flex flex-col gap-4">
            <div className="flex items-center gap-2.5">
              <span className="w-9 h-9 rounded-lg bg-teal-tint text-teal-dark flex items-center justify-center">
                <ShieldCheck className="w-5 h-5" />
              </span>
              <div>
                <h3 className="text-base font-bold text-navy">Confirm Scope Approval</h3>
                <p className="text-xs text-ink-muted">Creates an immutable versioned baseline.</p>
              </div>
            </div>

            <div>
              <label htmlFor="baseline-title" className="block text-xs font-semibold text-navy mb-1">
                Baseline Label
              </label>
              <input
                id="baseline-title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full h-9 px-3 rounded-lg border border-line bg-canvas text-sm text-navy"
              />
            </div>

            {brief.open_item_count > 0 && (
              <div className="rounded-xl bg-unclear-bg border border-unclear-border p-3 text-xs text-unclear-text">
                <strong>{brief.open_item_count} item(s) remain unresolved.</strong> They will be explicitly preserved as <em>“To be confirmed”</em> in this baseline snapshot.
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setConfirmOpen(false)}
                className="h-9 px-4 rounded-lg border border-line text-xs font-semibold text-navy"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={approving}
                onClick={handleApprove}
                className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold"
              >
                {approving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>Approve &amp; Lock Baseline</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
