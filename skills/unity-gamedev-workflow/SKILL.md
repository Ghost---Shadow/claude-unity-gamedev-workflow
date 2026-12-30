---
name: unity-gamedev-workflow
description: Set up and run a Unity game project with Claude Code the way a long-running solo project did. Covers driving the user's open Unity editor over the bridge (compile, EditMode tests, edit-mode screenshots through an async request queue), a Haiku "unity-agent" runner, builder agents in worktrees with briefs, offline building with Unity closed, lint rules, hooks that show a yes/no checklist at each moment (spawn, agent start and wrap-up, merge, commit, week start), heavy-job locking for RAM-limited machines, a todo/playtest/forecast loop with a burn-down, human-review before/after pairs, picture review, coordinator notes in the repo and a CLAUDE.md template. Use when starting or onboarding a Unity project in Claude Code, when asked to set up the editor bridge, test and screenshot queue, agents, playtest or human-review workflow, or when a Unity session keeps re-asking permission, crashing the machine with parallel heavy jobs, or "fixing" visual bugs without looking at a picture.
when_to_use: Unity, game dev workflow, editor bridge, com.unity.pipeline, EditMode tests in the open editor, screenshot queue, unity-agent, picture review, human review pairs, builder brief, worktrees for agents, playtest forecast, checklists and hooks, burn-down, CLAUDE.md for a game project, coordinator notes.
---

# Unity game-dev workflow for Claude Code

A process kit extracted from a real Unity project and generalised. It is **process and tooling only**: how Claude works with the user's open editor, tests, agents, git, reviews and machine limits. It deliberately holds no art direction, design taste or tone: those are the user's, and `references/art-and-taste.template.md` is where they go.

Paths below are relative to this skill: `${CLAUDE_SKILL_DIR}`. The scripts were written on Windows with Git Bash and also run elsewhere in spirit; treat them as a starting point and adapt (see README "Status").

## When to use this skill

- The user is starting a Unity project in Claude Code and wants the workflow set up once.
- The user wants Claude to compile, test and take screenshots **through the editor they leave open** instead of launching batch Unity.
- The user runs several agents or sessions and needs rules for briefs, worktrees, merges, send-backs and wrap-up.
- The machine pages to disk or crashes under parallel imports, bakes or test runs.
- Visual fixes keep "coming back" because nothing looked at a picture.

Do not use it for engine-feature questions (the Unity docs skill covers those) or for art and design decisions.

## The rule behind everything

**The user leaves the editor open. Claude works through it, not beside it.** One heavy job at a time. Decide and go. A fix is not fixed until a picture or a test shows it.

## Setup order

Do these in order; each takes minutes. Steps marked (editor) need the Unity editor open on the project.

1. **Machine facts, asked once.** Ask the user, in one short message with defaults stated: RAM to spare, whether the machine has an integrated GPU next to a discrete one (then set `KIT_GPU_INDEX`), the Unity version and render pipeline, which day(s) of the week they work (`KIT_WORK_DAY`; the week-start checklist and the burn-down use it) and how to read ETAs, whether a DCC (Blender) session exists (it then gets no agents), languages and banned words for shipped text. Read `references/machine-and-safety.md`. Keep repo paths short.
2. **Install the tooling.** From the skill folder:
   `python ${CLAUDE_SKILL_DIR}/scripts/install.py <repo-root> --samples --seeds`
   It copies `scripts/` to `<repo>/tools/`, the editor C# into the Unity project, the sample docs into `docs/`, the todo files and agent files, and writes the coordinator seeds as one note each into `<repo>/docs/process/coordinator/` with a `README.md` index. It never overwrites. **The seeds are process documents in the repo, not private Claude memory** (before 0.3.0 `--seeds` took a memory folder; an old call still works, the folder is ignored): the agents, the other sessions and the user can all read them, a hook shows the index at every session start, and a new standing rule from the user goes into the matching checklist, common-knowledge or this folder, never into private memory. Skip seeds marked (conditional) until their condition is true; confirm the (ask once) ones.
3. **Configure in one place.** Edit `<repo>/kit.config.json` (or set environment variables): `UNITY_EXE`, `UNITY_PROJECT`, `KIT_MAIN_SCENE`. Every other setting has a default; the full table is in the README. `python tools/kitconfig.py show` prints what is set.
4. **CLAUDE.md.** Copy `references/CLAUDE.md.template` to the repo root as `CLAUDE.md`, fill the `{{...}}` slots, delete what does not apply. Keep it short; it is read every session.
5. **Fill in art and taste.** Step 2 installed `references/art-and-taste.template.md` as `docs/art-and-taste.md`. Ask the user to fill each slot (look, set dressing, UI palette, tone and writing, performance feel, what players asked for), or fill it from their words. Agents read it before visual or text work. Add a line whenever the user corrects taste.
6. **Hooks and agents.** Merge the `hooks` block of `references/samples/claude/settings.hooks.json` into `.claude/settings.json`: the checklist hooks (`tools/hooks/checklists.py`: SessionStart, Agent spawn, SubagentStart, Bash, UserPromptSubmit, PostToolUse; the Bash and cleanup hooks have `"shell": "bash"` and the Bash one reads stdin with `d=$(cat)`, since `$(</dev/stdin)` is empty in a Windows hook), the SubagentStop wrap-up, and the idle chime. Set `KIT_WORK_DAY` and add `.claude/hook-state/` to `.gitignore`. The two Haiku agents are installed at `.claude/agents/unity-agent.md` and `picture-reviewer.md`, and the three offline workflows at `.claude/workflows/`. Check `ffplay` if the chime is wanted.
7. **Docs.** The samples give `docs/agents/builder-brief.md`, `docs/agents/common-knowledge-and-mistakes.md` (its first section is the rules every agent follows), `docs/process/*`, **`docs/process/checklists/`** (one file per moment, every item a yes/no question), `docs/human-review/`, `docs/ledgers/`, `docs/playtest-forecast.md` and the todo files. Adapt them to the project; replace the examples with the project's own.
8. **Git guard hooks.** Add `.git/hooks/pre-commit` and `pre-merge-commit` that refuse a commit on a detached HEAD (text in `references/unity-editor-workflow.md` section 4). They are not versioned: re-add after each fresh clone.
9. **(editor) Bridge.** Add the `com.unity.pipeline` package, open the editor, confirm `Library/Pipeline/.unity-pipeline-port` exists and `script eval 'return "ok";'` answers. Turn auto tick on. Read `port` only, never print the token (`references/unity-editor-workflow.md` section 1).
10. **(editor) First EditMode test.** Write one trivial test, run it with `python tools/unity/editor_tests.py <Class>`. That proves compile, refresh and test run work through the editor.
11. **(editor) The service.** Take one shot: `python tools/unity/request.py shot <x,y,z,yaw,pitch>` then have the unity-agent run `python tools/unity/service/serve.py`. Read the picture at full size. Try a camera under the ground and confirm the log says `lifted`. Fill the `PROJECT HOOK` spots in `tools/unity/csharp` copies (named views, exposure, streaming) as needed.
12. **First "before" shot** of a known place: it is the first human-review before. Commit the setup with exact paths.
13. **The in-game report key (F9)**, built before the first playtest: one key takes the picture, then a one-line note, and files both with the camera as a shot spec (`references/agents-and-workflow.md` section 8). If agents ever play in the editor, make the game's save code use a copy of the saves while `Kit.AgentEvalAt` is fresh (`references/unity-editor-workflow.md` section 4).

## Daily rules in short

- **Editor:** compiles, shots, EditMode classes (one at a time) and rebuilds go through the open editor. Never `compile_check.py` (editor closed only) or batch Unity beside it. Never Play while the service is mid-request. A "reload?" dialog blocks the bridge: put an empty scene up first.
- **Heavy jobs:** `bash tools/heavy.sh <cmd>` waits for free RAM, then the lock. One at a time. Timeouts on every command. Never `&` a batch script in a foreground call.
- **Agents:** at most two builders at once (except an offline stretch with Unity closed, `references/offline-stretch.md`). The first try mid-tier (Sonnet); sent back once, mid-tier again; sent back twice, the top model at high effort with every earlier attempt in the brief; the fast model for mechanical and play work; pass `model` on every Agent call; no model version numbers in rules. The brief opens with the ticket in the user's own words and adds only what is particular: the agent-start hook names the three docs (common-knowledge with its rules for every agent, the builder brief, the area's knowledge from the agent's `<area>: <task>` name). Agents find code by grepping the generated onboarding map and code index, reading them whole only as a last resort. A wrong result is re-queued, never just noted.
- **Worktrees:** one per agent; never run Unity in one; `python tools/process/worktrees.py --clean --keep <ids>` after every merge.
- **Git:** commit on `main` when done and checked, always push, stage exact paths (never `-a`, `-A`, `.`), never LFS, only reusable scripts in `tools/`.
- **Pictures:** read each shot full size, one at a time; edit-mode only; every merged task, play-only ones included (shot in play on a copy of the saves), gets a before/after pair in `docs/human-review/<date>.md`; a pair that shows the fix did not take goes back to its author.
- **Tests:** EditMode of plain logic first; PlayMode in the smallest scene; full runs overnight or on request; a fix for something asked before gets a test that fails if it comes back.
- **Todo:** `todo.md` holds only what is next; no feature the user did not name goes in, not even as "Decide". Week start triages the builders' onboarding critiques and regenerates the burn-down (`tools/progress/burndown.py`); week wrap-up regenerates it again.
- **Checklists:** go down `docs/process/checklists/` at each moment (the hooks show most). New standing rules go into the process (a checklist, common-knowledge, `docs/process/coordinator/`), never private memory.
- **A landmark** (a town, a yard, a big building's grounds): its own scene, real places, a plan to scale, a coloured blockout, concept art over it, then real assets, in that order (`docs/process/checklists/landmark.md`).
- **After a world rebuild,** find the subject of an "after" shot in today's world (a raycast, the terrain's paint, the object by name) before queueing it.
- **Estimates:** as a fraction of the 5-hour usage limit, never in days.

## References (read the one you need)

| File | Read it when |
|---|---|
| `references/unity-editor-workflow.md` | the bridge, compiling, testing, the request queue, the picture pipeline and its traps, batch Unity, files to install |
| `references/agents-and-workflow.md` | sessions, models and escalation, briefs, worktrees, checklists and their hooks, merging, todo layout, playtest ritual, human review, picture-review tier |
| `references/offline-stretch.md` | building with Unity closed: the plan and its packages, builder plus reviewer, merging, the owed list and shot list, the bug hunt |
| `references/landmark-redesign.md` | a town, a yard or a big building's grounds is to be built or redone: own scene, real places, floor plan, blockout, concept art, real assets |
| `references/machine-and-safety.md` | RAM, SSD, GPU, long paths, memory and heavy jobs, timeouts, privacy, money, secrets, git |
| `references/coordinator-seeds.md` | ready notes for `docs/process/coordinator/` with Why and How to apply, plus the index |
| `references/CLAUDE.md.template` | the short project CLAUDE.md |
| `references/art-and-taste.template.md` | the user's own look, taste and tone (empty slots) |
| `references/samples/` | sanitised sample docs: agents, process and checklists, human review, ledgers, forecast, todo files, Claude agents and hooks |
| `scripts/` | the tooling (installed to `tools/`); `scripts/README.md` lists every script; the C# is in `scripts/unity/csharp/` with its own README |

## Tooling map

| Path in the project | What it does |
|---|---|
| `tools/kitconfig.py` | every setting: environment, then `kit.config.json`, then the default |
| `tools/heavy.sh` | one heavy job at a time, RAM wait (never gives up) before the lock, a dead holder's lock taken over, `--status` |
| `tools/unity/request.py` | async request writer: `shot`, `lineup`, `tests`, `status`, `list` |
| `tools/unity/service/serve.py` | the runner a unity-agent loops: serves the queue through the open editor |
| `tools/unity/editor_tests.py`, `results.py` | EditMode classes in the open editor; summarise a results file |
| `tools/unity/compile_check.py` | compile with Unity's own compiler, **editor closed only** (refuses when the project is open) |
| `tools/lint/*` | rules on the code's text, run with the compile check, each with a planted case (`--selftest`) |
| `tools/unity/run.sh`, `test.sh` | batch Unity wrapper and the test runner (editor closed) |
| `tools/unity/coverage.sh`, `overcoverage.py`, `test_times_html.py` | code coverage as HTML or per test; the over-coverage report; test times as one page |
| `tools/unity/unitypackage_extract.py` | part of a `.unitypackage` into the project without the import dialog |
| `tools/unity/review/run.py`, `views.json` | the picture-review tier |
| `tools/index/*` | code index, asset index, onboarding map from `// Purpose:` lines, derelict scan, PlayMode index |
| `tools/audit/*` | duplicate and near-duplicate code scans, string-literal scan (leads, read by hand) |
| `tools/blender/*` | background-Blender model cleanup and checks (merge by distance, base origin, extents, LODs, `COL_` colliders, `.blend` as the source, stills); CPU only |
| `tools/art/blockout.py` | a floor plan as plain coloured blocks from any camera: the guide concept art is painted over |
| `tools/search/asset_search.py` | find an asset's files, code, tests, tools and docs without an agent |
| `tools/hooks/*` | checklist hooks (`checklists.py`), SubagentStop wrap-up, idle chime, pre-commit gate for a rebuilt generated file |
| `tools/progress/burndown.py` | burn-down, playtest-notes chart and ETA from the todo files' git history, on the user's working days |
| `tools/process/worktrees.py` | list and clean agent worktrees |
| `tools/process/offline_shots.py` | the list of pictures owed by what was built with Unity closed |
| `tools/process/drive_upload.py`, `tools/textures/fetch_ambientcg.py`, `tools/audio/lead_silence.py` | resumable Drive upload of a build; CC0 texture sets with a ledger line; clips with the most lead silence |

## Principles in one breath

The editor stays open and Claude works through it. Decide and go; ask only for what is the user's alone. Mid-tier model first, top model on failure, fast model for mechanical work. A wrong result is re-queued until right, and a fix is verified by a picture. One heavy job at a time. Build only the delta. Estimates are percentages of the usage limit. Rules live in the process (checklists, common-knowledge, `docs/process/coordinator/`), never in private memory. Taste is the user's: keep it in `docs/art-and-taste.md`, not in the rules.
