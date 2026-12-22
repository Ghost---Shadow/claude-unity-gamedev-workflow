#!/usr/bin/env python3
"""Asks the Unity service for a picture or a test run. Async: it writes a request and prints its id at once; never wait on it.

    python tools/unity/request.py shot [--time noon|golden|night] [--branch b] [--note text] [--size WxH] [--reach m] [--renders n] -- <view|x,y,z,yaw,pitch>
    python tools/unity/request.py lineup <prefab-or-model paths...> [--branch b] [--note text] [--size WxH]
    python tools/unity/request.py tests <Class;Class> [--branch b] [--note text]
    python tools/unity/request.py status <id>      the result (or where the request is)
    python tools/unity/request.py list             the queue and what's done

A `shot` view is a name from the views file (KIT_VIEWS, else review/views.json; a substring that fits one name is enough), a name
from KitTools.KitCapture.Views (the C# side resolves what this file doesn't know), or a free camera: world x,y,z (y in metres
above sea level) and yaw,pitch in degrees (yaw 0 looks along +z, 90 along +x; pitch positive looks down). Put `--` before the view
when it starts with a minus sign (a coordinate west of the origin), or the parser takes it for an option.
The Unity agent (.claude/agents/unity-agent.md, tools/unity/service/serve.py) answers into <service dir>/done/<id>/.
See docs/process/unity-service.md.

Settings (kitconfig: environment variable, then kit.config.json, then the default):
  KIT_SERVICE_DIR   the queue/done folder. Default: <main checkout>/tools/unity/service; a worktree's request is written into the
                    main checkout's folder (a path under .claude/worktrees/ is mapped back), so every worktree reaches the one agent.
  KIT_SHOT_SIZE     WxH of a picture when --size isn't given. Default 1600x900.
  KIT_VIEWS         the named-views file: JSON {"name": "x,y,z,yaw,pitch"}, or the picture-review tier's views.json (groups of views).
                    Default review/views.json beside this file. A name not found there is passed on as it is.
"""
import argparse
import json
import os
import sys
import time

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d): _d = os.path.dirname(_d)
sys.path.insert(0, _d); import kitconfig  # noqa: E402,E702

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = os.path.join(HERE, "service")
WORKTREE_MARKER = os.sep + ".claude" + os.sep + "worktrees" + os.sep  # where Claude Code puts an agent's git worktree
TIMES = ["noon", "golden", "night"]  # the presets in KitCapture.SunAngles


def service_root():
    """The queue lives in the main checkout, so every worktree's requests reach the one agent."""
    explicit = kitconfig.get("KIT_SERVICE_DIR")
    if explicit:
        return os.path.abspath(explicit)
    here = os.path.abspath(SERVICE)
    i = here.find(WORKTREE_MARKER)
    return here[:i] + os.sep + os.path.join("tools", "unity", "service") if i >= 0 else here


def dirs():
    root = service_root()
    return os.path.join(root, "queue"), os.path.join(root, "done")


def named_views():
    """{name: 'x,y,z,yaw,pitch'} from KIT_VIEWS (a flat map, or the review tier's views.json groups)."""
    path = kitconfig.get("KIT_VIEWS") or os.path.join(HERE, "review", "views.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    found = {}
    if isinstance(data.get("groups"), dict):
        for spec in data["groups"].values():
            for v in spec.get("views", []):
                found[v["name"]] = v["view"]
    else:
        found.update({k: v for k, v in data.items() if isinstance(v, str) and not k.startswith("_")})
    return found


def resolve(view):
    """A free camera as it is; a name looked up (exact, then the one substring match) in the named views; anything else is
    passed on unchanged, for KitCapture.Views on the C# side to resolve (or to say which names exist)."""
    parts = view.split(",")
    if len(parts) == 5:
        try:
            [float(p) for p in parts]
            return view
        except ValueError:
            pass
    views = named_views()
    if view in views:
        return views[view]
    hits = [k for k in views if view in k]
    return views[hits[0]] if len(hits) == 1 else view


def new_id():
    return time.strftime("%Y%m%d-%H%M%S") + "-" + format(int(time.time() * 1000) % 1000, "03d")


def submit(kind, **fields):
    queue, _ = dirs()
    os.makedirs(queue, exist_ok=True)
    rid = new_id()
    req = {"id": rid, "kind": kind, "made": time.strftime("%Y-%m-%d %H:%M:%S"), **fields}
    tmp = os.path.join(queue, rid + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(req, f, indent=1)
    os.replace(tmp, os.path.join(queue, rid + ".json"))
    print(rid)


def status(rid):
    queue, done = dirs()
    result = os.path.join(done, rid, "result.json")
    if os.path.exists(result):
        with open(result, encoding="utf-8") as f:
            print(f.read())
        return 0
    if os.path.exists(os.path.join(queue, rid + ".json")):
        with open(os.path.join(queue, rid + ".json"), encoding="utf-8") as f:
            why = json.load(f).get("waiting", "")
        print(f"{rid}: waiting in the queue" + (f": {why}" if why else ""))
        return 0
    print(f"{rid}: unknown")
    return 1


def wait(ids, limit):
    """Blocks until each id has a result. Run it as a background job: its end is the notice that the pictures are there to look at."""
    _, done = dirs()
    started = time.time()
    while True:
        left = [i for i in ids if not os.path.exists(os.path.join(done, i, "result.json"))]
        if not left:
            break
        if time.time() - started > limit:
            print(f"still waiting after {limit} s: {' '.join(left)}")
            return 2
        time.sleep(15)
    bad = 0
    for i in ids:
        with open(os.path.join(done, i, "result.json"), encoding="utf-8") as f:
            r = json.load(f)
        bad += 0 if r.get("ok") else 1
        print(i, "ok" if r.get("ok") else "FAILED", (r.get("summary") or "")[:120])
    return 1 if bad else 0


def listing():
    queue, done = dirs()
    waiting = sorted(f[:-5] for f in os.listdir(queue) if f.endswith(".json")) if os.path.isdir(queue) else []
    print(f"queue ({len(waiting)}):")
    for rid in waiting:
        with open(os.path.join(queue, rid + ".json"), encoding="utf-8") as f:
            r = json.load(f)
        what = r.get("view") or r.get("classes") or " ".join(r.get("paths", []))
        print(f"  {rid}  {r['kind']}  {what}" + (f"  [branch {r['branch']}]" if r.get("branch") else ""))
    finished = sorted(os.listdir(done))[-10:] if os.path.isdir(done) else []
    print(f"done (last {len(finished)}):")
    for rid in finished:
        try:
            with open(os.path.join(done, rid, "result.json"), encoding="utf-8") as f:
                r = json.load(f)
            print(f"  {rid}  {'ok' if r.get('ok') else 'FAILED'}  {r.get('summary', '')[:100]}")
        except (OSError, ValueError):
            print(f"  {rid}  (no result)")


def main():
    size = kitconfig.get("KIT_SHOT_SIZE", "1600x900")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--branch", default="")
    common.add_argument("--note", default="")
    s = sub.add_parser("shot", parents=[common])
    s.add_argument("view")
    s.add_argument("--time", choices=TIMES, default="")
    s.add_argument("--size", default=size)
    s.add_argument("--reach", type=float, default=None, help="metres round the camera within which streamed scenes are opened (0 = none)")
    s.add_argument("--renders", type=int, default=None, help="renders per picture (default KIT_SHOT_RENDERS)")
    l = sub.add_parser("lineup", parents=[common])
    l.add_argument("paths", nargs="+")
    l.add_argument("--size", default=size)
    t = sub.add_parser("tests", parents=[common])
    t.add_argument("classes")
    st = sub.add_parser("status")
    st.add_argument("id")
    sub.add_parser("list")
    w = sub.add_parser("wait", help="blocks until the ids have results (run it in the background)")
    w.add_argument("ids", nargs="+")
    w.add_argument("--limit", type=int, default=3600, help="seconds")
    a = ap.parse_args()
    if a.cmd == "shot":
        extra = {k: v for k, v in (("reach", a.reach), ("renders", a.renders)) if v is not None}
        submit("shot", view=resolve(a.view), time=a.time, size=a.size, branch=a.branch, note=a.note, **extra)
    elif a.cmd == "lineup":
        submit("lineup", paths=a.paths, size=a.size, branch=a.branch, note=a.note)
    elif a.cmd == "tests":
        submit("tests", classes=[c.strip() for c in a.classes.split(";") if c.strip()], branch=a.branch, note=a.note)
    elif a.cmd == "status":
        return status(a.id)
    elif a.cmd == "wait":
        return wait(a.ids, a.limit)
    else:
        listing()
    return 0


if __name__ == "__main__":
    sys.exit(main())
