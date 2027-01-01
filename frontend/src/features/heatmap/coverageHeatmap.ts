import type { Finding } from '../../types/api';

export type SentenceCoverageStatus = 'confirmed' | 'unclear' | 'contradiction' | 'uncovered';

export interface HeatmapSegment {
  id: string;
  text: string;
  startPos: number;
  endPos: number;
  status: SentenceCoverageStatus;
  findings: Finding[];
  isWhitespace?: boolean;
}

export interface CoverageSummary {
  totalSentences: number;
  coveredSentences: number;
  uncoveredSentences: number;
  confirmedSentences: number;
  unclearSentences: number;
  contradictionSentences: number;
  percent: number;
  segments: HeatmapSegment[];
}

export function computeCoverageHeatmap(rawText: string, findings: Finding[]): CoverageSummary {
  if (!rawText.trim()) {
    return {
      totalSentences: 0,
      coveredSentences: 0,
      uncoveredSentences: 0,
      confirmedSentences: 0,
      unclearSentences: 0,
      contradictionSentences: 0,
      percent: 0,
      segments: [],
    };
  }

  const activeFindings = findings.filter(
    (f) => f.review_state !== 'rejected' && f.review_state !== 'dismissed',
  );

  // Split text preserving exact offsets and whitespace separators
  const segments: HeatmapSegment[] = [];
  const regex = /[^.!?\n]+[.!?]*|[\n]+/g;
  let match: RegExpExecArray | null;
  let idx = 0;

  while ((match = regex.exec(rawText)) !== null) {
    const chunk = match[0];
    const startPos = match.index;
    const endPos = startPos + chunk.length;

    if (!chunk.trim()) {
      segments.push({
        id: `ws-${idx++}`,
        text: chunk,
        startPos,
        endPos,
        status: 'uncovered',
        findings: [],
        isWhitespace: true,
      });
      continue;
    }

    // Trim leading/trailing spaces inside segment offsets so manual quote matches verbatim cleanly
    const leadingLen = chunk.length - chunk.trimStart().length;
    const trailingLen = chunk.length - chunk.trimEnd().length;
    const cleanStart = startPos + leadingLen;
    const cleanEnd = endPos - trailingLen;

    if (leadingLen > 0) {
      segments.push({
        id: `lead-${idx++}`,
        text: rawText.slice(startPos, cleanStart),
        startPos,
        endPos: cleanStart,
        status: 'uncovered',
        findings: [],
        isWhitespace: true,
      });
    }

    const overlapping = activeFindings.filter((f) =>
      f.spans.some(
        (sp) =>
          sp.is_valid &&
          sp.end_pos > sp.start_pos &&
          Math.max(sp.start_pos, cleanStart) < Math.min(sp.end_pos, cleanEnd),
      ),
    );

    let status: SentenceCoverageStatus = 'uncovered';
    if (overlapping.some((f) => f.contradiction)) {
      status = 'contradiction';
    } else if (
      overlapping.some((f) => f.status === 'unclear' && f.review_state !== 'confirmed')
    ) {
      status = 'unclear';
    } else if (overlapping.length > 0) {
      status = 'confirmed';
    }

    segments.push({
      id: `sent-${idx++}`,
      text: rawText.slice(cleanStart, cleanEnd),
      startPos: cleanStart,
      endPos: cleanEnd,
      status,
      findings: overlapping,
    });

    if (trailingLen > 0) {
      segments.push({
        id: `trail-${idx++}`,
        text: rawText.slice(cleanEnd, endPos),
        startPos: cleanEnd,
        endPos,
        status: 'uncovered',
        findings: [],
        isWhitespace: true,
      });
    }
  }

  const realSentences = segments.filter((s) => !s.isWhitespace);
  const confirmedSentences = realSentences.filter((s) => s.status === 'confirmed').length;
  const unclearSentences = realSentences.filter((s) => s.status === 'unclear').length;
  const contradictionSentences = realSentences.filter((s) => s.status === 'contradiction').length;
  const uncoveredSentences = realSentences.filter((s) => s.status === 'uncovered').length;
  const coveredSentences = realSentences.length - uncoveredSentences;
  const percent =
    realSentences.length > 0 ? Math.round((coveredSentences / realSentences.length) * 100) : 0;

  return {
    totalSentences: realSentences.length,
    coveredSentences,
    uncoveredSentences,
    confirmedSentences,
    unclearSentences,
    contradictionSentences,
    percent,
    segments,
  };
}
