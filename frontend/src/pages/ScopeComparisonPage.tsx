import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Check,
  Clock,
  GitCompare,
  Layers,
  Loader2,
  Sparkles,
  X,
} from 'lucide-react';
import { api } from '../lib/api';
import type { ScopeChange, ScopeVersion } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';
import { useWorkspace } from '../context/WorkspaceContext';

const SAMPLE_FOLLOWUP = 'Please also add home delivery.';

export function ScopeComparisonPage() {
  const { activeRequest, refreshWorkspace, pushToast } = useWorkspace();
  const [versions, setVersions] = useState<ScopeVersion[]>([]);
  const [changes, setChanges] = useState<ScopeChange[]>([]);
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [comparing, setComparing] = useState(false);
  const [applying, setApplying] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rationaleMap, setRationaleMap] = useState<Record<string, string>>({});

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
        rationale: rationaleMap[ch.id] || undefined,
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
      await refreshWorkspace(activeRequest.id);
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
          <h1 className="text-2xl font-bold text-navy tracking-tight">Scope Comparison</h1>
          <p className="text-sm text-ink-muted mt-0.5">
            Compare follow-up client requests against the approved baseline. Baselines are never modified silently.
          </p>
        </div>
        <Link
          to="/app/versions"
          className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-line bg-surface text-navy text-xs font-semibold hover:bg-canvas shrink-0"
        >
          <span>Version History</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </Link>
      </div>

      {loading ? (
        <div className="bg-surface border border-line rounded-xl p-10 text-center text-sm text-ink-muted">
          Loading approved baseline...
        </div>
      ) : !latestBaseline ? (
        <div className="bg-surface border border-line rounded-2xl p-8 text-center max-w-xl mx-auto">
          <Layers className="w-8 h-8 text-teal mx-auto mb-3" />
          <h2 className="text-lg font-bold text-navy">Approve a Baseline First</h2>
          <p className="text-sm text-ink-muted mt-1 mb-5">
            Scope comparison requires an approved baseline snapshot so changes can be accurately tracked without overwriting prior agreements.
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
                <span>Use “home delivery” follow-up</span>
              </button>
            </div>
            <textarea
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              rows={3}
              placeholder="Paste a new client message (e.g. Please also add home delivery.)"
              className="w-full p-3 rounded-xl border border-line bg-canvas font-serif text-base text-navy focus:bg-white focus:border-teal"
            />
            <div className="flex justify-end">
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
          {unappliedAccepted.length > 0 && (
            <div className="bg-teal-tint border border-teal rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="text-xs text-navy">
                <strong>{unappliedAccepted.length} accepted change(s)</strong> ready to apply as a new immutable version (<strong>v{latestBaseline.number + 1}</strong>).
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
          )}

          {/* Diff Cards */}
          <div className="flex flex-col gap-3">
            {changes.length === 0 ? (
              <div className="bg-surface border border-line rounded-xl p-8 text-center text-sm text-ink-muted">
                No follow-up messages compared yet. Paste a client message above to inspect proposed changes.
              </div>
            ) : (
              changes.map((ch) => (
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
                    <StatusBadge variant={ch.verdict} />
                  </div>

                  <h3 className="text-base font-bold text-navy">{ch.title}</h3>
                  <p className="text-xs text-ink-muted mt-1">{ch.description}</p>

                  {ch.evidence?.quote && (
                    <div className="mt-2.5 p-2.5 rounded-lg bg-canvas border border-line text-xs font-serif italic text-navy">
                      Source quote: “{ch.evidence.quote}”
                    </div>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-3 text-xs">
                    <div className="p-2.5 rounded-lg bg-canvas border border-line">
                      <span className="font-mono text-[10px] text-ink-muted block mb-0.5">BASELINE</span>
                      <span className="text-ink">{ch.before_text || '—'}</span>
                    </div>
                    <div className="p-2.5 rounded-lg bg-teal-tint/40 border border-teal-border">
                      <span className="font-mono text-[10px] text-teal-dark block mb-0.5">PROPOSED</span>
                      <span className="text-navy font-medium">{ch.after_text || '—'}</span>
                    </div>
                  </div>

                  {ch.kind !== 'unchanged' && !ch.applied_in_version && (
                    <div className="mt-4 pt-3 border-t border-line flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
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
              ))
            )}
          </div>
        </>
      )}
    </div>
  );
}
