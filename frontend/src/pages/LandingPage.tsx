import { Suspense, lazy, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion, useScroll, useSpring } from 'framer-motion';
import { ArrowRight, ChevronDown, Pause, Play, RotateCw, Volume2, VolumeX } from 'lucide-react';
import { BrandLogo } from '../components/BrandLogo';
import { HeroIntroSection } from '../components/landing/HeroIntroSection';
import type { SpeakerId, SpeakingState } from '../components/landing/ScopePilot3DStage';
import { StorySideNarrative, type StorySceneId } from '../components/landing/StorySideNarrative';

type ClipKey = 'intro' | 'maya' | 'rohan' | 'kabir' | 'sam' | 'sam_evidence' | 'sam_decision' | 'sam_baseline' | 'outro';

const CLIP_SPEAKER: Record<ClipKey, SpeakerId | null> = {
  intro: null,
  maya: 'maya',
  rohan: 'rohan',
  kabir: 'kabir',
  sam: 'sam',
  sam_evidence: 'sam',
  sam_decision: 'sam',
  sam_baseline: 'sam',
  outro: null,
};

const CLIP_URLS: Record<ClipKey, string> = {
  intro: '/audio/intro_narrator.mp3',
  maya: '/audio/maya_simple.mp3',
  rohan: '/audio/rohan_payment.mp3',
  kabir: '/audio/kabir_date.mp3',
  sam: '/audio/sam_relax.mp3',
  sam_evidence: '/audio/sam_evidence.mp3',
  sam_decision: '/audio/sam_decision.mp3',
  sam_baseline: '/audio/sam_baseline.mp3',
  outro: '/audio/outro_reveal.mp3',
};

const ScopePilot3DStage = lazy(() =>
  import('../components/landing/ScopePilot3DStage').then((m) => ({ default: m.ScopePilot3DStage })),
);
const MascotShowcase = lazy(() =>
  import('../components/landing/MascotShowcase').then((m) => ({ default: m.MascotShowcase })),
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
  const [storyScene, setStoryScene] = useState<StorySceneId>(1);
  const [storyStep, setStoryStep] = useState<1 | 2 | 3>(1);
  const [showIncomingMsg, setShowIncomingMsg] = useState(true);
  const [decisionResolved, setDecisionResolved] = useState(false);
  const [decisionOption, setDecisionOption] = useState<'on_submit' | 'after_approval'>('on_submit');
  const [soundEnabled, setSoundEnabled] = useState(false);
  const [autoPlaying, setAutoPlaying] = useState(false);

  const autoPlayingRef = useRef(false);
  const autoScrollRafRef = useRef<number | null>(null);
  const autoStepTimerRef = useRef<number | null>(null);
  const autoRunIdRef = useRef(0);

  const soundEnabledRef = useRef(false);
  const audioRef = useRef<Record<ClipKey, HTMLAudioElement> | null>(null);
  const activeClipRef = useRef<HTMLAudioElement | null>(null);
  const introTimerRef = useRef<number | null>(null);
  const playedBeatRef = useRef<{ intro: boolean; sam: boolean; evidence: boolean; decision: boolean; baseline: boolean; outro: boolean }>({
    intro: false,
    sam: false,
    evidence: false,
    decision: false,
    baseline: false,
    outro: false,
  });

  // Real-time lip-sync state (mutated inside rAF, zero React re-renders!)
  const speakingRef = useRef<SpeakingState>({ speaker: null, level: 0 });
  const audioCtxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const lipRafRef = useRef<number | null>(null);
  const audioSourcesWiredRef = useRef(false);

  const stopLipMeter = () => {
    if (lipRafRef.current !== null) {
      window.cancelAnimationFrame(lipRafRef.current);
      lipRafRef.current = null;
    }
    speakingRef.current.speaker = null;
    speakingRef.current.level = 0;
  };

  const ensureAudioGraph = () => {
    if (audioSourcesWiredRef.current || !audioRef.current) return;
    try {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new AudioCtx();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.32;
      analyser.connect(ctx.destination);
      Object.values(audioRef.current).forEach((el) => {
        const src = ctx.createMediaElementSource(el);
        src.connect(analyser);
      });
      audioCtxRef.current = ctx;
      analyserRef.current = analyser;
      audioSourcesWiredRef.current = true;
    } catch {
      // Fallback safely if Web Audio is unavailable
    }
  };

  const startLipMeter = (speaker: SpeakerId) => {
    stopLipMeter();
    speakingRef.current.speaker = speaker;
    const analyser = analyserRef.current;
    const data = analyser ? new Uint8Array(analyser.fftSize) : null;
    const tick = () => {
      if (!activeClipRef.current || activeClipRef.current.paused) {
        stopLipMeter();
        return;
      }
      if (analyser && data) {
        analyser.getByteTimeDomainData(data);
        let sum = 0;
        for (let i = 0; i < data.length; i++) {
          const v = (data[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / data.length);
        // Snappy lip-sync gain curve so even soft syllables clearly open/close lips naturally
        const norm = Math.max(0, (rms - 0.008) * 6.2);
        speakingRef.current.level = Math.min(1, Math.pow(norm, 0.72));
      } else {
        // Gentle fallback syllable pulse if Web Audio API is blocked
        speakingRef.current.level = 0.4 + Math.sin(performance.now() * 0.022) * 0.35;
      }
      lipRafRef.current = window.requestAnimationFrame(tick);
    };
    lipRafRef.current = window.requestAnimationFrame(tick);
  };

  const stopAllAudio = () => {
    if (introTimerRef.current !== null) {
      window.clearTimeout(introTimerRef.current);
      introTimerRef.current = null;
    }
    if (activeClipRef.current) {
      activeClipRef.current.pause();
      activeClipRef.current.currentTime = 0;
      activeClipRef.current.onended = null;
      activeClipRef.current = null;
    }
    const map = audioRef.current;
    if (map) {
      Object.values(map).forEach((el) => {
        el.pause();
        el.currentTime = 0;
        el.onended = null;
      });
    }
    stopLipMeter();
  };

  const playClip = (key: ClipKey, onDone?: () => void) => {
    if (!soundEnabledRef.current || !audioRef.current) return;
    const el = audioRef.current[key];
    if (!el) return;
    if (audioCtxRef.current && audioCtxRef.current.state === 'suspended') {
      audioCtxRef.current.resume().catch(() => {});
    }
    if (activeClipRef.current && activeClipRef.current !== el) {
      activeClipRef.current.pause();
      activeClipRef.current.currentTime = 0;
      activeClipRef.current.onended = null;
    }
    activeClipRef.current = el;
    el.currentTime = 0;
    const speaker = CLIP_SPEAKER[key];
    el.onended = () => {
      if (activeClipRef.current === el) {
        activeClipRef.current = null;
        stopLipMeter();
      }
      if (onDone && soundEnabledRef.current) onDone();
    };
    el.play()
      .then(() => {
        if (activeClipRef.current === el && speaker) startLipMeter(speaker);
        else stopLipMeter();
      })
      .catch(() => {
        stopLipMeter();
      });
  };

  const playIntroSequence = () => {
    if (playedBeatRef.current.intro || !soundEnabledRef.current) return;
    playedBeatRef.current.intro = true;
    playClip('intro', () => {
      introTimerRef.current = window.setTimeout(() => {
        if (progressRef.current >= 0.24 || !soundEnabledRef.current) return;
        playClip('maya', () => {
          introTimerRef.current = window.setTimeout(() => {
            if (progressRef.current >= 0.24 || !soundEnabledRef.current) return;
            playClip('rohan', () => {
              introTimerRef.current = window.setTimeout(() => {
                if (progressRef.current >= 0.24 || !soundEnabledRef.current) return;
                playClip('kabir');
              }, 180);
            });
          }, 180);
        });
      }, 200);
    });
  };

  // Preload all 8 voiceover clips once on mount & clean up on unmount
  useEffect(() => {
    const map = {} as Record<ClipKey, HTMLAudioElement>;
    (Object.keys(CLIP_URLS) as ClipKey[]).forEach((key) => {
      const a = new Audio(CLIP_URLS[key]);
      a.preload = 'auto';
      a.volume = 0.92;
      map[key] = a;
    });
    audioRef.current = map;
    return () => {
      stopAllAudio();
      audioRef.current = null;
      if (audioCtxRef.current) {
        audioCtxRef.current.close().catch(() => {});
        audioCtxRef.current = null;
        analyserRef.current = null;
        audioSourcesWiredRef.current = false;
      }
    };
  }, []);

    const cancelAutoPlay = () => {
    autoRunIdRef.current += 1;
    autoPlayingRef.current = false;
    setAutoPlaying(false);
    if (autoScrollRafRef.current !== null) {
      window.cancelAnimationFrame(autoScrollRafRef.current);
      autoScrollRafRef.current = null;
    }
    if (autoStepTimerRef.current !== null) {
      window.clearTimeout(autoStepTimerRef.current);
      autoStepTimerRef.current = null;
    }
  };

  const smoothScrollToProgress = (targetP: number, durationMs: number, runId: number): Promise<boolean> => {
    return new Promise((resolve) => {
      const track = storyTrackRef.current;
      if (!track || autoRunIdRef.current !== runId) {
        resolve(false);
        return;
      }
      const maxScroll = Math.max(0, track.scrollHeight - window.innerHeight);
      const targetY = track.offsetTop + maxScroll * Math.max(0, Math.min(1, targetP));
      const startY = window.scrollY;
      const dist = targetY - startY;
      if (Math.abs(dist) < 2) {
        resolve(autoRunIdRef.current === runId);
        return;
      }
      const t0 = performance.now();
      const step = (now: number) => {
        if (autoRunIdRef.current !== runId) {
          resolve(false);
          return;
        }
        const elapsed = now - t0;
        const t = Math.min(1, elapsed / Math.max(1, durationMs));
        // Weighted cubic ease-in-out for calm cinematic medium speed
        const eased = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
        window.scrollTo({ top: startY + dist * eased, behavior: 'auto' });
        if (t < 1) {
          autoScrollRafRef.current = window.requestAnimationFrame(step);
        } else {
          autoScrollRafRef.current = null;
          resolve(true);
        }
      };
      autoScrollRafRef.current = window.requestAnimationFrame(step);
    });
  };

  const waitMs = (ms: number, runId: number): Promise<boolean> => {
    return new Promise((resolve) => {
      if (autoRunIdRef.current !== runId) {
        resolve(false);
        return;
      }
      autoStepTimerRef.current = window.setTimeout(() => {
        autoStepTimerRef.current = null;
        resolve(autoRunIdRef.current === runId);
      }, ms);
    });
  };

  const playClipAsync = (key: ClipKey, runId: number): Promise<boolean> => {
    return new Promise((resolve) => {
      if (autoRunIdRef.current !== runId || !soundEnabledRef.current || !audioRef.current) {
        resolve(autoRunIdRef.current === runId);
        return;
      }
      const el = audioRef.current[key];
      if (!el) {
        resolve(true);
        return;
      }
      if (audioCtxRef.current && audioCtxRef.current.state === 'suspended') {
        audioCtxRef.current.resume().catch(() => {});
      }
      if (activeClipRef.current && activeClipRef.current !== el) {
        activeClipRef.current.pause();
        activeClipRef.current.currentTime = 0;
        activeClipRef.current.onended = null;
      }
      activeClipRef.current = el;
      el.currentTime = 0;
      const speaker = CLIP_SPEAKER[key];
      let finished = false;
      const done = (ok: boolean) => {
        if (finished) return;
        finished = true;
        if (activeClipRef.current === el) {
          activeClipRef.current = null;
          stopLipMeter();
        }
        el.onended = null;
        resolve(ok);
      };
      el.onended = () => done(autoRunIdRef.current === runId);
      el.play()
        .then(() => {
          if (autoRunIdRef.current !== runId) {
            el.pause();
            done(false);
            return;
          }
          if (speaker) startLipMeter(speaker);
          else stopLipMeter();
        })
        .catch(() => done(autoRunIdRef.current === runId));
    });
  };

  const startAutoStory = async () => {
    cancelAutoPlay();
    stopAllAudio();
    const runId = autoRunIdRef.current;
    autoPlayingRef.current = true;
    setAutoPlaying(true);

    // Ensure voice is enabled on user click so every beat plays in sync
    if (!soundEnabledRef.current) {
      soundEnabledRef.current = true;
      setSoundEnabled(true);
    }
    ensureAudioGraph();
    if (audioCtxRef.current && audioCtxRef.current.state === 'suspended') {
      audioCtxRef.current.resume().catch(() => {});
    }

    // Mark beats so manual scroll listener doesn't double-trigger during choreography
    playedBeatRef.current = { intro: true, sam: true, evidence: true, decision: true, baseline: true, outro: true };

    const fromTop = progressRef.current < 0.22 || progressRef.current >= 0.9;
    if (fromTop) {
      const trackTop = storyTrackRef.current?.offsetTop ?? 0;
      const distToStoryStart = Math.abs(window.scrollY - trackTop);
      if (!(await smoothScrollToProgress(0, distToStoryStart > 24 ? 1050 : progressRef.current > 0.05 ? 900 : 10, runId))) return;
      if (!(await playClipAsync('intro', runId))) return;
      if (!(await waitMs(80, runId))) return;
      if (!(await playClipAsync('maya', runId))) return;
      if (!(await waitMs(80, runId))) return;
      if (!(await playClipAsync('rohan', runId))) return;
      if (!(await waitMs(80, runId))) return;
      if (!(await playClipAsync('kabir', runId))) return;
    }

    // Continuous flow — glide smoothly into each next scene immediately as the line finishes (no dead pauses!)
    // Beat 2: Sam walks in
    if (fromTop || progressRef.current < 0.34) {
      if (!(await smoothScrollToProgress(0.285, 1950, runId))) return;
      if (!(await playClipAsync('sam', runId))) return;
    }

    // Beat 3: Evidence Board rises from Sam's tablet
    if (fromTop || progressRef.current < 0.50) {
      if (!(await smoothScrollToProgress(0.425, 1800, runId))) return;
      if (!(await playClipAsync('sam_evidence', runId))) return;
    }

    // Beat 4: Decision Gate (D-01) — smooth steady glide straight into baseline after line completes
    if (fromTop || progressRef.current < 0.67) {
      if (!(await smoothScrollToProgress(0.60, 1850, runId))) return;
      if (!(await playClipAsync('sam_decision', runId))) return;
    }

    // Beat 5: Baseline v1.0 -> v2.0
    if (fromTop || progressRef.current < 0.81) {
      if (!(await smoothScrollToProgress(0.755, 1750, runId))) return;
      if (!(await playClipAsync('sam_baseline', runId))) return;
    }

    // Beat 6: Straight into final ScopePilot logo reveal & outro voiceover (no celebration pause!)
    if (!(await smoothScrollToProgress(0.96, 1750, runId))) return;
    if (!(await playClipAsync('outro', runId))) return;

    autoPlayingRef.current = false;
    setAutoPlaying(false);
  };

  // Stop auto-scroll gracefully whenever user scrolls manually (wheel / touch)
  useEffect(() => {
    const onManualScroll = () => {
      if (autoPlayingRef.current) cancelAutoPlay();
    };
    window.addEventListener('wheel', onManualScroll, { passive: true });
    window.addEventListener('touchmove', onManualScroll, { passive: true });
    return () => {
      window.removeEventListener('wheel', onManualScroll);
      window.removeEventListener('touchmove', onManualScroll);
      cancelAutoPlay();
    };
  }, []);

  const toggleSound = () => {
    const next = !soundEnabled;
    soundEnabledRef.current = next;
    setSoundEnabled(next);
    if (!next) {
      cancelAutoPlay();
      stopAllAudio();
      return;
    }
    ensureAudioGraph();
    if (audioCtxRef.current && audioCtxRef.current.state === 'suspended') {
      audioCtxRef.current.resume().catch(() => {});
    }
    // Turning voice on starts the smooth synchronized auto-story right from current beat!
    void startAutoStory();
  };

  const toggleAutoPlay = () => {
    if (autoPlayingRef.current) {
      cancelAutoPlay();
      stopAllAudio();
    } else {
      void startAutoStory();
    }
  };

  // Always start fresh on page reload (never keep previous selection locked)
  useEffect(() => {
    setDecisionResolved(false);
    setDecisionOption('on_submit');
    if ('scrollRestoration' in window.history) {
      window.history.scrollRestoration = 'manual';
    }
    window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    return scrollYProgress.on('change', (v) => {
      progressRef.current = v;
      setShowIncomingMsg((prev) => {
        const next = v < 0.16;
        return prev === next ? prev : next;
      });

      // Exact scroll-beat voiceover triggers (skipped while choreographed auto-story is driving!)
      if (soundEnabledRef.current && !autoPlayingRef.current) {
        const b = playedBeatRef.current;
        if (v < 0.14) {
          b.sam = false;
          b.evidence = false;
          b.decision = false;
          b.baseline = false;
          if (!b.intro) playIntroSequence();
        } else if (v >= 0.24 && v < 0.34) {
          b.intro = false; // Allow intro to replay cleanly whenever user returns to top!
          if (!b.sam) {
            if (introTimerRef.current !== null) {
              window.clearTimeout(introTimerRef.current);
              introTimerRef.current = null;
            }
            b.sam = true;
            b.evidence = false;
            playClip('sam');
          }
        } else if (v >= 0.35 && v < 0.50) {
          b.intro = false;
          b.sam = false;
          if (!b.evidence) {
            b.evidence = true;
            b.decision = false;
            playClip('sam_evidence');
          }
        } else if (v >= 0.53 && v < 0.67) {
          b.intro = false;
          b.evidence = false;
          if (!b.decision) {
            b.decision = true;
            b.baseline = false;
            playClip('sam_decision');
          }
        } else if (v >= 0.70 && v < 0.81) {
          b.intro = false;
          b.decision = false;
          if (!b.baseline) {
            b.baseline = true;
            playClip('sam_baseline');
          }
        } else if (v >= 0.84) {
          b.intro = false;
          b.sam = false;
          b.evidence = false;
          b.decision = false;
          b.baseline = false;
          if (!b.outro) {
            b.outro = true;
            playClip('outro');
          }
        }
      }

      if (v >= 0.84) {
        setPhase((prev) => (prev === 'reveal' ? prev : 'reveal'));
        setStoryScene((prev) => (prev === 6 ? prev : 6));
        setStoryStep((prev) => (prev === 3 ? prev : 3));
      } else if (v >= 0.70) {
        setPhase((prev) => (prev === 'intro' ? prev : 'intro'));
        setStoryScene((prev) => (prev === 5 ? prev : 5));
        setStoryStep((prev) => (prev === 3 ? prev : 3));
      } else if (v >= 0.53 && v <= 0.67) {
        setPhase((prev) => (prev === 'gate' ? prev : 'gate'));
        setStoryScene((prev) => (prev === 4 ? prev : 4));
        setStoryStep((prev) => (prev === 3 ? prev : 3));
      } else if (v >= 0.35) {
        setPhase((prev) => (prev === 'intro' ? prev : 'intro'));
        setStoryScene((prev) => (prev === 4 ? prev : 4));
        const nextStep: 1 | 2 | 3 = v >= 0.52 ? 3 : v >= 0.41 ? 2 : 1;
        setStoryStep((prev) => (prev === nextStep ? prev : nextStep));
      } else if (v >= 0.24) {
        setPhase((prev) => (prev === 'intro' ? prev : 'intro'));
        setStoryScene((prev) => (prev === 3 ? prev : 3));
        setStoryStep((prev) => (prev === 1 ? prev : 1));
      } else if (v >= 0.08) {
        setPhase((prev) => (prev === 'intro' ? prev : 'intro'));
        setStoryScene((prev) => (prev === 2 ? prev : 2));
        const nextStep: 1 | 2 | 3 = v >= 0.18 ? 3 : v >= 0.13 ? 2 : 1;
        setStoryStep((prev) => (prev === nextStep ? prev : nextStep));
      } else {
        setPhase((prev) => (prev === 'intro' ? prev : 'intro'));
        setStoryScene((prev) => (prev === 1 ? prev : 1));
        setStoryStep((prev) => (prev === 1 ? prev : 1));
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

  const scrollToStory = () => {
    const track = storyTrackRef.current;
    if (!track) return;
    track.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const handleLogoClick = (e: React.MouseEvent<HTMLAnchorElement>) => {
    e.preventDefault();
    cancelAutoPlay();
    dragYawRef.current = 0;
    playedBeatRef.current = { intro: false, sam: false, evidence: false, decision: false, baseline: false, outro: false };
    stopAllAudio();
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
          <button
            type="button"
            onClick={toggleAutoPlay}
            aria-label={autoPlaying ? 'Pause story auto-scroll' : 'Play story with voice and auto-scroll'}
            className={`inline-flex items-center gap-1.5 h-9 px-3.5 rounded-full border text-xs font-semibold transition-all shadow-sm ${
              autoPlaying
                ? 'bg-navy text-surface border-navy'
                : 'bg-white/80 backdrop-blur border-line text-navy hover:bg-white'
            }`}
          >
            {autoPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            <span className="hidden sm:inline">{autoPlaying ? 'Pause' : 'Play story'}</span>
          </button>
          <button
            type="button"
            onClick={toggleSound}
            aria-label={soundEnabled ? 'Mute voiceovers' : 'Enable voiceovers'}
            className={`inline-flex items-center gap-1.5 h-9 px-3.5 rounded-full border text-xs font-semibold transition-all shadow-sm ${
              soundEnabled
                ? 'bg-teal text-surface border-teal'
                : 'bg-white/80 backdrop-blur border-line text-navy hover:bg-white'
            }`}
          >
            {soundEnabled ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
            <span className="hidden sm:inline">{soundEnabled ? 'Voice on' : 'Voice off'}</span>
          </button>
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

      {/* Friendly editorial 3D hero section leading smoothly into the existing 3D story */}
      <HeroIntroSection onScrollToStory={scrollToStory} />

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
          {/* Giant subtle outlined ScopePilot watermark in background (ZIP studio design in our Oxblood palette!) */}
          <div aria-hidden="true" className="absolute inset-0 flex items-center justify-center pointer-events-none overflow-hidden">
            <span
              className="outline-watermark text-[16vw] font-extrabold tracking-[-0.04em] whitespace-nowrap"
              style={{ fontFamily: '"Plus Jakarta Sans", Inter, sans-serif' }}
            >
              SCOPEPILOT
            </span>
          </div>

          {/* Synchronized side-text narrative explaining every existing scene */}
          <StorySideNarrative scene={storyScene} step={storyStep} />

          {/* Centered full-viewport 3D canvas */}
          <div className="absolute inset-0">
            <Suspense fallback={null}>
              <ScopePilot3DStage
                progressRef={progressRef}
                dragYawRef={dragYawRef}
                decisionResolved={decisionResolved}
                decisionOption={decisionOption}
                speakingRef={speakingRef}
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
              <div className="paper-card crop-frame rounded-2xl px-4 py-2.5">
                <span className="crop-corner-bl" aria-hidden="true" />
                <span className="crop-corner-br" aria-hidden="true" />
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
              <p className="mt-6 inline-flex items-center gap-1.5 text-[11px] font-medium text-ink-muted">
                <ChevronDown className="w-3.5 h-3.5 text-teal animate-bounce" />
                <span>Scroll to meet the studio team</span>
              </p>
            </div>
          </motion.div>
        </div>
      </section>

      {/* After-scene: Exact ZIP chibi cartoon bots explaining each ScopePilot function (Oxblood / Champagne palette) */}
      <Suspense fallback={null}>
        <MascotShowcase />
      </Suspense>
    </div>
  );
}
