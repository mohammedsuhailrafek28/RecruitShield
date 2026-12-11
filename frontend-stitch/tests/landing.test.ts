/**
 * Clearance checks for the kinetic atrium. These back the "collision-free" claim in docs/frontend/ARCHITECTURAL_ENGINE.md:
 * every chapter state AND every interpolated state the scroll can produce between chapters is checked.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { CHAPTERS } from "../lib/landing/chapters.ts";
import { CLEAR, HALF, KSA_LAYOUT, bridgeBox, chamberBox, corners, intersects, ksaVolumes, type KsaState } from "../lib/landing/layout.ts";

const smooth = (t: number) => t * t * (3 - 2 * t);
/** Mirrors engine.apply(): rotation and dy interpolate linearly with the smoothed fraction. */
function samples() {
  const out: { label: string; states: Record<string, KsaState>; gap: number }[] = [];
  for (let i = 0; i < CHAPTERS.length; i++) {
    const a = CHAPTERS[i], b = CHAPTERS[Math.min(CHAPTERS.length - 1, i + 1)];
    for (let s = 0; s <= 20; s++) {
      const f = smooth(s / 20);
      const states: Record<string, KsaState> = {};
      for (const k of KSA_LAYOUT) {
        const sa = a.ksa[k.id], sb = b.ksa[k.id];
        states[k.id] = { rot: sa.rot + (sb.rot - sa.rot) * f, dy: sa.dy + (sb.dy - sa.dy) * f, tone: sa.tone };
      }
      out.push({ label: `chapter ${i + 1}→${Math.min(CHAPTERS.length, i + 2)} @${(s / 20).toFixed(2)}`, states, gap: a.bridgeGap + (b.bridgeGap - a.bridgeGap) * f });
    }
  }
  return out;
}

test("every chapter defines a state for every assembly", () => {
  for (const c of CHAPTERS) for (const k of KSA_LAYOUT) assert.ok(c.ksa[k.id], `missing ${k.id}`);
  assert.equal(CHAPTERS.length, 6);
});

test("assemblies stay inside the void (clear of gallery edges and void columns) at every scroll position", () => {
  for (const s of samples()) for (const k of KSA_LAYOUT) for (const v of ksaVolumes(k, s.states[k.id])) for (const [x, z] of corners(v)) {
    assert.ok(Math.abs(x) <= CLEAR && Math.abs(z) <= CLEAR, `${k.id} reaches (${x.toFixed(2)}, ${z.toFixed(2)}) at ${s.label}`);
  }
});

test("no two assemblies intersect at any scroll position", () => {
  for (const s of samples()) {
    for (let i = 0; i < KSA_LAYOUT.length; i++) for (let j = i + 1; j < KSA_LAYOUT.length; j++) {
      const a = KSA_LAYOUT[i], b = KSA_LAYOUT[j];
      for (const va of ksaVolumes(a, s.states[a.id])) for (const vb of ksaVolumes(b, s.states[b.id])) {
        assert.ok(!intersects(va, vb), `${a.id} intersects ${b.id} at ${s.label}`);
      }
    }
  }
});

test("bridge and evidence chamber never intersect an assembly", () => {
  for (const s of samples()) for (const k of KSA_LAYOUT) for (const v of ksaVolumes(k, s.states[k.id])) {
    assert.ok(!intersects(v, bridgeBox(s.gap)), `${k.id} intersects the bridge at ${s.label}`);
    assert.ok(!intersects(v, chamberBox()), `${k.id} intersects the chamber at ${s.label}`);
  }
});

test("cameras stay on the open (cut-away) side, outside the building footprint", () => {
  for (const [i, c] of CHAPTERS.entries()) assert.ok(c.cam[0] > HALF || c.cam[2] > HALF, `chapter ${i + 1} camera inside the footprint`);
});

test("separating-axis helper detects overlap and separation", () => {
  const a = { cx: 0, cz: 0, hx: 1, hz: 1, rot: 0, y0: 0, y1: 1 };
  assert.ok(intersects(a, { ...a, cx: 1.5 }));
  assert.ok(!intersects(a, { ...a, cx: 2.5 }));
  assert.ok(!intersects(a, { ...a, y0: 1, y1: 2 }));
  assert.ok(intersects(a, { ...a, cx: 2.2, rot: Math.PI / 4 }));
});
