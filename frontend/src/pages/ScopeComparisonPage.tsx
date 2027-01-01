import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  Clock,
  GitBranch,
  GitCompare,
  Layers,
  Loader2,
  MessageSquareText,
  Quote,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react';
import { api } from '../lib/api';
import type { ScopeChange, ScopeVersion } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';
import { SkeletonList } from '../components/Skeleton';
import { useWorkspace } from '../context/WorkspaceContext';
import {
  formatSignedDelta,
  getChangeEstimate,
  loadEstimateConfig,
  saveEstimateConfig,
  type ChangeEstimate,
  type ProjectEstimateConfig,
} from '../features/estimates/estimator';
import { ChangeImpactEstimator } from '../features/estimates/ChangeImpactEstimator';
import { ClientReplyModal } from '../features/replyComposer/ClientReplyModal';

const SAMPLE_FOLLOWUP = 'Please also add home delivery and cash on delivery payment.';

function renderHighlightedFollowup(message: string, quote?: string, start?: number, end?: number, isValid?: boolean) {
  if (!isValid || !quote || start === undefined || end === undefined || end <= start || end > message.length) {
    return <span>{message}</span>;
  }
  return (
    <>
      <span>{message.slice(0, start)}</span>
      <mark className="rounded px-1 py-0.5 bg-teal-tint text-navy ring-1 ring-teal font-medium">
        {message.slice(start, end)}
      </mark>
      <span>{message.slice(end)}</span>
    </>
  );
}

export function ScopeComparisonPage() {
  const { activeRequest, refreshWorkspace, pushToast } = useWorkspace();
  const [versions, setVersions] = useState<ScopeVersion[]>([]);
  const [verdictFilter, setVerdictFilter] = useState('all');
  useEffect(() => setVerdictFilter('all'), [activeRequest?.id]);
  const [changes, setChanges] = useState<ScopeChange[]>([]);
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [comparing, setComparing] = useState(false);
  const [applying, setApplying] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rationaleMap, setRationaleMap] = useState<Record<string, string>>({});
  const [timelineMap, setTimelineMap] = useState<Record<string, string>>({});
  const [budgetMap, setBudgetMap] = useState<Record<string, string>>({});
  const [replyChanges, setReplyChanges] = useState<ScopeChange[] | null>(null);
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

  const updateChangeEstimate = (changeId: string, next: ChangeEstimate) => {
    const updated: ProjectEstimateConfig = {
      ...estimateConfig,
      changes: { ...estimateConfig.changes, [changeId]: next },
    };
    setEstimateConfig(updated);
    if (activeRequest) saveEstimateConfig(activeRequest.id, updated);
  };

  const loadData = useCallback(async () => {
    if (!activeRequest) return;
    setLoading(true);
    try {
      const [vers, chgs] = await Promise.all([
        api.listVersions(activeRequest.id),
        api.listChanges(activeRequest.id),
      ]);
      setVersions(vers);
      setChanges(chgs);
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Failed to load comparison data.');
    } finally {
      setLoading(false);
    }
  }, [activeRequest, pushToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const latestBaseline = versions[0] || null;

  const handleCompare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!latestBaseline || !message.trim()) return;
    setComparing(true);
    try {
      await api.compareFollowup(latestBaseline.id, message.trim());
      setMessage('');
      await loadData();
      await refreshWorkspace(activeRequest?.id);
      pushToast('success', `Compared follow-up message against baseline v${latestBaseline.number}.`);
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Comparison failed.');
    } finally {
      setComparing(false);
    }
  };

  const handleVerdict = async (ch: ScopeChange, verdict: 'accepted' | 'rejected' | 'deferred') => {
    setBusyId(ch.id);
    try {
      const updated = await api.reviewChange(ch.id, {
        verdict,
        rationale: rationaleMap[ch.id] ?? ch.rationale ?? undefined,
        timeline_note: timelineMap[ch.id] ?? ch.evidence?.timeline_note ?? '',
        budget_note: budgetMap[ch.id] ?? ch.evidence?.budget_note ?? '',
        row_version: ch.row_version,
      });
      setChanges((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      await refreshWorkspace(activeRequest?.id);
      pushToast('success', `Marked "${ch.title}" as ${verdict}.`);
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Could not update verdict.');
    } finally {
      setBusyId(null);
    }
  };

  const unappliedAccepted = changes.filter(
    (c) => c.verdict === 'accepted' && !c.applied_in_version && c.kind !== 'unchanged',
  );

  const handleApply = async () => {
    if (!activeRequest || unappliedAccepted.length === 0) return;
    setApplying(true);
    try {
      const newVer = await api.applyChanges(
        activeRequest.id,
        unappliedAccepted.map((c) => c.id),
      );
      await loadData();
      await refreshWorkspace(activeRequest?.id);
      pushToast('success', `Created immutable Baseline v${newVer.number} from accepted changes!`);
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Failed to apply changes.');
    } finally {
      setApplying(false);
    }
  };

  if (!activeRequest) {
    return <div className="p-10 text-center text-sm text-ink-muted">Select a project to compare scope.</div>;
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy tracking-tight">Scope comparison</h1>
          <p className="text-sm text-ink-muted mt-0.5">
            Paste a follow-up to see what changed, what work it affects and how much time or cost it adds. You decide which changes to apply.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {latestBaseline && changes.some((c) => c.kind !== 'unchanged') && (
            <button
              type="button"
              onClick={() => setReplyChanges(changes.filter((c) => c.kind !== 'unchanged'))}
              className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-teal-border bg-teal-tint text-teal-dark hover:bg-surface text-xs font-semibold transition-colors"
            >
              <MessageSquareText className="w-3.5 h-3.5" />
              <span>Draft Client Reply</span>
            </button>
          )}
          <Link
            to="/app/versions"
            className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-line bg-surface text-navy text-xs font-semibold hover:bg-canvas shrink-0"
          >
            <span>Version History</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {loading ? (
        <SkeletonList rows={3} />
      ) : !latestBaseline ? (
        <div className="bg-surface border border-line rounded-2xl p-8 text-center max-w-xl mx-auto">
          <Layers className="w-8 h-8 text-teal mx-auto mb-3" />
          <h2 className="text-lg font-bold text-navy">Approve a project brief first</h2>
          <p className="text-sm text-ink-muted mt-1 mb-5">
            Once a brief is approved, you can compare new requests with it. The original version stays available in Version History.
          </p>
          <Link
            to="/app/brief"
            className="btn-primary-gradient inline-flex items-center gap-1.5 h-10 px-5 rounded-lg text-white text-sm font-semibold"
          >
            <span>Open Project Brief</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      ) : (
        <>
          {/* Follow-up Comparison Input */}
          <form onSubmit={handleCompare} className="bg-surface border border-line rounded-2xl p-6 shadow-card flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <GitCompare className="w-4 h-4 text-teal" />
                <span className="text-sm font-semibold text-navy">
                  Compare against Baseline v{latestBaseline.number}
                </span>
                <StatusBadge variant="approved" labelOverride="Locked" />
              </div>
              <button
                type="button"
                onClick={() => setMessage(SAMPLE_FOLLOWUP)}
                className="inline-flex items-center gap-1 text-xs font-semibold text-teal-dark hover:text-navy"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>Use sample follow-up</span>
              </button>
            </div>
            <textarea
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              rows={3}
              placeholder="Paste a new client message (e.g. Please also add home delivery and cash on delivery payment.)"
              className="w-full p-3 rounded-xl border border-line bg-canvas font-serif text-base text-navy focus:bg-white focus:border-teal"
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] text-ink-muted inline-flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5 text-teal" />
                Neutral review only — no automatic price, duration, or blame claims.
              </span>
              <button
                type="submit"
                disabled={comparing || !message.trim()}
                className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold disabled:opacity-60"
              >
                {comparing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>Compare Against v{latestBaseline.number}</span>
              </button>
            </div>
          </form>

          {/* Apply accepted changes banner */}
          {unappliedAccepted.length > 0 && (() => {
            const totalDeltaHours = unappliedAccepted.reduce((sum, ch) => {
              const est = getChangeEstimate(estimateConfig, ch.id, ch.title, ch.description, ch.kind);
              return sum + est.hours;
            }, 0);
            const delta = formatSignedDelta(totalDeltaHours, estimateConfig);
            return (
              <div className="bg-teal-tint border border-teal rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="text-xs text-navy">
                  <strong>{unappliedAccepted.length} accepted change(s)</strong> ready to apply as a new immutable version (<strong>v{latestBaseline.number + 1}</strong>).
                  {totalDeltaHours !== 0 && (
                    <span className="ml-2 font-mono font-bold text-teal-dark">
                      ({delta.hoursText} · {delta.daysText} · {delta.costText})
                    </span>
                  )}
                </div>
                <button
                  type="button"
                  disabled={applying}
                  onClick={handleApply}
                  className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold shrink-0"
                >
                  {applying && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  <span>Apply &amp; Create v{latestBaseline.number + 1}</span>
                </button>
              </div>
            );
          })()}

          {changes.length > 0 && <div className="flex flex-wrap gap-1 items-center bg-surface rounded-xl border border-line p-2">
            {['all','proposed','accepted','deferred','rejected'].map(status =>
              <button key={status} className="sp-tab capitalize" aria-pressed={status === verdictFilter}
                onClick={() => setVerdictFilter(status)}>{status === 'proposed' ? 'To review' : status}
                {' · '}{changes.filter(c => status === 'all' || c.verdict === status).length}</button>)}
          </div>}
          {/* Diff Cards */}
          <div className="flex flex-col gap-4">
            {changes.length === 0 ? (
              <div className="bg-surface border border-line rounded-xl p-8 text-center text-sm text-ink-muted">
                No follow-up messages compared yet. Paste a client message above to inspect proposed changes.
              </div>
            ) : verdictFilter !== 'all' && !changes.some(c => c.verdict === verdictFilter) ?
              <p className="text-sm text-ink-muted p-4">No changes match this filter.</p> : (
              changes.filter(ch => verdictFilter === 'all' || ch.verdict === verdictFilter).map((ch) => {
                const affDels = ch.evidence?.affected_deliverables || [];
                const affDeps = ch.evidence?.affected_dependencies || [];
                const hasQuote = Boolean(ch.evidence?.quote);
                const savedTimeline = timelineMap[ch.id] ?? ch.evidence?.timeline_note ?? '';
                const savedBudget = budgetMap[ch.id] ?? ch.evidence?.budget_note ?? '';

                return (
                  <div
                    key={ch.id}
                    className={`bg-surface rounded-2xl border p-5 shadow-card ${
                      ch.kind === 'unchanged' ? 'border-line opacity-85' : 'border-line'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                      <div className="flex items-center gap-2">
                        <StatusBadge variant={ch.kind} />
                        {ch.applied_in_version && (
                          <StatusBadge variant="approved" labelOverride={`Applied in v${ch.applied_in_version}`} />
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        {ch.kind !== 'unchanged' && (
                          <button
                            type="button"
                            onClick={() => setReplyChanges([ch])}
                            className="inline-flex items-center gap-1 h-6 px-2 rounded-md border border-teal-border bg-teal-tint text-teal-dark text-[10px] font-semibold hover:bg-surface transition-colors"
                          >
                            <MessageSquareText className="w-3 h-3" />
                            <span>Draft Reply</span>
                          </button>
                        )}
                        <StatusBadge variant={ch.verdict} />
                      </div>
                    </div>

                    <h3 className="text-base font-bold text-navy">{ch.title}</h3>
                    <p className="text-xs text-ink-muted mt-1">{ch.description}</p>

                    {/* Highlighted Follow-up Message & Exact Quote */}
                    {hasQuote && (
                      <div className="mt-3 p-3 rounded-xl bg-canvas border border-line flex flex-col gap-1.5">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] font-mono text-ink-muted">
                          <span className="inline-flex items-center gap-1 text-teal-dark font-semibold uppercase">
                            <Quote className="w-3 h-3" />
                            Follow-up message evidence
                          </span>
                          {ch.evidence?.is_valid ? (
                            <span className="text-confirmed-text bg-confirmed-bg border border-confirmed-border px-1.5 py-0.5 rounded">
                              Verbatim [{ch.evidence.start_pos}:{ch.evidence.end_pos}]
                            </span>
                          ) : (
                            <span className="text-unclear-text bg-unclear-bg border border-unclear-border px-1.5 py-0.5 rounded">
                              Unverified span
                            </span>
                          )}
                        </div>
                        <p className="text-xs font-serif italic text-navy leading-relaxed">
                          “{renderHighlightedFollowup(
                            ch.message,
                            ch.evidence?.quote,
                            ch.evidence?.start_pos,
                            ch.evidence?.end_pos,
                            ch.evidence?.is_valid,
                          )}”
                        </p>
                      </div>
                    )}

                    {/* Side-by-side Before vs After */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-3 text-xs">
                      <div className="p-3 rounded-xl bg-canvas border border-line">
                        <span className="font-mono text-[10px] font-semibold text-ink-muted block mb-1">
                          BEFORE (BASELINE)
                        </span>
                        <span className="text-ink leading-relaxed">{ch.before_text || '—'}</span>
                      </div>
                      <div className="p-3 rounded-xl bg-teal-tint/40 border border-teal-border">
                        <span className="font-mono text-[10px] font-semibold text-teal-dark block mb-1">
                          AFTER (PROPOSED CHANGE)
                        </span>
                        <span className="text-navy font-medium leading-relaxed">{ch.after_text || '—'}</span>
                      </div>
                    </div>

                    {/* Affected Deliverables & Dependencies */}
                    {(affDels.length > 0 || affDeps.length > 0) && (
                      <div className="mt-3 p-3.5 rounded-xl bg-slate-50 border border-line flex flex-col gap-2.5">
                        {affDels.length > 0 && (
                          <div>
                            <div className="text-[10px] font-mono font-semibold uppercase tracking-wider text-navy mb-1.5">
                              Affected Deliverables ({affDels.length})
                            </div>
                            <div className="flex flex-wrap gap-2">
                              {affDels.map((dl) => (
                                <Link
                                  key={dl.id}
                                  to="/app/decisions"
                                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface border border-line text-xs hover:border-teal transition-colors"
                                  title="Inspect deliverable readiness in Decision Workspace"
                                >
                                  <span className="font-mono text-[10px] font-semibold text-teal-dark">{dl.code}</span>
                                  <span className="font-medium text-navy">{dl.name}</span>
                                  <StatusBadge variant={dl.readiness} />
                                </Link>
                              ))}
                            </div>
                          </div>
                        )}

                        {affDeps.length > 0 && (
                          <div>
                            <div className="text-[10px] font-mono font-semibold uppercase tracking-wider text-navy mb-1.5 flex items-center gap-1">
                              <GitBranch className="w-3 h-3 text-teal" />
                              Linked Dependencies ({affDeps.length})
                            </div>
                            <div className="flex flex-col gap-1.5">
                              {affDeps.map((dep, i) => (
                                <div
                                  key={`${dep.decision_code}-${dep.deliverable_code}-${i}`}
                                  className="flex flex-wrap items-center justify-between gap-2 text-[11px] bg-surface border border-line rounded-lg px-2.5 py-1.5"
                                >
                                  <div className="flex items-center gap-1.5">
                                    <Link
                                      to="/app/decisions"
                                      className="font-mono text-[10px] font-semibold text-teal-dark bg-teal-tint px-1.5 py-0.5 rounded hover:underline"
                                    >
                                      {dep.decision_code}
                                    </Link>
                                    <span className="text-ink-muted">→</span>
                                    <span className="font-medium text-navy">{dep.deliverable_name}</span>
                                    <span className="text-ink-muted hidden sm:inline">— {dep.effect_summary}</span>
                                  </div>
                                  <span
                                    className={`text-[10px] font-semibold px-1.5 py-0.5 rounded border ${
                                      dep.basis === 'ai'
                                        ? 'bg-unclear-bg text-unclear-text border-unclear-border'
                                        : 'bg-slate-100 text-navy border-line'
                                    }`}
                                  >
                                    {dep.basis === 'ai' ? 'AI (unverified)' : `${dep.basis} · ${dep.rule_version}`}
                                  </span>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                    {/* Live Cost & Schedule Delta Estimator */}
                    <ChangeImpactEstimator
                      kind={ch.kind}
                      estimate={getChangeEstimate(estimateConfig, ch.id, ch.title, ch.description, ch.kind)}
                      config={estimateConfig}
                      disabled={Boolean(ch.applied_in_version)}
                      onChange={(next) => updateChangeEstimate(ch.id, next)}
                    />

                    {/* Manual Freelancer Impact Notes (Timeline / Budget) */}
                    {ch.kind !== 'unchanged' && (
                      <div className="mt-3 pt-3 border-t border-line flex flex-col gap-2.5">
                        <div className="flex items-center gap-1.5 text-[11px] text-ink-muted">
                          <AlertTriangle className="w-3.5 h-3.5 text-unclear shrink-0" />
                          <span>
                            {ch.evidence?.impact_prompt ||
                              'Add manual timeline/budget impact notes — never auto-calculated without project-specific inputs.'}
                          </span>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                          <div>
                            <label className="block text-[10px] font-mono uppercase text-ink-muted mb-1">
                              Manual Timeline Impact (optional)
                            </label>
                            <input
                              type="text"
                              disabled={Boolean(ch.applied_in_version)}
                              placeholder="e.g. +3 days pending courier API details"
                              value={savedTimeline}
                              onChange={(e) => setTimelineMap((p) => ({ ...p, [ch.id]: e.target.value }))}
                              className="w-full h-8 px-3 rounded-lg border border-line bg-canvas text-xs text-navy disabled:opacity-70"
                            />
                          </div>
                          <div>
                            <label className="block text-[10px] font-mono uppercase text-ink-muted mb-1">
                              Manual Budget / Effort Impact (optional)
                            </label>
                            <input
                              type="text"
                              disabled={Boolean(ch.applied_in_version)}
                              placeholder="e.g. To be quoted after zone rules confirmed"
                              value={savedBudget}
                              onChange={(e) => setBudgetMap((p) => ({ ...p, [ch.id]: e.target.value }))}
                              className="w-full h-8 px-3 rounded-lg border border-line bg-canvas text-xs text-navy disabled:opacity-70"
                            />
                          </div>
                        </div>
                      </div>
                    )}

                    {ch.kind !== 'unchanged' && !ch.applied_in_version && (
                      <div className="mt-3 pt-3 border-t border-line flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
                        <input
                          type="text"
                          placeholder="Optional rationale for this verdict..."
                          value={rationaleMap[ch.id] ?? ch.rationale ?? ''}
                          onChange={(e) => setRationaleMap((p) => ({ ...p, [ch.id]: e.target.value }))}
                          className="flex-1 h-8 px-3 rounded-lg border border-line bg-canvas text-xs text-navy"
                        />
                        <div className="flex items-center gap-1.5 shrink-0">
                          <button
                            type="button"
                            disabled={busyId === ch.id}
                            onClick={() => handleVerdict(ch, 'accepted')}
                            className="inline-flex items-center gap-1 h-8 px-3 rounded-lg bg-confirmed-bg border border-confirmed-border text-confirmed-text text-xs font-semibold hover:bg-confirmed hover:text-white transition-colors"
                          >
                            <Check className="w-3.5 h-3.5" />
                            <span>Accept</span>
                          </button>
                          <button
                            type="button"
                            disabled={busyId === ch.id}
                            onClick={() => handleVerdict(ch, 'deferred')}
                            className="inline-flex items-center gap-1 h-8 px-3 rounded-lg bg-unclear-bg border border-unclear-border text-unclear-text text-xs font-semibold"
                          >
                            <Clock className="w-3.5 h-3.5" />
                            <span>Defer</span>
                          </button>
                          <button
                            type="button"
                            disabled={busyId === ch.id}
                            onClick={() => handleVerdict(ch, 'rejected')}
                            className="inline-flex items-center gap-1 h-8 px-3 rounded-lg bg-missing-bg border border-missing-border text-missing-text text-xs font-semibold"
                          >
                            <X className="w-3.5 h-3.5" />
                            <span>Reject</span>
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </>
      )}

      {latestBaseline && replyChanges && (() => {
        const totalDeltaHours = replyChanges.reduce((sum, ch) => {
          const est = getChangeEstimate(estimateConfig, ch.id, ch.title, ch.description, ch.kind);
          return sum + est.hours;
        }, 0);
        const delta = formatSignedDelta(totalDeltaHours, estimateConfig);
        const enriched = replyChanges.map((ch) => {
          const est = getChangeEstimate(estimateConfig, ch.id, ch.title, ch.description, ch.kind);
          const d = formatSignedDelta(est.hours, estimateConfig);
          return {
            ...ch,
            evidence: {
              ...ch.evidence,
              timeline_note: ch.evidence?.timeline_note || (est.hours !== 0 ? d.daysText : undefined),
              budget_note: ch.evidence?.budget_note || (est.hours !== 0 ? `${d.hoursText} (${d.costText})` : undefined),
            },
          };
        });
        return (
          <ClientReplyModal
            open={true}
            onClose={() => setReplyChanges(null)}
            context={{
              kind: 'changes',
              projectTitle: activeRequest.title,
              clientName: activeRequest.client_name,
              baselineNumber: latestBaseline.number,
              changes: enriched,
              deltaSummary:
                totalDeltaHours !== 0
                  ? `${delta.hoursText} · ${delta.daysText} · ${delta.costText}`
                  : undefined,
            }}
          />
        );
      })()}
    </div>
  );
}
