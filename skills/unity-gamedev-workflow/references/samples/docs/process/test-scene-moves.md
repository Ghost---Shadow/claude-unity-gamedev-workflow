*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# Test scene moves: what could run off the whole-world scene (template)

A plan, not a change. PlayMode tests that load the whole-world scene pay its load time every time, and on a big project that is most of the nightly run. This doc lists which test classes could run in a smaller scene instead, and what each move saves. Keep one per project; update it when a move is made or refused.

## Method

1. **Find the candidates.** Every PlayMode class with a test that loads the whole-world scene (`KIT_MAIN_SCENE`): read it off your generated PlayMode test index (`tools/index/playmode_index.py`), plus the latest run's times (a test never timed counts its class's mean).
2. **What a move saves** is the whole scene's load, not the test's own work: (whole-scene load) minus (small-scene load). Measure both once; a test that runs for minutes saves the same few seconds as a quick one. A class on a shared fixture loads the scene once for all its tests, so a move saves one load, whatever its size.
3. **What each class reaches** is read from its file: its SetUp, its tests' names and bodies where the name doesn't say, and the systems' boot conditions. Where the call isn't clear, the note says "worth a look".
4. **Try an existing small scene before a new cut.** A new cut (a scene with one area kept whole) is only needed where a test looks at the building or terrain itself.
5. **Prerequisite first:** anything that boots only when the scene is named "Main" needs one shared check (`ValleyScenes.Is(name)`-style list of whole-world-like scenes) so it also boots in the cuts. Small, low risk.
6. **A statics check.** Tests in one run load many scenes; any static that remembers a scene object must look again in a new scene. After moving a class, run it once after a whole-scene class and once before one.
7. **Every test that stays gets its reason on its line** (a `[WholeWorld]` attribute with a comment), so the next pass doesn't move it back.

## Columns

- **Saved (min):** tests moved times the per-test saving, never more than the class's minutes in the whole scene.
- **Effort:** S an attribute or two, M a boot check or a new cut, L a rewrite.
- **Risk:** how likely the test passes in the small scene for nothing, or fails for a reason that isn't the game's (low, medium, high).

## Not worth moving

- Classes on a shared fixture (one load each, a few seconds at most).
- Classes where the world is the subject (placement, rendering, far-LOD, whole-map checks).
- Load-time tests, and boot tests.
- A multi-step flow played end to end (the whole chain is the point).

## Classes where only some tests need the whole scene

Mark the rest and put the whole-scene attribute on these, or split the class (the class name stays the filter either way). List each with the tests that stay and why.

## The table, by minutes saved

| Class | Whole-scene tests (minutes) | What it needs | Target | Saved (min) | Effort | Risk | Note |
|---|---|---|---|---|---|---|---|
| `CounterTests` (invented) | 14 (2.1 min) | one counter object, its ledger, prompts; no terrain | small scene, 13 tests | 1.0 | S | low | 13 already in the small scene; the rest are newer tests the pass never reached. Keep the one that checks the placement against the world. |
| `SiteBuildTests` (invented) | 21 (3.8 min) | one site, built at run time, and the road to it | new "site" cut, 19 tests | 1.4 | M | medium | Needs a cut with the site's rectangle kept whole; its boot check must also pass there. |
| `WorldLayoutTests` (invented) | 9 (1.2 min) | every site's footprint | stays | 0 | - | - | The world is the subject. |

## Totals

Write the sum at the top once the table is filled: minutes saved of the nightly total, and how many come from moves that need no new scene (do those first).
