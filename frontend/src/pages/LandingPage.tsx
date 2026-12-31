import { Suspense, lazy, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion, useScroll, useSpring } from 'framer-motion';
import { ArrowRight, ChevronDown, RotateCw } from 'lucide-react';
import { BrandLogo } from '../components/BrandLogo';

const ScopePilot3DStage = lazy(() =>
  import('../components/landing/ScopePilot3DStage').then((m) => ({ default: m.ScopePilot3DStage })),
);

export function LandingPage() {
  const storyTrackRef = useRef<HTMLDivElement>(null);
  const progressRef = useRef(0);
  const dragYawRef = useRef(0);
  const draggingRef = useRef(false);
  const dragStartX = useRef(0);
  const dragStartYaw = useRef(0);

  const { scrollYProgress } = useScroll({
    target: storyTrackRef,
    offset: ['start start', 'end end'],
  });
  const smoothProgress = useSpring(scrollYProgress, { stiffness: 120, damping: 28, mass: 0.3 });

  // Only update React state across coarse threshold crossings -> ZERO scroll lag!
  const [phase, setPhase] = useState<'intro' | 'gate' | 'reveal'>('intro');
  const [showIncomingMsg, setShowIncomingMsg] = useState(true);
  const [decisionResolved, setDecisionResolved] = useState(false);
  const [decisionOption, setDecisionOption] = useState<'on_submit' | 'after_approval'>('on_submit');

  useEffect(() => {
    return scrollYProgress.on('change', (v) => {
      progressRef.current = v;
      setShowIncomingMsg((prev) => {
        const next = v < 0.16;
        return prev === next ? prev : next;
      });
      if (v >= 0.93) {
        setPhase((prev) => (prev === 'reveal' ? prev : 'reveal'));
      } else if (v >= 0.53 && v <= 0.67) {
        setPhase((prev) => (prev === 'gate' ? prev : 'gate'));
      } else {
        setPhase((prev) => (prev === 'intro' ? prev : 'intro'));
      }
    });
  }, [scrollYProgress]);

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    draggingRef.current = true;
    dragStartX.current = e.clientX;
    dragStartYaw.current = dragYawRef.current;
  };
  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!draggingRef.current) return;
    dragYawRef.current = dragStartYaw.current + (e.clientX - dragStartX.current) * 0.005;
  };
  const endDrag = () => {
    draggingRef.current = false;
  };

  const handleLogoClick = (e: React.MouseEvent<HTMLAnchorElement>) => {
    e.preventDefault();
    dragYawRef.current = 0;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="min-h-screen bg-canvas text-ink flex flex-col">
      {/* Soft 2px Oxblood scroll progress hairline at very top edge */}
      <motion.div
        aria-hidden="true"
        className="fixed top-0 inset-x-0 h-[2px] z-[60] origin-left pointer-events-none"
        style={{
          scaleX: smoothProgress,
          background: 'linear-gradient(90deg, #48212d 0%, #642b38 60%, #d9bfa5 100%)',
        }}
      />

      {/* Ultra-minimal floating header */}
      <header className="fixed top-0 inset-x-0 z-50 h-16 px-5 sm:px-8 flex items-center justify-between pointer-events-none">
        <Link to="/" onClick={handleLogoClick} className="pointer-events-auto" aria-label="ScopePilot — back to top">
          <BrandLogo />
        </Link>
        <div className="flex items-center gap-2 pointer-events-auto">
          <Link
            to="/app/overview"
            className="hidden sm:inline-flex items-center h-9 px-3.5 rounded-full bg-white/80 backdrop-blur border border-line text-navy text-xs font-semibold hover:bg-white transition-colors shadow-sm"
          >
            Workspace
          </Link>
          <Link
            to="/app/new"
            className="btn-primary-gradient inline-flex items-center gap-1.5 h-9 px-4 rounded-full text-white text-xs font-semibold shadow-sm"
          >
            <span>Try yours</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </header>

      {/* FULL-PAGE, SILKY-FAST 3D STUDIO SCROLL */}
      <section
        ref={storyTrackRef}
        className="relative h-[460vh] studio-grid-bg bg-gradient-to-b from-[#FCFAF7] via-[#F6F0E8] to-[#EEE6DC]"
      >
        <div
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={endDrag}
          onPointerLeave={endDrag}
          className="sticky top-0 h-screen w-full overflow-hidden select-none cursor-grab active:cursor-grabbing"
        >
          {/* Giant subtle ScopePilot watermark in background (borrowed polish!) */}
          <div aria-hidden="true" className="absolute inset-0 flex items-center justify-center pointer-events-none overflow-hidden">
            <span
              className="text-[16vw] font-extrabold tracking-[-0.04em] text-navy/[0.04] whitespace-nowrap"
              style={{ fontFamily: '"Plus Jakarta Sans", Inter, sans-serif' }}
            >
              SCOPEPILOT
            </span>
          </div>

          {/* Centered full-viewport 3D canvas */}
          <div className="absolute inset-0">
            <Suspense fallback={null}>
              <ScopePilot3DStage
                progressRef={progressRef}
                dragYawRef={dragYawRef}
                decisionResolved={decisionResolved}
                decisionOption={decisionOption}
              />
            </Suspense>
          </div>

          {/* Solid crisp incoming client message card dead-centered right on the front edge of the table */}
          <div className="absolute inset-x-0 top-[63vh] flex justify-center z-30 px-4 pointer-events-none">
            <motion.div
              initial={false}
              animate={{ opacity: showIncomingMsg ? 1 : 0, y: showIncomingMsg ? 0 : 12 }}
              transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
              className="w-full max-w-lg"
            >
              <div className="bg-surface border border-teal-border rounded-2xl px-4 py-2.5 shadow-elevated">
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="inline-flex items-center gap-1.5 text-[10px] font-mono font-semibold uppercase tracking-wider text-unclear-text">
                    <span className="relative flex h-2 w-2">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-unclear opacity-70" />
                      <span className="relative inline-flex rounded-full h-2 w-2 bg-unclear" />
                    </span>
                    <span>New client message · Hearth &amp; Crumb Bakery</span>
                  </span>
                  <span className="text-[10px] font-mono text-muted">Just now</span>
                </div>
                <p className="font-serif italic text-xs sm:text-sm text-navy leading-relaxed">
                  “I need a website where customers can{' '}
                  <span className="bg-confirmed-bg text-confirmed-text px-1 rounded not-italic font-sans font-semibold text-[11px]">
                    order cakes
                  </span>{' '}
                  and{' '}
                  <span className="bg-confirmed-bg text-confirmed-text px-1 rounded not-italic font-sans font-semibold text-[11px]">
                    pay online
                  </span>
                  . Keep it{' '}
                  <span className="bg-unclear-bg text-unclear-text px-1 rounded not-italic font-sans font-semibold text-[11px]">
                    simple
                  </span>
                  , and I want it{' '}
                  <span className="bg-missing-bg text-missing-text px-1 rounded not-italic font-sans font-semibold text-[11px]">
                    before the festival season
                  </span>
                  .”
                </p>
              </div>
            </motion.div>
          </div>

          {/* Subtle drag + scroll cues at very start */}
          {phase === 'intro' && (
            <div className="absolute bottom-3.5 left-1/2 -translate-x-1/2 flex items-center gap-4 text-[11px] font-medium text-ink-muted pointer-events-none bg-white/75 backdrop-blur px-4 py-1 rounded-full border border-line/80 shadow-sm">
              <span className="inline-flex items-center gap-1">
                <ChevronDown className="w-3.5 h-3.5 text-teal animate-bounce" />
                Scroll
              </span>
              <span className="text-line">|</span>
              <span className="inline-flex items-center gap-1 font-serif italic text-teal-dark">
                <RotateCw className="w-3 h-3" />
                Drag to rotate
              </span>
            </div>
          )}

          {/* Clean Decision Gate pills right inside the moment */}
          {phase === 'gate' && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className="absolute bottom-8 left-1/2 -translate-x-1/2 z-30 flex items-center gap-2 bg-white/92 backdrop-blur border border-line rounded-full p-1.5 shadow-elevated"
            >
              <button
                type="button"
                onClick={() => {
                  setDecisionOption('on_submit');
                  setDecisionResolved(true);
                }}
                className={`h-8 px-4 rounded-full text-xs font-semibold transition-all ${decisionResolved && decisionOption === 'on_submit'
                  ? 'bg-teal text-white shadow-sm'
                  : 'text-navy hover:bg-canvas'
                  }`}
              >
                Pay on submit
              </button>
              <button
                type="button"
                onClick={() => {
                  setDecisionOption('after_approval');
                  setDecisionResolved(true);
                }}
                className={`h-8 px-4 rounded-full text-xs font-semibold transition-all ${decisionResolved && decisionOption === 'after_approval'
                  ? 'bg-teal text-white shadow-sm'
                  : 'text-navy hover:bg-canvas'
                  }`}
              >
                Pay after approval
              </button>
            </motion.div>
          )}

          {/* Natural, intriguing ScopePilot brand reveal after the moment */}
          <motion.div
            animate={{
              opacity: phase === 'reveal' ? 1 : 0,
              y: phase === 'reveal' ? 0 : 24,
              scale: phase === 'reveal' ? 1 : 0.96,
            }}
            transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
            className={`absolute inset-0 z-20 flex flex-col items-center justify-center px-6 text-center ${phase === 'reveal' ? 'pointer-events-auto' : 'pointer-events-none'
              }`}
          >
            <div
              className="px-10 py-10 rounded-3xl flex flex-col items-center"
              style={{
                background: 'radial-gradient(closest-side, rgba(252,250,247,0.96) 58%, rgba(246,240,232,0) 100%)',
              }}
            >
              <img
                src="/scopepilot-logo.jpg"
                alt="ScopePilot"
                className="h-20 sm:h-28 md:h-32 w-auto object-contain select-none mix-blend-multiply"
                draggable={false}
              />
              <p className="mt-4 text-base sm:text-xl text-[#40383A] font-serif italic max-w-md mx-auto">
                One messy message in. A decision-ready scope out.
              </p>

              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                <Link
                  to="/app/overview"
                  className="btn-primary-gradient inline-flex items-center gap-2 h-12 px-7 rounded-full text-[#FCFAF7] text-sm font-semibold shadow-elevated hover:-translate-y-0.5 transition-transform"
                >
                  <span>See it live</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>
                <Link
                  to="/app/new"
                  className="inline-flex items-center gap-2 h-12 px-6 rounded-full bg-[#FCFAF7] border border-[#E6DDD4] text-[#292326] text-sm font-semibold hover:bg-[#EEE6DC] transition-colors shadow-sm"
                >
                  <span>Paste your own message</span>
                </Link>
              </div>
            </div>
          </motion.div>
        </div>
      </section>
    </div>
  );
}
