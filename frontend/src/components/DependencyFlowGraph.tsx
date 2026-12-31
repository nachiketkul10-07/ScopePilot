import { Link } from 'react-router-dom';
import { CheckCircle2, CircleSlash, AlertTriangle, GitBranch } from 'lucide-react';
import type { DecisionsWorkspace } from '../types/api';

export function DependencyFlowGraph({ ws }: { ws: DecisionsWorkspace }) {
  if (!ws.decisions.length || !ws.deliverables.length) return null;

  const delById = new Map(ws.deliverables.map((d) => [d.id, d]));

  // Layout coordinates inside a crisp 820px wide SVG canvas
  const leftX = 36;
  const leftW = 240;
  const rightX = 524;
  const rightW = 260;

  const rowGap = 78;
  const topPad = 36;

  const leftNodes = ws.decisions.map((dec, i) => ({
    dec,
    x: leftX,
    y: topPad + i * (rowGap + 24),
    h: 72,
  }));

  const rightNodes = ws.deliverables.map((del, i) => ({
    del,
    x: rightX,
    y: topPad + i * 62,
    h: 48,
  }));

  const svgHeight = Math.max(
    leftNodes.length > 0 ? leftNodes[leftNodes.length - 1].y + 92 : 180,
    rightNodes.length > 0 ? rightNodes[rightNodes.length - 1].y + 72 : 180,
  );

  const leftMap = new Map(leftNodes.map((n) => [n.dec.id, n]));
  const rightMap = new Map(rightNodes.map((n) => [n.del.id, n]));

  return (
    <div className="bg-surface border border-line rounded-2xl p-5 shadow-card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="flex items-center gap-2">
          <GitBranch className="w-4 h-4 text-teal" />
          <h2 className="text-sm font-bold text-navy">Live Decision Dependency Flow</h2>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-ink-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-4 h-0.5 bg-confirmed inline-block" />
            <span>Unlocked / Safe</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-4 h-0 border-t-2 border-dashed border-missing inline-block" />
            <span>Blocked (verified rule)</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-4 h-0 border-t-2 border-dotted border-unclear inline-block" />
            <span>Non-blocking AI link</span>
          </span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <svg
          viewBox={`0 0 820 ${svgHeight}`}
          className="w-full min-w-[660px] h-auto"
          role="img"
          aria-label="Decision dependency graph connecting decisions to deliverables"
        >
          {/* Connection Curves */}
          {ws.dependencies.map((dep) => {
            const from = leftMap.get(dep.decision_id);
            const to = rightMap.get(dep.deliverable_id);
            const del = delById.get(dep.deliverable_id);
            if (!from || !to || !del) return null;

            const isResolved = from.dec.review_state === 'answered';
            const isAI = dep.basis === 'ai';
            const isBlocking = !isResolved && !isAI && dep.blocks_when_open;

            const x1 = from.x + leftW;
            const y1 = from.y + from.h / 2;
            const x2 = to.x;
            const y2 = to.y + to.h / 2;
            const c1x = x1 + 95;
            const c2x = x2 - 95;

            const stroke = isResolved ? '#28734E' : isBlocking ? '#A13D47' : '#B77932';
            const dash = isResolved ? undefined : isBlocking ? '7 5' : '3 5';

            return (
              <g key={dep.id}>
                <path
                  d={`M ${x1} ${y1} C ${c1x} ${y1}, ${c2x} ${y2}, ${x2} ${y2}`}
                  fill="none"
                  stroke={stroke}
                  strokeWidth={isResolved ? 2.8 : 2.2}
                  strokeDasharray={dash}
                  opacity={0.9}
                />
                <circle cx={x1} cy={y1} r={4} fill={stroke} />
                <circle cx={x2} cy={y2} r={4} fill={stroke} />
              </g>
            );
          })}

          {/* Left Decision Nodes */}
          {leftNodes.map(({ dec, x, y, h }) => {
            const isAnswered = dec.review_state === 'answered';
            const isAI = dec.basis === 'ai';
            return (
              <g key={dec.id} transform={`translate(${x}, ${y})`}>
                <rect
                  width={leftW}
                  height={h}
                  rx={12}
                  fill={isAnswered ? '#EAF3EE' : '#FCFAF7'}
                  stroke={isAnswered ? '#28734E' : isAI ? '#B77932' : '#642B38'}
                  strokeWidth={1.8}
                />
                <text x={14} y={24} fill={isAnswered ? '#1F5C3E' : '#642B38'} fontSize={11} fontWeight={700} fontFamily="Spline Sans Mono, monospace">
                  {dec.code} · {isAnswered ? 'RESOLVED' : isAI ? 'AI LINK' : 'OPEN RULE'}
                </text>
                <text x={14} y={47} fill="#292326" fontSize={12} fontWeight={600} fontFamily="Inter, sans-serif">
                  {dec.question.length > 31 ? `${dec.question.slice(0, 30)}…` : dec.question}
                </text>
              </g>
            );
          })}

          {/* Right Deliverable Nodes */}
          {rightNodes.map(({ del, x, y, h }) => {
            const bg =
              del.readiness === 'safe'
                ? '#EAF3EE'
                : del.readiness === 'on_hold'
                  ? '#F7EAEC'
                  : '#F8EFE4';
            const stroke =
              del.readiness === 'safe'
                ? '#28734E'
                : del.readiness === 'on_hold'
                  ? '#A13D47'
                  : '#B77932';
            const badgeColor =
              del.readiness === 'safe'
                ? '#1F5C3E'
                : del.readiness === 'on_hold'
                  ? '#7F2C35'
                  : '#8F5D22';
            const statusText =
              del.readiness === 'safe' ? 'SAFE' : del.readiness === 'on_hold' ? 'ON HOLD' : 'CONDITIONAL';

            return (
              <g key={del.id} transform={`translate(${x}, ${y})`}>
                <rect width={rightW} height={h} rx={10} fill={bg} stroke={stroke} strokeWidth={1.6} />
                <text x={14} y={29} fill="#292326" fontSize={12} fontWeight={600} fontFamily="Inter, sans-serif">
                  {del.name.length > 24 ? `${del.name.slice(0, 23)}…` : del.name}
                </text>
                <text x={rightW - 14} y={28} textAnchor="end" fill={badgeColor} fontSize={10} fontWeight={700} fontFamily="Spline Sans Mono, monospace">
                  {statusText}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Clickable quick-jump pills for triggers */}
      <div className="mt-3 pt-3 border-t border-line flex flex-wrap items-center gap-x-4 gap-y-2 text-[11px]">
        {ws.decisions.map((dec) => (
          <div key={`trig-${dec.id}`} className="flex items-center gap-1.5">
            {dec.review_state === 'answered' ? (
              <CheckCircle2 className="w-3.5 h-3.5 text-confirmed" />
            ) : dec.basis === 'ai' ? (
              <AlertTriangle className="w-3.5 h-3.5 text-unclear" />
            ) : (
              <CircleSlash className="w-3.5 h-3.5 text-missing" />
            )}
            <span className="font-mono font-semibold text-navy">{dec.code}</span>
            <span className="text-ink-muted">evidence:</span>
            {dec.trigger_finding_codes.length > 0 ? (
              dec.trigger_finding_codes.map((code) => (
                <Link
                  key={`${dec.id}-${code}`}
                  to={`/app/evidence?highlight=${encodeURIComponent(code)}`}
                  className="font-mono font-semibold px-1.5 py-0.5 rounded bg-teal-tint border border-teal-border text-teal hover:bg-teal hover:text-surface transition-colors"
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
