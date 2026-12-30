# unity-gamedev-workflow

A Claude Code skill (installable as a plugin) for setting up and running a **Unity game project** with Claude: working through the user's open editor over a bridge, an async screenshot and test queue served by a small agent, builder agents with briefs, yes/no checklists shown by hooks at each moment, heavy-job locking for RAM-limited machines, an offline stretch that builds with Unity closed, code-text lint rules, a todo / playtest / forecast loop, human-review before/after pairs and a picture-review tier.

It is **process and tooling only**. Art direction, look, set dressing, UI palette, tone and what players asked for are the user's own: they go in `docs/art-and-taste.md`, started from an empty template.

## Status

Version 0.9.0. Extracted from one real, long-running Unity project and generalised. The scripts were written and used on Windows with Git Bash and Python 3; many are OS-neutral in spirit, but expect to adapt them. The editor-side C# is generic and has **not been compiled in a fresh project**. Nothing here is an official Unity or Anthropic product.

## Install

As a plugin, inside Claude Code:

```
/plugin marketplace add Ghost---Shadow/claude-unity-gamedev-workflow
/plugin install unity-gamedev-workflow@unity-gamedev-workflow
```

Or clone the repo and use it as a plain folder: copy `skills/unity-gamedev-workflow` into `~/.claude/skills/` (or a project's `.claude/skills/`).

Then ask Claude, for example: "set up the Unity workflow for this repo". The skill's `SKILL.md` gives the setup order.

## Quick start

```
python <skill>/scripts/install.py <repo-root> --samples --seeds
```

- copies `scripts/` to `<repo>/tools/` and the editor C# into the Unity project (never overwrites),
- copies the sample docs, todo files, agent files and the empty art-and-taste file,
- writes the coordinator seeds as one note each into `<repo>/docs/process/coordinator/` with a README index (the SessionStart hook shows it). **They are process documents in the repo, not private Claude memory**: the agents, the other sessions and the user can all read, correct and version them, and a new standing rule goes into a checklist, common-knowledge or that folder, never into private memory. (Before 0.3.0 `--seeds` took a memory folder; an old call still works, the folder is ignored.)
- writes a starter `kit.config.json`.

Then set `UNITY_EXE`, `UNITY_PROJECT` and `KIT_MAIN_SCENE` (in `kit.config.json` or the environment), open the editor, and follow steps 9 to 12 of the setup order in `SKILL.md` (bridge, first EditMode test, first shot).

## What is inside

```
.claude-plugin/              plugin.json, marketplace.json
skills/unity-gamedev-workflow/
  SKILL.md                   when to use it, setup order, daily rules
  references/
    unity-editor-workflow.md the bridge, compiling, tests, request queue, picture pipeline and traps
    agents-and-workflow.md   sessions, models and escalation, briefs, worktrees, checklists and their hooks, todo, week rituals, playtest ritual, human review
    machine-and-safety.md    RAM, SSD, GPU, paths, heavy jobs, timeouts, privacy, money, secrets, git
    coordinator-seeds.md     ready notes for docs/process/coordinator/ (Why / How to apply) and their index
    landmark-redesign.md     a town or a yard, from real places through plan, blockout and concept art to real assets
    offline-stretch.md       building with Unity closed: packages, builder and reviewer, what is owed, the bug hunt
    CLAUDE.md.template       a short project CLAUDE.md
    art-and-taste.template.md  empty slots for the user's own look, tone and taste
    samples/                 sanitised sample docs (incl. docs/process/checklists/, docs/plans/), Claude agents, workflows and hooks block
  scripts/                   mirrors a project's tools/ folder (see below)
```

Scripts (installed to `tools/`; `skills/unity-gamedev-workflow/scripts/README.md` lists every one, how to run it and what it reads): `kitconfig.py` (all settings), `heavy.sh`, `unity/` (`request.py`, `service/serve.py`, `editor_tests.py`, `editor_memory.py`, `results.py`, `compile_check.py` (editor closed only), `run.sh`, `test.sh`, `coverage.sh`, `overcoverage.py`, `test_times_html.py`, `unitypackage_extract.py`, `review/run.py` + `views.json`, `csharp/` editor-side and runtime helpers, scene audits, model importers and tests), `blender/` (merge by distance, model checks, LODs, colliders, `.blend` as the source, background Blender, CPU only), `lint/` (rules on the code's text, run with the compile check), `audit/` (duplicate and near-duplicate code, string scan), `index/` (code index, asset index, onboarding map, derelict scan, PlayMode index), `search/asset_search.py`, `hooks/` (`checklists.py` shows the matching yes/no checklist at its moment, the agent wrap-up, idle chime, pre-commit gate), `progress/` (`burndown.py`: burn-down, playtest-notes chart, ETA), `process/` (`worktrees.py`, `offline_shots.py`, `drive_upload.py`), `art/blockout.py` (a floor plan as coloured blocks from any camera), `textures/fetch_ambientcg.py`, `audio/lead_silence.py`.

Places where a project must supply something are marked `PROJECT HOOK` in the scripts and the C#.

## Settings

Every setting is read as: environment variable, then `kit.config.json` (key = the same name), then the default. `python tools/kitconfig.py show` prints what is set. Nothing is hardcoded to a machine, user or project; the only keys without a default that a script needs are marked "required".

### Unity and project

| Key | Default | Meaning |
|---|---|---|
| `UNITY_EXE` | none, required for batch/compile | Unity editor executable |
| `UNITY_PROJECT` | auto-detected (`ProjectSettings/ProjectVersion.txt`) | Unity project folder |
| `KIT_PROJECT_DIR` | none | alias used by the auto-detection |
| `KIT_PROJECT_NAME` | project folder name | project name used by the indexes |
| `KIT_ASSEMBLY_PREFIX` | project name | assembly names are `<prefix>.Runtime`, `.Editor`, ... |
| `KIT_MAIN_SCENE` | none, required for shots | scene (under Assets) the service shoots |
| `KIT_UNITY_CLI` | `unity` on PATH | the bridge CLI |
| `KIT_BRIDGE_PORT` | `port` field of `Library/Pipeline/.unity-pipeline-port` | bridge port (the token is never read) |
| `KIT_CONFIG` | none | explicit path of the config file |
| `KIT_SAVE_PATH` | none (check skipped) | save file whose md5 is compared before and after batch runs |
| `KIT_AGENT_STAMP_KEY` | `Kit.AgentEvalAt` | SessionState key `serve.py` stamps (UTC ticks) on every eval, so game code can tell an agent's play from the user's and use a copy of the saves |

### Heavy jobs, memory, batch Unity

| Key | Default | Meaning |
|---|---|---|
| `KIT_HEAVY_LOCK` | `<OS temp dir>/kit-heavy.lock` | lock directory for `heavy.sh` |
| `KIT_HEAVY_MIN_FREE_MB` | 1500 | free memory to wait for before taking the lock |
| `KIT_HEAVY_STALE_MIN` | 2 | a lock with no holder record, older than this (minutes), is taken over; a lock with a holder is taken over only when its process is gone, never by age |
| `KIT_HEAVY_POLL_S` | 15 | seconds between checks |
| `KIT_HEAVY_WAIT_ROUNDS` | 0 | memory checks before trying the lock anyway; 0 = wait as long as it takes |
| `KIT_EDITOR_SWOLLEN_MB` | 16000 | an open editor holding more than this has leaked: `editor_memory.py --restart` starts it afresh. About 1.6 times what yours holds just opened |
| `KIT_EDITOR_MIN_COMMIT_MB` | 8000 | the same when less than this is left for programs to take (Windows: the commit limit) |
| `KIT_EDITOR_ARGS` | none | further arguments `editor_memory.py` opens the editor with |
| `KIT_MIN_FREE_MB` | 1500 | memory guard for batch Unity and test runs |
| `KIT_MEM_WAIT_ROUNDS`, `KIT_MEM_WAIT_S` | 30, 10 | how long `run.sh` waits for that memory |
| `KIT_WORKERS` | 2 | Unity batch job workers |
| `KIT_GPU_INDEX` | unset | if set, batch Unity gets `-force-device-index <n>` (pin to the discrete GPU) |
| `KIT_COOLDOWN` | 0 | seconds between batch runs |
| `KIT_LICENSE_WAIT_ROUNDS`, `KIT_LICENSE_POLL_S` | 30, 2 | wait for a licensing client to exit |
| `KIT_LOWER_PRIORITY_ROUNDS`, `KIT_LOWER_PRIORITY_POLL_S` | 12, 5 | wait to lower Unity's priority |
| `KIT_KILL_AFTER_S` | 20 | grace before a timed-out job is killed |
| `KIT_LEFTOVER_GLOBS` | `Assets/InitTestScene*.unity` | `;`-separated files removed after a watchdog stop |

### Tests and compile

| Key | Default | Meaning |
|---|---|---|
| `KIT_TEST_OUT` | `<OS temp dir>/kit-tests` | where test result XML goes |
| `KIT_LINT_SKIP` | none | `,`-separated rules of `lint/rules.py` to leave out |
| `KIT_EDIT_LIMIT_S` | 600 | EditMode run limit |
| `KIT_PLAY_LIMIT_BASE_S`, `KIT_PLAY_LIMIT_PER_CLASS_S` | 300, 600 | PlayMode limit: base plus per class |
| `KIT_TEST_LIMIT` | unset | overrides the PlayMode limit |
| `KIT_ALWAYS_EDIT_TESTS` | none | EditMode classes `test.sh` always runs |
| `KIT_TEST_TIMEOUT_S` | 600 | one test class through the service |
| `KIT_TEST_MEMLOG` | unset | env var that turns on the per-test memory CSV (C# `TestMemoryLog`) |
| `KIT_RUNTIME_DIR`, `KIT_TESTS_DIR` | `Scripts`, `Tests` | source folders `compile_check.py` compiles |
| `KIT_EXTRA_ASSEMBLIES` | none | extra assemblies, `Name=Folder[\|package[\|DEFINE]]`, comma-separated |
| `KIT_RSP_PROJECT` | unset | another checkout's project whose `Library/Bee` holds Unity's last compile options (`compile_check.py --rsp-project`); `compile_check.py` is for the editor closed only |
| `KIT_COMPILE_LOCK_WAIT_S`, `KIT_COMPILE_LOCK_STALE_S`, `KIT_COMPILE_TIMEOUT_S` | 1500, 600, 900 | compile lock and run limits |

### The service (shots, lineups, test requests)

| Key | Default | Meaning |
|---|---|---|
| `KIT_SERVICE_DIR` | `<main checkout>/tools/unity/service` | queue and done folder |
| `KIT_VIEWS` | `review/views.json` beside `request.py` | named views for `request.py shot`: a JSON map `{"name": "x,y,z,yaw,pitch"}` or the review tier's `views.json` |
| `KIT_SHOT_SIZE` | 1600x900 | picture size |
| `KIT_SHOT_RENDERS` | 32 | renders per picture so temporal effects converge |
| `KIT_STREAM_REACH_M` | 250 | metres within which streamed scenes are opened for a shot (0 = none) |
| `KIT_EYE_HEIGHT_M` | 1.7 | a free camera under the ground is lifted to ground plus this |
| `KIT_ALLOWED_DIRTY` | empty | comma list of path prefixes allowed to be dirty at a branch checkout |
| `KIT_READY_LIMIT_S` | 900 | wait for the editor to finish compiling |
| `KIT_WARM_WAIT_S` | 20 | wait between the warm-up shot and the real one (0 = off) |
| `KIT_BRIDGE_TIMEOUT_S` | 300 | one bridge call |

### Agents, worktrees, hooks

| Key | Default | Meaning |
|---|---|---|
| `KIT_MAX_WORKTREES` | 6 | `worktrees.py` exits 1 past this many |
| `KIT_MIN_FREE_GB` | 30 | ... or under this much free disk |
| `KIT_MAIN_BRANCH` | `main` | branch a worktree must be merged into to be removed |
| `KIT_NOT_BUILDERS` | `unity-agent,picture-reviewer,Explore,Plan,web-fetch,claude-code-guide,statusline-setup` | subagent types that build nothing: the wrap-up and the agent-start hooks skip them (add your own player and tester agents) |
| `KIT_CHECKLIST_FILE` | `docs/process/checklists/agent-wrap-up.md` | the list the SubagentStop hook shows; the built-in generic list is used when it is missing |
| `KIT_CHECKLISTS_DIR` | `docs/process/checklists` | folder of the checklists `checklists.py` shows |
| `KIT_COORDINATOR_DIR` | `docs/process/coordinator` | the coordinator's notes; its `README.md` is the index shown at session start |
| `KIT_WORK_DAY` | `monday` | the user's working day(s): names or numbers (Monday = 0), comma-separated (`tuesday`, `tue,wed`), or `none`. The week-start checklist is shown at the first session on the first of them; the burn-down counts only these as working days (others are overtime). Set it at setup |
| `KIT_BURNDOWN_WINDOW`, `KIT_BURNDOWN_SLOPE_WEEKS`, `KIT_BURNDOWN_PACE_DAYS` | 5, 4, 14 | `burndown.py`: the moving average of playtest notes is the mean of the last N weekly points; weeks over which its change says rising or falling; calendar days the build pace is measured over |
| `KIT_README`, `KIT_PROGRESS_DIR` | `README.md`, `docs/progress` | where `burndown.py` embeds its section and writes the charts |
| `KIT_CHIME_FILE` | `tools/done-chime.ogg` | sound the idle chime plays (you supply it) |
| `KIT_STOP_CHIME_PLAYER` | `ffplay` | player command |
| `KIT_CHIME_WINDOW_HOURS` | 12 | background tasks started within this window count as busy |
| `KIT_BUSY_PROCESSES` | `unity,blender` | process names that count as a running batch job |

### Indexes and search

| Key | Default | Meaning |
|---|---|---|
| `KIT_CODE_ROOTS` | `<project>/Assets/Scripts` | `;`-separated code roots |
| `KIT_TEST_ROOTS` | `<project>/Assets/Tests` | `;`-separated test roots |
| `KIT_GENERATED_DIR` | `docs/generated` | output folder for generated docs |
| `KIT_LINES_FILE` | none | optional lines/strings CSV (unused-key check) |
| `KIT_ONBOARDING_TEMPLATE`, `KIT_ONBOARDING_NOTES` | bundled template, none | template, and optional JSON of folder notes and tool groups |
| `KIT_TODO_FILE`, `KIT_TODO_FILES` | `todo.md`; `todo.md,todo-later.md` | todo files read by the onboarding map and the search |
| `KIT_CONSOLE_FILE` | none | optional debug-command map for the onboarding doc |
| `KIT_TOOLS_DIR`, `KIT_TOOL_LINE_MAX` | `tools`, 160 | tool list location and line length |
| `KIT_GIT_TIMEOUT_S` | 60 (onboarding), 300 (PlayMode index) | git calls |
| `KIT_PLAYMODE_ROOT` | `<first test root>/PlayMode` | PlayMode tests |
| `KIT_ROOT_NAMESPACE` | assembly prefix | namespace whose `using` lines count as systems |
| `KIT_SMOKE_CLASSES`, `KIT_SHARED_FIXTURES`, `KIT_SCENE_ATTRS` | none | tier and scene hints for the PlayMode index |
| `KIT_PICTURE_MARKERS`, `KIT_PROBE_MARKER` | `Shot,Screenshot`; `Probe` | names that mark picture and probe tests |
| `KIT_PICTURES_DIR` | `<OS temp dir>/kit-pictures` | where picture tests write |
| `KIT_NEAR_USES`, `KIT_FLAKY_FLIPS`, `KIT_UNMEASURED_S` | 3, 3, 10 | PlayMode index thresholds |
| `KIT_TIER_IGNORE_FOLDERS` | `Editor,Core,Common` | folders ignored by the tier logic |
| `KIT_SEARCH_ROOTS` | repo root | `;`-separated roots for `asset_search.py` |
| `KIT_SEARCH_SKIP` | `Library,Temp,Logs,obj,Builds,node_modules,worktrees` | folders skipped |
| `KIT_SEARCH_TEXT_EXT` | `.cs,.py,.md,.sh,.json,.txt,.csv` | text extensions searched |
| `KIT_SEARCH_LIMIT` | 40 | hits per section |
| `KIT_DCC_EXTS` | `.blend` | DCC source extensions for `--blend` |
| `KIT_BLENDER_EXE`, `KIT_BLEND_SUMMARY` | `blender` on PATH, else the usual Windows install path; none | Blender for every `blender/` launcher and the `.blend` summary |
| `KIT_BLEND_LOCK`, `KIT_BLEND_TIMEOUT_S`, `KIT_BLEND_WAIT_S` | `<OS temp dir>/kit-blend.lock`, 900, 3600 | that summary's lock and limits |

### Coverage, models, audits, gates

| Key | Default | Meaning |
|---|---|---|
| `KIT_COVERAGE_ASSEMBLIES` | none, required | comma list of assemblies `coverage.sh` measures |
| `KIT_TEST_COPY` | none | another checkout `coverage.sh` runs in, so work in this one goes on |
| `KIT_COVERAGE_OUT` | `<OS temp dir>/kit-coverage` | where coverage reports go |
| `KIT_MODELS_DIR` | none | folder of models, each `<folder>/<id>/<id>.blend` (or `.fbx`), for `blender/` scripts that take `--models` or `--folder` |
| `KIT_UNITY_BLENDER_SCRIPT` | none | `<Unity install>/Editor/Data/Tools/Unity-BlenderToFBX.py`, for `check_blends.py` |
| `KIT_BLENDER_CONFIG` | Blender's own config folder | where `install_unity_hook.py` puts its startup script |
| `KIT_LOD_TIMEOUT_S` | 600 | one Blender run of `make_lods.py` |
| `KIT_LOC_API`, `KIT_DEV_ONLY` | `Loc\.(Get\|Has\|Format\|Or)`; `/Editor/\|/Tests/\|Console\|Telemetry` | regexes for `find_strings.py`: the localisation call that takes a key, and paths whose text only developers read |
| `KIT_GATED_FILE` | none (no gate) | repo-relative path `pre_commit_gate.sh` guards |
| `KIT_REVIEW_DIR` | `docs/test-runs/picture-review` | folder of review reports the gate reads (newest `*.md` counts) |
| `KIT_LANDMARK_CHECK` | none | optional command the gate runs first; non-zero refuses the commit |
| `KIT_PROBE` | none | environment variable only (a Unity editor cannot read `kit.config.json`): what `SceneProbe` looks up |

## License

MIT, see `LICENSE`.
