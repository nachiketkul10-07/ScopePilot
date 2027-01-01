import { Calculator, Clock, DollarSign, SlidersHorizontal } from 'lucide-react';
import { useState } from 'react';
import {
  CURRENCY_SYMBOL,
  formatMoney,
  type CurrencyCode,
  type ProjectEstimateConfig,
} from './estimator';

interface EstimateBarProps {
  totalHours: number;
  totalDays: number;
  totalCost: number;
  config: ProjectEstimateConfig;
  onChangeConfig: (next: ProjectEstimateConfig) => void;
  compact?: boolean;
}

export function EstimateBar({
  totalHours,
  totalDays,
  totalCost,
  config,
  onChangeConfig,
  compact = false,
}: EstimateBarProps) {
  const [showSettings, setShowSettings] = useState(false);

  return (
    <div className="bg-surface border border-line rounded-xl p-4 shadow-card flex flex-col gap-3 no-print">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="w-8 h-8 rounded-lg bg-teal-tint border border-teal-border text-teal flex items-center justify-center shrink-0">
            <Calculator className="w-4 h-4" />
          </span>
          <div>
            <div className="text-[11px] font-mono font-semibold uppercase tracking-wider text-ink-muted">
              Live Project Estimate
            </div>
            <div className={`font-bold text-navy tracking-tight flex flex-wrap items-center gap-x-2.5 gap-y-0.5 ${compact ? 'text-sm' : 'text-lg'}`}>
              <span>{totalHours} hrs</span>
              <span className="text-muted">·</span>
              <span className="inline-flex items-center gap-1">
                <Clock className="w-3.5 h-3.5 text-teal" />
                {totalDays} {totalDays === 1 ? 'day' : 'days'}
              </span>
              <span className="text-muted">·</span>
              <span className="text-teal-dark inline-flex items-center gap-0.5">
                {formatMoney(totalCost, config.currency)}
              </span>
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setShowSettings((v) => !v)}
          className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg border border-line bg-canvas text-xs font-semibold text-navy hover:border-teal transition-colors"
        >
          <SlidersHorizontal className="w-3.5 h-3.5 text-teal" />
          <span>
            {CURRENCY_SYMBOL[config.currency]}
            {config.hourlyRate}/hr · {config.hoursPerDay}h/day
          </span>
        </button>
      </div>

      {showSettings && (
        <div className="pt-3 border-t border-line grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div>
            <label className="block text-[10px] font-mono uppercase text-ink-muted mb-1">
              Currency
            </label>
            <select
              value={config.currency}
              onChange={(e) =>
                onChangeConfig({ ...config, currency: e.target.value as CurrencyCode })
              }
              className="w-full h-8 px-2.5 rounded-lg border border-line bg-canvas text-navy font-semibold"
            >
              <option value="USD">USD ($)</option>
              <option value="INR">INR (₹)</option>
              <option value="EUR">EUR (€)</option>
              <option value="GBP">GBP (£)</option>
            </select>
          </div>
          <div>
            <label className="block text-[10px] font-mono uppercase text-ink-muted mb-1 inline-flex items-center gap-1">
              <DollarSign className="w-3 h-3" />
              <span>Hourly Rate ({CURRENCY_SYMBOL[config.currency]})</span>
            </label>
            <input
              type="number"
              min={0}
              step={5}
              value={config.hourlyRate}
              onChange={(e) =>
                onChangeConfig({ ...config, hourlyRate: Math.max(0, Number(e.target.value) || 0) })
              }
              className="w-full h-8 px-2.5 rounded-lg border border-line bg-canvas text-navy font-mono"
            />
          </div>
          <div>
            <label className="block text-[10px] font-mono uppercase text-ink-muted mb-1">
              Hours / Work Day
            </label>
            <input
              type="number"
              min={1}
              max={16}
              value={config.hoursPerDay}
              onChange={(e) =>
                onChangeConfig({
                  ...config,
                  hoursPerDay: Math.max(1, Math.min(16, Number(e.target.value) || 6)),
                })
              }
              className="w-full h-8 px-2.5 rounded-lg border border-line bg-canvas text-navy font-mono"
            />
          </div>
        </div>
      )}
    </div>
  );
}
