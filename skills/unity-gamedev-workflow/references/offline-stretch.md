# The offline stretch: building with Unity closed

The editor is the bottleneck of a Unity project: one checkout, one editor, one heavy job at a time, so two builders is about the most that helps. With Unity **closed**, code (and background Blender work) can be built by as many agents as the machine carries, and the editor is opened now and then to pay what is owed. Use it when the open boxes are mostly code and the user has usage to spend. It costs a lot of tokens at once, so it starts on the user's word, not on your own.

It needs: `tools/unity/compile_check.py` (compiles without the editor), `tools/unity/offline_tests.py` (runs the engine-free EditMode tests; on an older Unity than 7, fewer), `tools/lint/` (rules on the code's text), and the three workflows in `.claude/workflows/` (installed by `install.py --samples`; Claude Code's Workflow tool runs them, and the user has to have turned multi-agent orchestration on). Unity must have compiled the project once: the compile options come from that compile. A worktree has no `Library`, so set `KIT_RSP_PROJECT` to the main checkout's Unity project (an absolute path) in `kit.config.json` or the environment.

## The files

| File | What it holds |
|---|---|
| `docs/plans/offline-stretch.md` | the plan: the rules for builders, **one entry a package**, the bug-hunt list, where it stands (sample in `samples/docs/plans/`) |
| `docs/plans/offline-owed.md` | everything the merged work still owes the editor, **in one place**: tests, rebakes, pictures, play checks |
| `docs/plans/offline-shots.md`, `offline-shots/` | the pictures owed, one entry each (`tools/process/offline_shots.py` writes them) |

A **package** is a set of todo boxes that one agent can build, named `<area>-<what>`, with the files it may touch, what to do, what "done" looks like offline and what will be owed. **No two packages of a wave share a file.** Group packages into waves; what waits for the user's word is listed apart, with the question and your default.

## A run

1. **Start:** main clean and pushed, Unity closed, `python tools/process/worktrees.py` passes (each worktree is a full checkout: raise `KIT_MAX_WORKTREES`, keep `KIT_MIN_FREE_GB` free).
2. **Build:** run `offline-build` with `{"names": [...]}`. Each package gets a builder in its own worktree, then **a second agent reviews it** (the top model, changes nothing, reports only faults it can show). A fix goes back up to **three tries**: the first two mid-tier, the third the top model at high effort.
3. **Merge one at a time:** the main session reads each diff first, merges one package, re-runs compile and offline tests on main, then the next. A package that changes the build tools goes in last of its wave.
4. **After each merge:** its "owed" lines go into `offline-owed.md` and its todo box; its pictures into the shot list (`offline-shots` workflow with its name and merge commit, then `python tools/process/offline_shots.py add <the result file>`). **No box is ticked while a picture or test of its is owed.**
5. **About once a day** the editor opens for a short session: the owed tests, one rebuild, the pictures, then it closes again. Take the "before" pictures of the world first: saved scenes stay as they were until the rebuild.
6. **Stopped part way** (a usage limit): commit each half-done branch as work in progress, and write in the plan which worktree and branch it is. Go on with `{"goOn": [{"name", "worktree", "branch", "commits", "half": true}]}`; the finisher reads the diff and keeps what's right. Don't start again.

## The bug hunt

`offline-hunt` with `{"areas": [1, 2, 3]}` needs no compiler and no disk, so it can run beside a wave. Each hunter reads one area of the plan's list with care; **a second agent tries to refute every find** from the code. What stands becomes boxes and then packages; a find marked "unsure" is read by the main session. Worth most where tests are thin and state is long-lived: saves and load order, fights and their endings, joining and co-op, money, settings. When the list is read through, stop hunting until the packages have caught up. A later round through the merged packages together finds what each alone didn't show.

## What it does not do

The engine-free tests are not the test suite: what they list as "needs the editor" is owed, not passed. Compiling is not playing: nothing visual, and nothing that needs physics, animation or a scene, is checked. The reports of a wave say what was built, so read the diffs before you believe them.
