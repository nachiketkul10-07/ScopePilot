import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  AlertTriangle,
  ArrowRight,
  CalendarRange,
  CheckCircle2,
  CircleSlash,
  GitBranch,
  MessageSquareText,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { api, ApiError, getStoredToken } from '../lib/api';
import type { Decision, DecisionsWorkspace } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';
import { DependencyFlowGraph } from '../components/DependencyFlowGraph';
import { SkeletonList } from '../components/Skeleton';
import { useWorkspace } from '../context/WorkspaceContext';
import {
  formatMoney,
  getDeliverableEstimate,
  loadEstimateConfig,
  saveEstimateConfig,
  summarizeDeliverables,
  type DeliverableEstimate,
  type ProjectEstimateConfig,
} from '../features/estimates/estimator';
import { EstimateBar } from '../features/estimates/EstimateBar';
import { DeliverableEstimateControl } from '../features/estimates/DeliverableEstimateControl';
import { ClientReplyModal } from '../features/replyComposer/ClientReplyModal';
import { SprintRoadmapView } from '../features/roadmap/SprintRoadmapView';

function focusWorkspaceItem(section: HTMLElement, control = section) {
  control.focus({ preventScroll: true });
  section.scrollIntoView({
    behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
    block: 'start',
    inline: 'nearest',
  });
}

function jumpToQuestion(id: string) {
  const question = document.getElementById(`priority-decision-${id}`);
  if (question) focusWorkspaceItem(question);
}

export function DecisionWorkspacePage() {
  const { activeRequest, activeRequestId, loading: workspaceLoading, refreshProject, pushToast } = useWorkspace();
  const requestId = activeRequest?.id ?? (workspaceLoading && getStoredToken() ? activeRequestId : null);
  const loadSequence = useRef(0);
  const [searchParams] = useSearchParams();
  const requestedQuestion = searchParams.get('question');
  const [ws, setWs] = useState<DecisionsWorkspace | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [detailAnswers, setDetailAnswers] = useState<Record<string, string>>({});
  const [suggestingId, setSuggestingId] = useState<string | null>(null);
  const [aiDrafts, setAiDrafts] = useState<Record<string, boolean>>({});
  const [showExamples, setShowExamples] = useState<Record<string, boolean>>({});
  const [panel, setPanel] = useState(searchParams.get('view') === 'work' ? 'work' : 'questions');
  const [filter, setFilter] = useState('all');
  const [topic, setTopic] = useState('All topics');
  const [target, setTarget] = useState('');
  function showQuestion(id:string) {
    setPanel('questions'); setFilter('all'); setTopic('All topics'); setTarget(id);
  }
  useEffect(() => {
    if (target && !loading && ws) {
      jumpToQuestion(target);
      setTarget('');
    }
  }, [target,loading,ws]);
  useEffect(() => {
    setFilter(searchParams.get('view') === 'open' ? 'open' : 'all'); setTopic('All topics');
    setPanel(searchParams.get('view') === 'work' ? 'work' : 'questions');
  }, [requestId, searchParams]);
  const [visualTab, setVisualTab] = useState<'graph' | 'roadmap'>('graph');
  const [replyOpen, setReplyOpen] = useState(false);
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

  const loadWorkspace = useCallback(async () => {
    if (!requestId) return;
    const sequence = ++loadSequence.current;
    setLoading(true);
    setError(null);
    try {
      const data = await api.getDecisions(requestId);
      if (loadSequence.current === sequence) setWs(data);
    } catch (err) {
      if (loadSequence.current === sequence) setError(err instanceof Error ? err.message : 'Could not load the project questions.');
    } finally {
      if (loadSequence.current === sequence) setLoading(false);
    }
  }, [requestId]);

  useEffect(() => {
    setWs(null);
    void loadWorkspace();
    return () => { loadSequence.current += 1; };
  }, [loadWorkspace]);

  useEffect(() => {
    if (!loading && ws && requestedQuestion) {
      showQuestion(requestedQuestion);
    }
  }, [loading, ws, requestedQuestion]);

  const handleDecision = async (
    dec: Decision,
    action: 'answer' | 'dismiss' | 'reopen',
    answer?: string,
  ) => {
    setBusyId(dec.id);
    try {
      const updated = await api.updateDecision(dec.id, {
        action,
        answer,
        row_version: dec.row_version,
      });
      setWs(updated);
      if (action === 'answer' || action === 'reopen') {
        setAiDrafts((previous) => ({ ...previous, [dec.id]: false }));
      }
      // Refresh sidebar counts in the background so UI responds immediately from PATCH payload.
      if (activeRequestId) void refreshProject(activeRequestId).catch(() => {});
      pushToast(
        'success',
        action === 'answer'
          ? 'Answer saved. The work list is up to date.'
          : 'Question reopened.',
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        pushToast('error', 'Decision changed elsewhere. Reloading.');
        await loadWorkspace();
      } else {
        pushToast('error', err instanceof Error ? err.message : 'Failed to update decision.');
      }
    } finally {
      setBusyId(null);
    }
  };

  const autofillAnswer = async (dec: Decision) => {
    setSuggestingId(dec.id);
    try {
      const { answer } = await api.suggestDecisionAnswer(dec.id, detailAnswers[dec.id] ?? '');
      setDetailAnswers((previous) => ({ ...previous, [dec.id]: answer }));
      setAiDrafts((previous) => ({ ...previous, [dec.id]: true }));
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Could not generate an AI draft.');
    } finally {
      setSuggestingId(null);
    }
  };

  if (!activeRequest) {
    if (workspaceLoading) return <SkeletonList rows={4} />;
    return <div className="p-10 text-center text-sm text-ink-muted">Select a project to see what to ask the client.</div>;
  }

  function category(dec:Decision) {
    const q = dec.question.toLowerCase();
    if (/payment|price|cost|budget|fee|refund/.test(q)) return 'Money';
    if (/delivery|schedule|time|date|deadline|slot|booking/.test(q)) return 'Timing & delivery';
    if (/login|account|role|permission|user data/.test(q)) return 'Access';
    if (/catalog|product|inventory|content|stock|listing/.test(q)) return 'Content & products';
    return 'Other details';
  }
  const blocking = (d:Decision) => d.review_state === 'open' && ws?.dependencies.some(dep =>
    dep.decision_id === d.id && dep.blocks_when_open && dep.basis !== 'ai');
  const questions = ws?.decisions ?? [];
  const topics = ['All topics', ...new Set(questions.map(category))];
  const shown = questions.filter(d => (topic === topics[0] || category(d) === topic) &&
    (filter === 'all' || filter === d.review_state || (filter === 'blocking' && blocking(d))))
    .sort((a,b) => Number(!!blocking(b))-Number(!!blocking(a)));
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="mb-1 text-2xl font-bold text-navy tracking-tight">Decision Workspace</h1>
          <p className="text-sm text-ink-muted">
            Ask the client, record their answers, and see what you can start building.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {ws && (
            <button
              type="button"
              onClick={() => setReplyOpen(true)}
              className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-teal-border bg-teal-tint text-teal-dark hover:bg-surface text-xs font-semibold transition-colors"
            >
              <MessageSquareText className="w-3.5 h-3.5" />
              <span>Draft Client Reply</span>
            </button>
          )}
          <Link
            to="/app/brief"
            className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold shadow-sm shrink-0"
          >
            <span>Project Brief</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-missing-border bg-missing-bg p-4 text-xs text-missing-text">{error}</div>
      )}

      {loading || !ws || ws.request_id !== activeRequest.id ? (
        <SkeletonList rows={4} />
      ) : (
        <>
          <div className="bg-surface border border-line rounded-xl p-1.5 flex flex-wrap items-center gap-1">
            {[['questions','Questions'],['work','Work readiness'],['graph','Graph & roadmap']].map(([id,label]) =>
              <button key={id} className="sp-tab" aria-pressed={id===panel} onClick={() => setPanel(id)}>{label}</button>)}
            <Link className="ml-auto px-3 text-xs text-teal-dark font-semibold py-2" to="/app/align">Check client agreement →</Link>
          </div>
          <details className="text-xs text-ink-muted space-y-3">
            <summary className="cursor-pointer font-semibold">How these questions were chosen</summary>
          {!ws.pack_supported && (
            <div className="rounded-xl border border-unclear-border bg-unclear-bg p-4 text-xs text-unclear-text flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>
                Review these AI suggestions with the client. A suggestion alone cannot put work on hold.
              </span>
            </div>
          )}

          {ws.website_research && (
            <div className="rounded-xl border border-line bg-surface px-4 py-3 text-xs text-ink-muted">
              {['researched', 'reference_examples'].includes(ws.website_research.status)
                ? <>{ws.website_research.status === 'researched'
                    ? 'Similar websites informed these questions for'
                    : 'Live search unavailable. Using previously checked examples for'} {ws.website_research.category}.{' '}
                    {ws.website_research.sources.map((source, index) => (
                      <a key={source} href={source} target="_blank" rel="noopener noreferrer"
                        className="font-semibold text-teal-dark underline mr-2">Example {index + 1}</a>
                    ))}
                  </>
                : 'Website research was unavailable. These questions use your request and findings.'}
            </div>
          )}

          </details>
          <div className="bg-surface border border-line rounded-xl p-4 shadow-card flex flex-wrap items-center justify-between gap-4 text-xs">
            <span className="font-semibold text-navy">
              {ws.decisions.filter((decision) => decision.review_state === 'open').length} unanswered questions
            </span>
            {ws.clarification_coverage && <span className="text-xs text-ink-muted">{ws.clarification_coverage.covered}/{ws.clarification_coverage.total} unclear or missing findings have questions</span>}
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge variant="safe" labelOverride={`${ws.safe_core.length} Ready to start for now`} />
              <StatusBadge variant="on_hold" labelOverride={`${ws.on_hold.length} On hold`} />
              <StatusBadge variant="conditional" labelOverride={`${ws.conditional.length} Need review`} />
            </div>
          </div>

          {panel === 'work' && <>
          {/* Live Effort, Budget & Timeline Estimate Bar */}
          {(() => {
            const summary = summarizeDeliverables(ws.deliverables, estimateConfig);
            return (
              <EstimateBar
                totalHours={summary.totalHours}
                totalDays={summary.totalDays}
                totalCost={summary.totalCost}
                config={estimateConfig}
                onChangeConfig={updateEstimateConfig}
              />
            );
          })()}

          {/* Bounded Dynamic Workflow Divergence Engine (WDE) Summary */}
          {ws.wde_summary && (
            <div
              className={`rounded-xl border px-4 py-3 text-xs flex flex-col gap-2 shadow-card ${
                ws.wde_summary.abstained
                  ? 'bg-unclear-bg/60 border-unclear-border text-unclear-text'
                  : 'bg-surface border-line text-navy'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 font-semibold">
                  <GitBranch className="w-3.5 h-3.5 text-teal shrink-0" />
                  <span>
                    Workflow Divergence Engine (WDE):{' '}
                    {ws.wde_summary.abstained
                      ? `Abstained (${ws.wde_summary.total_combinations} > cap ${ws.wde_summary.cap})`
                      : `${ws.wde_summary.total_combinations} valid workflow combination(s) (cap ${ws.wde_summary.cap})`}
                  </span>
                </div>
                {!ws.wde_summary.abstained && (
                  <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
                    <span className="px-2 py-0.5 rounded-full bg-confirmed-bg text-confirmed-text border border-confirmed-border font-semibold">
                      {ws.wde_summary.safe_core.length} safe-to-build core
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-unclear-bg text-unclear-text border border-unclear-border font-semibold">
                      {ws.wde_summary.conditional_artifacts.length} conditional
                    </span>
                  </div>
                )}
              </div>
              {ws.wde_summary.abstained && ws.wde_summary.abstain_reason && (
                <p className="text-[11px]">{ws.wde_summary.abstain_reason}</p>
              )}
              {!ws.wde_summary.abstained &&
                (ws.wde_summary.safe_core.length > 0 || ws.wde_summary.conditional_artifacts.length > 0) && (
                  <div className="flex flex-wrap gap-1.5 text-[10px]">
                    {ws.wde_summary.safe_core.map((item) => (
                      <span
                        key={`core-${item}`}
                        className="px-2 py-0.5 rounded bg-confirmed-bg/50 border border-confirmed-border text-confirmed-text"
                      >
                        Safe: {item}
                      </span>
                    ))}
                    {ws.wde_summary.conditional_artifacts.map((item) => (
                      <span
                        key={`cond-${item}`}
                        className="px-2 py-0.5 rounded bg-canvas border border-line text-ink-muted"
                      >
                        Conditional: {item}
                      </span>
                    ))}
                  </div>
                )}
            </div>
          )}

          </>}
          {panel === 'graph' &&
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between gap-3">
              <div className="inline-flex items-center rounded-xl border border-line bg-surface p-1 shadow-card">
                <button
                  type="button"
                  onClick={() => setVisualTab('graph')}
                  className={`inline-flex items-center gap-1.5 h-8 px-3.5 rounded-lg text-xs font-semibold transition-colors ${
                    visualTab === 'graph'
                      ? 'bg-navy text-white'
                      : 'text-ink-muted hover:text-navy'
                  }`}
                >
                  <GitBranch className="w-3.5 h-3.5" />
                  <span>Dependency Graph</span>
                </button>
                <button
                  type="button"
                  onClick={() => setVisualTab('roadmap')}
                  className={`inline-flex items-center gap-1.5 h-8 px-3.5 rounded-lg text-xs font-semibold transition-colors ${
                    visualTab === 'roadmap'
                      ? 'bg-navy text-white'
                      : 'text-ink-muted hover:text-navy'
                  }`}
                >
                  <CalendarRange className="w-3.5 h-3.5" />
                  <span>Roadmap</span>
                </button>
              </div>
            </div>

            {visualTab === 'graph' ? (
              <DependencyFlowGraph
                ws={ws}
                onSelectDecision={showQuestion}
              />
            ) : (
              <SprintRoadmapView
                ws={ws}
                estimateConfig={estimateConfig}
                onSelectDecision={showQuestion}
              />
            )}
          </div>

          }
          {panel === 'questions' &&
            <div className="grid lg:grid-cols-[210px_minmax(0,1fr)] gap-5 items-start">
              <aside className="flex lg:flex-col flex-wrap gap-1 bg-surface border border-line rounded-2xl p-3 lg:sticky lg:top-20">
                <h2 className="text-xs font-bold text-ink-muted uppercase tracking-widest p-3">Questions</h2>
                {[['all','All'],['blocking','Holding up work'],['open','Unanswered'],['answered','Answered']].map(([id,label]) =>
                  <button className="sp-tab flex gap-2 items-center justify-between" key={id} aria-pressed={filter===id}
                    onClick={() => {setFilter(id);setTopic(topics[0]);}}>{label}
                    <span>{questions.filter(d => id==='all'||(id==='blocking' ? blocking(d) : d.review_state===id)).length}</span></button>)}
              </aside>
              <div className="flex flex-col gap-4 min-w-0">
                <div className="flex gap-3 items-center justify-between flex-wrap">
                  <h2 className="font-bold text-navy">Client questions ({shown.length})</h2>
                  <select className="rounded-lg bg-surface border border-line px-3 py-2 text-navy text-xs" aria-label="Question topic" value={topic} onChange={e => setTopic(e.target.value)}>
                    {topics.map(t => <option key={t}>{t}</option>)}
                  </select>
                </div>
              {shown.length === 0 && (
                <p className="rounded-xl border border-line bg-surface p-4 text-sm text-ink-muted">
                  No questions match this view. Select All to see every question.
                </p>
              )}
              {shown.map((dec) => (
                <div
                  key={dec.id}
                  id={`priority-decision-${dec.id}`}
                  tabIndex={-1}
                  className={`scroll-mt-20 focus:outline focus:outline-2 focus:outline-teal bg-surface rounded-2xl border p-5 shadow-card transition-all ${
                    dec.review_state === 'answered' ? 'border-confirmed-border' : 'border-line'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-teal-dark bg-teal-tint px-2 py-0.5 rounded">
                        {dec.code}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full border ${
                          dec.basis === 'ai'
                            ? 'bg-info-bg text-info-text border-info-border'
                            : 'bg-slate-100 text-navy border-line'
                        }`}
                      >
                        {dec.basis === 'ai' && <Sparkles className="w-2.5 h-2.5" />}
                        <span>{dec.clarification_details?.length ? 'Needs clarification' : dec.basis === 'ai' ? 'AI suggestion' : 'Project rule'}</span>
                      </span>
                    </div>
                    <StatusBadge
                      variant={dec.review_state}
                      labelOverride={dec.review_state === 'open' ? 'Needs an answer' : dec.review_state === 'answered' ? 'Answer saved' : undefined}
                    />
                  </div>

                  <h3 className="text-base font-bold text-navy">{dec.question}</h3>
                  {blocking(dec) && <p className="text-missing-text text-xs font-medium mt-2">Answer this to unblock work.</p>}
                  <details className="mt-3"><summary className="text-xs font-semibold text-teal-dark cursor-pointer">Why this matters &amp; source</summary>
                  <p className="text-xs text-ink-muted mt-1 leading-relaxed">{dec.why_it_matters}</p>
                  {!!dec.clarification_details?.length && (
                    <div className="mt-3 rounded-lg border border-line bg-canvas p-3 text-xs text-navy">
                      <p className="font-semibold mb-1">Details to clarify with the client</p>
                      {dec.clarification_details.map((finding) => (
                        <div key={finding.id} className="mt-1">
                          <span className="font-mono font-semibold text-teal mr-1">{finding.code}</span>{finding.statement}
                          {finding.explanation && <p className="mt-0.5 text-ink-muted">{finding.explanation}</p>}
                        </div>
                      ))}
                    </div>
                  )}

                  {dec.trigger_finding_codes.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[11px] text-navy">
                      <span className="font-semibold text-ink-muted">{dec.from_gap ? 'From finding' : 'From the client’s message'}</span>
                      {dec.trigger_finding_codes.map((code) => (
                        <Link
                          key={code}
                          to={`/app/evidence?highlight=${encodeURIComponent(code)}`}
                          className="font-mono font-semibold px-1.5 py-0.5 rounded bg-teal-tint border border-teal-border text-teal hover:bg-teal hover:text-surface transition-colors"
                          title={`Jump to ${code} in Evidence Review`}
                        >
                          {code}
                        </Link>
                      ))}
                    </div>
                  )}

                  </details>
                  {dec.affected_deliverables.length > 0 && (
                    <div className="mt-2.5 text-[11px] text-navy">
                      <span className="font-semibold text-ink-muted">Work affected </span>
                      <span>{dec.affected_deliverables.join(', ')}</span>
                    </div>
                  )}

                  {dec.answer_mode === 'text' ? (
                    <form className="mt-4 flex flex-col gap-2" onSubmit={(event) => {
                      event.preventDefault();
                      const answer = (detailAnswers[dec.id] ?? '').trim();
                      if (answer && !(aiDrafts[dec.id] && /\[[^\]]+\]/.test(answer))) void handleDecision(dec, 'answer', answer);
                    }}>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <label htmlFor={`detail-${dec.id}`} className="text-xs font-medium text-ink-muted">
                          Client clarification
                        </label>
                        {dec.review_state === 'open' && (
                          <button type="button" onClick={() => void autofillAnswer(dec)}
                            disabled={suggestingId !== null || busyId === dec.id}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-teal-border bg-teal-tint px-3 py-1.5 text-xs font-semibold text-teal-dark hover:bg-surface disabled:opacity-50">
                            <Sparkles className={`w-3.5 h-3.5 ${suggestingId === dec.id ? 'animate-pulse' : ''}`} />
                            {suggestingId === dec.id ? 'Drafting answer…' : detailAnswers[dec.id]?.trim() ? 'Complete with AI' : 'Autofill with AI'}
                          </button>
                        )}
                      </div>
                      <textarea
                        id={`detail-${dec.id}`}
                        rows={2}
                        maxLength={500}
                        placeholder="Enter the specific detail from the client"
                        value={detailAnswers[dec.id] ?? ''}
                        disabled={suggestingId === dec.id}
                        onChange={(event) => setDetailAnswers((previous) => ({ ...previous, [dec.id]: event.target.value }))}
                        className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm"
                      />
                      {aiDrafts[dec.id] && (
                        <p className="text-xs text-unclear-text">AI-generated client-style answer. These are example business choices. Review them with the real client before saving.</p>
                      )}
                      <button type="submit"
                        disabled={busyId === dec.id || suggestingId === dec.id || !detailAnswers[dec.id]?.trim() || (!!aiDrafts[dec.id] && /\[[^\]]+\]/.test(detailAnswers[dec.id] ?? ''))}
                        className="btn-primary-gradient self-end rounded-lg px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">
                        Save clarification
                      </button>
                    </form>
                  ) : <div className="mt-4 flex flex-col gap-2.5">
                    {dec.options.map((opt) => {
                      const isSelected = dec.review_state === 'answered' && dec.answer === opt.key;
                      return (
                        <button
                          key={opt.key}
                          type="button"
                          disabled={busyId === dec.id}
                          onClick={() => handleDecision(dec, 'answer', opt.key)}
                          className={`text-left p-3.5 rounded-xl border transition-all ${
                            isSelected
                              ? 'border-teal bg-teal-tint/70 ring-1 ring-teal/30'
                              : 'border-line bg-canvas hover:bg-surface hover:border-teal/60'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-semibold text-navy">
                              {opt.label}
                            </span>
                            {isSelected && <CheckCircle2 className="w-4 h-4 text-teal shrink-0" />}
                          </div>
                          {opt.description && <p className="text-xs text-ink mt-1">{opt.description}</p>}
                          {opt.impact_summary && (
                            <p className="text-[11px] text-teal-dark mt-1 font-medium">{opt.impact_summary}</p>
                          )}
                        </button>
                      );
                    })}
                  </div>}

                  {dec.review_state === 'open' && (
                    <div className="mt-2 flex flex-wrap gap-2">
                      <button type="button" aria-expanded={!!showExamples[dec.id]}
                        onClick={() => setShowExamples((previous) => ({ ...previous, [dec.id]: !previous[dec.id] }))}
                        className="flex-1 rounded-xl border border-teal-border bg-teal-tint p-3 text-left text-xs font-semibold text-teal-dark hover:bg-surface disabled:opacity-50">
                        {showExamples[dec.id] ? 'Hide example answer' : 'Question not clear? Show example answer'}
                      </button>
                      <button type="button"
                        onClick={() => pushToast('info', 'Question stays open until the client decides.')}
                        className="flex-1 rounded-xl border border-line bg-canvas p-3 text-left text-xs font-medium text-ink-muted hover:bg-surface">
                        Not decided yet
                      </button>
                    </div>
                  )}
                  {showExamples[dec.id] && (
                    <div className="mt-2 rounded-xl border border-teal-border bg-teal-tint p-3 text-xs text-navy">
                      <p className="font-semibold mb-1">Example answer</p>
                      <p>{dec.example_answer || 'Describe what the client wants in their own words.'}</p>
                      <p className="mt-2 text-ink-muted">For illustration only. Record the client’s actual choice or clarification.</p>
                    </div>
                  )}
                  {dec.review_state === 'answered' && dec.answer && !dec.options.some((option) => option.key === dec.answer) && (
                    <p className="mt-2 text-sm text-teal-dark">Working answer: {dec.answer}</p>
                  )}
                  {dec.review_state === 'answered' && (
                    <div className="mt-3 pt-3 border-t border-line flex justify-end">
                      <button
                        type="button"
                        disabled={busyId === dec.id}
                        onClick={() => handleDecision(dec, 'reopen')}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-ink-muted hover:text-navy"
                      >
                        <RotateCcw className="w-3.5 h-3.5" />
                        <span>Ask again</span>
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>

          </div>}
          {panel === 'work' &&
            <div className="lg:col-span-6 flex flex-col gap-4">
              <h2 className="text-base font-semibold text-navy">What can I build?</h2>

              {/* Safe to Start */}
              <div className="bg-confirmed-bg/50 border border-confirmed-border rounded-2xl p-5">
                <div className="flex items-center justify-between mb-3">
                  <span className="inline-flex items-center gap-2 text-sm font-bold text-confirmed-text">
                    <ShieldCheck className="w-4 h-4" />
                    <span>Ready to start for now ({ws.safe_core.length})</span>
                  </span>
                </div>
                {ws.safe_core.length > 0 && (
                  <p className="text-xs text-confirmed-text mb-3">
                    Start with the current answers. The plan may change after client review.
                  </p>
                )}
                <div className="flex flex-col gap-2.5">
                  {ws.safe_core.map((dl) => (
                    <motion.div
                      key={dl.id}
                      layout
                      className="bg-surface border border-confirmed-border rounded-xl p-3.5 shadow-sm"
                    >
                      <span className="block text-sm font-semibold text-navy">{dl.name}</span>
                      {dl.active_workflow_note && (
                        <p className="mt-1 text-xs text-teal-dark">{dl.active_workflow_note}</p>
                      )}
                      <DeliverableEstimateControl
                        estimate={getDeliverableEstimate(estimateConfig, dl.code || dl.id, dl.name)}
                        hourlyRate={estimateConfig.hourlyRate}
                        currency={estimateConfig.currency}
                        onChange={(next) => updateDeliverableEstimate(dl.code || dl.id, next)}
                      />
                    </motion.div>
                  ))}
                  {ws.safe_core.length === 0 && (
                    <div className="text-xs text-confirmed-text/80 py-2">No work is ready to start yet.</div>
                  )}
                </div>
              </div>

              {/* On Hold */}
              <div className="bg-missing-bg/50 border border-missing-border rounded-2xl p-5">
                <div className="flex items-center justify-between mb-3">
                  <span className="inline-flex items-center gap-2 text-sm font-bold text-missing-text">
                    <CircleSlash className="w-4 h-4" />
                    <span>On Hold ({ws.on_hold.length})</span>
                  </span>
                </div>
                <div className="flex flex-col gap-2.5">
                  {ws.on_hold.map((dl) => (
                    <motion.div
                      key={dl.id}
                      layout
                      className="bg-surface border border-missing-border border-dashed rounded-xl p-3.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-navy">{dl.name}</span>
                      </div>
                      <p className="text-xs text-ink-muted mt-1">{dl.description}</p>
                      {dl.blocked_reason && (
                        <p className="text-xs text-missing-text font-medium mt-2">{dl.blocked_reason}</p>
                      )}
                      <DeliverableEstimateControl
                        estimate={getDeliverableEstimate(estimateConfig, dl.code || dl.id, dl.name)}
                        hourlyRate={estimateConfig.hourlyRate}
                        currency={estimateConfig.currency}
                        onChange={(next) => updateDeliverableEstimate(dl.code || dl.id, next)}
                      />
                    </motion.div>
                  ))}
                  {ws.on_hold.length === 0 && (
                    <div className="bg-surface border border-confirmed-border rounded-xl p-3 text-xs text-confirmed-text font-medium flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 shrink-0" />
                      <span>No work is on hold.</span>
                    </div>
                  )}
                </div>
              </div>

              {/* Conditional (AI non-blocking) */}
              {ws.conditional.length > 0 && (
                <div className="bg-unclear-bg/50 border border-unclear-border rounded-2xl p-5">
                  <div className="flex items-center justify-between mb-3">
                    <span className="inline-flex items-center gap-2 text-sm font-bold text-unclear-text">
                      <AlertTriangle className="w-4 h-4" />
                      <span>Review first ({ws.conditional.length})</span>
                    </span>
                  </div>
                  <p className="text-xs text-unclear-text mb-3">
                    Check these with the client. An AI suggestion alone doesn’t stop work.
                  </p>
                  <div className="flex flex-col gap-2.5">
                    {ws.conditional.map((dl) => (
                      <div key={dl.id} className="bg-surface border border-unclear-border rounded-xl p-3.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-navy">{dl.name}</span>
                        </div>
                        {!dl.answers_to_review?.length && (
                          <p className="text-xs text-ink-muted mt-1">{dl.description}</p>
                        )}
                        {dl.blocked_reason && (
                          <p className="text-xs text-unclear-text font-medium mt-2">{dl.blocked_reason}</p>
                        )}
                        {!!dl.answers_to_review?.length && (
                          <ul className="text-xs text-navy space-y-1 mt-2 list-disc pl-4">
                            {dl.answers_to_review.map((answer) => (
                              <li key={answer.id}>
                                <button type="button" className="text-teal-dark underline mr-1"
                                  onClick={() => showQuestion(answer.id)}>
                                  {answer.code}
                                </button>
                                {answer.answer}
                              </li>
                            ))}
                          </ul>
                        )}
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
              )}
            </div>}
        </>
      )}

      {ws && (() => {
        const estSummary = summarizeDeliverables(ws.deliverables, estimateConfig);
        return (
          <ClientReplyModal
            open={replyOpen}
            onClose={() => setReplyOpen(false)}
            context={{
              kind: 'decisions',
              projectTitle: activeRequest.title,
              clientName: activeRequest.client_name,
              openDecisions: ws.decisions.filter((d) => d.review_state === 'open'),
              safeCount: ws.safe_core.length,
              blockedCount: ws.on_hold.length,
              estimateSummary: `${estSummary.totalHours} hrs · ${estSummary.totalDays} days · ${formatMoney(estSummary.totalCost, estimateConfig.currency)}`,
            }}
          />
        );
      })()}
    </div>
  );
}
