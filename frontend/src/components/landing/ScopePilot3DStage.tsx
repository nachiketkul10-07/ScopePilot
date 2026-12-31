import { Component, type MutableRefObject, type ReactNode, useEffect, useMemo, useRef } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';

export interface Scope3DProps {
  /** Mutable scroll progress ref (0 -> 1) so scrolling triggers ZERO React re-renders! */
  progressRef: MutableRefObject<number>;
  /** Drag-to-rotate yaw offset ref */
  dragYawRef: MutableRefObject<number>;
  /** Interactive Decision D-01 state */
  decisionResolved: boolean;
  decisionOption: 'on_submit' | 'after_approval';
}

class CanvasErrorBoundary extends Component<
  { fallback: ReactNode; children: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    return this.state.hasError ? this.props.fallback : this.props.children;
  }
}

function clamp01(v: number) {
  return Math.max(0, Math.min(1, v));
}

function smoothstep(e0: number, e1: number, x: number) {
  const t = clamp01((x - e0) / (e1 - e0));
  return t * t * (3 - 2 * t);
}

function lerp(a: number, b: number, t: number) {
  return a + (b - a) * t;
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

function makeSoftShadowTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext('2d')!;
  const g = ctx.createRadialGradient(64, 64, 8, 64, 64, 64);
  g.addColorStop(0, 'rgba(41, 35, 38, 0.22)');
  g.addColorStop(0.6, 'rgba(41, 35, 38, 0.06)');
  g.addColorStop(1, 'rgba(41, 35, 38, 0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(canvas);
}

function makeWoodTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 128;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = '#D8BE9F';
  ctx.fillRect(0, 0, 256, 128);
  for (let i = 0; i < 24; i++) {
    ctx.strokeStyle = i % 2 === 0 ? 'rgba(130,92,58,0.12)' : 'rgba(255,244,232,0.16)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, (i / 24) * 128);
    ctx.lineTo(256, (i / 24) * 128 + (i % 3) - 1);
    ctx.stroke();
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/** Super crisp, short, high-contrast thought/speech bubble */
function makeShortBubble(text: string, accent: string, isThought: boolean): THREE.CanvasTexture {
  const w = 440;
  const h = 132;
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d')!;
  ctx.clearRect(0, 0, w, h);

  ctx.save();
  ctx.shadowColor = 'rgba(41, 35, 38, 0.18)';
  ctx.shadowBlur = 14;
  ctx.shadowOffsetY = 5;
  ctx.fillStyle = '#FFFFFF';
  roundRect(ctx, 18, 12, w - 36, 76, isThought ? 38 : 22);
  ctx.fill();
  ctx.restore();

  ctx.lineWidth = 4;
  ctx.strokeStyle = accent;
  roundRect(ctx, 18, 12, w - 36, 76, isThought ? 38 : 22);
  ctx.stroke();

  if (isThought) {
    ctx.fillStyle = '#FFFFFF';
    ctx.strokeStyle = accent;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(w / 2 - 4, 102, 8.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(w / 2 - 14, 120, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  } else {
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath();
    ctx.moveTo(w / 2 - 14, 86);
    ctx.lineTo(w / 2, 114);
    ctx.lineTo(w / 2 + 14, 86);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = accent;
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(w / 2 - 13, 88);
    ctx.lineTo(w / 2, 114);
    ctx.lineTo(w / 2 + 13, 88);
    ctx.stroke();
  }

  ctx.fillStyle = '#292326';
  ctx.font = '700 30px Inter, system-ui, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, w / 2, 51);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeCardTex(opts: {
  bg?: string;
  border: string;
  badge: string;
  badgeBg: string;
  badgeColor: string;
  title: string;
  sub: string;
}): THREE.CanvasTexture {
  const w = 480;
  const h = 190;
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = opts.bg ?? '#FFFFFF';
  roundRect(ctx, 8, 8, w - 16, h - 16, 22);
  ctx.fill();
  ctx.lineWidth = 5;
  ctx.strokeStyle = opts.border;
  roundRect(ctx, 8, 8, w - 16, h - 16, 22);
  ctx.stroke();

  ctx.font = '700 18px Inter, system-ui, sans-serif';
  const bw = ctx.measureText(opts.badge).width + 26;
  ctx.fillStyle = opts.badgeBg;
  roundRect(ctx, 26, 26, bw, 32, 10);
  ctx.fill();
  ctx.fillStyle = opts.badgeColor;
  ctx.fillText(opts.badge, 39, 48);

  ctx.fillStyle = opts.bg === '#292326' ? '#FCFAF7' : '#292326';
  ctx.font = '700 30px Inter, system-ui, sans-serif';
  ctx.fillText(opts.title, 26, 106);

  ctx.fillStyle = opts.bg === '#292326' ? '#D9BFA5' : '#8E8180';
  ctx.font = '500 22px Inter, system-ui, sans-serif';
  ctx.fillText(opts.sub, 26, 146);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/** Lightweight, expressive, larger 3D human figure (zero lag, zero robots!) */
function HumanFigure({
  jacket,
  inner = '#FFFFFF',
  pants,
  skin,
  hair,
  style,
  glasses = false,
  isGuide = false,
  position,
  rotationY = 0,
  moodRef,
  walkRef,
  bubbleTex,
  bubbleRef,
  bubbleOffset = [0, 2.52, 0.22],
  bubbleScale = [1.65, 0.5, 1],
  phase = 0,
}: {
  jacket: string;
  inner?: string;
  pants: string;
  skin: string;
  hair: string;
  style: 'bob' | 'short' | 'swept' | 'guide';
  glasses?: boolean;
  isGuide?: boolean;
  position: [number, number, number];
  rotationY?: number;
  moodRef: MutableRefObject<'confused' | 'listening' | 'confident'>;
  walkRef?: MutableRefObject<number>;
  bubbleTex?: THREE.CanvasTexture;
  bubbleRef?: MutableRefObject<THREE.Mesh | null>;
  bubbleOffset?: [number, number, number];
  bubbleScale?: [number, number, number];
  phase?: number;
}) {
  const rootRef = useRef<THREE.Group>(null);
  const headRef = useRef<THREE.Group>(null);
  const armRRef = useRef<THREE.Group>(null);
  const armLRef = useRef<THREE.Group>(null);
  const legLRef = useRef<THREE.Group>(null);
  const legRRef = useRef<THREE.Group>(null);
  const browLRef = useRef<THREE.Mesh>(null);
  const browRRef = useRef<THREE.Mesh>(null);
  const mouthRef = useRef<THREE.Mesh>(null);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    const mood = moodRef.current;
    const walk = walkRef?.current ?? 0;

    if (rootRef.current) {
      rootRef.current.position.y = position[1] + Math.sin(t * 2.1 + phase) * 0.02 + Math.abs(Math.sin(walk)) * 0.04;
    }
    if (headRef.current) {
      headRef.current.rotation.y =
        mood === 'confused' ? Math.sin(t * 1.5 + phase) * 0.16 : Math.sin(t * 1.0 + phase) * 0.07;
      headRef.current.rotation.x = mood === 'confused' ? 0.06 : 0;
    }
    if (browLRef.current && browRRef.current) {
      browLRef.current.rotation.z = mood === 'confused' ? -0.25 : mood === 'confident' ? 0.09 : 0;
      browRRef.current.rotation.z = mood === 'confused' ? 0.25 : mood === 'confident' ? -0.09 : 0;
    }
    if (mouthRef.current) {
      mouthRef.current.rotation.z = mood === 'confident' ? 0 : Math.PI;
      mouthRef.current.position.y = mood === 'confident' ? -0.07 : -0.088;
    }
    if (armRRef.current && armLRef.current) {
      if (isGuide) {
        armLRef.current.rotation.x = -0.5;
        armRRef.current.rotation.x = walk > 0.05 ? -Math.sin(walk) * 0.25 : -0.85 + Math.sin(t * 2.2) * 0.1;
      } else if (mood === 'confused') {
        armRRef.current.rotation.x = -1.15 + Math.sin(t * 2.4 + phase) * 0.1;
        armLRef.current.rotation.x = -0.35;
      } else if (mood === 'confident') {
        armRRef.current.rotation.x = -0.65 + Math.sin(t * 1.8 + phase) * 0.08;
        armLRef.current.rotation.x = -0.15;
      } else {
        armRRef.current.rotation.x = -0.28;
        armLRef.current.rotation.x = -0.18;
      }
    }
    if (legLRef.current && legRRef.current) {
      legLRef.current.rotation.x = Math.sin(walk) * 0.36;
      legRRef.current.rotation.x = -Math.sin(walk) * 0.36;
    }
  });

  return (
    <group ref={rootRef} position={position} rotation={[0, rotationY, 0]} scale={[1.18, 1.18, 1.18]}>
      {/* Legs + crisp sneakers */}
      <group ref={legLRef} position={[-0.11, 0.78, 0]}>
        <mesh position={[0, -0.34, 0]}>
          <cylinderGeometry args={[0.08, 0.064, 0.68, 10]} />
          <meshStandardMaterial color={pants} roughness={0.7} />
        </mesh>
        <mesh position={[0, -0.71, 0.055]}>
          <boxGeometry args={[0.14, 0.085, 0.24]} />
          <meshStandardMaterial color="#FFFFFF" roughness={0.45} />
        </mesh>
      </group>
      <group ref={legRRef} position={[0.11, 0.78, 0]}>
        <mesh position={[0, -0.34, 0]}>
          <cylinderGeometry args={[0.08, 0.064, 0.68, 10]} />
          <meshStandardMaterial color={pants} roughness={0.7} />
        </mesh>
        <mesh position={[0, -0.71, 0.055]}>
          <boxGeometry args={[0.14, 0.085, 0.24]} />
          <meshStandardMaterial color="#FFFFFF" roughness={0.45} />
        </mesh>
      </group>

      {/* Torso + clean inner shirt */}
      <mesh position={[0, 1.18, 0]}>
        <cylinderGeometry args={[0.25, 0.2, 0.58, 14]} />
        <meshStandardMaterial color={jacket} roughness={0.55} />
      </mesh>
      <mesh position={[0, 1.19, 0.19]}>
        <boxGeometry args={[0.15, 0.52, 0.06]} />
        <meshStandardMaterial color={inner} roughness={0.6} />
      </mesh>
      <mesh position={[0, 1.44, 0]} scale={[1.14, 0.45, 0.72]}>
        <sphereGeometry args={[0.23, 14, 10]} />
        <meshStandardMaterial color={jacket} roughness={0.55} />
      </mesh>

      {/* Arms */}
      <group ref={armLRef} position={[-0.28, 1.42, 0]}>
        <mesh position={[0, -0.24, 0]}>
          <cylinderGeometry args={[0.064, 0.052, 0.48, 10]} />
          <meshStandardMaterial color={jacket} roughness={0.55} />
        </mesh>
        <mesh position={[0, -0.5, 0]}>
          <sphereGeometry args={[0.056, 10, 10]} />
          <meshStandardMaterial color={skin} roughness={0.5} />
        </mesh>
        {isGuide && (
          <group position={[0.04, -0.44, 0.22]} rotation={[-0.5, 0.15, 0]}>
            <mesh>
              <boxGeometry args={[0.3, 0.2, 0.025]} />
              <meshStandardMaterial color="#292326" roughness={0.35} />
            </mesh>
            <mesh position={[0, 0, 0.015]}>
              <planeGeometry args={[0.26, 0.16]} />
              <meshStandardMaterial color="#642B38" emissive="#642B38" emissiveIntensity={0.6} />
            </mesh>
          </group>
        )}
      </group>
      <group ref={armRRef} position={[0.28, 1.42, 0]}>
        <mesh position={[0, -0.24, 0]}>
          <cylinderGeometry args={[0.064, 0.052, 0.48, 10]} />
          <meshStandardMaterial color={jacket} roughness={0.55} />
        </mesh>
        <mesh position={[0, -0.5, 0]}>
          <sphereGeometry args={[0.056, 10, 10]} />
          <meshStandardMaterial color={skin} roughness={0.5} />
        </mesh>
      </group>

      {/* Neck & Head */}
      <mesh position={[0, 1.54, 0]}>
        <cylinderGeometry args={[0.062, 0.072, 0.15, 10]} />
        <meshStandardMaterial color={skin} roughness={0.5} />
      </mesh>
      <group ref={headRef} position={[0, 1.77, 0]}>
        <mesh scale={[0.94, 1.03, 0.96]}>
          <sphereGeometry args={[0.21, 16, 14]} />
          <meshStandardMaterial color={skin} roughness={0.48} />
        </mesh>
        {/* Hairstyles */}
        <mesh position={[0, 0.075, -0.02]}>
          <sphereGeometry args={[0.22, 16, 12, 0, Math.PI * 2, 0, style === 'bob' ? Math.PI * 0.58 : Math.PI * 0.5]} />
          <meshStandardMaterial color={hair} roughness={0.68} />
        </mesh>
        {style === 'bob' && (
          <>
            <mesh position={[-0.17, -0.06, -0.03]}>
              <capsuleGeometry args={[0.055, 0.18, 4, 8]} />
              <meshStandardMaterial color={hair} roughness={0.68} />
            </mesh>
            <mesh position={[0.17, -0.06, -0.03]}>
              <capsuleGeometry args={[0.055, 0.18, 4, 8]} />
              <meshStandardMaterial color={hair} roughness={0.68} />
            </mesh>
          </>
        )}
        {/* Eyes */}
        {[-0.068, 0.068].map((ex) => (
          <mesh key={ex} position={[ex, 0.015, 0.19]}>
            <sphereGeometry args={[0.022, 8, 8]} />
            <meshStandardMaterial color="#292326" />
          </mesh>
        ))}
        {/* Eyebrows */}
        <mesh ref={browLRef} position={[-0.068, 0.068, 0.19]}>
          <boxGeometry args={[0.052, 0.012, 0.012]} />
          <meshStandardMaterial color={hair} />
        </mesh>
        <mesh ref={browRRef} position={[0.068, 0.068, 0.19]}>
          <boxGeometry args={[0.052, 0.012, 0.012]} />
          <meshStandardMaterial color={hair} />
        </mesh>
        {/* Glasses */}
        {glasses && (
          <group position={[0, 0.015, 0.205]}>
            <mesh position={[-0.068, 0, 0]}>
              <torusGeometry args={[0.045, 0.007, 6, 16]} />
              <meshStandardMaterial color="#292326" metalness={0.5} />
            </mesh>
            <mesh position={[0.068, 0, 0]}>
              <torusGeometry args={[0.045, 0.007, 6, 16]} />
              <meshStandardMaterial color="#292326" metalness={0.5} />
            </mesh>
          </group>
        )}
        {/* Mouth */}
        <mesh ref={mouthRef} position={[0, -0.075, 0.188]}>
          <torusGeometry args={[0.036, 0.0085, 6, 12, Math.PI]} />
          <meshStandardMaterial color="#8A5240" />
        </mesh>
      </group>

      {/* Short, crystal-clear thought/speech bubble above head (staggered so zero overlap!) */}
      {bubbleTex && bubbleRef && (
        <mesh
          ref={(el) => {
            bubbleRef.current = el;
          }}
          position={bubbleOffset}
          scale={bubbleScale}
          visible={false}
        >
          <planeGeometry args={[1, 1]} />
          <meshBasicMaterial map={bubbleTex} transparent depthTest={false} />
        </mesh>
      )}
    </group>
  );
}

function ResponsiveCamera() {
  const { camera, size } = useThree();
  useEffect(() => {
    const targetZ = size.width < 640 ? 10.6 : size.width < 1024 ? 8.8 : 7.6;
    const targetY = size.width < 640 ? 1.65 : 1.52;
    camera.position.set(0.1, targetY, targetZ);
    camera.updateProjectionMatrix();
  }, [camera, size.width]);
  return null;
}

function FastStudioWorld({ progressRef, dragYawRef, decisionResolved, decisionOption }: Scope3DProps) {
  const worldRef = useRef<THREE.Group>(null);
  const guideGroupRef = useRef<THREE.Group>(null);
  const boardRef = useRef<THREE.Group>(null);
  const gateRef = useRef<THREE.Group>(null);
  const safeRef = useRef<THREE.Group>(null);
  const holdRef = useRef<THREE.Group>(null);
  const v1Ref = useRef<THREE.Group>(null);
  const v2Ref = useRef<THREE.Group>(null);

  const moodRef = useRef<'confused' | 'listening' | 'confident'>('confused');
  const guideMoodRef = useRef<'confused' | 'listening' | 'confident'>('confident');
  const walkRef = useRef(0);

  const bMayaRef = useRef<THREE.Mesh | null>(null);
  const bRohanRef = useRef<THREE.Mesh | null>(null);
  const bKabirRef = useRef<THREE.Mesh | null>(null);
  const bSamRef = useRef<THREE.Mesh | null>(null);

  const shadowTex = useMemo(() => makeSoftShadowTexture(), []);
  const woodTex = useMemo(() => makeWoodTexture(), []);

  const bubbles = useMemo(
    () => ({
      maya: makeShortBubble('“Simple”? What’s that?', '#B77932', true),
      rohan: makeShortBubble('Pay now or later?', '#A13D47', true),
      kabir: makeShortBubble('No delivery date…', '#B77932', true),
      sam: makeShortBubble('Relax. Drop it here.', '#642B38', false),
    }),
    [],
  );

  const cards = useMemo(
    () => ({
      e1: makeCardTex({ bg: '#EAF3EE', border: '#28734E', badge: 'CONFIRMED', badgeBg: '#D4E9DC', badgeColor: '#1F5C3E', title: 'Cake Ordering', sub: '“order cakes”' }),
      e2: makeCardTex({ bg: '#F8EFE4', border: '#B77932', badge: 'UNCLEAR', badgeBg: '#EEDBC2', badgeColor: '#8F5D22', title: '“Keep it simple”', sub: 'Needs clear scope' }),
      e3: makeCardTex({ bg: '#F7EAEC', border: '#A13D47', badge: 'MISSING', badgeBg: '#EAD0D3', badgeColor: '#7F2C35', title: 'Delivery Rules', sub: 'No fake quote' }),
      safe: makeCardTex({ bg: '#EAF3EE', border: '#28734E', badge: 'SAFE TO START', badgeBg: '#D4E9DC', badgeColor: '#1F5C3E', title: 'Catalogue & Pages', sub: 'Build today' }),
      hold: makeCardTex({
        bg: decisionResolved ? '#F6F0E8' : '#F7EAEC',
        border: decisionResolved ? '#642B38' : '#A13D47',
        badge: decisionResolved ? 'UNLOCKED' : 'ON HOLD',
        badgeBg: decisionResolved ? '#E8D7C5' : '#EAD0D3',
        badgeColor: decisionResolved ? '#642B38' : '#7F2C35',
        title: 'Payments & Flow',
        sub: decisionResolved
          ? decisionOption === 'on_submit'
            ? 'Pay on submit'
            : 'Pay after approval'
          : 'Blocked on D-01',
      }),
      v1: makeCardTex({ bg: '#292326', border: '#40383A', badge: 'BASELINE v1.0', badgeBg: '#642B38', badgeColor: '#FCFAF7', title: 'Approved Scope', sub: 'Immutable snapshot' }),
      v2: makeCardTex({ bg: '#FCFAF7', border: '#642B38', badge: '+ ADDED v2.0', badgeBg: '#D4E9DC', badgeColor: '#1F5C3E', title: 'Home Delivery', sub: 'v1.0 stays intact' }),
    }),
    [decisionResolved, decisionOption],
  );

  useEffect(() => {
    return () => {
      shadowTex.dispose();
      woodTex.dispose();
      Object.values(bubbles).forEach((t) => t.dispose());
      Object.values(cards).forEach((t) => t.dispose());
    };
  }, [shadowTex, woodTex, bubbles, cards]);

  const setBubbleVis = (mesh: THREE.Mesh | null, opacity: number) => {
    if (!mesh) return;
    mesh.visible = opacity > 0.03;
    const mat = mesh.material as THREE.MeshBasicMaterial;
    mat.opacity = opacity;
  };

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.05);
    const p = clamp01(progressRef.current);

    const guideEnter = smoothstep(0.16, 0.34, p);
    const evidencePhase = smoothstep(0.36, 0.56, p);
    const gatePhase = smoothstep(0.56, 0.78, p);
    const v1Phase = smoothstep(0.76, 0.88, p);
    const v2Phase = smoothstep(0.83, 0.92, p);
    const reveal = smoothstep(0.9, 1.0, p);

    moodRef.current = p < 0.24 ? 'confused' : p < 0.74 ? 'listening' : 'confident';
    guideMoodRef.current = 'confident';
    walkRef.current = guideEnter > 0.02 && guideEnter < 0.96 ? guideEnter * Math.PI * 6 : 0;

    // Gentle weighted camera orbit + silky damped 360° drag rotation
    if (worldRef.current) {
      const targetY = lerp(-0.08, 0.08, p) + dragYawRef.current + state.pointer.x * 0.07;
      const targetZ = lerp(0.25, -1.65, reveal);
      const targetPosY = lerp(-1.22, -1.55, reveal);
      worldRef.current.rotation.y = THREE.MathUtils.damp(worldRef.current.rotation.y, targetY, 2.8, dt);
      worldRef.current.position.z = THREE.MathUtils.damp(worldRef.current.position.z, targetZ, 3.2, dt);
      worldRef.current.position.y = THREE.MathUtils.damp(worldRef.current.position.y, targetPosY, 3.2, dt);
    }

    // Sam stays completely hidden until he walks in (never visible early during 360° drag!)
    if (guideGroupRef.current) {
      guideGroupRef.current.visible = guideEnter > 0.02;
      guideGroupRef.current.position.x = THREE.MathUtils.damp(guideGroupRef.current.position.x, lerp(5.4, 2.38, guideEnter), 5, dt);
      guideGroupRef.current.rotation.y = THREE.MathUtils.damp(guideGroupRef.current.rotation.y, lerp(-0.9, -0.4, guideEnter), 5, dt);
    }

    // Crisp short bubbles — one clean beat at a time
    const b1 = smoothstep(0.0, 0.05, p) * (1 - smoothstep(0.18, 0.24, p));
    setBubbleVis(bMayaRef.current, b1);
    setBubbleVis(bRohanRef.current, b1);
    setBubbleVis(bKabirRef.current, b1);
    setBubbleVis(bSamRef.current, smoothstep(0.24, 0.3, p) * (1 - smoothstep(0.42, 0.48, p)));

    // Evidence board above team
    if (boardRef.current) {
      const bv = evidencePhase * (1 - smoothstep(0.55, 0.62, p)) * (1 - reveal);
      boardRef.current.visible = bv > 0.02;
      boardRef.current.scale.setScalar(Math.max(0.01, bv));
    }

    // Decision Gate above team
    if (gateRef.current) {
      const gv = gatePhase * (1 - smoothstep(0.75, 0.82, p)) * (1 - reveal);
      gateRef.current.visible = gv > 0.02;
      gateRef.current.scale.setScalar(Math.max(0.01, gv));
      gateRef.current.rotation.z += dt * (decisionResolved ? 0.6 : 0.2);
    }
    if (safeRef.current) {
      const gv = gatePhase * (1 - smoothstep(0.75, 0.82, p)) * (1 - reveal);
      safeRef.current.visible = gv > 0.02;
      safeRef.current.scale.setScalar(Math.max(0.01, gv));
    }
    if (holdRef.current) {
      const gv = gatePhase * (1 - smoothstep(0.75, 0.82, p)) * (1 - reveal);
      holdRef.current.visible = gv > 0.02;
      holdRef.current.scale.setScalar(Math.max(0.01, gv));
      holdRef.current.position.x = THREE.MathUtils.damp(holdRef.current.position.x, decisionResolved ? -1.45 : 1.45, 5, dt);
      holdRef.current.position.y = THREE.MathUtils.damp(holdRef.current.position.y, decisionResolved ? 2.55 : 3.35, 5, dt);
    }

    // Baseline v1 -> v2
    if (v1Ref.current) {
      const v = v1Phase * (1 - reveal * 0.9);
      v1Ref.current.visible = v > 0.02;
      v1Ref.current.scale.setScalar(Math.max(0.01, v));
      v1Ref.current.position.x = THREE.MathUtils.damp(v1Ref.current.position.x, lerp(0, -0.75, v2Phase), 4.5, dt);
    }
    if (v2Ref.current) {
      const v = v2Phase * (1 - reveal * 0.9);
      v2Ref.current.visible = v > 0.02;
      v2Ref.current.scale.setScalar(Math.max(0.01, v));
      v2Ref.current.position.x = THREE.MathUtils.damp(v2Ref.current.position.x, lerp(1.5, 0.78, v2Phase), 4.5, dt);
    }
  });

  return (
    <>
      <ambientLight intensity={1.18} />
      <directionalLight position={[5, 8, 6]} intensity={1.35} color="#FFFFFF" />
      <directionalLight position={[-5, 3, -2]} intensity={0.5} color="#D9BFA5" />

      <group ref={worldRef} position={[0, -1.22, 0.25]}>
        {/* Soft lightweight shadow + subtle orbital teal ring */}
        <mesh position={[0.15, 0.01, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[11, 7]} />
          <meshBasicMaterial map={shadowTex} transparent depthWrite={false} />
        </mesh>
        <mesh position={[0.15, 0.015, 0.05]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[3.3, 3.36, 64]} />
          <meshBasicMaterial color="#642B38" transparent opacity={0.35} side={THREE.DoubleSide} />
        </mesh>

        {/* Studio desk */}
        <group position={[-0.25, 0, 0.72]}>
          <mesh position={[0, 0.96, 0]}>
            <boxGeometry args={[4.5, 0.11, 1.28]} />
            <meshStandardMaterial map={woodTex} roughness={0.55} />
          </mesh>
          {[-2.0, 2.0].map((lx) =>
            [-0.45, 0.45].map((lz) => (
              <mesh key={`${lx}-${lz}`} position={[lx, 0.47, lz]}>
                <cylinderGeometry args={[0.042, 0.042, 0.94, 8]} />
                <meshStandardMaterial color="#292326" metalness={0.4} roughness={0.4} />
              </mesh>
            )),
          )}
          {[-1.2, 0.48].map((mx) => (
            <group key={mx} position={[mx, 1.02, 0.02]}>
              <mesh position={[0, 0.02, 0.1]}>
                <boxGeometry args={[0.64, 0.025, 0.4]} />
                <meshStandardMaterial color="#475569" roughness={0.35} />
              </mesh>
              <mesh position={[0, 0.19, -0.09]} rotation={[-0.25, 0, 0]}>
                <boxGeometry args={[0.64, 0.39, 0.024]} />
                <meshStandardMaterial color="#1E293B" roughness={0.35} />
              </mesh>
            </group>
          ))}
          <mesh position={[1.5, 1.1, 0.16]}>
            <cylinderGeometry args={[0.065, 0.055, 0.16, 12]} />
            <meshStandardMaterial color="#642B38" roughness={0.35} />
          </mesh>
        </group>

        {/* 3 BIGGER, CLEARER FREELANCERS — staggered thought bubbles with zero overlap! */}
        <HumanFigure style="bob" jacket="#3A3034" pants="#292326" skin="#F0C4A8" hair="#2A211C" position={[-2.05, 0, -0.22]} rotationY={0.28} moodRef={moodRef} bubbleTex={bubbles.maya} bubbleRef={bMayaRef} bubbleOffset={[-0.36, 2.48, 0.24]} bubbleScale={[1.56, 0.47, 1]} phase={0} />
        <HumanFigure style="short" jacket="#40383A" inner="#EEE6DC" pants="#292326" skin="#D59D77" hair="#1C1917" glasses position={[-0.3, 0, -0.4]} rotationY={0.04} moodRef={moodRef} bubbleTex={bubbles.rohan} bubbleRef={bRohanRef} bubbleOffset={[0, 3.06, 0.36]} bubbleScale={[1.58, 0.48, 1]} phase={1.3} />
        <HumanFigure style="swept" jacket="#526A85" pants="#292326" skin="#E8B89A" hair="#43291F" position={[1.25, 0, -0.2]} rotationY={-0.28} moodRef={moodRef} bubbleTex={bubbles.kabir} bubbleRef={bKabirRef} bubbleOffset={[0.36, 2.48, 0.24]} bubbleScale={[1.56, 0.47, 1]} phase={2.5} />

        {/* 4th — CHILL SAM (hidden until he walks in, never visible during early 360° drag!) */}
        <group ref={guideGroupRef} position={[5.4, 0, 0.18]} visible={false}>
          <HumanFigure style="guide" isGuide jacket="#642B38" pants="#292326" skin="#EFC0A2" hair="#292326" position={[0, 0, 0]} moodRef={guideMoodRef} walkRef={walkRef} bubbleTex={bubbles.sam} bubbleRef={bSamRef} bubbleOffset={[0, 2.55, 0.28]} bubbleScale={[1.62, 0.49, 1]} phase={0.7} />
        </group>

        {/* Evidence Board */}
        <group ref={boardRef} position={[0, 3.55, -0.35]} visible={false}>
          <mesh position={[-1.75, 0, 0]}><planeGeometry args={[1.65, 0.68]} /><meshBasicMaterial map={cards.e1} transparent /></mesh>
          <mesh position={[0, 0.1, 0.02]}><planeGeometry args={[1.65, 0.68]} /><meshBasicMaterial map={cards.e2} transparent /></mesh>
          <mesh position={[1.75, 0, 0]}><planeGeometry args={[1.65, 0.68]} /><meshBasicMaterial map={cards.e3} transparent /></mesh>
        </group>

        {/* Decision Gate */}
        <group ref={gateRef} position={[0, 3.35, -0.15]} visible={false}>
          <mesh rotation={[0, Math.PI / 2, 0]}>
            <torusGeometry args={[0.82, 0.05, 10, 32]} />
            <meshStandardMaterial color={decisionResolved ? '#642B38' : '#292326'} emissive={decisionResolved ? '#873F4C' : '#B77932'} emissiveIntensity={0.65} />
          </mesh>
        </group>
        <group ref={safeRef} position={[-1.45, 3.35, -0.1]} visible={false}>
          <mesh><planeGeometry args={[1.72, 0.72]} /><meshBasicMaterial map={cards.safe} transparent /></mesh>
        </group>
        <group ref={holdRef} position={[1.45, 3.35, -0.1]} visible={false}>
          <mesh><planeGeometry args={[1.72, 0.72]} /><meshBasicMaterial map={cards.hold} transparent /></mesh>
        </group>

        {/* Baseline v1 -> v2 */}
        <group ref={v1Ref} position={[0, 3.45, -0.2]} visible={false}>
          <mesh><planeGeometry args={[1.9, 0.78]} /><meshBasicMaterial map={cards.v1} transparent /></mesh>
        </group>
        <group ref={v2Ref} position={[0.78, 3.72, 0.08]} visible={false}>
          <mesh><planeGeometry args={[1.9, 0.78]} /><meshBasicMaterial map={cards.v2} transparent /></mesh>
        </group>
      </group>
    </>
  );
}

export function ScopePilot3DStage(props: Scope3DProps) {
  return (
    <CanvasErrorBoundary
      fallback={
        <div className="w-full h-full flex items-center justify-center text-sm text-ink-muted">
          Interactive 3D preview unavailable (WebGL disabled).
        </div>
      }
    >
      <div className="w-full h-full" aria-hidden="true">
        <Canvas dpr={[1, 1.5]} camera={{ position: [0.1, 1.52, 7.6], fov: 40 }} gl={{ antialias: true, alpha: true, powerPreference: 'high-performance' }}>
          <ResponsiveCamera />
          <FastStudioWorld {...props} />
        </Canvas>
      </div>
    </CanvasErrorBoundary>
  );
}
