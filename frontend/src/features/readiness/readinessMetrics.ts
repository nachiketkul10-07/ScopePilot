import type { AlignmentSession, Finding, RequestSummary } from '../../types/api';

export type RiskLevel = 'Low' | 'Medium' | 'High';

export interface ReadinessFactor {
  key: 'clarity' | 'coverage' | 'blockers' | 'alignment' | 'scope_creep';
  label: string;
  score: number; // 0..100 (higher is always better)
  valueText: string;
  detail: string;
  to: string;
  cta: string;
  tone: 'confirmed' | 'unclear' | 'missing';
}

export interface ReadinessReport {
  score: number;
  risk: RiskLevel;
  lowestFactor: ReadinessFactor;
  factors: ReadinessFactor[];
}

function clamp(n: number): number {
  return Math.max(0, Math.min(100, Math.round(n)));
}

function toneFor(score: number): 'confirmed' | 'unclear' | 'missing' {
  if (score >= 75) return 'confirmed';
  if (score >= 45) return 'unclear';
  return 'missing';
}

export function computeReadinessReport(
  request: RequestSummary,
  findings?: Finding[] | null,
  alignment?: AlignmentSession | null,
): ReadinessReport {
  const c = request.counts;

  // 1. Clarity: confirmed vs unclear/missing findings
  const totalFindings = Math.max(c.findings_total, 0);
  const clarityScore =
    totalFindings === 0 ? 0 : clamp(((c.confirmed * 1.0 + c.unclear * 0.25) / totalFindings) * 100);

  // 2. Evidence Coverage: sentences covered by valid spans (fallback to finding ratio)
  let coverageScore = 0;
  let coverageValue = '—';
  let coverageDetail = 'Run analysis to measure source quote coverage.';
  if (findings && findings.length > 0 && request.original_text.trim()) {
    const raw = request.original_text;
    const sentences = raw
      .split(/(?<=[.!?])\s+|\n+/)
      .map((s) => s.trim())
      .filter(Boolean);
    const active = findings.filter((f) => f.review_state !== 'rejected' && f.review_state !== 'dismissed');
    let covered = 0;
    let cursor = 0;
    for (const s of sentences) {
      const start = raw.indexOf(s, cursor);
      if (start === -1) continue;
      const end = start + s.length;
      cursor = end;
      if (
        active.some((f) =>
          f.spans.some((sp) => sp.is_valid && Math.max(sp.start_pos, start) < Math.min(sp.end_pos, end)),
        )
      ) {
        covered += 1;
      }
    }
    coverageScore = sentences.length > 0 ? clamp((covered / sentences.length) * 100) : 0;
    coverageValue = `${covered}/${sentences.length} sentences`;
    coverageDetail =
      sentences.length - covered > 0
        ? `${sentences.length - covered} sentence(s) not linked to any finding yet.`
        : 'Every sentence in the request is linked to evidence.';
  } else if (totalFindings > 0) {
    const quoted = c.confirmed + c.unclear;
    coverageScore = clamp((quoted / totalFindings) * 100);
    coverageValue = `${quoted}/${totalFindings} quoted`;
    coverageDetail = `${c.missing} missing item(s) have no verbatim quote.`;
  }

  // 3. Blocker Decisions Resolved
  const totalDecisions = c.decisions_total;
  const resolvedDecisions = Math.max(0, totalDecisions - c.open_decisions);
  const blockerScore =
    totalDecisions === 0
      ? c.blocked_deliverables === 0
        ? 100
        : 0
      : clamp((resolvedDecisions / totalDecisions) * 100);

  // 4. Client Alignment
  let alignmentScore = 25;
  let alignmentValue = 'Not sent';
  let alignmentDetail = 'Send a 2-sided Expectation Match link to verify shared understanding.';
  if (alignment) {
    if (alignment.both_submitted) {
      const qCount = Math.max(1, alignment.questions.length);
      const aligned = alignment.counts.match + alignment.counts.agreed_by_both;
      alignmentScore = clamp((aligned / qCount) * 100);
      alignmentValue = `${aligned}/${qCount} aligned`;
      alignmentDetail =
        alignment.counts.conflict > 0
          ? `${alignment.counts.conflict} mismatch(es) need mutual approval.`
          : alignment.counts.needs_review > 0
            ? `${alignment.counts.needs_review} item(s) flagged for manual review.`
            : 'All alignment questions match or are mutually approved.';
    } else if (alignment.freelancer_submitted || alignment.client_submitted) {
      alignmentScore = 50;
      alignmentValue = 'Waiting';
      alignmentDetail = alignment.freelancer_submitted
        ? 'Waiting for the client to submit sealed answers.'
        : 'Client responded — submit your sealed answers to reveal.';
    } else {
      alignmentScore = 35;
      alignmentValue = 'Link ready';
      alignmentDetail = 'Share the alignment link with the client to start.';
    }
  }

  // 5. Scope Creep Control (fewer pending/total changes = healthier score)
  const pendingChanges = c.pending_changes;
  const totalChanges = c.scope_changes;
  const creepScore = clamp(100 - pendingChanges * 25 - Math.max(0, totalChanges - pendingChanges) * 8);

  const factors: ReadinessFactor[] = [
    {
      key: 'clarity',
      label: 'Clarity',
      score: clarityScore,
      valueText: totalFindings > 0 ? `${c.confirmed}/${totalFindings} clear` : 'No items',
      detail: `${c.unclear} unclear · ${c.missing} missing requirement(s).`,
      to: '/app/evidence',
      cta: 'Review Evidence',
      tone: toneFor(clarityScore),
    },
    {
      key: 'coverage',
      label: 'Evidence Coverage',
      score: coverageScore,
      valueText: coverageValue,
      detail: coverageDetail,
      to: '/app/evidence',
      cta: 'Open Heatmap',
      tone: toneFor(coverageScore),
    },
    {
      key: 'blockers',
      label: 'Blocker Decisions Resolved',
      score: blockerScore,
      valueText: totalDecisions > 0 ? `${resolvedDecisions}/${totalDecisions} resolved` : '0 open',
      detail:
        c.blocked_deliverables > 0
          ? `${c.blocked_deliverables} deliverable(s) currently on hold.`
          : 'No deliverables are blocked.',
      to: '/app/decisions',
      cta: 'Resolve Decisions',
      tone: toneFor(blockerScore),
    },
    {
      key: 'alignment',
      label: 'Client Alignment',
      score: alignmentScore,
      valueText: alignmentValue,
      detail: alignmentDetail,
      to: '/app/align',
      cta: 'Open Alignment',
      tone: toneFor(alignmentScore),
    },
    {
      key: 'scope_creep',
      label: 'Scope Creep Control',
      score: creepScore,
      valueText: totalChanges === 0 ? '0 changes' : `${totalChanges} logged · ${pendingChanges} pending`,
      detail:
        pendingChanges > 0
          ? `${pendingChanges} unreviewed follow-up change(s) need a verdict.`
          : totalChanges > 0
            ? 'All tracked changes have been reviewed.'
            : 'Baseline is clean with zero drift.',
      to: '/app/compare',
      cta: 'Inspect Changes',
      tone: toneFor(creepScore),
    },
  ];

  // Weighted composite readiness score
  const score = clamp(
    clarityScore * 0.25 +
      coverageScore * 0.15 +
      blockerScore * 0.3 +
      alignmentScore * 0.15 +
      creepScore * 0.15,
  );

  const risk: RiskLevel =
    score >= 75 && c.blocked_deliverables === 0 && pendingChanges === 0
      ? 'Low'
      : score >= 45
        ? 'Medium'
        : 'High';

  const lowestFactor = [...factors].sort((a, b) => a.score - b.score)[0];

  return { score, risk, lowestFactor, factors };
}
