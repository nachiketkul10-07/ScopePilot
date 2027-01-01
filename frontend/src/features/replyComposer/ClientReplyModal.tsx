import { useEffect, useState } from 'react';
import { Check, Copy, Mail, MessageCircle, Sparkles, X } from 'lucide-react';
import { generateClientReply, type ReplyContext, type ReplyTone } from './replyTemplates';

interface ClientReplyModalProps {
  open: boolean;
  onClose: () => void;
  context: ReplyContext;
}

const TONES: { key: ReplyTone; label: string; desc: string }[] = [
  { key: 'friendly', label: 'Friendly', desc: 'Warm & conversational' },
  { key: 'professional', label: 'Professional', desc: 'Structured & formal' },
  { key: 'concise', label: 'Concise', desc: 'Best for WhatsApp / Slack' },
];

export function ClientReplyModal({ open, onClose, context }: ClientReplyModalProps) {
  const [tone, setTone] = useState<ReplyTone>('friendly');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!open) return;
    const draft = generateClientReply(context, tone);
    setSubject(draft.subject);
    setBody(draft.body);
    setCopied(false);
    // Regenerate when opened or tone switched
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, tone]);

  useEffect(() => {
    if (!open) return;
    const onEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onEsc);
    return () => window.removeEventListener('keydown', onEsc);
  }, [open, onClose]);

  if (!open) return null;

  const handleCopy = async () => {
    const full = `${body}`.trim();
    try {
      await navigator.clipboard.writeText(full);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      // Fallback textarea copy
      const ta = document.createElement('textarea');
      ta.value = full;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    }
  };

  const whatsappUrl = `https://wa.me/?text=${encodeURIComponent(body.trim())}`;
  const mailtoUrl = `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body.trim())}`;

  return (
    <div
      className="fixed inset-0 z-50 bg-navy/50 backdrop-blur-[1px] flex items-center justify-center p-4 no-print"
      onClick={onClose}
    >
      <div
        className="bg-surface border border-line rounded-2xl w-full max-w-2xl shadow-elevated overflow-hidden flex flex-col max-h-[90vh]"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label="Draft Client Reply"
      >
        {/* Header */}
        <div className="px-6 py-4 border-b border-line bg-canvas/60 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <span className="w-9 h-9 rounded-xl bg-teal-tint border border-teal-border text-teal flex items-center justify-center">
              <Sparkles className="w-4 h-4" />
            </span>
            <div>
              <h2 className="text-base font-bold text-navy">Client Reply Composer</h2>
              <p className="text-xs text-ink-muted">
                {context.kind === 'decisions'
                  ? `Drafted from ${context.openDecisions.length} open question(s)`
                  : `Drafted against Baseline v${context.baselineNumber}`}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close reply composer"
            className="p-1.5 rounded-lg text-ink-muted hover:text-navy hover:bg-canvas"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 overflow-y-auto flex flex-col gap-4">
          {/* Tone Switcher */}
          <div>
            <div className="text-[11px] font-mono font-semibold uppercase tracking-wider text-ink-muted mb-2">
              Tone
            </div>
            <div className="grid grid-cols-3 gap-2">
              {TONES.map((t) => (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => setTone(t.key)}
                  className={`p-2.5 rounded-xl border text-left transition-all ${
                    tone === t.key
                      ? 'border-teal bg-teal-tint ring-1 ring-teal/30'
                      : 'border-line bg-canvas hover:bg-surface'
                  }`}
                >
                  <div className="text-xs font-bold text-navy">{t.label}</div>
                  <div className="text-[10px] text-ink-muted mt-0.5">{t.desc}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Email Subject */}
          <div>
            <label htmlFor="reply-subject" className="block text-[11px] font-mono font-semibold uppercase tracking-wider text-ink-muted mb-1">
              Email Subject
            </label>
            <input
              id="reply-subject"
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="w-full h-9 px-3 rounded-lg border border-line bg-canvas text-xs text-navy font-medium focus:bg-white focus:border-teal"
            />
          </div>

          {/* Editable Message Preview */}
          <div>
            <div className="flex items-center justify-between mb-1">
              <label htmlFor="reply-body" className="text-[11px] font-mono font-semibold uppercase tracking-wider text-ink-muted">
                Editable Message Preview
              </label>
              <span className="text-[10px] font-mono text-ink-muted">{body.length} chars</span>
            </div>
            <textarea
              id="reply-body"
              rows={10}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="w-full p-3.5 rounded-xl border border-line bg-canvas font-sans text-sm leading-relaxed text-navy focus:bg-white focus:border-teal"
            />
          </div>
        </div>

        {/* Footer Actions */}
        <div className="px-6 py-4 border-t border-line bg-canvas/50 flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <a
              href={whatsappUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg bg-confirmed-bg border border-confirmed-border text-confirmed-text text-xs font-semibold hover:bg-confirmed hover:text-white transition-colors"
            >
              <MessageCircle className="w-3.5 h-3.5" />
              <span>Open in WhatsApp</span>
            </a>
            <a
              href={mailtoUrl}
              className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg bg-info-bg border border-info-border text-info-text text-xs font-semibold hover:bg-info hover:text-white transition-colors"
            >
              <Mail className="w-3.5 h-3.5" />
              <span>Open in Email</span>
            </a>
          </div>

          <button
            type="button"
            onClick={handleCopy}
            className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-lg text-white text-xs font-semibold shadow-sm"
          >
            {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
            <span>{copied ? 'Copied!' : 'Copy to Clipboard'}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
