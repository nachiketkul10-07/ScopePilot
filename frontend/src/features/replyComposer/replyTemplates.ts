import type { Decision, ScopeChange } from '../../types/api';

export type ReplyTone = 'friendly' | 'professional' | 'concise';

export interface ReplyContextDecisions {
  kind: 'decisions';
  projectTitle: string;
  clientName: string;
  openDecisions: Decision[];
  safeCount: number;
  blockedCount: number;
  estimateSummary?: string;
}

export interface ReplyContextChanges {
  kind: 'changes';
  projectTitle: string;
  clientName: string;
  baselineNumber: number;
  changes: ScopeChange[];
  deltaSummary?: string;
}

export type ReplyContext = ReplyContextDecisions | ReplyContextChanges;

function formatDecisionList(decisions: Decision[], concise: boolean): string {
  if (decisions.length === 0) {
    return concise
      ? '• All key questions are currently resolved.'
      : 'Good news — all key questions are currently resolved, so we are ready to finalize the project brief.';
  }
  return decisions
    .slice(0, 6)
    .map((d, idx) => {
      const opts =
        d.answer_mode !== 'text' && d.options.length > 0
          ? ` Options: ${d.options.map((o) => o.label).join(' / ')}.`
          : '';
      const why = !concise && d.why_it_matters ? `\n   (${d.why_it_matters})` : '';
      return `${idx + 1}. [${d.code}] ${d.question}${opts}${why}`;
    })
    .join('\n\n');
}

function formatChangeList(changes: ScopeChange[], concise: boolean): string {
  const actionable = changes.filter((c) => c.kind !== 'unchanged');
  if (actionable.length === 0) {
    return '• No new out-of-scope additions were flagged against the current baseline.';
  }
  return actionable
    .slice(0, 6)
    .map((c, idx) => {
      const notes: string[] = [];
      if (c.evidence?.timeline_note) notes.push(`Timeline: ${c.evidence.timeline_note}`);
      if (c.evidence?.budget_note) notes.push(`Budget/Effort: ${c.evidence.budget_note}`);
      const status = c.verdict && c.verdict !== 'proposed' ? ` [${c.verdict.toUpperCase()}]` : '';
      const extra = notes.length > 0 ? `\n   Impact: ${notes.join(' · ')}` : '';
      const quote = !concise && c.evidence?.quote ? `\n   Ref: "${c.evidence.quote}"` : '';
      return `${idx + 1}. ${c.title} (${c.kind})${status}${quote}${extra}`;
    })
    .join('\n\n');
}

export function generateClientReply(
  context: ReplyContext,
  tone: ReplyTone,
): { subject: string; body: string } {
  const client = context.clientName && context.clientName !== 'Client' ? context.clientName : 'there';

  if (context.kind === 'decisions') {
    const subject =
      tone === 'concise'
        ? `Quick clarifications: ${context.projectTitle}`
        : `Clarifications needed to keep ${context.projectTitle} moving`;
    const list = formatDecisionList(context.openDecisions, tone === 'concise');
    const count = context.openDecisions.length;
    const estLine = context.estimateSummary ? `\n\nCurrent working estimate: ${context.estimateSummary}.` : '';

    if (tone === 'friendly') {
      return {
        subject,
        body: `Hi ${client}!\n\nThanks again for sharing the details for ${context.projectTitle}. We've already mapped out ${context.safeCount} part(s) we can start on right away.\n\nTo unlock the remaining ${context.blockedCount > 0 ? `${context.blockedCount} deliverable(s)` : 'details'} and avoid any guesswork, could you quickly confirm ${count === 1 ? 'this question' : `these ${count} questions`}?\n\n${list}${estLine}\n\nNo rush on perfection — a quick reply here or on WhatsApp is totally fine, and we'll update the project brief right away!\n\nBest,\n`,
      };
    }
    if (tone === 'professional') {
      return {
        subject,
        body: `Hello ${client},\n\nThank you for your requirements for ${context.projectTitle}. Our team has identified ${context.safeCount} deliverable(s) that can begin immediately; ${context.blockedCount} deliverable(s) remain on hold pending confirmation on the items below:\n\n${list}${estLine}\n\nOnce you confirm your preferences, we will update the decision log and share the revised Project Brief for baseline approval.\n\nBest regards,\n`,
      };
    }
    return {
      subject,
      body: `Hi ${client}, quick check for ${context.projectTitle} (${context.safeCount} items ready, ${context.blockedCount} on hold):\n\n${list}${estLine}\n\nPlease reply with your choices so we can lock the brief. Thanks!`,
    };
  }

  const actionable = context.changes.filter((c) => c.kind !== 'unchanged');
  const subject =
    tone === 'concise'
      ? `Scope update (vs v${context.baselineNumber}): ${context.projectTitle}`
      : `Review of requested change(s) against Baseline v${context.baselineNumber} — ${context.projectTitle}`;
  const list = formatChangeList(context.changes, tone === 'concise');
  const deltaLine = context.deltaSummary ? `\nEstimated scope impact: ${context.deltaSummary}` : '';

  if (tone === 'friendly') {
    return {
      subject,
      body: `Hi ${client}!\n\nThanks for the follow-up message on ${context.projectTitle}. I compared it against our approved Baseline v${context.baselineNumber} so everything stays transparent and nothing gets missed.\n\nHere's what looks new or changed:\n\n${list}${deltaLine}\n\nLet me know if you'd like us to include ${actionable.length === 1 ? 'this' : 'these'} in Baseline v${context.baselineNumber + 1}, keep it for Phase 2, or skip it for now. Happy to hop on a quick call if helpful!\n\nBest,\n`,
    };
  }
  if (tone === 'professional') {
    return {
      subject,
      body: `Hello ${client},\n\nFollowing your recent message regarding ${context.projectTitle}, we compared the request against the approved Baseline v${context.baselineNumber}. To keep the agreed scope clear, please review the proposed change(s) below:\n\n${list}${deltaLine}\n\nNo changes are applied to the baseline without mutual approval. Please confirm whether you would like to accept, defer to a later phase, or decline these item(s) so we can issue Baseline v${context.baselineNumber + 1} if approved.\n\nBest regards,\n`,
    };
  }
  return {
    subject,
    body: `Hi ${client}, compared your update against Baseline v${context.baselineNumber} (${context.projectTitle}):\n\n${list}${deltaLine}\n\nReply Accept, Defer, or Skip so we can update v${context.baselineNumber + 1}. Thanks!`,
  };
}
