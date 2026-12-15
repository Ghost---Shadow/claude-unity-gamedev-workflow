# Changelog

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
