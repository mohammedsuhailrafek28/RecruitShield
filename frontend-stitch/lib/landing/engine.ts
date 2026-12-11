/**
 * RECRUITSHIELD kinetic atrium: an original monumental limestone atrium with moving staircase assemblies.
 * Direct Three.js (r187). See docs/frontend/ARCHITECTURAL_ENGINE.md.
 *
 * Geometry (digital sculpture, metres): 36 × 36 footprint, 10 levels × 4.2 m = 42 m, an 18 × 18 central void.
 * Cutaway model: the north and west walls and galleries are built; the south and east (camera-facing) sides are cut away,
 * so the camera always looks into the atrium and is never blocked by slabs.
 * Kinetic stair assemblies (KSA) live inside the void. Each pivots about its own vertical axis within 8.5 m of the void
 * centre and occupies its own level band, so by construction it can't intersect the galleries or the other assemblies.
 */
import * as THREE from "three";

import { CHAPTERS } from "./chapters";
import { BRIDGE, CHAMBER, HALF, KSA_LAYOUT, LEVEL_H, LEVELS, VOID, baseY, type KsaState, type Tone } from "./layout";

export { CHAPTERS, LEVELS, LEVEL_H };
export type { Tone };
const TONE_HEX: Record<Tone, number> = { stone: 0xcfc6b6, supported: 0x0a7a72, contradicted: 0x7a1a36, unresolved: 0xc0862a, bronze: 0x8a6a3e };

export interface EngineOptions { lightweight: boolean; reducedMotion: boolean; onLabels?: (labels: { text: string; x: number; y: number; tone?: Tone; visible: boolean }[]) => void }

export interface Engine { setProgress(p: number): void; resize(): void; setActive(on: boolean): void; dispose(): void; stats(): { drawCalls: number; triangles: number; geometries: number } }

export function createEngine(canvas: HTMLCanvasElement, opts: EngineOptions): Engine {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: !opts.lightweight, powerPreference: "low-power", alpha: false });
  renderer.outputColorSpace = THREE.SRGBColorSpace; // r152+ colour management (replaces deprecated outputEncoding)
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = !opts.lightweight;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const dprCap = opts.lightweight ? 1 : 1.6;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xf3efe7);
  scene.fog = new THREE.Fog(0xf3efe7, 70, 170);

  const camera = new THREE.PerspectiveCamera(38, 1, 0.5, 400);

  // ---------- shared materials
  const disposables: { dispose(): void }[] = [];
  const mat = (color: number, rough = 0.85, metal = 0) => { const m = new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal }); disposables.push(m); return m; };
  const limestone = mat(0xd9cfbd), limestoneDark = mat(0xb8ac97), plaster = mat(0xf1ebe0, 0.95), floor = mat(0xc9bda8, 0.9), bronze = mat(0x8a6a3e, 0.45, 0.6);
  const unitBox = new THREE.BoxGeometry(1, 1, 1); disposables.push(unitBox);

  const box = (m: THREE.Material, sx: number, sy: number, sz: number, x: number, y: number, z: number, parent: THREE.Object3D = scene, cast = true) => {
    const mesh = new THREE.Mesh(unitBox, m);
    mesh.scale.set(sx, sy, sz); mesh.position.set(x, y, z);
    mesh.castShadow = cast; mesh.receiveShadow = true;
    parent.add(mesh);
    return mesh;
  };
  const instanced = (geo: THREE.BufferGeometry, m: THREE.Material, mats: THREE.Matrix4[], parent: THREE.Object3D = scene) => {
    const im = new THREE.InstancedMesh(geo, m, mats.length);
    mats.forEach((x, i) => im.setMatrixAt(i, x));
    im.castShadow = true; im.receiveShadow = true;
    im.instanceMatrix.needsUpdate = true;
    im.computeBoundingSphere();
    parent.add(im);
    return im;
  };
  const M = (x: number, y: number, z: number, sx = 1, sy = 1, sz = 1, ry = 0) =>
    new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), ry), new THREE.Vector3(sx, sy, sz));

  // ---------- ground and static architecture (north + west built; south/east cut away)
  box(floor, HALF * 2 + 8, 0.6, HALF * 2 + 8, 0, -0.3, 0, scene, false);
  const H = LEVELS * LEVEL_H;
  box(plaster, HALF * 2, H, 1.2, 0, H / 2, -HALF - 0.6);          // north wall
  box(plaster, 1.2, H, HALF * 2, -HALF - 0.6, H / 2, 0);          // west wall

  const galleryD = HALF - VOID;
  const slabM: THREE.Matrix4[] = [], edgeM: THREE.Matrix4[] = [], balM: THREE.Matrix4[] = [], railM: THREE.Matrix4[] = [];
  for (let l = 1; l <= LEVELS; l++) {
    const y = l * LEVEL_H;
    slabM.push(M(0, y - 0.18, -HALF + galleryD / 2, HALF * 2, 0.36, galleryD));                 // north gallery
    slabM.push(M(-HALF + galleryD / 2, y - 0.18, galleryD / 2, galleryD, 0.36, HALF * 2 - galleryD)); // west gallery
    edgeM.push(M(0, y - 0.42, -VOID, HALF * 2 - 0.2, 0.24, 0.5));
    edgeM.push(M(-VOID, y - 0.42, galleryD / 2, 0.5, 0.24, HALF * 2 - galleryD));
    for (let x = -HALF + galleryD + 0.4; x < HALF; x += 0.75) balM.push(M(x, y + 0.5, -VOID + 0.15, 0.08, 1.0, 0.08));
    for (let z = -VOID + 0.6; z < HALF; z += 0.75) if (!(l === BRIDGE.level && z > BRIDGE.z - 1.3 && z < BRIDGE.z + 1.3)) balM.push(M(-VOID + 0.15, y + 0.5, z, 0.08, 1.0, 0.08)); // opening for the bridge
    railM.push(M((-HALF + galleryD + HALF) / 2, y + 1.05, -VOID + 0.15, HALF * 2 - galleryD, 0.07, 0.12));
    if (l === BRIDGE.level) { // west rail split around the bridge opening
      const o0 = BRIDGE.z - 1.3, o1 = BRIDGE.z + 1.3;
      railM.push(M(-VOID + 0.15, y + 1.05, (-VOID + o0) / 2, 0.12, 0.07, o0 + VOID));
      railM.push(M(-VOID + 0.15, y + 1.05, (o1 + HALF) / 2, 0.12, 0.07, HALF - o1));
    } else railM.push(M(-VOID + 0.15, y + 1.05, (-VOID + HALF) / 2, 0.12, 0.07, HALF - (-VOID)));
  }
  instanced(unitBox, limestone, slabM); instanced(unitBox, limestoneDark, edgeM); instanced(unitBox, limestoneDark, balM); instanced(unitBox, bronze, railM);

  // columns at the void corners and along the open (cut-away) edges, full height
  const colM: THREE.Matrix4[] = [];
  for (const [x, z] of [[-VOID, -VOID], [VOID, -VOID], [-VOID, VOID], [0, -VOID], [-VOID, -VOID / 2], [-VOID, VOID / 2], [HALF - 1, -VOID], [-VOID, HALF - 1]]) colM.push(M(x, H / 2, z, 0.9, H, 0.9));
  instanced(unitBox, limestoneDark, colM);

  // arched bays on the north and west walls (instanced semicircular arches and piers)
  const archGeo = new THREE.TorusGeometry(1.25, 0.22, 6, 18, Math.PI); disposables.push(archGeo);
  const archM: THREE.Matrix4[] = [], pierM: THREE.Matrix4[] = [];
  for (let l = 0; l < LEVELS; l++) {
    const y0 = l * LEVEL_H;
    for (let i = 0; i < 9; i++) {
      const t = -HALF + 2.4 + i * 3.9;
      archM.push(M(t, y0 + 2.5, -HALF + 0.05)); pierM.push(M(t - 1.25, y0 + 1.25, -HALF + 0.05, 0.45, 2.5, 0.45)); pierM.push(M(t + 1.25, y0 + 1.25, -HALF + 0.05, 0.45, 2.5, 0.45));
      archM.push(M(-HALF + 0.05, y0 + 2.5, t, 1, 1, 1, Math.PI / 2)); pierM.push(M(-HALF + 0.05, y0 + 1.25, t - 1.25, 0.45, 2.5, 0.45)); pierM.push(M(-HALF + 0.05, y0 + 1.25, t + 1.25, 0.45, 2.5, 0.45));
    }
  }
  instanced(archGeo, limestoneDark, archM); instanced(unitBox, limestone, pierM);

  // fixed gallery-to-gallery flights against the walls: depth and "numerous visible staircases"
  const fixedSteps: THREE.Matrix4[] = [];
  for (let l = 0; l < LEVELS - 1; l++) {
    const n = 24, rise = LEVEL_H / n, run = 6.5 / n;
    const alongNorth = l % 2 === 0;
    for (let i = 0; i < n; i++) {
      const y = l * LEVEL_H + (i + 0.5) * rise + 0.02;
      if (alongNorth) fixedSteps.push(M(HALF - 3 - i * run, y, -HALF + 2.2, run + 0.03, rise, 1.6));
      else fixedSteps.push(M(-HALF + 2.2, y, HALF - 3 - i * run, 1.6, rise, run + 0.03));
    }
  }
  instanced(unitBox, limestone, fixedSteps);

  // ---------- kinetic stair assemblies: treads, risers, stringers, rails, landing, toned edge
  interface Ksa { id: string; group: THREE.Group; accent: THREE.MeshStandardMaterial; baseY: number; cur: KsaState; color: THREE.Color }
  const ksas: Ksa[] = [];
  for (const def of KSA_LAYOUT) {
    const { id, px, pz, run, w } = def;
    const g = new THREE.Group();
    g.position.set(px, baseY(def), pz);
    const n = Math.round(LEVEL_H / 0.175), rise = (LEVEL_H - 0.5) / n, tread = run / n;
    const treads: THREE.Matrix4[] = [], risers: THREE.Matrix4[] = [];
    for (let i = 0; i < n; i++) {
      treads.push(M(0.6 + (i + 0.5) * tread, (i + 1) * rise - 0.03, 0, tread + 0.04, 0.06, w));
      risers.push(M(0.6 + i * tread + 0.02, (i + 0.5) * rise, 0, 0.04, rise, w - 0.02));
    }
    instanced(unitBox, limestone, treads, g); instanced(unitBox, limestoneDark, risers, g);
    const len = Math.hypot(run, LEVEL_H - 0.5), pitch = Math.atan2(LEVEL_H - 0.5, run);
    for (const side of [-1, 1]) {
      const s = box(limestoneDark, len + 0.3, 0.42, 0.16, 0.6 + run / 2, (LEVEL_H - 0.5) / 2 - 0.12, side * (w / 2 + 0.08), g);
      s.rotation.z = pitch;
      const r = box(bronze, len + 0.2, 0.06, 0.06, 0.6 + run / 2, (LEVEL_H - 0.5) / 2 + 0.95, side * (w / 2 + 0.08), g, false);
      r.rotation.z = pitch;
      for (let k = 1; k < 6; k++) { const t = k / 6; box(bronze, 0.04, 0.95, 0.04, 0.6 + run * t, (LEVEL_H - 0.5) * t + 0.48, side * (w / 2 + 0.08), g, false); }
    }
    box(limestone, 1.4, 0.3, w + 0.5, 0, -0.1, 0, g);                                            // pivot landing
    box(limestone, 1.6, 0.3, w + 0.5, 0.6 + run + 0.8, LEVEL_H - 0.6, 0, g);                      // upper landing
    const accent = new THREE.MeshStandardMaterial({ color: TONE_HEX.stone, roughness: 0.5, metalness: 0.15, emissive: 0x000000 }); disposables.push(accent);
    box(accent, 1.62, 0.08, w + 0.52, 0.6 + run + 0.8, LEVEL_H - 0.42, 0, g, false);
    box(accent, 1.42, 0.08, w + 0.52, 0, 0.08, 0, g, false);
    box(limestoneDark, 0.45, 0.5, 0.45, 0, -0.5, 0, g);                                           // slim pivot post (kept short: clears the flight below)
    scene.add(g);
    ksas.push({ id, group: g, accent, baseY: g.position.y, cur: { ...CHAPTERS[0].ksa[id] }, color: new THREE.Color(TONE_HEX.stone) });
  }

  // contradiction bridge from the west gallery at level 8 toward assembly C's landing; retracts to leave a gap
  const bridge = new THREE.Group();
  const bridgeMat = new THREE.MeshStandardMaterial({ color: TONE_HEX.contradicted, roughness: 0.6 }); disposables.push(bridgeMat);
  box(limestone, BRIDGE.len, 0.3, BRIDGE.width, BRIDGE.len / 2, 0, 0, bridge); box(bridgeMat, BRIDGE.len, 0.06, BRIDGE.width + 0.02, BRIDGE.len / 2, 0.18, 0, bridge, false);
  bridge.position.set(BRIDGE.x0, BRIDGE.y, BRIDGE.z); // retracts westward into the gallery edge
  scene.add(bridge);

  // suspended evidence chamber at +16..+21 m: frame + three vertical plates (rules / model / safeguard)
  const chamber = new THREE.Group();
  const chamberFrame: THREE.Matrix4[] = [];
  const ch = CHAMBER.half, chH = CHAMBER.halfH;
  for (const [x, z] of [[-ch, -ch], [ch, -ch], [-ch, ch], [ch, ch]]) chamberFrame.push(M(x, 0, z, 0.18, chH * 2, 0.18));
  for (const y of [-chH, chH]) { chamberFrame.push(M(0, y, -ch, ch * 2 + 0.18, 0.18, 0.18)); chamberFrame.push(M(0, y, ch, ch * 2 + 0.18, 0.18, 0.18)); chamberFrame.push(M(-ch, y, 0, 0.18, 0.18, ch * 2)); chamberFrame.push(M(ch, y, 0, 0.18, 0.18, ch * 2)); }
  // suspension rods to the roof plane
  for (const [x, z] of [[-ch, -ch], [ch, ch]]) chamberFrame.push(M(x, chH + (LEVELS * LEVEL_H - CHAMBER.y - chH) / 2 + 1, z, 0.05, LEVELS * LEVEL_H - CHAMBER.y - chH + 2, 0.05));
  instanced(unitBox, bronze, chamberFrame, chamber);
  const plateMats = [TONE_HEX.stone, TONE_HEX.bronze, TONE_HEX.supported].map((c) => { const m = new THREE.MeshStandardMaterial({ color: c, roughness: 0.55, transparent: true, opacity: 0.0 }); disposables.push(m); return m; });
  plateMats.forEach((m, i) => box(m, 1.0, chH * 1.6, 0.08, -1.3 + i * 1.3, 0, 0, chamber, false));
  chamber.position.set(CHAMBER.x, CHAMBER.y, CHAMBER.z);
  scene.add(chamber);

  // ---------- light
  scene.add(new THREE.HemisphereLight(0xfffaf2, 0xb3a690, 1.35));
  const sun = new THREE.DirectionalLight(0xfff1dc, 2.4);
  sun.position.set(38, 70, 24);
  sun.target.position.set(-2, 10, -2);
  sun.castShadow = !opts.lightweight;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -32, right: 32, top: 40, bottom: -18, near: 20, far: 160 });
  sun.shadow.bias = -0.0004;
  scene.add(sun, sun.target);
  const fill = new THREE.DirectionalLight(0xdfe8f0, 0.35); fill.position.set(-30, 20, 40); scene.add(fill);

  // ---------- state, interpolation and rendering on demand
  let target = 0, current = 0, active = true, raf = 0, dirty = true;
  const camPos = new THREE.Vector3(), camTgt = new THREE.Vector3(), tmpA = new THREE.Vector3(), tmpB = new THREE.Vector3(), proj = new THREE.Vector3();
  const smooth = (t: number) => t * t * (3 - 2 * t);
  const lerpAngle = (a: number, b: number, t: number) => a + (b - a) * t; // deterministic: keyframes are authored without wrap ambiguity

  function apply(p: number) {
    const i0 = Math.min(CHAPTERS.length - 1, Math.floor(p)), i1 = Math.min(CHAPTERS.length - 1, i0 + 1), f = smooth(p - i0);
    const a = CHAPTERS[i0], b = CHAPTERS[i1];
    camPos.lerpVectors(tmpA.fromArray(a.cam), tmpB.fromArray(b.cam), f);
    camTgt.lerpVectors(tmpA.fromArray(a.target), tmpB.fromArray(b.target), f);
    camera.position.copy(camPos); camera.lookAt(camTgt);
    for (const k of ksas) {
      const sa = a.ksa[k.id], sb = b.ksa[k.id];
      k.group.rotation.y = lerpAngle(sa.rot, sb.rot, f);
      k.group.position.y = k.baseY + sa.dy + (sb.dy - sa.dy) * f;
      k.color.setHex(TONE_HEX[sa.tone]).lerp(tmpColor.setHex(TONE_HEX[sb.tone]), f);
      k.accent.color.copy(k.color);
      k.accent.emissive.copy(k.color).multiplyScalar(sb.tone === "stone" && sa.tone === "stone" ? 0 : 0.18);
    }
    const gap = a.bridgeGap + (b.bridgeGap - a.bridgeGap) * f;
    bridge.position.x = BRIDGE.x0 - gap;
    const open = a.chamberOpen + (b.chamberOpen - a.chamberOpen) * f;
    plateMats.forEach((m) => { m.opacity = 0.15 + 0.8 * open; });
    chamber.rotation.y = open * 0.5;
    if (opts.onLabels) {
      const labs = (f < 0.5 ? a : b).labels;
      const w = canvas.clientWidth, h = canvas.clientHeight;
      opts.onLabels(labs.map((l) => {
        proj.fromArray(l.at).project(camera);
        return { text: l.text, tone: l.tone, x: (proj.x * 0.5 + 0.5) * w, y: (-proj.y * 0.5 + 0.5) * h, visible: proj.z < 1 && Math.abs(proj.x) < 1.05 && Math.abs(proj.y) < 1.05 };
      }));
    }
  }
  const tmpColor = new THREE.Color();

  function frame() {
    raf = 0;
    if (!active) return;
    const settle = opts.reducedMotion ? 1 : 0.085;
    const next = current + (target - current) * settle;
    const moving = Math.abs(target - next) > 0.0005;
    current = moving ? next : target;
    if (moving || dirty) {
      apply(current);
      renderer.render(scene, camera);
      stamp();
      dirty = false;
    }
    if (moving) raf = requestAnimationFrame(frame); // idle when settled: no continuous GPU work
  }
  const kick = () => { if (!raf && active) raf = requestAnimationFrame(frame); };

  function resize() {
    const w = canvas.clientWidth || 1, h = canvas.clientHeight || 1;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, dprCap));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.fov = w / h < 1 ? 50 : 38; // narrow viewports widen the lens so the atrium stays framed
    camera.updateProjectionMatrix();
    dirty = true; kick();
  }

  // renderer counters exposed on the canvas for diagnostics and the acceptance script (no globals)
  function stamp() { canvas.dataset.drawCalls = String(renderer.info.render.calls); canvas.dataset.triangles = String(renderer.info.render.triangles); }
  resize();
  apply(0);
  renderer.render(scene, camera);
  stamp();

  return {
    setProgress(p) { target = Math.max(0, Math.min(CHAPTERS.length - 1, p)); kick(); },
    resize,
    setActive(on) { active = on; if (on) { dirty = true; kick(); } else if (raf) { cancelAnimationFrame(raf); raf = 0; } },
    stats() { return { drawCalls: renderer.info.render.calls, triangles: renderer.info.render.triangles, geometries: renderer.info.memory.geometries }; },
    dispose() {
      active = false;
      if (raf) cancelAnimationFrame(raf);
      scene.traverse((o) => { if (o instanceof THREE.InstancedMesh) o.dispose(); });
      disposables.forEach((d) => d.dispose());
      renderer.dispose();
      renderer.forceContextLoss();
    },
  };
}

export function webglAvailable(): boolean {
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}
