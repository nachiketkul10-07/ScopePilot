import { Suspense, lazy, useRef } from 'react';
import { Link } from 'react-router-dom';
import { motion, useScroll, useSpring, useTransform } from 'framer-motion';
import { ArrowDown, ArrowRight, CheckCircle2, MessageSquareText, Sparkles } from 'lucide-react';

const Hero3DScene = lazy(() =>
  import('./Hero3DScene').then((m) => ({ default: m.Hero3DScene })),
);

const SIMPLE_STEPS = [
  { label: 'Share client chat', dot: '#B77932' },
  { label: 'Clear up doubts', dot: '#642B38' },
  { label: 'Agree on plan', dot: '#28734E' },
];

export function HeroIntroSection({ onScrollToStory }: { onScrollToStory: () => void }) {
  const heroRef = useRef<HTMLElement>(null);

  // Smooth continuous scroll-linked handoff straight into the existing 3D story below
  const { scrollYProgress } = useScroll({
    target: heroRef,
    offset: ['start start', 'end start'],
  });
  const smoothScroll = useSpring(scrollYProgress, { stiffness: 110, damping: 26, mass: 0.35 });

  const contentY = useTransform(smoothScroll, [0, 1], [0, -56]);
  const contentOpacity = useTransform(smoothScroll, [0, 0.78, 1], [1, 0.45, 0.08]);
  const stageY = useTransform(smoothScroll, [0, 1], [0, -34]);
  const stageScale = useTransform(smoothScroll, [0, 1], [1, 0.94]);
  const watermarkX = useTransform(smoothScroll, [0, 1], [0, -70]);
  const scrollCueOpacity = useTransform(smoothScroll, [0, 0.25], [1, 0]);

  return (
    <section
      ref={heroRef}
      aria-label="Welcome to ScopePilot"
      className="relative min-h-[100svh] w-full studio-grid-bg overflow-x-clip flex flex-col justify-between"
    >
      {/* Subtle ambient editorial glow orbs consistent with the Oxblood / Champagne palette */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -right-24 w-[28rem] h-[28rem] rounded-full blur-3xl opacity-55"
        style={{ background: 'radial-gradient(circle, rgba(217, 191, 165, 0.55) 0%, transparent 70%)' }}
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute bottom-12 -left-24 w-[24rem] h-[24rem] rounded-full blur-3xl opacity-45"
        style={{ background: 'radial-gradient(circle, rgba(135, 63, 76, 0.16) 0%, transparent 70%)' }}
      />

      {/* Giant faint outlined watermark echoing the existing ScopePilot studio stage */}
      <motion.div
        aria-hidden="true"
        style={{ x: watermarkX }}
        className="pointer-events-none absolute inset-0 flex items-center justify-center overflow-hidden"
      >
        <span
          className="outline-watermark text-[18vw] font-extrabold tracking-[-0.04em] whitespace-nowrap select-none opacity-75"
          style={{ fontFamily: '"Plus Jakarta Sans", Inter, sans-serif' }}
        >
          CLARITY
        </span>
      </motion.div>

      {/* Main Hero Grid */}
      <div className="relative z-10 flex-1 max-w-7xl w-full mx-auto px-6 sm:px-10 pt-24 pb-10 sm:pt-28 sm:pb-12 flex items-center">
        <div className="w-full grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-10 items-center">
          {/* Left: Minimal, human-friendly explanation (zero technical jargon) */}
          <motion.div
            style={{ y: contentY, opacity: contentOpacity }}
            className="lg:col-span-6 text-center lg:text-left"
          >
            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
              className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-surface/90 border border-line shadow-sm mb-5"
            >
              <Sparkles className="w-3.5 h-3.5 text-teal" />
              <span className="text-[11px] font-semibold uppercase tracking-[0.2em] text-teal">
                Meet ScopePilot
              </span>
            </motion.div>

            <motion.h1
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.65, delay: 0.08, ease: [0.22, 1, 0.36, 1] }}
              className="text-4xl sm:text-5xl xl:text-[3.75rem] font-extrabold tracking-[-0.03em] text-navy leading-[1.08]"
              style={{ fontFamily: '"Plus Jakarta Sans", Inter, sans-serif' }}
            >
              Turn messy client chats
              <span className="block font-serif italic font-normal text-teal mt-1">
                into a clear project plan.
              </span>
            </motion.h1>

            <motion.p
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.65, delay: 0.16, ease: [0.22, 1, 0.36, 1] }}
              className="mt-5 text-base sm:text-lg text-ink/90 max-w-lg mx-auto lg:mx-0 leading-relaxed"
            >
              Spot unclear wishes early, agree on what is included, and start every project with total confidence.
            </motion.p>

            {/* Ultra-minimal 3-step visual strip */}
            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.65, delay: 0.24, ease: [0.22, 1, 0.36, 1] }}
              className="mt-7 flex flex-wrap items-center justify-center lg:justify-start gap-2"
            >
              {SIMPLE_STEPS.map((step, i) => (
                <div key={step.label} className="inline-flex items-center gap-2">
                  <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-surface/90 border border-line text-xs font-medium text-navy shadow-sm">
                    <span
                      className="w-2 h-2 rounded-full shrink-0"
                      style={{ backgroundColor: step.dot }}
                      aria-hidden="true"
                    />
                    <span>{step.label}</span>
                  </span>
                  {i < SIMPLE_STEPS.length - 1 && (
                    <ArrowRight className="w-3.5 h-3.5 text-muted hidden sm:inline" aria-hidden="true" />
                  )}
                </div>
              ))}
            </motion.div>

            {/* Clean action buttons */}
            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.65, delay: 0.32, ease: [0.22, 1, 0.36, 1] }}
              className="mt-8 flex flex-wrap items-center justify-center lg:justify-start gap-3"
            >
              <button
                type="button"
                onClick={onScrollToStory}
                className="btn-primary-gradient inline-flex items-center gap-2 h-12 px-7 rounded-full text-surface text-sm font-semibold shadow-elevated hover:-translate-y-0.5 transition-transform"
              >
                <span>See how it works</span>
                <ArrowDown className="w-4 h-4" />
              </button>
              <Link
                to="/app/overview"
                className="inline-flex items-center gap-2 h-12 px-6 rounded-full bg-surface/95 border border-line text-navy text-sm font-semibold hover:bg-white transition-colors shadow-sm"
              >
                <span>Open Workspace</span>
                <ArrowRight className="w-4 h-4 text-teal" />
              </Link>
            </motion.div>
          </motion.div>

          {/* Right: Interactive 3D Hero Stage with Japanese chibi character & animated 3D figures */}
          <motion.div
            style={{ y: stageY, scale: stageScale }}
            initial={{ opacity: 0, scale: 0.94 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.85, delay: 0.14, ease: [0.22, 1, 0.36, 1] }}
            className="lg:col-span-6 relative flex items-center justify-center"
          >
            <div className="relative w-full max-w-[560px] h-[360px] sm:h-[460px] lg:h-[520px]">
              {/* Soft subtle editorial corner crop marks framing the 3D showcase */}
              <div className="crop-frame absolute inset-2 sm:inset-4 rounded-3xl pointer-events-none opacity-65">
                <span className="crop-corner-bl" aria-hidden="true" />
                <span className="crop-corner-br" aria-hidden="true" />
              </div>

              {/* 3D Canvas */}
              <div className="relative z-10 w-full h-full">
                <Suspense
                  fallback={
                    <div className="w-full h-full flex items-center justify-center">
                      <div className="w-10 h-10 rounded-full border-2 border-teal/30 border-t-teal animate-spin" />
                    </div>
                  }
                >
                  <Hero3DScene />
                </Suspense>
              </div>

              {/* Subtle floating minimal story badges around the 3D scene */}
              <motion.div
                animate={{ y: [0, -6, 0] }}
                transition={{ duration: 4.2, repeat: Infinity, ease: 'easeInOut' }}
                className="hidden sm:flex absolute top-4 left-0 sm:-left-2 z-20 items-center gap-2 paper-card rounded-2xl px-3.5 py-2 pointer-events-none"
              >
                <span className="w-6 h-6 rounded-lg bg-unclear-bg text-unclear-text flex items-center justify-center">
                  <MessageSquareText className="w-3.5 h-3.5" />
                </span>
                <span className="text-xs font-serif italic text-navy">“Keep it simple…”</span>
              </motion.div>

              <motion.div
                animate={{ y: [0, 7, 0] }}
                transition={{ duration: 4.8, repeat: Infinity, ease: 'easeInOut', delay: 0.6 }}
                className="hidden sm:flex absolute bottom-8 right-0 sm:-right-2 z-20 items-center gap-2 paper-card rounded-2xl px-3.5 py-2 pointer-events-none"
              >
                <span className="w-6 h-6 rounded-lg bg-confirmed-bg text-confirmed-text flex items-center justify-center">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                </span>
                <span className="text-xs font-semibold text-navy">Ready to start</span>
              </motion.div>
            </div>
          </motion.div>
        </div>
      </div>

      {/* Gentle bottom scroll cue inviting a continuous glide into the existing story */}
      <motion.div
        style={{ opacity: scrollCueOpacity }}
        className="relative z-20 pb-6 flex justify-center"
      >
        <button
          type="button"
          onClick={onScrollToStory}
          className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-surface/85 backdrop-blur border border-line text-xs font-medium text-ink-muted hover:text-navy hover:bg-surface transition-colors shadow-sm"
        >
          <ArrowDown className="w-3.5 h-3.5 text-teal animate-bounce" />
          <span>Scroll to explore the story</span>
        </button>
      </motion.div>

      {/* Seamless feathered fade into the top of the existing 3D story track (no hard edge!) */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 bottom-0 h-24 z-10"
        style={{
          background: 'linear-gradient(to bottom, rgba(246, 240, 232, 0) 0%, rgba(246, 240, 232, 0.85) 100%)',
        }}
      />
    </section>
  );
}
