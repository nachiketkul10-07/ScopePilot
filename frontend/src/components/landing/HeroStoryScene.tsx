import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  AlertTriangle,
  CheckCircle2,
  FileCheck2,
  GitBranch,
  HelpCircle,
  Pause,
  Play,
  RotateCcw,
  ShieldCheck,
} from 'lucide-react';

type SceneIndex = 0 | 1 | 2;

const SCENES: { id: SceneIndex; label: string; caption: string }[] = [
  {
    id: 0,
    label: '1. The Confusion',
    caption: 'Unclear client chats, conflicting requests, and missing deadlines overwhelm the team.',
  },
  {
    id: 1,
    label: '2. Guide Arrives',
    caption: 'ScopePilot brings calm structure — connecting every statement to real evidence.',
  },
  {
    id: 2,
    label: '3. Project Clarity',
    caption: 'Decisions resolve, safe-to-start work unlocks, and a clean project brief forms.',
  },
];

const EASE = [0.22, 1, 0.36, 1] as const;

export function HeroStoryScene() {
  const prefersReduced = useReducedMotion();
  const [scene, setScene] = useState<SceneIndex>(prefersReduced ? 2 : 0);
  const [playing, setPlaying] = useState(!prefersReduced);

  useEffect(() => {
    if (!playing || prefersReduced) return;
    const timer = window.setInterval(() => {
      setScene((prev) => ((prev + 1) % 3) as SceneIndex);
    }, 4600);
    return () => window.clearInterval(timer);
  }, [playing, prefersReduced]);

  const isConfused = scene === 0;
  const isGuided = scene === 1;
  const isClear = scene === 2;

  return (
    <div className="bg-surface border border-line rounded-2xl shadow-elevated overflow-hidden">
      {/* Top control bar */}
      <div className="px-4 py-3 bg-canvas border-b border-line flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5" role="tablist" aria-label="Story scenes">
          {SCENES.map((s) => (
            <button
              key={s.id}
              type="button"
              role="tab"
              aria-selected={scene === s.id}
              onClick={() => {
                setScene(s.id);
                setPlaying(false);
              }}
              className={`px-2.5 py-1 rounded-md text-xs font-semibold transition-all ${
                scene === s.id
                  ? 'bg-navy text-white shadow-sm'
                  : 'text-ink-muted hover:text-navy hover:bg-white'
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setPlaying((p) => !p)}
            aria-label={playing ? 'Pause story animation' : 'Play story animation'}
            className="p-1.5 rounded-md text-ink-muted hover:text-navy hover:bg-white transition-colors"
          >
            {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
          </button>
          <button
            type="button"
            onClick={() => {
              setScene(0);
              setPlaying(true);
            }}
            aria-label="Replay story animation"
            className="p-1.5 rounded-md text-ink-muted hover:text-navy hover:bg-white transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Animated stage */}
      <div className="relative h-[385px] sm:h-[410px] w-full overflow-hidden bg-gradient-to-b from-[#F4F8FB] via-[#F9FBFD] to-[#EEF4F7]">
        {/* Subtle studio grid */}
        <div
          className="absolute inset-0 opacity-45"
          style={{
            backgroundImage:
              'linear-gradient(to right, #E2E8F0 1px, transparent 1px), linear-gradient(to bottom, #E2E8F0 1px, transparent 1px)',
            backgroundSize: '36px 36px',
          }}
        />

        {/* Ambient warmth shift from amber confusion -> teal clarity */}
        <motion.div
          aria-hidden="true"
          className="absolute -top-24 -right-24 w-72 h-72 rounded-full blur-3xl pointer-events-none"
          animate={{
            backgroundColor: isConfused
              ? 'rgba(217, 119, 6, 0.14)'
              : isGuided
                ? 'rgba(37, 99, 235, 0.12)'
                : 'rgba(13, 148, 136, 0.18)',
          }}
          transition={{ duration: 0.9, ease: EASE }}
        />

        {/* Animated Evidence Threads (visible in scenes 1 & 2) */}
        <svg
          className="absolute inset-0 w-full h-full pointer-events-none"
          viewBox="0 0 600 410"
          preserveAspectRatio="xMidYMid meet"
          aria-hidden="true"
        >
          <motion.path
            d="M 155 110 C 230 110, 240 82, 315 82"
            fill="none"
            stroke="#0D9488"
            strokeWidth="2"
            strokeDasharray="6 4"
            initial={{ pathLength: 0, opacity: 0 }}
            animate={{ pathLength: isClear || isGuided ? 1 : 0, opacity: isClear ? 0.85 : isGuided ? 0.5 : 0 }}
            transition={{ duration: 0.75, ease: EASE }}
          />
          <motion.path
            d="M 155 128 C 230 128, 250 156, 315 156"
            fill="none"
            stroke="#D97706"
            strokeWidth="2"
            strokeDasharray="6 4"
            initial={{ pathLength: 0, opacity: 0 }}
            animate={{ pathLength: isClear || isGuided ? 1 : 0, opacity: isClear ? 0.85 : isGuided ? 0.45 : 0 }}
            transition={{ duration: 0.85, delay: 0.12, ease: EASE }}
          />
          <motion.path
            d="M 480 120 C 515 120, 515 205, 480 205"
            fill="none"
            stroke="#16A34A"
            strokeWidth="2"
            initial={{ pathLength: 0, opacity: 0 }}
            animate={{ pathLength: isClear ? 1 : 0, opacity: isClear ? 0.9 : 0 }}
            transition={{ duration: 0.7, delay: 0.2, ease: EASE }}
          />
        </svg>

        {/* FLOATING / ORGANIZING CLIENT ARTIFACTS */}
        {/* Card 1: Client chat */}
        <motion.div
          className="absolute z-20 bg-white border rounded-xl px-3 py-2 shadow-card w-[178px]"
          animate={{
            top: isConfused ? 26 : 36,
            left: isConfused ? 18 : 20,
            rotate: isConfused ? -7 : 0,
            borderColor: isClear ? '#0D9488' : '#E2E8F0',
          }}
          transition={{ duration: 0.75, ease: EASE }}
        >
          <div className="flex items-center justify-between mb-1">
            <span className="font-mono text-[10px] font-semibold text-teal-dark">CLIENT MESSAGE</span>
            {isConfused && <HelpCircle className="w-3.5 h-3.5 text-unclear" />}
            {!isConfused && <CheckCircle2 className="w-3.5 h-3.5 text-confirmed" />}
          </div>
          <p className="font-serif text-[11px] leading-snug text-navy">
            “Order cakes &amp; <span className={isConfused ? '' : 'bg-teal-tint text-teal-dark px-0.5 rounded'}>pay online</span>. Keep it simple before festival season.”
          </p>
        </motion.div>

        {/* Card 2: Sticky note / Deadline */}
        <motion.div
          className="absolute z-20 rounded-xl px-2.5 py-2 border shadow-card w-[158px]"
          animate={{
            top: isConfused ? 58 : 118,
            left: isConfused ? 215 : 20,
            rotate: isConfused ? 9 : 0,
            backgroundColor: isConfused ? '#FEF9C3' : '#FFFBEB',
            borderColor: isConfused ? '#FDE047' : '#FDE68A',
          }}
          transition={{ duration: 0.75, delay: 0.05, ease: EASE }}
        >
          <div className="flex items-center gap-1 text-[10px] font-semibold text-unclear-text mb-0.5">
            <AlertTriangle className="w-3 h-3" />
            <span>{isConfused ? 'WAIT… WHEN??' : 'E-03 · UNCLEAR'}</span>
          </div>
          <p className="text-[11px] text-navy font-medium leading-tight">
            {isConfused ? '“Before festival season” — no date!' : 'Festival launch date needs confirmation'}
          </p>
        </motion.div>

        {/* Card 3: Requirement card (transforms from chaotic note) */}
        <motion.div
          className="absolute z-20 bg-white border rounded-xl px-3 py-2 shadow-card w-[195px]"
          animate={{
            top: isConfused ? 128 : 34,
            right: isConfused ? 18 : 18,
            rotate: isConfused ? 6 : 0,
            borderColor: isClear ? '#BBF7D0' : '#E2E8F0',
          }}
          transition={{ duration: 0.75, delay: 0.08, ease: EASE }}
        >
          <div className="flex items-center justify-between mb-0.5">
            <span className="font-mono text-[10px] text-ink-muted">
              {isConfused ? 'CONFLICTING NOTE' : 'E-02 · CONFIRMED'}
            </span>
            {isClear ? (
              <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-confirmed-bg text-confirmed-text">
                Verified
              </span>
            ) : (
              <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-unclear-bg text-unclear-text">?</span>
            )}
          </div>
          <p className="text-[11px] font-semibold text-navy leading-snug">
            Online checkout &amp; payment capture
          </p>
        </motion.div>

        {/* Card 4: Decision D-01 & Brief card */}
        <motion.div
          className="absolute z-20 bg-white border rounded-xl px-3 py-2 shadow-card w-[195px]"
          animate={{
            top: isConfused ? 24 : 114,
            right: isConfused ? 155 : 18,
            rotate: isConfused ? -10 : 0,
            opacity: isConfused ? 0.92 : 1,
            borderColor: isClear ? '#0D9488' : isGuided ? '#2563EB' : '#FECACA',
          }}
          transition={{ duration: 0.8, delay: 0.12, ease: EASE }}
        >
          <div className="flex items-center justify-between mb-0.5">
            <span className="font-mono text-[10px] font-semibold text-teal-dark">
              {isConfused ? 'MISSING INFO' : 'DECISION D-01'}
            </span>
            <GitBranch className="w-3 h-3 text-teal" />
          </div>
          <p className="text-[11px] font-semibold text-navy leading-snug">
            When should customers pay?
          </p>
          <div className="mt-1 flex items-center gap-1 text-[10px]">
            <span className="px-1.5 py-0.5 rounded bg-confirmed-bg text-confirmed-text font-medium">
              2 Safe
            </span>
            <span className="px-1.5 py-0.5 rounded bg-missing-bg text-missing-text font-medium">
              {isClear ? 'Resolved!' : '2 On hold'}
            </span>
          </div>
        </motion.div>

        {/* Brief Output Badge — appears cleanly in Scene 3 */}
        <AnimatePresence>
          {isClear && (
            <motion.div
              initial={{ opacity: 0, y: 12, scale: 0.94 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 8, scale: 0.95 }}
              transition={{ duration: 0.5, ease: EASE }}
              className="absolute z-30 right-4 bottom-24 bg-navy text-white rounded-xl px-3.5 py-2.5 shadow-elevated flex items-center gap-2.5"
            >
              <span className="w-7 h-7 rounded-lg bg-teal flex items-center justify-center shrink-0">
                <FileCheck2 className="w-4 h-4 text-white" />
              </span>
              <div>
                <div className="text-[11px] font-semibold flex items-center gap-1">
                  <span>Scope Brief v1.0</span>
                  <ShieldCheck className="w-3.5 h-3.5 text-teal-border" />
                </div>
                <div className="text-[10px] text-teal-tint">Evidence-backed &amp; approved</div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* HUMAN CHARACTERS ILLUSTRATION (Strictly human professionals — zero robots!) */}
        <svg
          className="absolute bottom-0 left-0 w-full h-[215px] pointer-events-none z-10"
          viewBox="0 0 600 215"
          preserveAspectRatio="xMidYMax meet"
          aria-hidden="true"
        >
          {/* Studio desk */}
          <rect x="45" y="168" width="510" height="10" rx="5" fill="#172B4D" opacity="0.92" />
          <rect x="76" y="178" width="10" height="37" fill="#334155" />
          <rect x="514" y="178" width="10" height="37" fill="#334155" />

          {/* Laptops on desk */}
          <g>
            <rect x="115" y="152" width="76" height="16" rx="3" fill="#475569" />
            <rect x="108" y="165" width="90" height="4" rx="2" fill="#94A3B8" />
            <rect x="122" y="155" width="62" height="10" rx="1.5" fill={isClear ? '#99F6E4' : '#CBD5E1'} />
          </g>
          <g>
            <rect x="275" y="152" width="76" height="16" rx="3" fill="#475569" />
            <rect x="268" y="165" width="90" height="4" rx="2" fill="#94A3B8" />
            <rect x="282" y="155" width="62" height="10" rx="1.5" fill={isClear ? '#BBF7D0' : '#CBD5E1'} />
          </g>

          {/* Freelancer 1 (Left — Designer) */}
          <motion.g
            animate={{ y: isConfused ? [0, -2, 0] : 0 }}
            transition={{ duration: 2.2, repeat: isConfused ? Infinity : 0, ease: 'easeInOut' }}
          >
            {/* Torso */}
            <path d="M 110 168 C 110 124, 134 114, 152 114 C 170 114, 194 124, 194 168 Z" fill="#1E3A5F" />
            {/* Collar */}
            <path d="M 142 114 L 152 132 L 162 114 Z" fill="#FFFFFF" />
            {/* Neck */}
            <rect x="145" y="102" width="14" height="15" rx="5" fill="#E8B89A" />
            {/* Head */}
            <circle cx="152" cy="85" r="21" fill="#F0C4A8" />
            {/* Hair */}
            <path d="M 131 85 C 130 62, 174 60, 174 85 C 169 72, 141 72, 131 85 Z" fill="#2A2320" />
            {/* Eyes */}
            <circle cx="145" cy="86" r="2" fill="#172B4D" />
            <circle cx="159" cy="86" r="2" fill="#172B4D" />
            {/* Expression: confused -> attentive -> confident smile */}
            {isConfused && (
              <path d="M 145 96 Q 152 92 159 96" stroke="#7C4D3A" strokeWidth="2" fill="none" strokeLinecap="round" />
            )}
            {isGuided && (
              <line x1="146" y1="95" x2="158" y2="95" stroke="#7C4D3A" strokeWidth="2" strokeLinecap="round" />
            )}
            {isClear && (
              <path d="M 145 94 Q 152 101 159 94" stroke="#7C4D3A" strokeWidth="2" fill="none" strokeLinecap="round" />
            )}
            {/* Hand raised to chin when confused */}
            <motion.circle
              cx="166"
              cy="102"
              r="6"
              fill="#F0C4A8"
              animate={{ opacity: isConfused ? 1 : 0, x: isConfused ? 0 : 12, y: isConfused ? 0 : 18 }}
              transition={{ duration: 0.4 }}
            />
          </motion.g>

          {/* Freelancer 2 (Center — Developer) */}
          <motion.g
            animate={{ y: isConfused ? [0, -1.5, 0] : 0 }}
            transition={{ duration: 2.6, repeat: isConfused ? Infinity : 0, ease: 'easeInOut', delay: 0.3 }}
          >
            {/* Torso */}
            <path d="M 272 168 C 272 124, 294 114, 314 114 C 334 114, 356 124, 356 168 Z" fill="#334155" />
            {/* Inner shirt */}
            <path d="M 304 114 L 314 134 L 324 114 Z" fill="#E2E8F0" />
            {/* Neck */}
            <rect x="307" y="102" width="14" height="15" rx="5" fill="#C68E68" />
            {/* Head */}
            <circle cx="314" cy="84" r="21" fill="#D59D77" />
            {/* Hair */}
            <path d="M 292 84 C 292 58, 336 58, 336 82 C 332 70, 300 68, 292 84 Z" fill="#1C1917" />
            {/* Glasses */}
            <rect x="300" y="79" width="11" height="8" rx="2" fill="none" stroke="#172B4D" strokeWidth="1.6" />
            <rect x="317" y="79" width="11" height="8" rx="2" fill="none" stroke="#172B4D" strokeWidth="1.6" />
            <line x1="311" y1="83" x2="317" y2="83" stroke="#172B4D" strokeWidth="1.6" />
            {/* Eyes */}
            <circle cx="305.5" cy="83" r="1.7" fill="#172B4D" />
            <circle cx="322.5" cy="83" r="1.7" fill="#172B4D" />
            {/* Mouth */}
            {isConfused && (
              <path d="M 308 95 Q 314 91 320 96" stroke="#6B3F2E" strokeWidth="2" fill="none" strokeLinecap="round" />
            )}
            {isGuided && (
              <line x1="308" y1="95" x2="320" y2="95" stroke="#6B3F2E" strokeWidth="2" strokeLinecap="round" />
            )}
            {isClear && (
              <path d="M 307 93 Q 314 100 321 93" stroke="#6B3F2E" strokeWidth="2" fill="none" strokeLinecap="round" />
            )}
          </motion.g>

          {/* Confused question marks above freelancers in Scene 1 */}
          <motion.g
            animate={{ opacity: isConfused ? 1 : 0, y: isConfused ? [0, -5, 0] : -10 }}
            transition={{ duration: 2, repeat: isConfused ? Infinity : 0, ease: 'easeInOut' }}
          >
            <text x="172" y="54" fill="#D97706" fontSize="20" fontWeight="700" fontFamily="Inter, sans-serif">?</text>
            <text x="336" y="48" fill="#DC2626" fontSize="22" fontWeight="700" fontFamily="Inter, sans-serif">?</text>
            <text x="115" y="60" fill="#D97706" fontSize="15" fontWeight="700" fontFamily="Inter, sans-serif">?</text>
          </motion.g>

          {/* Knowledgeable Human Guide (ScopePilot — enters calmly on right!) */}
          <motion.g
            initial={{ x: 95, opacity: 0 }}
            animate={{
              x: isConfused ? 95 : 0,
              opacity: isConfused ? 0 : 1,
            }}
            transition={{ duration: 0.85, ease: EASE }}
          >
            {/* Teal blazer */}
            <path d="M 418 168 C 418 118, 444 106, 466 106 C 488 106, 514 118, 514 168 Z" fill="#0D9488" />
            {/* White shirt collar */}
            <path d="M 454 106 L 466 130 L 478 106 Z" fill="#FFFFFF" />
            {/* Neck */}
            <rect x="459" y="93" width="14" height="16" rx="5" fill="#E6B394" />
            {/* Head */}
            <circle cx="466" cy="74" r="22" fill="#EFC0A2" />
            {/* Hair */}
            <path d="M 443 76 C 441 48, 491 46, 490 76 C 485 60, 452 60, 443 76 Z" fill="#172B4D" />
            {/* Warm confident eyes */}
            <circle cx="458" cy="75" r="2" fill="#172B4D" />
            <circle cx="474" cy="75" r="2" fill="#172B4D" />
            {/* Confident warm smile */}
            <path d="M 458 84 Q 466 92 474 84" stroke="#7C4D3A" strokeWidth="2.1" fill="none" strokeLinecap="round" />
            {/* Clipboard held by guide */}
            <rect x="404" y="128" width="32" height="40" rx="4" fill="#FFFFFF" stroke="#172B4D" strokeWidth="1.8" />
            <rect x="412" y="124" width="16" height="6" rx="2" fill="#172B4D" />
            <line x1="410" y1="138" x2="430" y2="138" stroke="#16A34A" strokeWidth="2.2" strokeLinecap="round" />
            <line x1="410" y1="146" x2="428" y2="146" stroke="#0D9488" strokeWidth="2.2" strokeLinecap="round" />
            <line x1="410" y1="154" x2="424" y2="154" stroke="#D97706" strokeWidth="2.2" strokeLinecap="round" />
            {/* Guide label badge */}
            <g transform="translate(425, 18)">
              <rect x="0" y="0" width="84" height="22" rx="11" fill="#172B4D" />
              <text x="42" y="14.5" textAnchor="middle" fill="#FFFFFF" fontSize="10" fontWeight="600" fontFamily="Inter, sans-serif">
                Your Guide
              </text>
            </g>
          </motion.g>
        </svg>
      </div>

      {/* Caption footer */}
      <div className="px-5 py-3 bg-white border-t border-line flex items-center justify-between gap-4">
        <AnimatePresence mode="wait">
          <motion.p
            key={scene}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.25 }}
            className="text-xs sm:text-sm text-ink"
          >
            <strong className="text-navy">{SCENES[scene].label}:</strong> {SCENES[scene].caption}
          </motion.p>
        </AnimatePresence>
      </div>
    </div>
  );
}
