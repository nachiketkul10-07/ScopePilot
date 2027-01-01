import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  CheckCircle2,
  CircleSlash,
  FileCheck2,
  FilePlus2,
  GitBranch,
  GitCompare,
  Loader2,
  Quote,
  RotateCcw,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import { api } from '../lib/api';
import type { AlignmentSession, Finding, RequestSummary } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';
import { SkeletonOverview } from '../components/Skeleton';
import { useWorkspace } from '../context/WorkspaceContext';
import { computeReadinessReport } from '../features/readiness/readinessMetrics';
import { ScopeReadinessWidget } from '../features/readiness/ScopeReadinessWidget';

export function OverviewPage() {
  const { activeRequest, requests, loading, error, selectRequest, refreshWorkspace, resetDemoProject, pushToast } = useWorkspace();
  const [deleteTarget, setDeleteTarget] = useState<RequestSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [readinessFindings, setReadinessFindings] = useState<Finding[] | null>(null);
  const [readinessAlignment, setReadinessAlignment] = useState<AlignmentSession | null>(null);

  useEffect(() => {
    if (!activeRequest) {
      setReadinessFindings(null);
      setReadinessAlignment(null);
      return;
    }
    let cancelled = false;
    Promise.all([
      api.listFindings(activeRequest.id).catch(() => null),
      api.getAlignment(activeRequest.id).then((res) => res.session).catch(() => null),
    ]).then(([f, a]) => {
      if (cancelled) return;
      setReadinessFindings(f);
      setReadinessAlignment(a);
    });
    return () => {
      cancelled = true;
    };
  }, [activeRequest?.id, activeRequest?.counts.findings_total, activeRequest?.counts.open_decisions]);

  const readinessReport = useMemo(
    () => (activeRequest ? computeReadinessReport(activeRequest, readinessFindings, readinessAlignment) : null),
    [activeRequest, readinessFindings, readinessAlignment],
  );

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await api.deleteRequest(deleteTarget.id);
      const deletedTitle = deleteTarget.title;
      setDeleteTarget(null);
      await refreshWorkspace();
      pushToast('success', `Deleted "${deletedTitle}".`);
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Failed to delete project.');
    } finally {
      setDeleting(false);
    }
  };

  if (loading && !activeRequest) {
    return <SkeletonOverview />;
  }

  if (error) {
    return (
      <div className="bg-missing-bg border border-missing-border rounded-xl p-6 text-missing-text">
        <div className="font-semibold text-sm">Could not load workspace</div>
        <p className="text-xs mt-1">{error}</p>
      </div>
    );
  }

  if (!activeRequest) {
    return (
      <div className="bg-surface border border-line rounded-2xl p-10 text-center max-w-lg mx-auto">
        <FilePlus2 className="w-8 h-8 text-teal mx-auto mb-3" />
        <h2 className="text-lg font-semibold text-navy">No projects yet</h2>
        <p className="text-sm text-ink-muted mt-1 mb-5">Paste a client conversation to extract evidence-backed requirements.</p>
        <Link
          to="/app/new"
          className="btn-primary-gradient inline-flex items-center gap-2 h-10 px-5 rounded-lg text-white text-sm font-semibold"
        >
          <span>Analyse a Client Request</span>
          <ArrowRight className="w-4 h-4" />
        </Link>
      </div>
    );
  }

  const c = activeRequest.counts;
  const kpis = [
    {
      label: 'Confirmed Requirements',
      value: c.confirmed,
      sub: `${c.unclear} unclear · ${c.missing} missing`,
      icon: CheckCircle2,
      color: 'text-confirmed',
      bg: 'bg-confirmed-bg',
      to: '/app/evidence',
    },
    {
      label: 'Unresolved Decisions',
      value: c.open_decisions,
      sub: `of ${c.decisions_total} total decisions`,
      icon: GitBranch,
      color: 'text-unclear',
      bg: 'bg-unclear-bg',
      to: '/app/decisions',
    },
    {
      label: 'Safe-to-Start Work',
      value: c.safe_deliverables,
      sub: `${c.conditional_deliverables} conditional`,
      icon: ShieldCheck,
      color: 'text-teal',
      bg: 'bg-teal-tint',
      to: '/app/decisions',
    },
    {
      label: 'Blocked Deliverables',
      value: c.blocked_deliverables,
      sub: c.blocked_deliverables > 0 ? 'Waiting on open decision' : 'Nothing blocked',
      icon: CircleSlash,
      color: 'text-missing',
      bg: 'bg-missing-bg',
      to: '/app/decisions',
    },
  ];

  return (
    <div className="flex flex-col gap-6">
      {/* Header banner */}
      <div className="bg-surface border border-line rounded-2xl p-6 shadow-card flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-2">
            <StatusBadge
              variant={activeRequest.latest_version_number ? 'approved' : 'open'}
              labelOverride={
                activeRequest.latest_version_number
                  ? `Baseline v${activeRequest.latest_version_number}`
                  : 'Draft · In Review'
              }
            />
            <span className="font-mono text-[11px] text-ink-muted bg-canvas border border-line px-2 py-0.5 rounded">
              Engine: {activeRequest.engine_label}
            </span>
          </div>
          <h1 className="text-2xl font-bold text-navy tracking-tight truncate">{activeRequest.title}</h1>
          <p className="text-sm text-ink-muted mt-1 font-serif line-clamp-2">
            “{activeRequest.original_text}”
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          {activeRequest.is_demo && (
            <button
              type="button"
              onClick={resetDemoProject}
              className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-line bg-surface text-ink-muted hover:text-navy hover:bg-canvas text-xs font-semibold transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset Demo</span>
            </button>
          )}
          <Link
            to="/app/new"
            className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-line bg-surface text-navy hover:bg-canvas text-xs font-semibold transition-colors"
          >
            <FilePlus2 className="w-3.5 h-3.5" />
            <span>New Analysis</span>
          </Link>
          <Link
            to="/app/evidence"
            className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold shadow-sm"
          >
            <span>Review Evidence</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {/* Scope Readiness Gauge & Risk Breakdown */}
      {readinessReport && <ScopeReadinessWidget report={readinessReport} />}

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Link
              key={k.label}
              to={k.to}
              className="bg-surface border border-line rounded-xl p-5 shadow-card hover:border-teal transition-all group flex flex-col gap-3"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-ink-muted">{k.label}</span>
                <span className={`w-8 h-8 rounded-lg ${k.bg} ${k.color} flex items-center justify-center`}>
                  <Icon className="w-4 h-4" />
                </span>
              </div>
              <div className="text-3xl font-bold text-navy tracking-tight">{k.value}</div>
              <div className="text-xs text-ink-muted flex items-center justify-between">
                <span>{k.sub}</span>
                <ArrowRight className="w-3.5 h-3.5 opacity-0 group-hover:opacity-100 text-teal transition-opacity" />
              </div>
            </Link>
          );
        })}
      </div>

      {/* Quick Workflow Cards + Recent Analyses */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 bg-surface border border-line rounded-2xl p-6 shadow-card">
          <h2 className="text-base font-semibold text-navy mb-4">Project Workflow Status</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {[
              {
                to: '/app/evidence',
                icon: Quote,
                title: 'Evidence Review',
                desc: `${c.findings_total} extracted items linked to verbatim source quotes.`,
              },
              {
                to: '/app/decisions',
                icon: GitBranch,
                title: 'Decision Workspace',
                desc: `${c.open_decisions} open decision(s) controlling deliverable readiness.`,
              },
              {
                to: '/app/brief',
                icon: FileCheck2,
                title: 'Project Brief',
                desc: activeRequest.latest_version_number
                  ? `Baseline v${activeRequest.latest_version_number} approved and immutable.`
                  : 'Ready for review and explicit human approval.',
              },
              {
                to: '/app/compare',
                icon: GitCompare,
                title: 'Scope Comparison',
                desc:
                  c.scope_changes > 0
                    ? `${c.scope_changes} change(s) logged (${c.pending_changes} pending).`
                    : 'Compare new client messages against an approved baseline.',
              },
            ].map((card) => {
              const Icon = card.icon;
              return (
                <Link
                  key={card.to}
                  to={card.to}
                  className="p-4 rounded-xl border border-line bg-canvas hover:bg-surface hover:border-teal transition-all flex items-start gap-3"
                >
                  <span className="w-9 h-9 rounded-lg bg-teal-tint text-teal-dark flex items-center justify-center shrink-0">
                    <Icon className="w-4 h-4" />
                  </span>
                  <div className="min-w-0">
                    <div className="text-sm font-semibold text-navy">{card.title}</div>
                    <p className="text-xs text-ink-muted mt-0.5 leading-relaxed">{card.desc}</p>
                  </div>
                </Link>
              );
            })}
          </div>
        </div>

        <div className="lg:col-span-5 bg-surface border border-line rounded-2xl p-6 shadow-card">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-navy">Recent Analyses</h2>
            <span className="text-xs font-mono text-ink-muted">{requests.length} total</span>
          </div>
          <div className="flex flex-col gap-2.5">
            {requests.map((r) => (
              <div
                key={r.id}
                onClick={() => selectRequest(r.id)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    selectRequest(r.id);
                  }
                }}
                className={`text-left p-3.5 rounded-xl border transition-all cursor-pointer ${
                  r.id === activeRequest.id
                    ? 'border-teal bg-teal-tint/50'
                    : 'border-line bg-canvas hover:bg-surface'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-navy truncate">{r.title}</span>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <StatusBadge
                      variant={r.latest_version_number ? 'approved' : 'suggested'}
                      labelOverride={r.latest_version_number ? `v${r.latest_version_number}` : 'Draft'}
                    />
                    {!r.is_demo && (
                      <button
                        type="button"
                        aria-label={`Delete ${r.title}`}
                        title="Delete request"
                        onClick={(e) => {
                          e.stopPropagation();
                          setDeleteTarget(r);
                        }}
                        className="p-1 rounded-md text-ink-muted hover:text-missing hover:bg-missing-bg transition-colors"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
                <div className="text-[11px] text-ink-muted mt-1 flex items-center gap-2 font-mono">
                  <span>{r.profile || 'general'}</span>
                  <span>·</span>
                  <span>{r.counts.confirmed} confirmed</span>
                  <span>·</span>
                  <span>{r.counts.open_decisions} open</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Confirm Delete Project Modal */}
      {deleteTarget && (
        <div className="fixed inset-0 z-50 bg-navy/50 flex items-center justify-center p-4">
          <div className="bg-surface border border-line rounded-2xl max-w-md w-full p-6 shadow-elevated flex flex-col gap-4">
            <div className="flex items-center gap-2.5">
              <span className="w-9 h-9 rounded-lg bg-missing-bg text-missing-text flex items-center justify-center shrink-0">
                <Trash2 className="w-4 h-4" />
              </span>
              <div>
                <h3 className="text-base font-bold text-navy">Delete Request?</h3>
                <p className="text-xs text-ink-muted">This permanently removes the request and its derived data.</p>
              </div>
            </div>
            <div className="rounded-xl bg-canvas border border-line p-3 text-xs font-semibold text-navy">
              {deleteTarget.title}
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="h-9 px-4 rounded-lg border border-line text-xs font-semibold text-navy hover:bg-canvas"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={handleConfirmDelete}
                className="inline-flex items-center gap-1.5 h-9 px-4 rounded-lg bg-missing text-surface text-xs font-semibold hover:opacity-90 disabled:opacity-60"
              >
                {deleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>Delete Permanently</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
