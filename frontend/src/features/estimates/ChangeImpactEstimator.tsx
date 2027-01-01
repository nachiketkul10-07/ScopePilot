import { Minus, Plus, TrendingUp } from 'lucide-react';
import {
  formatSignedDelta,
  type ChangeEstimate,
  type ProjectEstimateConfig,
} from './estimator';

interface ChangeImpactEstimatorProps {
  kind: 'addition' | 'modification' | 'removal' | 'unchanged';
  estimate: ChangeEstimate;
  config: ProjectEstimateConfig;
  disabled?: boolean;
  onChange: (next: ChangeEstimate) => void;
}

export function ChangeImpactEstimator({
  kind,
  estimate,
  config,
  disabled = false,
  onChange,
}: ChangeImpactEstimatorProps) {
  if (kind === 'unchanged') return null;

  const delta = formatSignedDelta(estimate.hours, config);
  const isRemoval = estimate.hours < 0;

  return (
    <div className="mt-3 rounded-xl border border-teal-border bg-teal-tint/45 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2.5">
      <div className="flex items-center gap-2 text-xs">
        <TrendingUp className={`w-3.5 h-3.5 shrink-0 ${isRemoval ? 'text-confirmed' : 'text-teal'}`} />
        <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
          Scope Delta:
        </span>
        <span className={`font-mono font-bold ${isRemoval ? 'text-confirmed-text' : 'text-navy'}`}>
          {delta.hoursText} · {delta.daysText} · {delta.costText}
        </span>
      </div>

      <div className="inline-flex items-center gap-1">
        <div className="inline-flex items-center rounded-lg border border-line bg-surface overflow-hidden focus-within:border-teal">
          <button
            type="button"
            disabled={disabled}
            aria-label="Decrease hours"
            title="Decrease hours"
            onClick={() => onChange({ ...estimate, hours: estimate.hours - 1, custom: true })}
            className="w-6 h-6 inline-flex items-center justify-center border-r border-line bg-canvas text-ink-muted hover:text-navy hover:bg-surface transition-colors disabled:opacity-40 disabled:pointer-events-none"
          >
            <Minus className="w-3 h-3" />
          </button>
          <input
            type="number"
            disabled={disabled}
            step={1}
            value={estimate.hours}
            aria-label="Scope change hours delta"
            onChange={(e) =>
              onChange({ ...estimate, hours: Number(e.target.value) || 0, custom: true })
            }
            className="w-14 h-6 px-1.5 bg-surface text-navy text-[10px] font-mono text-center focus:outline-none disabled:opacity-60 [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
          />
          <button
            type="button"
            disabled={disabled}
            aria-label="Increase hours"
            title="Increase hours"
            onClick={() => onChange({ ...estimate, hours: estimate.hours + 1, custom: true })}
            className="w-6 h-6 inline-flex items-center justify-center border-l border-line bg-canvas text-ink-muted hover:text-navy hover:bg-surface transition-colors disabled:opacity-40 disabled:pointer-events-none"
          >
            <Plus className="w-3 h-3" />
          </button>
        </div>
        <span className="text-[10px] font-mono text-ink-muted">h</span>
      </div>
    </div>
  );
}
