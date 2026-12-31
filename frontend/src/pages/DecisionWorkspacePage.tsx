import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  CircleSlash,
  GitBranch,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { Decision, DecisionsWorkspace } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';
import { DependencyFlowGraph } from '../components/DependencyFlowGraph';
import { useWorkspace } from '../context/WorkspaceContext';

export function DecisionWorkspacePage() {
  const { activeRequest, refreshWorkspace, pushToast } = useWorkspace();
  const [ws, setWs] = useState<DecisionsWorkspace | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    if (!activeRequest) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.getDecisions(activeRequest.id);
      setWs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load decision engine.');
    } finally {
      setLoading(false);
    }
  }, [activeRequest]);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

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
      await refreshWorkspace(activeRequest?.id);
      pushToast(
        'success',
        action === 'answer'
          ? `${dec.code} resolved — deliverable readiness recalculated by backend rules engine.`
          : `${dec.code} updated.`,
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

  if (!activeRequest) {
    return <div className="p-10 text-center text-sm text-ink-muted">Select a project to inspect decisions.</div>;
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <h1 className="text-2xl font-bold text-navy tracking-tight">Decision Workspace</h1>
            {ws && (
              <span className="font-mono text-[11px] font-semibold px-2 py-0.5 rounded bg-teal-tint text-teal-dark border border-teal-border">
                {ws.pack_version}
              </span>
            )}
          </div>
          <p className="text-sm text-ink-muted">
            Deterministic Decision Dependency Engine — verified rules block dependent deliverables; unverified AI links never block work.
          </p>
        </div>
        <Link
          to="/app/brief"
          className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold shadow-sm shrink-0"
        >
          <span>Project Brief</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>

      {error && (
        <div className="rounded-xl border border-missing-border bg-missing-bg p-4 text-xs text-missing-text">{error}</div>
      )}

      {loading || !ws ? (
        <div className="bg-surface border border-line rounded-xl p-10 text-center text-sm text-ink-muted">
          Evaluating decision dependencies and valid workflows...
        </div>
      ) : (
        <>
          {!ws.pack_supported && (
            <div className="rounded-xl border border-unclear-border bg-unclear-bg p-4 text-xs text-unclear-text flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>
                This project uses the generic profile outside the versioned ecommerce domain pack. Suggestions are marked non-blocking and require manual confirmation.
              </span>
            </div>
          )}

          {/* Visual Dependency Flow Diagram */}
          <DependencyFlowGraph ws={ws} />

          {/* Engine summary bar */}
          <div className="bg-surface border border-line rounded-xl p-4 shadow-card flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="flex flex-wrap items-center gap-4">
              <span className="inline-flex items-center gap-1.5 font-semibold text-navy">
                <GitBranch className="w-4 h-4 text-teal" />
                <span>{ws.valid_workflow_count} valid workflow path(s) remaining</span>
              </span>
              <span className="text-ink-muted font-mono">cap: {ws.workflow_cap}</span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge variant="safe" labelOverride={`${ws.safe_core.length} Safe to start`} />
              <StatusBadge variant="on_hold" labelOverride={`${ws.on_hold.length} On hold`} />
              <StatusBadge variant="conditional" labelOverride={`${ws.conditional.length} Conditional`} />
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Decisions List */}
            <div className="lg:col-span-6 flex flex-col gap-4">
              <h2 className="text-sm font-semibold text-navy uppercase tracking-wider">Priority Decisions</h2>
              {ws.decisions.map((dec) => (
                <div
                  key={dec.id}
                  className={`bg-surface rounded-2xl border p-5 shadow-card transition-all ${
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
                        <span>{dec.basis === 'ai' ? 'AI link (non-blocking)' : 'Verified rule'}</span>
                      </span>
                    </div>
                    <StatusBadge variant={dec.review_state} />
                  </div>

                  <h3 className="text-base font-bold text-navy">{dec.question}</h3>
                  <p className="text-xs text-ink-muted mt-1 leading-relaxed">{dec.why_it_matters}</p>

                  {dec.trigger_finding_codes.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[11px] text-navy">
                      <span className="font-semibold text-ink-muted">Evidence triggers:</span>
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

                  {dec.affected_deliverables.length > 0 && (
                    <div className="mt-2.5 text-[11px] text-navy">
                      <span className="font-semibold text-ink-muted">Affects: </span>
                      <span>{dec.affected_deliverables.join(', ')}</span>
                    </div>
                  )}

                  <div className="mt-4 flex flex-col gap-2.5">
                    {dec.options.map((opt, idx) => {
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
                              Option {String.fromCharCode(65 + idx)}: {opt.label}
                            </span>
                            {isSelected && <CheckCircle2 className="w-4 h-4 text-teal shrink-0" />}
                          </div>
                          <p className="text-xs text-ink mt-1">{opt.description}</p>
                          <p className="text-[11px] text-teal-dark mt-1 font-medium">
                            Impact: {opt.impact_summary}
                          </p>
                        </button>
                      );
                    })}
                  </div>

                  {dec.review_state === 'answered' && (
                    <div className="mt-3 pt-3 border-t border-line flex justify-end">
                      <button
                        type="button"
                        disabled={busyId === dec.id}
                        onClick={() => handleDecision(dec, 'reopen')}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-ink-muted hover:text-navy"
                      >
                        <RotateCcw className="w-3.5 h-3.5" />
                        <span>Reopen decision</span>
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>

            {/* Deliverable Readiness Panels */}
            <div className="lg:col-span-6 flex flex-col gap-4">
              <h2 className="text-sm font-semibold text-navy uppercase tracking-wider">Deliverable Readiness</h2>

              {/* Safe to Start */}
              <div className="bg-confirmed-bg/50 border border-confirmed-border rounded-2xl p-5">
                <div className="flex items-center justify-between mb-3">
                  <span className="inline-flex items-center gap-2 text-sm font-bold text-confirmed-text">
                    <ShieldCheck className="w-4 h-4" />
                    <span>Safe to Start ({ws.safe_core.length})</span>
                  </span>
                  <span className="text-[11px] text-confirmed-text/80 font-medium">Common to all valid workflows</span>
                </div>
                <div className="flex flex-col gap-2.5">
                  {ws.safe_core.map((dl) => (
                    <motion.div
                      key={dl.id}
                      layout
                      className="bg-surface border border-confirmed-border rounded-xl p-3.5 shadow-sm"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-navy">{dl.name}</span>
                        <StatusBadge variant="safe" />
                      </div>
                      <p className="text-xs text-ink-muted mt-1">{dl.description}</p>
                      {dl.active_workflow_note && (
                        <div className="mt-2 text-[11px] font-medium text-teal-dark bg-teal-tint border border-teal-border rounded-md px-2.5 py-1.5">
                          {dl.active_workflow_note}
                        </div>
                      )}
                    </motion.div>
                  ))}
                  {ws.safe_core.length === 0 && (
                    <div className="text-xs text-confirmed-text/80 py-2">No deliverables currently cleared.</div>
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
                  <span className="text-[11px] text-missing-text/80 font-medium">Blocked by verified rules</span>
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
                        <StatusBadge variant="on_hold" />
                      </div>
                      <p className="text-xs text-ink-muted mt-1">{dl.description}</p>
                      {dl.blocked_reason && (
                        <p className="text-xs text-missing-text font-medium mt-2">{dl.blocked_reason}</p>
                      )}
                    </motion.div>
                  ))}
                  {ws.on_hold.length === 0 && (
                    <div className="bg-surface border border-confirmed-border rounded-xl p-3 text-xs text-confirmed-text font-medium flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 shrink-0" />
                      <span>All blocked deliverables have been unlocked.</span>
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
                      <span>Conditional ({ws.conditional.length})</span>
                    </span>
                    <span className="text-[11px] text-unclear-text/85 font-medium">Non-blocking suggestion</span>
                  </div>
                  <div className="flex flex-col gap-2.5">
                    {ws.conditional.map((dl) => (
                      <div key={dl.id} className="bg-surface border border-unclear-border rounded-xl p-3.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-navy">{dl.name}</span>
                          <StatusBadge variant="conditional" />
                        </div>
                        <p className="text-xs text-ink-muted mt-1">{dl.description}</p>
                        {dl.blocked_reason && (
                          <p className="text-xs text-unclear-text font-medium mt-2">{dl.blocked_reason}</p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
