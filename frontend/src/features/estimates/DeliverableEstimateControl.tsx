import {
  formatMoney,
  TSHIRT_HOURS,
  type CurrencyCode,
  type DeliverableEstimate,
  type TShirtSize,
} from './estimator';

const SIZES: TShirtSize[] = ['S', 'M', 'L', 'XL'];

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

  return (
    <div
      className={`flex flex-wrap items-center gap-1.5 no-print ${compact ? '' : 'mt-2 pt-2 border-t border-line/70'}`}
      onClick={(e) => e.stopPropagation()}
    >
      <div className="inline-flex items-center rounded-lg border border-line bg-canvas p-0.5">
        {SIZES.map((sz) => {
          const active = !estimate.custom && estimate.size === sz;
          return (
            <button
              key={sz}
              type="button"
              title={`${sz} (${TSHIRT_HOURS[sz]} hrs)`}
              onClick={() => onChange({ size: sz, hours: TSHIRT_HOURS[sz], custom: false })}
              className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold transition-colors ${
                active
                  ? 'bg-teal text-white'
                  : 'text-ink-muted hover:text-navy hover:bg-surface'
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
          min={0}
          max={500}
          aria-label="Estimated hours"
          value={estimate.hours}
          onChange={(e) => {
            const hrs = Math.max(0, Number(e.target.value) || 0);
            onChange({ ...estimate, hours: hrs, custom: true });
          }}
          className="w-12 h-6 px-1.5 rounded border border-line bg-surface text-navy text-[10px] font-mono text-center focus:border-teal"
        />
        <span>h</span>
      </label>

      <span className="text-[10px] font-mono font-semibold text-teal-dark ml-auto">
        {formatMoney(cost, currency)}
      </span>
    </div>
  );
}
