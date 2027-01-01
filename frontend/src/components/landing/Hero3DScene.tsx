import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { createChibiCharacter } from './createChibiCharacter';

const INK = 0x292326;

function addInkOutline(mesh: THREE.Mesh, scale = 1.06, color = INK) {
  const outlineMat = new THREE.MeshBasicMaterial({ color, side: THREE.BackSide });
  const outline = new THREE.Mesh(mesh.geometry, outlineMat);
  outline.scale.setScalar(scale);
  outline.renderOrder = -1;
  mesh.add(outline);
  return outline;
}

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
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

function createSoftGlowTexture(innerHex: string, midHex: string): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d')!;
  const grad = ctx.createRadialGradient(128, 128, 8, 128, 128, 128);
  grad.addColorStop(0, innerHex);
  grad.addColorStop(0.5, midHex);
  grad.addColorStop(1, 'rgba(246, 240, 232, 0)');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createChatBubbleFaceTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 200;
  const ctx = canvas.getContext('2d')!;

  ctx.fillStyle = '#FCFAF7';
  drawRoundedRect(ctx, 8, 8, 240, 184, 34);
  ctx.fill();

  ctx.lineWidth = 7;
  ctx.strokeStyle = '#292326';
  drawRoundedRect(ctx, 8, 8, 240, 184, 34);
  ctx.stroke();

  // Warm amber badge circle with "?"
  ctx.fillStyle = '#F8EFE4';
  ctx.beginPath();
  ctx.arc(62, 62, 26, 0, Math.PI * 2);
  ctx.fill();
  ctx.lineWidth = 4;
  ctx.strokeStyle = '#B77932';
  ctx.stroke();
  ctx.fillStyle = '#8F5D22';
  ctx.font = '800 32px Inter, system-ui, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText('?', 62, 64);

  // Friendly chat lines (no technical text, pure visual storytelling)
  ctx.fillStyle = '#D9BFA5';
  drawRoundedRect(ctx, 102, 46, 114, 14, 7);
  ctx.fill();
  ctx.fillStyle = '#E6DDD4';
  drawRoundedRect(ctx, 102, 70, 82, 12, 6);
  ctx.fill();

  ctx.fillStyle = '#E6DDD4';
  drawRoundedRect(ctx, 38, 110, 178, 14, 7);
  ctx.fill();
  ctx.fillStyle = '#F8EFE4';
  drawRoundedRect(ctx, 38, 136, 128, 16, 8);
  ctx.fill();
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = '#B77932';
  drawRoundedRect(ctx, 38, 136, 128, 16, 8);
  ctx.stroke();

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createPlanCardFaceTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 310;
  const ctx = canvas.getContext('2d')!;

  ctx.fillStyle = '#FCFAF7';
  drawRoundedRect(ctx, 8, 8, 240, 294, 30);
  ctx.fill();

  ctx.lineWidth = 7;
  ctx.strokeStyle = '#292326';
  drawRoundedRect(ctx, 8, 8, 240, 294, 30);
  ctx.stroke();

  // Signature Oxblood top header bar
  ctx.fillStyle = '#642B38';
  drawRoundedRect(ctx, 22, 22, 212, 46, 16);
  ctx.fill();
  ctx.fillStyle = '#FCFAF7';
  ctx.font = '700 22px Inter, system-ui, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText('CLEAR PLAN', 128, 46);

  // Three clean green checklist rows
  const rowYs = [104, 166, 228];
  const barWidths = [122, 100, 112];
  rowYs.forEach((ry, i) => {
    ctx.fillStyle = '#EAF3EE';
    ctx.beginPath();
    ctx.arc(58, ry, 20, 0, Math.PI * 2);
    ctx.fill();
    ctx.lineWidth = 4;
    ctx.strokeStyle = '#28734E';
    ctx.stroke();

    // Checkmark
    ctx.beginPath();
    ctx.moveTo(49, ry + 1);
    ctx.lineTo(56, ry + 8);
    ctx.lineTo(68, ry - 7);
    ctx.strokeStyle = '#28734E';
    ctx.lineWidth = 4.5;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.stroke();

    // Clean task bar
    ctx.fillStyle = i === 0 ? '#292326' : '#8E8180';
    drawRoundedRect(ctx, 92, ry - 8, barWidths[i], 14, 7);
    ctx.fill();
    ctx.fillStyle = '#E6DDD4';
    drawRoundedRect(ctx, 92, ry + 12, barWidths[i] * 0.65, 8, 4);
    ctx.fill();
  });

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export function Hero3DScene() {
  const containerRef = useRef<HTMLDivElement>(null);
  const [webglUnavailable, setWebglUnavailable] = useState(false);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: 'high-performance',
      });
    } catch {
      setWebglUnavailable(true);
      return;
    }

    let width = container.clientWidth || 520;
    let height = container.clientHeight || 480;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 45);
    camera.position.set(0, 1.32, 6.75);
    camera.lookAt(0, 0.94, 0);

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.setSize(width, height);
    container.appendChild(renderer.domElement);

    // Warm editorial studio lighting matching ScopePilot palette
    const hemi = new THREE.HemisphereLight(0xfcfaf7, 0xd9bfa5, 1.55);
    scene.add(hemi);

    const keyLight = new THREE.DirectionalLight(0xfffaf2, 1.45);
    keyLight.position.set(3.5, 6.5, 5.5);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0xd9bfa5, 0.78);
    rimLight.position.set(-4.5, 3.2, -3.5);
    scene.add(rimLight);

    const accentPoint = new THREE.PointLight(0x873f4c, 0.65, 10, 1.8);
    accentPoint.position.set(2.1, 1.9, 2.6);
    scene.add(accentPoint);

    // Root diorama that responds smoothly to cursor parallax
    const diorama = new THREE.Group();
    scene.add(diorama);

    // Update scale gracefully for narrow/wide viewports
    const applyResponsiveScale = (w: number, h: number) => {
      const aspect = w / Math.max(1, h);
      const scale = aspect < 0.9 ? 0.78 : aspect < 1.05 ? 0.88 : 1.0;
      diorama.scale.setScalar(scale);
      camera.position.z = aspect < 0.9 ? 7.5 : 6.75;
    };
    applyResponsiveScale(width, height);

    // Soft backdrop radial glow disc behind the character
    const backdropGlowTex = createSoftGlowTexture('rgba(217, 191, 165, 0.42)', 'rgba(135, 63, 76, 0.12)');
    const backdropGlow = new THREE.Mesh(
      new THREE.PlaneGeometry(5.6, 5.6),
      new THREE.MeshBasicMaterial({ map: backdropGlowTex, transparent: true, depthWrite: false }),
    );
    backdropGlow.position.set(0, 1.15, -1.6);
    backdropGlow.visible = false;
    diorama.add(backdropGlow);

    // Soft contact shadow directly under the pedestal
    const shadowTex = createSoftGlowTexture('rgba(41, 35, 38, 0.24)', 'rgba(41, 35, 38, 0.08)');
    const floorShadow = new THREE.Mesh(
      new THREE.PlaneGeometry(3.8, 2.1),
      new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }),
    );
    floorShadow.rotation.x = -Math.PI / 2;
    floorShadow.position.set(0, -0.44, 0);
    diorama.add(floorShadow);

    // Sculpted 3-tier studio pedestal
    const pedestal = new THREE.Group();
    diorama.add(pedestal);

    const baseTier = new THREE.Mesh(
      new THREE.CylinderGeometry(1.18, 1.32, 0.18, 40),
      new THREE.MeshStandardMaterial({ color: 0x292326, roughness: 0.42, metalness: 0.15 }),
    );
    baseTier.position.y = -0.25;
    addInkOutline(baseTier, 1.028);
    pedestal.add(baseTier);

    const midTier = new THREE.Mesh(
      new THREE.CylinderGeometry(1.06, 1.12, 0.12, 40),
      new THREE.MeshStandardMaterial({ color: 0x642b38, roughness: 0.45, metalness: 0.08 }),
    );
    midTier.position.y = -0.11;
    addInkOutline(midTier, 1.025);
    pedestal.add(midTier);

    const deckTier = new THREE.Mesh(
      new THREE.CylinderGeometry(0.98, 1.02, 0.08, 40),
      new THREE.MeshStandardMaterial({ color: 0xfcfaf7, roughness: 0.55, metalness: 0.04 }),
    );
    deckTier.position.y = -0.02;
    addInkOutline(deckTier, 1.025);
    pedestal.add(deckTier);

    const goldRing = new THREE.Mesh(
      new THREE.TorusGeometry(1.04, 0.028, 12, 48),
      new THREE.MeshStandardMaterial({ color: 0xd9bfa5, roughness: 0.3, metalness: 0.58 }),
    );
    goldRing.rotation.x = Math.PI / 2;
    goldRing.position.y = -0.04;
    pedestal.add(goldRing);

    // Star Japanese chibi cartoon character (Yuzu — strictly ScopePilot palette, zero Japanese text!)
    const mascot = createChibiCharacter('yuzu');
    mascot.root.position.set(0, 0.01, 0.04);
    mascot.root.scale.setScalar(1.08);
    diorama.add(mascot.root);

    // Double tilted 3D orbital halo rings + traveling champagne pearl beads
    const orbitGroupA = new THREE.Group();
    orbitGroupA.position.set(0, 1.02, -0.05);
    orbitGroupA.rotation.set(1.26, 0.25, -0.24);
    const orbitRingA = new THREE.Mesh(
      new THREE.TorusGeometry(1.88, 0.018, 10, 80),
      new THREE.MeshStandardMaterial({ color: 0xd9bfa5, roughness: 0.28, metalness: 0.52, transparent: true, opacity: 0.82 }),
    );
    orbitGroupA.add(orbitRingA);
    const pearlA = new THREE.Mesh(
      new THREE.SphereGeometry(0.085, 16, 16),
      new THREE.MeshStandardMaterial({ color: 0x642b38, emissive: 0x642b38, emissiveIntensity: 0.32, roughness: 0.3 }),
    );
    pearlA.position.set(1.88, 0, 0);
    addInkOutline(pearlA, 1.1);
    orbitGroupA.add(pearlA);
    const pearlA2 = new THREE.Mesh(
      new THREE.SphereGeometry(0.065, 14, 14),
      new THREE.MeshStandardMaterial({ color: 0x28734e, emissive: 0x28734e, emissiveIntensity: 0.25, roughness: 0.3 }),
    );
    pearlA2.position.set(-1.88, 0, 0);
    addInkOutline(pearlA2, 1.1);
    orbitGroupA.add(pearlA2);
    diorama.add(orbitGroupA);

    const orbitGroupB = new THREE.Group();
    orbitGroupB.position.set(0, 1.06, -0.1);
    orbitGroupB.rotation.set(1.38, -0.34, 0.3);
    const orbitRingB = new THREE.Mesh(
      new THREE.TorusGeometry(2.24, 0.01, 8, 90),
      new THREE.MeshBasicMaterial({ color: 0x642b38, transparent: true, opacity: 0.24 }),
    );
    orbitGroupB.add(orbitRingB);
    diorama.add(orbitGroupB);

    // 3D FIGURE 1 (Left-Mid): Floating Client Message Chat Bubble Tile
    const chatGroup = new THREE.Group();
    chatGroup.position.set(-1.74, 1.46, 0.42);
    chatGroup.rotation.set(0.06, 0.32, -0.09);
    const chatTex = createChatBubbleFaceTexture();
    const chatMats = [
      new THREE.MeshStandardMaterial({ color: 0xeee6dc, roughness: 0.55 }),
      new THREE.MeshStandardMaterial({ color: 0xeee6dc, roughness: 0.55 }),
      new THREE.MeshStandardMaterial({ color: 0xfcfaf7, roughness: 0.5 }),
      new THREE.MeshStandardMaterial({ color: 0xd9bfa5, roughness: 0.5 }),
      new THREE.MeshBasicMaterial({ map: chatTex }),
      new THREE.MeshStandardMaterial({ color: 0xf6f0e8, roughness: 0.55 }),
    ];
    const chatBody = new THREE.Mesh(new THREE.BoxGeometry(0.94, 0.72, 0.14), chatMats);
    addInkOutline(chatBody, 1.04);
    chatGroup.add(chatBody);

    // Cute speech bubble tail cone at bottom-right
    const tail = new THREE.Mesh(
      new THREE.ConeGeometry(0.11, 0.22, 4),
      new THREE.MeshStandardMaterial({ color: 0xfcfaf7, roughness: 0.5 }),
    );
    tail.position.set(0.24, -0.4, 0);
    tail.rotation.set(0, Math.PI / 4, -2.55);
    addInkOutline(tail, 1.09);
    chatGroup.add(tail);
    diorama.add(chatGroup);

    // 3D FIGURE 2 (Right-Top): Floating Clear Plan Checklist Card
    const planGroup = new THREE.Group();
    planGroup.position.set(1.74, 1.56, 0.34);
    planGroup.rotation.set(-0.04, -0.34, 0.08);
    const planTex = createPlanCardFaceTexture();
    const planMats = [
      new THREE.MeshStandardMaterial({ color: 0xeee6dc, roughness: 0.5 }),
      new THREE.MeshStandardMaterial({ color: 0xeee6dc, roughness: 0.5 }),
      new THREE.MeshStandardMaterial({ color: 0x642b38, roughness: 0.45 }),
      new THREE.MeshStandardMaterial({ color: 0xd9bfa5, roughness: 0.5 }),
      new THREE.MeshBasicMaterial({ map: planTex }),
      new THREE.MeshStandardMaterial({ color: 0xf6f0e8, roughness: 0.55 }),
    ];
    const planBody = new THREE.Mesh(new THREE.BoxGeometry(0.84, 1.02, 0.12), planMats);
    addInkOutline(planBody, 1.04);
    planGroup.add(planBody);

    // Subtle champagne clip tab on top of checklist folio
    const clipTab = new THREE.Mesh(
      new THREE.BoxGeometry(0.32, 0.1, 0.15),
      new THREE.MeshStandardMaterial({ color: 0xd9bfa5, metalness: 0.5, roughness: 0.3 }),
    );
    clipTab.position.set(0, 0.52, 0.01);
    addInkOutline(clipTab, 1.08);
    planGroup.add(clipTab);
    diorama.add(planGroup);

    // 3D FIGURE 3 (Right-Low): Spinning Decision Compass Gyroscope
    const compassGroup = new THREE.Group();
    compassGroup.position.set(1.48, 0.42, 0.62);
    const outerGyro = new THREE.Mesh(
      new THREE.TorusGeometry(0.32, 0.048, 12, 32),
      new THREE.MeshStandardMaterial({ color: 0x642b38, roughness: 0.38, metalness: 0.2 }),
    );
    addInkOutline(outerGyro, 1.08);
    compassGroup.add(outerGyro);

    const innerGyro = new THREE.Mesh(
      new THREE.TorusGeometry(0.21, 0.032, 10, 28),
      new THREE.MeshStandardMaterial({ color: 0xd9bfa5, roughness: 0.28, metalness: 0.6 }),
    );
    innerGyro.rotation.x = Math.PI / 2.4;
    compassGroup.add(innerGyro);

    const coreGem = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.115, 0),
      new THREE.MeshStandardMaterial({
        color: 0x28734e,
        emissive: 0x1b4d34,
        emissiveIntensity: 0.35,
        roughness: 0.22,
        metalness: 0.18,
      }),
    );
    addInkOutline(coreGem, 1.09);
    compassGroup.add(coreGem);
    diorama.add(compassGroup);

    // 3D FIGURE 4 (Left-Low): Tactile Stacked Scope Building Blocks
    const blocksGroup = new THREE.Group();
    blocksGroup.position.set(-1.54, 0.36, 0.58);
    blocksGroup.rotation.set(0.18, 0.48, 0.08);
    const blockSpecs = [
      { pos: [0, -0.18, 0] as [number, number, number], size: [0.48, 0.16, 0.48] as [number, number, number], color: 0x642b38 },
      { pos: [0.05, 0.02, 0] as [number, number, number], size: [0.4, 0.16, 0.4] as [number, number, number], color: 0xd9bfa5 },
      { pos: [-0.04, 0.22, 0.02] as [number, number, number], size: [0.3, 0.16, 0.3] as [number, number, number], color: 0xfcfaf7 },
    ];
    const blockMeshes = blockSpecs.map((spec) => {
      const m = new THREE.Mesh(
        new THREE.BoxGeometry(...spec.size),
        new THREE.MeshStandardMaterial({ color: spec.color, roughness: 0.48, metalness: 0.05 }),
      );
      m.position.set(...spec.pos);
      addInkOutline(m, 1.07);
      blocksGroup.add(m);
      return m;
    });
    diorama.add(blocksGroup);

    // Subtle floating 3D geometric accents (warm pearls & diamonds)
    const accentGroup = new THREE.Group();
    const accentSpecs = [
      { geo: new THREE.OctahedronGeometry(0.1, 0), pos: [-1.15, 2.32, -0.25], color: 0xd9bfa5 },
      { geo: new THREE.OctahedronGeometry(0.085, 0), pos: [1.08, 2.42, -0.18], color: 0x28734e },
      { geo: new THREE.SphereGeometry(0.07, 14, 14), pos: [-0.62, 2.66, 0.1], color: 0x873f4c },
      { geo: new THREE.SphereGeometry(0.06, 14, 14), pos: [0.68, 2.15, 0.45], color: 0xd9bfa5 },
      { geo: new THREE.TorusGeometry(0.11, 0.028, 10, 20), pos: [-2.12, 0.9, -0.4], color: 0xb77932 },
    ];
    const accentMeshes = accentSpecs.map((a) => {
      const m = new THREE.Mesh(
        a.geo,
        new THREE.MeshStandardMaterial({ color: a.color, roughness: 0.34, metalness: 0.25 }),
      );
      m.position.set(a.pos[0], a.pos[1], a.pos[2]);
      addInkOutline(m, 1.09);
      accentGroup.add(m);
      return m;
    });
    diorama.add(accentGroup);

    // Soft floating 3D sparkles / dust motes
    const moteCount = 34;
    const motePositions = new Float32Array(moteCount * 3);
    const moteBaseY = new Float32Array(moteCount);
    const moteSpeeds = new Float32Array(moteCount);
    for (let i = 0; i < moteCount; i++) {
      const angle = (i / moteCount) * Math.PI * 2 + (i % 5) * 0.4;
      const radius = 1.25 + ((i * 37) % 100) / 72;
      motePositions[i * 3] = Math.cos(angle) * radius;
      moteBaseY[i] = -0.1 + ((i * 53) % 100) / 36;
      motePositions[i * 3 + 1] = moteBaseY[i];
      motePositions[i * 3 + 2] = Math.sin(angle) * radius * 0.65 - 0.1;
      moteSpeeds[i] = 0.45 + ((i * 19) % 10) * 0.08;
    }
    const moteGeo = new THREE.BufferGeometry();
    moteGeo.setAttribute('position', new THREE.BufferAttribute(motePositions, 3));
    const moteMat = new THREE.PointsMaterial({
      color: 0xd9bfa5,
      size: 0.085,
      transparent: true,
      opacity: 0.85,
      sizeAttenuation: true,
    });
    const motes = new THREE.Points(moteGeo, moteMat);
    diorama.add(motes);

    // Interactive pointer tracking + click/hover excited wave burst
    let pointerX = 0;
    let pointerY = 0;
    let isHovered = false;
    let waveBoostTimer = 1.6; // Friendly welcome wave right on load!

    const onPointerMove = (e: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      const ny = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      pointerX = Math.max(-1, Math.min(1, nx));
      pointerY = Math.max(-1, Math.min(1, ny));
    };

    const onPointerEnter = () => {
      isHovered = true;
    };

    const onPointerLeave = () => {
      isHovered = false;
      pointerX = 0;
      pointerY = 0;
    };

    const onPointerDown = () => {
      waveBoostTimer = 2.0;
    };

    renderer.domElement.addEventListener('pointermove', onPointerMove, { passive: true });
    renderer.domElement.addEventListener('pointerenter', onPointerEnter);
    renderer.domElement.addEventListener('pointerleave', onPointerLeave);
    renderer.domElement.addEventListener('pointerdown', onPointerDown);

    const onResize = () => {
      if (!container) return;
      width = container.clientWidth || 520;
      height = container.clientHeight || 480;
      camera.aspect = width / height;
      applyResponsiveScale(width, height);
      camera.updateProjectionMatrix();
      renderer.setSize(width, height);
    };
    window.addEventListener('resize', onResize);

    // Pause WebGL render loop automatically when scrolled below the hero fold
    let isVisible = true;
    const observer =
      typeof IntersectionObserver !== 'undefined'
        ? new IntersectionObserver(
          ([entry]) => {
            isVisible = entry.isIntersecting;
          },
          { threshold: 0.02 },
        )
        : null;
    observer?.observe(container);

    let rafId = 0;
    let simTime = 0;
    let lastNow = performance.now();

    const animate = (now: number) => {
      rafId = requestAnimationFrame(animate);
      const dt = Math.min((now - lastNow) / 1000, 0.05);
      lastNow = now;

      if (!isVisible) return;

      const motionScale = prefersReduced ? 0.15 : 1;
      simTime += dt * motionScale;

      if (waveBoostTimer > 0) waveBoostTimer = Math.max(0, waveBoostTimer - dt);
      const shouldWave = !prefersReduced && (isHovered || waveBoostTimer > 0);

      // Gentle cursor-follow diorama tilt
      diorama.rotation.y = THREE.MathUtils.damp(diorama.rotation.y, pointerX * 0.22 + Math.sin(simTime * 0.45) * 0.06, 4.2, dt);
      diorama.rotation.x = THREE.MathUtils.damp(diorama.rotation.x, -pointerY * 0.08, 4.2, dt);

      // Cute Japanese chibi mascot tracking, blinking, waving & happy hover hop
      const hopTarget = shouldWave && !prefersReduced ? Math.abs(Math.sin(simTime * 5.2)) * 0.11 : 0;
      mascot.root.position.y = THREE.MathUtils.damp(mascot.root.position.y, 0.01 + hopTarget, 8, dt);
      mascot.update(simTime, {
        lookX: pointerX * 1.15,
        lookY: pointerY * 0.9,
        active: shouldWave,
        wave: shouldWave,
        paused: prefersReduced,
      });

      // Orbit rings & traveling pearls
      const orbitSpeed = shouldWave ? 1.05 : 0.48;
      orbitGroupA.rotation.z = simTime * orbitSpeed;
      orbitGroupB.rotation.z = -simTime * (orbitSpeed * 0.45);

      // 3D floating figures gentle independent choreography
      chatGroup.position.y = 1.46 + Math.sin(simTime * 1.35 + 0.4) * 0.12;
      chatGroup.rotation.y = 0.32 + Math.sin(simTime * 0.9) * 0.12;
      chatGroup.rotation.z = -0.09 + Math.cos(simTime * 1.1) * 0.04;

      planGroup.position.y = 1.56 + Math.sin(simTime * 1.25 + 2.0) * 0.13;
      planGroup.rotation.y = -0.34 + Math.cos(simTime * 0.85) * 0.12;
      planGroup.rotation.z = 0.08 + Math.sin(simTime * 1.0) * 0.04;

      compassGroup.position.y = 0.42 + Math.sin(simTime * 1.6 + 1.2) * 0.09;
      outerGyro.rotation.y = simTime * 0.9;
      outerGyro.rotation.x = Math.sin(simTime * 0.7) * 0.35;
      innerGyro.rotation.z = -simTime * 1.5;
      coreGem.rotation.y = simTime * 1.8;
      coreGem.rotation.x = simTime * 0.9;

      // Stacked building blocks softly breathe apart and stack back neatly
      blocksGroup.position.y = 0.36 + Math.sin(simTime * 1.4 + 3.1) * 0.09;
      blocksGroup.rotation.y = 0.48 + Math.sin(simTime * 0.65) * 0.16;
      const spread = (Math.sin(simTime * 1.5) * 0.5 + 0.5) * 0.045;
      blockMeshes[0].position.y = -0.18 - spread;
      blockMeshes[1].position.y = 0.02;
      blockMeshes[2].position.y = 0.22 + spread * 1.3;

      // Geometric accent charms
      accentMeshes.forEach((m, i) => {
        m.position.y = accentSpecs[i].pos[1] + Math.sin(simTime * (1.2 + i * 0.2) + i * 1.3) * 0.09;
        m.rotation.y = simTime * (0.7 + i * 0.15);
        m.rotation.x = simTime * (0.4 + i * 0.1);
      });

      // Gently drifting sparkles
      const posAttr = moteGeo.getAttribute('position') as THREE.BufferAttribute;
      for (let i = 0; i < moteCount; i++) {
        posAttr.setY(i, moteBaseY[i] + Math.sin(simTime * moteSpeeds[i] + i) * 0.16);
      }
      posAttr.needsUpdate = true;
      motes.rotation.y = simTime * 0.08;

      renderer.render(scene, camera);
    };

    rafId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(rafId);
      observer?.disconnect();
      renderer.domElement.removeEventListener('pointermove', onPointerMove);
      renderer.domElement.removeEventListener('pointerenter', onPointerEnter);
      renderer.domElement.removeEventListener('pointerleave', onPointerLeave);
      renderer.domElement.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('resize', onResize);

      mascot.dispose();
      backdropGlowTex.dispose();
      shadowTex.dispose();
      chatTex.dispose();
      planTex.dispose();

      scene.traverse((obj) => {
        if (obj instanceof THREE.Mesh || obj instanceof THREE.Points) {
          obj.geometry.dispose();
          const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
          mats.forEach((mat) => mat.dispose());
        }
      });

      renderer.dispose();
      if (renderer.domElement.parentElement === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  if (webglUnavailable) {
    return (
      <div className="w-full h-full flex items-center justify-center p-6">
        <div className="paper-card crop-frame rounded-3xl p-8 text-center max-w-sm">
          <span className="crop-corner-bl" aria-hidden="true" />
          <span className="crop-corner-br" aria-hidden="true" />
          <img
            src="/scopepilot-logo.jpg"
            alt="ScopePilot"
            className="h-14 w-auto mx-auto object-contain mix-blend-multiply"
          />
          <p className="mt-3 text-sm text-ink-muted">
            Interactive 3D character preview is unavailable in this browser.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="w-full h-full cursor-pointer select-none"
      role="img"
      aria-label="Animated 3D studio scene with the ScopePilot mascot waving beside floating message, checklist, and compass figures"
    />
  );
}
