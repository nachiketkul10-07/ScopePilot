import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Handshake,
  Loader2,
  Lock,
  Plus,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { api } from '../lib/api';
import type {
  AlignmentQuestion,
  AlignmentSession,
  QuestionPackGate,
  QuestionPackItem,
  QuestionPackSection,
} from '../types/api';
import { SkeletonList } from '../components/Skeleton';
import { useWorkspace } from '../context/WorkspaceContext';

function stateBadgeStyle(state: AlignmentQuestion['state']) {
  switch (state) {
    case 'agreed_by_both':
      return 'bg-confirmed-bg text-confirmed-text border-confirmed-border';
    case 'match':
      return 'bg-teal-tint text-teal-dark border-teal-border';
    case 'conflict':
      return 'bg-missing-bg text-missing-text border-missing-border';
    case 'needs_review':
      return 'bg-unclear-bg text-unclear-text border-unclear-border';
    default:
      return 'bg-slate-100 text-ink-muted border-line';
  }
}

function stateLabel(state: AlignmentQuestion['state']) {
  switch (state) {
    case 'agreed_by_both':
      return 'Agreed by both';
    case 'match':
      return 'Match (recorded choice)';
    case 'conflict':
      return 'Conflict';
    case 'needs_review':
      return 'Needs review';
    default:
      return 'Sealed / Pending';
  }
}

function optionLabel(q: AlignmentQuestion, key?: string | null) {
  if (!key) return '—';
  return q.options.find((o) => o.key === key)?.label || key;
}

export function AlignmentPage() {
  const { activeRequest, pushToast } = useWorkspace();
  const [session, setSession] = useState<AlignmentSession | null>(null);
  const [createdSharePath, setCreatedSharePath] = useState<string | null>(null);
  const [pack, setPack] = useState<QuestionPackItem[]>([]);
  const [sections, setSections] = useState<QuestionPackSection[]>([]);
  const [gates, setGates] = useState<QuestionPackGate[]>([]);
  const [disabledGates, setDisabledGates] = useState<string[]>([]);
  const [activeSection, setActiveSection] = useState<string>('all');
  const [showSkipped, setShowSkipped] = useState(false);
  const [selectedPackIds, setSelectedPackIds] = useState<string[]>([]);
  const [copiedPack, setCopiedPack] = useState(false);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [choices, setChoices] = useState<Record<string, { choice_key: string; free_text: string }>>({});
  const [resDrafts, setResDrafts] = useState<Record<string, string>>({});

  const loadSession = useCallback(async () => {
    if (!activeRequest) return;
    setLoading(true);
    try {
      const [res, packRes] = await Promise.all([
        api.getAlignment(activeRequest.id),
        api.getQuestionPack(activeRequest.id).catch(() => ({
          questions: [] as QuestionPackItem[],
          sections: [] as QuestionPackSection[],
          gates: [] as QuestionPackGate[],
        })),
      ]);
      setSession(res.session);
      setPack(packRes.questions);
      setSections(packRes.sections || []);
      setGates(packRes.gates || []);
      setSelectedPackIds((prev) =>
        prev.length > 0
          ? prev.filter((id) => packRes.questions.some((q) => q.id === id))
          : packRes.questions.filter((q) => q.wave === 1).map((q) => q.id),
      );
      if (res.session) {
        const initChoices: Record<string, { choice_key: string; free_text: string }> = {};
        const initRes: Record<string, string> = {};
        for (const q of res.session.questions) {
          if (q.freelancer_answer) {
            initChoices[q.id] = {
              choice_key: q.freelancer_answer.choice_key,
              free_text: q.freelancer_answer.free_text || '',
            };
          }
          if (q.resolution?.freelancer_text) {
            initRes[q.id] = q.resolution.freelancer_text;
          }
        }
        setChoices(initChoices);
        setResDrafts(initRes);
      }
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Failed to load alignment session.');
    } finally {
      setLoading(false);
    }
  }, [activeRequest, pushToast]);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  const handleCreate = async (overrideIds?: string[]) => {
    if (!activeRequest) return;
    setCreating(true);
    try {
      const ids = overrideIds ?? (selectedPackIds.length > 0 ? selectedPackIds.slice(0, 3) : undefined);
      const res = await api.createAlignment(activeRequest.id, 72, ids);
      setSession(res.session);
      if (res.session.share_path) {
        setCreatedSharePath(res.session.share_path);
      }
      setChoices({});
      setResDrafts({});
      pushToast('success', 'Created expiring Expectation Match link (72h).');
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Could not create alignment session.');
    } finally {
      setCreating(false);
    }
  };

  const togglePackId = (id: string) => {
    setSelectedPackIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const isGateHidden = (item: QuestionPackItem) =>
    Boolean(item.gate_key && disabledGates.includes(item.gate_key));

  const toggleGate = (gateKey: string) => {
    setDisabledGates((prev) => {
      const turningOff = !prev.includes(gateKey);
      if (turningOff) {
        // Automatically deselect questions hidden by this turned-off module gate.
        const hiddenIds = new Set(pack.filter((q) => q.gate_key === gateKey).map((q) => q.id));
        setSelectedPackIds((ids) => ids.filter((id) => !hiddenIds.has(id)));
        return [...prev, gateKey];
      }
      return prev.filter((k) => k !== gateKey);
    });
  };

  const activePack = pack.filter((q) => !isGateHidden(q));
  const skippedCount = pack.length - activePack.length;
  const visiblePack = (showSkipped ? pack : activePack).filter(
    (q) => activeSection === 'all' || (q.category || 'general') === activeSection,
  );

  const copyClientMessage = async () => {
    const chosen = activePack.filter((q) => selectedPackIds.includes(q.id));
    if (chosen.length === 0) {
      pushToast('error', 'Select at least one active question to copy.');
      return;
    }
    const sectionOrder = sections.length > 0
      ? sections
      : [{ key: 'general' as const, label: 'Scope & Content', count: chosen.length }];
    const lines: string[] = [
      `Hi! Before we finalize the scope for "${activeRequest?.title || 'your project'}", could you confirm these points?`,
      '',
    ];
    for (const sec of sectionOrder) {
      const items = chosen.filter((q) => (q.category || 'general') === sec.key);
      if (items.length === 0) continue;
      lines.push(`--- ${sec.label} ---`);
      items.forEach((item, i) => {
        lines.push(`  ${i + 1}. [${item.code}] ${item.question}`);
        if (item.options.length > 0 && item.group === 'must_answer') {
          lines.push(`     Options: ${item.options.map((o) => o.label).join(' / ')}`);
        }
      });
      lines.push('');
    }
    lines.push('Reply directly here or let me know if you prefer a quick call.');
    try {
      await navigator.clipboard.writeText(lines.join('\n'));
      setCopiedPack(true);
      pushToast('success', `Copied ${chosen.length} section-grouped question(s) for WhatsApp / Email!`);
      window.setTimeout(() => setCopiedPack(false), 2000);
    } catch {
      pushToast('error', 'Could not access clipboard.');
    }
  };

  const handleSubmitAnswers = async () => {
    if (!activeRequest || !session) return;
    const answers = session.questions
      .map((q) => {
        const c = choices[q.id];
        if (!c?.choice_key) return null;
        return { question_id: q.id, choice_key: c.choice_key, free_text: c.free_text || '' };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);

    if (answers.length < session.questions.length) {
      pushToast('error', 'Select an answer for every question before sealing.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await api.submitFreelancerAlignment(activeRequest.id, answers);
      setSession(res.session);
      pushToast(
        'success',
        res.session.both_submitted
          ? 'Both sides submitted — deterministic comparison revealed!'
          : 'Your answers are sealed. Share the link with your client.',
      );
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Could not submit answers.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleResolve = async (questionId: string) => {
    if (!activeRequest) return;
    const text = (resDrafts[questionId] || '').trim();
    if (text.length < 2) {
      pushToast('error', 'Enter exact resolution wording first.');
      return;
    }
    setResolvingId(questionId);
    try {
      const res = await api.resolveAlignmentMismatch(activeRequest.id, questionId, text);
      setSession(res.session);
      pushToast('success', 'Proposed resolution wording saved. Waiting for exact client approval.');
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Could not save resolution.');
    } finally {
      setResolvingId(null);
    }
  };

  const activeSharePath = session?.share_path || createdSharePath || '';
  const fullShareUrl = activeSharePath ? `${window.location.origin}${activeSharePath}` : '';

  const copyShareUrl = async () => {
    if (!fullShareUrl) return;
    try {
      await navigator.clipboard.writeText(fullShareUrl);
      setCopied(true);
      pushToast('success', 'Client alignment link copied!');
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      pushToast('error', 'Could not copy link.');
    }
  };

  if (!activeRequest) {
    return <div className="p-10 text-center text-sm text-ink-muted">Select a project to start Expectation Match.</div>;
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <h1 className="text-2xl font-bold text-navy tracking-tight">Expectation Match</h1>
            <span className="font-mono text-[10px] font-semibold px-2 py-0.5 rounded bg-slate-100 text-ink-muted border border-line">
              OPTIONAL · P2
            </span>
          </div>
          <p className="text-sm text-ink-muted">
            Two-sided sealed answers on up to 3 high-impact questions. Neither side sees the other’s choices until both submit.
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {session && (
            <button
              type="button"
              onClick={loadSession}
              className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border border-line bg-surface text-navy text-xs font-semibold hover:bg-canvas"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh</span>
            </button>
          )}
          <button
            type="button"
            disabled={creating}
            onClick={() => handleCreate()}
            className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold shadow-sm disabled:opacity-60"
          >
            {creating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}
            <span>{session ? 'New Session Link' : 'Create Alignment Link'}</span>
          </button>
        </div>
      </div>

      {loading ? (
        <SkeletonList rows={3} />
      ) : !session ? (
        <div className="bg-surface border border-line rounded-2xl p-8 text-center max-w-xl mx-auto">
          <Handshake className="w-9 h-9 text-teal mx-auto mb-3" />
          <h2 className="text-lg font-bold text-navy">Optional Two-Sided Alignment</h2>
          <p className="text-sm text-ink-muted mt-1 mb-5">
            Solo freelancers can skip this step. When working with a client on material decisions, create an expiring share link (no client account required) to compare sealed answers deterministically.
          </p>
          <button
            type="button"
            disabled={creating}
            onClick={() => handleCreate()}
            className="btn-primary-gradient inline-flex items-center gap-1.5 h-10 px-5 rounded-lg text-white text-sm font-semibold"
          >
            {creating ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
            <span>Start Expectation Match</span>
          </button>
        </div>
      ) : (
        <>
          {/* Share link & status bar */}
          <div className="bg-surface border border-line rounded-2xl p-5 shadow-card flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 font-semibold text-navy">
                  <Lock className="w-3.5 h-3.5 text-teal" />
                  <span>{session.both_submitted ? 'Revealed (both submitted)' : 'Answers sealed'}</span>
                </span>
                <span className="text-ink-muted">·</span>
                <span className="text-ink-muted">
                  Freelancer: <strong className={session.freelancer_submitted ? 'text-confirmed-text' : 'text-navy'}>
                    {session.freelancer_submitted ? 'Submitted' : 'Pending'}
                  </strong>
                </span>
                <span className="text-ink-muted">·</span>
                <span className="text-ink-muted">
                  Client: <strong className={session.client_submitted ? 'text-confirmed-text' : 'text-navy'}>
                    {session.client_submitted ? 'Submitted' : 'Pending'}
                  </strong>
                </span>
              </div>
              {session.expires_at && (
                <span className="font-mono text-[10px] text-ink-muted">
                  Expires: {new Date(session.expires_at).toLocaleString()}
                </span>
              )}
            </div>

            {fullShareUrl ? (
              <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
                <input
                  readOnly
                  value={fullShareUrl}
                  className="flex-1 h-9 px-3 rounded-lg border border-line bg-canvas font-mono text-xs text-navy"
                />
                <button
                  type="button"
                  onClick={copyShareUrl}
                  className="inline-flex items-center justify-center gap-1.5 h-9 px-3.5 rounded-lg border border-line bg-surface text-navy text-xs font-semibold hover:bg-canvas shrink-0"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-confirmed" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copied ? 'Copied!' : 'Copy Link'}</span>
                </button>
                <a
                  href={activeSharePath || '#'}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center justify-center gap-1.5 h-9 px-3.5 rounded-lg border border-line bg-surface text-teal-dark text-xs font-semibold hover:border-teal shrink-0"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  <span>Open Client View</span>
                </a>
              </div>
            ) : session.share_link_active ? (
              <div className="px-3 py-2 rounded-lg border border-line bg-canvas text-[11px] text-ink-muted">
                Active client link is hidden after creation for security (only its SHA-256 hash is stored). Click <strong>New Session Link</strong> to generate a fresh shareable link.
              </div>
            ) : null}

            <div className="flex items-center gap-1.5 text-[11px] text-ink-muted">
              <ShieldAlert className="w-3.5 h-3.5 text-unclear shrink-0" />
              <span>{session.provenance_notice}</span>
            </div>
          </div>

          {/* Summary counters when revealed */}
          {session.both_submitted && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-teal-tint/50 border border-teal-border">
                <div className="text-[10px] font-mono uppercase text-teal-dark">Matches</div>
                <div className="text-xl font-bold text-navy">{session.counts.match}</div>
              </div>
              <div className="p-3 rounded-xl bg-missing-bg/60 border border-missing-border">
                <div className="text-[10px] font-mono uppercase text-missing-text">Conflicts</div>
                <div className="text-xl font-bold text-navy">{session.counts.conflict}</div>
              </div>
              <div className="p-3 rounded-xl bg-unclear-bg/60 border border-unclear-border">
                <div className="text-[10px] font-mono uppercase text-unclear-text">Needs Review</div>
                <div className="text-xl font-bold text-navy">{session.counts.needs_review}</div>
              </div>
              <div className="p-3 rounded-xl bg-confirmed-bg/60 border border-confirmed-border">
                <div className="text-[10px] font-mono uppercase text-confirmed-text">Agreed by Both</div>
                <div className="text-xl font-bold text-navy">{session.counts.agreed_by_both}</div>
              </div>
            </div>
          )}

          {/* Questions */}
          <div className="flex flex-col gap-4">
            {session.questions.map((q) => {
              const selected = choices[q.id]?.choice_key || '';
              const freeText = choices[q.id]?.free_text || '';
              const needsResolution = session.both_submitted && (q.state === 'conflict' || q.state === 'needs_review');

              return (
                <div key={q.id} className="bg-surface border border-line rounded-2xl p-5 shadow-card flex flex-col gap-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-teal-dark bg-teal-tint px-2 py-0.5 rounded">
                      {q.code} · v{q.version}
                    </span>
                    <span className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${stateBadgeStyle(q.state)}`}>
                      {stateLabel(q.state)}
                    </span>
                  </div>

                  <h3 className="text-base font-bold text-navy">{q.question}</h3>

                  {!session.freelancer_submitted ? (
                    <div className="flex flex-col gap-2">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {q.options.map((opt) => (
                          <button
                            key={opt.key}
                            type="button"
                            onClick={() =>
                              setChoices((prev) => ({
                                ...prev,
                                [q.id]: { choice_key: opt.key, free_text: prev[q.id]?.free_text || '' },
                              }))
                            }
                            className={`text-left p-3 rounded-xl border text-xs font-medium transition-colors ${
                              selected === opt.key
                                ? 'bg-teal-tint border-teal text-navy ring-1 ring-teal'
                                : 'bg-canvas border-line text-ink hover:border-teal'
                            }`}
                          >
                            {opt.label}
                          </button>
                        ))}
                      </div>
                      {selected === 'something_else' && (
                        <input
                          type="text"
                          placeholder="Describe your preference (will be flagged Needs review — never auto-matched)"
                          value={freeText}
                          onChange={(e) =>
                            setChoices((prev) => ({
                              ...prev,
                              [q.id]: { choice_key: selected, free_text: e.target.value },
                            }))
                          }
                          className="h-9 px-3 rounded-lg border border-line bg-canvas text-xs text-navy"
                        />
                      )}
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      <div className="p-3 rounded-xl bg-canvas border border-line">
                        <span className="font-mono text-[10px] uppercase text-ink-muted block mb-1">Your Answer (Freelancer)</span>
                        <span className="font-semibold text-navy">{optionLabel(q, q.freelancer_answer?.choice_key)}</span>
                        {q.freelancer_answer?.free_text && (
                          <p className="text-ink-muted italic mt-1">“{q.freelancer_answer.free_text}”</p>
                        )}
                      </div>
                      <div className="p-3 rounded-xl bg-canvas border border-line">
                        <span className="font-mono text-[10px] uppercase text-ink-muted block mb-1">Client Answer</span>
                        {session.both_submitted ? (
                          <>
                            <span className="font-semibold text-navy">{optionLabel(q, q.client_answer?.choice_key)}</span>
                            {q.client_answer?.free_text && (
                              <p className="text-ink-muted italic mt-1">“{q.client_answer.free_text}”</p>
                            )}
                          </>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-ink-muted">
                            <Lock className="w-3 h-3" />
                            Sealed until client submits
                          </span>
                        )}
                      </div>
                    </div>
                  )}

                  <p className="text-[11px] text-ink-muted">{q.explanation}</p>

                  {needsResolution && (
                    <div className="mt-1 pt-3 border-t border-line flex flex-col gap-2">
                      <div className="flex items-center gap-1.5 text-[11px] font-semibold text-navy">
                        <AlertTriangle className="w-3.5 h-3.5 text-unclear" />
                        <span>Propose exact resolution wording (requires client approval of identical text):</span>
                      </div>
                      <div className="flex flex-col sm:flex-row gap-2">
                        <input
                          type="text"
                          value={resDrafts[q.id] ?? ''}
                          onChange={(e) => setResDrafts((p) => ({ ...p, [q.id]: e.target.value }))}
                          placeholder="e.g. Capture payment after manual bakery approval."
                          className="flex-1 h-9 px-3 rounded-lg border border-line bg-canvas text-xs text-navy"
                        />
                        <button
                          type="button"
                          disabled={resolvingId === q.id}
                          onClick={() => handleResolve(q.id)}
                          className="btn-primary-gradient inline-flex items-center justify-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold shrink-0"
                        >
                          {resolvingId === q.id && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                          <span>Approve Resolution</span>
                        </button>
                      </div>
                      {q.resolution?.freelancer_text && (
                        <div className="text-[11px] text-ink-muted">
                          Your approved wording: <strong className="text-navy">“{q.resolution.freelancer_text}”</strong>
                          {q.resolution.client_text === q.resolution.freelancer_text ? (
                            <span className="ml-2 text-confirmed-text font-semibold inline-flex items-center gap-1">
                              <CheckCircle2 className="w-3 h-3" /> Client approved
                            </span>
                          ) : (
                            <span className="ml-2 text-unclear-text font-medium">· Waiting for client approval</span>
                          )}
                        </div>
                      )}
                    </div>
                  )}

                  {q.state === 'agreed_by_both' && q.resolution?.freelancer_text && (
                    <div className="p-3 rounded-xl bg-confirmed-bg/50 border border-confirmed-border text-xs text-confirmed-text font-medium">
                      Agreed by both: <strong>“{q.resolution.freelancer_text}”</strong>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {!session.freelancer_submitted && !session.expired && (
            <div className="flex justify-end">
              <button
                type="button"
                disabled={submitting}
                onClick={handleSubmitAnswers}
                className="btn-primary-gradient inline-flex items-center gap-2 h-10 px-5 rounded-lg text-white text-sm font-semibold shadow-sm disabled:opacity-60"
              >
                {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Lock className="w-4 h-4" />}
                <span>Seal &amp; Submit My Answers</span>
              </button>
            </div>
          )}
        </>
      )}

      {/* Client Question Pack — share all deduplicated questions in waves or copy for WhatsApp/Email */}
      {pack.length > 0 && (
        <div className="bg-surface border border-line rounded-2xl p-5 shadow-card flex flex-col gap-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-navy">
                Client Question Pack ({activePack.length} active of {pack.length} deduplicated)
              </h2>
              <p className="text-xs text-ink-muted mt-0.5">
                Turn off modules not in scope to skip follow-up questions automatically, or browse section-wise.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => setSelectedPackIds(activePack.filter((q) => q.wave === 1).map((q) => q.id))}
                className="h-8 px-2.5 rounded-lg border border-line bg-canvas text-[11px] font-semibold text-navy hover:border-teal"
              >
                Wave 1 (Top 3)
              </button>
              <button
                type="button"
                onClick={() => setSelectedPackIds(activePack.map((q) => q.id))}
                className="h-8 px-2.5 rounded-lg border border-line bg-canvas text-[11px] font-semibold text-navy hover:border-teal"
              >
                Select All Active
              </button>
              <button
                type="button"
                onClick={() => setSelectedPackIds([])}
                className="h-8 px-2.5 rounded-lg border border-line bg-canvas text-[11px] font-semibold text-ink-muted hover:text-navy"
              >
                Clear
              </button>
            </div>
          </div>

          {/* Dynamic Module Gates (turn OFF to auto-hide follow-up questions) */}
          {gates.length > 0 && (
            <div className="p-3.5 rounded-xl bg-canvas border border-line flex flex-col gap-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-navy">
                  Dynamic Module Gates — toggle off what isn’t needed
                </span>
                {skippedCount > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowSkipped((v) => !v)}
                    className="text-[11px] font-semibold text-teal-dark hover:underline"
                  >
                    {showSkipped
                      ? `Hide ${skippedCount} skipped`
                      : `Show ${skippedCount} skipped question(s)`}
                  </button>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                {gates.map((gate) => {
                  const enabled = !disabledGates.includes(gate.key);
                  return (
                    <button
                      key={gate.key}
                      type="button"
                      onClick={() => toggleGate(gate.key)}
                      title={gate.description}
                      className={`inline-flex items-center gap-1.5 h-8 px-3 rounded-full text-xs font-semibold border transition-colors ${
                        enabled
                          ? 'bg-teal-tint border-teal text-navy'
                          : 'bg-surface border-line text-ink-muted line-through'
                      }`}
                    >
                      <span
                        className={`w-2 h-2 rounded-full ${
                          enabled ? 'bg-teal' : 'bg-slate-300'
                        }`}
                      />
                      <span>{gate.label}</span>
                      <span className="font-mono text-[10px] opacity-75">({gate.count})</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Section-Wise Tabs */}
          {sections.length > 1 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={() => setActiveSection('all')}
                className={`h-7 px-3 rounded-lg text-[11px] font-semibold border transition-colors ${
                  activeSection === 'all'
                    ? 'bg-navy text-white border-navy'
                    : 'bg-canvas text-ink-muted border-line hover:text-navy'
                }`}
              >
                All ({showSkipped ? pack.length : activePack.length})
              </button>
              {sections.map((sec) => {
                const secCount = (showSkipped ? pack : activePack).filter(
                  (q) => (q.category || 'general') === sec.key,
                ).length;
                return (
                  <button
                    key={sec.key}
                    type="button"
                    onClick={() => setActiveSection(sec.key)}
                    className={`h-7 px-3 rounded-lg text-[11px] font-semibold border transition-colors ${
                      activeSection === sec.key
                        ? 'bg-navy text-white border-navy'
                        : 'bg-canvas text-ink-muted border-line hover:text-navy'
                    }`}
                  >
                    {sec.label} ({secCount})
                  </button>
                );
              })}
            </div>
          )}

          <div className="flex flex-col gap-3 max-h-96 overflow-y-auto pr-1">
            {visiblePack.length === 0 ? (
              <div className="p-6 text-center text-xs text-ink-muted bg-canvas border border-dashed border-line rounded-xl">
                All questions in this view are skipped by your module gates. Turn a module back on or click “Show skipped”.
              </div>
            ) : (
              (sections.length > 0
                ? sections
                : [{ key: 'general' as const, label: 'Scope & Content', count: visiblePack.length }]
              )
                .filter((sec) => activeSection === 'all' || sec.key === activeSection)
                .map((sec) => {
                  const items = visiblePack.filter((q) => (q.category || 'general') === sec.key);
                  if (items.length === 0) return null;
                  return (
                    <div key={sec.key} className="flex flex-col gap-1.5">
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                        {sec.label} ({items.length})
                      </div>
                      {items.map((item) => {
                        const skipped = isGateHidden(item);
                        const checked = selectedPackIds.includes(item.id) && !skipped;
                        return (
                          <label
                            key={item.id}
                            className={`flex items-start gap-2.5 p-2.5 rounded-xl border text-xs transition-colors ${
                              skipped
                                ? 'bg-slate-50 border-line opacity-60 cursor-not-allowed'
                                : checked
                                  ? 'bg-teal-tint/40 border-teal cursor-pointer'
                                  : 'bg-canvas border-line hover:border-slate-300 cursor-pointer'
                            }`}
                          >
                            <input
                              type="checkbox"
                              disabled={skipped}
                              checked={checked}
                              onChange={() => togglePackId(item.id)}
                              className="mt-0.5 accent-teal"
                            />
                            <div className="flex-1 min-w-0">
                              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                                <span className="font-mono text-[10px] font-semibold text-teal-dark">{item.code}</span>
                                <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-surface border border-line text-ink-muted">
                                  Wave {item.wave}
                                </span>
                                {skipped && (
                                  <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-unclear-bg text-unclear-text border border-unclear-border">
                                    Skipped ({item.gate_key} off)
                                  </span>
                                )}
                              </div>
                              <div className={`font-medium ${skipped ? 'text-ink-muted line-through' : 'text-navy'}`}>
                                {item.question}
                              </div>
                            </div>
                          </label>
                        );
                      })}
                    </div>
                  );
                })
            )}
          </div>

          <div className="pt-3 border-t border-line flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs text-ink-muted">
              <strong className="text-navy">{selectedPackIds.length}</strong> question(s) selected
              {selectedPackIds.length > 3 && ' (copy sends all selected; sealed link uses first 3)'}
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={copyClientMessage}
                disabled={selectedPackIds.length === 0}
                className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-line bg-surface text-navy text-xs font-semibold hover:bg-canvas disabled:opacity-50"
              >
                {copiedPack ? <Check className="w-3.5 h-3.5 text-confirmed" /> : <Copy className="w-3.5 h-3.5" />}
                <span>{copiedPack ? 'Copied!' : 'Copy for WhatsApp / Email'}</span>
              </button>
              <button
                type="button"
                disabled={creating || selectedPackIds.length === 0}
                onClick={() => handleCreate(selectedPackIds.slice(0, 3))}
                className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold disabled:opacity-50"
              >
                {creating && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>Create Sealed Link (up to 3)</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
