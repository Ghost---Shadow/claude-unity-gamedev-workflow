#!/usr/bin/env python3
"""
tools/lint/lint.py [--selftest]
The code rules that only need the files' text, run without Unity: each script is read once and every rule of rules.py runs over it,
in seconds. compile_check.py runs it after the compile and fails on any fault (--no-lint leaves it out); run it alone when the
editor is open. Prints "LINT <rule>: <fault>" lines and ends "LINT OK" or "LINT FAILED" (exit 1). --selftest plants a bad line for
each rule (selftest.py) and checks that the rule catches it. A test that only reads source text belongs here, not in Unity.

Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
  UNITY_PROJECT     the Unity project folder         default found from ProjectSettings/ProjectVersion.txt
  KIT_RUNTIME_DIR   the game's code under Assets     default Scripts
  KIT_TESTS_DIR     the tests under Assets           default Tests
  KIT_LINT_SKIP     ','-separated rule names to leave out, for an existing project that can't pass one yet   default none
"""
import argparse
import os
import re
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitconfig  # noqa: E402
import rules  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


class Tree:
    """Assets' files by their path from Assets (with /), each read from the disk once. Given `planted` (path: text), those are the
    whole tree and no disk is read: the rules' checks for stale allowed entries are then left out."""

    def __init__(self, assets=None, planted=None):
        self.assets = assets
        self.whole = planted is None
        self._texts = dict(planted or {})
        self._paths = sorted(self._texts) if planted is not None else None

    def paths(self, folder, *endings):
        """Every file under `folder` ("" for all of Assets) whose name ends with one of `endings`."""
        if self._paths is None:
            found = []
            for base, _, names in os.walk(self.assets):
                rel = os.path.relpath(base, self.assets).replace("\\", "/")
                head = "" if rel == "." else rel + "/"
                found += [head + name for name in names]
            self._paths = sorted(found)
        head = folder + "/" if folder else ""
        return [p for p in self._paths if p.startswith(head) and p.lower().endswith(endings)]

    def exists(self, path):
        return path in self._texts or (self.whole and os.path.isfile(os.path.join(self.assets, path)))

    def text(self, path):
        if path not in self._texts:
            with open(os.path.join(self.assets, path), encoding="utf-8-sig", errors="replace", newline="") as f:
                self._texts[path] = f.read()
        return self._texts[path]

    def lines(self, path):
        out = re.split(r"\r\n|\r|\n", self.text(path).lstrip("\ufeff"))
        if out and not out[-1]:
            out.pop()
        return out


def run(tree, skip=()):
    """[(rule, fault)] of the whole tree."""
    return [(name, fault) for name, rule, _ in rules.RULES if name not in skip for fault in rule(tree)]


def project_faults():
    """run() over the project's own Assets."""
    project = kitconfig.find_unity_project(REPO)
    if not project:
        sys.exit("LINT FAILED: no Unity project found: set UNITY_PROJECT.")
    return run(Tree(os.path.join(project, "Assets")), kitconfig.get_list("KIT_LINT_SKIP", sep=","))


def report(faults):
    hints = {name: hint for name, _, hint in rules.RULES}
    said = set()
    encoding = sys.stdout.encoding or "utf-8"
    for name, fault in faults:
        if name not in said:
            said.add(name)
            print(f"LINT {name}: {hints[name]}")
        # A quoted source line can hold a character a piped Windows console can't write: escaped, never a traceback.
        print(f"LINT {name}: {fault}"[:260].encode(encoding, "backslashreplace").decode(encoding))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    if parser.parse_args().selftest:
        import selftest
        return selftest.main()
    faults = project_faults()
    report(faults)
    print("LINT FAILED" if faults else "LINT OK")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
