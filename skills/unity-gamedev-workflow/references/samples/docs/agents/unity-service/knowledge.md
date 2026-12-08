*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# unity-service: the Unity agent and test-runner (a case study)

*Shared rules: `../builder-brief.md` and `../common-knowledge-and-mistakes.md`. The flow: `docs/process/unity-service.md`. This is the knowledge file the agent that built the service left, kept as an example of what a good one holds: where things live, how it works, real runs, what was not built, the onboarding critique, and later lessons added by the next agents.*

## Where things live
- `tools/unity/request.py` (ask: `shot`, `lineup`, `tests`, `status <id>`, `list`), `tools/unity/service/serve.py` (the runner; `describe <id> "text"`, `show <id>`, `--branch`), `.claude/agents/unity-agent.md` (the small-model loop). The `queue/` and `done/` folders under `tools/unity/service/` are gitignored.
- **The queue is the main checkout's** whatever worktree `request.py` runs in (it finds `.claude/worktrees` in its own path); `KIT_SERVICE_DIR` overrides it (used to test without dirtying main).

## How it drives the editor
- **The user's editor has the MAIN checkout's project open**, not a worktree: `unity status` lists the project column; `serve.py` takes the ready row without `.claude` in its path and passes that `--project-path` and `--port`. A worktree has no `Library/Pipeline` port file, so a fallback port with the worktree's project path would be wrong. Consequence: the editor runs the main checkout's code. A branch's change shows only after the master switches the checkout to it (the request's `--branch`) or after the merge.
- **Edit mode only.** A shot is a temporary `Camera` (DontSave) rendered into a RenderTexture in the open main scene: anti-aliasing and exposure fixed (an internal exposure helper reached by reflection), several renders accumulated, read back, written as a PNG, the exposure value logged. It never enters Play and holds ("request waits") when the editor is in Play or compiling. What exists only in play (spawned characters, runtime-built props, the sky's clock) cannot be shot: the result says so, nothing is taken.
- **Free camera** is inline C# through the bridge's `script eval`, so nothing new is compiled in the open editor: no domain reload under the user. Project types resolve in eval; internal members do not (use reflection). A named view goes through the capture tool's `Capture(dir, w, h, only)` (`only` is a substring, so "gate" shoots two). `--time` rotates the scene's sun (noon high, golden low, night below the horizon) and puts it back: approximate, free camera only, because the real clock is play-only.
- **Lineup** calls the size-lineup tool, which does `NewScene`: it replaces the open scene. `serve.py` refuses it over a dirty saved scene and reopens the main scene before the next shot. Paths are `Assets/...` prefabs.
- **Tests** go through `editor_tests.cli("test", "run", "--filter", Class)`, one class per call. **The bridge answers one JSON object per test, a line each, not one document**: a parser that expects one document returns None ("no tests ran" while three passed); `serve.parse_results` reads line by line.
- `script eval` returns its value JSON-quoted; compile warnings come on stderr (harmless).
- A request that has to wait is rewritten with a `waiting` reason, which `request.py status` shows. No batch fallback: bridge down means exit 2 and a reminder to open the editor.

## Real runs (the first day, editor on main)
- A free-camera shot: about 8 seconds, 1600x900, a sound picture of an outdoor scene at golden light (the scene's own sun).
- `tests ModelFitTests`: 3 passed in about 5 seconds.

## Not built
- The old design's `look` (play), `import` and `bake` kinds: dropped (edit mode only; imports and bakes are not for the open editor).
- `--time` on named views; a Scene-view capture; watching the editor's RAM; the branch hand-off stays the master's, by message.
- `serve.py` serves once and exits: the agent loops. No daemon.

## Onboarding critique
- The brief, the common-knowledge file and the service doc were enough to build from. What cost time: nothing said the open editor is the main checkout's project (a worktree builder has no port file and the wrong project path); the service doc still described batch-era kinds that later decisions had made obsolete; a test helper's docstring promised a result parse that failed on the real output. One line in the common file, "the open editor is the main checkout's: its Library holds the port", would have saved a probe.

## Aiming review "after" pictures (a later agent's lessons)
- **Aim as the game's camera rig does** (the player camera script): a pivot at head height over the player's feet, the camera some metres back along yaw and pitch, looking at the pivot: `cam = pivot - back * (cos p sin y, -sin p, cos p cos y)`. The subject then sits mid-frame. A fixed pitch from a fixed distance missed about a third of the views.
- **Yaw can come off the before-picture's compass strip** if the HUD has one: read the strip's letters against the screen centre and convert pixels to degrees. A bug report that gives no camera heading is not "yaw 0" (that aims one fixed way). **Pitch from the horizon**: rows above the centre over the half-height, times tan(fov/2), atan. Know the service camera's field of view.
- **The camera's lift only checks the ground under it**, not leaves: trees without colliders do not stop it. Keep the camera near or check for trees between the pivot and the camera.
- **A night time setting can render black.** Use golden for dusk and noon for morning, or the editor's low sun shines into the lens.
- **Play-only sites:** keep a list of sites, vehicles and props that exist only at runtime (with the script that builds each); check with `GameObject.Find(root)` through the bridge before promising a picture. Root names are the first part of each line in a report's "within N m" list.
- The heavy-job lock waits for free memory (`KIT_MIN_FREE_MB`) before it takes the lock, up to its poll limit each time; at low free memory one serve run can wait many minutes. Other sessions' requests in the queue go first.
- Splat layers near a point: `terrainData.GetAlphamaps(ax, az, 1, 1)`, where ax and az are the point's fractions of the terrain size times the alphamap width and height. Useful to show that a road's ground texture moved.
