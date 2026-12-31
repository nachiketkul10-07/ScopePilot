import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  Copy,
  FileCheck2,
  Loader2,
  Printer,
  ShieldCheck,
} from 'lucide-react';
import { api } from '../lib/api';
import type { BriefData } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';
import { useWorkspace } from '../context/WorkspaceContext';

export function ProjectBriefPage() {
  const { activeRequest, refreshWorkspace, pushToast } = useWorkspace();
  const [brief, setBrief] = useState<BriefData | null>(null);
  const [objective, setObjective] = useState('');
  const [assumptionsText, setAssumptionsText] = useState('');
  const [title, setTitle] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [approving, setApproving] = useState(false);
  const [copiedMd, setCopiedMd] = useState(false);

  const loadBrief = useCallback(async () => {
    if (!activeRequest) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.getBrief(activeRequest.id);
      setBrief(data);
      setObjective(data.objective);
      setAssumptionsText(data.assumptions.join('\n'));
      setTitle(`Scope Baseline v${(data.latest_version_number || 0) + 1}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load brief.');
    } finally {
      setLoading(false);
    }
  }, [activeRequest]);

  useEffect(() => {
    loadBrief();
  }, [loadBrief]);

  const handleApprove = async () => {
    if (!activeRequest) return;
    setApproving(true);
    try {
      const ver = await api.approveBaseline(activeRequest.id, {
        title: title.trim() || undefined,
        objective: objective.trim() || undefined,
        assumptions: assumptionsText
          .split('\n')
          .map((s) => s.trim())
          .filter(Boolean),
        confirm: true,
      });
      setConfirmOpen(false);
      await refreshWorkspace(activeRequest.id);
      await loadBrief();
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
      ...brief.constraints.map((c) => `- **${c.code}:** ${c.statement}`),
      ...brief.non_functional_requirements.map((nf) => `- **${nf.label}:** ${nf.value}`),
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
      '## Unresolved / To Be Confirmed',
      ...(brief.unresolved_questions.length
        ? brief.unresolved_questions.map((q) => `- **${q.code}:** ${q.question} *(To be confirmed)*`)
        : ['- None remaining.']),
      '',
      '## Acceptance Criteria',
      ...brief.acceptance_criteria.map(
        (ac, i) =>
          `- **${ac.finding_code || `AC-${i + 1}`}:** Given ${ac.given_text}, when ${ac.when_text}, then ${ac.then_text}.`,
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

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <h1 className="text-2xl font-bold text-navy tracking-tight">Project Brief</h1>
            {brief?.latest_version_number && (
              <StatusBadge variant="approved" labelOverride={`Approved v${brief.latest_version_number}`} />
            )}
          </div>
          <p className="text-sm text-ink-muted">
            Edit scope summary and assumptions before explicit human approval. Unsupported items remain clearly marked “To be confirmed”.
          </p>
        </div>

        <div className="no-print flex flex-wrap items-center gap-2 shrink-0">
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

      {loading || !brief ? (
        <div className="bg-surface border border-line rounded-xl p-10 text-center text-sm text-ink-muted">
          Building evidence-backed project brief...
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Main editable brief sheet */}
          <div className="lg:col-span-8 bg-surface border border-line rounded-2xl p-6 shadow-card flex flex-col gap-6">
            <div>
              <label htmlFor="brief-objective" className="block text-xs font-semibold uppercase tracking-wider text-teal-dark mb-1.5">
                Project Objective
              </label>
              <textarea
                id="brief-objective"
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                rows={2}
                className="w-full p-3 rounded-xl border border-line bg-canvas text-sm text-navy font-medium focus:bg-white focus:border-teal"
              />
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
                          title={`Jump to ${item.code} in Evidence Review`}
                        >
                          {item.code}
                        </Link>
                        {item.raw_statement}
                      </div>
                      {item.quote && (
                        <div className="text-xs font-serif italic text-ink-muted mt-0.5">Source: “{item.quote}”</div>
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
                  {brief.functional_requirements.map((r) => (
                    <li key={r.id} className="p-2.5 rounded-lg bg-canvas border border-line">
                      <Link
                        to={`/app/evidence?highlight=${encodeURIComponent(r.code)}`}
                        className="font-mono text-[10px] font-semibold text-teal hover:underline mr-1.5"
                      >
                        {r.code}
                      </Link>
                      <span>{r.statement}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h2 className="text-xs font-semibold uppercase tracking-wider text-navy mb-2">Constraints &amp; Non-Functional</h2>
                <ul className="space-y-1.5 text-xs text-ink">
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
                  {brief.non_functional_requirements.map((nf) => (
                    <li key={nf.label} className="p-2.5 rounded-lg bg-canvas border border-line">
                      <strong className="text-navy">{nf.label}:</strong> {nf.value}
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
                className="w-full p-3 rounded-xl border border-line bg-canvas text-xs leading-relaxed text-navy focus:bg-white focus:border-teal"
              />
            </div>

            {/* Acceptance Criteria (Given-When-Then) */}
            <div>
              <h2 className="text-xs font-semibold uppercase tracking-wider text-navy mb-2.5">
                Acceptance Criteria (Grounded Given–When–Then)
              </h2>
              <div className="flex flex-col gap-2.5">
                {brief.acceptance_criteria.map((ac, idx) => (
                  <div key={idx} className="p-3.5 rounded-xl bg-canvas border border-line text-xs flex flex-col gap-1">
                    <div className="flex items-center justify-between mb-1">
                      {ac.finding_code ? (
                        <Link
                          to={`/app/evidence?highlight=${encodeURIComponent(ac.finding_code)}`}
                          className="font-mono text-[10px] font-semibold text-teal hover:underline"
                        >
                          {ac.finding_code}
                        </Link>
                      ) : (
                        <span className="font-mono text-[10px] font-semibold text-teal-dark">
                          AC-{idx + 1}
                        </span>
                      )}
                      <StatusBadge variant={ac.status === 'confirmed' ? 'confirmed' : 'to_be_confirmed'} />
                    </div>
                    <div><strong className="text-navy">Given:</strong> {ac.given_text}</div>
                    <div><strong className="text-navy">When:</strong> {ac.when_text}</div>
                    <div><strong className="text-navy">Then:</strong> {ac.then_text}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Right sidebar summary */}
          <div className="lg:col-span-4 flex flex-col gap-4">
            <div className="bg-surface border border-line rounded-2xl p-5 shadow-card">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-navy mb-3">Decisions</h2>
              <div className="flex flex-col gap-2.5">
                {brief.decisions.map((d) => (
                  <div key={d.id} className="p-3 rounded-xl bg-canvas border border-line text-xs">
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-mono text-[10px] font-semibold text-teal-dark">{d.code}</span>
                      <StatusBadge variant={d.review_state} />
                    </div>
                    <div className="font-semibold text-navy">{d.question}</div>
                    <div className="text-ink-muted mt-1">Choice: <strong className="text-navy">{d.answer_label}</strong></div>
                  </div>
                ))}
              </div>
            </div>

            <div className="bg-surface border border-line rounded-2xl p-5 shadow-card">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-unclear-text mb-3 flex items-center gap-1.5">
                <AlertTriangle className="w-3.5 h-3.5" />
                <span>Unresolved / To Be Confirmed ({brief.open_item_count})</span>
              </h2>
              <div className="flex flex-col gap-2">
                {brief.unresolved_questions.map((q) => (
                  <div key={`${q.code}-${q.id}`} className="p-2.5 rounded-lg bg-unclear-bg/60 border border-unclear-border text-xs">
                    <div className="font-semibold text-navy">{q.question}</div>
                    <div className="text-[11px] text-unclear-text mt-0.5">{q.status}</div>
                  </div>
                ))}
                {brief.unresolved_questions.length === 0 && (
                  <div className="text-xs text-confirmed-text flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4" />
                    <span>All items resolved!</span>
                  </div>
                )}
              </div>
            </div>

            <div className="bg-surface border border-line rounded-2xl p-5 shadow-card">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-navy mb-3">Deliverables</h2>
              <div className="flex flex-col gap-2">
                {brief.deliverables.map((dl) => (
                  <div key={dl.id} className="flex items-center justify-between gap-2 text-xs py-1.5 border-b border-line last:border-0">
                    <span className="font-medium text-navy">{dl.name}</span>
                    <StatusBadge variant={dl.readiness} />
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
