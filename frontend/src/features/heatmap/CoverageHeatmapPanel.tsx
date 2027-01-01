import { PlusCircle } from 'lucide-react';
import type { CoverageSummary, HeatmapSegment } from './coverageHeatmap';

interface CoverageHeatmapPanelProps {
  summary: CoverageSummary;
  selectedFindingId: string | null;
  onSelectFinding: (findingId: string) => void;
  onAddFromSentence: (quote: string) => void;
}

function segmentClass(seg: HeatmapSegment, isSelected: boolean): string {
  const ring = isSelected ? 'ring-2 ring-teal shadow-sm' : '';
  if (seg.status === 'confirmed') {
    return `bg-confirmed-bg text-confirmed-text border border-confirmed-border hover:border-confirmed ${ring}`;
  }
  if (seg.status === 'unclear') {
    return `bg-unclear-bg text-unclear-text border border-unclear-border hover:border-unclear ${ring}`;
  }
  if (seg.status === 'contradiction') {
    return `bg-missing-bg text-missing-text border border-missing hover:border-missing ${ring}`;
  }
  return `bg-canvas text-ink-muted border border-dashed border-muted hover:border-teal hover:text-navy hover:bg-teal-tint/40`;
}

export function CoverageHeatmapPanel({
  summary,
  selectedFindingId,
  onSelectFinding,
  onAddFromSentence,
}: CoverageHeatmapPanelProps) {
  return (
    <div className="flex flex-col gap-3">
      {/* Legend + Coverage Meter */}
      <div className="rounded-xl bg-canvas border border-line p-3 flex flex-col gap-2">
        <div className="flex items-center justify-between text-[11px]">
          <span className="font-semibold text-navy">Sentence Coverage</span>
          <span className="font-mono font-bold text-teal-dark">
            {summary.coveredSentences}/{summary.totalSentences} ({summary.percent}%)
          </span>
        </div>
        <div className="h-1.5 rounded-full bg-line overflow-hidden">
          <div
            className="h-full rounded-full bg-teal transition-all duration-500"
            style={{ width: `${summary.percent}%` }}
          />
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-ink-muted">
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-sm bg-confirmed-bg border border-confirmed" />
            Confirmed ({summary.confirmedSentences})
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-sm bg-unclear-bg border border-unclear" />
            Unclear ({summary.unclearSentences})
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-sm bg-missing-bg border border-missing" />
            Contradiction ({summary.contradictionSentences})
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-sm bg-canvas border border-dashed border-muted" />
            Not covered ({summary.uncoveredSentences})
          </span>
        </div>
      </div>

      {/* Interactive Sentence Heatmap */}
      <div className="font-serif text-[16px] leading-[2.05] text-navy whitespace-pre-wrap">
        {summary.segments.map((seg) => {
          if (seg.isWhitespace) {
            return <span key={seg.id}>{seg.text}</span>;
          }
          const isSelected = Boolean(
            selectedFindingId && seg.findings.some((f) => f.id === selectedFindingId),
          );
          const codes = seg.findings.map((f) => f.code).join(', ');
          const isUncovered = seg.status === 'uncovered';

          return (
            <button
              key={seg.id}
              type="button"
              onClick={() => {
                if (isUncovered) {
                  onAddFromSentence(seg.text);
                } else if (seg.findings[0]) {
                  onSelectFinding(seg.findings[0].id);
                }
              }}
              title={
                isUncovered
                  ? 'Not covered yet — click to turn this sentence into a manual finding'
                  : `Covered by ${codes} — click to highlight`
              }
              className={`inline text-left rounded-md px-1.5 py-0.5 mr-0.5 transition-all cursor-pointer align-baseline ${segmentClass(seg, isSelected)}`}
            >
              <span>{seg.text}</span>
              {isUncovered ? (
                <span className="inline-flex items-center gap-0.5 ml-1.5 text-[9px] font-sans font-semibold text-teal-dark align-middle">
                  <PlusCircle className="w-2.5 h-2.5" />
                  <span>Add</span>
                </span>
              ) : (
                <span className="ml-1.5 text-[9px] font-mono font-semibold opacity-80 align-middle">
                  [{codes}]
                </span>
              )}
            </button>
          );
        })}
      </div>

      {summary.uncoveredSentences > 0 && (
        <p className="text-[11px] text-ink-muted">
          Tip: Click any <strong className="text-navy">gray dashed sentence</strong> to create a verbatim-linked manual finding in one click.
        </p>
      )}
    </div>
  );
}
