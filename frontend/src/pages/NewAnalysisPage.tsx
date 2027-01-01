import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, Loader2, ShieldCheck, Sparkles } from 'lucide-react';
import { api } from '../lib/api';
import { useWorkspace } from '../context/WorkspaceContext';
import { FileVoiceToolbar } from '../features/ingestion/FileVoiceToolbar';

const samples = [
  ['Online store','Festival ordering site','Hearth & Crumb Bakery','I need a website where customers can order cakes and pay online. Keep it simple, and I want it before the festival season.'],
  ['Booking','Wash reservations','Clear Water','We need a website where customers can book a car wash, choose a time slot and pay when they arrive.'],
  ['Portfolio','Studio portfolio','Studio North','We need a portfolio site for our design studio with project galleries and an enquiry form. We want to launch before our next exhibition.'],
];
function detectProfile(message:string) {
  if (/\b(book(ing)?s?|reservations?|appointments?|schedule|time slots?)\b/i.test(message)) return 'booking';
  if (/\b(order(s|ing)?|cart|checkout|sales?|sell(ing)?|buy|products?|shop|store|e-commerce)\b/i.test(message)) return 'ecommerce';
  return 'general';
}

export function NewAnalysisPage() {
  const {user} = useWorkspace();
  return user ? <AnalysisForm key={user.id} storageKey={'scopepilot_draft_'+user.id}/> : null;
}

function AnalysisForm({storageKey}:{storageKey:string}) {
  const navigate = useNavigate();
  const { refreshWorkspace, openAnalysis, pushToast } = useWorkspace();
  const [draft] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem(storageKey) || '{}'); } catch {return {};}
  });
  const [title, setTitle] = useState<string>(draft.title || '');
  const [clientName, setClientName] = useState<string>(draft.clientName || '');
  const [profile, setProfile] = useState<string>(draft.profile || 'auto');
  const [text, setText] = useState<string>(draft.text || '');
  const [saved, setSaved] = useState(false);
  const detected = detectProfile(text);
  React.useEffect(() => {
    try {
      if (text || title || clientName) sessionStorage.setItem(storageKey, JSON.stringify({text,title,clientName,profile}));
      else sessionStorage.removeItem(storageKey);
      setSaved(true);
    } catch {setSaved(false);}
  }, [storageKey,text,title,clientName,profile]);
  const [submitting, setSubmitting] = useState(false);
  const [progressStep, setProgressStep] = useState('');
  const [error, setError] = useState<string | null>(null);

  function fillDemo(index:number) {
    if ((text || title || clientName) && !window.confirm('Replace the current draft with this example?')) return;
    const [,name,client,message] = samples[index];
    setTitle(name); setClientName(client); setProfile('auto'); setText(message);
    setError(null);
  }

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
        profile: profile === 'auto' ? detected : profile,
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
      try {sessionStorage.removeItem(storageKey);} catch { /* Storage disabled */ }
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
        <h1 className="text-2xl font-bold text-navy tracking-tight">New analysis</h1>
        <p className="text-sm text-ink-muted mt-1">
          Paste the client’s own words or import a file. You’ll review the findings before anything is approved.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="relative bg-surface border border-line rounded-2xl p-6 sm:p-8 shadow-card flex flex-col gap-5 overflow-hidden"
      >
        {/* Subtle scan-line animation while analysing */}
        {submitting && (
          <div role="status" className="absolute inset-0 bg-white/80 backdrop-blur-[1px] z-20 flex flex-col items-center justify-center p-6 text-center">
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
              placeholder="e.g. Online reservations"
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
              placeholder="e.g. Studio North"
              className="w-full h-10 px-3 rounded-lg border border-line bg-canvas text-sm text-navy focus:bg-white focus:border-teal transition-colors"
            />
          </div>
        </div>

        <div>
          <label htmlFor="req-profile" className="block text-xs font-semibold text-navy mb-1.5">
            Website type
          </label>
          <select
            id="req-profile"
            value={profile}
            onChange={(e) => setProfile(e.target.value)}
            className="w-full h-10 px-3 rounded-lg border border-line bg-canvas text-sm text-navy focus:bg-white focus:border-teal transition-colors"
          >
            <option value="auto">Suggest from message{ text.trim() ? ' · '+({general:'General website',booking:'Bookings',ecommerce:'Online store'})[detected] : ''}</option>
            <option value="ecommerce">Online store</option>
            <option value="general">General website</option>
            <option value="booking">Bookings and appointments</option>
          </select>
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label htmlFor="req-text" className="text-xs font-semibold text-navy">
              Original Client Message <span className="text-missing">*</span>
            </label>
            <select aria-label="Try an example" className="text-xs text-teal-dark font-semibold bg-transparent" value=""
              onChange={e => fillDemo(Number(e.target.value))} disabled={submitting}>
              <option value="" disabled>Try an example</option>
              {samples.map(([label],index) => <option key={label} value={index}>{label}</option>)}
            </select>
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
            placeholder="We need a site where customers can book an appointment, choose a time and…" readOnly={submitting}
            className="w-full p-3.5 rounded-xl border border-line bg-canvas font-serif text-base leading-relaxed text-navy placeholder:text-muted focus:bg-white focus:border-teal transition-colors"
          />
          <div className="flex items-center justify-between mt-1.5 text-[11px] text-ink-muted">
            <span className="inline-flex items-center gap-1">
              <ShieldCheck className="w-3.5 h-3.5 text-teal" />
              {saved && (text || title || clientName) ? 'Draft saved in this tab' : 'The original message stays unchanged.'}
            </span>
            <span className="font-mono">{text.length.toLocaleString()} / 20,000</span>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-missing-border bg-missing-bg px-4 py-3 text-xs text-missing-text font-medium">
            {error}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-end gap-3 pt-2 border-t border-line">
          {(title || clientName || text) && <button type="button" disabled={submitting} className="text-xs text-teal-dark mr-auto" onClick={() => {
            if (!window.confirm('Clear the current unsent draft?')) return;
            setTitle(''); setClientName(''); setText(''); setProfile('auto'); setError(null);
          }}>Clear draft</button>}
          <button
            type="button"
            onClick={() => navigate('/app/overview')}
            className="h-10 px-4 rounded-lg border border-line text-sm font-semibold text-navy hover:bg-canvas transition-colors"
          >
            Back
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
