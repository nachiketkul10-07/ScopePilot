import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  Edit3,
  Flame,
  History,
  Plus,
  Quote,
  RotateCcw,
  ShieldCheck,
  X,
} from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { AuditEvent, Finding } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';
import { SkeletonList } from '../components/Skeleton';
import { useWorkspace } from '../context/WorkspaceContext';
import { computeCoverageHeatmap } from '../features/heatmap/coverageHeatmap';
import { CoverageHeatmapPanel } from '../features/heatmap/CoverageHeatmapPanel';

type FilterTab = 'pending' | 'all' | 'confirmed' | 'unclear' | 'missing' | 'contradiction';

export function EvidenceReviewPage() {
  const { activeRequest, refreshProject, takeFindings, searchQuery, setSearchQuery, pushToast } = useWorkspace();
  const [searchParams] = useSearchParams();
  const highlightCode = searchParams.get('highlight');
  useEffect(() => { if (highlightCode) setSearchQuery(''); }, [highlightCode, setSearchQuery]);
  const cardRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const [findings, setFindings] = useState<Finding[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<FilterTab>('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editStatement, setEditStatement] = useState('');
  const [editExplanation, setEditExplanation] = useState('');
  const [showAddForm, setShowAddForm] = useState(false);
  const [sourceView, setSourceView] = useState<'quote' | 'heatmap'>('quote');
  const [manualForm, setManualForm] = useState({
    type: 'feature',
    status: 'confirmed',
    statement: '',
    explanation: '',
    quote: '',
  });
  const [busyId, setBusyId] = useState<string | null>(null);

  const readSequence = useRef(0);
  const auditSequence = useRef(0);
  const loadAudit = useCallback((id: string) => {
    const sequence = ++auditSequence.current;
    void api.listAudit(id).then(events => {
      if (sequence === auditSequence.current) setAuditEvents(events);
    }).catch(() => {});
  }, []);

  const loadFindings = useCallback(async () => {
    if (!activeRequest) return;
    const sequence = ++readSequence.current;
    setError(null);
    loadAudit(activeRequest.id);
    try {
      const initial = takeFindings(activeRequest.id);
      if (!initial) setLoading(true);
      const data = initial ?? await api.listFindings(activeRequest.id);
      if (sequence !== readSequence.current) return;
      setFindings(data);
      setSelectedId(current => data.some(f => f.id === current) ? current : data[0]?.id ?? null);
    } catch (err) {
      if (sequence === readSequence.current) {
        setError(err instanceof Error ? err.message : 'Could not load findings.');
      }
    } finally {
      if (sequence === readSequence.current) setLoading(false);
    }
  }, [activeRequest?.id, loadAudit, takeFindings]);

  useEffect(() => {
    setFindings([]);
    setAuditEvents([]);
    void loadFindings();
    return () => { readSequence.current++; auditSequence.current++; };
  }, [loadFindings]);

  // Auto-select and scroll to finding linked via ?highlight=E-XX
  useEffect(() => {
    if (!highlightCode || findings.length === 0) return;
    const match = findings.find((f) => f.code.toLowerCase() === highlightCode.toLowerCase());
    if (!match) return;
    setFilter('all');
    setSelectedId(match.id);
    window.setTimeout(() => {
      cardRefs.current[match.id]?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 120);
  }, [highlightCode, findings]);

  const selectedFinding = findings.find((f) => f.id === selectedId) || null;
  const selectedHistory = useMemo(() => {
    if (!selectedFinding) return [];
    return auditEvents.filter(
      (ev) => ev.entity === 'finding' && ev.entity_id === selectedFinding.id,
    );
  }, [auditEvents, selectedFinding]);

  const heatmapSummary = useMemo(
    () => computeCoverageHeatmap(activeRequest?.original_text || '', findings),
    [activeRequest?.original_text, findings],
  );

  const handleAddFromSentence = (sentenceQuote: string) => {
    setManualForm({
      type: 'feature',
      status: 'confirmed',
      statement: '',
      explanation: 'Added from unanalyzed sentence in Coverage Heatmap.',
      quote: sentenceQuote,
    });
    setShowAddForm(true);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return findings.filter((f) => {
      if (filter === 'pending' && f.review_state !== 'suggested') return false;
      if (filter === 'confirmed' && f.status !== 'confirmed') return false;
      if (filter === 'unclear' && f.status !== 'unclear') return false;
      if (filter === 'missing' && f.status !== 'missing') return false;
      if (filter === 'contradiction' && !f.contradiction) return false;
      if (q) {
        const hay = `${f.code} ${f.statement} ${f.explanation || ''} ${f.spans.map((s) => s.quote).join(' ')}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [findings, filter, searchQuery]);

  useEffect(() => {
    if (!filtered.some(f => f.id === selectedId)) setSelectedId(filtered[0]?.id ?? null);
  }, [filtered, selectedId]);

  const handleReviewAction = async (
    finding: Finding,
    action: 'confirm' | 'edit' | 'dismiss' | 'reject' | 'reopen',
  ) => {
    setBusyId(finding.id);
    try {
      const updated = await api.reviewFinding(finding.id, {
        action,
        row_version: finding.row_version,
        ...(action === 'edit'
          ? { statement: editStatement.trim(), explanation: editExplanation.trim() }
          : {}),
      });
      setFindings((prev) => prev.map((f) => (f.id === updated.id ? updated : f)));
      if (action === 'edit') setEditingId(null);
      if (activeRequest) {
        loadAudit(activeRequest.id);
      }
      // Refresh sidebar counts in the background without blocking the Confirm button spinner.
      if (activeRequest) void refreshProject(activeRequest.id).catch(() => {});
      pushToast('success', `${updated.code} marked ${updated.review_state}.`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        pushToast('error', 'This finding was updated elsewhere. Reloading latest state.');
        await loadFindings();
      } else {
        pushToast('error', err instanceof Error ? err.message : 'Action failed.');
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleManualAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeRequest || !manualForm.statement.trim()) return;
    setBusyId('manual');
    try {
      const created = await api.addManualFinding(activeRequest.id, {
        type: manualForm.type,
        status: manualForm.status,
        statement: manualForm.statement.trim(),
        explanation: manualForm.explanation.trim() || undefined,
        quote: manualForm.status === 'missing' ? undefined : manualForm.quote.trim() || undefined,
      });
      setFindings((prev) => [...prev, created]);
      setSelectedId(created.id);
      setManualForm({ type: 'feature', status: 'confirmed', statement: '', explanation: '', quote: '' });
      setShowAddForm(false);
      loadAudit(activeRequest.id);
      void refreshProject(activeRequest.id).catch(() => {});
      pushToast('success', `Added ${created.code} manually.`);
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Could not add finding.');
    } finally {
      setBusyId(null);
    }
  };

  // Keyboard shortcuts: J/K (or ArrowDown/Up) navigate, C confirm, R reject
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return;
      if (e.metaKey || e.ctrlKey || e.altKey || filtered.length === 0) return;

      const key = e.key.toLowerCase();
      const idx = filtered.findIndex((f) => f.id === selectedId);

      if (key === 'j' || e.key === 'ArrowDown') {
        e.preventDefault();
        const next = filtered[idx < filtered.length - 1 ? idx + 1 : 0];
        if (next) {
          setSelectedId(next.id);
          cardRefs.current[next.id]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
      } else if (key === 'k' || e.key === 'ArrowUp') {
        e.preventDefault();
        const prev = filtered[idx > 0 ? idx - 1 : filtered.length - 1];
        if (prev) {
          setSelectedId(prev.id);
          cardRefs.current[prev.id]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
      } else if (idx >= 0 && key === 'c' && selectedFinding && selectedFinding.review_state !== 'confirmed' && !busyId) {
        e.preventDefault();
        handleReviewAction(selectedFinding, 'confirm');
      } else if (idx >= 0 && key === 'r' && selectedFinding && selectedFinding.review_state !== 'rejected' && !busyId) {
        e.preventDefault();
        handleReviewAction(selectedFinding, 'reject');
      }
    };

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filtered, selectedId, selectedFinding, busyId]);

  // Safe plain-text highlighting of verbatim spans inside immutable client message
  const renderHighlightedSource = () => {
    if (!activeRequest) return null;
    const text = activeRequest.original_text;
    const spans = (selectedFinding?.spans || [])
      .filter((sp) => sp.is_valid && sp.start_pos >= 0 && sp.end_pos <= text.length && sp.end_pos > sp.start_pos)
      .sort((a, b) => a.start_pos - b.start_pos);

    if (spans.length === 0) {
      return <span>{text}</span>;
    }

    const parts: React.ReactNode[] = [];
    let cursor = 0;

    spans.forEach((sp, i) => {
      if (sp.start_pos < cursor) return;
      if (sp.start_pos > cursor) {
        parts.push(<span key={`t-${i}`}>{text.slice(cursor, sp.start_pos)}</span>);
      }
      const highlightClass = selectedFinding?.contradiction
        ? i % 2 === 0
          ? 'bg-missing-bg text-missing-text ring-2 ring-missing'
          : 'bg-unclear-bg text-unclear-text ring-2 ring-unclear'
        : selectedFinding?.status === 'confirmed' || selectedFinding?.review_state === 'confirmed'
          ? 'bg-confirmed-bg text-confirmed-text ring-2 ring-confirmed'
          : 'bg-unclear-bg text-unclear-text ring-2 ring-unclear';
      parts.push(
        <mark key={`m-${i}`} className={`rounded px-1 py-0.5 transition-all ${highlightClass}`}>
          {text.slice(sp.start_pos, sp.end_pos)}
        </mark>,
      );
      cursor = sp.end_pos;
    });
    if (cursor < text.length) {
      parts.push(<span key="tail">{text.slice(cursor)}</span>);
    }
    return parts;
  };

  if (!activeRequest) {
    return <div className="p-10 text-center text-sm text-ink-muted">Select a project to review evidence.</div>;
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy tracking-tight">Evidence Review</h1>
          <p className="text-sm text-ink-muted mt-0.5">
            {findings.filter(f => f.review_state !== 'suggested').length} of {findings.length} reviewed · Select a finding to see the client’s exact words.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowAddForm((v) => !v)}
            className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-line bg-surface text-navy text-xs font-semibold hover:bg-canvas"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add Manual Finding</span>
          </button>
          <Link
            to="/app/decisions"
            className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold shadow-sm"
          >
            <span>Decision Workspace</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {showAddForm && (
        <form onSubmit={handleManualAdd} className="bg-surface border border-teal rounded-xl p-5 shadow-card grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="sm:col-span-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-navy">Add Manual Finding</h3>
            <button type="button" onClick={() => setShowAddForm(false)} className="text-ink-muted hover:text-navy">
              <X className="w-4 h-4" />
            </button>
          </div>
          <select
            value={manualForm.type}
            onChange={(e) => setManualForm((p) => ({ ...p, type: e.target.value }))}
            className="h-9 px-2.5 rounded-lg border border-line bg-canvas text-xs text-navy"
          >
            <option value="objective">Objective</option>
            <option value="feature">Feature</option>
            <option value="deliverable">Deliverable</option>
            <option value="constraint">Constraint</option>
            <option value="date">Date / Timeline</option>
            <option value="responsibility">Responsibility</option>
          </select>
          <select
            value={manualForm.status}
            onChange={(e) => setManualForm((p) => ({ ...p, status: e.target.value }))}
            className="h-9 px-2.5 rounded-lg border border-line bg-canvas text-xs text-navy"
          >
            <option value="confirmed">Confirmed</option>
            <option value="unclear">Unclear</option>
            <option value="missing">Missing (no quote)</option>
          </select>
          <input
            type="text"
            required
            placeholder="Requirement statement"
            value={manualForm.statement}
            onChange={(e) => setManualForm((p) => ({ ...p, statement: e.target.value }))}
            className="sm:col-span-2 h-9 px-3 rounded-lg border border-line bg-canvas text-xs text-navy"
          />
          {manualForm.status !== 'missing' && (
            <input
              type="text"
              placeholder="Optional exact quote from source message (must match verbatim)"
              value={manualForm.quote}
              onChange={(e) => setManualForm((p) => ({ ...p, quote: e.target.value }))}
              className="sm:col-span-2 h-9 px-3 rounded-lg border border-line bg-canvas text-xs text-navy"
            />
          )}
          <div className="sm:col-span-2 flex justify-end gap-2">
            <button type="button" onClick={() => setShowAddForm(false)} className="h-8 px-3 rounded-lg border border-line text-xs font-semibold text-navy">
              Cancel
            </button>
            <button type="submit" disabled={busyId === 'manual'} className="btn-primary-gradient h-8 px-4 rounded-lg text-white text-xs font-semibold">
              Save Finding
            </button>
          </div>
        </form>
      )}

      {error && (
        <div className="rounded-xl border border-missing-border bg-missing-bg p-4 text-xs text-missing-text">{error}</div>
      )}

      {/* Split Pane */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Left: Immutable Source Document */}
        <div className="lg:col-span-5 lg:sticky lg:top-20 bg-surface border border-line rounded-2xl p-6 shadow-card flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-line">
            <div className="flex items-center gap-2">
              <Quote className="w-4 h-4 text-teal" />
              <span className="text-xs font-semibold text-navy uppercase tracking-wider">Original Client Message</span>
            </div>
            <div className="flex items-center gap-1.5">
              <div className="inline-flex items-center rounded-lg border border-line bg-canvas p-0.5">
                <button
                  type="button"
                  onClick={() => setSourceView('quote')}
                  className={`px-2 py-0.5 rounded text-[10px] font-semibold transition-colors ${
                    sourceView === 'quote' ? 'bg-navy text-white' : 'text-ink-muted hover:text-navy'
                  }`}
                >
                  Quote
                </button>
                <button
                  type="button"
                  onClick={() => setSourceView('heatmap')}
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold transition-colors ${
                    sourceView === 'heatmap' ? 'bg-teal text-white' : 'text-ink-muted hover:text-navy'
                  }`}
                >
                  <Flame className="w-2.5 h-2.5" />
                  <span>Heatmap</span>
                </button>
              </div>
              <span className="hidden sm:inline-flex items-center gap-1 font-mono text-[10px] text-teal-dark bg-teal-tint px-2 py-0.5 rounded border border-teal-border">
                <ShieldCheck className="w-3 h-3" />
                <span>VERBATIM</span>
              </span>
            </div>
          </div>

          {sourceView === 'heatmap' ? (
            <CoverageHeatmapPanel
              summary={heatmapSummary}
              selectedFindingId={selectedId}
              onSelectFinding={(fid) => {
                setFilter('all');
                setSelectedId(fid);
                cardRefs.current[fid]?.scrollIntoView({ behavior: 'smooth', block: 'center' });
              }}
              onAddFromSentence={handleAddFromSentence}
            />
          ) : (
            <p className="font-serif text-[17px] leading-[1.8] text-navy whitespace-pre-wrap">
              “{renderHighlightedSource()}”
            </p>
          )}

          <div className="pt-3 border-t border-line flex flex-col gap-1.5 text-[11px] text-ink-muted">
            <details><summary className="cursor-pointer">Message fingerprint</summary><span className="font-mono break-all">SHA-256: {activeRequest.text_hash}</span></details>
            {selectedFinding && selectedFinding.status === 'missing' && (
              <div className="rounded-lg bg-missing-bg border border-missing-border text-missing-text px-3 py-2 text-xs font-medium mt-1">
                <strong>{selectedFinding.code}:</strong> No source quote exists — this information is missing from the client’s message.
              </div>
            )}
            {selectedFinding && selectedFinding.contradiction && (
              <div className="rounded-lg bg-missing-bg border border-missing-border text-missing-text px-3 py-2.5 text-xs font-medium mt-1 flex flex-col gap-2">
                <div>
                  <strong>Contradiction detected:</strong> {selectedFinding.contradiction_note}
                </div>
                {selectedFinding.spans.length >= 2 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                    <div className="rounded-md bg-surface border border-missing-border p-2">
                      <span className="font-mono text-[10px] font-bold text-missing-text block mb-0.5">
                        PASSAGE A
                      </span>
                      <span className="font-serif italic text-navy">“{selectedFinding.spans[0].quote}”</span>
                    </div>
                    <div className="rounded-md bg-surface border border-unclear-border p-2">
                      <span className="font-mono text-[10px] font-bold text-unclear-text block mb-0.5">
                        PASSAGE B
                      </span>
                      <span className="font-serif italic text-navy">“{selectedFinding.spans[1].quote}”</span>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Traceability Chain & Review History */}
            {selectedFinding && (
              <div className="mt-2 pt-3 border-t border-line flex flex-col gap-2.5">
                <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
                  <span className="px-1.5 py-0.5 rounded bg-canvas border border-line text-navy font-semibold">
                    {selectedFinding.spans.length > 0
                      ? `Span [${selectedFinding.spans[0].start_pos}:${selectedFinding.spans[0].end_pos}]`
                      : 'No span'}
                  </span>
                  <span className="text-ink-muted">→</span>
                  <span className="px-1.5 py-0.5 rounded bg-teal-tint border border-teal-border text-teal-dark font-semibold">
                    {selectedFinding.code}
                  </span>
                  <span className="text-ink-muted">→</span>
                  <span className="px-1.5 py-0.5 rounded bg-canvas border border-line text-navy capitalize">
                    {selectedFinding.review_state}
                  </span>
                  <span className="text-ink-muted">→</span>
                  <Link
                    to="/app/brief"
                    className="px-1.5 py-0.5 rounded bg-canvas border border-line text-teal-dark hover:border-teal transition-colors"
                  >
                    Brief
                  </Link>
                  <Link
                    to="/app/decisions"
                    className="px-1.5 py-0.5 rounded bg-canvas border border-line text-teal-dark hover:border-teal transition-colors"
                  >
                    Decisions
                  </Link>
                </div>

                <div>
                  <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-navy mb-1.5">
                    <History className="w-3 h-3 text-teal" />
                    <span>Review History ({selectedHistory.length})</span>
                  </div>
                  {selectedHistory.length === 0 ? (
                    <div className="text-[11px] text-ink-muted bg-canvas border border-line rounded-lg px-2.5 py-2">
                      Initial extraction ({selectedFinding.basis}) — no human review edits recorded yet.
                    </div>
                  ) : (
                    <div className="flex flex-col gap-1.5 max-h-40 overflow-y-auto pr-1">
                      {selectedHistory.map((ev) => (
                        <div
                          key={ev.id}
                          className="rounded-lg bg-canvas border border-line px-2.5 py-1.5 text-[11px] flex flex-col gap-0.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-navy">{ev.summary}</span>
                            <span className="font-mono text-[9px] text-ink-muted shrink-0">
                              {new Date(ev.created_at).toLocaleString()}
                            </span>
                          </div>
                          {Boolean(ev.before?.review_state && ev.after?.review_state) && (
                            <div className="font-mono text-[10px] text-ink-muted">
                              {String(ev.before?.review_state)} → <span className="text-teal-dark font-semibold">{String(ev.after?.review_state)}</span>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right: Findings List */}
        <div className="lg:col-span-7 flex flex-col gap-3">
          <input className="md:hidden h-10 px-3 rounded-lg border border-line bg-surface text-sm text-navy" type="search" placeholder="Search findings" aria-label="Search findings" value={searchQuery} onChange={e => setSearchQuery(e.target.value)}/>
          {/* Filter Chips */}
          <div className="flex flex-wrap items-center gap-2">
            {(
              [
                ['all', `All (${findings.length})`],
                ['pending', `To review (${findings.filter(f => f.review_state === 'suggested').length})`],
                ['confirmed', `Clear (${findings.filter(f => f.status === 'confirmed').length})`],
                ['unclear', `Unclear (${findings.filter((f) => f.status === 'unclear').length})`],
                ['missing', `Missing (${findings.filter((f) => f.status === 'missing').length})`],
                ['contradiction', `Contradictions (${findings.filter((f) => f.contradiction).length})`],
              ] as [FilterTab, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setFilter(key)}
                className={`h-8 px-3 rounded-lg text-xs font-semibold border transition-colors ${
                  filter === key
                    ? 'bg-navy text-white border-navy'
                    : 'bg-surface text-ink-muted border-line hover:text-navy'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="hidden sm:flex items-center gap-1.5 text-[10px] font-mono text-ink-muted">
            <kbd className="px-1.5 py-0.5 rounded border border-line bg-surface text-navy">J/K</kbd>
            <span>Navigate</span>
            <kbd className="px-1.5 py-0.5 rounded border border-line bg-surface text-navy ml-1">C</kbd>
            <span>Confirm</span>
            <kbd className="px-1.5 py-0.5 rounded border border-line bg-surface text-navy ml-1">R</kbd>
            <span>Reject</span>
          </div>

          {loading ? (
            <SkeletonList rows={4} />
          ) : filtered.length === 0 ? (
            <div className="bg-surface border border-line rounded-xl p-8 text-center text-sm text-ink-muted">
              No findings match this filter.
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              {filtered.map((f) => {
                const isSelected = selectedId === f.id;
                const isEditing = editingId === f.id;
                return (
                  <div
                    key={f.id}
                    ref={(el) => {
                      cardRefs.current[f.id] = el;
                    }}
                    onClick={() => setSelectedId(f.id)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.target !== e.currentTarget) return;
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setSelectedId(f.id);
                      }
                    }}
                    className={`bg-surface rounded-xl border p-4 transition-all cursor-pointer ${
                      isSelected ? 'border-teal ring-1 ring-teal/30 shadow-card' : 'border-line hover:border-slate-300'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[11px] font-semibold text-teal-dark bg-teal-tint px-1.5 py-0.5 rounded">
                          {f.code}
                        </span>
                        <span className="text-[11px] uppercase tracking-wider font-semibold text-ink-muted">
                          {f.type}
                        </span>
                        {f.contradiction && <StatusBadge variant="contradiction" />}
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {f.severity && (
                          <span
                            title={f.severity_reason || 'Project impact severity'}
                            className={`font-mono text-[9px] font-semibold uppercase px-1.5 py-0.5 rounded border ${
                              f.severity === 'high'
                                ? 'bg-missing-bg text-missing-text border-missing-border'
                                : f.severity === 'medium'
                                  ? 'bg-unclear-bg text-unclear-text border-unclear-border'
                                  : 'bg-slate-100 text-ink-muted border-line'
                            }`}
                          >
                            Impact · {f.severity}
                          </span>
                        )}
                        {f.confidence && (
                          <span
                            title={f.confidence_reason || 'Evidence strength confidence'}
                            className={`font-mono text-[9px] font-semibold uppercase px-1.5 py-0.5 rounded border ${
                              f.confidence === 'high'
                                ? 'bg-confirmed-bg text-confirmed-text border-confirmed-border'
                                : f.confidence === 'medium'
                                  ? 'bg-teal-tint text-teal-dark border-teal-border'
                                  : 'bg-slate-100 text-ink-muted border-line'
                            }`}
                          >
                            Confidence · {f.confidence}
                          </span>
                        )}
                        {(f.technical_specificity || []).map((ts) => (
                          <span
                            key={ts.term}
                            title={ts.note}
                            className={`font-mono text-[9px] font-semibold px-1.5 py-0.5 rounded border ${
                              ts.state === 'technically_validated'
                                ? 'bg-confirmed-bg text-confirmed-text border-confirmed-border'
                                : 'bg-unclear-bg text-unclear-text border-unclear-border'
                            }`}
                          >
                            {ts.term}: {ts.state.replace(/_/g, ' ')}
                          </span>
                        ))}
                        {(f.status !== 'confirmed' || f.review_state === 'suggested') &&
                          <StatusBadge variant={f.status} labelOverride={f.status === 'confirmed' ? 'Clearly stated' : undefined} />}
                        {f.review_state !== 'suggested' && (
                          <StatusBadge variant={f.review_state} />
                        )}
                      </div>
                    </div>

                    {isEditing ? (
                      <div className="flex flex-col gap-2 my-2" onClick={(e) => e.stopPropagation()}>
                        <input
                          value={editStatement}
                          onChange={(e) => setEditStatement(e.target.value)}
                          className="h-9 px-3 rounded-lg border border-teal text-sm text-navy"
                        />
                        <textarea
                          value={editExplanation}
                          onChange={(e) => setEditExplanation(e.target.value)}
                          rows={2}
                          placeholder="Explanation / reviewer note"
                          className="p-2.5 rounded-lg border border-line text-xs text-navy"
                        />
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setEditingId(null)}
                            className="h-7 px-3 rounded border border-line text-xs font-semibold text-ink-muted"
                          >
                            Cancel
                          </button>
                          <button
                            type="button"
                            disabled={busyId === f.id}
                            onClick={() => handleReviewAction(f, 'edit')}
                            className="btn-primary-gradient h-7 px-3 rounded text-white text-xs font-semibold"
                          >
                            Save Edit
                          </button>
                        </div>
                      </div>
                    ) : (
                      <>
                        <h3 className="text-sm font-semibold text-navy leading-snug">{f.statement}</h3>
                        {f.explanation && (
                          <p className="text-xs text-ink-muted mt-1 leading-relaxed">{f.explanation}</p>
                        )}
                      </>
                    )}

                    {/* Verbatim Quote Box */}
                    <div className="mt-3 pt-2.5 border-t border-line flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                      <div className="text-xs min-w-0">
                        {f.spans.length > 0 ? (
                          <span className="font-serif italic text-navy">
                            “{f.spans.map((s) => s.quote).join('” / “')}”
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-missing-text font-medium">
                            <AlertTriangle className="w-3.5 h-3.5" />
                            <span>No source quote — missing from client message</span>
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-1.5 shrink-0" onClick={(e) => e.stopPropagation()}>
                        {f.review_state !== 'confirmed' && (
                          <button
                            type="button"
                            disabled={busyId === f.id}
                            onClick={() => handleReviewAction(f, 'confirm')}
                            className="inline-flex items-center gap-1 h-7 px-2.5 rounded-md bg-confirmed-bg border border-confirmed-border text-confirmed-text text-[11px] font-semibold hover:bg-confirmed hover:text-white transition-colors"
                          >
                            <Check className="w-3 h-3" />
                            <span>Confirm</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => {
                            setEditingId(f.id);
                            setEditStatement(f.statement);
                            setEditExplanation(f.explanation || '');
                          }}
                          className="inline-flex items-center gap-1 h-7 px-2 rounded-md border border-line bg-surface text-navy text-[11px] font-semibold hover:bg-canvas"
                        >
                          <Edit3 className="w-3 h-3" />
                          <span>Edit</span>
                        </button>
                        {f.review_state === 'dismissed' || f.review_state === 'rejected' ? (
                          <button
                            type="button"
                            disabled={busyId === f.id}
                            onClick={() => handleReviewAction(f, 'reopen')}
                            className="inline-flex items-center gap-1 h-7 px-2 rounded-md border border-line text-ink-muted text-[11px] font-semibold hover:text-navy"
                          >
                            <RotateCcw className="w-3 h-3" />
                            <span>Reopen</span>
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={busyId === f.id}
                            onClick={() => handleReviewAction(f, 'reject')}
                            className="inline-flex items-center gap-1 h-7 px-2 rounded-md border border-line text-missing-text text-[11px] font-semibold hover:bg-missing-bg"
                          >
                            <X className="w-3 h-3" />
                            <span>Reject</span>
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
