/**
 * RECRUITSHIELD kinetic atrium: an original monumental limestone atrium with moving staircase assemblies.
 * Direct Three.js (r187). See docs/frontend/ARCHITECTURAL_ENGINE.md.
 *
 * Geometry (metres): 36 × 36 footprint, 10 levels × 4.2 m = 42 m, an 18 × 18 central void.
 * Cutaway model: the north and west walls and galleries are built; the south and east (camera-facing) sides are cut away,
 * so the camera always looks into the atrium and is never blocked by slabs.
 * Kinetic stair assemblies (KSA) all turn about one central spine, each in its own storey band; clearance at every
 * chapter and every interpolated scroll position is proven by tests/landing.test.ts. All static detail added for
 * variety stays on the walls and galleries (|x|, |z| ≥ 8.45), outside the void the assemblies sweep.
 *
 * Materials: procedural limestone (world-space value-noise fbm for colour and roughness, plus a storey-aware ambient
 * occlusion term), applied by patching MeshStandardMaterial (no textures, no extra render passes). A procedural room
 * environment (PMREM, generated once) gives bronze and stone soft reflections. No external assets.
 */
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

import { CHAPTERS } from "./chapters";
import { BRIDGE, CHAMBER, HALF, KSA_LAYOUT, LEVEL_H, LEVELS, VOID, baseY, type KsaState, type Tone } from "./layout";
import { labelAlpha } from "./progress";

export { CHAPTERS, LEVELS, LEVEL_H };
export type { Tone };
const TONE_HEX: Record<Tone, number> = { stone: 0xcfc6b6, supported: 0x0a7a72, contradicted: 0x7a1a36, unresolved: 0xc0862a, bronze: 0x8a6a3e };

export interface Callout { text: string; x: number; y: number; tone?: Tone; visible: boolean; alpha: number }
export interface EngineOptions { lightweight: boolean; reducedMotion: boolean; onLabels?: (labels: Callout[]) => void }

export interface Engine { setProgress(p: number): void; resize(): void; setActive(on: boolean): void; dispose(): void; stats(): { drawCalls: number; triangles: number; geometries: number } }

// ---------- procedural limestone (GLSL injected into MeshStandardMaterial)
const NOISE_GLSL = /* glsl */ `
varying vec3 vRsP;
varying vec3 vRsN;
float rsHash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float rsNoise(vec3 x) {
  vec3 i = floor(x); vec3 f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(rsHash(i), rsHash(i + vec3(1,0,0)), f.x), mix(rsHash(i + vec3(0,1,0)), rsHash(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(rsHash(i + vec3(0,0,1)), rsHash(i + vec3(1,0,1)), f.x), mix(rsHash(i + vec3(0,1,1)), rsHash(i + vec3(1,1,1)), f.x), f.y), f.z);
}
float rsFbm(vec3 p) { return 0.55 * rsNoise(p) + 0.3 * rsNoise(p * 2.13 + 7.1) + 0.15 * rsNoise(p * 4.37 + 3.3); }
`;

interface StoneOpts { scale: number; strength: number; ao: boolean; local: boolean }
function stoneify(m: THREE.MeshStandardMaterial, o: StoneOpts): THREE.MeshStandardMaterial {
  m.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vRsP;\nvarying vec3 vRsN;")
      .replace("#include <project_vertex>", `#include <project_vertex>
        vec4 rsP = vec4(transformed, 1.0);
        vec3 rsNrm = objectNormal;
        #ifdef USE_INSTANCING
          rsP = instanceMatrix * rsP; rsNrm = mat3(instanceMatrix) * rsNrm;
        #endif
        ${o.local ? "vRsP = rsP.xyz;" : "vRsP = (modelMatrix * rsP).xyz;"}
        vRsN = normalize(mat3(modelMatrix) * rsNrm);`);
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\n" + NOISE_GLSL)
      .replace("#include <color_fragment>", `#include <color_fragment>
        float rsN = rsFbm(vRsP * ${o.scale.toFixed(3)});
        float rsFine = rsNoise(vRsP * ${(o.scale * 9.0).toFixed(3)});
        float rsBed = rsNoise(vec3(vRsP.x * 0.15, vRsP.y * 3.1, vRsP.z * 0.15)); // faint sedimentary bedding
        diffuseColor.rgb *= (1.0 - ${o.strength.toFixed(3)} * 0.5) + ${o.strength.toFixed(3)} * rsN;
        diffuseColor.rgb *= 0.975 + 0.05 * rsFine;
        diffuseColor.rgb *= 0.985 + 0.03 * rsBed;
        ${o.ao ? `
        float rsH = mod(vRsP.y + 0.001, ${LEVEL_H.toFixed(2)});
        float rsVert = 1.0 - smoothstep(0.35, 0.65, abs(vRsN.y));
        float rsAo = 1.0;
        rsAo -= rsVert * 0.20 * smoothstep(3.05, 3.84, rsH);                 // under each gallery slab
        rsAo -= rsVert * 0.12 * (1.0 - smoothstep(0.0, 0.55, rsH));          // contact with each floor
        float rsWall = min(vRsP.x + ${HALF.toFixed(1)}, vRsP.z + ${HALF.toFixed(1)});
        rsAo -= (1.0 - rsVert) * 0.16 * (1.0 - smoothstep(0.0, 1.8, rsWall)); // floors meeting the walls
        rsAo -= 0.06 * (1.0 - smoothstep(0.0, 6.0, vRsP.y));                   // ground-level occlusion
        diffuseColor.rgb *= clamp(rsAo, 0.55, 1.0);` : ""}`)
      .replace("#include <roughnessmap_fragment>", `#include <roughnessmap_fragment>
        roughnessFactor = clamp(roughnessFactor + (rsN - 0.5) * 0.22 + (rsFine - 0.5) * 0.1, 0.05, 1.0);`);
  };
  m.customProgramCacheKey = () => `rs-stone-${o.scale}-${o.strength}-${o.ao}-${o.local}`;
  return m;
}

export function createEngine(canvas: HTMLCanvasElement, opts: EngineOptions): Engine {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: !opts.lightweight, powerPreference: "low-power", alpha: false });
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.04;
  renderer.shadowMap.enabled = !opts.lightweight;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const dprCap = opts.lightweight ? 1 : 1.6;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xf3efe7);
  scene.fog = new THREE.Fog(0xece6dc, 58, 160); // atmospheric depth: distant galleries recede

  // procedural environment for soft reflections (generated once, small PMREM; no files)
  const pmrem = new THREE.PMREMGenerator(renderer);
  const room = new RoomEnvironment();
  const envRT = pmrem.fromScene(room, 0.04);
  scene.environment = envRT.texture;
  scene.environmentIntensity = 0.16;
  (room as unknown as { dispose?: () => void }).dispose?.();
  room.traverse((o) => { if (o instanceof THREE.Mesh) { o.geometry.dispose(); (o.material as THREE.Material).dispose(); } });
  pmrem.dispose();

  const camera = new THREE.PerspectiveCamera(38, 1, 0.5, 400);

  // ---------- materials
  const disposables: { dispose(): void }[] = [envRT];
  const reg = <T extends { dispose(): void }>(x: T) => { disposables.push(x); return x; };
  const std = (color: number, rough = 0.85, metal = 0) => reg(new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal }));
  const stone = (color: number, rough: number, o: StoneOpts) => stoneify(std(color, rough), o);
  const S_STATIC = { scale: 0.42, strength: 0.24, ao: true, local: false };
  const limestone = stone(0xd6cbb7, 0.82, S_STATIC);
  const limestoneDark = stone(0xb3a690, 0.78, S_STATIC);
  const plaster = stone(0xe8e0d2, 0.92, { ...S_STATIC, strength: 0.12 });
  const floor = stone(0xcabea9, 0.8, { ...S_STATIC, scale: 0.3, strength: 0.2 });
  const recess = stone(0xa69a85, 0.9, { ...S_STATIC, strength: 0.1 });
  // kinetic parts: noise in object space, so the stone grain moves with the flight instead of swimming
  const S_KIN = { scale: 0.9, strength: 0.2, ao: false, local: true };
  const ksStone = stone(0xdfd5c3, 0.8, S_KIN);
  const ksStoneDark = stone(0xb3a690, 0.76, S_KIN);
  const nosing = std(0x8f826c, 0.55);
  const bronze = std(0x7a5631, 0.34, 0.85);
  const unitBox = reg(new THREE.BoxGeometry(1, 1, 1));

  const box = (m: THREE.Material, sx: number, sy: number, sz: number, x: number, y: number, z: number, parent: THREE.Object3D = scene, cast = true) => {
    const mesh = new THREE.Mesh(unitBox, m);
    mesh.scale.set(sx, sy, sz); mesh.position.set(x, y, z);
    mesh.castShadow = cast; mesh.receiveShadow = true;
    parent.add(mesh);
    return mesh;
  };
  const instanced = (geo: THREE.BufferGeometry, m: THREE.Material, mats: THREE.Matrix4[], parent: THREE.Object3D = scene, cast = true) => {
    if (mats.length === 0) return null;
    const im = new THREE.InstancedMesh(geo, m, mats.length);
    mats.forEach((x, i) => im.setMatrixAt(i, x));
    im.castShadow = cast; im.receiveShadow = true;
    im.instanceMatrix.needsUpdate = true;
    im.computeBoundingSphere();
    parent.add(im);
    return im;
  };
  const M = (x: number, y: number, z: number, sx = 1, sy = 1, sz = 1, ry = 0) =>
    new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), ry), new THREE.Vector3(sx, sy, sz));

  // ---------- ground and shell (north + west built; south/east cut away)
  box(floor, HALF * 2 + 8, 0.6, HALF * 2 + 8, 0, -0.3, 0, scene, false);
  const H = LEVELS * LEVEL_H;
  box(plaster, HALF * 2, H, 1.2, 0, H / 2, -HALF - 0.6);
  box(plaster, 1.2, H, HALF * 2, -HALF - 0.6, H / 2, 0);

  // ---------- galleries with varied balcony configurations and edge profiles
  const galleryD = HALF - VOID;
  const slabM: THREE.Matrix4[] = [], edgeM: THREE.Matrix4[] = [], lipM: THREE.Matrix4[] = [], balM: THREE.Matrix4[] = [], railM: THREE.Matrix4[] = [], parapetM: THREE.Matrix4[] = [];
  const northLen = HALF * 2 - galleryD, northMid = (-HALF + galleryD + HALF) / 2;
  for (let l = 1; l <= LEVELS; l++) {
    const y = l * LEVEL_H;
    slabM.push(M(0, y - 0.18, -HALF + galleryD / 2, HALF * 2, 0.36, galleryD));
    slabM.push(M(-HALF + galleryD / 2, y - 0.18, galleryD / 2, galleryD, 0.36, HALF * 2 - galleryD));
    const deep = l % 3 === 0; // every third storey: a deeper edge beam with a projecting lip (a cornice reading)
    edgeM.push(M(0, y - (deep ? 0.52 : 0.42), -VOID, HALF * 2 - 0.2, deep ? 0.44 : 0.24, 0.5));
    edgeM.push(M(-VOID, y - (deep ? 0.52 : 0.42), galleryD / 2, 0.5, deep ? 0.44 : 0.24, HALF * 2 - galleryD));
    if (deep) { lipM.push(M(0, y - 0.04, -VOID + 0.05, HALF * 2 - 0.2, 0.08, 0.66)); lipM.push(M(-VOID + 0.05, y - 0.04, galleryD / 2, 0.66, 0.08, HALF * 2 - galleryD)); }
    // north balcony: solid parapet on storeys 3 and 7, paired balusters on 5, single balusters otherwise
    if (l === 3 || l === 7) parapetM.push(M(northMid, y + 0.5, -VOID + 0.15, northLen, 1.0, 0.16));
    else for (let x = -HALF + galleryD + 0.4; x < HALF; x += l === 5 ? 1.1 : 0.75) { balM.push(M(x, y + 0.5, -VOID + 0.15, 0.08, 1.0, 0.08)); if (l === 5) balM.push(M(x + 0.16, y + 0.5, -VOID + 0.15, 0.08, 1.0, 0.08)); }
    railM.push(M(northMid, y + 1.05, -VOID + 0.15, northLen, 0.07, 0.12));
    // west balcony: parapet on storeys 4 and 8; the bridge opening on storey 9 is kept
    const o0 = BRIDGE.z - 1.3, o1 = BRIDGE.z + 1.3;
    if (l === 4 || l === 8) parapetM.push(M(-VOID + 0.15, y + 0.5, (-VOID + HALF) / 2, 0.16, 1.0, HALF + VOID));
    else for (let z = -VOID + 0.6; z < HALF; z += 0.75) if (!(l === BRIDGE.level && z > o0 && z < o1)) balM.push(M(-VOID + 0.15, y + 0.5, z, 0.08, 1.0, 0.08));
    if (l === BRIDGE.level) {
      railM.push(M(-VOID + 0.15, y + 1.05, (-VOID + o0) / 2, 0.12, 0.07, o0 + VOID));
      railM.push(M(-VOID + 0.15, y + 1.05, (o1 + HALF) / 2, 0.12, 0.07, HALF - o1));
    } else railM.push(M(-VOID + 0.15, y + 1.05, (-VOID + HALF) / 2, 0.12, 0.07, HALF + VOID));
  }
  instanced(unitBox, limestone, slabM); instanced(unitBox, limestoneDark, edgeM); instanced(unitBox, limestone, lipM);
  instanced(unitBox, limestoneDark, balM); instanced(unitBox, limestone, parapetM); instanced(unitBox, bronze, railM);

  // ---------- columns with storey capitals (capital half-width 0.55: inner face at 8.45 m, outside the swept void)
  const COLS: [number, number][] = [[-VOID, -VOID], [VOID, -VOID], [-VOID, VOID], [0, -VOID], [-VOID, -VOID / 2], [-VOID, VOID / 2], [HALF - 1, -VOID], [-VOID, HALF - 1]];
  const colM: THREE.Matrix4[] = [], capM: THREE.Matrix4[] = [];
  for (const [x, z] of COLS) {
    colM.push(M(x, H / 2, z, 0.9, H, 0.9));
    for (let l = 0; l < LEVELS; l++) { capM.push(M(x, l * LEVEL_H + 3.5, z, 1.1, 0.22, 1.1)); capM.push(M(x, l * LEVEL_H + 0.12, z, 1.06, 0.24, 1.06)); }
  }
  instanced(unitBox, limestoneDark, colM); instanced(unitBox, limestone, capM);

  // ---------- arched bays, varied by storey: grand (wide, recessed), standard, and narrow arcades
  // arch tops stay at 3.7 m above each floor, below the 0.36 m slab
  const archGeo = reg(new THREE.TorusGeometry(1, 0.17, 6, 20, Math.PI));
  const archM: THREE.Matrix4[] = [], pierM: THREE.Matrix4[] = [], recessM: THREE.Matrix4[] = [];
  const variant = (l: number) => (l === 0 ? 0 : [1, 0, 2][l % 3]); // 0 grand, 1 standard, 2 narrow
  const SPEC = [{ r: 1.55, pitch: 4.9 }, { r: 1.25, pitch: 3.9 }, { r: 0.92, pitch: 2.9 }];
  for (let l = 0; l < LEVELS; l++) {
    const v = variant(l), { r, pitch } = SPEC[v], y0 = l * LEVEL_H, spring = 3.7 - r;
    const span = HALF * 2 - 3.2, n = Math.floor(span / pitch), start = -HALF + 1.6 + (span - (n - 1) * pitch) / 2;
    for (let i = 0; i < n; i++) {
      const t = start + i * pitch;
      for (const wall of [0, 1]) {
        const at = (along: number, y: number, sx: number, sy: number, sz: number, ry = 0) =>
          wall === 0 ? M(along, y, -HALF + 0.05, sx, sy, sz, ry) : M(-HALF + 0.05, y, along, sz, sy, sx, ry);
        archM.push(wall === 0 ? M(t, y0 + spring, -HALF + 0.05, r, r, r) : M(-HALF + 0.05, y0 + spring, t, r, r, r, Math.PI / 2));
        pierM.push(at(t - r, y0 + spring / 2, 0.42, spring, 0.42));
        pierM.push(at(t + r, y0 + spring / 2, 0.42, spring, 0.42));
        if (v === 0) recessM.push(at(t, y0 + spring / 2, 2 * r - 0.44, spring, 0.04)); // recessed panel inside the grand arches
      }
    }
  }
  instanced(archGeo, limestoneDark, archM); instanced(unitBox, limestone, pierM); instanced(unitBox, recess, recessM, scene, false);

  // ---------- platform compositions: a corner dais with plinth on alternate storeys (north-west corner, clear of wall flights)
  const daisM: THREE.Matrix4[] = [], plinthM: THREE.Matrix4[] = [];
  for (let l = 1; l < LEVELS; l += 2) {
    const y = l * LEVEL_H;
    daisM.push(M(-HALF + 2.6, y + 0.12, -HALF + 2.6, 3.4, 0.24, 3.4));
    plinthM.push(M(-HALF + 2.6, y + 0.24 + (l % 4 === 1 ? 0.55 : 0.35), -HALF + 2.6, 0.9, l % 4 === 1 ? 1.1 : 0.7, 0.9));
  }
  instanced(unitBox, limestone, daisM); instanced(unitBox, limestoneDark, plinthM);

  // ---------- fixed gallery-to-gallery flights against the walls (with nosings)
  const fixedSteps: THREE.Matrix4[] = [], fixedNose: THREE.Matrix4[] = [];
  for (let l = 0; l < LEVELS - 1; l++) {
    const n = 24, rise = LEVEL_H / n, run = 6.5 / n, alongNorth = l % 2 === 0;
    for (let i = 0; i < n; i++) {
      const y = l * LEVEL_H + (i + 0.5) * rise + 0.02;
      if (alongNorth) { fixedSteps.push(M(HALF - 3 - i * run, y, -HALF + 2.2, run + 0.03, rise, 1.6)); fixedNose.push(M(HALF - 3 - i * run - run / 2, y + rise / 2, -HALF + 2.2, 0.03, 0.025, 1.62)); }
      else { fixedSteps.push(M(-HALF + 2.2, y, HALF - 3 - i * run, 1.6, rise, run + 0.03)); fixedNose.push(M(-HALF + 2.2, y + rise / 2, HALF - 3 - i * run - run / 2, 1.62, 0.025, 0.03)); }
    }
  }
  instanced(unitBox, limestone, fixedSteps); instanced(unitBox, nosing, fixedNose, scene, false);

  // ---------- kinetic stair assemblies: treads with nosings, risers, stringers, bronze rails, landings, toned edge
  interface Ksa { id: string; group: THREE.Group; accent: THREE.MeshStandardMaterial; baseY: number; cur: KsaState; color: THREE.Color }
  const ksas: Ksa[] = [];
  for (const def of KSA_LAYOUT) {
    const { id, px, pz, run, w } = def;
    const g = new THREE.Group();
    g.position.set(px, baseY(def), pz);
    const n = Math.round(LEVEL_H / 0.175), rise = (LEVEL_H - 0.5) / n, tread = run / n;
    const treads: THREE.Matrix4[] = [], risers: THREE.Matrix4[] = [], noses: THREE.Matrix4[] = [];
    for (let i = 0; i < n; i++) {
      treads.push(M(0.6 + (i + 0.5) * tread, (i + 1) * rise - 0.03, 0, tread + 0.04, 0.06, w));
      risers.push(M(0.6 + i * tread + 0.02, (i + 0.5) * rise, 0, 0.04, rise, w - 0.02));
      noses.push(M(0.6 + i * tread + 0.015, (i + 1) * rise + 0.002, 0, 0.035, 0.03, w + 0.004)); // dark nosing: crisp stair edges
    }
    instanced(unitBox, ksStone, treads, g); instanced(unitBox, ksStoneDark, risers, g); instanced(unitBox, nosing, noses, g, false);
    const len = Math.hypot(run, LEVEL_H - 0.5), pitch = Math.atan2(LEVEL_H - 0.5, run);
    for (const side of [-1, 1]) {
      const s = box(ksStoneDark, len + 0.3, 0.42, 0.16, 0.6 + run / 2, (LEVEL_H - 0.5) / 2 - 0.12, side * (w / 2 + 0.08), g);
      s.rotation.z = pitch;
      const r = box(bronze, len + 0.2, 0.06, 0.06, 0.6 + run / 2, (LEVEL_H - 0.5) / 2 + 0.95, side * (w / 2 + 0.08), g, false);
      r.rotation.z = pitch;
      for (let k = 1; k < 6; k++) { const t = k / 6; box(bronze, 0.04, 0.95, 0.04, 0.6 + run * t, (LEVEL_H - 0.5) * t + 0.48, side * (w / 2 + 0.08), g, false); }
    }
    box(ksStone, 1.4, 0.3, w + 0.5, 0, -0.1, 0, g);
    box(ksStone, 1.6, 0.3, w + 0.5, 0.6 + run + 0.8, LEVEL_H - 0.6, 0, g);
    const accent = reg(new THREE.MeshStandardMaterial({ color: TONE_HEX.stone, roughness: 0.42, metalness: 0.2, emissive: 0x000000 }));
    box(accent, 1.62, 0.08, w + 0.52, 0.6 + run + 0.8, LEVEL_H - 0.42, 0, g, false);
    box(accent, 1.42, 0.08, w + 0.52, 0, 0.08, 0, g, false);
    box(ksStoneDark, 0.45, 0.5, 0.45, 0, -0.5, 0, g);
    scene.add(g);
    ksas.push({ id, group: g, accent, baseY: g.position.y, cur: { ...CHAPTERS[0].ksa[id] }, color: new THREE.Color(TONE_HEX.stone) });
  }
  // the central bronze spine the assemblies turn about: radius 0.08 m, inside every pivot landing and post (flights start
  // 0.6 m out), and it stops at assembly C's pivot, well below the evidence chamber
  const spineTop = baseY(KSA_LAYOUT[KSA_LAYOUT.length - 1]) + 0.3;
  box(bronze, 0.16, spineTop, 0.16, 0, spineTop / 2, 0, scene, false);

  // ---------- contradiction bridge (level 9, west gallery → C's upper landing; retracts into the gallery edge)
  const bridge = new THREE.Group();
  const bridgeMat = reg(new THREE.MeshStandardMaterial({ color: TONE_HEX.contradicted, roughness: 0.5 }));
  box(limestone, BRIDGE.len, 0.3, BRIDGE.width, BRIDGE.len / 2, 0, 0, bridge); box(bridgeMat, BRIDGE.len, 0.06, BRIDGE.width + 0.02, BRIDGE.len / 2, 0.18, 0, bridge, false);
  bridge.position.set(BRIDGE.x0, BRIDGE.y, BRIDGE.z);
  scene.add(bridge);

  // ---------- suspended evidence chamber (top band): bronze frame, three plates, a soft inner glow when open
  const chamber = new THREE.Group();
  const chamberFrame: THREE.Matrix4[] = [];
  const ch = CHAMBER.half, chH = CHAMBER.halfH;
  for (const [x, z] of [[-ch, -ch], [ch, -ch], [-ch, ch], [ch, ch]]) chamberFrame.push(M(x, 0, z, 0.18, chH * 2, 0.18));
  for (const y of [-chH, chH]) { chamberFrame.push(M(0, y, -ch, ch * 2 + 0.18, 0.18, 0.18)); chamberFrame.push(M(0, y, ch, ch * 2 + 0.18, 0.18, 0.18)); chamberFrame.push(M(-ch, y, 0, 0.18, 0.18, ch * 2)); chamberFrame.push(M(ch, y, 0, 0.18, 0.18, ch * 2)); }
  for (const [x, z] of [[-ch, -ch], [ch, ch]]) chamberFrame.push(M(x, chH + (LEVELS * LEVEL_H - CHAMBER.y - chH) / 2 + 1, z, 0.05, LEVELS * LEVEL_H - CHAMBER.y - chH + 2, 0.05));
  instanced(unitBox, bronze, chamberFrame, chamber);
  const plateMats = [TONE_HEX.stone, TONE_HEX.bronze, TONE_HEX.supported].map((c) => reg(new THREE.MeshStandardMaterial({ color: c, roughness: 0.4, metalness: 0.1, transparent: true, opacity: 0, emissive: c, emissiveIntensity: 0 })));
  plateMats.forEach((m, i) => box(m, 1.0, chH * 1.6, 0.08, -1.3 + i * 1.3, 0, 0, chamber, false));
  chamber.position.set(CHAMBER.x, CHAMBER.y, CHAMBER.z);
  scene.add(chamber);
  const glow = new THREE.PointLight(0xffd9a0, 0, 14, 2);
  glow.position.set(CHAMBER.x, CHAMBER.y, CHAMBER.z);
  scene.add(glow);

  // ---------- light: warm raking key (long shadows across the arcades), cool sky fill, environment reflections
  const hemi = new THREE.HemisphereLight(0xfff8ee, 0x8f826c, 0.62);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xfff1dc, 3.1);
  sun.position.set(44, 58, 16);
  sun.target.position.set(-4, 12, -4);
  sun.castShadow = !opts.lightweight;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -34, right: 34, top: 42, bottom: -20, near: 15, far: 170 });
  sun.shadow.bias = -0.0003;
  sun.shadow.normalBias = 0.025;
  scene.add(sun, sun.target);
  const fill = new THREE.DirectionalLight(0xd8e3ee, 0.45); fill.position.set(-30, 26, 44); scene.add(fill);

  // ---------- state, interpolation and rendering on demand
  let target = 0, current = 0, active = true, raf = 0, dirty = true;
  const camPos = new THREE.Vector3(), camTgt = new THREE.Vector3(), tmpA = new THREE.Vector3(), tmpB = new THREE.Vector3(), proj = new THREE.Vector3();
  const tmpColor = new THREE.Color(), keyA = new THREE.Color(), keyB = new THREE.Color();
  const smooth = (t: number) => t * t * (3 - 2 * t);

  function apply(p: number) {
    const i0 = Math.min(CHAPTERS.length - 1, Math.floor(p)), i1 = Math.min(CHAPTERS.length - 1, i0 + 1), f = smooth(p - i0);
    const a = CHAPTERS[i0], b = CHAPTERS[i1];
    camPos.lerpVectors(tmpA.fromArray(a.cam), tmpB.fromArray(b.cam), f);
    camTgt.lerpVectors(tmpA.fromArray(a.target), tmpB.fromArray(b.target), f);
    camera.position.copy(camPos); camera.lookAt(camTgt);
    camera.updateMatrixWorld(); // annotations are projected below, before render() would refresh the camera matrices
    for (const k of ksas) {
      const sa = a.ksa[k.id], sb = b.ksa[k.id];
      k.group.rotation.y = sa.rot + (sb.rot - sa.rot) * f;
      k.group.position.y = k.baseY + sa.dy + (sb.dy - sa.dy) * f;
      k.color.setHex(TONE_HEX[sa.tone]).lerp(tmpColor.setHex(TONE_HEX[sb.tone]), f);
      k.accent.color.copy(k.color);
      k.accent.emissive.copy(k.color).multiplyScalar(sb.tone === "stone" && sa.tone === "stone" ? 0 : 0.22);
    }
    bridge.position.x = BRIDGE.x0 - (a.bridgeGap + (b.bridgeGap - a.bridgeGap) * f);
    const open = a.chamberOpen + (b.chamberOpen - a.chamberOpen) * f;
    plateMats.forEach((m) => { m.opacity = 0.15 + 0.8 * open; m.emissiveIntensity = 0.25 * open; });
    glow.intensity = opts.lightweight ? 0 : 60 * open;
    chamber.rotation.y = open * 0.5;
    renderer.toneMappingExposure = a.mood.exposure + (b.mood.exposure - a.mood.exposure) * f;
    sun.color.copy(keyA.setHex(a.mood.key)).lerp(keyB.setHex(b.mood.key), f);
    if (opts.onLabels) {
      // annotations follow the same progress value as everything else: the dominant chapter's labels, faded mid-transition
      const labs = (f < 0.5 ? a : b).labels, alpha = labelAlpha(p);
      const w = canvas.clientWidth, h = canvas.clientHeight;
      opts.onLabels(labs.map((l) => {
        proj.fromArray(l.at).project(camera);
        return { text: l.text, tone: l.tone, alpha, x: (proj.x * 0.5 + 0.5) * w, y: (-proj.y * 0.5 + 0.5) * h, visible: proj.z < 1 && Math.abs(proj.x) < 0.98 && Math.abs(proj.y) < 0.98 };
      }));
    }
  }

  // time-based easing: the scene reaches the target with a fixed time constant whatever the frame rate. (Frame-based
  // easing lagged a whole chapter behind the text on slow frames.) Very slow frames snap straight to the target.
  let lastT = 0;
  const TAU = 0.28; // seconds
  function frame(now: number) {
    raf = 0;
    if (!active) return;
    const dt = lastT ? Math.min(1, (now - lastT) / 1000) : 1 / 60;
    lastT = now;
    const k = opts.reducedMotion || dt > 0.25 ? 1 : 1 - Math.exp(-dt / TAU);
    const prev = current;
    const next = current + (target - current) * k;
    const moving = Math.abs(target - next) > 0.0008;
    current = moving ? next : target;
    if (current !== prev || dirty) { // includes the final snap to the target
      apply(current);
      renderer.render(scene, camera);
      stamp();
      dirty = false;
    }
    if (moving) raf = requestAnimationFrame(frame); // idle when settled: no continuous GPU work
    else lastT = 0;
  }
  const kick = () => { if (!raf && active) raf = requestAnimationFrame(frame); };

  function resize() {
    const w = canvas.clientWidth || 1, h = canvas.clientHeight || 1;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, dprCap));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.fov = w / h < 1 ? 50 : w / h < 1.15 ? 42 : 38; // narrower viewports widen the lens so the atrium stays framed
    camera.updateProjectionMatrix();
    dirty = true; kick();
  }

  // renderer counters and the displayed chapter exposed on the canvas for diagnostics and the acceptance script (no globals)
  function stamp() {
    canvas.dataset.drawCalls = String(renderer.info.render.calls);
    canvas.dataset.triangles = String(renderer.info.render.triangles);
    canvas.dataset.sceneProgress = current.toFixed(3);
  }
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
