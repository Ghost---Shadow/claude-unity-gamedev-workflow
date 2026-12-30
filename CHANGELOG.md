# Changelog

## 0.11.0

- **Has Unity leaked?** A new step in the agent exit checklist: each agent checks how much memory the open editor holds and restarts it if it has swollen. New `scripts/unity/editor_memory.py` does both (`--restart`): it leaves an editor in play mode or with a scene unsaved alone, and never opens one that's shut. The unity-agent does it when its queue is empty. New settings `KIT_EDITOR_SWOLLEN_MB`, `KIT_EDITOR_MIN_COMMIT_MB`, `KIT_EDITOR_ARGS`. The notes that said nobody restarts the editor for memory now say this.

## 0.10.0

- **Landmarks:** how a place in the world is built or redone: a scene of its own, real places measured, a floor plan to scale, a coloured blockout from the plan's numbers, concept art painted over it, then real assets matched to the picture. New `references/landmark-redesign.md` and the checklist `landmark.md`.
- **New `scripts/art/blockout.py`** (with `blockout_sample.py`): a plan's buildings, roads and slope as plain coloured blocks from any camera, a few seconds a picture, with no 3D program and no graphics card.

## 0.9.0 (2026-12-29)

- **The offline stretch:** building with Unity closed, many agents at once. New `references/offline-stretch.md`, sample plan, owed and shot-list files (`samples/docs/plans/`), and three workflows installed to `.claude/workflows/`: `offline-build` (a builder a package in its own worktree, a second agent reviews, up to three tries, a stopped package goes on where it was), `offline-hunt` (read-only bug hunt, a second agent tries to refute each find) and `offline-shots` (every picture the merged work owes, checked by a second agent). The spawn, cleanup and merge checklists allow for it.
- **New `scripts/process/offline_shots.py`:** keeps the pictures owed, one file a package, never writing over ticks.
- **New `scripts/lint/`:** rules that only read the code's text, run without Unity: `??` on a Unity object, scene searches in editor tools, `// Purpose:` lines, `GetHashCode`, per-frame position writes. Each has a planted case (`--selftest`). `compile_check.py` now runs them and fails on a fault: an existing project that can't pass yet uses `--no-lint` or `KIT_LINT_SKIP`.
- **`compile_check.py`** builds into a folder of its own in a git worktree, so parallel builders don't overwrite each other's assemblies.
- **`offline_tests.py`:** stops when the compile left no assemblies (it used to test Unity's old ones and remember every new test as needing the editor); a worktree starts from the main checkout's lists; `--forget` takes class names; a class that doesn't exist fails; a slow class is run once by itself before it is left out.
- **Chime:** a running workflow counts as work still going.
- **Checklists and notes:** scene audits after a rebuild, the Unity version and what piles up outside git at week start and wrap-up, the Windows commit limit, camera and `look_for` traps in picture review.

## 0.8.0

- **A done file a week:** at the week's end `scripts/process/move_done.py` moves the finished work into its own `docs/archive/todo-done-YYYYMMDD.md`, and `todo-done.md` is just the list of them, so `todo.md` stays small. It also takes ticked boxes under an open one and sections with nothing left open. The week wrap-up checklist does the move, the week start one checks it was done. `KIT_DONE_HEADING` is gone; `KIT_ARCHIVE_DIR` is new. An old `todo-done.md` holding boxes: split it by hand into `docs/archive/todo-done-YYYYMMDD.md` files first, as `--apply` rewrites it.

## 0.7.0

- **New `scripts/blender/mend_skin_tears.py`:** finds skin that tears as a rigged model moves, in every clip, and smooths the weights only there; its far versions too (`--check` only measures).
- **Picture review:** stills that lie. One view per editor call, the first drawing thrown away, and a second shot before anything is called missing or floating.
- **Editor and play checklist:** a solo look or play check happens in the open editor; a build is only for co-op between two copies and before a playtest.

## 0.6.0

- **`scripts/unity/offline_tests.py` runs many more tests without the editor (Unity 7).** A few engine calls that are only sums or settings (rotations, noise, `PlayerPrefs`, `Animator.StringToHash`, the language) are answered by `offline/Engine.cs`, and every run first checks those sums against answers a real editor gave (`offline/engine_golden.txt`; `--golden` asks again). A test that asks for anything else is stopped alone, not the whole process, so trying every test takes seconds. In the source project: 1,793 to 2,238 test methods, 7 minutes to 22 s. On an older Unity it runs as before.
- **`--why`** counts which engine calls stop the tests that still need the editor. Look there before splitting tests by hand.

## 0.5.0

- **New `scripts/unity/offline_tests.py`:** the EditMode tests that need no engine run without the editor in about a minute, beside an open one. It learns which tests do need it and never counts those as passed. The commit and agent wrap-up checklists ask for it.
- **New `scripts/blender/check_inside_out.py`:** finds pieces of models turned inside out (`--fix` turns them). The after-screenshot and wrap-up checklists ask for it.
- **New `scripts/unity/foot_speed.py`:** measures sliding feet in the open editor without play mode.
- **`editor_tests.py`:** says how many tests checked nothing (skipped, inconclusive) and why.
- **Agents' knowledge in two files:** `knowledge.md` is a page of the rules in force, read whole and under 12 KB; `history.md` holds each task's notes and is searched, not read. The brief, common knowledge, wrap-up list and agent-start hook say so.
- **Checklists:** one picture per image, never a contact sheet; the editor log's exceptions first at week start.

## 0.4.0

A week of the source project's process changes.

- **Briefs:** a builder's brief holds three things (common-knowledge, the area's knowledge, the todo box ids); every fact about the task goes into the box, committed and pushed before the spawn. The spawn checklist also asks for five searches that the box isn't built already, both slots filled, a service agent running, and a box fit to hand out.
- **Merge and wrap-up:** the generated indexes are remade in the agent's worktree by `agent_exit_checklist.py` (its diff goes into the report; give the hook 600 s) and on main after each merge; a box that can't be ticked is noted at the merge; every test class that reads the change is run.
- **Time limits:** `heavy.sh` waiters give up after `KIT_HEAVY_WAIT_S` (1800 s, exit 75) and a holder is stopped after `KIT_HEAVY_MAX_S` (2700 s, exit 124); neither is silent.
- **`serve.py`:** holds the heavy lock for its whole run (through Git's bash by full path on Windows), serves nothing while the editor plays (exit 4), starts no new branch after `KIT_SERVE_RUN_S`.
- **`request.py wait <ids>`:** blocks until the results are there; run it in the background so the finish is a notice.
- **New `scripts/process/commit_on_main.sh`:** checks HEAD and commits exact paths under the lock.
- **`burndown.py`:** each playtest note counts once, "(automatic note)" lines don't count, and the forecast follows a falling average down.
- **Checklists:** enlarge the contact point before ticking a clipping fix; compile and build in separate bridge calls; an empty scene before `git checkout` of an open one; edit tracked files inside the locked script that commits them; quoted heredocs.

## 0.3.0

Folds the process changes of one working day of the source project into the kit.

- **Checklists:** `references/samples/docs/process/checklists/` holds one file per moment (README index; week-start, session-start, spawn-agent, agent-start, editor-and-play, agent-wrap-up, cleanup-after-agent, before-screenshot, after-screenshot, merge, main-rebuild, commit, user-reports, session-wrap-up, week-wrap-up). Every item is a yes/no question: yes is good, a no is put right first. The old `agent-exit-checklist.md` sample is merged into `agent-wrap-up.md` and removed; `KIT_CHECKLIST_FILE` now defaults to `docs/process/checklists/agent-wrap-up.md`.
- **Hooks:** `scripts/hooks/checklists.py` (modes `session`, `spawn`, `agent-start`, `bash`, `prompt`, `cleanup`) shows the matching checklist at its moment; `agent_exit_checklist.py` now shows agent-wrap-up and leaves a marker for the cleanup list. The sample `settings.hooks.json` wires them all (the Bash hook reads stdin with `d=$(cat)`, since `$(</dev/stdin)` is empty in a Windows hook, and both shell hooks carry `"shell": "bash"`). Every failure is swallowed, exit 0. New settings `KIT_WORK_DAY` (default `monday`; `kitconfig.work_days()`), `KIT_CHECKLISTS_DIR`, `KIT_COORDINATOR_DIR`.
- **Rules for every agent:** the sample common-knowledge now starts with a "Rules for every agent" section (no direct control, queue shots and tests, no `-batchmode`, the copy of the saves, the heavy lock, leave the editor as found, timeouts, the user's own steps, commits, no spawning, say what didn't work); the agent-start hook injects it.
- **Briefs and models:** the agent-start hook names the three docs (common-knowledge, builder brief, the area's knowledge from the agent's `<area>: <task>` name, noted by the spawn hook), so a brief opens with the ticket in the user's words and adds only what is particular. Escalation spelt out: first try Sonnet, sent back once Sonnet again, sent back twice Opus at high effort; no model version numbers. Agents find code by grepping the generated onboarding map and code index.
- **No private memory:** `references/memory-seeds.md` is now `references/coordinator-seeds.md`, and `install.py --seeds` writes the seeds into `<repo>/docs/process/coordinator/` with a `README.md` index (the SessionStart hook shows it) instead of a memory folder; an old `--seeds <folder>` still works, the folder is ignored. New seeds `rules-go-into-the-process` and `week-rituals`.
- **Week rituals:** week start triages the onboarding critiques (onboarding points into `docs/agents`, game issues into the week's todo, tool asks into `docs/refactoring-opportunities/`, triaged files deleted) and regenerates the burn-down; week wrap-up regenerates it again. New `scripts/progress/burndown.py` (todo-file burn-down, playtest notes per week with a moving average of the last `KIT_BURNDOWN_WINDOW` points, ETA on `KIT_WORK_DAY`; boxes per note counted from `playtest-issues.md` as it stood when the playtest's section was written).
- **Moving done work:** new `scripts/process/move_done.py` (dry run, `--apply`) moves ticked boxes word for word to `todo-done.md` and first stamps each open box left in a part-done section with its id (`12b-3: ...`), so ids hold; the week-wrap-up checklist asks for it (`KIT_TODO_FILE`, `KIT_TODO_DONE_FILE`, `KIT_DONE_HEADING`). `burndown.py` counts the playtest section's boxes as first written (todo.md at the commit that wrote the section), like the notes.
- **After a world rebuild**, find the subject in today's world (a raycast, the terrain's paint, the object by name) before queueing the after shot.

## 0.2.2

- Human review: one file per day (`<date>.md`, the day the task merged), not per week; every fix gets its pair, play-only ones shot in play on a copy of the saves.
- Agents: at most two builders running at once; pause extras and resume them as slots free.

## 0.2.1

- `serve.py` always goes back to the branch it left: it records it in `.git/serve-home` and returns in a `finally`; a run killed from outside is put right by the next run.
- Todo: box ids (`<section>-<n>`) never move; a reopened box is un-ticked in place and referenced by id from the week it's queued for. Reports made while the user reviews are re-queued to next week, not fixed on the spot.
- Human review: a Tackle-first section (nothing found, or couldn't reach), embedded pictures, console commands and lineup scenes for what play can't reach, points-of-interest labels, interiors shot in play.
- Common knowledge: never set `transform.position` on a moving thing with a collider; hand-finished work is never re-made by a script or session (with a `hand_finished` guard).
- Memory seeds: the three rules above.

## 0.2.0

- `heavy.sh`: a nested call (a job under heavy.sh that calls heavy.sh again) runs at once instead of waiting on its own lock forever (`KIT_HEAVY_HELD`); the one-lock rule in its header.

Folds a second round of tooling and lessons from the same project into the kit.

- Scripts: Blender model tools (`blender/`: merge by distance, model check, base origin, extents, LODs, `COL_` colliders, `.blend` as the source, texture wiring, stills, inspect scripts), audits (`audit/`: duplicate and near-duplicate code, string literals), `index/asset_index.py`, `unity/coverage.sh`, `overcoverage.py`, `test_times_html.py`, `unitypackage_extract.py`, `hooks/pre_commit_gate.sh`, `process/drive_upload.py`, `textures/fetch_ambientcg.py`, `audio/lead_silence.py`. `scripts/README.md` lists every script. `install.py` copies the new groups and the runtime C#.
- Editor-side C#: scene audits (untextured materials, coplanar boxes, z-fights, missing colliders), `SceneProbe`, `BlendColliders`, `BlendLods`, model importers and reports, more tests; `KitImportChanges` gains `AssetContents`, `PrefabRecords`, `UnityYaml` and a save-only-changed helper; `KitLineup` measures each model from a side-on picture of it alone and takes Blender's extents. Still not compiled in a fresh project.
- `heavy.sh` merged with a stronger version: records the holder's pid, takes a lock over only when its process is gone, never gives up waiting for memory by default, `--status`, progress every 5 minutes. Defaults changed: `KIT_HEAVY_STALE_MIN` 40 to 2 (holderless locks only), `KIT_HEAVY_WAIT_ROUNDS` 40 to 0 (wait as long as it takes).
- `serve.py` stamps every eval (`KIT_AGENT_STAMP_KEY`, default `Kit.AgentEvalAt`) so game code can run an agent's play on a copy of the saves; `request.py` takes named views (`KIT_VIEWS`); `worktrees.py --main`; `compile_check.py` is "editor closed only" (refuses on `Temp/UnityLockfile`, `--rsp-project`, `--force`).
- `kitconfig.py`: `get_list`, `blender_exe`, `code_root`, `find_unity_project(up=)`, `need_unity_project`.
- New settings: `KIT_AGENT_STAMP_KEY`, `KIT_VIEWS`, `KIT_COVERAGE_ASSEMBLIES`, `KIT_TEST_COPY`, `KIT_COVERAGE_OUT`, `KIT_MODELS_DIR`, `KIT_UNITY_BLENDER_SCRIPT`, `KIT_BLENDER_CONFIG`, `KIT_LOD_TIMEOUT_S`, `KIT_LOC_API`, `KIT_DEV_ONLY`, `KIT_GATED_FILE`, `KIT_REVIEW_DIR`, `KIT_LANDMARK_CHECK`, `KIT_PROBE` (environment only).
- References: the in-game report key (F9) and the note-to-fix before/after loop; an agent's play on a copy of the saves; heavy-lock rules; pre-commit gate for generated files; asset index and duplicate scans; the `close-up-each-placed-piece` memory seed; the install tables list every new script and setting.

## 0.1.0

First public version. Extracted from a real Unity project and generalised.

- Skill `unity-gamedev-workflow`: setup order, daily rules, references.
- References: editor workflow, agents and workflow, machine and safety, memory seeds, CLAUDE.md template, empty art-and-taste template, sanitised sample docs.
- Scripts: shared config (`kitconfig.py`), heavy-job lock, request queue and service runner, EditMode test runner, compile check, batch wrappers, picture-review runner, indexes, search, hooks, worktree cleaner, installer.
- Editor-side C# (capture, lineup, streaming hook, import-changes helper, two EditMode tests), not yet compiled in a fresh project.
- Art direction, taste and tone are deliberately not part of the kit.
