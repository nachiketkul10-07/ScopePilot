import { Link } from 'react-router-dom';
import { ArrowRight, ShieldAlert, ShieldCheck, ShieldHalf, Wrench } from 'lucide-react';
import type { ReadinessReport } from './readinessMetrics';

interface ScopeReadinessWidgetProps {
  report: ReadinessReport;
}

export function ScopeReadinessWidget({ report }: ScopeReadinessWidgetProps) {
  const { score, risk, lowestFactor, factors } = report;

  const radius = 56;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (score / 100) * circumference;

  const ringColor =
    risk === 'Low' ? '#28734E' : risk === 'Medium' ? '#B77932' : '#A13D47';

  const riskBadgeClass =
    risk === 'Low'
      ? 'bg-confirmed-bg text-confirmed-text border-confirmed-border'
      : risk === 'Medium'
        ? 'bg-unclear-bg text-unclear-text border-unclear-border'
        : 'bg-missing-bg text-missing-text border-missing-border';

  const RiskIcon = risk === 'Low' ? ShieldCheck : risk === 'Medium' ? ShieldHalf : ShieldAlert;

  return (
    <div className="bg-surface border border-line rounded-2xl p-6 shadow-card grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
      {/* Left: Circular Gauge + Risk Meter */}
      <div className="lg:col-span-4 flex flex-col sm:flex-row lg:flex-col items-center justify-center gap-4 lg:border-r lg:border-line lg:pr-6">
        <div className="relative w-36 h-36 shrink-0">
          <svg className="w-full h-full -rotate-90" viewBox="0 0 140 140" aria-label={`Scope readiness score ${score}%`}>
            <circle
              cx="70"
              cy="70"
              r={radius}
              fill="none"
              stroke="#E6DDD4"
              strokeWidth="12"
            />
            <circle
              cx="70"
              cy="70"
              r={radius}
              fill="none"
              stroke={ringColor}
              strokeWidth="12"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={offset}
              className="transition-all duration-700 ease-out"
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-3xl font-extrabold text-navy tracking-tight leading-none">
              {score}%
            </span>
            <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted mt-1">
              Ready
            </span>
          </div>
        </div>

        <div className="flex flex-col items-center sm:items-start lg:items-center text-center sm:text-left lg:text-center gap-2">
          <div className="text-sm font-bold text-navy">Scope Readiness &amp; Risk</div>
          <span className={`inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full border ${riskBadgeClass}`}>
            <RiskIcon className="w-3.5 h-3.5" />
            <span>{risk} Risk</span>
          </span>

          {/* Visual 3-segment risk meter */}
          <div className="w-40 grid grid-cols-3 gap-1 mt-0.5" aria-hidden="true">
            <div className={`h-1.5 rounded-full ${risk === 'High' ? 'bg-missing' : 'bg-line'}`} />
            <div className={`h-1.5 rounded-full ${risk === 'Medium' ? 'bg-unclear' : 'bg-line'}`} />
            <div className={`h-1.5 rounded-full ${risk === 'Low' ? 'bg-confirmed' : 'bg-line'}`} />
          </div>

          {lowestFactor.score < 100 && (
            <Link
              to={lowestFactor.to}
              className="btn-primary-gradient mt-1 inline-flex items-center gap-1.5 h-8 px-3.5 rounded-lg text-white text-xs font-semibold shadow-sm"
            >
              <Wrench className="w-3.5 h-3.5" />
              <span>Fix {lowestFactor.label}</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          )}
        </div>
      </div>

      {/* Right: 5 Breakdown Bars */}
      <div className="lg:col-span-8 flex flex-col gap-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-navy">Readiness Breakdown</h2>
          <span className="text-[11px] font-mono text-ink-muted">
            Lowest bar: <strong className="text-navy">{lowestFactor.label} ({lowestFactor.score}%)</strong>
          </span>
        </div>

        <div className="flex flex-col gap-3">
          {factors.map((f) => {
            const isLowest = f.key === lowestFactor.key && f.score < 100;
            const barColor =
              f.tone === 'confirmed'
                ? 'bg-confirmed'
                : f.tone === 'unclear'
                  ? 'bg-unclear'
                  : 'bg-missing';

            return (
              <div
                key={f.key}
                className={`rounded-xl border p-3 transition-colors ${
                  isLowest ? 'border-teal-border bg-teal-tint/35' : 'border-line bg-canvas/55'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs mb-1.5">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-navy">{f.label}</span>
                    <span className="font-mono text-[10px] text-ink-muted">{f.valueText}</span>
                    {isLowest && (
                      <span className="text-[9px] font-mono font-bold uppercase px-1.5 py-0.5 rounded bg-teal text-white">
                        Priority
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2.5">
                    <span className="font-mono font-bold text-navy">{f.score}%</span>
                    <Link
                      to={f.to}
                      className="inline-flex items-center gap-1 text-[11px] font-semibold text-teal-dark hover:text-navy transition-colors"
                    >
                      <span>{f.cta}</span>
                      <ArrowRight className="w-3 h-3" />
                    </Link>
                  </div>
                </div>
                <div className="h-2 rounded-full bg-line overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-700 ease-out ${barColor}`}
                    style={{ width: `${f.score}%` }}
                  />
                </div>
                <p className="text-[11px] text-ink-muted mt-1">{f.detail}</p>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
