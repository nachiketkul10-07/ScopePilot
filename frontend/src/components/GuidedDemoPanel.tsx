import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Compass,
  RotateCcw,
} from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';

const DEMO_STEPS = [
  { id: 1, title: 'Open cake-order project', path: '/app/overview', note: 'Inspect seeded Hearth & Crumb Bakery metrics.' },
  { id: 2, title: 'Inspect original message & evidence', path: '/app/evidence', note: 'Click any finding to highlight its verbatim quote.' },
  { id: 3, title: 'Review unclear & missing items', path: '/app/evidence', note: 'Confirm or edit findings; missing items have no fake quote.' },
  { id: 4, title: 'Resolve payment timing (D-01)', path: '/app/decisions', note: 'Pick Option A or B to unlock blocked deliverables.' },
  { id: 5, title: 'Observe safe-to-start update', path: '/app/decisions', note: 'Payment & confirmation move out of On Hold.' },
  { id: 6, title: 'Review & approve project brief', path: '/app/brief', note: 'Unresolved items stay clearly marked "To be confirmed".' },
  { id: 7, title: 'Compare follow-up client request', path: '/app/compare', note: 'Paste "Please also add home delivery." and accept it.' },
  { id: 8, title: 'Inspect v2 version history', path: '/app/versions', note: 'Verify v1 is preserved as superseded and v2 is approved.' },
];

export function GuidedDemoPanel() {
  const { activeRequest, demoPanelOpen, setDemoPanelOpen, resetDemoProject } = useWorkspace();
  const location = useLocation();
  const [expanded, setExpanded] = useState(false);

  if (!demoPanelOpen) return null;

  const counts = activeRequest?.counts;
  const completed: Record<number, boolean> = {
    1: Boolean(activeRequest),
    2: Boolean(counts && counts.findings_total > 0),
    3: Boolean(counts && counts.confirmed > 0),
    4: Boolean(counts && counts.decisions_total > 0 && counts.open_decisions < counts.decisions_total),
    5: Boolean(counts && counts.blocked_deliverables === 0 && counts.safe_deliverables >= 4),
    6: Boolean(activeRequest?.latest_version_number && activeRequest.latest_version_number >= 1),
    7: Boolean(counts && counts.scope_changes > 0),
    8: Boolean(activeRequest?.latest_version_number && activeRequest.latest_version_number >= 2),
  };

  const doneCount = Object.values(completed).filter(Boolean).length;
  const nextStep = DEMO_STEPS.find((s) => !completed[s.id]) || DEMO_STEPS[DEMO_STEPS.length - 1];

  return (
    <div className={location.pathname.startsWith('/app/new')
      ? 'no-print mt-5 w-full max-w-sm'
      : 'no-print fixed bottom-4 right-4 z-40 max-w-sm w-[calc(100vw-2rem)] sm:w-80'}>
      <div className="bg-navy text-white rounded-xl shadow-elevated border border-white/10 overflow-hidden">
        <div className="px-3.5 py-2.5 flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => setExpanded((e) => !e)}
            className="flex items-center gap-2 text-left min-w-0 flex-1"
          >
            <Compass className="w-4 h-4 text-teal-border shrink-0" />
            <div className="min-w-0">
              <div className="text-xs font-semibold truncate">Judge Demo Guide · {doneCount}/8</div>
              <div className="text-[11px] text-teal-tint/85 truncate">{nextStep.title}</div>
            </div>
          </button>
          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={() => setExpanded((e) => !e)}
              aria-label="Toggle demo guide"
              className="p-1 rounded hover:bg-white/10"
            >
              {expanded ? <ChevronDown className="w-4 h-4" /> : <ChevronUp className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* Compact progress bar */}
        <div className="h-1 bg-white/10 w-full">
          <div
            className="h-full bg-teal transition-all duration-300"
            style={{ width: `${(doneCount / 8) * 100}%` }}
          />
        </div>

        <AnimatePresence>
          {expanded && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              className="overflow-hidden bg-navy-deep"
            >
              <div className="p-3 flex flex-col gap-1 max-h-64 overflow-y-auto">
                {DEMO_STEPS.map((s) => {
                  const isDone = completed[s.id];
                  const isCurrent = location.pathname === s.path && nextStep.id === s.id;
                  return (
                    <Link
                      key={s.id}
                      to={s.path}
                      onClick={() => setExpanded(false)}
                      className={`flex items-start gap-2 p-2 rounded-lg text-xs transition-colors ${
                        isCurrent ? 'bg-teal/25 text-white' : 'hover:bg-white/5 text-white/85'
                      }`}
                    >
                      {isDone ? (
                        <CheckCircle2 className="w-3.5 h-3.5 text-teal-border shrink-0 mt-0.5" />
                      ) : (
                        <span className="w-3.5 h-3.5 rounded-full border border-white/40 flex items-center justify-center text-[9px] shrink-0 mt-0.5">
                          {s.id}
                        </span>
                      )}
                      <div className="min-w-0">
                        <div className="font-semibold leading-tight">{s.title}</div>
                        <div className="text-[10px] text-white/65 leading-snug mt-0.5">{s.note}</div>
                      </div>
                    </Link>
                  );
                })}
              </div>
              <div className="px-3 py-2 border-t border-white/10 flex items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={resetDemoProject}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-teal-border hover:text-white"
                >
                  <RotateCcw className="w-3 h-3" />
                  <span>Reset demo</span>
                </button>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setDemoPanelOpen(false)}
                    className="text-[11px] text-white/60 hover:text-white"
                  >
                    Hide
                  </button>
                  <Link
                    to={nextStep.path}
                    onClick={() => setExpanded(false)}
                    className="inline-flex items-center gap-0.5 text-[11px] font-semibold bg-teal px-2.5 py-1 rounded-md text-white hover:bg-teal-dark"
                  >
                    <span>Next</span>
                    <ChevronRight className="w-3 h-3" />
                  </Link>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
