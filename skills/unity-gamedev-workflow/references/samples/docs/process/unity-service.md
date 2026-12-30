*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# The Unity service: who runs Unity, and how everyone else gets pictures and test runs

Why it exists: screenshots and test runs are expensive when every agent starts its own Unity, so agents were coding blind. One agent whose job is to serve Unity requests in sequence, through the user's already-open editor, fixes that. Requests are asynchronous: the service is busy and never answers synchronously. Facts and traps of the project's own: `docs/agents/unity-service/knowledge.md`.

`tools/unity/request.py` asks, `tools/unity/service/serve.py` answers through the open editor (the Pipeline bridge, `KIT_UNITY_CLI`, port `KIT_BRIDGE_PORT`), and `.claude/agents/unity-agent.md` is the cheap-model agent that runs it (sample: references/samples/claude/unity-agent.md). A free-camera shot takes seconds; a small EditMode class about as long.

## Who touches Unity

- **The Unity agent** (`unity-agent`) is the only agent that drives the user's open editor.
- **The coordinator** runs builds, scene rebuilds, whole test suites and branch switches.
- **Everyone else** (builder agents, other sessions) never starts Unity. They send requests and keep working.

Why: the machine runs one Unity at a time (memory), and a batch Unity can't open a project the editor has open. The open editor answers in seconds.

## Asking (builders and other sessions)

Run these from your worktree; each prints an id at once. **Never wait on it**: carry on, read the answer later.

```
python tools/unity/request.py shot <view|x,y,z,yaw,pitch> [--time noon|golden|night] [--branch b] [--note text]
python tools/unity/request.py lineup <Assets/...prefab or model paths...> [--branch b]
python tools/unity/request.py tests "ClassA;ClassB" [--branch b]
python tools/unity/request.py status <id>      # the result, or why it's waiting
python tools/unity/request.py list             # the queue and the last answers
```

- `shot`: a named view from your capture tool's view list (a substring), or a free camera: world x, y (metres), z, then yaw and pitch in degrees. `--time` rotates the scene's sun (approximate, free camera only). Say in `--note` what a right picture shows.
- `lineup`: prefabs side by side on a metre ruler, heights in the result.
- `tests`: EditMode classes, one at a time, never a whole suite. The editor runs **the main checkout's code**: your branch's code is in it only after the coordinator switches the checkout (`--branch`) or after the merge.
- The queue is the main checkout's, whichever worktree you ask from (`KIT_SERVICE_DIR`; `queue/` and `done/` are git-ignored).
- Read the answer: `request.py status <id>` gives `result.json` (`ok`, `summary`, `pictures`, the agent's one-line `description`); the pictures are in `<service dir>/done/<id>/`. Read each picture full size, one at a time. A visual fix isn't fixed until its picture has been looked at.

## Edit mode only

Shots are a camera rendered in the open scene in **edit mode**. The service never enters Play mode: it is quick, needs no play session, and gives the same picture every run. Something that exists only in play (a spawned character, a runtime-built prop, the day's clock) can't be photographed this way: the result says "needs Play: what" and nothing is taken. Put such a look in your report for the coordinator, or bake the runtime-built part into its scene so edit mode shows it.

## The runner

`python tools/unity/service/serve.py` takes the oldest request, does it through the bridge, writes `done/<id>/` (`result.json`, pictures, `log.txt`), moves on, and exits when the queue is empty (the agent loops it). Per request:
- it holds the request (with a reason shown by `status`) if the editor is in Play mode, compiling, or has an unsaved scene a lineup would replace;
- a request with `--branch` waits with "needs the coordinator to switch to <branch>" until the editor's checkout is on it; `serve.py --branch` lists them for the coordinator;
- a shot loads the main scene (`KIT_MAIN_SCENE`) if something else is open, renders a temporary camera (DontSave, gone after) at full size (`KIT_SHOT_SIZE`) and writes the PNG; a test class runs by filter, one at a time.

## The Unity agent's rules

- **The editor is the agent's while it runs.** It may load scenes and change the selection, never enter Play. When the user takes over the editor, requests wait.
- **Only the coordinator switches branches.** The swap: the agent reports the branch and the request ids waiting; the coordinator has the other sessions in the main checkout commit and pause, checks the tree is clean, checks out the branch, and tells the agent to go; afterwards it checks out `main` again. Nobody stashes or discards anyone's changes.
- **No batch fallback.** If the bridge doesn't answer (the editor closed or hung), requests wait in the queue and the agent says first thing in its report that the user must open the editor. It never starts batch Unity instead. Why: a batch Unity can't open a project the editor has open, and two editors on one project corrupt the Library.
- **RAM.** The editor grows over a long session. Each agent checks it at its exit and restarts it if it has swollen (`python tools/unity/editor_memory.py`, then `--restart` under `heavy.sh`: never one in play mode or with a scene unsaved). Nobody ends or restarts it by hand otherwise; report tight RAM instead.
- **One camera.** The shot's camera is temporary (`HideFlags.DontSave`) and destroyed before the call returns; nothing is saved (pin it with a test).
- **Never while the user is playing the built game.**
- The agent describes each picture in one line (what's in the middle of the frame, anything obviously wrong: pink, black, floating, missing). That is a first look, not a verdict: the builder reads the picture.

## What stays with the coordinator

Whole test suites and PlayMode runs (batch, `tools/unity/test.sh`, editor closed), the main scene's rebuilds and game builds, imports and bakes. Builders still can't run Unity (`docs/agents/builder-brief.md`): they send requests.

## Two traps

- **Detached checkout.** While the service serves an agent's branch, the main checkout is detached on it, and a coordinator commit or merge lands there. Git hooks that refuse on a detached HEAD (`.git/hooks/pre-commit`, `pre-merge-commit`, not versioned) will refuse. A branch already merged into the checkout is served without a switch.
- **The reload dialog.** Changing the open scene's file on disk under an editor that has it open (a branch switch, a merge, a batch rebuild) raises Unity's modal "modified externally, reload?" dialog. That dialog blocks the editor and the bridge (`script eval` answers with the dialog's text). The service puts an empty scene up before each switch (`release_scene`). The coordinator does the same before a merge that changes scenes while the editor is open, or closes the editor.
- **Going back.** `serve.py` writes the branch it leaves to `.git/serve-home` before a branch switch and returns in a `finally`. A run killed from outside (a `timeout` around it) can't run the `finally`, so the next run, finding the checkout detached with `serve-home` present, checks that branch out before serving. Still check `git rev-parse --abbrev-ref HEAD` before a coordinator commit after a service run, and delete an agent's stale branch requests from `queue/` once its branch is merged.
