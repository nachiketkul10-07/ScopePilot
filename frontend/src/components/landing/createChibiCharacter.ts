import * as THREE from 'three';

export type MascotId = 'mochi' | 'kumo' | 'sora' | 'yuzu';

export interface ChibiRig {
  id: MascotId;
  name: string;
  roleLabel: string;
  accentHex: string;
  root: THREE.Group;
  head: THREE.Group;
  leftArm: THREE.Group;
  rightArm: THREE.Group;
  propGroup: THREE.Group;
  eyelids: THREE.Mesh[];
  update: (
    elapsed: number,
    opts?: { lookX?: number; lookY?: number; active?: boolean; wave?: boolean; paused?: boolean },
  ) => void;
  dispose: () => void;
}

// ScopePilot brand palette ink outline (Deep Charcoal)
const INK_COLOR = 0x292326;

function toonMat(
  color: number | string,
  opts?: { roughness?: number; metalness?: number; emissive?: number | string; emissiveIntensity?: number },
) {
  return new THREE.MeshStandardMaterial({
    color,
    roughness: opts?.roughness ?? 0.52,
    metalness: opts?.metalness ?? 0.04,
    emissive: opts?.emissive ?? 0x000000,
    emissiveIntensity: opts?.emissiveIntensity ?? 0,
  });
}

function addOutline(mesh: THREE.Mesh, thickness = 1.045, color = INK_COLOR) {
  const mat = new THREE.MeshBasicMaterial({
    color,
    side: THREE.BackSide,
  });
  const outline = new THREE.Mesh(mesh.geometry, mat);
  outline.scale.setScalar(thickness);
  outline.renderOrder = -1;
  mesh.add(outline);
  return outline;
}

function createPillTextTexture(text: string, bg: string, fg: string): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext('2d')!;
  ctx.clearRect(0, 0, 128, 128);
  ctx.fillStyle = bg;
  ctx.beginPath();
  ctx.roundRect(14, 14, 100, 100, 32);
  ctx.fill();
  ctx.lineWidth = 6;
  ctx.strokeStyle = '#292326';
  ctx.stroke();
  ctx.fillStyle = fg;
  ctx.font = 'bold 64px Inter, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, 64, 68);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

interface MascotPalette {
  name: string;
  roleLabel: string;
  accentHex: string;
  skin: number;
  hair: number;
  body: number;
  trim: number;
  shoe: number;
  cheek: number;
}

// Strictly mapped to ScopePilot's Oxblood / Burgundy / Champagne / Warm Ivory / Deep Charcoal / Status palette
const PALETTES: Record<MascotId, MascotPalette> = {
  mochi: {
    name: 'Mochi',
    roleLabel: 'Intake Scout',
    accentHex: '#28734E', // Confirmed
    skin: 0xf6dfd0,
    hair: 0x292326, // Deep Charcoal
    body: 0xeee6dc, // Cream
    trim: 0x28734e, // Confirmed
    shoe: 0x292326,
    cheek: 0xe69a97,
  },
  kumo: {
    name: 'Komo',
    roleLabel: 'Evidence Detective',
    accentHex: '#B77932', // Unclear / Amber
    skin: 0xf2d5be,
    hair: 0x40383a, // Graphite
    body: 0xf6f0e8, // Warm Ivory
    trim: 0xb77932, // Needs clarification
    shoe: 0x3a3034,
    cheek: 0xe69a97,
  },
  sora: {
    name: 'Sora',
    roleLabel: 'Decision Architect',
    accentHex: '#526A85', // Information Slate
    skin: 0xeccbb2,
    hair: 0x292326,
    body: 0x526a85, // Info Slate
    trim: 0xd9bfa5, // Champagne
    shoe: 0x292326,
    cheek: 0xe69a97,
  },
  yuzu: {
    name: 'Yuzu',
    roleLabel: 'Scope Keeper',
    accentHex: '#642B38', // Signature Oxblood
    skin: 0xf5dcc8,
    hair: 0x38272d,
    body: 0x642b38, // Oxblood
    trim: 0xd9bfa5, // Champagne
    shoe: 0x211b1f,
    cheek: 0xe69a97,
  },
};

export function createChibiCharacter(id: MascotId): ChibiRig {
  const pal = PALETTES[id];
  const root = new THREE.Group();
  root.name = `chibi-${id}`;

  const skinMat = toonMat(pal.skin, { roughness: 0.6 });
  const hairMat = toonMat(pal.hair, { roughness: 0.45 });
  const bodyMat = toonMat(pal.body, { roughness: 0.56 });
  const trimMat = toonMat(pal.trim, { roughness: 0.48 });
  const shoeMat = toonMat(pal.shoe, { roughness: 0.46 });
  const cheekMat = new THREE.MeshBasicMaterial({ color: pal.cheek, transparent: true, opacity: 0.58 });
  const eyeDarkMat = new THREE.MeshStandardMaterial({ color: 0x292326, roughness: 0.14, metalness: 0.08 });
  const whiteMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const mouthMat = new THREE.MeshBasicMaterial({ color: 0x873f4c });

  const bodyGroup = new THREE.Group();
  root.add(bodyGroup);

  // Cute stubby feet/shoes
  const footGeo = new THREE.SphereGeometry(0.145, 16, 12);
  const leftFoot = new THREE.Mesh(footGeo, shoeMat);
  leftFoot.scale.set(1.0, 0.62, 1.35);
  leftFoot.position.set(-0.17, 0.09, 0.05);
  addOutline(leftFoot, 1.07);
  bodyGroup.add(leftFoot);

  const rightFoot = new THREE.Mesh(footGeo, shoeMat);
  rightFoot.scale.set(1.0, 0.62, 1.35);
  rightFoot.position.set(0.17, 0.09, 0.05);
  addOutline(rightFoot, 1.07);
  bodyGroup.add(rightFoot);

  // Rounded chibi bell-shaped hoodie/coat
  const torso = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.41, 0.62, 24), bodyMat);
  torso.position.y = 0.43;
  addOutline(torso, 1.045);
  bodyGroup.add(torso);

  // Collar / scarf ring
  const collar = new THREE.Mesh(new THREE.TorusGeometry(0.285, 0.068, 12, 28), trimMat);
  collar.rotation.x = Math.PI / 2;
  collar.position.y = 0.72;
  addOutline(collar, 1.06);
  bodyGroup.add(collar);

  // Center badge button
  const button = new THREE.Mesh(new THREE.SphereGeometry(0.05, 12, 12), trimMat);
  button.position.set(0, 0.5, 0.35);
  button.scale.set(1, 1, 0.45);
  bodyGroup.add(button);

  // Arms
  const makeArm = (side: -1 | 1) => {
    const pivot = new THREE.Group();
    pivot.position.set(side * 0.35, 0.64, 0);
    const sleeve = new THREE.Mesh(new THREE.CapsuleGeometry(0.095, 0.22, 8, 14), bodyMat);
    sleeve.position.set(side * 0.04, -0.14, 0.04);
    sleeve.rotation.z = side * 0.28;
    addOutline(sleeve, 1.065);
    pivot.add(sleeve);

    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.09, 14, 14), skinMat);
    hand.position.set(side * 0.09, -0.29, 0.07);
    addOutline(hand, 1.07);
    pivot.add(hand);

    bodyGroup.add(pivot);
    return pivot;
  };

  const leftArm = makeArm(-1);
  const rightArm = makeArm(1);

  // Big adorable Chibi Head
  const head = new THREE.Group();
  head.position.y = 1.24;
  bodyGroup.add(head);

  const headMesh = new THREE.Mesh(new THREE.SphereGeometry(0.56, 30, 24), skinMat);
  headMesh.scale.set(1.09, 0.96, 1.0);
  addOutline(headMesh, 1.04);
  head.add(headMesh);

  // Cute ears
  const earGeo = new THREE.SphereGeometry(0.11, 14, 12);
  for (const side of [-1, 1] as const) {
    const ear = new THREE.Mesh(earGeo, skinMat);
    ear.position.set(side * 0.6, -0.02, -0.02);
    ear.scale.set(0.65, 1, 0.72);
    addOutline(ear, 1.08);
    head.add(ear);
  }

  // Expressive anime eyes + catchlights + blinking eyelids
  const eyelids: THREE.Mesh[] = [];
  for (const side of [-1, 1] as const) {
    const eyeGroup = new THREE.Group();
    eyeGroup.position.set(side * 0.22, -0.02, 0.515);

    const iris = new THREE.Mesh(new THREE.SphereGeometry(0.088, 16, 16), eyeDarkMat);
    iris.scale.set(0.88, 1.18, 0.42);
    eyeGroup.add(iris);

    const sparkle1 = new THREE.Mesh(new THREE.SphereGeometry(0.028, 10, 10), whiteMat);
    sparkle1.position.set(-0.022 * side + (side < 0 ? 0.01 : 0.0), 0.036, 0.032);
    eyeGroup.add(sparkle1);

    const sparkle2 = new THREE.Mesh(new THREE.SphereGeometry(0.013, 8, 8), whiteMat);
    sparkle2.position.set(0.024, -0.032, 0.032);
    eyeGroup.add(sparkle2);

    const lid = new THREE.Mesh(new THREE.SphereGeometry(0.095, 14, 10), skinMat);
    lid.scale.set(0.96, 1.24, 0.5);
    lid.position.set(0, 0.02, 0.012);
    lid.visible = false;
    eyeGroup.add(lid);
    eyelids.push(lid);

    const brow = new THREE.Mesh(new THREE.CapsuleGeometry(0.016, 0.085, 6, 8), hairMat);
    brow.rotation.z = Math.PI / 2 - side * 0.14;
    brow.position.set(0, 0.145, -0.015);
    eyeGroup.add(brow);

    head.add(eyeGroup);

    const cheek = new THREE.Mesh(new THREE.SphereGeometry(0.072, 12, 10), cheekMat);
    cheek.scale.set(1.25, 0.65, 0.25);
    cheek.position.set(side * 0.34, -0.14, 0.45);
    cheek.rotation.y = side * 0.42;
    head.add(cheek);
  }

  // Smiling mouth arc
  const mouth = new THREE.Mesh(new THREE.TorusGeometry(0.055, 0.012, 8, 16, Math.PI), mouthMat);
  mouth.rotation.z = Math.PI;
  mouth.position.set(0, -0.145, 0.528);
  head.add(mouth);

  // Hair cap dome + side bangs + front fringe
  const hairCap = new THREE.Mesh(
    new THREE.SphereGeometry(0.585, 28, 20, 0, Math.PI * 2, 0, Math.PI * 0.58),
    hairMat,
  );
  hairCap.scale.set(1.11, 1.0, 1.06);
  hairCap.rotation.x = -0.16;
  hairCap.position.y = 0.05;
  addOutline(hairCap, 1.042);
  head.add(hairCap);

  for (const side of [-1, 1] as const) {
    const bang = new THREE.Mesh(new THREE.CapsuleGeometry(0.095, 0.26, 8, 10), hairMat);
    bang.position.set(side * 0.5, -0.02, 0.2);
    bang.rotation.z = side * 0.22;
    bang.rotation.x = 0.14;
    addOutline(bang, 1.055);
    head.add(bang);
  }

  for (let i = -2; i <= 2; i++) {
    const lock = new THREE.Mesh(new THREE.ConeGeometry(0.11, 0.28, 10), hairMat);
    lock.position.set(i * 0.145, 0.26 + Math.abs(i) * 0.02, 0.45 - Math.abs(i) * 0.04);
    lock.rotation.x = 2.95;
    lock.rotation.z = i * 0.12;
    head.add(lock);
  }

  // Signature headgear & held prop (strictly ScopePilot palette!)
  const propGroup = new THREE.Group();
  root.add(propGroup);

  if (id === 'mochi') {
    const beret = new THREE.Mesh(new THREE.CylinderGeometry(0.46, 0.34, 0.16, 24), trimMat);
    beret.position.set(-0.08, 0.57, -0.04);
    beret.rotation.z = 0.24;
    addOutline(beret, 1.05);
    head.add(beret);

    const beretStem = new THREE.Mesh(new THREE.SphereGeometry(0.055, 10, 10), trimMat);
    beretStem.position.set(-0.12, 0.67, -0.04);
    head.add(beretStem);

    const glassMat = toonMat(0xd9bfa5, { roughness: 0.25, metalness: 0.6 });
    for (const side of [-1, 1] as const) {
      const rim = new THREE.Mesh(new THREE.TorusGeometry(0.12, 0.014, 8, 22), glassMat);
      rim.position.set(side * 0.22, -0.02, 0.56);
      head.add(rim);
    }
    const bridge = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, 0.18, 6), glassMat);
    bridge.rotation.z = Math.PI / 2;
    bridge.position.set(0, -0.01, 0.56);
    head.add(bridge);

    const board = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.4, 0.04), toonMat(0x873f4c));
    board.position.set(0.56, 0.52, 0.32);
    board.rotation.set(-0.15, -0.35, -0.1);
    addOutline(board, 1.06);
    propGroup.add(board);

    const checkTex = createPillTextTexture('✓', '#EAF3EE', '#28734E');
    const paper = new THREE.Mesh(
      new THREE.PlaneGeometry(0.25, 0.31),
      new THREE.MeshBasicMaterial({ map: checkTex, transparent: true }),
    );
    paper.position.set(0.56, 0.52, 0.348);
    paper.rotation.set(-0.15, -0.35, -0.1);
    propGroup.add(paper);
  } else if (id === 'kumo') {
    const scarfTail = new THREE.Mesh(new THREE.CapsuleGeometry(0.06, 0.24, 6, 10), toonMat(0x873f4c));
    scarfTail.position.set(0.22, 0.6, 0.28);
    scarfTail.rotation.z = 0.42;
    scarfTail.rotation.x = -0.3;
    addOutline(scarfTail, 1.07);
    bodyGroup.add(scarfTail);

    const tuft = new THREE.Mesh(new THREE.TorusGeometry(0.11, 0.032, 8, 16, Math.PI * 1.2), hairMat);
    tuft.position.set(0.08, 0.64, 0.0);
    tuft.rotation.z = -0.4;
    head.add(tuft);

    const lensGroup = new THREE.Group();
    lensGroup.position.set(-0.56, 0.58, 0.36);
    lensGroup.rotation.set(0.1, 0.35, 0.28);
    const rim = new THREE.Mesh(new THREE.TorusGeometry(0.14, 0.025, 10, 24), toonMat(0xd9bfa5, { metalness: 0.6, roughness: 0.25 }));
    addOutline(rim, 1.08);
    lensGroup.add(rim);
    const glass = new THREE.Mesh(
      new THREE.CircleGeometry(0.13, 20),
      new THREE.MeshStandardMaterial({ color: 0xf6f0e8, transparent: true, opacity: 0.52, roughness: 0.08, metalness: 0.2 }),
    );
    lensGroup.add(glass);
    const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.032, 0.22, 10), toonMat(0x40383a));
    handle.position.y = -0.24;
    addOutline(handle, 1.08);
    lensGroup.add(handle);
    propGroup.add(lensGroup);

    const qTex = createPillTextTexture('?', '#F8EFE4', '#B77932');
    const qBadge = new THREE.Mesh(
      new THREE.PlaneGeometry(0.28, 0.28),
      new THREE.MeshBasicMaterial({ map: qTex, transparent: true, side: THREE.DoubleSide }),
    );
    qBadge.position.set(0.62, 1.65, 0.12);
    propGroup.add(qBadge);
  } else if (id === 'sora') {
    const band = new THREE.Mesh(new THREE.TorusGeometry(0.57, 0.05, 10, 32), trimMat);
    band.rotation.x = Math.PI / 2 - 0.16;
    band.position.y = 0.28;
    addOutline(band, 1.05);
    head.add(band);

    const knot = new THREE.Mesh(new THREE.SphereGeometry(0.09, 12, 12), trimMat);
    knot.position.set(0.52, 0.32, 0.18);
    head.add(knot);

    for (const side of [-1, 1] as const) {
      const spike = new THREE.Mesh(new THREE.ConeGeometry(0.11, 0.28, 10), hairMat);
      spike.position.set(side * 0.22, 0.62, -0.02);
      spike.rotation.z = -side * 0.42;
      addOutline(spike, 1.06);
      head.add(spike);
    }

    const safeCube = new THREE.Mesh(
      new THREE.BoxGeometry(0.18, 0.18, 0.18),
      toonMat(0x28734e, { emissive: 0x1b4d34, emissiveIntensity: 0.25 }),
    );
    safeCube.position.set(-0.68, 1.38, 0.2);
    addOutline(safeCube, 1.08);
    propGroup.add(safeCube);

    const holdCube = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.12, 0),
      toonMat(0xb77932, { emissive: 0x734a1b, emissiveIntensity: 0.25 }),
    );
    holdCube.position.set(0.7, 1.48, 0.15);
    addOutline(holdCube, 1.08);
    propGroup.add(holdCube);
  } else {
    const clip = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.065, 0.06), trimMat);
    clip.position.set(0.42, 0.3, 0.34);
    clip.rotation.z = -0.35;
    addOutline(clip, 1.08);
    head.add(clip);

    const bun = new THREE.Mesh(new THREE.SphereGeometry(0.24, 16, 16), hairMat);
    bun.position.set(0, 0.58, -0.28);
    addOutline(bun, 1.05);
    head.add(bun);

    const stampGroup = new THREE.Group();
    stampGroup.position.set(0.58, 0.52, 0.28);
    stampGroup.rotation.z = -0.22;
    const base = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.14, 0.22), toonMat(0x873f4c));
    addOutline(base, 1.08);
    stampGroup.add(base);
    const knob = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.075, 0.22, 12), trimMat);
    knob.position.y = 0.16;
    addOutline(knob, 1.08);
    stampGroup.add(knob);
    propGroup.add(stampGroup);

    const badgeTex = createPillTextTexture('!', '#F7EAEC', '#A13D47');
    const badge = new THREE.Mesh(
      new THREE.PlaneGeometry(0.26, 0.26),
      new THREE.MeshBasicMaterial({ map: badgeTex, transparent: true, side: THREE.DoubleSide }),
    );
    badge.position.set(-0.62, 1.62, 0.14);
    propGroup.add(badge);
  }

  const seed = id === 'mochi' ? 0 : id === 'kumo' ? 1.7 : id === 'sora' ? 3.2 : 4.8;

  const update = (
    elapsed: number,
    opts?: { lookX?: number; lookY?: number; active?: boolean; wave?: boolean; paused?: boolean },
  ) => {
    if (opts?.paused) return;
    const t = elapsed + seed;
    const activeBoost = opts?.active ? 1.55 : 1.0;

    bodyGroup.position.y = Math.sin(t * 2.4) * 0.035 * activeBoost;
    bodyGroup.rotation.y = Math.sin(t * 0.9) * 0.06;

    const targetX = (opts?.lookX ?? 0) * 0.34;
    const targetY = (opts?.lookY ?? 0) * -0.18;
    head.rotation.y += (targetX - head.rotation.y) * 0.08;
    head.rotation.x += (targetY - head.rotation.x) * 0.08;
    head.rotation.z = Math.sin(t * 1.45) * 0.045 * activeBoost;

    leftArm.rotation.x = Math.sin(t * 2.1) * 0.12;
    if (opts?.wave) {
      rightArm.rotation.z = -2.1 + Math.sin(t * 8.0) * 0.32;
      rightArm.rotation.x = 0.2;
    } else {
      rightArm.rotation.z = Math.sin(t * 2.0 + 1.0) * 0.08;
      rightArm.rotation.x = -Math.sin(t * 2.1) * 0.14;
    }

    propGroup.position.y = Math.sin(t * 2.7 + 0.8) * 0.04;
    if (id === 'sora' && propGroup.children.length >= 2) {
      propGroup.children[0].rotation.y = t * 1.3;
      propGroup.children[0].rotation.x = t * 0.8;
      propGroup.children[1].rotation.y = -t * 1.6;
    }

    const blinkCycle = (elapsed * 0.85 + seed * 1.3) % 4.2;
    const isBlinking = blinkCycle > 4.02;
    for (const lid of eyelids) {
      lid.visible = isBlinking;
    }
  };

  const dispose = () => {
    root.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        obj.geometry.dispose();
        const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
        for (const m of mats) {
          if ('map' in m && m.map) m.map.dispose();
          m.dispose();
        }
      }
    });
  };

  return {
    id,
    name: pal.name,
    roleLabel: pal.roleLabel,
    accentHex: pal.accentHex,
    root,
    head,
    leftArm,
    rightArm,
    propGroup,
    eyelids,
    update,
    dispose,
  };
}
