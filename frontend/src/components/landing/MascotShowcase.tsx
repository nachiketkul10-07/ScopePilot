import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { ArrowRight, CheckCircle2, FileSearch, GitBranch, ShieldCheck } from 'lucide-react';
import * as THREE from 'three';
import { createChibiCharacter, type MascotId } from './createChibiCharacter';

interface MascotStep {
  id: MascotId;
  num: string;
  name: string;
  role: string;
  title: string;
  description: string;
  badge: string;
  accent: string;
  bgTint: string;
  previewLabel: string;
  previewValue: string;
  icon: typeof FileSearch;
}

const STEPS: MascotStep[] = [
  {
    id: 'mochi',
    num: '01',
    name: 'Mochi',
    role: 'Intake Scout',
    title: 'Capture & Preserve',
    description: 'Locks the client’s raw message verbatim — zero paraphrasing, zero lost details before analysis starts.',
    badge: 'IMMUTABLE SOURCE',
    accent: '#28734E',
    bgTint: '#EAF3EE',
    previewLabel: 'Original message',
    previewValue: '“Keep it simple… before festival season.”',
    icon: ShieldCheck,
  },
  {
    id: 'kumo',
    num: '02',
    name: 'Komo',
    role: 'Evidence Detective',
    title: 'Verify Every Claim',
    description: 'Links confirmed and unclear findings to exact quotes. Missing items always stay transparent with no fake quote.',
    badge: 'ZERO FAKE QUOTES',
    accent: '#B77932',
    bgTint: '#F8EFE4',
    previewLabel: 'Evidence ledger',
    previewValue: 'E-01 Confirmed · E-03 Missing (null)',
    icon: FileSearch,
  },
  {
    id: 'sora',
    num: '03',
    name: 'Sora',
    role: 'Decision Architect',
    title: 'Unblock Safely',
    description: 'Maps open client decisions to real deliverables so Safe-to-Start work ships today while risky items wait.',
    badge: 'DEPENDENCY ENGINE',
    accent: '#526A85',
    bgTint: '#EDF1F5',
    previewLabel: 'D-01 Payment timing',
    previewValue: 'Catalogue: Safe · Payments: On Hold',
    icon: GitBranch,
  },
  {
    id: 'yuzu',
    num: '04',
    name: 'Yuzu',
    role: 'Scope Keeper',
    title: 'Protect Baselines',
    description: 'Stamps v1.0 approved scope and compares every follow-up request side-by-side without overwriting history.',
    badge: 'VERSIONED DIFF',
    accent: '#642B38',
    bgTint: '#F5ECEE',
    previewLabel: 'Baseline comparison',
    previewValue: 'v1.0 intact · +1 Home Delivery (v2.0)',
    icon: CheckCircle2,
  },
];

export function MascotShowcase() {
  const containerRef = useRef<HTMLDivElement>(null);
  const [hoveredId, setHoveredId] = useState<MascotId | null>(null);
  const activeIdRef = useRef<MascotId | null>(null);

  useEffect(() => {
    activeIdRef.current = hoveredId;
  }, [hoveredId]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let width = container.clientWidth || 720;
    let height = container.clientHeight || 290;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(30, width / height, 0.1, 40);
    camera.position.set(0, 1.48, width < 640 ? 9.8 : 7.5);
    camera.lookAt(0, 0.85, 0);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    renderer.setSize(width, height);
    container.appendChild(renderer.domElement);

    scene.add(new THREE.HemisphereLight(0xfcfaf7, 0xe6ddd4, 1.45));
    const key = new THREE.DirectionalLight(0xfffaf2, 1.35);
    key.position.set(3, 6, 5);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0xd9bfa5, 0.6);
    rim.position.set(-4, 3, -3);
    scene.add(rim);

    const ids: MascotId[] = ['mochi', 'kumo', 'sora', 'yuzu'];
    const rigs = ids.map((id, i) => {
      const rig = createChibiCharacter(id);
      rig.root.position.set((i - 1.5) * 2.08, 0, 0);
      rig.root.scale.setScalar(0.92);
      rig.root.userData.mascotId = id;
      scene.add(rig.root);
      return rig;
    });

    // Invisible wide hitboxes so hovering directly over any 3D character feels effortless
    const hitMeshes = ids.map((id, i) => {
      const mesh = new THREE.Mesh(
        new THREE.BoxGeometry(1.65, 2.35, 1.2),
        new THREE.MeshBasicMaterial({ visible: false }),
      );
      mesh.position.set((i - 1.5) * 2.08, 1.05, 0.1);
      mesh.userData.mascotId = id;
      scene.add(mesh);
      return mesh;
    });

    const raycaster = new THREE.Raycaster();
    const pointerNdc = new THREE.Vector2();
    let pointerX = 0;

    const onMove = (e: PointerEvent) => {
      const r = renderer.domElement.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) return;
      const nx = ((e.clientX - r.left) / r.width) * 2 - 1;
      const ny = -((e.clientY - r.top) / r.height) * 2 + 1;
      pointerX = Math.max(-1, Math.min(1, nx));
      pointerNdc.set(nx, ny);

      if (nx >= -1 && nx <= 1 && ny >= -1 && ny <= 1) {
        raycaster.setFromCamera(pointerNdc, camera);
        const hits = raycaster.intersectObjects(hitMeshes, false);
        const nextId = hits.length > 0 ? (hits[0].object.userData.mascotId as MascotId) : null;
        if (nextId !== activeIdRef.current) {
          activeIdRef.current = nextId;
          setHoveredId(nextId);
        }
      }
    };

    const onLeave = () => {
      activeIdRef.current = null;
      setHoveredId(null);
    };

    renderer.domElement.addEventListener('pointermove', onMove, { passive: true });
    renderer.domElement.addEventListener('pointerleave', onLeave);

    const onResize = () => {
      if (!container) return;
      width = container.clientWidth || 720;
      height = container.clientHeight || 290;
      camera.aspect = width / height;
      camera.position.z = width < 640 ? 9.8 : 7.5;
      camera.updateProjectionMatrix();
      renderer.setSize(width, height);
    };
    window.addEventListener('resize', onResize);

    let rafId = 0;
    let simTime = 0;
    let last = performance.now();

    const animate = (now: number) => {
      rafId = requestAnimationFrame(animate);
      const dt = Math.min((now - last) / 1000, 0.05);
      last = now;
      simTime += dt;

      const cur = activeIdRef.current;
      rigs.forEach((rig) => {
        const isActive = rig.id === cur;
        const targetZ = isActive ? 0.65 : cur ? -0.22 : 0;
        const targetScale = isActive ? 1.07 : cur ? 0.87 : 0.93;
        rig.root.position.z = THREE.MathUtils.damp(rig.root.position.z, targetZ, 5.5, dt);
        const s = THREE.MathUtils.damp(rig.root.scale.x, targetScale, 5.5, dt);
        rig.root.scale.setScalar(s);
        rig.update(simTime, {
          lookX: pointerX,
          active: isActive,
          wave: isActive,
        });
      });

      renderer.render(scene, camera);
    };
    rafId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(rafId);
      renderer.domElement.removeEventListener('pointermove', onMove);
      renderer.domElement.removeEventListener('pointerleave', onLeave);
      window.removeEventListener('resize', onResize);
      rigs.forEach((r) => r.dispose());
      hitMeshes.forEach((m) => {
        m.geometry.dispose();
        (m.material as THREE.Material).dispose();
      });
      renderer.dispose();
      if (renderer.domElement.parentElement === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  const activeStep = hoveredId ? STEPS.find((s) => s.id === hoveredId) ?? null : null;

  return (
    <section className="relative studio-grid-bg border-t border-line py-20 sm:py-24 px-5 sm:px-8">
      <div className="max-w-6xl mx-auto">
        <div className="text-center max-w-2xl mx-auto mb-8">
          <p className="inline-flex items-center gap-2.5 text-[11px] font-semibold uppercase tracking-[0.26em] text-teal mb-3">
            <span className="h-px w-6 bg-champagne" aria-hidden="true" />
            <span>Meet The Studio Team</span>
            <span className="h-px w-6 bg-champagne" aria-hidden="true" />
          </p>
          <h2 className="text-2xl sm:text-4xl font-bold tracking-tight text-navy">
            Mochi, Komo, Sora &amp; Yuzu.
          </h2>
          <p className="mt-3 text-sm sm:text-base text-ink-muted">
            Hover over any character to reveal the exact ScopePilot feature they own.
          </p>
        </div>

        {/* Live Interactive 3D Chibi Lineup Stage with Direct Character Hover */}
        <div className="paper-card crop-frame rounded-3xl overflow-hidden relative">
          <span className="crop-corner-bl" aria-hidden="true" />
          <span className="crop-corner-br" aria-hidden="true" />
          <div
            ref={containerRef}
            className="h-[260px] sm:h-[310px] w-full"
            aria-label="Interactive lineup of Mochi, Komo, Sora, and Yuzu — hover each character to reveal their feature"
          />

          {/* Compact interactive name labels right under each bot */}
          <div className="grid grid-cols-4 border-t border-line bg-surface/85 backdrop-blur">
            {STEPS.map((step) => {
              const isActive = hoveredId === step.id;
              return (
                <button
                  key={step.id}
                  type="button"
                  onMouseEnter={() => setHoveredId(step.id)}
                  onMouseLeave={() => setHoveredId(null)}
                  onFocus={() => setHoveredId(step.id)}
                  onBlur={() => setHoveredId(null)}
                  onClick={() => setHoveredId((prev) => (prev === step.id ? null : step.id))}
                  className={`py-3 px-2 text-center transition-all border-r last:border-r-0 border-line ${
                    isActive ? 'bg-cream' : 'hover:bg-cream/55'
                  }`}
                >
                  <p className="text-xs sm:text-sm font-bold text-navy">{step.name}</p>
                  <p className="text-[10px] font-medium truncate" style={{ color: step.accent }}>
                    {step.role}
                  </p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Smooth Hover-Revealed Feature Spotlight Card */}
        <div className="mt-6 min-h-[124px] flex items-center justify-center">
          <AnimatePresence mode="wait">
            {activeStep ? (
              <motion.div
                key={activeStep.id}
                initial={{ opacity: 0, y: 12, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -8, scale: 0.98 }}
                transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
                className="w-full paper-card rounded-2xl p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-5"
              >
                <div className="flex items-start gap-4 max-w-2xl">
                  <span
                    className="inline-flex items-center justify-center w-11 h-11 rounded-2xl shrink-0"
                    style={{ backgroundColor: activeStep.bgTint, color: activeStep.accent }}
                  >
                    <activeStep.icon className="w-5 h-5" />
                  </span>
                  <div>
                    <div className="flex flex-wrap items-center gap-2 mb-1">
                      <span className="text-[11px] font-mono font-bold text-muted">{activeStep.num}</span>
                      <span
                        className="text-[10px] font-mono font-semibold uppercase tracking-wider px-2 py-0.5 rounded-full"
                        style={{ backgroundColor: activeStep.bgTint, color: activeStep.accent }}
                      >
                        {activeStep.name} · {activeStep.badge}
                      </span>
                    </div>
                    <h3 className="text-lg sm:text-xl font-bold text-navy">{activeStep.title}</h3>
                    <p className="mt-1 text-xs sm:text-sm text-ink-muted leading-relaxed">{activeStep.description}</p>
                  </div>
                </div>

                <div
                  className="rounded-xl px-4 py-3 border shrink-0 sm:min-w-[240px]"
                  style={{ backgroundColor: activeStep.bgTint, borderColor: `${activeStep.accent}35` }}
                >
                  <p className="text-[9px] font-mono font-semibold uppercase tracking-wider" style={{ color: activeStep.accent }}>
                    {activeStep.previewLabel}
                  </p>
                  <p className="text-xs font-semibold text-navy mt-1">{activeStep.previewValue}</p>
                </div>
              </motion.div>
            ) : (
              <motion.p
                key="hint"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="text-xs sm:text-sm font-serif italic text-ink-muted text-center"
              >
                Hover directly over Mochi, Komo, Sora, or Yuzu above to see what they do.
              </motion.p>
            )}
          </AnimatePresence>
        </div>

        {/* Clean closing CTA row */}
        <div className="mt-10 flex flex-wrap items-center justify-center gap-3">
          <Link
            to="/app/overview"
            className="btn-primary-gradient inline-flex items-center gap-2 h-12 px-7 rounded-full text-surface text-sm font-semibold shadow-elevated hover:-translate-y-0.5 transition-transform"
          >
            <span>Open Live Workspace</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
          <Link
            to="/app/new"
            className="inline-flex items-center gap-2 h-12 px-6 rounded-full bg-surface border border-line text-navy text-sm font-semibold hover:bg-cream transition-colors shadow-sm"
          >
            <span>Analyse a Client Request</span>
          </Link>
        </div>
      </div>
    </section>
  );
}
