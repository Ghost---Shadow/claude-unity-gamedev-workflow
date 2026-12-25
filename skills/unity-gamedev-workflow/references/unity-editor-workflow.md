# Unity editor workflow

How Claude works with the user's open Unity editor: the bridge, compiling, testing, the request queue, and the picture pipeline with its traps. Learnt on a real project; the traps are real, the specifics are generalised. Paths are repo-relative unless marked `<...>`. Project-specific values (editor path, project folder, main scene, assembly prefix) are settings (`UNITY_EXE`, `UNITY_PROJECT`, `KIT_MAIN_SCENE`, `KIT_ASSEMBLY_PREFIX`, ...), set in the environment or `kit.config.json` (see `scripts/kitconfig.py`).

The rule behind all of it: **the user leaves the editor open. Claude works through it, not beside it.** Reasons are in `references/coordinator-seeds.md` (`editor-open-use-it`, `screenshots-and-compiles-through-editor`, `unity-service-async`).

## 1. The bridge

- The project has Unity's Pipeline package (`com.unity.pipeline`). With the editor open, the `unity` CLI (`KIT_UNITY_CLI`, default: `unity` on PATH) drives that editor live: edits to a scene while the editor is on.
- The package writes `<project>/Library/Pipeline/.unity-pipeline-port`: JSON with `port` and an `evalToken`. The scripts read the port (or take `KIT_BRIDGE_PORT`). **Read `port` only. Never print the token.**
- The CLI's own flags go **before** the command name. After it they are read as the command's parameters and rejected:
  - `unity command --port <port> --project-path "<project>" --format json invoke_menu --path "Tools/..." --caller plugin --skill unity-cli`
  - `unity command --port <port> --project-path "<project>" --format json script eval --caller plugin --skill unity-cli '<C#; return "...";>'` runs C# in the editor and returns its value, JSON-quoted.
  - `unity command --query <word> --port ...` searches the editor's commands (hundreds: scenes, GameObjects, play mode, capture, tests).
  - `... test run --filter <Class> --timeout 600` runs tests. The answer is **one JSON object per test, a line each**, not one document: a parser that expects one document says "no tests ran" while three passed.
- `unity status` can say a pipeline load is pending although the bridge answers (a CLI beta against a newer package), and drops an editor whose heartbeat is stale (unfocused, or not started by the Hub). Ask the port directly: `script eval 'return "ok";'`. Pin the port.
- A newly added package loads only when the editor refreshes: ask the user to click into Unity, or `AssetDatabase.Refresh()` through eval.
- **An unfocused editor does not tick**, so it never notices changed scripts (tests then run the old code; "no tests matched" for a merged class). Keep it ticking: `unity command ... editor set_auto_tick --enabled true --interval-ms 100`. `serve.py` does it.
- **A modal dialog blocks the bridge** ("scene modified externally, reload?"): `script eval` answers with the dialog's text and buttons and nothing dismisses it. Changing a scene file on disk under an open scene (branch switch, merge, rebuild) raises it. Put an empty scene up first (`EditorSceneManager.NewScene(EmptyScene, Single)`), or close the editor.
- Game types resolve in eval by their full name (`<YourNamespace>.<Type>`); `internal` members do not (use reflection).
- Compile warnings arrive on stderr and are mostly harmless noise.
- **Do not hand-roll wait loops.** One loop matched `stFalseFalse` while the editor answered `st FalseFalse`, never saw "done" and spent minutes. Use `serve.py`'s `wait_ready(b, log)`: refresh, then wait until the editor is listed, answers with a real scene path, and is not compiling, three checks running (the bridge drops across a domain reload and answers an error object meanwhile). Cap any wait at a minute or two.
- Never enter Play while the service is mid-request: the runner cannot restore its scene ("This cannot be used during play mode") and the test run is cut short.
- Never close or kill the user's editor process. Restart rules: `references/coordinator-seeds.md` `editor-restart-when-leaked`.

## 2. Compiling

**Editor open (the normal case): compile in the editor.**
1. `unity command ... script eval 'UnityEditor.AssetDatabase.Refresh(); return "refreshed";'`
2. Wait until ready (`serve.wait_ready`, above).
3. Read `UnityEditor.EditorUtility.scriptCompilationFailed` through eval, and the errors: `grep "error CS" <project>/Logs/Editor.log` (each message repeats per assembly and per compile: count unique lines).
4. Never `compile_check.py` beside an open editor: it queues on the heavy lock and loads the RAM a second time. It refuses when `<project>/Temp/UnityLockfile` exists (the editor or a batch run has the project open); `--force` is for a stale file after a crash.

**Editor closed only, or a worktree the editor is not on** (it has no lockfile): `tools/unity/compile_check.py`.
- `timeout 600 python tools/unity/compile_check.py --rsp-project <main checkout>/<project> --tests --warnings` (or `KIT_RSP_PROJECT`). A worktree has no Library of its own, so it borrows another checkout's `Library/Bee` option files (`.rsp`) and compiles this checkout's sources.
- It compiles with Unity's own Roslyn (`<Unity>/Editor/Data/DotNetSdk`, found from `UNITY_EXE`), without starting Unity. **Editor closed only**: a second compiler beside an open editor costs minutes of RAM and SSD, so with the editor open compile through it (above).
- **Always `--tests` when any test changed**: without it the test assemblies are not built (a duplicate helper and two bad lines once slipped through and wasted a whole run). `--only <text>` keeps errors whose path has that text (another session's half-written file). `--warnings` prints every warning under `Assets/` and fails on any: the user wants a clean console, even for harmless warnings.
- **It exits 0 even on COMPILE FAILED.** Read the last line: it must be `COMPILE OK`. Read the first lines too: a runtime error is printed before the test errors it causes.
- A lock queues parallel runs. It can die of memory while a batch Unity holds several GB: wait, do not retry in a loop.
- It depends on the project's assembly names (`KIT_ASSEMBLY_PREFIX`) and on how Unity lays out `Library/Bee` for your version. Check both after a Unity upgrade.

## 3. Testing

- **EditMode first, always** (`references/coordinator-seeds.md` `testing-editmode-first`). In the open editor, **one class at a time**: `python tools/unity/editor_tests.py ClassA ClassB` (`--refresh` first for new or changed scripts). Never the whole suite with the editor open. It prints a line per failing test and a total; exit 1 on any failure or a class that matched no test.
- Through the service: `python tools/unity/request.py tests "ClassA;ClassB"`. The editor runs the main checkout's code (section 4).
- **PlayMode runs and whole suites: overnight or on request, editor closed**, through `tools/unity/test.sh <tag> "PlayClasses" "EditClasses"` (it compiles, runs the EditMode classes named, then the PlayMode classes, and compares the real save's md5 before and after when `KIT_SAVE_PATH` is set: `SAVE CHANGED` means stop). Results go to `KIT_TEST_OUT` (default: a `kit-tests` folder in the OS temp dir) as `<tag>_*.xml`; `tools/unity/results.py <xml>` summarises.
- Keep an index of PlayMode classes with their scene and time (`tools/index/playmode_index.py`), and tiers on top of it: `single` (the box's test), `changed:<from>..<to>` (a block done), `smoke` (a dozen classes before a playtest build), `nightly` (everything), `pictures` (explicit, on demand), `probes` (only when asked).
- Small-scene attributes: a PlayMode class declares the smallest scene it needs (a room, a road, a story cut). A scene that holds the whole world is for a handful of tests at most, and those are switched off by a flag until the user lifts it.
- Test hygiene that cost real time:
  - Class-level `[Timeout(90000)]` on PlayMode, `[Timeout(60000)]` on EditMode (Unity ignores the assembly-level one).
  - Statics that remember scene objects must look again in a new scene; scene statics reset on `sceneUnloaded`. Never unload the runner's scene. Build isolated worlds far from the origin or in their own scene.
  - Bound loops by time, not frames (batch frames are tiny). Bone tests need `AlwaysAnimate`; camera lerps need `Time.captureDeltaTime`. Screenshot tests render to a RenderTexture and call `cam.Render()` each frame.
  - A `Debug.Log` in code an EditMode test calls fails every test that ends with `LogAssert.NoUnexpectedReceived()`: log from the batch entry instead.
  - A test that is "flaky by class order" is usually a static a class set and did not reset in its TearDown.
  - A null string comes back from a save as `""`: a "has it changed?" check that treats them differently rewrites the asset on every bake.
  - Test memory: a per-test memory log (a `TestRunCallback` writing a CSV, enabled by an env var) plus a guard that kills the runner when *available* memory (free + standby) drops under `KIT_MIN_FREE_MB`. Assembly actions are ignored by Unity's runner.
- Commit before a run: it tests the commit, not the working tree. Say which commit a result belongs to.

## 4. The request queue (the Unity service)

Who touches Unity: the **unity-agent** (Haiku) alone drives the open editor; **master** runs builds, scene rebuilds, whole suites and branch switches; **everyone else** (builders, other sessions) never starts Unity: they send requests and keep working.

### Asking (builders and sessions)
```
python tools/unity/request.py shot <view|x,y,z,yaw,pitch> [--time noon|golden|night] [--branch b] [--note text]
python tools/unity/request.py lineup <Assets/...prefab paths...> [--branch b]
python tools/unity/request.py tests "ClassA;ClassB" [--branch b]
python tools/unity/request.py status <id>      # the result, or why it is waiting
python tools/unity/request.py list             # the queue and the last answers
```
- Each prints an id at once. **Carry on; read the answer later.** Never block on it.
- `--note` says what a right picture shows. Pass `--` before a spec that starts with a minus sign.
- The queue is the **main checkout's** (`tools/unity/service/queue/` and `done/`, gitignored) whichever worktree you ask from. `KIT_SERVICE_DIR` overrides it (for testing without dirtying main).
- Answers: `done/<id>/result.json` (`ok`, `summary`, `pictures`, the agent's one-line `description`), the pictures, `log.txt`.

### Serving (the unity-agent)
- `python tools/unity/service/serve.py` takes the oldest request, does it through the bridge, writes `done/<id>/`, and exits when the queue is empty. The agent loops it (`.claude/agents/unity-agent.md`; sample: `references/samples/claude/unity-agent.md`), reads each picture, and writes one line with `serve.py describe <id> "<line>"`. Subcommands: `--branch` (list the branches waiting requests need), `show <id>`.
- Exit 2 = the bridge does not answer: the agent says first thing in its report that the user must open the editor. Requests wait; there is **no batch fallback**.
- Held with a reason (shown by `status`): editor in Play mode, compiling, or an unsaved scene a lineup would replace.
- `editor` is the **main checkout's project**. A worktree has no `Library/Pipeline` port file, and its `--project-path` would be wrong. So the editor runs the main checkout's code: a branch's change shows only after the merge, or after the service checks that branch out.
- **Branch requests:** `--branch` makes `serve.py` check the commit out (detached) in the main checkout, put an empty scene up first, wait for the editor's compile (a minute or two), serve every request for it, then check the original branch out again. Only with a clean tree (the user's notes file and the IDE solution file aside); otherwise the request waits. A branch already merged into the checkout is served without a switch.
- **Trap: detached checkout.** While the service serves a branch, the main checkout is detached on it, and a master commit or merge lands there, not on main. Guard hooks (not versioned; re-add after a fresh clone) in `.git/hooks/pre-commit` and `.git/hooks/pre-merge-commit`:
  ```sh
  #!/bin/sh
  if ! git symbolic-ref -q HEAD >/dev/null; then
    echo "Refused: HEAD is detached (the Unity service may be on an agent's branch: python tools/unity/request.py list). Wait for it to switch back." >&2
    exit 1
  fi
  ```
  Before committing in the main checkout: `python tools/unity/request.py list`.
- **Trap: the reload dialog** (section 1). The service puts an empty scene up before each switch; master does the same before a merge that changes scenes with the editor open.
- The unity-agent's rules: edit mode only (never press Play); one camera render or one test class at a time (never a suite, a rebuild, a bake, an import); never batch Unity; never touch the queue files or a `result.json` by hand (`describe` is the one way); never close the editor; never print the token. Its description of a picture is a first look, not a verdict: the builder reads the picture.
- When the user takes over the editor, they halt everything first. While they have it, requests wait.

**An agent's play mode runs on a copy of the saves.** A shots agent once entered play in the user's editor without the copy: the game ran on the user's own save folder, filed two bug reports there and then froze; the saves survived by luck. Two layers, so no agent has to remember:
- The tour copy: the project's save code reads a SessionState key (`<project>.TourSaves`, say) at `SubsystemRegistration` and, when it is set, uses that folder instead of `persistentDataPath`.
- Automatic: `serve.py`'s `Bridge.eval` prepends a line that stamps SessionState `Kit.AgentEvalAt` (`KIT_AGENT_STAMP_KEY` renames it; UTC ticks) on every eval. The save code makes a fresh copy of the saves into a temp folder and plays on it whenever that stamp is under 15 minutes old and no key is set. The user's own play later on is untouched. Tests: the window, a fresh copy, never the real folder itself. (A snippet that starts with `using` is sent as it is, unstamped.)
- Still, before anything else in an agent's play: read the save folder through the bridge, and stop if it is the real one. Expect the editor to need a restart after a long agent play session (it grew to 15 GB on a big project).

## 5. The picture pipeline

### What a shot is
- A **temporary Camera** (`HideFlags.DontSave`) rendered into a RenderTexture in the open scene, in **edit mode**: temporal anti-aliasing on, exposure snapped fixed for the still (reached by reflection where it is `internal`), **`KIT_SHOT_RENDERS` renders** (default 32) so TAA and streaming converge, `ReadPixels`, PNG, the exposure value logged. Size `KIT_SHOT_SIZE` (default 1600x900). The camera and RT are destroyed in a `finally`; nothing is saved (a one-camera test holds that: `OneCameraTests` in `scripts/unity/csharp/Tests/`).
- Camera spec: `x,y,z,yaw,pitch`, y in metres above sea level, **yaw 0 looks along +z, 90 along +x; pitch positive looks down**. Or a named view from a table in the capture tool (a substring: "bench" can shoot two). `--time` rotates the scene's sun (noon / golden / night) and puts it back; approximate, free camera only, because the real clock exists only in play.
- Streamed pieces (additive scenes) within `KIT_STREAM_REACH_M` (default 250 m) of the camera are opened for the picture and closed after. A much larger reach opened most of the world and swelled the editor's memory several-fold in three shots. Open by reflection so a branch from before the streamer still works.
- The first shot after the editor opens can miss what streams in on the first renders (buildings, GPU-instanced trees): the service takes it once, waits a few seconds, takes it again.
- **Lineup** (`SizeLineup.Shoot`): prefabs side by side on a metre ruler, side-on and orthographic, heights logged. It calls `NewScene`, so it **replaces the open scene**: refuse it over a dirty saved scene, and reopen the main scene (`KIT_MAIN_SCENE`) before the next shot. Stand models by DCC-tool extents, with pixels as the check.
- **Edit mode only.** What exists only in play (spawned NPCs, runtime-built props, the day's clock) cannot be shot: the result says "needs Play: what" and nothing is taken. The fix for that is baking the runtime-built geometry into its scene, not switching to play captures.
- Read every picture **full size, one at a time**. A contact sheet hid a turned head; a one-line description hides detail.
- RAM (render-pipeline specific; re-measure on yours): with HDRP each new temporary camera kept a large chunk of RAM until a later frame cleaned up its history and render targets; a dozen pictures in one burst took the machine down. Reuse one camera, lower the resolution when needed, check free RAM (>= `KIT_MIN_FREE_MB`) before each, and take only a couple in a long-lived editor.

### Traps (all found the hard way)
1. **A camera under the ground.** Several human-review "after" shots once sat below the road or the ground: the ground had moved since the report's camera was recorded, so the picture showed the underside. `serve.py` lifts a free camera: it takes the highest of the terrains and the colliders under the camera (`Terrain.SampleHeight` plus `Physics.RaycastAll` down from far above, hits no higher than a few metres above the asked height), and if that is within a small margin of the asked y or above it, puts the camera at **ground + `KIT_EYE_HEIGHT_M`** (default 1.7 m, eye height) and writes `lifted N m off the ground` into the log. The service log keeps that note, so a result says when it moved.
2. **The lift moves the camera, not the aim.** A lifted camera keeps the asked pitch, so the framing shifts, and a report's camera that gave no heading points at nothing. So **aim from sampled ground** (a recipe inferred from the lift code, not a recorded rule):
   - Find the subject's **renderer bounds centre**, not a pivot (a baked room's pivot can be the world's origin).
   - Sample the ground under the camera spot and under the subject the way `serve.py` does (terrain height plus collider raycast), set the camera y to ground + eye height yourself, and compute the pitch from the height difference over the horizontal distance to the subject, and the yaw from the bearing to it.
   - Check the log for `lifted`: if it lifted, re-aim and re-queue (that is a wrong result: re-queue until right, `references/coordinator-seeds.md` `send-backs-and-requeue`).
   - A report with no heading needs a hand-placed camera: pick the subject's position, stand back along a chosen yaw, aim at it.
   - **Record the camera in the bug report**: the report's details file carries `Camera: x,y,z,yaw,pitch fov F`, the service's own shot spec, read from the game camera at the moment of the report. The after shoots that line as is. Older reports without it: read the heading off the HUD compass in the report's picture and put the camera where the game's rig would be (measure your rig's distance back, height and pitch once and write them in the service's knowledge file), **never a default yaw 0** (that pointed most of the first afters at nothing).
   - **Check what stands between**: a free camera passes through tree crowns (trees have no colliders), so an after can be a wall of leaves. Read the picture full size; move the camera or say so.
   - **Play-only subjects** (built only at runtime: a scripted encounter, a spawned vehicle) cannot show in an edit-mode still: mark the pair *pending* and shoot it in play, on a copy of the save.
3. **Stale draws** (render-pipeline specific: GPU-resident-drawer / instancing). A prop moved or turned by script kept drawing at its old place in Scene-view captures (instance data not refreshed while the editor is unfocused), deleted props kept drawing, and new props drew right. Trust the bounds read back by eval; swap moved pieces for fresh copies (`Object.Instantiate` plus an undoable destroy) or request a script reload; say so if a picture cannot be trusted. The user's own Scene view goes stale the same way: force a fresh draw before handing a room over.
4. **Two meshes of one thing:** hide the old code-built one when a generated model replaces it (a pickup inside a pickup, a second vehicle).
5. **A sealed pocket bleached white by the world's sun.** Baked interior scenes keep the world's directional light; underground the game turns it off at runtime, the editor does not. Bake the sun disabled and lay the interior's own look (fog off, its exposure) as a local volume. Diagnose by toggling the sun and the volume for one render.
6. **A Volume must sit on a layer the camera's volume mask reads** (Default); changing a live Volume's layer needs a re-enable. Query with the camera's own mask, not all layers. (HDRP/URP volumes; skip on the built-in pipeline.)
7. **Terrain shaders** may sample every layer through layer 0's sampler: layer 0 on Clamp then clamps all layers. Judge terrain looks in game pictures, never a preview.
8. **A flat-colour check:** exposure shifts a key colour: read the key from the frame's corner.
9. **The editor sits unfocused and does not tick:** shots right after a checkout need `wait_ready`.
10. **Fixes are verified by picture** and ticked only after (`verify-with-pictures`). A wrong picture is re-queued, not noted.

### Before/after pairs (human review)
- Before: the playtest report's own picture, or a service shot from main before the merge. After: a service shot from the same place and angle after the merge. Read both. `docs/human-review/README.md` is the layout (sample: `references/samples/docs/human-review/`).

## 6. Batch Unity (editor closed only)

- Always through `bash tools/unity/run.sh <secs> <unity args>`, in the background (`run_in_background`), never `&` in a foreground call. It waits for free RAM (`KIT_MIN_FREE_MB`), passes `-force-device-index <n>` when `KIT_GPU_INDEX` is set, gives Unity's jobs `KIT_WORKERS` workers (default 2) and below-normal priority, enforces a wall-clock limit (exit 124: it kills only that checkout's batch Unity and import workers, and deletes leftover init-test scenes; exit 75: low memory, stop and report). It never touches the user's editor.
- Batch Unity cannot open a project the editor has open (`Temp/UnityLockfile`: "Multiple Unity instances cannot open the same project"). Never kill the user's editor. A licensing client left by a force-stopped Unity holds the licence for a while: wait for it to exit.
- If a batch Unity exits 1 right after "Successfully changed project path", look for another Unity and an orphaned `run.sh` shell (match process command lines) and stop the whole tree.
- Never edit `.cs` in a checkout while a batch run is going in it (a recompile mid-run once dropped the save redirect and overwrote the real save). Compare the real save's md5 before and after (`KIT_SAVE_PATH`).
- Builds: your project's batch build method straight to the default build folder; one per playtest; check the user's game is not running (`references/coordinator-seeds.md` `build-once-before-a-playtest`). Typical batch jobs: a scene rebuild (minutes), a prefab rebuild (under a minute), a test-scene rebuild. After a scene rebuild, `git diff --stat` must show a delta, not a million lines (`build-only-the-delta`).
- Never run Unity, tests or builds in an agent worktree with its own Library: its longer path feeds the long-path problem (`references/machine-and-safety.md`).

## 7. Unity 6.5 / 7-alpha era traps

*Learnt on a Unity 7 alpha project. Treat each as a lead and verify it against your version before relying on it; keep your own "which package versions break what" note as you go.*
- The alpha editor crashes at random (`unity-alpha-crashes`): do not hunt a cause each time; check your own exceptions, reopen, redo.
- `Object.GetInstanceID()` and `InstanceIDToObject(int)` are errors since 6.5: key dictionaries by the object, or `GetEntityId()`. `FindObjectsByType<T>(FindObjectsSortMode.None)` became `FindObjectsByType<T>()`; where a stable order was needed, sort by `GetEntityId()`. `FindFirstObjectByType` became `FindAnyObjectByType`.
- `field` is a keyword inside C# 14 property accessors: never name a local `field`.
- Never `??`, `?.`, `??=` on a Unity object (a missing component is a fake null that `==` calls null and `??` keeps). A scan test can enforce it.
- Auto-properties do not serialize: use `[field: SerializeField]` or a real field; anything baked into a scene with `{ get; private set; }` comes back default.
- `Object.Destroy` of a collider is deferred (a raycast the same frame still hits it): `DestroyImmediate`, or `SetActive(false)` plus `Physics.SyncTransforms`. In edit mode never use `Destroy`.
- Never spawn from `OnDestroy`/`OnDisable` while a scene closes (guard with `gameObject.scene.isLoaded`): the failing test is the *next* one.
- A `DestroyImmediate` of a component takes it away at once in edit mode: read its `gameObject`/`transform` first.
- Costly calls: never per object in a loop; `terrainData.treeInstances` copies every tree.
- Never modify terrain assets in place at runtime or batch (they get saved on exit): work on an `Instantiate`d copy.
- A model `AssetPostprocessor` or a bumped `GetVersion` reimports every model (through the DCC tool, if models are source `.blend` files: long). Changing an existing one's code reimports nothing; moving a model to another folder does not either.
- A clip missing after a source model changed: check the import (list the model's clips in the editor; `AssetDatabase.ImportAsset(path, ForceUpdate)`), not the animation.
- Mirror by negative scale flips the winding and the model vanishes from one side; turn it 180 degrees about its bounds centre instead.

## 8. Files to install

Install from the skill folder into the project (`SKILL` = `skills/unity-gamedev-workflow/`) with `python SKILL/scripts/install.py <repo-root> [--samples] [--seeds]` (it never overwrites). The mapping it applies:

- `SKILL/scripts/` -> `<repo>/tools/` (same sub-folders: `tools/unity/`, `tools/index/`, `tools/search/`, `tools/hooks/`, `tools/process/`, `tools/progress/`, `tools/blender/`, `tools/audit/`, `tools/audio/`, `tools/textures/`, `tools/heavy.sh`, `tools/kitconfig.py`); `scripts/README.md` lists every script, how to run it and what it reads.
- `SKILL/scripts/unity/csharp/Editor/*.cs` -> `<Unity project>/Assets/Scripts/Editor/KitTools/`; `.../Runtime/*.cs` -> `<Unity project>/Assets/Scripts/KitTools/`; `.../Tests/*.cs` -> `<Unity project>/Assets/Tests/EditMode/KitTools/` (asmdef notes: `scripts/unity/csharp/README.md`).
- `SKILL/references/samples/` -> the project's docs, same relative layout: `docs/...`, `todo*.md`, `claude/agents/*.md` -> `.claude/agents/`, `claude/settings.hooks.json` -> the `hooks` block of `.claude/settings.json`.
- Settings go in the environment or one `kit.config.json` at the repo root (`python tools/kitconfig.py show` lists what is found).

| Install (skill path -> project path) | What it is | What to configure |
|---|---|---|
| `scripts/kitconfig.py` -> `tools/kitconfig.py` | shared config lookup (env, then `kit.config.json`, then default) | optional `KIT_CONFIG` (path of the JSON file) |
| `scripts/heavy.sh` -> `tools/heavy.sh` | one heavy job at a time, RAM wait before the lock (never gives up by default), a crashed holder taken over by its pid, `--status` | `KIT_HEAVY_LOCK`, `KIT_HEAVY_MIN_FREE_MB`, `KIT_HEAVY_STALE_MIN`, `KIT_HEAVY_POLL_S`, `KIT_HEAVY_WAIT_ROUNDS` |
| `scripts/unity/request.py` -> `tools/unity/request.py` | async request writer (`shot`, `lineup`, `tests`, `status`, `list`); a worktree's request lands in the main checkout's queue | `KIT_SERVICE_DIR`, `KIT_VIEWS` (named views: a JSON map or the review tier's `views.json`) |
| `scripts/unity/service/serve.py` -> `tools/unity/service/serve.py` | the runner (section 4), with the ground lift and the `lifted` log note | `UNITY_PROJECT`, `KIT_UNITY_CLI`, `KIT_BRIDGE_PORT`, `KIT_MAIN_SCENE`, `KIT_SERVICE_DIR`, `KIT_SHOT_SIZE`, `KIT_SHOT_RENDERS`, `KIT_STREAM_REACH_M`, `KIT_EYE_HEIGHT_M`, `KIT_AGENT_STAMP_KEY`; its `// PROJECT HOOK` strings call the C# tools below: supply or delete the pieces you do not have (the streamer, the exposure snap), and set which files may be dirty when a branch is checked out |
| `scripts/unity/editor_tests.py` -> `tools/unity/editor_tests.py` | EditMode classes one at a time in the open editor | `UNITY_PROJECT`, `KIT_UNITY_CLI`, `KIT_BRIDGE_PORT` |
| `scripts/unity/results.py` -> `tools/unity/results.py` | summarise a test-results XML | none |
| `scripts/unity/run.sh`, `scripts/unity/test.sh` -> `tools/unity/` | batch Unity wrapper and the test runner | `UNITY_EXE`, `UNITY_PROJECT`, `KIT_WORKERS`, `KIT_GPU_INDEX`, `KIT_MIN_FREE_MB`, `KIT_SAVE_PATH`, `KIT_TEST_OUT` |
| `scripts/unity/compile_check.py` -> `tools/unity/compile_check.py` | closed-editor compile (section 2), **editor closed only** | `UNITY_EXE`, `UNITY_PROJECT`, `KIT_ASSEMBLY_PREFIX`, `KIT_RSP_PROJECT` (`--rsp-project`); check the `Library/Bee` layout for your Unity version |
| `scripts/unity/review/run.py`, `views.json` -> `tools/unity/review/` | the picture-review tier | write your own `views.json` (stable names, camera, time, `look_for` per group) |
| `scripts/process/worktrees.py` -> `tools/process/worktrees.py` | list and clean merged agent worktrees | `KIT_MAX_WORKTREES`, `KIT_MIN_FREE_GB`, `KIT_MAIN_BRANCH` (`--main`) |
| `scripts/hooks/agent_exit_checklist.py` -> `tools/hooks/` | SubagentStop hook: holds a builder once with `docs/process/checklists/agent-wrap-up.md`, leaves the cleanup marker | `KIT_NOT_BUILDERS` (your own non-builder agent types), `KIT_CHECKLIST_FILE` |
| `scripts/hooks/checklists.py` -> `tools/hooks/` | puts the matching checklist in front of the session at its moment (SessionStart, spawn, agent start, `git commit`/`merge`, `request.py shot`, a report, cleanup); the agent-start hook names the three docs and hands over the rules for every agent | `KIT_WORK_DAY`, `KIT_NOT_BUILDERS`, `KIT_CHECKLISTS_DIR`, `KIT_COORDINATOR_DIR` |
| `scripts/process/move_done.py` -> `tools/process/` | week wrap-up: `todo.md`'s finished work moved word for word into the week's own `docs/archive/todo-done-YYYYMMDD.md`, open boxes left stamped with their ids first, `todo-done.md` remade as the list (dry run unless `--apply`) | `KIT_TODO_FILE`, `KIT_TODO_DONE_FILE`, `KIT_ARCHIVE_DIR` |
| `scripts/progress/burndown.py` -> `tools/progress/` | burn-down of the todo files, playtest notes per week with a moving average, ETA on the user's working days; embeds the charts in the README (needs matplotlib) | `KIT_WORK_DAY`, `KIT_BURNDOWN_WINDOW`, `KIT_BURNDOWN_SLOPE_WEEKS`, `KIT_BURNDOWN_PACE_DAYS`, `KIT_PROJECT_NAME`, `KIT_README`, `KIT_PROGRESS_DIR` |
| `scripts/hooks/chime_when_idle.py` -> `tools/hooks/`, plus your own sound file | the idle chime (Stop hook; `--now` before an ask-the-user prompt) | `KIT_CHIME_FILE` (default `tools/done-chime.ogg`), `KIT_STOP_CHIME_PLAYER` (default `ffplay`, must be on PATH) |
| `scripts/index/code_index.py`, `generate-onboarding.py`, `onboarding-template.md` -> `tools/index/` | the onboarding map from `// Purpose:` lines | `KIT_CODE_ROOTS`, `KIT_TEST_ROOTS`, `KIT_LINES_FILE` (optional; drop the coverage section if you have no lines file), the folder notes in the template |
| `scripts/index/derelict_scan.py`, `playmode_index.py` -> `tools/index/` | unused-type scan (leads, read by hand); PlayMode class index with tiers | `KIT_CODE_ROOTS`, `KIT_TEST_ROOTS`, `KIT_LINES_FILE` |
| `scripts/search/asset_search.py` -> `tools/search/asset_search.py` | search assets without opening a DCC tool | see its header |
| `scripts/index/asset_index.py` -> `tools/index/` | index of every model, texture, material, sound and prefab with sizes and what uses it (`--check` for a hook) | `UNITY_PROJECT`, `KIT_GENERATED_DIR` |
| `scripts/audit/dupes.py`, `near_dupes.py`, `find_strings.py` -> `tools/audit/` | duplicate code blocks, near-duplicate methods (signals of a missing shared helper, not a delete list), string literals by kind (player text not yet in the translation file) | `KIT_CODE_ROOTS`, `KIT_LOC_API`, `KIT_DEV_ONLY` |
| `scripts/blender/*` -> `tools/blender/` | model cleanup and checks in background Blender (CPU only): merge by distance, base origin, extents, LODs, `COL_` colliders, `.blend` as the source, wiring textures, stills, one-purpose inspect scripts | `KIT_BLENDER_EXE`, `KIT_MODELS_DIR`, `KIT_UNITY_BLENDER_SCRIPT`, `KIT_BLENDER_CONFIG`, `KIT_LOD_TIMEOUT_S`, `UNITY_PROJECT` |
| `scripts/unity/coverage.sh`, `overcoverage.py`, `test_times_html.py`, `unitypackage_extract.py` -> `tools/unity/` | code coverage as HTML or per test, the over-coverage report (a single-responsibility signal), test times as one page, a part of a `.unitypackage` without the import dialog | `KIT_COVERAGE_ASSEMBLIES`, `KIT_TEST_COPY`, `KIT_COVERAGE_OUT`, `KIT_TEST_OUT` |
| `scripts/hooks/pre_commit_gate.sh` -> `tools/hooks/` | git pre-commit that refuses a commit of a rebuilt generated file (a scene, a baked asset) no review has looked at since, or whose review still has a WRONG row; install it as `.git/hooks/pre-commit` (not versioned) | `KIT_GATED_FILE`, `KIT_REVIEW_DIR`, `KIT_LANDMARK_CHECK` |
| `scripts/process/drive_upload.py`, `textures/fetch_ambientcg.py`, `audio/lead_silence.py` | resumable Drive upload of one file (a playtest build); CC0 texture sets with a ledger line each; clips with the most lead silence | see each header |
| `references/samples/claude/unity-agent.md`, `picture-reviewer.md` -> `.claude/agents/` | the two Haiku service agents | none; read them once |
| `references/samples/claude/settings.hooks.json` -> `.claude/settings.json` (only the `hooks` block) | the checklist hooks (SessionStart, Agent spawn, SubagentStart, Bash, UserPromptSubmit, PostToolUse, SubagentStop), Stop chime, ask-prompt chime | add your own `permissions.allow` lines, if any |
| `references/samples/docs/process/` (with `checklists/`), `docs/agents/`, `docs/human-review/`, `docs/ledgers/`, `docs/playtest-forecast.md`, `todo*.md` | the process docs, the agents' brief and knowledge files, the review layout, ledgers | rename sections to your areas; strip anything that does not apply |

Editor-side C# the service needs (shipped in `scripts/unity/csharp/`; each file marks `// PROJECT HOOK:` where you supply project-specific code):
- `KitCapture` (`Capture(outDir, w, h, renders, view, time, reach, eyeHeight)`, named-views table, exposure and camera hooks): the shot, including the ground lift and its `lifted` note. `serve.py` calls it.
- `KitLineup` (`Shoot(paths, output, w, h)`, `Describe`, `Batch`): the lineup on a metre ruler; each model's feet and top are measured from a side-on picture of it alone, and `-lineupExtents` takes Blender's own numbers (`blender/mesh_extent.py --all`).
- `KitStreaming` (`OpenNear(position, reach)`, `CloseOpened()`, a `Scenes` hook): only if the project streams additive scenes.
- `KitImportChanges` (`Apply`, `CopyIfDifferent`, `WriteIfDifferent`, `Watch`, `SaveChanged`, counters) and `AssetContents.SavePrefab` (a generated prefab saved only when its contents changed, its file ids kept): the compare-then-apply base of build-only-the-delta.
- The scene audits and the model importers (`Runtime/` and `Editor/`): `SceneAudit` (untextured materials, boxes in one plane, per-triangle z-fights, reachable things with no collider; menu `Tools/Kit` and batch `-executeMethod`), `SceneProbe` (what is where, by name or position, `KIT_PROBE`), `BlendColliders` and `BlendLods` (a `.blend`'s `COL_` objects and `_LOD1/_LOD2` copies become colliders and a `LODGroup` on import), `ModelClipReport`, `MaterialFiles`, `ThirdPartyNotices`. `KitScanTests` covers the scanners and the name rules.
- Tests: `OneCameraTests` (the shot's camera is temporary and gone) and `TestMemoryLog` (per-test memory CSV, on with `KIT_TEST_MEMLOG`): optional.

**Patterns, not files** (build them in the project when the need shows up):
- A **switched-off ledger**: every feature in the code but off, with where it is switched off, since when, why, and how to bring it back; one class holds the flags; one test pins them as shipped.
- A **derelict scan** (`tools/index/derelict_scan.py`): every top-level type with the files that name it outside its own, whether anything puts it on a scene or adds it by code, and the unused lines-file keys. Its output is leads, each read by hand, then wired in, deleted or kept with a reason.
- A **test-scene moves** plan: which tests could run off the whole-world scene, with minutes saved and effort/risk per class.
- An **agent bridge** (a TCP bridge in the game that Haiku players drive with a CLI): useful for AI partners and soak tests. Build it only when the user asks for AI playtesters.

## 9. First-run checklist for the editor side
1. Add `com.unity.pipeline` to the project; open the editor; confirm `Library/Pipeline/.unity-pipeline-port` exists; run `script eval 'return "ok";'`.
2. Set auto tick; confirm a refresh compiles an edit and `scriptCompilationFailed` reads false.
3. Write one EditMode test; run it with `editor_tests.py`.
4. Install the capture tool (`KitCapture`) and set `KIT_MAIN_SCENE`; take one shot with `request.py shot` and `serve.py`; read the picture full size; try a camera 5 m under the ground and confirm the log says `lifted`.
5. Add the guard hooks (`tools/hooks/pre_commit_gate.sh` for a generated file such as the main scene), the hooks block, the two agents.
6. Take a before shot of a known place now: it is the first human-review "before".
7. Run the scene checks once through the open editor (menus `Tools/Kit/Scene Audit`, `Check Z-Fighting (open scene)`, `Check Missing Colliders (open scene)`) so the baseline is known; run `KitScanTests` as an EditMode class if you want a second proof that compile and test run work.
