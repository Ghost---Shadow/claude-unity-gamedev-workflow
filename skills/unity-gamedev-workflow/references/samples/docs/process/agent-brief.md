*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# The agent brief

*For an agent building one package of the todo. Read all of it before touching anything.*

## How it works

- **One agent at a time on the main repo, or one per worktree** (see `docs/process/worktrees.md`). You build one package; the coordinator (the main session) checks it, runs the tests again, and commits it.
- **Iterate before you report.** Run the tests, take screenshots, look at them, fix and run again, as many rounds as it takes, until each box works and its tests pass (or it truly can't be done here). Don't report after one attempt: a first try that "should work" is the usual source of send-backs.
- **Don't commit or push** unless your brief says so. Leave your work in the working tree. When you're done, report: each box, what you did, the files changed, the tests you ran and their results, and anything left undone and why.
- **Stay in your package.** Change only the files your package says it **owns**. If a box needs something in another package's files, write the request as a box in that package in the todo and move on. A one-line touch outside your files is fine where your box says so. Why: two agents editing one file is how merges break.
- **Decide boxes:** build the default unless it can't work; then pick the least disruptive option consistent with what's built, and say why in your report.

## Never

- **Never edit a `.cs` file while a batch Unity run of yours is going.** A recompile mid-run can drop the save redirect and overwrite the user's real save.
- **Never touch the user's editor.** If Unity says the project is open in another instance (`Temp/UnityLockfile`), stop and report it. Don't kill any Unity you didn't start.
- **Never commit, and never stage** generated or personal files: the project's generated-solution files, editor scratch scenes, and the user's own notes file (list them here for your project).
- **Never print an API key.** Keys live in environment variables or a git-ignored file; refer to them by name only.

## Unity

- The editor and the project come from your config: `UNITY_EXE` and `UNITY_PROJECT` (see `tools/kitconfig.py`). Don't hardcode a path.
- **Always run Unity through `tools/unity/run.sh <seconds> <args>`**, in the background (`run_in_background`), and wait for it to finish. It stops a wedged run without touching anything else.
- **Memory is tight.** `run.sh` waits for `KIT_MIN_FREE_MB` free before starting Unity and gives up with `LOW MEMORY` (exit 75) after a few minutes: then stop and report it; don't retry in a loop. Only ever one Unity of yours at a time, and never start Unity from anything but `run.sh`. Heavy work goes through `tools/heavy.sh`, one at a time.
- **Tests: `bash tools/unity/test.sh <tag> "PlayClassA;PlayClassB" "EditClassA;EditClassB"`.** It compiles, runs the EditMode classes you name, then the PlayMode classes you name, and checks the real save's md5 before and after (`KIT_SAVE_PATH`). If it prints `SAVE CHANGED`, stop and report.
  - **Only the relevant tests:** the classes your change touches, a handful of PlayMode classes at most in one go. Never the whole suite; the coordinator runs everything.
  - New PlayMode tests go in the smallest scene that works (see `docs/process/test-scene-moves.md`), not the whole-world scene.
  - Every PlayMode test class needs a class-level `[Timeout(...)]`, and EditMode a shorter one. Why: a hung test otherwise holds the whole run.
  - Tests switch off the project's ambient systems in SetUp and reset shared statics in TearDown, so one test's state never leaks into the next.
  - Batch frames are tiny: bound waits by time, not by frames.
  - The coordinator's test copy and its scripts are the coordinator's: don't run them.
- **Rebuilds** (`bash tools/unity/run.sh 1800 -batchmode -quit -projectPath <project> -executeMethod <method> -logFile <log>`): the project's scene, prefab and test-scene builders (list them in `docs/generated/cli-cheatsheet.md`). You may rebuild to test, but **don't keep** what the rebuild writes to scenes and generated assets; say in your report that a rebuild is needed, and the coordinator does it once. Why: rebuilds touch big files and collide when several agents commit them.
- **Screenshots:** ask the Unity service (`python tools/unity/request.py shot ...`, see `docs/process/unity-service.md`) or use the project's batch capture tool. Read each picture on its own at full size, never a contact sheet. Tests only check that something's there; a screenshot checks that it looks right.

## Code

- Match the code around you: its comments, names and idiom. Comments say why, in plain sentences.
- Python patch scripts with backslashes in them (C# `\n` strings) go in a `.py` file, never a bash heredoc.
- **Only reusable scripts are committed.** A script that will be run again (it takes arguments, has no machine paths and isn't tied to one change) goes in `tools/` beside the tool it serves. One-off patches, probes and shell runs stay in `$TEMP` or a scratchpad and are never committed, in any language. Pictures and logs stay in `$TEMP`.
- Keep a file's line endings when you rewrite it (the todo is LF).
- **When a box is built and tested**, tick it in the todo and write a line for it in the done file: what was done, where it lives, and its test.

## The words (anything a player reads)

- Writing rules: ask the user for their banned words and house style once; list them only in repo docs and the test that scans string literals, never in shipped files.
- Tone, house style, length limits: `docs/art-and-taste.md`.

## Generated assets

- Generated models and textures: every outside asset gets a ledger row (`docs/ledgers/`), and only output you may ship goes in.
- Order for a model: export, import settings, prefab build, place in the scene, then a screenshot in the game.
- No cameras or lights inside a model.
