# Kinetic atrium: the landing-page engine

Files: `frontend-stitch/lib/landing/engine.ts` (three.js r187 renderer), `lib/landing/layout.ts` (pure geometry),
`lib/landing/chapters.ts` (six chapter states), `components/landing/Labyrinth.tsx` (lifecycle and fallbacks),
`app/page.tsx` (editorial narrative). Tests: `tests/landing.test.ts`.

## The structure

The atrium is an original monumental design. It does not copy any existing building or artwork.

- **Shell.** The footprint is 36 × 36 m, with 10 storeys of 4.2 m (42 m in total) around an 18 × 18 m central void.
  Limestone galleries carry balustrades and bronze handrails, and the walls have arched bays. Fixed flights against
  the walls connect each pair of galleries.
- **Cutaway.** Only the north and west walls and galleries are built. The south and east sides, which face the camera,
  are omitted, and every camera keyframe sits on that open side. Slabs therefore never occlude the scene and the camera
  never clips through walls. This fixes the Stitch prototype's problems with occluding slabs and camera clipping.
- **Kinetic stair assemblies.** There are nine assemblies: A, B, P1–P4, S1, S2 and C. All of them turn about **one central
  bronze spine**, and each occupies its own storey band.
  - Each assembly has instanced treads and risers, stringers, handrails with posts, a pivot landing, an upper landing,
    and a toned edge strip whose colour carries evidence status:
    teal = supported, burgundy = contradicted, amber = unresolved.
- **Contradiction bridge.** A short deck runs from the level-9 west gallery and meets C's upper landing end to end when
  C faces due west. In chapter 4, C swings off that line and the deck retracts into the gallery edge.
- **Evidence chamber.** A bronze frame holding three plates (rules, trained model, safeguard) hangs in the top band,
  above every assembly. It opens in chapter 5.

## Collision freedom: what is proven and how

`tests/landing.test.ts` checks these properties at every chapter state **and** at 21 interpolated positions between
each pair of consecutive chapters. The interpolation uses the same smoothstep and linear interpolation that
`engine.apply()` uses.

1. **Every assembly stays inside the void.** All parts remain within 8.4 m of the centre on both axes, which clears the
   gallery edges (9 m) and the void-edge columns (0.45 m half-width).
2. **No two assemblies intersect.**
3. **No assembly intersects the bridge (at its current retraction) or the evidence chamber.**
4. **Every camera sits outside the built footprint, on the cut-away side.**

Each assembly's collision volume is a set of vertical prisms over rotated rectangles:

- the pivot landing and post;
- each quarter of the flight, bounded by the stair's real height over that quarter (from the stringer underside to the
  handrail top, with 0.15 m of overhang);
- the upper landing.

Intersection uses a separating-axis test with vertical-interval overlap. The volumes are conservative: they are larger
than the meshes.

Because all pivots share one axis, adjacent storeys are separated whatever their relative rotation. A storey's upper
flight is always above the next storey's lower flight, and a storey's upper landing is always at least 6.5 m from the
spine. This is why chapter 3 can align S1, S2 and C into one continuous line. An earlier design with offset pivots and
longer flights **failed** these tests (flights reached past the void edge and adjacent flights collided), and was replaced.

**Not covered:** the fixed wall flights and arches are static and lie outside the void, so they are not in the test.
Labels are HTML overlays and cannot collide.

## Chapters

| # | Headline | Scene state |
|---|---|---|
| 1 | Not every path leads to opportunity. | Wide view; the nine flights spiral about the spine |
| 2 | Legitimacy is not transferable. | P1–P4 turn to four compass points with separate statuses (two supported, two unresolved) |
| 3 | More sources do not always mean more proof. | S1, S2 and C align into one continuous line: "3 routes, 1 upstream source" |
| 4 | The contradiction changes everything. | C turns burgundy and swings off its line; the bridge retracts; P3 turns contradicted |
| 5 | Follow the evidence. Question the assumptions. | S1 and S2 part; the camera looks up into the opened evidence chamber |
| 6 | Find the path that holds up. | A, B, P1 and P2 align north in teal; contradicted and unresolved flights stay apart |

Scroll progress comes from where each chapter article sits relative to the viewport midpoint, so it is continuous from
0 to 5. Rendering eases toward that target. The interpolation is deterministic: each chapter state is fixed data, so
scrolling back reverses the scene exactly.

## Performance design

- **Render on demand.** A `requestAnimationFrame` loop runs only while the eased value is still moving. When the scene
  settles, the GPU is idle.
- **Instancing.** Treads, risers, balusters, rails, slabs, arches, piers, columns and wall flights are all drawn as
  `InstancedMesh`, with one shared unit box geometry.
- **Measured** (headless Chrome with SwiftShader software rendering, 1440 × 900): about 203–281 draw calls per frame,
  shadow pass included, and about 121k–124k triangles. These are counts from `renderer.info`, **not frame rates**. No
  frame rate has been measured on real hardware; see VISUAL_ACCEPTANCE.md.
- **Device pixel ratio.** Capped at 1.6, or at 1 in lightweight mode. Lightweight mode also turns off shadows and
  antialiasing. A toggle is shown in the viewport.
- **Code splitting.** three.js and the engine load only on `/`, through `next/dynamic` and a dynamic import. The chunk is
  553 KB raw and 137 KB gzipped. A browser check confirmed that `/app` and `/app/research` do not request it.
- **Lifecycle.**
  - An `IntersectionObserver` and the `visibilitychange` event pause rendering when the scene is off-screen or the tab
    is hidden.
  - A `ResizeObserver` resizes the renderer; the field of view widens on narrow aspect ratios.
  - On unmount, the engine disposes of every instanced mesh, material and geometry, then calls `renderer.dispose()` and
    `forceContextLoss()`.

## Fallbacks

| Condition | Behaviour |
|---|---|
| Viewport under 1024 px | No WebGL. A static SVG drawing sits under the first chapter, and all six chapters render as text cards |
| WebGL unavailable / creation throws | Static drawing with an explanatory caption |
| `webglcontextlost` | Engine disposed, static drawing shown, caption explains |
| `prefers-reduced-motion` | The scene jumps to each chapter state with no easing (no animated camera moves) |
| Before the module loads | The static drawing is the dynamic-import placeholder |

The six headlines and their text are ordinary HTML in every mode, so the narrative never depends on WebGL.

## Simplifications (honest list)

- There is no physically based stone texture. Materials are flat `MeshStandardMaterial` colours under ACES tone mapping
  with one directional light (shadows on) plus hemisphere and fill lights.
- The bridge is short (0.75 m) because C's upper landing must stay within the 8.4 m clearance. The contradiction is
  carried more by C's swing and colour than by the length of the gap.
- Assemblies only rotate. The `dy` (vertical shift) channel exists in the engine but every chapter sets it to 0, because
  vertical shifts broke storey-band separation in the tests.
