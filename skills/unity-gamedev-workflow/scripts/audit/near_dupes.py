#!/usr/bin/env python3
"""Near-duplicate methods across a C# code folder: copies that differ by a few lines, which dupes.py's exact windows miss.

Needs: Python 3.8+. C# source (the method finder reads access modifiers and braces).
Use:   python near_dupes.py [--root DIR] [--min-lines 10] [--threshold 0.7] [--top 60] [--names]
         --root       folder to scan (default: the first of KIT_CODE_ROOTS, else <Unity project>/Assets/Scripts, else the working directory)
         --names      squash identifiers too, so a renamed copy still matches
How it works: each method body (10+ meaningful lines) becomes a set of token 5-grams; MinHash sketches and LSH banding find
candidate pairs among thousands of methods, and each candidate's real Jaccard similarity is computed. Comments and strings are
dropped; numbers are squashed. Pairs in one file and in different files are both reported, most similar first, with their sizes.
How to read it: a signal of a missing shared helper (or a mock seam), not a delete list.
"""
import argparse
import glob
import os
import random
import re
import sys
from collections import defaultdict

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

SIG = re.compile(r"^\s*(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|async|new|unsafe)\s+)+"
                 r"[\w<>\[\],.? ()]+?\s+(\w+)\s*(?:<[^()]*>)?\s*\([^;]*$")
TOKEN = re.compile(r"[A-Za-z_]\w*|\d+(?:\.\d+)?f?|==|!=|<=|>=|&&|\|\||=>|[^\s\w]")
KEYWORDS = set("if else for foreach while do switch case return break continue new var in out ref is as null true false "
               "float int bool string void this base typeof default try catch finally throw yield".split())


def default_root():
    return kitconfig.code_root()


def methods(path):
    """(name, first line, body text) for each method whose body is found by brace counting."""
    text = open(path, encoding="utf-8-sig", errors="replace").read()
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r'@?"(?:[^"\\\n]|\\.)*"', '""', text)
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        m = SIG.match(lines[i])
        if not m or m.group(1) in KEYWORDS:
            i += 1
            continue
        # The body: from the first '{' at or after the signature to its matching '}'.
        j, depth, started, body = i, 0, False, []
        while j < len(lines):
            line = lines[j]
            if not started and ";" in line and "{" not in line and j > i:
                break  # an abstract or expression-bodied member
            for ch in line:
                if ch == "{":
                    depth += 1
                    started = True
                elif ch == "}":
                    depth -= 1
            if started:
                body.append(line)
            if started and depth <= 0:
                break
            j += 1
        if started:
            out.append((m.group(1), i + 1, "\n".join(body)))
            i = j + 1
        else:
            i += 1
    return out


def shingles(body, names):
    toks = TOKEN.findall(body)
    toks = ["0" if t[0].isdigit() else ("v" if names and (t[0].isalpha() or t[0] == "_") and t not in KEYWORDS else t)
            for t in toks]
    return {" ".join(toks[k:k + 5]) for k in range(max(0, len(toks) - 4))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=default_root())
    ap.add_argument("--min-lines", type=int, default=10)
    ap.add_argument("--threshold", type=float, default=0.7)
    ap.add_argument("--top", type=int, default=60)
    ap.add_argument("--names", action="store_true", help="squash identifiers too")
    a = ap.parse_args()

    items = []
    for p in glob.glob(os.path.join(a.root, "**", "*.cs"), recursive=True):
        rel = os.path.relpath(p, a.root).replace("\\", "/")
        for name, line, body in methods(p):
            meaningful = [l for l in body.split("\n") if l.strip() not in ("", "{", "}", "};", ");")]
            if len(meaningful) < a.min_lines:
                continue
            s = shingles(body, a.names)
            if len(s) >= 20:
                items.append((rel, name, line, len(meaningful), s))

    # MinHash: 64 hashes; LSH: 16 bands of 4 rows (catches pairs from about 0.5 similarity up).
    rng = random.Random(7)
    P = (1 << 61) - 1
    coeffs = [(rng.randrange(1, P), rng.randrange(0, P)) for _ in range(64)]
    buckets = defaultdict(list)
    for idx, (_, _, _, _, s) in enumerate(items):
        hs = [hash(x) & 0xFFFFFFFFFFFF for x in s]
        sig = [min((ca * h + cb) % P for h in hs) for ca, cb in coeffs]
        for band in range(16):
            buckets[(band, tuple(sig[band * 4:band * 4 + 4]))].append(idx)
    pairs = set()
    for members in buckets.values():
        if 1 < len(members) <= 50:
            for x in range(len(members)):
                for y in range(x + 1, len(members)):
                    pairs.add((members[x], members[y]))
    found = []
    for x, y in pairs:
        sx, sy = items[x][4], items[y][4]
        j = len(sx & sy) / len(sx | sy)
        if j >= a.threshold:
            found.append((j, x, y))
    found.sort(reverse=True)
    print(f"{len(items)} methods of {a.min_lines}+ lines; {len(found)} pairs at {a.threshold:.0%}+ similar"
          + (" (names squashed)" if a.names else ""))
    for j, x, y in found[:a.top]:
        fx, nx, lx, cx, _ = items[x]
        fy, ny, ly, cy, _ = items[y]
        same = " (same file)" if fx == fy else ""
        print(f"{j:4.0%}  {fx}:{lx} {nx} ({cx} lines)  ~  {fy}:{ly} {ny} ({cy} lines){same}")


if __name__ == "__main__":
    sys.exit(main())
