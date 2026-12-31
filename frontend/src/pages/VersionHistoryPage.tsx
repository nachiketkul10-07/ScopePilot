import { useCallback, useEffect, useState } from 'react';
import { History, Layers, ShieldCheck } from 'lucide-react';
import { api } from '../lib/api';
import type { AuditEvent, ScopeVersion } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';
import { useWorkspace } from '../context/WorkspaceContext';

export function VersionHistoryPage() {
  const { activeRequest } = useWorkspace();
  const [versions, setVersions] = useState<ScopeVersion[]>([]);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [selectedVerId, setSelectedVerId] = useState<string | null>(null);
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
    } finally {
      setLoading(false);
    }
  }, [activeRequest, selectedVerId]);

  useEffect(() => {
    loadHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeRequest?.id]);

  const selectedVersion = versions.find((v) => v.id === selectedVerId) || null;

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
          <div className="p-8 text-center text-sm text-ink-muted">Loading version history...</div>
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
