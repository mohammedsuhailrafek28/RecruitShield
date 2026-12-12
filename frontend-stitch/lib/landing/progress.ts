/**
 * Narrative progress: the single source of truth for which chapter is shown, in the text column, the chapter rail, the
 * 3D scene (camera, assembly states, bridge, chamber) and the annotations.
 *
 * A chapter's state is HELD while its article is under the viewport anchor. The scene moves to the next chapter only
 * inside a short band centred on the boundary between two articles. So the chapter you are reading is always the chapter
 * on screen, in both scroll directions. (The previous mapping was "article index + fraction scrolled", which moved the
 * scene toward chapter N+1 while chapter N was still being read, and switched rail and labels halfway through the text.)
 */
export interface Span { top: number; bottom: number }

/**
 * @param spans  article rectangles in viewport coordinates (top < bottom), in reading order, contiguous
 * @param anchor viewport y of the reading line (e.g. 45% of the viewport height)
 * @param band   half-width in px of the transition band around each boundary
 * @returns continuous progress in [0, spans.length − 1]; integer values are "holding" a chapter
 */
export function narrativeProgress(spans: Span[], anchor: number, band: number): number {
  const n = spans.length;
  if (n === 0) return 0;
  for (let i = 0; i < n - 1; i++) {
    const b = spans[i].bottom;
    if (anchor < b - band) return i; // still holding chapter i
    if (anchor <= b + band) return i + (anchor - (b - band)) / (2 * band); // inside the boundary band
  }
  return n - 1;
}

/** The chapter that is "current" for a progress value: the one whose state dominates the scene. */
export const activeChapter = (p: number): number => Math.round(p);

/** Annotation opacity: labels belong to one chapter; they fade out near the middle of a transition instead of jumping. */
export function labelAlpha(p: number): number {
  const f = p - Math.floor(p);
  const d = Math.abs(f - 0.5) * 2; // 1 at a held chapter, 0 at the exact midpoint of a transition
  return Math.min(1, Math.max(0, (d - 0.3) / 0.5));
}
