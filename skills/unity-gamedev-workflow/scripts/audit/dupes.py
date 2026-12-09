#!/usr/bin/env python3
"""Duplicate blocks across a code folder: every window of N meaningful lines is hashed; windows seen in more than one place are grouped.

Needs: Python 3.8+. C# by default (comments, braces, usings and attributes are dropped); --ext .py/.js etc. works for line-based code too.
Use:   python dupes.py [--root DIR] [--ext .cs] [--window 8] [--norm] [--top 60]
         --root    folder to scan (default: the first of KIT_CODE_ROOTS, else <Unity project>/Assets/Scripts, else the working directory)
         --window  lines per window (default 8); windows made only of tiny lines are skipped
         --norm    squash names and numbers too, so a copy with its names changed still matches (a structural clone)
Output: groups of duplicated windows by the files they span, biggest first, with an example place (file:line) each.
How to read it: a signal of a missing shared helper, not a delete list (generated-looking repeats such as property boilerplate are normal).
Pairs with near_dupes.py, which finds methods that differ by a few lines.
"""
import argparse
import collections
import glob
import os
import re
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

TRIVIAL = ("{", "}", "};", ");", "})", "});")


def default_root():
    return kitconfig.code_root()


def lines_of(path, norm):
    out = []
    for i, line in enumerate(open(path, encoding="utf-8-sig", errors="replace").read().split("\n")):
        s = line.strip()
        if not s or s.startswith(("//", "#")) or s in TRIVIAL or s.startswith(("using ", "[", "namespace", "import ")):
            continue
        s = re.sub(r"\s+", " ", s)
        if norm:
            s = re.sub(r"\b[a-z_]\w*\b", "v", re.sub(r"\b\d+(\.\d+)?f?\b", "0", s))
        out.append((i + 1, s))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=default_root())
    ap.add_argument("--ext", default=".cs")
    ap.add_argument("--window", type=int, default=8)
    ap.add_argument("--norm", action="store_true")
    ap.add_argument("--top", type=int, default=60)
    a = ap.parse_args()
    files = {os.path.relpath(p, a.root).replace("\\", "/"): lines_of(p, a.norm)
             for p in glob.glob(os.path.join(a.root, "**", "*" + a.ext), recursive=True)}
    seen = collections.defaultdict(list)
    for rel, lines in files.items():
        for k in range(len(lines) - a.window + 1):
            window = tuple(s for _, s in lines[k:k + a.window])
            if sum(len(s) for s in window) >= 220:  # skip windows of tiny lines
                seen[window].append((rel, k))
    groups, example = collections.Counter(), {}
    for places in seen.values():
        if len(places) < 2:
            continue
        key = tuple(sorted({f for f, _ in places}))
        groups[key] += 1
        example.setdefault(key, [(f, files[f][k][0]) for f, k in places[:5]])
    for key, n in groups.most_common(a.top):
        print(f"{n:4d} windows  {len(key)} file(s): " + ", ".join(f"{f}:{line}" for f, line in example[key]))
    print(f"{len(groups)} groups of duplicated {a.window}-line windows in {len(files)} files" + (" (names squashed)" if a.norm else ""))


if __name__ == "__main__":
    sys.exit(main())
