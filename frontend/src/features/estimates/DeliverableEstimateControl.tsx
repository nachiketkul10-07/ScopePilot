import { Minus, Plus } from 'lucide-react';
import {
  formatMoney,
  type CurrencyCode,
  type DeliverableEstimate,
} from './estimator';

const MIN_HOURS = 0;
const MAX_HOURS = 500;

interface DeliverableEstimateControlProps {
  estimate: DeliverableEstimate;
  hourlyRate: number;
  currency: CurrencyCode;
  onChange: (next: DeliverableEstimate) => void;
  compact?: boolean;
}

export function DeliverableEstimateControl({
  estimate,
  hourlyRate,
  currency,
  onChange,
  compact = false,
}: DeliverableEstimateControlProps) {
  const cost = estimate.hours * hourlyRate;

  const updateHours = (rawHours: number) => {
    const hrs = Math.min(MAX_HOURS, Math.max(MIN_HOURS, rawHours));
    onChange({ ...estimate, hours: hrs, custom: true });
  };

  return (
    <div
      className={`flex flex-wrap items-center gap-1.5 no-print ${compact ? '' : 'mt-2 pt-2 border-t border-line/70'}`}
      onClick={(e) => e.stopPropagation()}
    >
      <div className="inline-flex items-center gap-1">
        <div className="inline-flex items-center rounded-lg border border-line bg-surface overflow-hidden focus-within:border-teal">
          <button
            type="button"
            aria-label="Decrease hours"
            title="Decrease hours"
            disabled={estimate.hours <= MIN_HOURS}
            onClick={() => updateHours(estimate.hours - 1)}
            className="w-6 h-6 inline-flex items-center justify-center border-r border-line bg-canvas text-ink-muted hover:text-navy hover:bg-surface transition-colors disabled:opacity-40 disabled:pointer-events-none"
          >
            <Minus className="w-3 h-3" />
          </button>
          <input
            type="number"
            min={MIN_HOURS}
            max={MAX_HOURS}
            aria-label="Estimated hours"
            value={estimate.hours}
            onChange={(e) => updateHours(Number(e.target.value) || 0)}
            className="w-12 h-6 px-1.5 bg-surface text-navy text-[10px] font-mono text-center focus:outline-none [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
          />
          <button
            type="button"
            aria-label="Increase hours"
            title="Increase hours"
            disabled={estimate.hours >= MAX_HOURS}
            onClick={() => updateHours(estimate.hours + 1)}
            className="w-6 h-6 inline-flex items-center justify-center border-l border-line bg-canvas text-ink-muted hover:text-navy hover:bg-surface transition-colors disabled:opacity-40 disabled:pointer-events-none"
          >
            <Plus className="w-3 h-3" />
          </button>
        </div>
        <span className="text-[10px] font-mono text-ink-muted">h</span>
      </div>

      <span className="text-[10px] font-mono font-semibold text-teal-dark ml-auto">
        {formatMoney(cost, currency)}
      </span>
    </div>
  );
}
