/** Six deterministic chapter states for the kinetic atrium (pure data; checked by tests/landing.test.ts). */
import { BRIDGE, CHAMBER, HALF, LEVEL_H, LEVELS, type KsaState, type Tone } from "./layout.ts";

export type { KsaState, Tone };
export interface ChapterDef {
  cam: [number, number, number];
  target: [number, number, number];
  ksa: Record<string, KsaState>;
  bridgeGap: number; // 0 = connected; >0 = retracted (contradiction)
  chamberOpen: number; // 0..1, evidence chamber revealed
  labels: { text: string; at: [number, number, number]; tone?: Tone }[];
  /** lighting mood: exposure and key-light colour (subtle; each chapter reads differently) */
  mood: { exposure: number; key: number };
}

const deg = (d: number) => (d * Math.PI) / 180;
const S = (rot: number, tone: Tone = "stone", dy = 0): KsaState => ({ rot: deg(rot), dy, tone });
/** A point on a flight: storey `level`, heading `rot` (degrees; 0 = +x, 90 = −z), `r` metres from the spine. */
const on = (level: number, rot: number, r = 4, up = 2.6): [number, number, number] =>
  [r * Math.cos(deg(rot)), level * LEVEL_H + up, -r * Math.sin(deg(rot))];

/**
 * Headings: 0° runs toward +x, 90° toward the north wall (−z), 180° toward the west wall (−x), 270° toward +z.
 * C sits at 180° whenever the bridge is connected: its upper landing then meets the bridge deck end to end.
 * Camera keyframes are all on the open (cut-away) side, so no wall or gallery stands between camera and target.
 */
export const CHAPTERS: ChapterDef[] = [
  { // 1 The promise: the whole atrium; nine flights spiral about the spine
    cam: [47, 26, 43], target: [-4, 22.5, -4], bridgeGap: 0, chamberOpen: 0, mood: { exposure: 0.93, key: 0xfff1dc },
    ksa: { A: S(20), B: S(60), P1: S(100), P2: S(140), P3: S(220), P4: S(260), S1: S(300), S2: S(340), C: S(180) },
    labels: [{ text: "10-level limestone atrium", at: [-HALF + 3, LEVELS * LEVEL_H + 1, -HALF + 3] }, { text: "Nine kinetic stair assemblies", at: on(1, 60, 4.5) }],
  },
  { // 2 Independent verification: four flights turn to four separate destinations, each with its own status
    cam: [29, 19, 32], target: [0, 17, 0], bridgeGap: 0, chamberOpen: 0, mood: { exposure: 0.94, key: 0xfff4e6 },
    ksa: { A: S(20), B: S(60), P1: S(90, "supported"), P2: S(0, "supported"), P3: S(270, "unresolved"), P4: S(180, "unresolved"), S1: S(300), S2: S(340), C: S(180) },
    labels: [
      { text: "Company existence · supported", at: on(2, 90, 4.5), tone: "supported" },
      { text: "Vacancy existence · supported", at: on(3, 0, 4.5), tone: "supported" },
      { text: "Recruiter identity · unresolved", at: on(4, 270, 4.5), tone: "unresolved" },
      { text: "Authorization · not reached", at: on(5, 180, 4.5), tone: "unresolved" },
    ],
  },
  { // 3 Source convergence: three "independent" upper routes align into one continuous line
    cam: [24, 33, 40], target: [-4, 31, 0], bridgeGap: 0, chamberOpen: 0, mood: { exposure: 0.9, key: 0xffeccc },
    ksa: { A: S(20), B: S(60), P1: S(90, "supported"), P2: S(0, "supported"), P3: S(270, "unresolved"), P4: S(180, "unresolved"), S1: S(180, "unresolved"), S2: S(180, "unresolved"), C: S(180, "unresolved") },
    labels: [{ text: "3 routes, 1 upstream source", at: on(7, 180, 4.5, 3.2), tone: "unresolved" }, { text: "Copies count once", at: on(6, 180, 2.5, 1.2) }],
  },
  { // 4 Contradiction: C swings off its line and the bridge retracts into the gallery
    cam: [28, 38, 26], target: [-6, 34.2, 0], bridgeGap: 2.4, chamberOpen: 0, mood: { exposure: 0.85, key: 0xf2e8e6 },
    ksa: { A: S(20), B: S(60), P1: S(90, "supported"), P2: S(0, "supported"), P3: S(270, "contradicted"), P4: S(180, "unresolved"), S1: S(180, "unresolved"), S2: S(180, "unresolved"), C: S(215, "contradicted") },
    labels: [{ text: "Contradiction: the bridge does not reach", at: [BRIDGE.x0 + 1, BRIDGE.y + 1.6, BRIDGE.z], tone: "contradicted" }, { text: "Recruiter identity · contradicted", at: on(4, 270, 4.5), tone: "contradicted" }],
  },
  { // 5 Intelligence: the upper flights part to open a sightline to the suspended evidence chamber
    cam: [17, 31, 20], target: [0, 38.4, 0], bridgeGap: 2.4, chamberOpen: 1, mood: { exposure: 0.96, key: 0xffe2b8 },
    ksa: { A: S(20), B: S(60), P1: S(90, "supported"), P2: S(0, "supported"), P3: S(270, "contradicted"), P4: S(180, "unresolved"), S1: S(135, "unresolved"), S2: S(225, "unresolved"), C: S(215, "contradicted") },
    labels: [{ text: "Rules · trained model · evidence safeguard", at: [CHAMBER.x, CHAMBER.y + CHAMBER.halfH + 0.8, CHAMBER.z], tone: "bronze" }, { text: "Only grounded quotes can raise risk", at: [CHAMBER.x, CHAMBER.y - CHAMBER.halfH - 0.4, CHAMBER.z] }],
  },
  { // 6 Resolution: verified routes align toward the north gallery; unresolved and contradicted ones stay visibly apart
    cam: [49, 33, 49], target: [-3, 19.5, -3], bridgeGap: 2.4, chamberOpen: 0.4, mood: { exposure: 0.99, key: 0xfff6ea },
    ksa: { A: S(90, "supported"), B: S(90, "supported"), P1: S(90, "supported"), P2: S(90, "supported"), P3: S(270, "contradicted"), P4: S(180, "unresolved"), S1: S(135, "unresolved"), S2: S(225, "unresolved"), C: S(215, "contradicted") },
    labels: [{ text: "The path that holds up", at: on(2, 90, 4.5), tone: "supported" }, { text: "Still unresolved", at: on(5, 180, 4.5), tone: "unresolved" }],
  },
];
