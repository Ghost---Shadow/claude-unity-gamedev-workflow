# Kit scripts

What `install.py` copies to `<repo>/tools/` (folders keep their relative links: `unity/coverage.sh` calls `run.sh` and `overcoverage.py`
beside it, `unity/review/run.py` calls `unity/request.py`, every Python script finds `kitconfig.py` by walking up). Each file starts with a header: what it does,
how to run it, what it needs. Settings are read through `kitconfig.py`: environment variable, then `kit.config.json`, then the default (the tables in the
top-level README list every key). Blender scripts that run *inside* Blender take arguments only; their host-side launchers use `kitconfig`.

Needs: Python 3.8+ for every `.py`; Git Bash or any POSIX shell for the `.sh`; Blender 3.6+ for `blender/` (`KIT_BLENDER_EXE`, else `blender` on PATH);
Unity 2022.3+ for the C#. Rule for every Blender script: Cycles on the CPU or an NVIDIA GPU only, never a weak or AMD GPU (`KIT_GPU_INDEX`).
Compile-check what you copy (`python -m py_compile`, `bash -n`) before relying on it; the C# was never compiled by the kit.

## Core and Unity

| Path | What it does | Run |
|---|---|---|
| `kitconfig.py` | Every setting: environment, then `kit.config.json`, then the default; `get`, `get_int`, `get_list`, `find_unity_project`, `blender_exe`, `code_root`, `work_days` (`KIT_WORK_DAY`). | `python kitconfig.py show` |
| `heavy.sh` | One heavy job at a time, machine-wide: wait for free RAM, then the lock (its holder's pid is kept; a dead holder's lock is taken over, a live one's never); waits as long as it takes. | `bash heavy.sh <cmd...>`, `--status` |
| `unity/request.py` | Async request writer for the Unity service: `shot` (a named view, from `KIT_VIEWS`, or `x,y,z,yaw,pitch`), `lineup`, `tests`, `status`, `list`. | `python request.py shot --time noon -- <view>` |
| `unity/service/serve.py` | The runner a unity-agent loops: serves the queue through the open editor; checks other branches out detached; stamps every eval so game code can tell an agent's play from the user's (`KIT_AGENT_STAMP_KEY`). | `python serve.py` |
| `unity/editor_memory.py` | Has the open editor leaked? How much memory it holds; `--restart` starts it afresh if that's too much (not in play mode, not with a scene unsaved, never one that's shut). A step of the agent exit checklist. | `python editor_memory.py`, `bash heavy.sh python editor_memory.py --restart` |
| `unity/editor_tests.py`, `results.py` | EditMode classes one at a time in the open editor; summarise a results file. | `python editor_tests.py <Class> ...` |
| `unity/offline_tests.py`, `offline/Offline.cs`, `offline/Engine.cs` | The EditMode tests that need no engine, run without the editor in about a minute (it may be open); learns which tests do need it. | `python offline_tests.py [Class ...] [--learn]` |
| `unity/foot_speed.py` | Do a walker's feet slide? The planted foot's speed against the body's, in the open editor, no play mode. | `python foot_speed.py A.prefab 1.2 3` |
| `unity/compile_check.py` | Compiles with Unity's own Roslyn without starting Unity: **editor closed only** (refuses when `Temp/UnityLockfile` exists, `--force` for a stale one; a worktree uses `--rsp-project`). With the editor open, compile through it. | `python compile_check.py [--tests] [--warnings]` |
| `lint/lint.py`, `rules.py`, `allowed.py`, `selftest.py` | Rules that only read the code's text (`??` on a Unity object, unsorted scene searches in editor tools, `// Purpose:` lines, `GetHashCode`, per-frame position writes), in seconds, without Unity; `compile_check.py` runs them (`--no-lint` leaves them out, `KIT_LINT_SKIP` some). | `python lint.py [--selftest]` |
| `unity/run.sh`, `test.sh` | Batch Unity with a wall-clock limit and a RAM wait (kills only that batch Unity); the test runner for named EditMode and PlayMode classes (editor closed). | `bash test.sh <tag> "PlayClass" "EditClass"` |
| `unity/coverage.sh` | Code coverage of your assemblies as an HTML report, or per test for `overcoverage.py` (Code Coverage package; `KIT_COVERAGE_ASSEMBLIES`, optional `KIT_TEST_COPY`). | `bash coverage.sh <tag> edit` |
| `unity/overcoverage.py` | Over-coverage report from per-test OpenCover files: methods run by the most tests, identical and subsumed tests. A signal about single responsibility and mock seams, not a delete list. | `python overcoverage.py <folder>`; `--selftest` |
| `unity/test_times_html.py` | How long each test takes, as one sortable HTML page. | `python test_times_html.py` |
| `unity/unitypackage_extract.py` | Takes part of a `.unitypackage` into the project without the import dialog, with everything it references by GUID. | `python unitypackage_extract.py pack.unitypackage -i 'Assets/X/*'` |
| `unity/review/run.py`, `views.json` | The picture-review tier: queue every fixed view through the service, collect the pictures with the last run's for the reviewer agent. `views.json` is an example: write your own. | `python run.py [group]`, then `--collect` |
| `unity/csharp/` | The Unity-side C# (capture, lineup, streaming, import-changes, scene audits, colliders and LODs from a `.blend`, tests): see its README. | installed by `install.py` |

## Models and Blender (run in the background, CPU only)

| Path | What it does | Run |
|---|---|---|
| `blender/weld_and_clean.py` | Merge by distance (weld duplicate vertices), delete loose and zero-area geometry, faces outward, drop custom normals, optional triangle budget and smooth-by-angle; reports each mesh before and after. Fixes doubled edges and seam z-fighting. | `python weld_and_clean.py in out.blend [options]` |
| `blender/model_check.py` | Quality check for a bought, scanned or generated model: import, join, optional clean, stand on the ground at a given size, report, four-side render next to a 1.75 m figure. | `blender -b --factory-startup --python model_check.py -- model out_dir x y z` |
| `blender/base_origin.py`, `mesh_extent.py` | A static model's origin at its base; a `.blend`'s lowest and highest point as evaluated (`--all` for the project; its lines feed the lineup's `-lineupExtents`). | `python mesh_extent.py a.blend` |
| `blender/make_lods.py` | Adds `X_LOD1` (about half the faces) and `X_LOD2` (about 15%) beside every mesh, rigged ones included; `Editor/BlendLods.cs` makes the `LODGroup` on import. | `python make_lods.py a.blend [--redo]` |
| `blender/write_colliders.py`, `mesh_collider_report.py` | Writes `COL_<Box\|Sphere\|Capsule\|Mesh\|Convex>_<name>[_HIT\|_HURT][_TRIG]` objects into model `.blend` files from a shapes JSON; triage of every non-convex mesh collider. | `python write_colliders.py --models dir --shapes shapes.json` |
| `blender/edit_blends.py`, `make_blends.py`, `check_blends.py` | Make each model's `.blend` the source (imported by Unity directly, PBR maps wired; can write the FBX Unity would get); turn an animated FBX into a `.blend`; check a `.blend` against the FBX it replaced (size, bones, clips). | `python edit_blends.py --models dir --all` |
| `blender/check_inside_out.py` | Pieces of a model whose faces look inward, by the volume they enclose; `--fix` turns them. | `python check_inside_out.py [name] [--folder dir]` |
| `blender/mend_skin_tears.py` | Skin that tears as a rigged model moves, found in every clip and mended by smoothing the weights only there. | `blender -b <model>.blend --python mend_skin_tears.py -- [--check]` |
| `blender/wire_textures_plan.py`, `wire_textures_blender.py` | Plan, then apply: wire each `.blend` material to the texture or colour its Unity material uses. | `python wire_textures_plan.py plan.json --project dir` |
| `blender/model_still.py`, `fbx_contents.py`, `clip_kit.py` | A still of a model with every map wired (Cycles on the CPU); what an FBX holds (axes, units, bones, clips); a helper module for scripts that make an action from another. | `python model_still.py m.blend out.png` |
| `blender/install_unity_hook.py`, `unity_hook/kit_unity_fbx.py` | A Blender startup script so Unity's `.blend` import makes every action its own clip. | `python install_unity_hook.py [--check\|--remove]` |
| `blender/inspect/*.py` | One-purpose looks: `views`, `dims`, `bones`, `loose`, `normals`, `belowview`, `cut_half`, `decimate`, `split_view`, `clipview`. | `blender -b --factory-startup --python views.py -- out.png model` |

## Audits, indexes, search (no Unity needed)

| Path | What it does | Run |
|---|---|---|
| `audit/dupes.py`, `near_dupes.py` | Duplicate code blocks (hashed windows of meaningful lines); near-duplicate methods (MinHash). A signal of a missing shared helper, not a delete list. | `python dupes.py [--root dir]` |
| `audit/find_strings.py` | Every string literal in the runtime C# by kind (key, dev, path, shader, object, ident, player): finds player-visible text not yet in the translation file (`KIT_LOC_API`, `KIT_DEV_ONLY`). | `python find_strings.py [--csv out.csv]` |
| `index/code_index.py`, `asset_index.py` | Index of every class and member by folder; of every model, texture, material, sound and prefab with sizes and what uses it. | `python asset_index.py [--check]` |
| `index/generate-onboarding.py`, `derelict_scan.py`, `playmode_index.py` | Onboarding map from each script's `// Purpose:` line; types nothing seems to use; the PlayMode test tiers. | `python generate-onboarding.py [--check]` |
| `search/asset_search.py` | Find an asset's files, code, tests, tools and docs without an agent. | `python asset_search.py <name>` |

## Process, hooks and small tools

| Path | What it does | Run |
|---|---|---|
| `process/worktrees.py` | Lists agent worktrees (merged into `--main` or not, uncommitted, free disk); `--clean` removes merged ones; exits 1 past the limit. | `python worktrees.py [--clean --keep id]` |
| `hooks/agent_exit_checklist.py` | SubagentStop hook: holds a builder back once with `docs/process/checklists/agent-wrap-up.md` (every item a yes/no question; the old agent exit checklist) and leaves a marker for the cleanup list. | `hooks.SubagentStop` in `.claude/settings.json` |
| `hooks/checklists.py` | Hooks that show the matching checklist at its moment: `session` (the coordinator's index, session-start, week-start on `KIT_WORK_DAY`), `spawn`, `agent-start` (the three docs to read and the rules for every agent), `bash` (commit, merge, shots), `prompt` (a report), `cleanup`. Only adds context; every failure swallowed, exit 0. | `hooks.SessionStart`, `PreToolUse` (Agent, Bash), `SubagentStart`, `UserPromptSubmit`, `PostToolUse` (sample: `references/samples/claude/settings.hooks.json`) |
| `hooks/chime_when_idle.py` | Stop hook: a chime only when nothing is running; `--now` before a question. Needs `ffplay` and your own sound file. | `Stop` and `PreToolUse` hooks |
| `hooks/pre_commit_gate.sh` | Git pre-commit: refuses a commit of a rebuilt generated file (a scene, a baked asset) that no review has looked at since, or whose review still has a WRONG row (`KIT_GATED_FILE`, `KIT_REVIEW_DIR`, `KIT_LANDMARK_CHECK`). | `sh tools/hooks/pre_commit_gate.sh` from `.git/hooks/pre-commit` |
| `progress/burndown.py` | Burn-down of `todo.md` / `todo-later.md` / `todo-done.md` from git history, playtest notes per week with a moving average (`KIT_BURNDOWN_WINDOW`), ETA counting only `KIT_WORK_DAY`; boxes per note from `playtest-issues.md` as it stood when the section was written; embeds the charts in the README. Needs matplotlib (`--print` does not). Run at week start and wrap-up. | `python burndown.py [--print]` |
| `process/move_done.py` | Week wrap-up: moves todo.md's finished work word for word into the week's own `docs/archive/todo-done-YYYYMMDD.md` and remakes `todo-done.md`, the list of them; stamps every open box left in a part-done section with its id ("- [ ] 12b-3: ...") so the ids hold. Dry run by default. `KIT_TODO_FILE`, `KIT_TODO_DONE_FILE`, `KIT_ARCHIVE_DIR`. | `python move_done.py [--apply] [--week YYYYMMDD]` |
| `process/offline_shots.py` | The pictures owed by what was built with the editor closed: adds the offline-shots workflow's result to `docs/plans/offline-shots/`, counts open and ticked. | `python offline_shots.py add result.json`, `status` |
| `process/drive_upload.py` | Resumable upload of one file to Google Drive with gcloud's application-default sign-in; never prints the token. | `python drive_upload.py <path> <quota-project>` |
| `art/blockout.py`, `blockout_sample.py` | A floor plan's buildings, roads and slope as plain coloured blocks from any camera, for a picture model to paint over (`references/landmark-redesign.md`). Needs numpy, matplotlib and Pillow. | `python blockout_sample.py outdir` |
| `textures/fetch_ambientcg.py` | Downloads CC0 material sets from ambientCG and prints a texture-ledger line each (source, size, SHA-256, date). Run with `python -I`. | `python -I fetch_ambientcg.py outdir AssetId` |
| `audio/lead_silence.py` | Lists the clips with the most silence before they start (a sound that plays late). Needs numpy and ffmpeg. | `python lead_silence.py folder [n]` |

## Not part of the kit

Anything tied to one game's content or one art pipeline's account (generation services and their keys, store-page tools, a game's own
console, bridge or rig) is left out, and so is any sound or texture of unconfirmed licence. An AI-player bridge is built only when the
user asks (`references/unity-editor-workflow.md` section 8). The C# was read, not compiled; the Python and shell were syntax-checked.
