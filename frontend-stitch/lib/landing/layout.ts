/**
 * Pure geometry for the kinetic atrium (no three.js, no DOM), shared by the renderer and the clearance tests.
 * All dimensions in metres. Assembly local frame: pivot at origin, flight rises along +x, width along z.
 */
export const LEVELS = 10;
export const LEVEL_H = 4.2;
export const HALF = 18;
export const VOID = 9;
/** Assemblies must stay inside this half-width so they clear gallery slab edges and the void-edge columns (0.45 m half-width + margin). */
export const CLEAR = VOID - 0.6;

export type Tone = "stone" | "supported" | "contradicted" | "unresolved" | "bronze";
export interface KsaState { rot: number; dy: number; tone: Tone }
export interface KsaDef { id: string; level: number; px: number; pz: number; run: number; w: number }

export const RUN = 5.9;
export const PIVOT_LANDING = 1.4; // local x ∈ [-0.7, 0.7]
export const UPPER_LANDING = 1.6;
export const RAIL_H = 1.05;
export const POST_DROP = 0.75; // pivot post below the landing

/** All nine assemblies turn about one central bronze spine; each occupies its own storey band. */
export const KSA_LAYOUT: KsaDef[] = (
  [["A", 0, 2.2], ["B", 1, 2.2], ["P1", 2, 1.8], ["P2", 3, 1.8], ["P3", 4, 1.8], ["P4", 5, 1.8], ["S1", 6, 1.8], ["S2", 7, 1.8], ["C", 8, 1.8]] as const
).map(([id, level, w]) => ({ id, level, px: 0, pz: 0, run: RUN, w }));

export const baseY = (k: KsaDef) => k.level * LEVEL_H + 0.25;

/**
 * Contradiction bridge: a short deck from the west gallery face (level 9) to assembly C's upper landing when C points
 * due west (rot 180°). In the contradiction chapter it retracts westward under the gallery floor by `gap`.
 */
export const BRIDGE = { level: 9, z: 0, x0: -VOID, len: 0.75, width: 1.8, y: 8 * LEVEL_H + 0.25 + (LEVEL_H - 0.6) };
/** Suspended evidence chamber, hung in the empty top band (above every assembly) so nothing can pass through it. */
export const CHAMBER = { x: 0, y: 40.2, z: 0, half: 2.0, halfH: 1.5 };

export interface Box2 { cx: number; cz: number; hx: number; hz: number; rot: number; y0: number; y1: number }

/**
 * Conservative collision volumes for one assembly in a given state: a vertical prism over a rotated rectangle for the
 * pivot landing and post, for each quarter of the flight (bounded by the stair's real height over that quarter, from
 * the stringer underside to the top of the handrail), and for the upper landing.
 */
export function ksaVolumes(k: KsaDef, s: KsaState): Box2[] {
  const rise = LEVEL_H - 0.5, y = baseY(k) + s.dy, hw = k.w / 2 + 0.3; // half-width includes stringers + rail posts
  const h = (x: number) => Math.min(1, Math.max(0, (x - 0.6) / k.run)) * rise;
  const parts: [number, number, number, number][] = [[-0.75, 0.6, y - POST_DROP - 0.1, y + 0.3]];
  for (let q = 0; q < 4; q++) {
    const x0 = 0.6 + (k.run * q) / 4, x1 = 0.6 + (k.run * (q + 1)) / 4;
    // ±0.15 m covers stringer and handrail overhang past the quarter boundaries
    parts.push([x0 - 0.15, x1 + 0.15, y + h(x0 - 0.15) - 0.6, y + h(x1 + 0.15) + RAIL_H + 0.1]);
  }
  const xl = 0.6 + k.run;
  parts.push([xl, xl + UPPER_LANDING + 0.1, y + rise - 0.9, y + rise + 0.2]); // landing slab + toned edge strip
  const c = Math.cos(s.rot), sn = Math.sin(s.rot);
  return parts.map(([x0, x1, y0, y1]) => {
    const lx = (x0 + x1) / 2;
    // three.js rotation.y: local (x, z) → world (x cosθ + z sinθ, −x sinθ + z cosθ)
    return { cx: k.px + lx * c, cz: k.pz - lx * sn, hx: (x1 - x0) / 2, hz: hw, rot: s.rot, y0, y1 };
  });
}

export function corners(b: Box2): [number, number][] {
  const c = Math.cos(b.rot), s = Math.sin(b.rot);
  return [[1, 1], [1, -1], [-1, -1], [-1, 1]].map(([a, d]) => {
    const lx = a * b.hx, lz = d * b.hz;
    return [b.cx + lx * c + lz * s, b.cz - lx * s + lz * c] as [number, number];
  });
}

/** Separating-axis test for two rotated rectangles, plus vertical interval overlap. */
export function intersects(a: Box2, b: Box2): boolean {
  if (a.y1 <= b.y0 || b.y1 <= a.y0) return false;
  const ca = corners(a), cb = corners(b);
  for (const poly of [ca, cb]) {
    for (let i = 0; i < 4; i++) {
      const [x1, z1] = poly[i], [x2, z2] = poly[(i + 1) % 4];
      const nx = z2 - z1, nz = x1 - x2;
      const pa = ca.map(([x, z]) => x * nx + z * nz), pb = cb.map(([x, z]) => x * nx + z * nz);
      if (Math.max(...pa) <= Math.min(...pb) || Math.max(...pb) <= Math.min(...pa)) return false;
    }
  }
  return true;
}

export const bridgeBox = (gap: number): Box2 => ({ cx: BRIDGE.x0 - gap + BRIDGE.len / 2, cz: BRIDGE.z, hx: BRIDGE.len / 2, hz: BRIDGE.width / 2, rot: 0, y0: BRIDGE.y - 0.2, y1: BRIDGE.y + 0.25 });
export const chamberBox = (): Box2 => ({ cx: CHAMBER.x, cz: CHAMBER.z, hx: CHAMBER.half + 0.1, hz: CHAMBER.half + 0.1, rot: 0, y0: CHAMBER.y - CHAMBER.halfH - 0.1, y1: CHAMBER.y + CHAMBER.halfH + 0.1 });
