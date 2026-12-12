import { test } from "node:test";
import assert from "node:assert/strict";
import { activeChapter, labelAlpha, narrativeProgress, type Span } from "../lib/landing/progress.ts";

// six contiguous articles, 500 px each, starting at `offset` (offset decreases as the user scrolls down)
const spans = (offset: number): Span[] => Array.from({ length: 6 }, (_, i) => ({ top: offset + i * 500, bottom: offset + (i + 1) * 500 }));
const ANCHOR = 400, BAND = 80;

test("the active chapter is always the article under the anchor, at every scroll position (no lead, no lag)", () => {
  for (let scroll = 0; scroll < 3000; scroll += 1) {
    const s = spans(ANCHOR - scroll); // article 0 top sits on the anchor at scroll 0
    const under = s.findIndex((r) => r.top <= ANCHOR && ANCHOR < r.bottom);
    const p = narrativeProgress(s, ANCHOR, BAND);
    assert.equal(activeChapter(p), under, `scroll ${scroll}`);
    const distToBoundary = Math.min(...s.slice(0, -1).map((r) => Math.abs(r.bottom - ANCHOR)));
    if (distToBoundary > BAND) assert.equal(p, under, `scroll ${scroll}: outside a band the chapter is held exactly`);
  }
});

test("at the centre of every article the scene shows exactly that chapter", () => {
  for (let i = 0; i < 6; i++) {
    const s = spans(ANCHOR - (i * 500 + 250));
    assert.equal(narrativeProgress(s, ANCHOR, BAND), i);
  }
});

test("dominant chapter switches exactly at the article boundary", () => {
  for (let i = 0; i < 5; i++) {
    const before = narrativeProgress(spans(ANCHOR - ((i + 1) * 500 - 1)), ANCHOR, BAND);
    const after = narrativeProgress(spans(ANCHOR - ((i + 1) * 500 + 1)), ANCHOR, BAND);
    assert.equal(activeChapter(before), i);
    assert.equal(activeChapter(after), i + 1);
  }
});

test("progress is monotonic forward and identical in reverse (no hysteresis)", () => {
  const fwd: number[] = [], rev: number[] = [];
  for (let scroll = -200; scroll <= 3300; scroll += 5) fwd.push(narrativeProgress(spans(ANCHOR - scroll), ANCHOR, BAND));
  for (let scroll = 3300; scroll >= -200; scroll -= 5) rev.push(narrativeProgress(spans(ANCHOR - scroll), ANCHOR, BAND));
  for (let i = 1; i < fwd.length; i++) assert.ok(fwd[i] >= fwd[i - 1]);
  assert.deepEqual(rev.reverse(), fwd);
  assert.equal(fwd[0], 0);
  assert.equal(fwd[fwd.length - 1], 5);
});

test("labels are fully visible on held chapters and hidden mid-transition", () => {
  assert.equal(labelAlpha(2), 1);
  assert.equal(labelAlpha(2.5), 0);
  assert.ok(labelAlpha(2.1) > 0.5);
});
