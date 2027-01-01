import { CalendarRange, Lock, ShieldCheck, AlertTriangle } from 'lucide-react';
import type { Deliverable, DecisionsWorkspace } from '../../types/api';
import {
  formatMoney,
  getDeliverableEstimate,
  type ProjectEstimateConfig,
} from '../estimates/estimator';

interface SprintRoadmapViewProps {
  ws: DecisionsWorkspace;
  estimateConfig: ProjectEstimateConfig;
  onSelectDecision: (decisionId: string) => void;
}

interface ScheduledLane {
  deliverable: Deliverable;
  startHour: number;
  endHour: number;
  hours: number;
  weekStart: number;
  weekSpan: number;
  blockerIds: string[];
  blockerCodes: string[];
}

export function SprintRoadmapView({
  ws,
  estimateConfig,
  onSelectDecision,
}: SprintRoadmapViewProps) {
  const hoursPerWeek = Math.max(8, estimateConfig.hoursPerDay * 5);

  const decisionByCode = new Map(ws.decisions.map((d) => [d.code, d]));
  const decisionById = new Map(ws.decisions.map((d) => [d.id, d]));

  // Schedule safe items starting Day 1 (Week 1), then conditional, then blocked items after safe lanes
  const ordered: Deliverable[] = [
    ...ws.safe_core,
    ...ws.conditional,
    ...ws.on_hold,
  ];

  // Use two parallel-ish developer tracks for safe vs waiting, or sequential accumulation
  let safeCursor = 0;
  let waitingCursor = Math.max(hoursPerWeek * 0.5, 0);

  const lanes: ScheduledLane[] = ordered.map((dl) => {
    const est = getDeliverableEstimate(estimateConfig, dl.code || dl.id, dl.name);
    const hours = Math.max(2, est.hours);
    const blockerCodes = dl.blocking_decisions || [];
    const blockerIds = blockerCodes
      .map((code) => decisionByCode.get(code)?.id || decisionById.get(code)?.id)
      .filter((id): id is string => Boolean(id));

    let startHour = 0;
    if (dl.readiness === 'safe') {
      startHour = safeCursor;
      safeCursor += hours * 0.85; // gentle overlap across sprints
    } else if (dl.readiness === 'conditional') {
      startHour = Math.max(hoursPerWeek * 0.35, waitingCursor * 0.5);
      waitingCursor = startHour + hours * 0.75;
    } else {
      startHour = Math.max(safeCursor > 0 ? Math.min(safeCursor, hoursPerWeek) : hoursPerWeek * 0.6, waitingCursor);
      waitingCursor = startHour + hours * 0.85;
    }

    const endHour = startHour + hours;
    return {
      deliverable: dl,
      startHour,
      endHour,
      hours,
      weekStart: startHour / hoursPerWeek,
      weekSpan: Math.max(0.28, hours / hoursPerWeek),
      blockerIds,
      blockerCodes,
    };
  });

  const maxHour = Math.max(hoursPerWeek * 3, ...lanes.map((l) => l.endHour), hoursPerWeek * 2);
  const weekCount = Math.max(3, Math.min(8, Math.ceil(maxHour / hoursPerWeek)));
  const totalTimelineWeeks = weekCount;

  const totalHours = lanes.reduce((sum, l) => sum + l.hours, 0);

  return (
    <div className="bg-surface border border-line rounded-2xl p-5 shadow-card flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <CalendarRange className="w-4 h-4 text-teal" />
          <div>
            <h3 className="text-sm font-bold text-navy">Sprint Roadmap &amp; Timeline</h3>
            <p className="text-[11px] text-ink-muted">
              Auto-scheduled from deliverable readiness, dependencies, and live effort estimates ({estimateConfig.hoursPerDay}h/day · {hoursPerWeek}h/week).
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-[10px] font-semibold">
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-confirmed-bg border border-confirmed-border text-confirmed-text">
            <ShieldCheck className="w-3 h-3" />
            Safe to Start Day 1 ({ws.safe_core.length})
          </span>
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-unclear-bg border border-unclear-border text-unclear-text">
            <Lock className="w-3 h-3" />
            Waiting on Client ({ws.on_hold.length + ws.conditional.length})
          </span>
        </div>
      </div>

      {lanes.length === 0 ? (
        <div className="rounded-xl border border-dashed border-line bg-canvas p-8 text-center text-xs text-ink-muted">
          No deliverables scheduled yet. Run analysis or resolve findings first.
        </div>
      ) : (
        <div className="overflow-x-auto pb-1">
          <div className="min-w-[680px]">
            {/* Week header grid */}
            <div className="grid grid-cols-12 border-b border-line pb-2 mb-2 text-[10px] font-mono font-semibold text-ink-muted uppercase tracking-wider">
              <div className="col-span-4 pr-3">Deliverable</div>
              <div className="col-span-8 grid" style={{ gridTemplateColumns: `repeat(${weekCount}, minmax(0, 1fr))` }}>
                {Array.from({ length: weekCount }).map((_, idx) => (
                  <div
                    key={idx}
                    className="pl-2 border-l border-line/80 first:border-l-0"
                  >
                    Week {idx + 1}
                    {idx === 0 && (
                      <span className="ml-1.5 text-[9px] text-confirmed-text normal-case font-sans font-semibold">
                        (Day 1)
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>

            {/* Deliverable lanes */}
            <div className="flex flex-col gap-2">
              {lanes.map((lane) => {
                const { deliverable: dl } = lane;
                const isSafe = dl.readiness === 'safe';
                const isHold = dl.readiness === 'on_hold';
                const leftPct = Math.min(92, (lane.weekStart / totalTimelineWeeks) * 100);
                const widthPct = Math.max(10, Math.min(100 - leftPct, (lane.weekSpan / totalTimelineWeeks) * 100));
                const cost = lane.hours * estimateConfig.hourlyRate;

                const barClasses = isSafe
                  ? 'bg-confirmed text-white border-confirmed'
                  : isHold
                    ? 'bg-unclear-bg text-unclear-text border-unclear border-dashed'
                    : 'bg-unclear-bg/75 text-unclear-text border-unclear-border';

                return (
                  <div
                    key={dl.id}
                    className="grid grid-cols-12 items-center py-1.5 px-1 rounded-xl hover:bg-canvas/70 transition-colors"
                  >
                    <div className="col-span-4 pr-3 min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-[10px] font-semibold text-teal-dark bg-teal-tint px-1.5 py-0.5 rounded shrink-0">
                          {dl.code}
                        </span>
                        <span className="text-xs font-semibold text-navy truncate">{dl.name}</span>
                      </div>
                      <div className="text-[10px] text-ink-muted font-mono mt-0.5">
                        {lane.hours}h · {formatMoney(cost, estimateConfig.currency)}
                        {lane.blockerCodes.length > 0 && (
                          <button
                            type="button"
                            onClick={() => lane.blockerIds[0] && onSelectDecision(lane.blockerIds[0])}
                            className="ml-2 text-unclear-text underline hover:text-navy font-sans font-semibold"
                          >
                            Blocked by {lane.blockerCodes.join(', ')}
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="col-span-8 relative h-9 rounded-lg bg-canvas border border-line/70 overflow-hidden">
                      {/* Vertical week guide lines */}
                      <div
                        className="absolute inset-0 grid pointer-events-none"
                        style={{ gridTemplateColumns: `repeat(${weekCount}, minmax(0, 1fr))` }}
                      >
                        {Array.from({ length: weekCount }).map((_, i) => (
                          <div key={i} className="border-l border-line/60 first:border-l-0 h-full" />
                        ))}
                      </div>

                      {/* Gantt bar */}
                      <button
                        type="button"
                        onClick={() => {
                          if (lane.blockerIds[0]) onSelectDecision(lane.blockerIds[0]);
                        }}
                        title={
                          isSafe
                            ? `${dl.name} — Safe to start Day 1 (${lane.hours} hrs)`
                            : `${dl.name} — Waiting on client (${dl.blocked_reason || lane.blockerCodes.join(', ')})`
                        }
                        style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                        className={`absolute top-1 bottom-1 rounded-lg border px-2 flex items-center gap-1.5 text-[10px] font-semibold shadow-sm transition-all ${
                          lane.blockerIds[0] ? 'cursor-pointer hover:brightness-95' : 'cursor-default'
                        } ${barClasses}`}
                      >
                        {isSafe ? (
                          <ShieldCheck className="w-3 h-3 shrink-0" />
                        ) : isHold ? (
                          <Lock className="w-3 h-3 shrink-0" />
                        ) : (
                          <AlertTriangle className="w-3 h-3 shrink-0" />
                        )}
                        <span className="truncate">
                          {isSafe ? 'Day 1 Ready' : isHold ? 'Locked · Client' : 'Needs Review'}
                        </span>
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="mt-3 pt-3 border-t border-line flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-muted">
              <span>
                Planned span: <strong className="text-navy">{weekCount} weeks</strong> · Total deliverable effort:{' '}
                <strong className="text-navy">{totalHours} hrs</strong>
              </span>
              <span>Click any locked amber bar to jump straight to its blocking client question.</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
