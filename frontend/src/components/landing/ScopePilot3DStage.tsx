import { Component, type MutableRefObject, type ReactNode, useEffect, useMemo, useRef } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';

export type SpeakerId = 'maya' | 'rohan' | 'kabir' | 'sam';

export interface SpeakingState {
  speaker: SpeakerId | null;
  level: number;
}

export interface Scope3DProps {
  /** Mutable scroll progress ref (0 -> 1) so scrolling triggers ZERO React re-renders! */
  progressRef: MutableRefObject<number>;
  /** Drag-to-rotate yaw offset ref */
  dragYawRef: MutableRefObject<number>;
  /** Interactive Decision D-01 state */
  decisionResolved: boolean;
  decisionOption: 'on_submit' | 'after_approval';
  /** Mutable real-time voiceover amplitude ref for smooth lip-sync */
  speakingRef?: MutableRefObject<SpeakingState>;
}

type CharacterMood = 'confused' | 'listening' | 'confident' | 'surprised' | 'celebrating';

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

function makeFloorGlowTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext('2d')!;
  const g = ctx.createRadialGradient(64, 64, 6, 64, 64, 64);
  g.addColorStop(0, 'rgba(217, 191, 165, 0.34)');
  g.addColorStop(0.5, 'rgba(246, 240, 232, 0.16)');
  g.addColorStop(1, 'rgba(246, 240, 232, 0)');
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

/** Detailed, expressive, articulated 3D human figure — smooth damped mood transitions, zero lag! */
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
  lookYawRef,
  bubbleTex,
  bubbleRef,
  bubbleOffset = [0, 2.52, 0.22],
  bubbleScale = [1.65, 0.5, 1],
  phase = 0,
  speakerId,
  speakingRef,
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
  moodRef: MutableRefObject<CharacterMood>;
  walkRef?: MutableRefObject<number>;
  lookYawRef?: MutableRefObject<number>;
  bubbleTex?: THREE.CanvasTexture;
  bubbleRef?: MutableRefObject<THREE.Mesh | null>;
  bubbleOffset?: [number, number, number];
  bubbleScale?: [number, number, number];
  phase?: number;
  speakerId?: SpeakerId;
  speakingRef?: MutableRefObject<SpeakingState>;
}) {
  const rootRef = useRef<THREE.Group>(null);
  const headRef = useRef<THREE.Group>(null);
  const armRRef = useRef<THREE.Group>(null);
  const forearmRRef = useRef<THREE.Group>(null);
  const armLRef = useRef<THREE.Group>(null);
  const forearmLRef = useRef<THREE.Group>(null);
  const legLRef = useRef<THREE.Group>(null);
  const legRRef = useRef<THREE.Group>(null);
  const browLRef = useRef<THREE.Mesh>(null);
  const browRRef = useRef<THREE.Mesh>(null);
  const mouthRef = useRef<THREE.Mesh>(null);
  const openMouthRef = useRef<THREE.Group>(null);
  const eyeLRef = useRef<THREE.Group>(null);
  const eyeRRef = useRef<THREE.Group>(null);
  const cheekLRef = useRef<THREE.MeshBasicMaterial>(null);
  const cheekRRef = useRef<THREE.MeshBasicMaterial>(null);

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.05);
    const t = state.clock.elapsedTime;
    const mood = moodRef.current;
    const walk = walkRef?.current ?? 0;
    const lookYaw = lookYawRef?.current ?? 0;

    // Smooth periodic blink + subtle impressed widen when 'surprised'
    const blinkCycle = (t + phase * 1.3) % 4.4;
    const baseEyeScaleY = blinkCycle > 4.24 ? 0.14 : mood === 'surprised' ? 1.18 : 1;
    const baseEyeScaleX = mood === 'surprised' ? 1.14 : 1;
    if (eyeLRef.current && eyeRRef.current) {
      eyeLRef.current.scale.y = THREE.MathUtils.damp(eyeLRef.current.scale.y, baseEyeScaleY, 16, dt);
      eyeRRef.current.scale.y = THREE.MathUtils.damp(eyeRRef.current.scale.y, baseEyeScaleY, 16, dt);
      eyeLRef.current.scale.x = THREE.MathUtils.damp(eyeLRef.current.scale.x, baseEyeScaleX, 12, dt);
      eyeRRef.current.scale.x = THREE.MathUtils.damp(eyeRRef.current.scale.x, baseEyeScaleX, 12, dt);
    }

    // Body breathing / walking / natural celebration hop
    if (rootRef.current) {
      let targetY = position[1] + Math.sin(t * 2.0 + phase) * 0.018;
      if (walk > 0.05) {
        targetY += Math.abs(Math.sin(walk)) * 0.035;
      } else if (mood === 'celebrating') {
        targetY += Math.abs(Math.sin(t * 3.8 + phase)) * 0.09;
      }
      rootRef.current.position.y = THREE.MathUtils.damp(rootRef.current.position.y, targetY, 8, dt);
    }

    // Real-time speaker detection (shared by head-nod cadence + talking lips)
    const isSpeaking = Boolean(speakerId && speakingRef?.current?.speaker === speakerId);
    const speakLevel = isSpeaking ? Math.min(1, speakingRef!.current.level) : 0;

    // Head tilts & reactions
    if (headRef.current) {
      let hRotY = lookYaw + Math.sin(t * 1.0 + phase) * 0.05;
      let hRotX = 0;
      let hRotZ = 0;

      if (mood === 'confused') {
        hRotY += Math.sin(t * 1.5 + phase) * 0.15;
        hRotX = 0.07;
        hRotZ = Math.sin(t * 1.2 + phase) * 0.05;
      } else if (mood === 'surprised') {
        // Naturally look up slightly at the unlocked card with gentle impressed tilt
        hRotY = -0.18 + Math.sin(t * 1.2 + phase) * 0.04;
        hRotX = -0.13;
        hRotZ = Math.sin(t * 1.1 + phase) * 0.04;
      } else if (mood === 'listening') {
        hRotX = Math.sin(t * 2.1 + phase) * 0.04;
      } else if (mood === 'celebrating') {
        hRotX = -0.06 + Math.sin(t * 3.8 + phase) * 0.05;
        hRotZ = Math.sin(t * 2.6 + phase) * 0.07;
      }

      if (isSpeaking) {
        // Subtle natural speaking cadence tilt & nod synced to real voiceover volume!
        hRotX -= 0.04 + speakLevel * 0.07;
        hRotZ += Math.sin(t * 9.5 + phase) * 0.03 * speakLevel;
      }

      headRef.current.rotation.y = THREE.MathUtils.damp(headRef.current.rotation.y, hRotY, 5, dt);
      headRef.current.rotation.x = THREE.MathUtils.damp(headRef.current.rotation.x, hRotX, 5, dt);
      headRef.current.rotation.z = THREE.MathUtils.damp(headRef.current.rotation.z, hRotZ, 5, dt);
    }

    // Eyebrows convey emotion clearly
    if (browLRef.current && browRRef.current) {
      const browRot =
        mood === 'confused' ? -0.28 : mood === 'celebrating' ? 0.14 : mood === 'surprised' ? 0.04 : mood === 'confident' ? 0.08 : 0;
      const browY =
        mood === 'confused' ? 0.064 : mood === 'surprised' ? 0.092 : mood === 'celebrating' ? 0.082 : mood === 'confident' ? 0.075 : 0.07;
      browLRef.current.rotation.z = THREE.MathUtils.damp(browLRef.current.rotation.z, browRot, 7, dt);
      browRRef.current.rotation.z = THREE.MathUtils.damp(browRRef.current.rotation.z, -browRot, 7, dt);
      browLRef.current.position.y = THREE.MathUtils.damp(browLRef.current.position.y, browY, 7, dt);
      browRRef.current.position.y = THREE.MathUtils.damp(browRRef.current.position.y, browY, 7, dt);
    }

    // Realistic talking lips: closed expression arc smoothly blends into an open oval mouth + tongue cavity!
    const isOpen = isSpeaking && speakLevel > 0.08;

    if (mouthRef.current) {
      const targetRot = mood === 'confused' ? 0 : Math.PI;
      const baseY = mood === 'confused' ? -0.095 : mood === 'surprised' ? -0.078 : mood === 'celebrating' ? -0.064 : -0.072;
      mouthRef.current.rotation.z = THREE.MathUtils.damp(mouthRef.current.rotation.z, targetRot, 10, dt);
      mouthRef.current.position.y = THREE.MathUtils.damp(mouthRef.current.position.y, baseY, 10, dt);
      // Hide closed wire arc smoothly while the real open talking mouth takes over
      const targetClosedScale = isOpen ? 0.01 : mood === 'surprised' ? 0.65 : 1.05;
      mouthRef.current.scale.x = THREE.MathUtils.damp(mouthRef.current.scale.x, targetClosedScale, 20, dt);
      mouthRef.current.scale.y = THREE.MathUtils.damp(
        mouthRef.current.scale.y,
        isOpen ? 0.01 : mood === 'surprised' ? 0.9 : 0.85,
        20,
        dt,
      );
      mouthRef.current.visible = mouthRef.current.scale.x > 0.06;
    }

    if (openMouthRef.current) {
      // Natural vowel/consonant shaping: varies width vs height dynamically as syllable energy rises/falls
      const syllableWave = Math.sin(t * 21 + phase * 2) * 0.14;
      const openAmt = isOpen ? Math.min(1, speakLevel * 1.15) : 0;
      const targetSX = openAmt > 0 ? 0.68 + openAmt * 0.56 + syllableWave : 0.01;
      const targetSY = openAmt > 0 ? 0.34 + openAmt * 1.18 - syllableWave * 0.5 : 0.01;
      const targetMY = mood === 'confused' ? -0.095 : -0.08;
      openMouthRef.current.position.y = THREE.MathUtils.damp(openMouthRef.current.position.y, targetMY, 14, dt);
      openMouthRef.current.scale.x = THREE.MathUtils.damp(openMouthRef.current.scale.x, Math.max(0.01, targetSX), 24, dt);
      openMouthRef.current.scale.y = THREE.MathUtils.damp(openMouthRef.current.scale.y, Math.max(0.01, targetSY), 26, dt);
      openMouthRef.current.visible = openMouthRef.current.scale.y > 0.05;
    }

    // Soft rosy blush on Maya (female); very subtle natural warmth on Rohan/Kabir/Sam (male)
    const isFemale = style === 'bob';
    const targetCheek = isFemale
      ? mood === 'celebrating' ? 0.64 : mood === 'confident' ? 0.52 : mood === 'surprised' ? 0.55 : 0.36
      : mood === 'surprised' ? 0.14 : 0.06;
    if (cheekLRef.current && cheekRRef.current) {
      cheekLRef.current.opacity = THREE.MathUtils.damp(cheekLRef.current.opacity, targetCheek, 4, dt);
      cheekRRef.current.opacity = THREE.MathUtils.damp(cheekRRef.current.opacity, targetCheek, 4, dt);
    }

    // Articulated upper + forearm gestures
    if (armRRef.current && forearmRRef.current && armLRef.current && forearmLRef.current) {
      let rShoulderX = -0.22;
      let rShoulderZ = -0.1;
      let rElbowX = -0.25;
      let lShoulderX = -0.15;
      let lShoulderZ = 0.1;
      let lElbowX = -0.2;

      if (walk > 0.05) {
        rShoulderX = -Math.sin(walk) * 0.28;
        lShoulderX = Math.sin(walk) * 0.28;
        rElbowX = -0.28;
        lElbowX = -0.45;
      } else if (mood === 'surprised') {
        // Natural impressed reaction — hands relaxed and WIDE away from faces so expressions stay 100% visible!
        rShoulderX = -0.35;
        rShoulderZ = -0.42;
        rElbowX = -0.45;
        lShoulderX = isGuide ? -0.58 : -0.32;
        lShoulderZ = isGuide ? 0.12 : 0.42;
        lElbowX = isGuide ? -0.82 : -0.4;
      } else if (mood === 'celebrating') {
        // Arms spread WIDE out & up above shoulders — NEVER blocking their faces!
        const wave = Math.sin(t * 4.2 + phase) * 0.14;
        rShoulderX = -2.25;
        rShoulderZ = -0.78 + wave;
        rElbowX = -0.22;
        lShoulderX = isGuide ? -0.58 : -2.2;
        lShoulderZ = isGuide ? 0.16 : 0.78 - wave;
        lElbowX = isGuide ? -0.5 : -0.22;
      } else if (isGuide) {
        // Cool relaxed posture: left palm holds tablet steady, right hand gestures smoothly up at the projection
        lShoulderX = -0.62;
        lShoulderZ = 0.08;
        lElbowX = -0.92;
        rShoulderX = -1.25 + Math.sin(t * 2.0) * 0.1;
        rShoulderZ = -0.26;
        rElbowX = -0.58 + Math.sin(t * 2.0) * 0.12;
      } else if (mood === 'confused') {
        if (style === 'bob') {
          rShoulderX = -0.95;
          rShoulderZ = -0.22;
          rElbowX = -1.25 + Math.sin(t * 2.1) * 0.06;
        } else {
          rShoulderX = -0.55 + Math.sin(t * 2.0 + phase) * 0.08;
          rShoulderZ = -0.24;
          rElbowX = -0.68;
          lShoulderX = -0.42;
          lShoulderZ = 0.2;
          lElbowX = -0.55;
        }
      } else if (mood === 'confident') {
        rShoulderX = -0.68 + Math.sin(t * 1.8 + phase) * 0.06;
        rShoulderZ = -0.18;
        rElbowX = -0.6;
      }

      armRRef.current.rotation.x = THREE.MathUtils.damp(armRRef.current.rotation.x, rShoulderX, 5.5, dt);
      armRRef.current.rotation.z = THREE.MathUtils.damp(armRRef.current.rotation.z, rShoulderZ, 5.5, dt);
      forearmRRef.current.rotation.x = THREE.MathUtils.damp(forearmRRef.current.rotation.x, rElbowX, 5.5, dt);
      armLRef.current.rotation.x = THREE.MathUtils.damp(armLRef.current.rotation.x, lShoulderX, 5.5, dt);
      armLRef.current.rotation.z = THREE.MathUtils.damp(armLRef.current.rotation.z, lShoulderZ, 5.5, dt);
      forearmLRef.current.rotation.x = THREE.MathUtils.damp(forearmLRef.current.rotation.x, lElbowX, 5.5, dt);
    }

    if (legLRef.current && legRRef.current) {
      legLRef.current.rotation.x = Math.sin(walk) * 0.36;
      legRRef.current.rotation.x = -Math.sin(walk) * 0.36;
    }
  });

  return (
    <group ref={rootRef} position={position} rotation={[0, rotationY, 0]} scale={[1.18, 1.18, 1.18]}>
      {/* Cute cartoon stubby legs + rounded shoes with cel-shaded #292326 outline */}
      <group ref={legLRef} position={[-0.145, 0.52, 0]}>
        <mesh position={[0, -0.22, 0]}>
          <capsuleGeometry args={[0.088, 0.24, 6, 12]} />
          <meshStandardMaterial color={pants} roughness={0.62} />
        </mesh>
        <mesh position={[0, -0.44, 0.05]} scale={[1.0, 0.62, 1.35]}>
          <sphereGeometry args={[0.125, 14, 10]} />
          <meshStandardMaterial color="#FCFAF7" roughness={0.42} />
        </mesh>
        <mesh position={[0, -0.44, 0.05]} scale={[1.08, 0.68, 1.43]}>
          <sphereGeometry args={[0.125, 14, 10]} />
          <meshBasicMaterial color="#292326" side={THREE.BackSide} />
        </mesh>
      </group>
      <group ref={legRRef} position={[0.145, 0.52, 0]}>
        <mesh position={[0, -0.22, 0]}>
          <capsuleGeometry args={[0.088, 0.24, 6, 12]} />
          <meshStandardMaterial color={pants} roughness={0.62} />
        </mesh>
        <mesh position={[0, -0.44, 0.05]} scale={[1.0, 0.62, 1.35]}>
          <sphereGeometry args={[0.125, 14, 10]} />
          <meshStandardMaterial color="#FCFAF7" roughness={0.42} />
        </mesh>
        <mesh position={[0, -0.44, 0.05]} scale={[1.08, 0.68, 1.43]}>
          <sphereGeometry args={[0.125, 14, 10]} />
          <meshBasicMaterial color="#292326" side={THREE.BackSide} />
        </mesh>
      </group>

      {/* Torso: straight broad-shoulder jacket for male characters (Rohan/Kabir/Sam), soft silhouette for Maya */}
      <mesh position={[0, 0.84, 0]}>
        <cylinderGeometry args={style === 'bob' ? [0.24, 0.36, 0.68, 22] : [0.31, 0.26, 0.68, 22]} />
        <meshStandardMaterial color={jacket} roughness={0.55} />
      </mesh>
      <mesh position={[0, 0.84, 0]} scale={[1.045, 1.03, 1.045]}>
        <cylinderGeometry args={style === 'bob' ? [0.24, 0.36, 0.68, 22] : [0.31, 0.26, 0.68, 22]} />
        <meshBasicMaterial color="#292326" side={THREE.BackSide} />
      </mesh>

      {/* Cute Center Inner Shirt Strip + Accent Button */}
      <mesh position={[0, 0.86, 0.22]} rotation={[-0.14, 0, 0]}>
        <boxGeometry args={[0.13, 0.44, 0.06]} />
        <meshStandardMaterial color={inner} roughness={0.58} />
      </mesh>
      <mesh position={[0, 0.86, 0.285]} scale={[1, 1, 0.45]}>
        <sphereGeometry args={[0.044, 12, 12]} />
        <meshStandardMaterial color={isGuide ? '#D9BFA5' : '#642B38'} roughness={0.45} />
      </mesh>

      {/* Scarf / Collar Ring */}
      <mesh position={[0, 1.18, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.24, 0.062, 12, 26]} />
        <meshStandardMaterial color={isGuide ? '#D9BFA5' : style === 'bob' ? '#642B38' : style === 'swept' ? '#D9BFA5' : '#873F4C'} roughness={0.48} />
      </mesh>
      <mesh position={[0, 1.18, 0]} rotation={[Math.PI / 2, 0, 0]} scale={[1.06, 1.06, 1.08]}>
        <torusGeometry args={[0.24, 0.062, 12, 26]} />
        <meshBasicMaterial color="#292326" side={THREE.BackSide} />
      </mesh>

      {/* Articulated Cartoon Left Arm (capsule sleeve + outline + stubby hand!) */}
      <group ref={armLRef} position={[-0.31, 1.1, 0]}>
        <mesh position={[0, -0.11, 0.02]}>
          <capsuleGeometry args={[0.082, 0.16, 6, 12]} />
          <meshStandardMaterial color={jacket} roughness={0.55} />
        </mesh>
        <mesh position={[0, -0.11, 0.02]} scale={[1.07, 1.05, 1.07]}>
          <capsuleGeometry args={[0.082, 0.16, 6, 12]} />
          <meshBasicMaterial color="#292326" side={THREE.BackSide} />
        </mesh>
        <group ref={forearmLRef} position={[0, -0.23, 0.03]}>
          <mesh position={[0, -0.11, 0]}>
            <capsuleGeometry args={[0.074, 0.14, 6, 12]} />
            <meshStandardMaterial color={jacket} roughness={0.55} />
          </mesh>
          <mesh position={[0, -0.22, 0.02]}>
            <sphereGeometry args={[0.078, 12, 12]} />
            <meshStandardMaterial color={skin} roughness={0.52} />
          </mesh>
          <mesh position={[0, -0.22, 0.02]} scale={[1.08, 1.08, 1.08]}>
            <sphereGeometry args={[0.078, 12, 12]} />
            <meshBasicMaterial color="#292326" side={THREE.BackSide} />
          </mesh>
          {isGuide && (
            <group position={[0.05, -0.22, 0.13]} rotation={[-1.08, 0.1, 0]}>
              <mesh>
                <boxGeometry args={[0.34, 0.24, 0.028]} />
                <meshStandardMaterial color="#292326" roughness={0.35} />
              </mesh>
              <mesh position={[0, 0, 0.016]}>
                <planeGeometry args={[0.3, 0.19]} />
                <meshStandardMaterial color="#873F4C" emissive="#873F4C" emissiveIntensity={0.85} />
              </mesh>
            </group>
          )}
        </group>
      </group>

      {/* Articulated Cartoon Right Arm (capsule sleeve + outline + Champagne Watch on Sam!) */}
      <group ref={armRRef} position={[0.31, 1.1, 0]}>
        <mesh position={[0, -0.11, 0.02]}>
          <capsuleGeometry args={[0.082, 0.16, 6, 12]} />
          <meshStandardMaterial color={jacket} roughness={0.55} />
        </mesh>
        <mesh position={[0, -0.11, 0.02]} scale={[1.07, 1.05, 1.07]}>
          <capsuleGeometry args={[0.082, 0.16, 6, 12]} />
          <meshBasicMaterial color="#292326" side={THREE.BackSide} />
        </mesh>
        <group ref={forearmRRef} position={[0, -0.23, 0.03]}>
          <mesh position={[0, -0.11, 0]}>
            <capsuleGeometry args={[0.074, 0.14, 6, 12]} />
            <meshStandardMaterial color={jacket} roughness={0.55} />
          </mesh>
          {isGuide && (
            <mesh position={[0, -0.17, 0.01]}>
              <cylinderGeometry args={[0.068, 0.068, 0.032, 12]} />
              <meshStandardMaterial color="#D9BFA5" metalness={0.55} roughness={0.3} />
            </mesh>
          )}
          <mesh position={[0, -0.22, 0.02]}>
            <sphereGeometry args={[0.078, 12, 12]} />
            <meshStandardMaterial color={skin} roughness={0.52} />
          </mesh>
          <mesh position={[0, -0.22, 0.02]} scale={[1.08, 1.08, 1.08]}>
            <sphereGeometry args={[0.078, 12, 12]} />
            <meshBasicMaterial color="#292326" side={THREE.BackSide} />
          </mesh>
        </group>
      </group>

      {/* Big Adorable Cel-Shaded Chibi Head (recolored strictly to ScopePilot palette!) */}
      <group ref={headRef} position={[0, 1.56, 0]}>
        <mesh scale={[1.09, 0.96, 1.0]}>
          <sphereGeometry args={[0.37, 26, 22]} />
          <meshStandardMaterial color={skin} roughness={0.56} />
        </mesh>
        <mesh scale={[1.135, 1.005, 1.045]}>
          <sphereGeometry args={[0.37, 26, 22]} />
          <meshBasicMaterial color="#292326" side={THREE.BackSide} />
        </mesh>
        {/* Cute Chibi Ears */}
        {[-0.39, 0.39].map((ex) => (
          <group key={ex} position={[ex, -0.02, -0.01]}>
            <mesh scale={[0.62, 1.0, 0.72]}>
              <sphereGeometry args={[0.074, 10, 10]} />
              <meshStandardMaterial color={skin} roughness={0.56} />
            </mesh>
            <mesh scale={[0.69, 1.08, 0.79]}>
              <sphereGeometry args={[0.074, 10, 10]} />
              <meshBasicMaterial color="#292326" side={THREE.BackSide} />
            </mesh>
          </group>
        ))}

        {/* Hair Cap Dome + Side Bangs + Front Fringe Cones */}
        <mesh position={[0, 0.035, -0.01]} rotation={[-0.16, 0, 0]} scale={[1.11, 1.0, 1.06]}>
          <sphereGeometry args={[0.388, 24, 18, 0, Math.PI * 2, 0, Math.PI * 0.58]} />
          <meshStandardMaterial color={hair} roughness={0.48} />
        </mesh>
        <mesh position={[0, 0.035, -0.01]} rotation={[-0.16, 0, 0]} scale={[1.15, 1.04, 1.1]}>
          <sphereGeometry args={[0.388, 24, 18, 0, Math.PI * 2, 0, Math.PI * 0.58]} />
          <meshBasicMaterial color="#292326" side={THREE.BackSide} />
        </mesh>
        {style === 'bob' &&
          [-1, 1].map((side) => (
            <mesh key={side} position={[side * 0.33, -0.02, 0.13]} rotation={[0.14, 0, side * 0.22]}>
              <capsuleGeometry args={[0.064, 0.18, 6, 8]} />
              <meshStandardMaterial color={hair} roughness={0.48} />
            </mesh>
          ))}
        {(style === 'bob' ? [-2, -1, 0, 1, 2] : [-1, 0, 1]).map((i) => (
          <mesh
            key={i}
            position={[i * (style === 'bob' ? 0.095 : 0.12), (style === 'bob' ? 0.18 : 0.23) + Math.abs(i) * 0.012, 0.29 - Math.abs(i) * 0.025]}
            rotation={[2.92, 0, i * 0.14]}
          >
            <coneGeometry args={[style === 'bob' ? 0.072 : 0.068, style === 'bob' ? 0.19 : 0.14, 8]} />
            <meshStandardMaterial color={hair} roughness={0.48} />
          </mesh>
        ))}

        {/* Distinct Hair & Headgear Matching Each Character's Voice Gender */}
        {style === 'bob' && (
          <group position={[-0.06, 0.38, -0.02]} rotation={[0, 0, 0.22]}>
            <mesh>
              <cylinderGeometry args={[0.31, 0.22, 0.11, 20]} />
              <meshStandardMaterial color="#642B38" roughness={0.48} />
            </mesh>
            <mesh scale={[1.05, 1.1, 1.05]}>
              <cylinderGeometry args={[0.31, 0.22, 0.11, 20]} />
              <meshBasicMaterial color="#292326" side={THREE.BackSide} />
            </mesh>
            <mesh position={[-0.02, 0.065, 0]}>
              <sphereGeometry args={[0.036, 8, 8]} />
              <meshStandardMaterial color="#D9BFA5" roughness={0.4} />
            </mesh>
          </group>
        )}
        {style === 'short' && (
          /* Rohan: neat short cropped masculine cut with subtle side part */
          <mesh position={[0.04, 0.37, 0.04]} rotation={[0.18, 0, -0.18]} scale={[1.45, 0.55, 0.9]}>
            <sphereGeometry args={[0.16, 12, 10]} />
            <meshStandardMaterial color={hair} roughness={0.48} />
          </mesh>
        )}
        {style === 'swept' && (
          /* Kabir: crisp swept-up masculine quiff spikes (no headband!) */
          <group>
            <mesh position={[0, 0.37, 0.1]} rotation={[-0.38, 0, -0.12]} scale={[1.3, 0.62, 0.95]}>
              <sphereGeometry args={[0.15, 12, 10]} />
              <meshStandardMaterial color={hair} roughness={0.48} />
            </mesh>
            <mesh position={[-0.1, 0.41, 0.02]} rotation={[-0.25, 0, 0.22]}>
              <coneGeometry args={[0.075, 0.18, 8]} />
              <meshStandardMaterial color={hair} roughness={0.48} />
            </mesh>
            <mesh position={[0.1, 0.41, 0.02]} rotation={[-0.25, 0, -0.22]}>
              <coneGeometry args={[0.075, 0.18, 8]} />
              <meshStandardMaterial color={hair} roughness={0.48} />
            </mesh>
          </group>
        )}
        {style === 'guide' && (
          /* Sam: stylish modern brushed-back male quiff (NO bun, NO hair clip!) */
          <group>
            <mesh position={[0, 0.37, 0.08]} rotation={[-0.42, 0, -0.08]} scale={[1.55, 0.68, 1.15]}>
              <sphereGeometry args={[0.15, 14, 10]} />
              <meshStandardMaterial color={hair} roughness={0.48} />
            </mesh>
            <mesh position={[0, 0.36, 0.08]} rotation={[-0.42, 0, -0.08]} scale={[1.63, 0.75, 1.22]}>
              <sphereGeometry args={[0.15, 14, 10]} />
              <meshBasicMaterial color="#292326" side={THREE.BackSide} />
            </mesh>
          </group>
        )}

        {/* Glossy Anime Eyes + Dual Catchlights + Blink Scale Support */}
        {[-0.148, 0.148].map((ex, i) => (
          <group key={ex} ref={i === 0 ? eyeLRef : eyeRRef} position={[ex, -0.012, 0.34]}>
            <mesh scale={[0.92, 1.22, 0.42]}>
              <sphereGeometry args={[0.056, 14, 14]} />
              <meshStandardMaterial color="#292326" roughness={0.14} metalness={0.08} />
            </mesh>
            <mesh position={[-0.014, 0.024, 0.022]}>
              <sphereGeometry args={[0.018, 8, 8]} />
              <meshBasicMaterial color="#FFFFFF" />
            </mesh>
            <mesh position={[0.016, -0.022, 0.022]}>
              <sphereGeometry args={[0.008, 6, 6]} />
              <meshBasicMaterial color="#FFFFFF" />
            </mesh>
          </group>
        ))}

        {/* Expressive Cartoon Eyebrows (slightly thicker & bolder on male characters) */}
        <mesh ref={browLRef} position={[-0.148, 0.072, 0.34]}>
          <boxGeometry args={[style === 'bob' ? 0.095 : 0.108, style === 'bob' ? 0.018 : 0.028, 0.018]} />
          <meshStandardMaterial color={hair} />
        </mesh>
        <mesh ref={browRRef} position={[0.148, 0.072, 0.34]}>
          <boxGeometry args={[style === 'bob' ? 0.095 : 0.108, style === 'bob' ? 0.018 : 0.028, 0.018]} />
          <meshStandardMaterial color={hair} />
        </mesh>

        {/* Warm Rosy Blush Cheeks (subtle on male characters) */}
        <mesh position={[-0.228, -0.085, 0.3]} rotation={[0, -0.42, 0]} scale={[1.25, 0.65, 0.25]}>
          <sphereGeometry args={[0.048, 10, 8]} />
          <meshBasicMaterial ref={cheekLRef} color="#E69A97" transparent opacity={style === 'bob' ? 0.42 : 0.06} />
        </mesh>
        <mesh position={[0.228, -0.085, 0.3]} rotation={[0, 0.42, 0]} scale={[1.25, 0.65, 0.25]}>
          <sphereGeometry args={[0.048, 10, 8]} />
          <meshBasicMaterial ref={cheekRRef} color="#E69A97" transparent opacity={style === 'bob' ? 0.42 : 0.06} />
        </mesh>

        {/* Stylish Dark Charcoal Studio Glasses on Rohan */}
        {glasses && (
          <group position={[0, -0.012, 0.37]}>
            <mesh position={[-0.148, 0, 0]}>
              <torusGeometry args={[0.082, 0.013, 8, 22]} />
              <meshStandardMaterial color="#292326" metalness={0.3} roughness={0.35} />
            </mesh>
            <mesh position={[0.148, 0, 0]}>
              <torusGeometry args={[0.082, 0.013, 8, 22]} />
              <meshStandardMaterial color="#292326" metalness={0.3} roughness={0.35} />
            </mesh>
            <mesh position={[0, 0.005, 0]}>
              <boxGeometry args={[0.11, 0.014, 0.012]} />
              <meshStandardMaterial color="#292326" metalness={0.3} roughness={0.35} />
            </mesh>
          </group>
        )}

        {/* Dynamic Mouth: closed expression arc + real open talking mouth cavity with tongue */}
        <mesh ref={mouthRef} position={[0, -0.072, 0.352]} rotation={[0, 0, Math.PI]}>
          <torusGeometry args={[0.044, 0.011, 8, 14, Math.PI]} />
          <meshStandardMaterial color="#873F4C" />
        </mesh>
        <group ref={openMouthRef} position={[0, -0.08, 0.355]} visible={false}>
          {/* Dark lip outline rim */}
          <mesh scale={[1.18, 0.95, 0.32]}>
            <sphereGeometry args={[0.042, 14, 12]} />
            <meshBasicMaterial color="#4A1E28" />
          </mesh>
          {/* Warm inner mouth cavity */}
          <mesh position={[0, 0, 0.004]} scale={[1.0, 0.78, 0.3]}>
            <sphereGeometry args={[0.04, 14, 12]} />
            <meshBasicMaterial color="#732B3A" />
          </mesh>
          {/* Subtle upper teeth glint */}
          <mesh position={[0, 0.016, 0.01]} scale={[0.92, 0.24, 0.2]}>
            <boxGeometry args={[0.048, 0.036, 0.02]} />
            <meshBasicMaterial color="#FCFAF7" />
          </mesh>
          {/* Soft tongue inside bottom of open mouth */}
          <mesh position={[0, -0.018, 0.009]} scale={[0.82, 0.45, 0.24]}>
            <sphereGeometry args={[0.03, 10, 8]} />
            <meshBasicMaterial color="#D4747E" />
          </mesh>
        </group>
      </group>

      {/* Staggered short thought/speech bubble above head */}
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

/** Lightweight floating celebration sparkles (only 10 tiny meshes -> zero lag!) */
function CelebrationSparkles({ activeRef }: { activeRef: MutableRefObject<number> }) {
  const groupRef = useRef<THREE.Group>(null);
  const specks = useMemo(
    () =>
      [
        [-2.2, 2.8, 0.2, '#D9BFA5'],
        [-1.3, 3.2, -0.1, '#642B38'],
        [-0.4, 3.4, 0.3, '#28734E'],
        [0.6, 3.1, -0.2, '#D9BFA5'],
        [1.5, 3.3, 0.2, '#873F4C'],
        [2.3, 2.9, 0.1, '#28734E'],
        [-1.8, 2.3, 0.4, '#873F4C'],
        [0.1, 2.6, 0.4, '#D9BFA5'],
        [1.9, 2.4, -0.1, '#642B38'],
        [-0.8, 2.5, -0.3, '#B77932'],
      ] as [number, number, number, string][],
    [],
  );

  useFrame((state) => {
    if (!groupRef.current) return;
    const vis = activeRef.current;
    groupRef.current.visible = vis > 0.04;
    if (!groupRef.current.visible) return;
    const t = state.clock.elapsedTime;
    groupRef.current.children.forEach((child, i) => {
      child.position.y = specks[i][1] + Math.sin(t * 2.2 + i * 1.1) * 0.22;
      child.rotation.z = t * 1.2 + i;
      child.scale.setScalar(vis * (0.85 + Math.sin(t * 3 + i) * 0.2));
    });
  });

  return (
    <group ref={groupRef} visible={false}>
      {specks.map(([x, y, z, color], i) => (
        <mesh key={i} position={[x, y, z]}>
          <octahedronGeometry args={[0.07, 0]} />
          <meshBasicMaterial color={color} />
        </mesh>
      ))}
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

function FastStudioWorld({ progressRef, dragYawRef, decisionResolved, decisionOption, speakingRef }: Scope3DProps) {
  const worldRef = useRef<THREE.Group>(null);
  const guideGroupRef = useRef<THREE.Group>(null);
  const boardRef = useRef<THREE.Group>(null);
  const mayaGroupRef = useRef<THREE.Group>(null);
  const rohanGroupRef = useRef<THREE.Group>(null);
  const kabirGroupRef = useRef<THREE.Group>(null);
  const gateRef = useRef<THREE.Group>(null);
  const safeRef = useRef<THREE.Group>(null);
  const holdRef = useRef<THREE.Group>(null);
  const v1Ref = useRef<THREE.Group>(null);
  const v2Ref = useRef<THREE.Group>(null);
  const ambientLightRef = useRef<THREE.AmbientLight>(null);
  const keyLightRef = useRef<THREE.DirectionalLight>(null);
  const rimLightRef = useRef<THREE.DirectionalLight>(null);
  const cursorLightRef = useRef<THREE.PointLight>(null);

  const moodRef = useRef<CharacterMood>('confused');
  const guideMoodRef = useRef<CharacterMood>('confident');
  const walkRef = useRef(0);
  const lookYawRef = useRef(0);
  const celebrateVisRef = useRef(0);

  const bMayaRef = useRef<THREE.Mesh | null>(null);
  const bRohanRef = useRef<THREE.Mesh | null>(null);
  const bKabirRef = useRef<THREE.Mesh | null>(null);
  const bSamRef = useRef<THREE.Mesh | null>(null);
  const bSam2Ref = useRef<THREE.Mesh | null>(null);
  const bSam3Ref = useRef<THREE.Mesh | null>(null);
  const bSam4Ref = useRef<THREE.Mesh | null>(null);

  const shadowTex = useMemo(() => makeSoftShadowTexture(), []);
  const floorGlowTex = useMemo(() => makeFloorGlowTexture(), []);
  const woodTex = useMemo(() => makeWoodTexture(), []);

  const bubbles = useMemo(
    () => ({
      maya: makeShortBubble('“Simple”? What’s that?', '#B77932', true),
      rohan: makeShortBubble('Pay now or later?', '#A13D47', true),
      kabir: makeShortBubble('No delivery date…', '#B77932', true),
      sam: makeShortBubble('Relax. Drop it here.', '#642B38', false),
      sam2: makeShortBubble('Every claim gets a quote.', '#642B38', false),
      sam3: makeShortBubble('Resolve once. Unblock work.', '#642B38', false),
      sam4: makeShortBubble('New asks never break v1.0.', '#642B38', false),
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
      floorGlowTex.dispose();
      woodTex.dispose();
      Object.values(bubbles).forEach((t) => t.dispose());
      Object.values(cards).forEach((t) => t.dispose());
    };
  }, [shadowTex, floorGlowTex, woodTex, bubbles, cards]);

  const setBubbleVis = (mesh: THREE.Mesh | null, opacity: number) => {
    if (!mesh) return;
    mesh.visible = opacity > 0.03;
    const mat = mesh.material as THREE.MeshBasicMaterial;
    mat.opacity = opacity;
  };

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.05);
    const p = clamp01(progressRef.current);

    // Mutually exclusive, non-merging scene timeline — flows straight from v1/v2 into the ScopePilot reveal:
    // 0.00-0.16 Confusion | 0.18-0.32 Sam enters | 0.35-0.50 Evidence | 0.53-0.67 Gate | 0.70-0.81 v1/v2 | 0.84-1.00 Logo Reveal
    const guideEnter = smoothstep(0.18, 0.30, p);
    const evIn = smoothstep(0.35, 0.40, p);
    const evOut = smoothstep(0.47, 0.51, p);
    const gateIn = smoothstep(0.53, 0.57, p);
    const gateOut = smoothstep(0.65, 0.68, p);
    const v1In = smoothstep(0.70, 0.74, p);
    const v2In = smoothstep(0.73, 0.76, p);
    const vOut = smoothstep(0.79, 0.82, p);
    const reveal = smoothstep(0.84, 0.93, p);

    // Emotion arc: expressions flip at the EXACT moment Sam says "Relax. Drop it here." (p === 0.24)!
    const samSpeaksAt = 0.24;
    if (p < samSpeaksAt) {
      moodRef.current = 'confused';
      lookYawRef.current = 0;
    } else if (p < 0.52) {
      moodRef.current = 'listening';
      lookYawRef.current = 0.24;
    } else {
      // Natural impressed surprise when Decision D-01 is clicked, then calm confident smiles into reveal
      moodRef.current = decisionResolved && p < 0.68 ? 'surprised' : 'confident';
      lookYawRef.current = p < 0.66 ? 0.1 : 0;
    }
    guideMoodRef.current = 'confident';
    celebrateVisRef.current = 0;
    walkRef.current = guideEnter > 0.02 && guideEnter < 0.96 ? guideEnter * Math.PI * 6 : 0;

    // Subtle 3-point cinematic lighting shift by story mood + cursor-follow specular sheen (zero lag!)
    const clarityBoost = smoothstep(0.24, 0.45, p);
    const celebrateLift = smoothstep(0.82, 0.92, p);
    if (ambientLightRef.current) {
      ambientLightRef.current.intensity = THREE.MathUtils.damp(
        ambientLightRef.current.intensity,
        lerp(0.95, 1.18, clarityBoost) + celebrateLift * 0.14,
        3.2,
        dt,
      );
    }
    if (keyLightRef.current) {
      keyLightRef.current.intensity = THREE.MathUtils.damp(
        keyLightRef.current.intensity,
        lerp(1.12, 1.48, clarityBoost) + celebrateLift * 0.22,
        3.2,
        dt,
      );
    }
    if (rimLightRef.current) {
      rimLightRef.current.intensity = THREE.MathUtils.damp(
        rimLightRef.current.intensity,
        lerp(0.4, 0.78, clarityBoost) + celebrateLift * 0.2,
        3.2,
        dt,
      );
    }
    if (cursorLightRef.current) {
      cursorLightRef.current.position.x = THREE.MathUtils.damp(cursorLightRef.current.position.x, state.pointer.x * 3.8, 3.5, dt);
      cursorLightRef.current.position.y = THREE.MathUtils.damp(cursorLightRef.current.position.y, 2.2 + state.pointer.y * 1.4, 3.5, dt);
      cursorLightRef.current.intensity = THREE.MathUtils.damp(
        cursorLightRef.current.intensity,
        lerp(0.32, 0.55, clarityBoost) + celebrateLift * 0.18,
        3.2,
        dt,
      );
    }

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

    // Crisp short bubbles — VISIBLE IMMEDIATELY at p=0 while Maya/Rohan/Kabir speak, spotlighting active speaker!
    const b1 = 1 - smoothstep(0.16, 0.21, p);
    const activeSpeaker = speakingRef?.current?.speaker ?? null;
    const isIntroGroupTalking = activeSpeaker === 'maya' || activeSpeaker === 'rohan' || activeSpeaker === 'kabir';
    setBubbleVis(bMayaRef.current, b1 * (isIntroGroupTalking && activeSpeaker !== 'maya' ? 0.48 : 1));
    setBubbleVis(bRohanRef.current, b1 * (isIntroGroupTalking && activeSpeaker !== 'rohan' ? 0.48 : 1));
    setBubbleVis(bKabirRef.current, b1 * (isIntroGroupTalking && activeSpeaker !== 'kabir' ? 0.48 : 1));
    setBubbleVis(bSamRef.current, smoothstep(samSpeaksAt, samSpeaksAt + 0.03, p) * (1 - smoothstep(0.32, 0.35, p)));
    setBubbleVis(bSam2Ref.current, smoothstep(0.35, 0.38, p) * (1 - smoothstep(0.47, 0.50, p)));
    setBubbleVis(bSam3Ref.current, smoothstep(0.53, 0.56, p) * (1 - smoothstep(0.65, 0.68, p)));
    setBubbleVis(bSam4Ref.current, smoothstep(0.70, 0.73, p) * (1 - smoothstep(0.79, 0.82, p)));

    // Other 3 step naturally closer and angle toward Sam's tablet at the exact moment he speaks
    const gather = smoothstep(samSpeaksAt, 0.42, p) * (1 - smoothstep(0.82, 0.88, p));
    if (mayaGroupRef.current) {
      mayaGroupRef.current.position.x = THREE.MathUtils.damp(mayaGroupRef.current.position.x, lerp(-2.05, -1.62, gather), 3.6, dt);
      mayaGroupRef.current.rotation.y = THREE.MathUtils.damp(mayaGroupRef.current.rotation.y, lerp(0.28, 0.58, gather), 3.6, dt);
    }
    if (rohanGroupRef.current) {
      rohanGroupRef.current.position.x = THREE.MathUtils.damp(rohanGroupRef.current.position.x, lerp(-0.3, -0.05, gather), 3.6, dt);
      rohanGroupRef.current.rotation.y = THREE.MathUtils.damp(rohanGroupRef.current.rotation.y, lerp(0.04, 0.44, gather), 3.6, dt);
    }
    if (kabirGroupRef.current) {
      kabirGroupRef.current.position.x = THREE.MathUtils.damp(kabirGroupRef.current.position.x, lerp(1.25, 1.32, gather), 3.6, dt);
      kabirGroupRef.current.rotation.y = THREE.MathUtils.damp(kabirGroupRef.current.rotation.y, lerp(-0.28, 0.34, gather), 3.6, dt);
    }

    // Scene 3: Evidence Board lifts cleanly out of Sam's tablet, then exits completely before Gate
    if (boardRef.current) {
      const bv = evIn * (1 - evOut);
      boardRef.current.visible = bv > 0.02;
      boardRef.current.position.x = THREE.MathUtils.damp(boardRef.current.position.x, lerp(2.15, 0, evIn), 4.8, dt);
      boardRef.current.position.y = THREE.MathUtils.damp(boardRef.current.position.y, lerp(1.45, 3.35, evIn), 4.8, dt);
      boardRef.current.scale.setScalar(Math.max(0.01, bv));
    }

    // Scene 4: Decision Gate — strictly between 0.53 and 0.68
    const gv = gateIn * (1 - gateOut);
    if (gateRef.current) {
      gateRef.current.visible = gv > 0.02;
      gateRef.current.scale.setScalar(Math.max(0.01, gv));
      gateRef.current.rotation.z += dt * (decisionResolved ? 0.6 : 0.2);
    }
    if (safeRef.current) {
      safeRef.current.visible = gv > 0.02;
      safeRef.current.scale.setScalar(Math.max(0.01, gv));
    }
    if (holdRef.current) {
      const gv = gateIn * (1 - gateOut);
      holdRef.current.visible = gv > 0.02;
      holdRef.current.scale.setScalar(Math.max(0.01, gv));
      // Unlocked card glides cleanly beside SAFE TO START — zero overlap with either card OR Maya's head!
      holdRef.current.position.x = THREE.MathUtils.damp(holdRef.current.position.x, decisionResolved ? 0.95 : 1.48, 5, dt);
      holdRef.current.position.y = THREE.MathUtils.damp(holdRef.current.position.y, 3.38, 5, dt);
    }

    // Scene 5: Baseline v1 -> v2 — strictly between 0.70 and 0.82, completely gone before Celebration!
    if (v1Ref.current) {
      const v = v1In * (1 - vOut);
      v1Ref.current.visible = v > 0.02;
      v1Ref.current.scale.setScalar(Math.max(0.01, v));
      v1Ref.current.position.x = THREE.MathUtils.damp(v1Ref.current.position.x, lerp(0, -1.08, v2In), 4.8, dt);
      v1Ref.current.position.y = 3.15;
    }
    if (v2Ref.current) {
      const v = v2In * (1 - vOut);
      v2Ref.current.visible = v > 0.02;
      v2Ref.current.scale.setScalar(Math.max(0.01, v));
      v2Ref.current.position.x = THREE.MathUtils.damp(v2Ref.current.position.x, lerp(1.5, 1.08, v2In), 4.8, dt);
      v2Ref.current.position.y = 3.15;
    }
  });

  return (
    <>
      <ambientLight ref={ambientLightRef} intensity={0.95} color="#FAF6F2" />
      <directionalLight ref={keyLightRef} position={[5, 8, 6]} intensity={1.15} color="#FFFBF5" />
      <directionalLight ref={rimLightRef} position={[-5.5, 4, -3]} intensity={0.45} color="#D9BFA5" />
      <pointLight ref={cursorLightRef} position={[0, 2.2, 4.2]} intensity={0.35} color="#E8D7C5" distance={12} decay={2} />

      <group ref={worldRef} position={[0, -1.22, 0.25]}>
        <mesh position={[0.15, 0.008, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[12.5, 8.2]} />
          <meshBasicMaterial map={floorGlowTex} transparent depthWrite={false} />
        </mesh>
        <mesh position={[0.15, 0.01, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[11, 7]} />
          <meshBasicMaterial map={shadowTex} transparent depthWrite={false} />
        </mesh>
        <mesh position={[0.15, 0.015, 0.05]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[3.3, 3.36, 64]} />
          <meshBasicMaterial color="#642B38" transparent opacity={0.35} side={THREE.DoubleSide} />
        </mesh>

        {/* Studio Desk */}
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

        {/* 3 Expressive Freelancers — staggered thought bubbles, smoothly turn toward Sam's tablet! */}
        <group ref={mayaGroupRef} position={[-2.05, 0, -0.22]} rotation={[0, 0.28, 0]}>
          <HumanFigure speakerId="maya" speakingRef={speakingRef} style="bob" jacket="#3A3034" pants="#292326" skin="#F0C4A8" hair="#2A211C" position={[0, 0, 0]} moodRef={moodRef} lookYawRef={lookYawRef} bubbleTex={bubbles.maya} bubbleRef={bMayaRef} bubbleOffset={[-0.36, 2.48, 0.24]} bubbleScale={[1.56, 0.47, 1]} phase={0} />
        </group>
        <group ref={rohanGroupRef} position={[-0.3, 0, -0.4]} rotation={[0, 0.04, 0]}>
          <HumanFigure speakerId="rohan" speakingRef={speakingRef} style="short" jacket="#40383A" inner="#EEE6DC" pants="#292326" skin="#D59D77" hair="#1C1917" glasses position={[0, 0, 0]} moodRef={moodRef} lookYawRef={lookYawRef} bubbleTex={bubbles.rohan} bubbleRef={bRohanRef} bubbleOffset={[0, 2.78, 0.36]} bubbleScale={[1.58, 0.48, 1]} phase={1.3} />
        </group>
        <group ref={kabirGroupRef} position={[1.25, 0, -0.2]} rotation={[0, -0.28, 0]}>
          <HumanFigure speakerId="kabir" speakingRef={speakingRef} style="swept" jacket="#526A85" pants="#292326" skin="#E8B89A" hair="#43291F" position={[0, 0, 0]} moodRef={moodRef} lookYawRef={lookYawRef} bubbleTex={bubbles.kabir} bubbleRef={bKabirRef} bubbleOffset={[0.36, 2.48, 0.24]} bubbleScale={[1.56, 0.47, 1]} phase={2.5} />
        </group>

        {/* 4th — Chill Sam (hidden until he walks in!) */}
        <group ref={guideGroupRef} position={[5.4, 0, 0.18]} visible={false}>
          <HumanFigure speakerId="sam" speakingRef={speakingRef} style="guide" isGuide jacket="#642B38" pants="#292326" skin="#EFC0A2" hair="#292326" position={[0, 0, 0]} moodRef={guideMoodRef} walkRef={walkRef} bubbleTex={bubbles.sam} bubbleRef={bSamRef} bubbleOffset={[0, 2.52, 0.28]} bubbleScale={[1.66, 0.48, 1]} phase={0.7} />
          {/* Follow-up explanation bubbles synced to Evidence, Gate & Version beats */}
          <mesh ref={bSam2Ref} position={[0, 2.52, 0.28]} scale={[1.76, 0.48, 1]} visible={false}>
            <planeGeometry args={[1, 1]} />
            <meshBasicMaterial map={bubbles.sam2} transparent depthTest={false} />
          </mesh>
          <mesh ref={bSam3Ref} position={[0, 2.52, 0.28]} scale={[1.82, 0.48, 1]} visible={false}>
            <planeGeometry args={[1, 1]} />
            <meshBasicMaterial map={bubbles.sam3} transparent depthTest={false} />
          </mesh>
          <mesh ref={bSam4Ref} position={[0, 2.52, 0.28]} scale={[1.82, 0.48, 1]} visible={false}>
            <planeGeometry args={[1, 1]} />
            <meshBasicMaterial map={bubbles.sam4} transparent depthTest={false} />
          </mesh>
        </group>

        {/* Tasteful low-overhead Celebration Sparkles */}
        <CelebrationSparkles activeRef={celebrateVisRef} />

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
        <group ref={safeRef} position={[-1.02, 3.38, -0.1]} visible={false}>
          <mesh><planeGeometry args={[1.72, 0.72]} /><meshBasicMaterial map={cards.safe} transparent /></mesh>
        </group>
        <group ref={holdRef} position={[1.48, 3.38, -0.05]} visible={false}>
          <mesh><planeGeometry args={[1.72, 0.72]} /><meshBasicMaterial map={cards.hold} transparent /></mesh>
        </group>

        {/* Baseline v1 -> v2 (clean side-by-side framing, never clipped or overlapping) */}
        <group ref={v1Ref} position={[0, 3.15, -0.2]} visible={false}>
          <mesh><planeGeometry args={[1.88, 0.76]} /><meshBasicMaterial map={cards.v1} transparent /></mesh>
        </group>
        <group ref={v2Ref} position={[1.08, 3.15, -0.1]} visible={false}>
          <mesh><planeGeometry args={[1.88, 0.76]} /><meshBasicMaterial map={cards.v2} transparent /></mesh>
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
