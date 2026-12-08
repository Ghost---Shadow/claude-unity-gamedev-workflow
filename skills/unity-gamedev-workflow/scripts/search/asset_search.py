#!/usr/bin/env python3
"""asset_search: everything about one name, in one go, without an agent (a script answers this in a second; an agent would
read files for minutes and cost far more).

    python tools/search/asset_search.py <name> [<name>...] [--blend] [--no-text] [--all] [--limit N]

<name> is an asset id or any part of one, case ignored (door, "iron gate", rock_large). For each it prints:
- files: files and folders whose name holds it, under the asset roots (.meta files left out);
- code: the C# lines that name it, under the code roots;
- tests: the test lines that name it, under the test roots;
- tools: the tools/ scripts that name it (who made or changed it);
- docs: lines in the todo files and docs/ that name it (todo first; docs/archive and docs/generated only with --all);
- with --blend: every .blend (or other DCC source named in KIT_DCC_EXTS) among the files, opened in Blender in the background,
  one at a time under a lock, with the summary script KIT_BLEND_SUMMARY prints (see below). Without that script, they are just
  listed with their size.

Words with a space are searched as given, with the space taken out and with an underscore ("iron gate" also finds IronGate and
iron_gate). Run from anywhere: the repository is found from this file.

Settings (env var, else kit.config.json, else the default):
  KIT_SEARCH_ROOTS    ';'-separated folders searched for file names and text.   default the repo root (the folder above tools/)
  KIT_CODE_ROOTS      ';'-separated code folders for the "code" part.           default <Unity project>/Assets/Scripts
  KIT_TEST_ROOTS      ';'-separated test folders for the "tests" part.          default <Unity project>/Assets/Tests
  KIT_SEARCH_SKIP     ','-separated folder names never entered.                 default Library,Temp,Logs,obj,Builds,node_modules,worktrees
  KIT_SEARCH_TEXT_EXT ','-separated extensions read for text hits in tools.     default .cs,.py,.md,.sh,.json,.txt,.csv
  KIT_SEARCH_LIMIT    most hits listed per part (tests and tools get a part of it).   default 40
  KIT_TODO_FILES      ','-separated todo files, relative to the repo root.      default todo.md,todo-later.md
  KIT_DCC_EXTS        ','-separated source extensions --blend opens.            default .blend
  KIT_BLENDER_EXE     the Blender executable for --blend.                       default none (set it to use --blend)
  KIT_BLEND_SUMMARY   a Python script Blender runs on each file; every stdout line it prints starting "SUM " is shown.   default none
  KIT_BLEND_LOCK      lock folder so one Blender runs at a time.               default <OS temp dir>/kit-blend.lock
  KIT_BLEND_TIMEOUT_S seconds one Blender run may take.                        default 900
  KIT_BLEND_WAIT_S    seconds to wait for the lock before giving up.           default 3600
"""
import os
import re
import subprocess
import sys
import tempfile
import time

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

ROOT = os.path.dirname(_d)  # tools/kitconfig.py -> the repo root above tools/


def csv(key, default):
    return [x.strip() for x in kitconfig.get(key, default).split(",") if x.strip()]


def folders(key, default):
    raw = kitconfig.get(key)
    if raw:
        return [p if os.path.isabs(p) else os.path.abspath(os.path.join(ROOT, p)) for p in (x.strip() for x in raw.split(";")) if p]
    return default


_proj = kitconfig.find_unity_project(ROOT) or ROOT
SEARCH_ROOTS = folders("KIT_SEARCH_ROOTS", [ROOT])
CODE_ROOTS = folders("KIT_CODE_ROOTS", [os.path.join(_proj, "Assets", "Scripts")])
TEST_ROOTS = folders("KIT_TEST_ROOTS", [os.path.join(_proj, "Assets", "Tests")])
SKIP_DIRS = set(csv("KIT_SEARCH_SKIP", "Library,Temp,Logs,obj,Builds,node_modules,worktrees")) | {".git", "__pycache__"}
TEXT_EXT = set(csv("KIT_SEARCH_TEXT_EXT", ".cs,.py,.md,.sh,.json,.txt,.csv"))
LIMIT = kitconfig.get_int("KIT_SEARCH_LIMIT", 40)
TODO_FILES = csv("KIT_TODO_FILES", "todo.md,todo-later.md")
DCC_EXTS = {e.lower() for e in csv("KIT_DCC_EXTS", ".blend")}
BLENDER = kitconfig.get("KIT_BLENDER_EXE")
BLEND_SUMMARY = kitconfig.get("KIT_BLEND_SUMMARY")
LOCK = kitconfig.get("KIT_BLEND_LOCK") or os.path.join(tempfile.gettempdir(), "kit-blend.lock")
BLEND_TIMEOUT_S = kitconfig.get_int("KIT_BLEND_TIMEOUT_S", 900)
BLEND_WAIT_S = kitconfig.get_int("KIT_BLEND_WAIT_S", 3600)
LOCK_POLL_S = 5  # how often a waiting run looks at the lock again


def pattern(name):
    alts = {re.escape(name)}
    if " " in name:
        alts.add(re.escape(name.replace(" ", "")))
        alts.add(re.escape(name.replace(" ", "_")))
    return re.compile("|".join(sorted(alts)), re.I)


def walk(top, exts=None):
    for d, dirs, files in os.walk(top):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        for f in files:
            if exts is None or os.path.splitext(f)[1].lower() in exts:
                yield os.path.join(d, f)


def rel(p):
    try:
        return os.path.relpath(p, ROOT).replace("\\", "/")
    except ValueError:
        return p.replace("\\", "/")


def grep(paths, rx, cap):
    hits = []
    for p in paths:
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    if rx.search(line):
                        hits.append(f"{rel(p)}:{i}: {line.strip()[:200]}")
        except OSError:
            pass
    shown = hits[:cap]
    if len(hits) > cap:
        shown.append(f"... and {len(hits) - cap} more")
    return shown


def section(title, lines):
    print(f"\n## {title} ({len(lines)})")
    for l in lines:
        print("  " + l)


def blend_summary(path):
    """Opens one DCC source in Blender (background), under the lock, and prints the summary script's "SUM " lines."""
    if not BLENDER or not BLEND_SUMMARY:
        print(f"  {os.path.getsize(path) // 1024} KB (set KIT_BLENDER_EXE and KIT_BLEND_SUMMARY to see inside)")
        return
    waited = 0
    while True:
        try:
            os.mkdir(LOCK)
            break
        except FileExistsError:
            if waited == 0:
                print("  (waiting for another Blender...)", flush=True)
            time.sleep(LOCK_POLL_S)
            waited += LOCK_POLL_S
            if waited > BLEND_WAIT_S:
                print("  lock still held: not opened")
                return
    try:
        script = BLEND_SUMMARY if os.path.isabs(BLEND_SUMMARY) else os.path.join(ROOT, BLEND_SUMMARY)
        r = subprocess.run([BLENDER, "-b", path, "--factory-startup", "--python-exit-code", "1", "--python", script],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=BLEND_TIMEOUT_S)
        for l in (l[4:] for l in r.stdout.splitlines() if l.startswith("SUM ")):
            print("  " + l)
        if r.returncode:
            print("  Blender failed:", (r.stderr or r.stdout)[-800:])
    finally:
        os.rmdir(LOCK)


def option(args, flag):
    """The value after `flag` in args, removed from args (or None)."""
    if flag in args:
        i = args.index(flag)
        if i + 1 < len(args):
            v = args[i + 1]
            del args[i:i + 2]
            return v
    return None


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console's own codepage can't print every character
    args = sys.argv[1:]
    limit = option(args, "--limit")
    cap = int(limit) if limit and limit.isdigit() else LIMIT
    want_blend = "--blend" in args
    text = "--no-text" not in args
    names = [a for a in args if not a.startswith("--")]
    if not names:
        print(__doc__)
        sys.exit(2)
    scripts = [p for r in CODE_ROOTS for p in walk(r, {".cs"})]
    tests = [p for r in TEST_ROOTS for p in walk(r, {".cs"})]
    tools = list(walk(os.path.join(ROOT, "tools"), TEXT_EXT))
    docs = [p for p in (os.path.join(ROOT, t) for t in TODO_FILES) if os.path.exists(p)]
    docs += [p for p in walk(os.path.join(ROOT, "docs"), {".md"})
             if "--all" in args or not any(x in p.replace("\\", "/") for x in ("/docs/archive/", "/docs/generated/"))]
    for name in names:
        rx = pattern(name)
        print(f"# {name}")
        files = set()
        for top in SEARCH_ROOTS:
            for d, dirs, fs in os.walk(top):
                dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
                for x in dirs:
                    if rx.search(x):
                        files.add(rel(os.path.join(d, x)) + "/")
                for f in fs:
                    if not f.endswith(".meta") and rx.search(f):
                        files.add(rel(os.path.join(d, f)))
        files = sorted(files)
        section("files", files[:cap * 2])
        if text:
            section("code", grep(scripts, rx, cap))
            section("tests", grep(tests, rx, max(cap * 3 // 8, 1)))
            section("tools", grep(tools, rx, max(cap * 5 // 8, 1)))
            section("docs", grep(docs, rx, cap))
        if want_blend:
            for f in files:
                if os.path.splitext(f)[1].lower() in DCC_EXTS:
                    print(f"\n## source {f}")
                    blend_summary(os.path.join(ROOT, f))


if __name__ == "__main__":
    main()
