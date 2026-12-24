#!/usr/bin/env python3
"""Runs EditMode test classes one at a time in the user's open Unity editor, through the Pipeline bridge, and sums them up.

With the editor left running for quick screenshots and live builds, only EditMode tests run, serially, one class per request,
never the whole suite, to avoid overloading RAM; never batch Unity (it can't open the project while the editor has it).

    python tools/unity/editor_tests.py SomeTests OtherTests ...     each class (a name filter) in turn
    python tools/unity/editor_tests.py --refresh SomeTests           refresh the editor first (new or changed scripts)

Prints a line per failing test with its message, and a total. Exit 1 on any failure or a class that matched no test.

Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
  KIT_UNITY_CLI     the `unity` bridge CLI                                    default `unity` on PATH
  UNITY_PROJECT     the Unity project folder                                  default found from ProjectSettings/ProjectVersion.txt
  KIT_BRIDGE_PORT   the bridge's port                                         default the `port` field of
                    <project>/Library/Pipeline/.unity-pipeline-port (the token in that file is never read), else 7800
"""
import argparse
import json
import os
import subprocess
import sys
import time

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

DEFAULT_PORT = "7800"      # used only when no port file and no KIT_BRIDGE_PORT
CLI_TIMEOUT_S = 700        # one bridge command (a test class can compile first)
TEST_TIMEOUT_S = 600       # the bridge's own per-class test timeout
STATUS_TIMEOUT_S = 30      # `unity status`
EVAL_TIMEOUT_S = 60        # the readiness probe through the bridge
REFRESH_TIMEOUT_S = 300    # an AssetDatabase refresh
READY_WAIT_S = 600         # how long to wait for the editor to be ready
READY_POLL_S = 5
REFRESH_SETTLE_S = 5       # pause after a refresh before asking again

UNITY = kitconfig.get("KIT_UNITY_CLI", "unity")
PROJECT = kitconfig.find_unity_project(os.path.join(_d, "..")) or kitconfig.find_unity_project() or os.getcwd()


def port():
    explicit = kitconfig.get("KIT_BRIDGE_PORT")
    if explicit:
        return str(explicit)
    try:
        with open(os.path.join(PROJECT, "Library", "Pipeline", ".unity-pipeline-port"), encoding="utf-8") as f:
            text = f.read().strip()
        try:
            return str(json.loads(text).get("port", DEFAULT_PORT))  # only `port`; never read or print the token
        except ValueError:
            return text.split()[0]
    except OSError:
        return DEFAULT_PORT


def cli(*args, timeout=CLI_TIMEOUT_S):
    cmd = [UNITY, "command", "--port", port(), "--project-path", os.path.abspath(PROJECT), "--format", "json", *args]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.stdout + r.stderr


def ready(wait=READY_WAIT_S):
    end = time.time() + wait
    while time.time() < end:
        r = subprocess.run([UNITY, "status"], capture_output=True, text=True, timeout=STATUS_TIMEOUT_S)
        rows = [l.split("\t") for l in r.stdout.splitlines()[1:] if l.strip()]
        if any(len(row) > 1 and row[1] == "ready" for row in rows):
            return True
        # `unity status` drops an editor with a stale heartbeat (unfocused, or not started by the Hub): ask it directly.
        if '"ok"' in cli("script", "eval", "--caller", "plugin", "--skill", "unity-cli", 'return "ok";', timeout=EVAL_TIMEOUT_S):
            return True
        time.sleep(READY_POLL_S)
    return False


def results(text):
    """Every {fullName, status, message} found in the answer."""
    found = []
    try:
        data = json.loads(text)
    except ValueError:
        # The bridge answers a test run with one JSON object a line.
        data = []
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    data.append(json.loads(line))
                except ValueError:
                    pass
        if not data:
            return None

    def walk(o):
        if isinstance(o, dict):
            if "fullName" in o and "status" in o:
                found.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(data)
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("classes", nargs="+")
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    if not ready():
        print("The editor isn't ready (closed, compiling or busy): open it, or wait.")
        return 2
    if args.refresh:
        cli("script", "eval", "--caller", "plugin", "--skill", "unity-cli", 'UnityEditor.AssetDatabase.Refresh(); return "ok";', timeout=REFRESH_TIMEOUT_S)
        time.sleep(REFRESH_SETTLE_S)
        if not ready():
            print("The editor didn't come back after the refresh.")
            return 2
    passed = failed = notrun = 0
    bad = False
    for name in args.classes:
        text = cli("test", "run", "--filter", name, "--timeout", str(TEST_TIMEOUT_S))
        rows = results(text)
        if not rows:
            print(f"{name}: no tests ran: {text.strip()[:300]}")
            bad = True
            continue
        p = sum(1 for r in rows if r["status"] == "Passed")
        f = [r for r in rows if r["status"] not in ("Passed", "Skipped", "Ignored", "Inconclusive")]
        passed += p
        failed += len(f)
        idle = [r for r in rows if r["status"] in ("Skipped", "Ignored", "Inconclusive")]
        notrun += len(idle)
        print(f"{name}: {p} passed, {len(f)} failed of {len(rows)}" + (f", {len(idle)} NOT CHECKED" if idle else ""))
        for why in sorted({(r.get("message") or "no reason given").strip()[:200] for r in idle}):  # said, not hidden
            print(f"  not checked: {why}")
        for r in f:
            print(f"  FAIL {r['fullName']}: {(r.get('message') or '').strip()[:400]}")
    print(f"TOTAL: {passed} passed, {failed} failed" + (f", {notrun} not checked" if notrun else ""))
    return 1 if failed or bad else 0


if __name__ == "__main__":
    sys.exit(main())
