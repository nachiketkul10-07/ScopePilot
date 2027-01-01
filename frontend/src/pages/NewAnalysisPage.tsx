import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, Loader2, ShieldCheck, Sparkles } from 'lucide-react';
import { api } from '../lib/api';
import { useWorkspace } from '../context/WorkspaceContext';
import { FileVoiceToolbar } from '../features/ingestion/FileVoiceToolbar';

const CAKE_DEMO_MSG =
  'I need a website where customers can order cakes and pay online. Keep it simple, and I want it before the festival season.';

export function NewAnalysisPage() {
  const navigate = useNavigate();
  const { refreshWorkspace, openAnalysis, pushToast } = useWorkspace();

  const [title, setTitle] = useState('');
  const [clientName, setClientName] = useState('');
  const [profile, setProfile] = useState<'ecommerce' | 'general' | 'booking'>('ecommerce');
  const [text, setText] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [progressStep, setProgressStep] = useState('');
  const [error, setError] = useState<string | null>(null);

  const fillDemo = () => {
    setTitle('Hearth & Crumb Bakery — Festival Ordering Site');
    setClientName('Hearth & Crumb Bakery');
    setProfile('ecommerce');
    setText(CAKE_DEMO_MSG);
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) {
      setError('Please paste the client message before running analysis.');
      return;
    }

    setError(null);
    setSubmitting(true);
    setProgressStep('Saving the original client message…');

    try {
      const created = await api.createRequest({
        title: title.trim() || undefined,
        client_name: clientName.trim() || 'Client',
        text,
        profile,
      });

      setProgressStep('Finding requirements and checking for missing details…');
      const job = await api.analyseRequest(created.id);

      if (job.status === 'failed') {
        throw new Error(job.error || 'Analysis failed. Your original message was preserved for manual review.');
      }

      if (job.project && job.findings) {
        openAnalysis(job.project, job.findings);
      } else {
        // Compatibility with servers that still return only a job.
        setProgressStep('Opening Evidence Review…');
        await refreshWorkspace(created.id);
      }
      pushToast('success', 'Your findings are ready to review.');
      navigate('/app/evidence');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to complete analysis.';
      setError(msg);
      pushToast('error', msg);
    } finally {
      setSubmitting(false);
      setProgressStep('');
    }
  };

  return (
    <div className="max-w-3xl mx-auto flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold text-navy tracking-tight">New Client Request Analysis</h1>
        <p className="text-sm text-ink-muted mt-1">
          Paste the raw message exactly as the client sent it. ScopePilot preserves the original verbatim and verifies every extracted quote.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="relative bg-surface border border-line rounded-2xl p-6 sm:p-8 shadow-card flex flex-col gap-5 overflow-hidden"
      >
        {/* Subtle scan-line animation while analysing */}
        {submitting && (
          <div className="absolute inset-0 bg-white/80 backdrop-blur-[1px] z-20 flex flex-col items-center justify-center p-6 text-center">
            <div className="absolute inset-x-0 top-0 h-16 bg-gradient-to-b from-teal/20 to-transparent animate-scan-line pointer-events-none" />
            <Loader2 className="w-8 h-8 text-teal animate-spin mb-3" />
            <div className="text-sm font-semibold text-navy">{progressStep || 'Analysing request...'}</div>
            <div className="text-xs text-ink-muted mt-1">Checking each quote against the original message.</div>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="req-title" className="block text-xs font-semibold text-navy mb-1.5">
              Project Name
            </label>
            <input
              id="req-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Cake Ordering Website"
              className="w-full h-10 px-3 rounded-lg border border-line bg-canvas text-sm text-navy focus:bg-white focus:border-teal transition-colors"
            />
          </div>
          <div>
            <label htmlFor="req-client" className="block text-xs font-semibold text-navy mb-1.5">
              Client Name
            </label>
            <input
              id="req-client"
              type="text"
              value={clientName}
              onChange={(e) => setClientName(e.target.value)}
              placeholder="e.g. Hearth & Crumb Bakery"
              className="w-full h-10 px-3 rounded-lg border border-line bg-canvas text-sm text-navy focus:bg-white focus:border-teal transition-colors"
            />
          </div>
        </div>

        <div>
          <label htmlFor="req-profile" className="block text-xs font-semibold text-navy mb-1.5">
            Project Domain Profile
          </label>
          <select
            id="req-profile"
            value={profile}
            onChange={(e) => setProfile(e.target.value as 'ecommerce' | 'general' | 'booking')}
            className="w-full h-10 px-3 rounded-lg border border-line bg-canvas text-sm text-navy focus:bg-white focus:border-teal transition-colors"
          >
            <option value="ecommerce">E-commerce / Cake Ordering (full Decision Dependency pack)</option>
            <option value="general">General Website (core extraction &amp; manual decisions)</option>
            <option value="booking">Booking / Scheduling (core extraction &amp; manual decisions)</option>
          </select>
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label htmlFor="req-text" className="text-xs font-semibold text-navy">
              Original Client Message <span className="text-missing">*</span>
            </label>
            <button
              type="button"
              onClick={fillDemo}
              className="inline-flex items-center gap-1 text-xs font-semibold text-teal-dark hover:text-navy transition-colors"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Use cake-order sample</span>
            </button>
          </div>
          <div className="mb-2.5">
            <FileVoiceToolbar
              onImport={(parsed) => {
                setText(parsed.cleanedText);
                if (!title.trim() && parsed.suggestedTitle) setTitle(parsed.suggestedTitle);
                if (!clientName.trim() && parsed.suggestedClient) setClientName(parsed.suggestedClient);
                setError(null);
                pushToast('success', parsed.summary);
              }}
              onTranscriptFinal={(chunk) => {
                setText((prev) => {
                  const next = prev.trim() ? `${prev.trim()} ${chunk}` : chunk;
                  return next.slice(0, 20000);
                });
              }}
            />
          </div>
          <textarea
            id="req-text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={6}
            maxLength={20000}
            placeholder={CAKE_DEMO_MSG}
            className="w-full p-3.5 rounded-xl border border-line bg-canvas font-serif text-base leading-relaxed text-navy placeholder:text-muted focus:bg-white focus:border-teal transition-colors"
          />
          <div className="flex items-center justify-between mt-1.5 text-[11px] text-ink-muted">
            <span className="inline-flex items-center gap-1">
              <ShieldCheck className="w-3.5 h-3.5 text-teal" />
              Stored verbatim with SHA-256 hash (plain text, never rendered as HTML)
            </span>
            <span className="font-mono">{text.length.toLocaleString()} / 20,000</span>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-missing-border bg-missing-bg px-4 py-3 text-xs text-missing-text font-medium">
            {error}
          </div>
        )}

        <div className="flex items-center justify-end gap-3 pt-2 border-t border-line">
          <button
            type="button"
            onClick={() => navigate('/app/overview')}
            className="h-10 px-4 rounded-lg border border-line text-sm font-semibold text-navy hover:bg-canvas transition-colors"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="btn-primary-gradient inline-flex items-center gap-2 h-10 px-5 rounded-lg text-white text-sm font-semibold shadow-sm disabled:opacity-60"
          >
            <span>Analyse Request</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </form>
    </div>
  );
}
