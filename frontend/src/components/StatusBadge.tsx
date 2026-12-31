import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  CircleSlash,
  Clock,
  HelpCircle,
  MinusCircle,
  PlusCircle,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';

type BadgeVariant =
  | 'confirmed'
  | 'unclear'
  | 'missing'
  | 'contradiction'
  | 'safe'
  | 'on_hold'
  | 'conditional'
  | 'open'
  | 'answered'
  | 'dismissed'
  | 'rejected'
  | 'suggested'
  | 'edited'
  | 'approved'
  | 'superseded'
  | 'addition'
  | 'modification'
  | 'removal'
  | 'unchanged'
  | 'accepted'
  | 'deferred'
  | 'proposed'
  | 'info'
  | 'to_be_confirmed';

const CONFIG: Record<BadgeVariant, { label: string; classes: string; icon: React.ComponentType<{ className?: string }> }> = {
  confirmed: { label: 'Confirmed', classes: 'bg-confirmed-bg text-confirmed-text border-confirmed-border', icon: CheckCircle2 },
  safe: { label: 'Safe to start', classes: 'bg-confirmed-bg text-confirmed-text border-confirmed-border', icon: ShieldCheck },
  answered: { label: 'Resolved', classes: 'bg-confirmed-bg text-confirmed-text border-confirmed-border', icon: CheckCircle2 },
  approved: { label: 'Approved', classes: 'bg-confirmed-bg text-confirmed-text border-confirmed-border', icon: ShieldCheck },
  accepted: { label: 'Accepted', classes: 'bg-confirmed-bg text-confirmed-text border-confirmed-border', icon: CheckCircle2 },
  addition: { label: 'Added', classes: 'bg-confirmed-bg text-confirmed-text border-confirmed-border', icon: PlusCircle },

  unclear: { label: 'Unclear', classes: 'bg-unclear-bg text-unclear-text border-unclear-border', icon: HelpCircle },
  conditional: { label: 'Conditional', classes: 'bg-unclear-bg text-unclear-text border-unclear-border', icon: AlertTriangle },
  open: { label: 'Open decision', classes: 'bg-unclear-bg text-unclear-text border-unclear-border', icon: Clock },
  modification: { label: 'Modified', classes: 'bg-unclear-bg text-unclear-text border-unclear-border', icon: AlertTriangle },
  deferred: { label: 'Deferred', classes: 'bg-unclear-bg text-unclear-text border-unclear-border', icon: Clock },
  to_be_confirmed: { label: 'To be confirmed', classes: 'bg-unclear-bg text-unclear-text border-unclear-border', icon: HelpCircle },

  missing: { label: 'Missing', classes: 'bg-missing-bg text-missing-text border-missing-border', icon: AlertTriangle },
  contradiction: { label: 'Contradiction', classes: 'bg-missing-bg text-missing-text border-missing-border', icon: AlertTriangle },
  on_hold: { label: 'On hold', classes: 'bg-missing-bg text-missing-text border-missing-border', icon: CircleSlash },
  rejected: { label: 'Rejected', classes: 'bg-missing-bg text-missing-text border-missing-border', icon: CircleSlash },
  removal: { label: 'Removed', classes: 'bg-missing-bg text-missing-text border-missing-border', icon: MinusCircle },

  suggested: { label: 'Awaiting review', classes: 'bg-info-bg text-info-text border-info-border', icon: Sparkles },
  edited: { label: 'Edited', classes: 'bg-info-bg text-info-text border-info-border', icon: Sparkles },
  info: { label: 'AI suggestion', classes: 'bg-info-bg text-info-text border-info-border', icon: Sparkles },
  proposed: { label: 'Proposed', classes: 'bg-info-bg text-info-text border-info-border', icon: Sparkles },

  dismissed: { label: 'Dismissed', classes: 'bg-slate-100 text-slate-600 border-slate-200', icon: MinusCircle },
  superseded: { label: 'Superseded', classes: 'bg-slate-100 text-slate-600 border-slate-200', icon: Clock },
  unchanged: { label: 'Unchanged', classes: 'bg-slate-100 text-slate-600 border-slate-200', icon: CheckCircle2 },
};

export function StatusBadge({
  variant,
  labelOverride,
  className = '',
}: {
  variant: string;
  labelOverride?: string;
  className?: string;
}) {
  const key = (variant in CONFIG ? variant : 'info') as BadgeVariant;
  const cfg = CONFIG[key];
  const Icon = cfg.icon;
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md border text-xs font-semibold whitespace-nowrap ${cfg.classes} ${className}`}
    >
      <Icon className="w-3 h-3 shrink-0" aria-hidden="true" />
      <span>{labelOverride || cfg.label}</span>
    </span>
  );
}
