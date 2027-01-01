import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import {
  CheckCircle2,
  Loader2,
  Lock,
  ShieldAlert,
} from 'lucide-react';
import { api } from '../lib/api';
import type { AlignmentQuestion, AlignmentSession } from '../types/api';
import { BrandLogo } from '../components/BrandLogo';

function optionLabel(q: AlignmentQuestion, key?: string | null) {
  if (!key) return '—';
  return q.options.find((o) => o.key === key)?.label || key;
}

export function ClientAlignPage() {
  const { token = '' } = useParams();
  const [session, setSession] = useState<AlignmentSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [approvingId, setApprovingId] = useState<string | null>(null);
  const [choices, setChoices] = useState<Record<string, { choice_key: string; free_text: string }>>({});

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.clientGetAlignment(token);
      setSession(res.session);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'This alignment link is unavailable or expired.');
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSubmit = async () => {
    if (!session) return;
    const answers = session.questions
      .map((q) => {
        const c = choices[q.id];
        if (!c?.choice_key) return null;
        return { question_id: q.id, choice_key: c.choice_key, free_text: c.free_text || '' };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);

    if (answers.length < session.questions.length) {
      setError('Please select an answer for every question before submitting.');
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const res = await api.clientSubmitAlignment(token, answers);
      setSession(res.session);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not submit your answers.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleApprove = async (questionId: string, resolutionText: string) => {
    setApprovingId(questionId);
    setError(null);
    try {
      const res = await api.clientApproveResolution(token, questionId, resolutionText);
      setSession(res.session);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not approve resolution.');
    } finally {
      setApprovingId(null);
    }
  };

  return (
    <div className="min-h-screen bg-canvas py-10 px-4">
      <div className="max-w-2xl mx-auto flex flex-col gap-6">
        <div className="flex items-center justify-between">
          <BrandLogo />
          <span className="font-mono text-[10px] font-semibold px-2.5 py-1 rounded-full bg-surface border border-line text-ink-muted">
            Client Alignment Link
          </span>
        </div>

        {loading ? (
          <div className="bg-surface border border-line rounded-2xl p-8 text-center text-sm text-ink-muted">
            Loading alignment questions...
          </div>
        ) : error && !session ? (
          <div className="bg-missing-bg border border-missing-border rounded-2xl p-6 text-sm text-missing-text">
            {error}
          </div>
        ) : session ? (
          <>
            <div className="bg-surface border border-line rounded-2xl p-6 shadow-card flex flex-col gap-2">
              <h1 className="text-xl font-bold text-navy">{session.project_title}</h1>
              <p className="text-xs text-ink-muted">
                No account needed. Your answers are sealed until both you and the freelancer submit independently.
              </p>
              <div className="mt-1 inline-flex items-center gap-1.5 text-[11px] text-unclear-text bg-unclear-bg/60 border border-unclear-border rounded-lg px-2.5 py-1.5">
                <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
                <span>{session.provenance_notice}</span>
              </div>
            </div>

            {error && (
              <div className="rounded-xl border border-missing-border bg-missing-bg p-3 text-xs text-missing-text">
                {error}
              </div>
            )}

            <div className="flex flex-col gap-4">
              {session.questions.map((q) => {
                const selected = choices[q.id]?.choice_key || '';
                const freeText = choices[q.id]?.free_text || '';
                const proposal = q.resolution?.freelancer_text || '';
                const agreed = proposal && q.resolution?.client_text === proposal;

                return (
                  <div key={q.id} className="bg-surface border border-line rounded-2xl p-5 shadow-card flex flex-col gap-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-semibold text-teal-dark bg-teal-tint px-2 py-0.5 rounded">
                        {q.code}
                      </span>
                      <span className="text-[11px] font-semibold text-ink-muted capitalize">
                        {q.state.replace(/_/g, ' ')}
                      </span>
                    </div>

                    <h2 className="text-base font-bold text-navy">{q.question}</h2>

                    {!session.client_submitted ? (
                      <div className="flex flex-col gap-2">
                        <div className="grid grid-cols-1 gap-2">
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
                            placeholder="Share a short note..."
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
                          <span className="font-mono text-[10px] uppercase text-ink-muted block mb-1">Your Answer</span>
                          <span className="font-semibold text-navy">{optionLabel(q, q.client_answer?.choice_key)}</span>
                        </div>
                        <div className="p-3 rounded-xl bg-canvas border border-line">
                          <span className="font-mono text-[10px] uppercase text-ink-muted block mb-1">Freelancer Answer</span>
                          {session.both_submitted ? (
                            <span className="font-semibold text-navy">{optionLabel(q, q.freelancer_answer?.choice_key)}</span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-ink-muted">
                              <Lock className="w-3 h-3" /> Sealed until both submit
                            </span>
                          )}
                        </div>
                      </div>
                    )}

                    {session.both_submitted && proposal && !agreed && (
                      <div className="pt-3 border-t border-line flex flex-col gap-2">
                        <p className="text-xs text-navy">
                          Proposed resolution: <strong>“{proposal}”</strong>
                        </p>
                        <button
                          type="button"
                          disabled={approvingId === q.id}
                          onClick={() => handleApprove(q.id, proposal)}
                          className="btn-primary-gradient self-start inline-flex items-center gap-1.5 h-8 px-4 rounded-lg text-white text-xs font-semibold"
                        >
                          {approvingId === q.id && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                          <span>Approve This Exact Wording</span>
                        </button>
                      </div>
                    )}

                    {agreed && (
                      <div className="inline-flex items-center gap-1.5 p-2.5 rounded-xl bg-confirmed-bg/60 border border-confirmed-border text-xs text-confirmed-text font-semibold">
                        <CheckCircle2 className="w-4 h-4 shrink-0" />
                        <span>Agreed by both: “{proposal}”</span>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            {!session.client_submitted && (
              <div className="flex justify-end">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={handleSubmit}
                  className="btn-primary-gradient inline-flex items-center gap-2 h-10 px-5 rounded-lg text-white text-sm font-semibold shadow-sm"
                >
                  {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Lock className="w-4 h-4" />}
                  <span>Submit My Sealed Answers</span>
                </button>
              </div>
            )}
          </>
        ) : null}
      </div>
    </div>
  );
}
