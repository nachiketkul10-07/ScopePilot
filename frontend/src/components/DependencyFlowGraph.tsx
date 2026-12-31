import { useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  AlertTriangle,
  CheckCircle2,
  CircleSlash,
  GitBranch,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import type { DecisionsWorkspace } from '../types/api';

export function DependencyFlowGraph({ ws }: { ws: DecisionsWorkspace }) {
  const [hoveredDecId, setHoveredDecId] = useState<string | null>(null);
  const [hoveredDelId, setHoveredDelId] = useState<string | null>(null);

  if (!ws.decisions.length || !ws.deliverables.length) return null;

  const isHighlighted = (decId: string, delId: string) => {
    if (!hoveredDecId && !hoveredDelId) return true;
    if (hoveredDecId) return decId === hoveredDecId;
    if (hoveredDelId) return delId === hoveredDelId;
    return true;
  };

  // Normalized coordinates for animated SVG connector layer
  const svgW = 860;
  const decCount = ws.decisions.length;
  const delCount = ws.deliverables.length;
  const rowH = Math.max(decCount * 108, delCount * 66, 260);

  const leftY = (i: number) => ((i + 0.5) / decCount) * rowH;
  const rightY = (i: number) => ((i + 0.5) / delCount) * rowH;

  const decIndex = new Map(ws.decisions.map((d, i) => [d.id, i]));
  const delIndex = new Map(ws.deliverables.map((d, i) => [d.id, i]));

  return (
    <div className="bg-surface border border-line rounded-2xl shadow-card overflow-hidden">
      {/* Header bar */}
      <div className="px-5 py-4 border-b border-line flex flex-wrap items-center justify-between gap-3 bg-surface">
        <div className="flex items-center gap-2.5">
          <span className="w-8 h-8 rounded-xl bg-teal-tint border border-teal-border text-teal flex items-center justify-center">
            <GitBranch className="w-4 h-4" />
          </span>
          <div>
            <h2 className="text-sm font-bold text-navy leading-tight">Live Decision Dependency Flow</h2>
            <p className="text-[11px] text-ink-muted">Hover any decision or deliverable to trace exact rule locks</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-[11px] font-medium text-ink-muted">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-confirmed-bg border border-confirmed-border text-confirmed-text">
            <span className="w-3 h-0.5 bg-confirmed rounded-full inline-block" />
            <span>Unlocked</span>
          </span>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-missing-bg border border-missing-border text-missing-text">
            <span className="w-3 h-0 border-t-2 border-dashed border-missing inline-block" />
            <span>Blocked</span>
          </span>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-unclear-bg border border-unclear-border text-unclear-text">
            <span className="w-3 h-0 border-t-2 border-dotted border-unclear inline-block" />
            <span>AI (non-blocking)</span>
          </span>
        </div>
      </div>

      {/* Studio dot-grid interactive canvas */}
      <div className="graph-dot-grid bg-canvas/60 p-5 sm:p-6 overflow-x-auto">
        <div className="relative min-w-[740px]">
          {/* Column headers */}
          <div className="grid grid-cols-12 gap-4 mb-3 text-[10px] font-mono font-bold uppercase tracking-widest text-ink-muted">
            <div className="col-span-4 pl-1">Open &amp; Resolved Decisions</div>
            <div className="col-span-3 text-center">Dependency Rule Layer</div>
            <div className="col-span-5 pl-1">Deliverables &amp; Build Readiness</div>
          </div>

          <div className="relative grid grid-cols-12 gap-4 items-center" style={{ minHeight: `${rowH}px` }}>
            {/* Animated SVG Curves in center column spanning smoothly edge to edge */}
            <svg
              viewBox={`0 0 ${svgW} ${rowH}`}
              preserveAspectRatio="none"
              className="pointer-events-none absolute inset-0 w-full h-full z-0"
              aria-hidden="true"
            >
              {ws.dependencies.map((dep) => {
                const li = decIndex.get(dep.decision_id);
                const ri = delIndex.get(dep.deliverable_id);
                if (li === undefined || ri === undefined) return null;

                const dec = ws.decisions[li];
                const isResolved = dec.review_state === 'answered';
                const isAI = dep.basis === 'ai';
                const isBlocking = !isResolved && !isAI && dep.blocks_when_open;
                const active = isHighlighted(dep.decision_id, dep.deliverable_id);

                const x1 = 278;
                const x2 = 508;
                const y1 = leftY(li);
                const y2 = rightY(ri);
                const cx1 = x1 + 92;
                const cx2 = x2 - 92;

                const stroke = isResolved ? '#28734E' : isBlocking ? '#A13D47' : '#B77932';
                const dash = isResolved ? undefined : isBlocking ? '8 6' : '3 6';

                return (
                  <g
                    key={dep.id}
                    style={{ opacity: active ? 1 : 0.16, transition: 'opacity 200ms ease' }}
                  >
                    {/* Soft glow path underneath */}
                    <path
                      d={`M ${x1} ${y1} C ${cx1} ${y1}, ${cx2} ${y2}, ${x2} ${y2}`}
                      fill="none"
                      stroke={stroke}
                      strokeWidth={active ? 6 : 3}
                      opacity={0.14}
                    />
                    {/* Crisp animated curve */}
                    <path
                      d={`M ${x1} ${y1} C ${cx1} ${y1}, ${cx2} ${y2}, ${x2} ${y2}`}
                      fill="none"
                      stroke={stroke}
                      strokeWidth={isResolved ? 2.6 : 2.3}
                      strokeDasharray={dash}
                      className={!isResolved ? 'animate-flow-dash' : undefined}
                    />
                    <circle cx={x1} cy={y1} r={4.5} fill={stroke} />
                    <circle cx={x2} cy={y2} r={4.5} fill={stroke} />
                  </g>
                );
              })}
            </svg>

            {/* Left Column: Decisions (full untruncated text!) */}
            <div className="col-span-4 relative z-10 flex flex-col justify-around gap-4 py-2">
              {ws.decisions.map((dec) => {
                const isAnswered = dec.review_state === 'answered';
                const isAI = dec.basis === 'ai';
                const dimmed = (hoveredDecId && hoveredDecId !== dec.id) || (hoveredDelId && !ws.dependencies.some((d) => d.decision_id === dec.id && d.deliverable_id === hoveredDelId));

                return (
                  <motion.div
                    key={dec.id}
                    whileHover={{ y: -2, scale: 1.01 }}
                    transition={{ duration: 0.16 }}
                    onMouseEnter={() => setHoveredDecId(dec.id)}
                    onMouseLeave={() => setHoveredDecId(null)}
                    style={{ opacity: dimmed ? 0.42 : 1 }}
                    className={`rounded-2xl p-4 border shadow-card transition-all cursor-default ${
                      isAnswered
                        ? 'bg-confirmed-bg border-confirmed-border'
                        : isAI
                          ? 'bg-surface border-unclear-border'
                          : 'bg-surface border-teal'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="inline-flex items-center gap-1.5 font-mono text-[10px] font-bold tracking-wide text-teal">
                        <span className="relative flex h-2 w-2">
                          {!isAnswered && (
                            <span
                              className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-60 ${
                                isAI ? 'bg-unclear' : 'bg-missing'
                              }`}
                            />
                          )}
                          <span
                            className={`relative inline-flex rounded-full h-2 w-2 ${
                              isAnswered ? 'bg-confirmed' : isAI ? 'bg-unclear' : 'bg-missing'
                            }`}
                          />
                        </span>
                        <span>
                          {dec.code} · {isAnswered ? 'RESOLVED' : isAI ? 'AI LINK' : 'OPEN RULE'}
                        </span>
                      </span>
                      {isAnswered ? (
                        <CheckCircle2 className="w-4 h-4 text-confirmed shrink-0" />
                      ) : isAI ? (
                        <Sparkles className="w-3.5 h-3.5 text-unclear shrink-0" />
                      ) : (
                        <CircleSlash className="w-3.5 h-3.5 text-missing shrink-0" />
                      )}
                    </div>
                    <div className="text-xs sm:text-[13px] font-bold text-navy leading-snug">
                      {dec.question}
                    </div>
                  </motion.div>
                );
              })}
            </div>

            {/* Center Spacer */}
            <div className="col-span-3 relative z-10 flex items-center justify-center pointer-events-none">
              <div className="px-3 py-1.5 rounded-full bg-surface/95 backdrop-blur border border-line shadow-soft text-[10px] font-mono font-semibold text-ink-muted">
                {ws.valid_workflow_count} valid path{ws.valid_workflow_count === 1 ? '' : 's'}
              </div>
            </div>

            {/* Right Column: Deliverables (full untruncated names!) */}
            <div className="col-span-5 relative z-10 flex flex-col justify-around gap-3 py-1">
              {ws.deliverables.map((del) => {
                const isSafe = del.readiness === 'safe';
                const isHold = del.readiness === 'on_hold';
                const dimmed = (hoveredDelId && hoveredDelId !== del.id) || (hoveredDecId && !ws.dependencies.some((d) => d.deliverable_id === del.id && d.decision_id === hoveredDecId));

                return (
                  <motion.div
                    key={del.id}
                    whileHover={{ x: -2, scale: 1.01 }}
                    transition={{ duration: 0.16 }}
                    onMouseEnter={() => setHoveredDelId(del.id)}
                    onMouseLeave={() => setHoveredDelId(null)}
                    style={{ opacity: dimmed ? 0.42 : 1 }}
                    className={`rounded-xl px-4 py-3 border shadow-sm transition-all flex items-center justify-between gap-3 ${
                      isSafe
                        ? 'bg-confirmed-bg border-confirmed-border'
                        : isHold
                          ? 'bg-missing-bg border-missing-border'
                          : 'bg-unclear-bg border-unclear-border'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="text-xs sm:text-[13px] font-bold text-navy leading-snug">
                        {del.name}
                      </div>
                      {del.blocked_reason && (
                        <div className="text-[10px] text-ink-muted mt-0.5 line-clamp-1">
                          {del.blocking_decisions.length > 0
                            ? `Linked to ${del.blocking_decisions.join(', ')}`
                            : del.blocked_reason}
                        </div>
                      )}
                    </div>
                    <span
                      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-mono font-bold shrink-0 ${
                        isSafe
                          ? 'bg-surface text-confirmed-text border border-confirmed-border'
                          : isHold
                            ? 'bg-surface text-missing-text border border-missing-border'
                            : 'bg-surface text-unclear-text border border-unclear-border'
                      }`}
                    >
                      {isSafe ? (
                        <ShieldCheck className="w-3 h-3" />
                      ) : isHold ? (
                        <CircleSlash className="w-3 h-3" />
                      ) : (
                        <AlertTriangle className="w-3 h-3" />
                      )}
                      <span>{isSafe ? 'SAFE' : isHold ? 'ON HOLD' : 'CONDITIONAL'}</span>
                    </span>
                  </motion.div>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* Clickable evidence trigger footer */}
      <div className="px-5 py-3 border-t border-line bg-surface flex flex-wrap items-center gap-x-5 gap-y-2 text-[11px]">
        {ws.decisions.map((dec) => (
          <div key={`trig-${dec.id}`} className="flex items-center gap-1.5">
            <span className="font-mono font-bold text-navy">{dec.code}</span>
            <span className="text-ink-muted">triggers:</span>
            {dec.trigger_finding_codes.length > 0 ? (
              dec.trigger_finding_codes.map((code) => (
                <Link
                  key={`${dec.id}-${code}`}
                  to={`/app/evidence?highlight=${encodeURIComponent(code)}`}
                  className="font-mono font-semibold px-1.5 py-0.5 rounded-md bg-teal-tint border border-teal-border text-teal hover:bg-teal hover:text-surface transition-colors"
                >
                  {code}
                </Link>
              ))
            ) : (
              <span className="text-muted">none</span>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
