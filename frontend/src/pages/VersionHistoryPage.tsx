import { useCallback, useEffect, useMemo, useState } from 'react';
import { GitCompare, History, Layers, ShieldCheck } from 'lucide-react';
import { api } from '../lib/api';
import type { AuditEvent, ScopeVersion } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';
import { SkeletonList } from '../components/Skeleton';
import { useWorkspace } from '../context/WorkspaceContext';

export function VersionHistoryPage() {
  const { activeRequest } = useWorkspace();
  const [versions, setVersions] = useState<ScopeVersion[]>([]);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [selectedVerId, setSelectedVerId] = useState<string | null>(null);
  const [baseVerId, setBaseVerId] = useState<string | null>(null);
  const [compareVerId, setCompareVerId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadHistory = useCallback(async () => {
    if (!activeRequest) return;
    setLoading(true);
    try {
      const [vers, aud] = await Promise.all([
        api.listVersions(activeRequest.id),
        api.listAudit(activeRequest.id),
      ]);
      setVersions(vers);
      setEvents(aud);
      if (vers.length > 0 && !selectedVerId) {
        setSelectedVerId(vers[0].id);
      }
      if (vers.length >= 2) {
        setCompareVerId((prev) => prev || vers[0].id);
        setBaseVerId((prev) => prev || vers[1].id);
      }
    } finally {
      setLoading(false);
    }
  }, [activeRequest, selectedVerId]);

  useEffect(() => {
    loadHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeRequest?.id]);

  const selectedVersion = versions.find((v) => v.id === selectedVerId) || null;
  const baseVersion = versions.find((v) => v.id === baseVerId) || null;
  const compareVersion = versions.find((v) => v.id === compareVerId) || null;

  const sideBySideDiff = useMemo(() => {
    if (!baseVersion || !compareVersion) return null;
    const baseReqs = baseVersion.items?.confirmed_requirements || [];
    const compReqs = compareVersion.items?.confirmed_requirements || [];
    const baseKeys = new Set(baseReqs.map((r) => (r.raw_statement || r.statement).trim().toLowerCase()));
    const compKeys = new Set(compReqs.map((r) => (r.raw_statement || r.statement).trim().toLowerCase()));

    const removed = baseReqs.filter((r) => !compKeys.has((r.raw_statement || r.statement).trim().toLowerCase()));
    const added = compReqs.filter((r) => !baseKeys.has((r.raw_statement || r.statement).trim().toLowerCase()));
    const unchanged = compReqs.filter((r) => baseKeys.has((r.raw_statement || r.statement).trim().toLowerCase()));
    return { added, removed, unchanged };
  }, [baseVersion, compareVersion]);

  if (!activeRequest) {
    return <div className="p-10 text-center text-sm text-ink-muted">Select a project to view version history.</div>;
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold text-navy tracking-tight">Version History &amp; Audit Log</h1>
        <p className="text-sm text-ink-muted mt-0.5">
          Every approved baseline and recorded human decision is preserved chronologically and immutably.
        </p>
      </div>

      {/* Approved Baseline Versions Table */}
      <div className="bg-surface border border-line rounded-2xl shadow-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-line flex items-center justify-between">
          <span className="inline-flex items-center gap-2 text-sm font-semibold text-navy">
            <Layers className="w-4 h-4 text-teal" />
            <span>Scope Baseline Versions</span>
          </span>
          <span className="font-mono text-xs text-ink-muted">{versions.length} version(s)</span>
        </div>

        {loading ? (
          <div className="p-5">
            <SkeletonList rows={3} />
          </div>
        ) : versions.length === 0 ? (
          <div className="p-8 text-center text-sm text-ink-muted">
            No baselines approved yet. Approve the Project Brief to create Baseline v1.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="bg-canvas border-b border-line text-ink-muted uppercase tracking-wider text-[10px]">
                  <th className="py-3 px-4 font-semibold">Version</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold">Approver</th>
                  <th className="py-3 px-4 font-semibold">Timestamp</th>
                  <th className="py-3 px-4 font-semibold">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {versions.map((v) => (
                  <tr
                    key={v.id}
                    onClick={() => setSelectedVerId(v.id)}
                    className={`cursor-pointer transition-colors ${
                      selectedVerId === v.id ? 'bg-teal-tint/50' : 'hover:bg-canvas'
                    }`}
                  >
                    <td className="py-3 px-4 font-mono font-semibold text-navy">v{v.number}.0</td>
                    <td className="py-3 px-4">
                      <StatusBadge variant={v.status} />
                    </td>
                    <td className="py-3 px-4 font-medium text-navy">{v.approver_name}</td>
                    <td className="py-3 px-4 text-ink-muted font-mono">
                      {new Date(v.approved_at).toLocaleString()}
                    </td>
                    <td className="py-3 px-4 text-ink max-w-md">{v.summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Side-by-Side Version Diff (when >= 2 versions exist) */}
      {versions.length >= 2 && baseVersion && compareVersion && sideBySideDiff && (
        <div className="bg-surface border border-line rounded-2xl p-5 shadow-card flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-line">
            <div className="flex items-center gap-2">
              <GitCompare className="w-4 h-4 text-teal" />
              <h2 className="text-sm font-bold text-navy">Side-by-Side Version Diff</h2>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <select
                aria-label="Select base version"
                value={baseVerId || ''}
                onChange={(e) => setBaseVerId(e.target.value)}
                className="h-8 px-2.5 rounded-lg border border-line bg-canvas font-mono text-navy"
              >
                {versions.map((v) => (
                  <option key={v.id} value={v.id}>
                    Base: v{v.number}.0 ({v.status})
                  </option>
                ))}
              </select>
              <span className="text-ink-muted font-semibold">vs</span>
              <select
                aria-label="Select compare version"
                value={compareVerId || ''}
                onChange={(e) => setCompareVerId(e.target.value)}
                className="h-8 px-2.5 rounded-lg border border-line bg-canvas font-mono text-navy"
              >
                {versions.map((v) => (
                  <option key={v.id} value={v.id}>
                    Compare: v{v.number}.0 ({v.status})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            {/* Base column (removed highlighted) */}
            <div className="rounded-xl border border-line bg-canvas p-4 flex flex-col gap-2">
              <div className="flex items-center justify-between mb-1">
                <span className="font-mono font-bold text-navy">v{baseVersion.number}.0 · Base</span>
                <span className="text-[11px] font-semibold text-missing-text">
                  {sideBySideDiff.removed.length} removed
                </span>
              </div>
              {sideBySideDiff.removed.map((r, i) => (
                <div key={`rem-${i}`} className="p-2.5 rounded-lg bg-missing-bg border border-missing-border text-missing-text">
                  <span className="font-mono font-bold mr-1.5">−</span>
                  <span>{r.raw_statement || r.statement}</span>
                </div>
              ))}
              {sideBySideDiff.unchanged.map((r, i) => (
                <div key={`ub-${i}`} className="p-2.5 rounded-lg bg-surface border border-line text-ink">
                  <span className="font-mono text-ink-muted mr-1.5">{r.code}</span>
                  <span>{r.raw_statement || r.statement}</span>
                </div>
              ))}
            </div>

            {/* Compare column (added highlighted) */}
            <div className="rounded-xl border border-teal-border bg-teal-tint/40 p-4 flex flex-col gap-2">
              <div className="flex items-center justify-between mb-1">
                <span className="font-mono font-bold text-navy">v{compareVersion.number}.0 · Target</span>
                <span className="text-[11px] font-semibold text-confirmed-text">
                  {sideBySideDiff.added.length} added
                </span>
              </div>
              {sideBySideDiff.added.map((r, i) => (
                <div key={`add-${i}`} className="p-2.5 rounded-lg bg-confirmed-bg border border-confirmed-border text-confirmed-text font-medium">
                  <span className="font-mono font-bold mr-1.5">+</span>
                  <span>{r.raw_statement || r.statement}</span>
                </div>
              ))}
              {sideBySideDiff.unchanged.map((r, i) => (
                <div key={`uc-${i}`} className="p-2.5 rounded-lg bg-surface border border-line text-ink">
                  <span className="font-mono text-ink-muted mr-1.5">{r.code}</span>
                  <span>{r.raw_statement || r.statement}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Selected Version Snapshot */}
      {selectedVersion && (
        <div className="bg-surface border border-line rounded-2xl p-5 shadow-card flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-teal" />
              <h2 className="text-sm font-bold text-navy">
                Snapshot: {selectedVersion.title} (v{selectedVersion.number}.0)
              </h2>
            </div>
            <StatusBadge variant={selectedVersion.status} />
          </div>
          {selectedVersion.items?.objective && (
            <p className="text-xs text-ink">
              <strong className="text-navy">Objective:</strong> {selectedVersion.items.objective}
            </p>
          )}
          {selectedVersion.items?.applied_changes && selectedVersion.items.applied_changes.length > 0 && (
            <div className="p-3 rounded-xl bg-teal-tint/60 border border-teal-border text-xs">
              <strong className="text-teal-dark block mb-1">Changes applied in this version:</strong>
              <ul className="space-y-0.5 text-navy">
                {selectedVersion.items.applied_changes.map((chg, i) => (
                  <li key={i}>• {chg}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="text-xs text-ink-muted">
            {selectedVersion.items?.confirmed_requirements?.length || 0} confirmed requirement(s) captured in this immutable snapshot.
          </div>
        </div>
      )}

      {/* Real Audit Events Table */}
      <div className="bg-surface border border-line rounded-2xl shadow-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-line flex items-center justify-between">
          <span className="inline-flex items-center gap-2 text-sm font-semibold text-navy">
            <History className="w-4 h-4 text-teal" />
            <span>Audit Event Log</span>
          </span>
          <span className="font-mono text-xs text-ink-muted">{events.length} event(s)</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-canvas border-b border-line text-ink-muted uppercase tracking-wider text-[10px]">
                <th className="py-2.5 px-4 font-semibold">Action</th>
                <th className="py-2.5 px-4 font-semibold">Entity</th>
                <th className="py-2.5 px-4 font-semibold">Summary</th>
                <th className="py-2.5 px-4 font-semibold">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {events.map((ev) => (
                <tr key={ev.id} className="hover:bg-canvas/70">
                  <td className="py-2.5 px-4 font-mono text-[11px] font-semibold text-teal-dark whitespace-nowrap">
                    {ev.action}
                  </td>
                  <td className="py-2.5 px-4 text-ink-muted capitalize">{ev.entity.replace('_', ' ')}</td>
                  <td className="py-2.5 px-4 text-navy">{ev.summary}</td>
                  <td className="py-2.5 px-4 font-mono text-ink-muted whitespace-nowrap">
                    {new Date(ev.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
              {events.length === 0 && (
                <tr>
                  <td colSpan={4} className="py-6 text-center text-ink-muted">No audit events recorded yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
