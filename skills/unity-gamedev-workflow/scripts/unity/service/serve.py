#!/usr/bin/env python3
"""The Unity service's runner: takes the queued requests oldest first, does each through the user's open editor (the Pipeline
bridge), writes tools/unity/service/done/<id>/ (result.json, pictures, log.txt) and moves on, until the queue is empty.

    python tools/unity/service/serve.py              serve the queue once; exit 0 when it's empty (or only waiting requests are left)
    python tools/unity/service/serve.py --branch     print the branches the waiting requests need (for the coordinator)
    python tools/unity/service/serve.py describe <id> "what the picture shows"     writes `description` into the result
    python tools/unity/service/serve.py show <id>    the result.json

Exit codes: 0 done; 2 the editor's bridge doesn't answer (open the editor: requests wait, there is no batch fallback);
3 no Unity project found (set UNITY_PROJECT);
4 the editor is in play mode (somebody is playing or taking play shots: the requests wait).
A run holds the machine-wide heavy lock (tools/heavy.sh, where it is installed) from start to end, so no commit or build meets a
switched checkout; past KIT_SERVE_RUN_S it starts no new branch and leaves the rest for the next run.
Never batch Unity, never a whole suite: one camera render per shot, one test class at a time (docs/process/unity-service.md).
The editor is the main checkout's project, so what it runs is the main checkout's code. A request for another branch (an agent's
worktree branch) is served by checking that branch's commit out in the main checkout, detached, letting the editor refresh and
compile, serving every request for it, then checking the original branch out again. Only with a clean tree (paths listed in
KIT_ALLOWED_DIRTY aside, and uncommitted files the switch would not touch): nothing is stashed or discarded; otherwise the request waits.

The C# it calls is generic and lives in tools/unity/csharp (KitTools.KitCapture.Capture, KitTools.KitLineup.Shoot/Describe,
installed under <project>/Assets/Scripts/Editor): see csharp/README.md. Test runs go through editor_tests.py, which must offer
`PROJECT`, `port()`, `cli(*args, timeout=)` and `results(text)`.

Settings (kitconfig: environment variable, then kit.config.json, then the default):
  UNITY_PROJECT          Unity project folder. Default: found under the repo root (ProjectSettings/ProjectVersion.txt).
  KIT_UNITY_CLI          the `unity` bridge CLI. Default: `unity` on PATH.
  KIT_BRIDGE_PORT        the editor's bridge port. Default: the `port` field of <project>/Library/Pipeline/.unity-pipeline-port
                         (the token in that file is never read).
  KIT_MAIN_SCENE         the scene shots are taken of, e.g. Assets/Scenes/Main.unity. No default: a shot without it fails.
  KIT_SERVICE_DIR        queue/done folder. Default: <main checkout>/tools/unity/service (request.py).
  KIT_SHOT_SIZE          WxH of a shot a request doesn't size itself. Default 1600x900.
  KIT_SHOT_RENDERS       renders per picture, so temporal effects converge (more = slower). Default 32.
  KIT_STREAM_REACH_M     metres round the camera within which streamed scenes are opened for a shot (0 = none). Default 250.
  KIT_EYE_HEIGHT_M       a free camera below the ground is lifted to the ground plus this. Default 1.7.
  KIT_ALLOWED_DIRTY      comma list of repo-relative path prefixes allowed to be dirty when a branch is checked out. Default empty.
  KIT_READY_LIMIT_S      how long to wait for the editor to finish compiling after a refresh or checkout. Default 900.
  KIT_WARM_WAIT_S        the first shot of a run is taken, this many seconds waited, then taken again (the editor's first renders
                         can miss what streams in); 0 turns the warm-up off. Default 20.
  KIT_BRIDGE_TIMEOUT_S   one bridge call (a shot, a lineup). Default 300.
  KIT_TEST_TIMEOUT_S     one test class. Default 600.
  KIT_SERVE_RUN_S        a run starts no new branch past this. Default 1500 (heavy.sh stops a holder at KIT_HEAVY_MAX_S, 2700).
  KIT_BASH               the bash heavy.sh is run with. Default: Git's own on Windows (a bare "bash" there is WSL's), else `bash`.
  KIT_AGENT_STAMP_KEY    the SessionState key every eval stamps with the UTC ticks of the agent's last call, so game code can tell an
                         agent's play-mode session from the user's (it then plays on a copy of the saves, never on the user's own:
                         see references/unity-editor-workflow.md, "An agent's play mode runs on a copy of the saves"). Default Kit.AgentEvalAt.
Named constants below (STATUS_TIMEOUT_S, PING_TIMEOUT_S, POLL_S, SETTLED_ROUNDS, TICK_MS, OPEN_SCENE_TIMEOUT_S, RELEASE_TIMEOUT_S,
SLACK_S, FALLBACK_PORT) are the fixed limits of the bridge dialogue.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

# kitconfig.py (tools/kitconfig.py) is found by walking up from here.
_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d): _d = os.path.dirname(_d)
sys.path.insert(0, _d); import kitconfig  # noqa: E402,E702

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import request as rq  # noqa: E402  (tools/unity/request.py)
import editor_tests as et  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))  # the repo root, when this file is tools/unity/service/serve.py
UNITY = kitconfig.get("KIT_UNITY_CLI", "unity")
PROJECT = kitconfig.find_unity_project(ROOT)
MAIN_SCENE = (kitconfig.get("KIT_MAIN_SCENE") or "").replace("\\", "/").strip()
if MAIN_SCENE and not MAIN_SCENE.startswith("Assets/"):
    MAIN_SCENE = "Assets/" + MAIN_SCENE
SHOT_SIZE = kitconfig.get("KIT_SHOT_SIZE", "1600x900")
SHOT_RENDERS = kitconfig.get_int("KIT_SHOT_RENDERS", 32)
STREAM_REACH_M = kitconfig.get_float("KIT_STREAM_REACH_M", 250)
EYE_HEIGHT_M = kitconfig.get_float("KIT_EYE_HEIGHT_M", 1.7)
ALLOWED_DIRTY = tuple(p.strip().replace("\\", "/") for p in kitconfig.get("KIT_ALLOWED_DIRTY", "").split(",") if p.strip())
READY_LIMIT_S = kitconfig.get_int("KIT_READY_LIMIT_S", 900)
SERVE_RUN_S = kitconfig.get_int("KIT_SERVE_RUN_S", 1500)
WARM_WAIT_S = kitconfig.get_int("KIT_WARM_WAIT_S", 20)
STAMP_KEY = kitconfig.get("KIT_AGENT_STAMP_KEY", "Kit.AgentEvalAt")
BRIDGE_TIMEOUT_S = kitconfig.get_int("KIT_BRIDGE_TIMEOUT_S", 300)
TEST_TIMEOUT_S = kitconfig.get_int("KIT_TEST_TIMEOUT_S", 600)

STATUS_TIMEOUT_S = 30        # `unity status`
PING_TIMEOUT_S = 60          # a small question to the bridge (is it there, what scene is open)
POLL_S = 5                   # between looks at the editor while it compiles
SETTLED_ROUNDS = 3           # consecutive "ready, not compiling" looks that count as settled
TICK_MS = 100                # an unfocused editor is kept ticking at this interval so it notices changed scripts
OPEN_SCENE_TIMEOUT_S = 600   # opening the main scene
RELEASE_TIMEOUT_S = 120      # putting up the empty scene
SLACK_S = 60                 # the subprocess may outlive the bridge's own timeout by this
FALLBACK_PORT = "7800"       # the descriptor exists but has no port field

FREE = re.compile(r"^\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*$")


def same_path(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def bridge_port():
    """KIT_BRIDGE_PORT, else the port in the project's descriptor file, else None (no descriptor: the editor isn't open)."""
    explicit = kitconfig.get("KIT_BRIDGE_PORT")
    if explicit:
        return str(explicit)
    try:
        with open(os.path.join(PROJECT, "Library", "Pipeline", ".unity-pipeline-port"), encoding="utf-8") as f:
            return str(json.load(f).get("port", FALLBACK_PORT))
    except (OSError, ValueError, TypeError):
        return None


def editor():
    """(port, project) of the ready editor on the main checkout, or None."""
    if kitconfig.get("KIT_BRIDGE_PORT"):
        found = from_descriptor()
        if found:
            return found
    try:
        r = subprocess.run([UNITY, "status"], capture_output=True, text=True, timeout=STATUS_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    rows = [l.split("\t") for l in r.stdout.splitlines()[1:] if l.strip()]
    rows = [x for x in rows if len(x) > 2 and x[1] == "ready"]
    # The configured project's editor first, then the main checkout's before an agent worktree's (.claude/worktrees/...).
    rows.sort(key=lambda x: (bool(PROJECT) and not same_path(x[2], PROJECT), ".claude" in x[2]))
    if rows:
        return (rows[0][0], rows[0][2])
    return from_descriptor()


def from_descriptor():
    """`unity status` drops an editor whose heartbeat is stale (an unfocused editor, or one started without the Hub) though
    its bridge answers: read the project's descriptor and ask it something small."""
    if not PROJECT:
        return None
    port = bridge_port()
    if not port:
        return None
    try:
        r = subprocess.run([UNITY, "command", "--port", port, "--project-path", PROJECT, "--format", "json", "script", "eval",
                            "--caller", "plugin", "--skill", "unity-cli", 'return "ok";'],
                           capture_output=True, text=True, timeout=PING_TIMEOUT_S)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return (port, PROJECT) if '"ok"' in r.stdout else None


class Bridge:
    def __init__(self, port, project):
        self.port, self.project = port, project

    def run(self, *args, timeout=None):
        timeout = timeout or BRIDGE_TIMEOUT_S
        cmd = [UNITY, "command", "--port", self.port, "--project-path", self.project, "--format", "json", "--timeout", str(timeout), *args]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + SLACK_S)
        return (r.stdout + r.stderr).strip()

    # Every eval stamps when an agent last drove the editor, so game code can tell an agent's play-mode session from the user's
    # (to play on a copy of the saves): UnityEditor.SessionState.GetString(STAMP_KEY). A snippet that starts with `using` is left as is.
    AGENT_STAMP = f'UnityEditor.SessionState.SetString("{STAMP_KEY}", System.DateTime.UtcNow.Ticks.ToString());\n'

    def eval(self, code, timeout=None):
        if not code.lstrip().startswith("using"):
            code = self.AGENT_STAMP + code
        return self.run("script", "eval", "--caller", "plugin", "--skill", "unity-cli", code, timeout=timeout)


def csharp_path(p):
    return p.replace("\\", "/").replace('"', '""')


def csharp_str(s):
    """For the inside of a C# verbatim string @"...": quotes doubled."""
    return str(s).replace('"', '""')


def num(v):
    return f"{float(v):.4f}"


# One call into the generic capture helper (csharp/Editor/KitCapture.cs): a temporary camera in the open scene, `renders`
# renders so temporal effects converge, nothing saved. `view` is a free camera "x,y,z,yaw,pitch" (written as shot.png) or a name
# (a substring) from KitCapture.Views (one <name>.png each). `time` is noon|golden|night (the sun rotated, then put back), or empty.
# Streamed scenes within `reach` metres are opened beside the open scene for the picture and closed after (0 = none).
# PROJECT HOOK: named views, sun presets, exposure snapping and camera set-up live in KitCapture.cs, not here.
SHOT = r'''
return KitTools.KitCapture.Capture(@"{out}", {w}, {h}, {renders}, @"{view}", @"{time}", {reach}f, {eye}f);
'''

STATE = r'''
var s = UnityEngine.SceneManagement.SceneManager.GetActiveScene();
return s.path + "|" + UnityEditor.EditorApplication.isPlaying + "|" + UnityEditor.EditorApplication.isCompiling + "|" + s.isDirty;
'''

OPEN_MAIN = r'''
UnityEditor.SceneManagement.EditorSceneManager.OpenScene("{scene}", UnityEditor.SceneManagement.OpenSceneMode.Single);
return UnityEngine.SceneManagement.SceneManager.GetActiveScene().path;
'''

LINEUP = r'''
var paths = new System.Collections.Generic.List<string>(@"{paths}".Split('|'));
var heights = KitTools.KitLineup.Shoot(paths, @"{file}", {w}, {h});
return "wrote {file}; heights: " + KitTools.KitLineup.Describe(heights);
'''


def unquote(text):
    """`script eval` returns its value as JSON text."""
    try:
        v = json.loads(text)
        return v if isinstance(v, str) else json.dumps(v)
    except ValueError:
        return text


def scene_state(b):
    path, playing, compiling, dirty = (unquote(b.eval(STATE, timeout=PING_TIMEOUT_S)).split("|") + ["", "", "", ""])[:4]
    return path, playing == "True", compiling == "True", dirty == "True"


def ensure_main(b, log):
    """The shots are of the main scene. A lineup leaves a throwaway scene behind: reopen the main scene for the next shot,
    never over unsaved work."""
    if not MAIN_SCENE:
        return "KIT_MAIN_SCENE is not set: name the scene shots are taken of (e.g. Assets/Scenes/Main.unity) in kit.config.json"
    path, playing, compiling, dirty = scene_state(b)
    if playing:
        return "the editor is in Play mode: the master or the user has it; the request waits"
    if compiling:
        return "the editor is compiling; the request waits"
    if path == MAIN_SCENE:
        return None
    if path and dirty:
        return f"the open scene {path} has unsaved changes (the user's?): the request waits"
    log.append(f"opening {MAIN_SCENE} (was '{path or 'untitled'}')")
    log.append(unquote(b.eval(OPEN_MAIN.replace("{scene}", csharp_str(MAIN_SCENE)), timeout=OPEN_SCENE_TIMEOUT_S)))
    return None


def current_branch(project):
    r = subprocess.run(["git", "-C", project, "branch", "--show-current"], capture_output=True, text=True)
    return r.stdout.strip()


def repo_root(project):
    r = subprocess.run(["git", "-C", project, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    top = r.stdout.strip()
    return os.path.abspath(top) if r.returncode == 0 and top else os.path.dirname(os.path.abspath(project))


def checkout_clean(repo, target=None):
    """The dirty paths (git status --porcelain, untracked included) that block checking `target` out. KIT_ALLOWED_DIRTY paths and
    solution files (.sln/.slnx, which the editor rewrites) never count; with a target, only files the switch would touch do
    (git carries an untouched file across a checkout as it is, and back)."""
    r = subprocess.run(["git", "-C", repo, "status", "--porcelain"], capture_output=True, text=True)
    dirty = [l[3:].strip().strip('"') for l in r.stdout.splitlines() if l.strip()]
    dirty = [d for d in dirty if not d.startswith(ALLOWED_DIRTY) and not d.endswith((".sln", ".slnx"))]
    if target and dirty:
        touched = subprocess.run(["git", "-C", repo, "diff", "--name-only", "HEAD", target], capture_output=True, text=True)
        if touched.returncode == 0:
            changed = set(touched.stdout.split())
            dirty = [d for d in dirty if d in changed]
    return dirty


def wait_ready(b, log, limit=None):
    """After a checkout: refresh, then wait till the editor isn't compiling or importing."""
    limit = limit or READY_LIMIT_S
    b.eval('UnityEditor.AssetDatabase.Refresh(); return "refreshed";', timeout=limit)
    end = time.time() + limit
    settled = 0
    while time.time() < end:
        time.sleep(POLL_S)
        # The bridge drops across a domain reload and answers with an error object meanwhile: wait for the editor to be listed
        # ready, a real answer (a scene path), not compiling, SETTLED_ROUNDS times running.
        try:
            if editor() is None:
                settled = 0
                continue
            raw = unquote(b.eval(STATE, timeout=PING_TIMEOUT_S))
            if raw.startswith("{") or "|" not in raw:
                settled = 0
                continue
            path, playing, compiling, dirty = (raw.split("|") + ["", "", "", ""])[:4]
        except Exception:
            settled = 0
            continue
        settled = settled + 1 if compiling != "True" else 0
        if settled >= SETTLED_ROUNDS:
            log.append(f"editor ready after the checkout ({int(limit - (end - time.time()))} s)")
            return True
    return False


RELEASE_SCENE = r'''
UnityEditor.SceneManagement.EditorSceneManager.NewScene(UnityEditor.SceneManagement.NewSceneSetup.EmptyScene, UnityEditor.SceneManagement.NewSceneMode.Single);
return "released";
'''


def release_scene(b, log):
    """Puts an empty scene up before git changes the files under the editor: with the main scene open, a checkout that changes
    its file raises Unity's modal "modified externally, reload?" dialog, which blocks the editor and the bridge. Shots reopen the
    main scene themselves (ensure_main). Never over unsaved work: returns an error then."""
    path, playing, compiling, dirty = scene_state(b)
    if playing:
        return "the editor is in Play mode: the branch request waits"
    if path and dirty:
        return f"the open scene {path} has unsaved changes (the user's?): the branch request waits"
    if path:
        log.append(unquote(b.eval(RELEASE_SCENE, timeout=RELEASE_TIMEOUT_S)))
    return None


def switch(repo, target, log):
    """Checks `target` out in the main checkout, detached when it's another worktree's branch. Returns an error or None."""
    left = checkout_clean(repo, target)
    if left:
        return f"the main checkout has uncommitted changes ({', '.join(left[:3])}...): the branch request waits"
    r = subprocess.run(["git", "-C", repo, "checkout", "--detach", target], capture_output=True, text=True)
    if r.returncode:
        return f"git checkout {target} failed: {r.stderr.strip()[:200]}"
    log.append(f"checked out {target} (detached) in {repo}")
    return None


WARM = [False]  # a shot has been taken in this run (the editor's first renders are warmed up)


def do_shot(b, req, out, log):
    err = ensure_main(b, log)
    if err:
        return None, err
    w, h = (int(x) for x in str(req.get("size") or SHOT_SIZE).lower().split("x"))
    view = req["view"].strip()
    reach = req.get("reach")
    reach = STREAM_REACH_M if reach is None else reach
    code = (SHOT.replace("{out}", csharp_path(out)).replace("{w}", str(w)).replace("{h}", str(h))
            .replace("{renders}", str(int(req.get("renders") or SHOT_RENDERS))).replace("{view}", csharp_str(view))
            .replace("{time}", csharp_str(req.get("time", ""))).replace("{reach}", num(reach))
            .replace("{eye}", num(EYE_HEIGHT_M)))
    if not WARM[0] and WARM_WAIT_S > 0:
        # The first shot after the editor opens can miss what streams in on the first renders: take it once, wait, and take it
        # again over it.
        b.eval(code)
        time.sleep(WARM_WAIT_S)
    WARM[0] = True
    log.append(unquote(b.eval(code)))
    pics = sorted(os.path.join(out, f) for f in os.listdir(out) if f.endswith(".png"))
    if not pics:
        what = "is the camera x,y,z,yaw,pitch?" if FREE.match(view) else "is the view's name right? see KitCapture.Views"
        return None, f"no picture was written ({what})"
    return {"pictures": [os.path.basename(p) for p in pics], "summary": f"{len(pics)} picture(s) of {view}"}, None


def do_lineup(b, req, out, log):
    path, playing, compiling, dirty = scene_state(b)
    if playing or compiling:
        return None, "the editor is in Play mode or compiling; the request waits"
    if path and dirty:
        return None, f"the open scene {path} has unsaved changes; a lineup replaces the open scene: the request waits"
    w, h = (int(x) for x in str(req.get("size") or SHOT_SIZE).lower().split("x"))
    file = os.path.join(out, "lineup.png")
    code = (LINEUP.replace("{paths}", csharp_str("|".join(req["paths"]))).replace("{file}", csharp_path(file))
            .replace("{w}", str(w)).replace("{h}", str(h)))
    log.append(unquote(b.eval(code)))
    if not os.path.exists(file):
        return None, "no picture was written (are the paths right? they're Assets/... prefabs)"
    return {"pictures": ["lineup.png"], "summary": "lineup of " + ", ".join(req["paths"])}, None


def parse_results(text):
    """The bridge prints one JSON object per test (a line each), not one document: try both."""
    rows = et.results(text) or []
    if not rows:
        for line in text.splitlines():
            rows += et.results(line.strip()) or []
    return rows


def do_tests(b, req, out, log):
    et.PROJECT, et.port = b.project, (lambda: b.port)
    lines, passed, failed, bad = [], 0, 0, False
    for name in req["classes"]:
        text = et.cli("test", "run", "--filter", name, "--timeout", str(TEST_TIMEOUT_S))
        rows = parse_results(text)
        if not rows:
            lines.append(f"{name}: no tests ran: {text.strip()[:300]}")
            bad = True
            continue
        p = sum(1 for r in rows if r["status"] == "Passed")
        f = [r for r in rows if r["status"] not in ("Passed", "Skipped", "Ignored", "Inconclusive")]
        passed, failed = passed + p, failed + len(f)
        lines.append(f"{name}: {p} passed, {len(f)} failed of {len(rows)}")
        lines += [f"  FAIL {r['fullName']}: {(r.get('message') or '').strip()[:400]}" for r in f]
    log += lines
    summary = f"{passed} passed, {failed} failed" + ("; a class matched no test" if bad else "")
    return {"pictures": [], "summary": summary, "tests_ok": not failed and not bad}, None


KINDS = {"shot": do_shot, "lineup": do_lineup, "tests": do_tests}


def write_result(done, rid, req, ok, summary, extra, log):
    out = os.path.join(done, rid)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "log.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
    result = {"id": rid, "ok": ok, "summary": summary, "request": req, "finished": time.strftime("%Y-%m-%d %H:%M:%S"),
              "description": "", **extra}
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)


def serve():
    if not PROJECT:
        print("No Unity project found: set UNITY_PROJECT (or run from a repo with ProjectSettings/ProjectVersion.txt).")
        return 3
    queue, done = rq.dirs()
    if not os.path.isdir(queue):
        print("The queue is empty.")
        return 0
    ed = editor()
    waiting = sorted(f for f in os.listdir(queue) if f.endswith(".json"))
    if not waiting:
        print("The queue is empty.")
        return 0
    if ed is None:
        print(f"The editor's bridge doesn't answer: OPEN THE UNITY EDITOR on the main checkout (and let it finish compiling). "
              f"{len(waiting)} request(s) wait in the queue; there is no batch fallback.")
        return 2
    b = Bridge(*ed)
    playing = b.eval("return UnityEditor.EditorApplication.isPlaying.ToString();")
    if "True" in str(playing):
        print("the editor is in play mode: nothing served, the requests wait")
        return 4
    run_started = time.time()
    # An unfocused editor doesn't tick, so it never notices changed scripts: tests then run the old code ("no tests matched" for a
    # merged class). Keep it ticking (cheap), then ask for a refresh so merged code compiles before serving.
    b.run("editor", "set_auto_tick", "--enabled", "true", "--interval-ms", str(TICK_MS), timeout=PING_TIMEOUT_S)
    wait_ready(b, [])
    repo = repo_root(b.project)
    branch = current_branch(b.project)
    # A branch request records the branch it left (.git/serve-home) and goes back in a finally. A run killed from outside (its
    # `timeout`) still leaves the checkout detached: the next run goes home first (twice on 2026-12-10 the master committed onto
    # an agent's detached commit).
    git_dir = subprocess.run(["git", "-C", repo, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()
    home_file = os.path.join(git_dir or os.path.join(repo, ".git"), "serve-home")
    if os.path.exists(home_file):
        with open(home_file, encoding="utf-8") as f:
            home = f.read().strip()
        if not branch and home:
            release_scene(b, [])
            r = subprocess.run(["git", "-C", repo, "checkout", home], capture_output=True, text=True)
            print(f"back on {home} (a past run left the checkout detached)" if r.returncode == 0
                  else f"COULD NOT RETURN TO {home}: {r.stderr.strip()}")
            wait_ready(b, [])
            branch = current_branch(b.project)
        if branch:
            os.remove(home_file)
    held = {}
    # Requests for the checkout as it is first, then one branch at a time: each switch costs a refresh and a compile.
    reqs = []
    for name in waiting:
        # A request withdrawn after the queue was listed (its author or the master removed it) is skipped, not fatal.
        try:
            with open(os.path.join(queue, name), encoding="utf-8") as f:
                reqs.append((name, json.load(f)))
        except (FileNotFoundError, ValueError):
            continue
    groups = {}
    for name, req in reqs:
        want = req.get("branch") or ""
        # A branch already merged into the checkout is served as the checkout is: no switch, no compile.
        if want and subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", want, "HEAD"], capture_output=True).returncode == 0:
            want = ""
        groups.setdefault(want, []).append((name, req))
    order = [""] + sorted(k for k in groups if k)
    for key in order:
        if key not in groups:
            continue
        if key and time.time() - run_started > SERVE_RUN_S:
            print(f"{SERVE_RUN_S} s into this run: {key} is left for the next one")
            continue
        switched = False
        if key and key != branch:
            log0 = []
            if branch:
                with open(home_file, "w", encoding="utf-8") as f:
                    f.write(branch)
            err = release_scene(b, log0) or switch(repo, key, log0)
            if err is None and not wait_ready(b, log0):
                err = "the editor didn't finish compiling the branch"
            if err:
                for name, req in groups[key]:
                    held[req["id"]] = err
                    print(f"{req['id']}: {err}")
                if err.startswith("the editor didn't"):
                    release_scene(b, log0)
                    subprocess.run(["git", "-C", repo, "checkout", branch], capture_output=True, text=True)
                    wait_ready(b, log0)
                continue
            switched = True
            for line in log0:
                print(line)
        try:
            for name, req in groups[key]:
                serve_one(b, queue, done, name, req, held)
        finally:
            if switched:
                release_scene(b, [])
                back = subprocess.run(["git", "-C", repo, "checkout", branch], capture_output=True, text=True)
                if back.returncode == 0 and os.path.exists(home_file):
                    os.remove(home_file)
                print(f"back on {branch}" if back.returncode == 0 else f"COULD NOT RETURN TO {branch}: {back.stderr.strip()}")
                wait_ready(b, [])
    for rid, why in held.items():
        p = os.path.join(queue, rid + ".json")
        with open(p, encoding="utf-8") as f:
            req = json.load(f)
        req["waiting"] = why
        with open(p, "w", encoding="utf-8") as f:
            json.dump(req, f, indent=1)
    return 0


def serve_one(b, queue, done, name, req, held):
    path = os.path.join(queue, name)
    rid = req["id"]
    out = os.path.join(done, rid)
    os.makedirs(out, exist_ok=True)
    log = [f"{time.strftime('%H:%M:%S')} {req['kind']} {req.get('view') or req.get('classes') or req.get('paths')}"]
    started = time.time()
    try:
        extra, err = KINDS[req["kind"]](b, req, out, log)
    except Exception as e:  # a bridge that dropped mid-request
        extra, err = None, f"{type(e).__name__}: {e}"
    log.append(f"{time.time() - started:.1f} s")
    if err and "request waits" in err:
        held[rid] = err
        print(f"{rid}: {err}")
        shutil.rmtree(out, ignore_errors=True)
    elif err:
        write_result(done, rid, req, False, err, {"pictures": []}, log)
        os.remove(path)
        print(f"{rid}: FAILED: {err}")
    else:
        ok = extra.pop("tests_ok", True)
        write_result(done, rid, req, ok, extra["summary"], extra, log)
        os.remove(path)
        print(f"{rid}: {'ok' if ok else 'FAILED'}: {extra['summary']} -> {os.path.join(done, rid)}")
        for p in extra["pictures"]:
            print("  " + os.path.join(done, rid, p))


def main():
    a = sys.argv[1:]
    if a[:1] == ["describe"] and len(a) >= 3:
        _, done = rq.dirs()
        p = os.path.join(done, a[1], "result.json")
        with open(p, encoding="utf-8") as f:
            r = json.load(f)
        r["description"] = " ".join(a[2:])
        with open(p, "w", encoding="utf-8") as f:
            json.dump(r, f, indent=1)
        print(f"{a[1]}: described")
        return 0
    if a[:1] == ["show"] and len(a) == 2:
        return rq.status(a[1])
    if a[:1] == ["--branch"]:
        queue, _ = rq.dirs()
        for n in sorted(os.listdir(queue)) if os.path.isdir(queue) else []:
            if n.endswith(".json"):
                with open(os.path.join(queue, n), encoding="utf-8") as f:
                    r = json.load(f)
                if r.get("branch"):
                    print(f"{r['id']}\t{r['branch']}")
        return 0
    return serve()


def under_heavy_lock():
    """Runs this script again under heavy.sh and returns its exit code; None when it already is, needn't be, or there's no heavy.sh."""
    if os.environ.get("KIT_HEAVY_HELD") or (len(sys.argv) > 1 and sys.argv[1] in ("describe", "show", "--branch", "-h", "--help")):
        return None
    heavy = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "heavy.sh")
    if not os.path.isfile(heavy):
        return None
    bash = kitconfig.get("KIT_BASH") or next((p for p in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe")
                                              if os.path.exists(p)), "bash")
    fwd = lambda path: os.path.abspath(path).replace("\\", "/")  # bash reads backslashes as escapes
    env = dict(os.environ, KIT_HEAVY_MIN_FREE_MB=os.environ.get("KIT_HEAVY_MIN_FREE_MB", "0"))
    return subprocess.call([bash, fwd(heavy), fwd(sys.executable), fwd(__file__)] + sys.argv[1:], env=env)


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        print(__doc__)
        sys.exit(0)
    code = under_heavy_lock()
    sys.exit(main() if code is None else code)
