import { useLayoutEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  CircleSlash,
  GitBranch,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import type { DecisionsWorkspace } from '../types/api';

type Anchor = { x: number; y: number };

export function DependencyFlowGraph({ ws, onSelectDecision }: {
  ws: DecisionsWorkspace;
  onSelectDecision: (id: string) => void;
}) {
  const [hoveredDecId, setHoveredDecId] = useState<string | null>(null);
  const [hoveredDelId, setHoveredDelId] = useState<string | null>(null);
  const canvasRef = useRef<HTMLDivElement>(null);
  const decisionNodes = useRef(new Map<string, HTMLButtonElement>());
  const deliverableNodes = useRef(new Map<string, HTMLElement>());
  const [layout, setLayout] = useState<{
    width: number;
    height: number;
    decisions: Map<string, Anchor>;
    deliverables: Map<string, Anchor>;
  } | null>(null);

  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const measure = () => {
      const bounds = canvas.getBoundingClientRect();
      const collect = (nodes: Map<string, HTMLElement>, edge: 'left' | 'right') =>
        new Map(Array.from(nodes, ([id, element]) => {
          const rect = element.getBoundingClientRect();
          return [id, { x: rect[edge] - bounds.left, y: rect.top + rect.height / 2 - bounds.top }];
        }));
      setLayout({
        width: bounds.width,
        height: bounds.height,
        decisions: collect(decisionNodes.current, 'right'),
        deliverables: collect(deliverableNodes.current, 'left'),
      });
    };

    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(canvas);
    decisionNodes.current.forEach((node) => observer.observe(node));
    deliverableNodes.current.forEach((node) => observer.observe(node));
    return () => observer.disconnect();
  }, [ws]);

  if (!ws.decisions.length || !ws.deliverables.length) return null;

  const isHighlighted = (decId: string, delId: string) => {
    if (!hoveredDecId && !hoveredDelId) return true;
    if (hoveredDecId) return decId === hoveredDecId;
    if (hoveredDelId) return delId === hoveredDelId;
    return true;
  };

  const rowH = Math.max(ws.decisions.length * 108, ws.deliverables.length * 66, 260);
  const decisions = new Map(ws.decisions.map((d) => [d.id, d]));

  return (
    <div className="bg-surface border border-line rounded-2xl shadow-card overflow-hidden">
      {/* Header bar */}
      <div className="px-5 py-4 border-b border-line flex flex-wrap items-center justify-between gap-3 bg-surface">
        <div className="flex items-center gap-2.5">
          <span className="w-8 h-8 rounded-xl bg-teal-tint border border-teal-border text-teal flex items-center justify-center">
            <GitBranch className="w-4 h-4" />
          </span>
          <div>
            <h2 className="text-sm font-bold text-navy leading-tight">Which questions affect which work?</h2>
            <p className="text-[11px] text-ink-muted">Click a question for its answers. Hover to see the work it affects.</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-[11px] font-medium text-ink-muted">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-confirmed-bg border border-confirmed-border text-confirmed-text">
            <span className="w-3 h-0.5 bg-confirmed rounded-full inline-block" />
            <span>Answer saved</span>
          </span>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-missing-bg border border-missing-border text-missing-text">
            <span className="w-3 h-0 border-t-2 border-dashed border-missing inline-block" />
            <span>Work on hold</span>
          </span>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-unclear-bg border border-unclear-border text-unclear-text">
            <span className="w-3 h-0 border-t-2 border-dotted border-unclear inline-block" />
            <span>AI suggestion (doesn’t stop work)</span>
          </span>
        </div>
      </div>

      {/* Studio dot-grid interactive canvas */}
      <div className="graph-dot-grid bg-canvas/60 p-5 sm:p-6 overflow-x-auto">
        <div className="relative min-w-[740px]">
          {/* Column headers */}
          <div className="grid grid-cols-12 gap-4 mb-3 text-[10px] font-mono font-bold uppercase tracking-widest text-ink-muted">
            <div className="col-span-4 pl-1">Questions</div>
            <div className="col-span-3 text-center">Connections</div>
            <div className="col-span-5 pl-1">Work items</div>
          </div>

          <div ref={canvasRef} className="relative grid grid-cols-12 gap-4 items-center" style={{ minHeight: `${rowH}px` }}>
            {/* Animated SVG Curves in center column spanning smoothly edge to edge */}
            <svg
              viewBox={layout ? `0 0 ${layout.width} ${layout.height}` : undefined}
              className="pointer-events-none absolute inset-0 w-full h-full z-0"
              aria-hidden="true"
            >
              {ws.dependencies.map((dep) => {
                const from = layout?.decisions.get(dep.decision_id);
                const to = layout?.deliverables.get(dep.deliverable_id);
                const dec = decisions.get(dep.decision_id);
                if (!from || !to || !dec) return null;
                const isResolved = dec.review_state === 'answered';
                const isAI = dep.basis === 'ai';
                const isBlocking = !isResolved && !isAI && dep.blocks_when_open;
                const active = isHighlighted(dep.decision_id, dep.deliverable_id);

                const { x: x1, y: y1 } = from;
                const { x: x2, y: y2 } = to;
                const bend = (x2 - x1) * 0.4;
                const path = `M ${x1} ${y1} C ${x1 + bend} ${y1}, ${x2 - bend} ${y2}, ${x2} ${y2}`;

                const stroke = isResolved ? '#28734E' : isBlocking ? '#A13D47' : '#B77932';
                const dash = isResolved ? undefined : isBlocking ? '8 6' : '3 6';

                return (
                  <g
                    key={dep.id}
                    style={{ opacity: active ? 1 : 0.16, transition: 'opacity 200ms ease' }}
                  >
                    {/* Soft glow path underneath */}
                    <path
                      d={path}
                      fill="none"
                      stroke={stroke}
                      strokeWidth={active ? 6 : 3}
                      opacity={0.14}
                    />
                    {/* Crisp animated curve */}
                    <path
                      d={path}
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
                  <button
                    key={dec.id}
                    type="button"
                    ref={(node) => {
                      if (node) decisionNodes.current.set(dec.id, node);
                      else decisionNodes.current.delete(dec.id);
                    }}
                    aria-controls={`priority-decision-${dec.id}`}
                    onClick={() => onSelectDecision(dec.id)}
                    onMouseEnter={() => setHoveredDecId(dec.id)}
                    onMouseLeave={() => setHoveredDecId(null)}
                    onFocus={() => setHoveredDecId(dec.id)}
                    onBlur={() => setHoveredDecId(null)}
                    style={{ opacity: dimmed ? 0.42 : 1 }}
                    className={`rounded-2xl p-4 border shadow-card text-left transition-opacity hover:shadow-elevated focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal ${
                      isAnswered
                        ? 'bg-confirmed-bg border-confirmed-border'
                        : isAI
                          ? 'bg-surface border-unclear-border'
                          : 'bg-surface border-teal'
                    }`}
                  >
                    <span className="flex items-center justify-between gap-2 mb-1.5">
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
                          {dec.code} · {isAnswered ? 'ANSWER SAVED' : isAI ? 'AI SUGGESTION' : 'PROJECT RULE'}
                        </span>
                      </span>
                      {isAnswered ? (
                        <CheckCircle2 className="w-4 h-4 text-confirmed shrink-0" />
                      ) : isAI ? (
                        <Sparkles className="w-3.5 h-3.5 text-unclear shrink-0" />
                      ) : (
                        <CircleSlash className="w-3.5 h-3.5 text-missing shrink-0" />
                      )}
                    </span>
                    <span className="block text-xs sm:text-[13px] font-bold text-navy leading-snug">
                      {dec.question}
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Right Column: Deliverables (full untruncated names!) */}
            <div className="col-span-5 col-start-8 relative z-10 flex flex-col justify-around gap-3 py-1">
              {ws.deliverables.map((del) => {
                const isSafe = del.readiness === 'safe';
                const isHold = del.readiness === 'on_hold';
                const dimmed = (hoveredDelId && hoveredDelId !== del.id) || (hoveredDecId && !ws.dependencies.some((d) => d.deliverable_id === del.id && d.decision_id === hoveredDecId));

                return (
                  <div
                    key={del.id}
                    ref={(node: HTMLElement | null) => {
                      if (node) deliverableNodes.current.set(del.id, node);
                      else deliverableNodes.current.delete(del.id);
                    }}
                    onMouseEnter={() => setHoveredDelId(del.id)}
                    onMouseLeave={() => setHoveredDelId(null)}
                    style={{ opacity: dimmed ? 0.42 : 1 }}
                    className={`rounded-xl px-4 py-3 border shadow-sm transition-opacity flex items-center justify-between gap-3 ${
                      isSafe
                        ? 'bg-confirmed-bg border-confirmed-border'
                        : isHold
                          ? 'bg-missing-bg border-missing-border'
                          : 'bg-unclear-bg border-unclear-border'
                    }`}
                  >
                    <span className="min-w-0">
                      <span className="block text-xs sm:text-[13px] font-bold text-navy leading-snug">
                        {del.name}
                      </span>
                      {del.blocked_reason && (
                        <span className="text-[10px] text-ink-muted mt-0.5 line-clamp-1">
                          {del.blocking_decisions.length > 0
                            ? `Waiting for ${del.blocking_decisions.join(', ')}`
                            : del.blocked_reason}
                        </span>
                      )}
                    </span>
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
                      <span>{isSafe ? 'READY FOR NOW' : isHold ? 'ON HOLD' : 'REVIEW FIRST'}</span>
                    </span>
                  </div>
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
            <span className="text-ink-muted">source</span>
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
