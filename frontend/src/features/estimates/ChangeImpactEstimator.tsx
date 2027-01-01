import { TrendingUp } from 'lucide-react';
import {
  formatSignedDelta,
  TSHIRT_HOURS,
  type ChangeEstimate,
  type ProjectEstimateConfig,
  type TShirtSize,
} from './estimator';

const SIZES: TShirtSize[] = ['S', 'M', 'L', 'XL'];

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

      <div className="flex items-center gap-1.5">
        <div className="inline-flex items-center rounded-lg border border-line bg-surface p-0.5">
          {SIZES.map((sz) => {
            const hrs = kind === 'removal' ? -TSHIRT_HOURS[sz] : TSHIRT_HOURS[sz];
            const active = !estimate.custom && estimate.size === sz;
            return (
              <button
                key={sz}
                type="button"
                disabled={disabled}
                onClick={() => onChange({ size: sz, hours: hrs, custom: false })}
                className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold transition-colors disabled:opacity-60 ${
                  active ? 'bg-teal text-white' : 'text-ink-muted hover:text-navy'
                }`}
              >
                {sz}
              </button>
            );
          })}
        </div>
        <label className="inline-flex items-center gap-1 text-[10px] font-mono text-ink-muted">
          <input
            type="number"
            disabled={disabled}
            step={1}
            value={estimate.hours}
            aria-label="Scope change hours delta"
            onChange={(e) =>
              onChange({ ...estimate, hours: Number(e.target.value) || 0, custom: true })
            }
            className="w-14 h-6 px-1.5 rounded border border-line bg-surface text-navy text-[10px] font-mono text-center disabled:opacity-60"
          />
          <span>h</span>
        </label>
      </div>
    </div>
  );
}
