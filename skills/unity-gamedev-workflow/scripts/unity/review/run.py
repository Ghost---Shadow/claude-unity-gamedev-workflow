#!/usr/bin/env python3
"""The picture-review tier: queue every fixed view (views.json) through the Unity service, then collect the pictures for the reviewer.

A tier of checks where the game is photographed in specific places once in a while and a cheap reviewer agent goes through the pictures
to make sure nothing looks wrong or out of place. See docs/process/picture-review.md.

    python tools/unity/review/run.py                 queue every group's views; writes runs/<stamp>.json (the request ids)
    python tools/unity/review/run.py example_aerials only that group
    python tools/unity/review/run.py --collect       the latest run: each view's picture, the service's description, and the previous
                                                     run's picture of the same view (for comparison); runs/<stamp>.collected.json
The Unity service's agent serves the queue; the picture-reviewer agent reads the collected file and writes the report.

Settings: KIT_SERVICE_DIR (kitconfig; see tools/unity/request.py) says where the service's done/ folder is. The views are in
views.json beside this file; the runs are written to runs/ beside it.
"""
import glob
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import request as rq  # noqa: E402  (tools/unity/request.py)

ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))  # the repo root, when this file is tools/unity/review/run.py
RUNS = os.path.join(HERE, "runs")
REQUEST = os.path.join(os.path.dirname(HERE), "request.py")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def queue(groups):
    views = load(os.path.join(HERE, "views.json"))["groups"]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    run = {"stamp": stamp, "views": []}
    for g, spec in views.items():
        if groups and g not in groups:
            continue
        for v in spec["views"]:
            # Options first and "--" before the view: a view west of the origin starts with "-" (-100,30,...), which the parser
            # would take for an option, and those views would never be queued.
            r = subprocess.run([sys.executable, REQUEST, "shot", "--time", v.get("time", "noon"),
                                "--note", f"review {stamp}: {v['name']}", "--", v["view"]], capture_output=True, text=True)
            if r.returncode != 0 or not r.stdout.strip():
                print(f"NOT QUEUED {v['name']}: {(r.stderr or r.stdout).strip()[-200:]}")
            rid = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
            run["views"].append({"group": g, "name": v["name"], "id": rid, "look_for": spec["look_for"]})
    os.makedirs(RUNS, exist_ok=True)
    with open(os.path.join(RUNS, stamp + ".json"), "w", encoding="utf-8") as f:
        json.dump(run, f, indent=1)
    print(f"queued {len(run['views'])} views: runs/{stamp}.json")


def picture(rid):
    _, done = rq.dirs()
    d = os.path.join(done, rid)
    for f in glob.glob(os.path.join(d, "*.json")):
        try:
            j = load(f)
        except ValueError:
            continue
        pics = [os.path.join(d, p) for p in j.get("pictures", [])]
        return (pics[0] if pics else None), j.get("description", ""), j.get("ok", False)
    return None, "", False


def collect():
    runs = sorted(f for f in glob.glob(os.path.join(RUNS, "*.json")) if not f.endswith(".collected.json"))
    if not runs:
        sys.exit("no run yet")
    run = load(runs[-1])
    previous = {}
    for older in reversed(runs[:-1]):
        for v in load(older)["views"]:
            if v["name"] not in previous:
                pic, _, ok = picture(v["id"])
                if ok and pic:
                    previous[v["name"]] = pic
    waiting = 0
    for v in run["views"]:
        pic, desc, ok = picture(v["id"])
        v.update({"picture": pic, "service_description": desc, "ok": ok, "previous_picture": previous.get(v["name"])})
        waiting += pic is None
    out = runs[-1].replace(".json", ".collected.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(run, f, indent=1)
    print(f"{len(run['views']) - waiting} of {len(run['views'])} pictures ready ({waiting} still in the queue): {os.path.relpath(out, ROOT)}")
    return waiting


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--collect" in args:
        sys.exit(1 if collect() else 0)
    queue(args)
