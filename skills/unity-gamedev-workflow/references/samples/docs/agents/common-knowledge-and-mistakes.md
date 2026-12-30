*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# Common knowledge and mistakes (every builder)

**Your start: read this file (its first section, the rules every agent follows, first), then `docs/agents/builder-brief.md`, then `docs/agents/<your-area>/knowledge.md`, then pick up your ticket.** If the area has a `history.md`, grep it for the names in your ticket: it holds what was tried before. The agent-start hook (`tools/hooks/checklists.py agent-start`) names these three and hands you the rules, so a brief only gives the ticket, in the user's own words, and what is particular to it. Questions for the user: put them in your report (or send a message to the main session); the main session asks the user and answers you. Do not stop to wait: take the sensible default, say so, and go on.

*Read with `builder-brief.md`. What several agents' knowledge files had in common, and the onboarding critiques' points no single area owns. An area's own facts stay in `docs/agents/<area>/knowledge.md`. One line per lesson, with its reason. Add a line each time an agent is sent back for the same cause twice. Replace the `<...>` placeholders with your project's own names (this kit's own lessons are kept as they are).*

## Rules for every agent

The standing rules, for every agent and every brief. A brief doesn't repeat them; it names this file, and the agent-start hook injects this section. A new rule for every agent goes here (not into one brief, and not into private memory). Edit this list to your project: each line is a mistake somebody made.

- **No direct control, ever.** No computer-use tools (screenshots of the screen, clicks, keys, `request_access`), and no driving the user's mouse, keyboard or windows any other way. The editor only through its bridge (`tools/unity/request.py`, `editor_tests.py`, the bridge CLI), the game only through its agent bridge if it has one. If something is stuck (a frozen play mode, a dialog), stop and say so in your report or by `SendMessage` to the main session; never look at or touch the screen to find out.
- **Shots and tests are queued** with `tools/unity/request.py` (`shot ...`, `tests "A;B"`); **the unity-agent serves them**. A builder never runs `serve.py`; tell the main session the request ids.
- **Never Unity from the command line** (`-batchmode`) for shots or tests while the editor is the user's: screenshots and tests go through the open editor only.
- **Play mode only on the copy of the saves** (the stamp `Kit.AgentEvalAt`, or your own switch, checked first), only for the short check itself, then off. Never write the user's save. Lock reloads (`EditorApplication.LockReloadAssemblies`) for a play check, since another agent's edits can recompile under you, and unlock after.
- **The editor is shared:** one heavy job at a time through `tools/heavy.sh`; wait for the lock, never kill another holder's process or delete its lock while it lives. Hold the lock and play mode only for the step itself; read code and write in edit mode, outside the lock. **The queue can be long** (it waits for `KIT_HEAVY_MIN_FREE_MB` of free memory before it takes the lock): plan every probe into ONE script run under a single hold (`bash tools/heavy.sh bash <script>`) instead of one `heavy.sh` call per run; build baseline and variant binaries first (a build needs no lock); start it with `run_in_background` and write code meanwhile; never put a `timeout` under 15 minutes on `heavy.sh` (it kills the waiter silently and leaves a stale lock). It runs whatever the tree holds when its turn comes, so run an offline snapshot from a `git archive` copy: edits made while it waits would leak into the "before" run.
- **Leave the editor as you found it:** play off, the main scene open and not dirty, no temporary objects, no forced game-view size, timescale 1, any god mode off. Never `git checkout` a scene the editor has open.
- **Never write `transform.position` on a moving thing with a collider** (a character controller or a kinematic Rigidbody instead).
- **The user's hand-finished work** (a clip, pose, model or texture the user finished by hand, or any a commit says they did) is never re-made, re-keyed or copied over ([below](#models-and-animation-blender-or-another-dcc-tool)).
- **Every shell call has a timeout** (background jobs under `timeout --kill-after`, nothing reading stdin unguarded), and nothing that your machine is known to hang on (list those here).
- **Never close, restart or kill the user's editor,** nor a game executable running without its agent flag (restarting it is the main session's call, but for one step at your exit: `editor_memory.py --restart`, when it has swollen; `docs/process/checklists/agent-wrap-up.md`). Stop every headless copy you start; no windowed copy while the user is at the computer. Never enter play while the unity-agent is serving a request.
- **The user's own steps stay theirs:** store and legal agreements, payments, tax, ID or bank data.
- **Words and secrets:** the project's banned words and tone are in `docs/art-and-taste.md`; no keys in code; the user's name nowhere in the game; never print an API key or the bridge's token.
- **Each new `.cs`** starts with a `// Purpose:` line (the text after the prefix at most 140 characters) and has its `.meta`.
- **Never capture the whole screen.**
- **Commits:** exact paths only (never `git add -A` or `commit -a`), the Co-Authored-By line, push; no LFS. Touch only your ticket's files; never revert, stash, reset or check out what someone else changed.
- **No chime:** never play the done chime or any sound; only the main session chimes, by its own hook.
- **Don't spawn agents** unless the brief says so (they count against the two builders).
- **The main session's messages mid-run take effect at once** (a rule change, "leave play now"); say in your report that you followed them.
- **Say plainly what didn't work and what you didn't check** (a test not seen failing on the old code, a view you couldn't shoot); never report a guess as found.
- **A broken area goes to its owner** (its agent or transcript) for questioning, not bisected; failures go back to whoever wrote the code.
- **Checklists:** at your start and wrap-up, go down `docs/process/checklists/agent-start.md`, `editor-and-play.md` and `agent-wrap-up.md` (hooks show them too).

## Where things live
*(Fill this in for your project; these are the kinds of entries that saved agents the most time.)*

- **The engine's API:** grep the editor's XML docs (`<UNITY_EXE's folder>/Data/Managed/UnityEngine/*.xml`) before designing around a remembered API. Package sources are in the main checkout's `Library/PackageCache`, not in the repo.
- **Player-facing text:** name the one tool that edits the localisation tables (and the file formats: BOM or none, line endings, which columns). A test that every row is used by code, and every key appears as a literal in code, keeps the tables clean.
- **Generated docs:** `docs/generated/onboarding.md`, `code-index.md` and the like come from a script (`tools/index/generate-onboarding.py`). Leave them for the coordinator to remake after a merge (others change them too).
- **Where a doc lives:** `docs/` holds folders, not loose files. A new doc goes in a folder; when you move one, grep `tools/`, the project's `Assets` (tests may read ledgers) and the onboarding template for the old path.
- **Test results:** `<OS temp dir>/<project>-tests/<tag>_edit.xml` / `_play.xml` (`KIT_TEST_OUT`); each test's `output` holds its own log lines, not just the message. `python tools/unity/results.py <xml>`.
- **The save folder:** where the game writes saves and playtest reports; a batch run uses its own folder so it never touches the user's save.
- **Systems that only boot in some scenes:** list which scenes boot which systems, and which attach through a boot hook in any scene. A system that "does nothing" in a test scene is usually in the first group.
- **Loading:** if every scene load goes through one loading wrapper, say so; a load change ships with the timing lines to check; a `sceneLoaded` hook made at `SubsystemRegistration` hears the first scene, one made at `AfterSceneLoad` does not.
- **Two scene lists:** the editor's build list (which a test uses to load a scene by name) and a build script's own list can differ; a scene a test needs must be in the first.
- **Listening to the game:** list the static events and the per-instance events a feature may subscribe to; a UI card that clears state on an event can run before you read it, so read in the event that fires first.
- **Host and client (co-op):** say which side owns each system (combat, currency, spawns); a line sent by local code shows only on that screen, so a remote player's action needs a message.
- **The render pipeline is behind a seam** (if you may switch pipelines): the pipeline's API is named only in one assembly and its editor half; everything else calls a facade, and a test fails on the pipeline's API anywhere else. Add a call to the facade and its pipeline body instead.
- **ProjectSettings writers:** list the editor tools that write `ProjectSettings`; a change there dirties files for the coordinator to commit.
- **Pure C# without Unity:** if `dotnet` is installed, a scratch csproj that compiles one pure file (plus a few stubs) runs its logic on real data in seconds.

## Traps: what we learnt and will do differently

### The shell in a worktree
- The command guard refuses what it cannot prove stays in the worktree, and not predictably: `cd ... && git`, `git -C`, pipes or loops into git, `$VAR` in a git line, a flag that looks like git's, heredocs (a `python - <<EOF` can pass three times and fail the fourth). Do: one plain command per call from the worktree root; write any script with the Write tool into `<scratchpad>/<your-name>/` and run `python <absolute path>`. Many git calls in one go: a Python script running git through `subprocess`.
- The scratchpad is shared between agents: a bare file name there gets overwritten. Use your own subfolder.
- Python heredocs through Bash can eat backslashes (`\b` becomes a backspace): edit C# with the Edit tool.
- Python on Windows: open with `newline=''` (and `encoding="utf-8-sig"` where a file has a BOM) or a rewrite flips line endings and makes a whole-file diff. Check `git diff --stat` for whole-file changes.
- A path test for "not the main checkout" cannot be a string prefix: worktrees may live under the main checkout (`.claude/worktrees`).
- `compile_check.py` can die of memory while a batch Unity holds several GB: wait for it, do not retry in a loop.
- `python tools/unity/offline_tests.py [Class ...]` runs the EditMode tests that need no engine without the editor (seconds, after compiling): run it before you queue tests. What it lists as "needs the editor" still goes to the queue. A test you've freed from the engine is tried again only after `--forget <Class>`. Write a rule's test so it can run there: call the logic, no `GameObject`, no `Application.dataPath`.
- A rule about what a source file says is a Python rule in `tools/lint/rules.py`, not an EditMode test: it runs in seconds with every compile. What may stay, with why, goes in `tools/lint/allowed.py`.
- Never seed, pick or place from `string.GetHashCode()`, nor sort by an object's instance or entity id: both can change at every launch and differ between co-op partners. Use a hash of your own and an order by name and place; `FindObjectsByType` promises no order either.

### Unity and C#
- **Never set `transform.position` (or `rotation`) on a moving thing with a collider** (an enemy, a boss, a pushed prop, a perched bird). It teleports past walls, skips contacts, and a sweep cast that starts inside a collider misses it. Move it with a `CharacterController.Move`, or a kinematic `Rigidbody.MovePosition`/`MoveRotation` in `FixedUpdate`. Spawning and editor placement are the only exceptions. A test that scans the sources for position writes on collider-carrying movers keeps it out.
- **Check the editor version's C# language rules.** In C# 14, `field` is a keyword inside property accessors: never name a local `field`. Newer editors also drop things (a CPU lightmapper, a package): read the release notes before a bake or an upgrade.
- `GetInstanceID` / `EditorUtility.InstanceIDToObject(int)` are errors in recent editors: key dictionaries by the object itself, or its entity id.
- Never `??`, `?.` or `??=` on a Unity object: a missing component in the editor is a fake null that `==` calls null and `??` keeps. A test that scans the sources for it keeps it out.
- **A null string comes back from a save as `""`:** a record made in code with a `null` field never equals its saved self, so a "has it changed?" check sees a change every time (a table rewritten by every bake). Compare null and empty as the same, or set `string.Empty`.
- Auto-properties do not serialize: use `[field: SerializeField]` or a real `[SerializeField]` field. Anything baked into a scene with `{ get; private set; }` comes back default.
- Never `Object.Destroy` in edit-mode code paths. And the reverse trap: in edit mode a drop or `DestroyImmediate` of a component takes it away at once, so read its `gameObject`/`transform` *before* dropping it.
- Nothing spawns from `OnDestroy`/`OnDisable` while a scene closes: guard with `gameObject.scene.isLoaded`. The failing test is the *next* one ("Some objects were not cleaned up"), not the culprit.
- A static that remembers a scene object must look again in a new scene: tests load many scenes in one play session.
- `InputAction.activeControl` is null on the frame `WasReleasedThisFrame` is true: read the device as the button goes down.
- A new model `AssetPostprocessor`, or a bumped `GetVersion`, reimports every model (the ones imported through an external tool take long); changing an existing one's code reimports nothing, and moving a model into another folder does not reimport it either. Say in your report whether a model re-apply step is needed.
- A scan over assets or the main scene misses what is built at run time (generated rooms, spawned props): run it where those are built too.
- Costly calls: never per post, clump or tree. A call that copies a whole array (a terrain's tree instances, a mesh's vertices) belongs in a once-only path or a cached query. Before putting work off, grep its public members for per-frame readers (Update, a tick, a prompt), or the first frame does it anyway.
- A run's log with the same exception thousands of times is per-frame work failing: grep for repeats.

### Tests

- Always queue a branch's tests with `--branch <yours>`: without it the service runs main's code, and a pass says nothing about yours.
- Check the box isn't built already before you start (grep the code for its report ids and the object's name): say so and stop if it is.
- **A box that came back:** read the old test first; it usually shows how the bug slipped past (it read a flag, not the renderers; the nearest point, not the thing).
- **Before trusting the code for a failure,** compare the run's commit with HEAD (`git diff <run> HEAD -- <file>`); `git log -S "<rule's words>"` finds the commit that changed a rule and the tests it left on the old one.
- A shared "reset the test switches" helper usually resets public static **fields** only. A property-backed switch, or any static a class sets, goes back in that class's TearDown, and moving tests between classes moves their TearDown with them. A test that is "flaky" by class order is usually this. Tests inside a class run in name order (`_` before letters).
- Statics that a scene load keeps (saved counters, "on the roof" style flags, claims): scenes built for tests have no save to clear them, so a test resets them itself.
- Many things skip their work far from the player (far-off enemies, off-screen actors, far levels of detail): stand the player where play has them before measuring motion.
- A line over the UI's maximum length is shown in parts: compare against the splitter's output, not the raw line.
- A private serialized default: run `Awake` on a throwaway component (an `EditModeTestUtils` helper).
- A test may call Python: start it, and `Assert.Ignore` if it cannot run.
- **A `Debug.Log` in code an EditMode test calls** fails every test there that ends with `LogAssert.NoUnexpectedReceived()` ("Unhandled log message"). Log from the batch entry (a section's `Build`, a `-executeMethod`), collecting lines in the shared code if needed.
- Put new tests in a new class named by topic, not into a catch-all class many agents touch at once.
- A "test that lists X" whose list cannot yet be empty: list it, and check only what was fixed. Explicit probes are run by name by the coordinator if your report names them.
- To check what is drawn, read what is drawn (the terrain's normal map texture, a mesh's UV distribution metric, a camera at the picture's size), not a CPU-side stand-in.
- An asset that waits on a rebuild: where it is text (a prefab's field), edit it by hand if safe, and list in the report what waits.

### Models and animation (Blender or another DCC tool)
- **Hand-finished work is the user's.** A clip, pose, model or texture the user posed or finished by hand is never re-made, re-keyed, copied over or "fixed" by a script or a session, even one that generated its first pass. If it looks wrong, write it into the todo with a picture for the user. Mark such data (a custom property such as `hand_finished` on the action or object) and make the generating scripts refuse to write over it; check `git log` on the file for a user-finished commit before touching it.
- Measure with a factory-startup Blender run (no Unity hook needed). A script that saves into `Assets` sets `save_version = 0`, so no `.blend1` backup is left for Unity to import.
- A .blend action with any F-curve on a bone the rig lacks is dropped whole by Blender's FBX exporter, so Unity loses the clip silently. After a re-rig, remove the dead curves. In doubt about the export, read the exporter itself (`io_scene_fbx/export_fbx_bin.py`: `fbx_animations`, `save_single`).
- Editing a model's mesh leaves its generated LOD copies stale: rerun the LOD tool with its redo flag.
- Generated meshes (from an AI model tool or a scanner) arrive cut into hundreds of pieces at their UV seams: weld by distance before weights or picking a part. Automatic weights fail on a very small mesh: weight a copy scaled up ten times. Keep one frame rate for every clip.

### Working
- **The Unity service** (`tools/unity/request.py shot|lineup|tests --branch <yours>`, `docs/process/unity-service.md`): a request for your branch is served by checking it out, detached, in the main checkout while the user's editor reloads it. A branch already merged is served on main. Requests are async: ask, carry on, read `request.py status <id>` later. Shots are edit mode only, so what is built at play does not show (keep a list of what is runtime-built). A free camera is `x,y,z,yaw,pitch` (yaw 0 looks along +z, pitch positive looks down). Pass `--` before a spec that starts with a minus sign. Pick the spot from the thing's renderer bounds, not its pivot (a baked room's pivot can be the world's origin).
- Two box notes that disagree: the later section's (or the later agent's) is likelier true; grep the code before believing either.
- A box that needs a new model or clip: build everything else, and name the source file and the action (or the generation prompt) left for the user.
- Preview a merge without touching anything: `git merge-tree --write-tree --name-only HEAD main`.
- "Never delete what anything references": a doc's mention binds only when it is a command someone follows or a record (licences); a list entry is just updated.
- **A clip missing after a source file changed: check the import, not the animation.** Before blaming the animation, list the model's clips in the editor; if one is missing, force a reimport (`AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceUpdate)`). A test can measure an old pose for hours while the new clip was never imported.
