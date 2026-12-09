#!/usr/bin/env python3
"""Over-coverage: which parts of the project's code too many tests run, and which tests another test already covers.

Needs: Python 3.8+. No Unity: it reads files.

Reads the per-test OpenCover files that Unity's Code Coverage package writes with `generateTestReferences` (one xml after
each test, its lines hit by that test alone: unity/coverage.sh with PER_TEST=1 asks for them), and writes
<out>.md (default docs/test-triage/overcoverage.md):
  1. the methods run by the most tests (with how many of those tests are themselves merge or delete candidates);
  2. tests whose lines are exactly another test's (merge candidates);
  3. tests whose every line one other, bigger test also runs (delete candidates, the bigger one named);
  4. tests with no line of their own but no single test covering them (covered by several together: weaker candidates);
  5. tests that run no game code at all (data checks, or tests of test helpers: look, not necessarily wrong).
Coverage overlap isn't the same assertion: read both tests before merging or deleting.

usage: python overcoverage.py <coverage folder> [--results EditMode.xml ...] [--out docs/test-triage/overcoverage.md]
       python overcoverage.py --selftest
"""
import argparse
import collections
import glob
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET


def test_key(name):
    """'System.Void Ns.Class/Inner.Method(System.Int32 a)' or an NUnit fullname -> 'Ns.Class.Inner.Method'."""
    name = name.strip()
    if name.startswith("static "):
        name = name[7:]
    paren = name.find("(")
    if paren >= 0:
        name = name[:paren]
    name = name.split(" ")[-1]
    return name.replace("/", ".").replace("+", ".")


def short_method(name):
    """'System.Void Ns.Class.Method(System.Int32)' -> 'Ns.Class.Method(System.Int32)' (the return type dropped)."""
    name = name.strip()
    if name.startswith("static "):
        name = name[7:]
    paren = name.find("(")
    head, tail = (name[:paren], name[paren:]) if paren >= 0 else (name, "")
    return head.split(" ")[-1] + tail


def read_file(path):
    """One per-test OpenCover xml -> (test key or None, {method: (file, first line)}, {(file, line)} hit)."""
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as e:
        print(f"skipped (unreadable xml): {path}: {e}", file=sys.stderr)
        return None, {}, set()
    test = None
    for tm in root.iter("TrackedMethod"):
        test = test_key(tm.get("name", ""))
        break
    methods, lines = {}, set()
    for module in root.iter("Module"):
        files = {f.get("uid"): f.get("fullPath", "") for f in module.iter("File")}
        for cls in module.iter("Class"):
            for m in cls.iter("Method"):
                name_el = m.find("Name")
                mname = short_method(name_el.text if name_el is not None and name_el.text else "?")
                first, hit = None, False
                for sp in m.iter("SequencePoint"):
                    try:
                        vc, sl = int(sp.get("vc", "0")), int(sp.get("sl", "0"))
                    except ValueError:
                        continue
                    f = files.get(sp.get("fileid"), "")
                    if first is None:
                        first = (f, sl)
                    if vc > 0:
                        hit = True
                        lines.add((f, sl))
                if hit:
                    methods[mname] = first or ("", 0)
    return test, methods, lines


def read_durations(paths):
    """NUnit result xmls -> ({test key: seconds}, {test keys that passed})."""
    out, passed = {}, set()
    for p in paths or []:
        try:
            root = ET.parse(p).getroot()
        except (ET.ParseError, OSError) as e:
            print(f"skipped results {p}: {e}", file=sys.stderr)
            continue
        for tc in root.iter("test-case"):
            k = test_key(tc.get("fullname", ""))
            if tc.get("result") == "Passed":
                passed.add(k)
            try:
                out[k] = out.get(k, 0.0) + float(tc.get("duration", "0"))
            except ValueError:
                pass
    return out, passed


def add_untouched(test_lines, test_methods, passed):
    """A test that runs no game code writes no coverage file: the results name it, so it goes in with no lines."""
    for t in passed:
        if t not in test_lines:
            test_lines[t] = set()
            test_methods[t] = set()


def gather(folder):
    """Every per-test xml under the folder, merged by test (a test's cases and any split by a domain reload are one)."""
    test_lines = collections.defaultdict(set)
    test_methods = collections.defaultdict(set)
    where = {}
    xmls = [p for p in glob.glob(os.path.join(folder, "**", "*.xml"), recursive=True)
            if "fullEmpty" not in os.path.basename(p)]
    read = 0
    line_id = {}
    for p in sorted(xmls):
        test, methods, lines = read_file(p)
        if test is None:
            continue  # not a per-test file (a whole-run report, the test results, the history)
        read += 1
        test_methods[test].update(methods)
        for m, w in methods.items():
            where.setdefault(m, w)
        ids = test_lines[test]
        for ln in lines:
            ids.add(line_id.setdefault(ln, len(line_id)))
    return dict(test_lines), dict(test_methods), where, read


def analyse(test_lines, test_methods):
    """The candidates, as plain data, for the report and the self-test."""
    line_tests = collections.defaultdict(set)
    for t, ls in test_lines.items():
        for ln in ls:
            line_tests[ln].add(t)
    method_tests = collections.defaultdict(set)
    for t, ms in test_methods.items():
        for m in ms:
            method_tests[m].add(t)

    no_code = sorted(t for t, ls in test_lines.items() if not ls)
    # Identical coverage: groups of tests with exactly the same lines.
    by_set = collections.defaultdict(list)
    for t, ls in test_lines.items():
        if ls:
            by_set[frozenset(ls)].append(t)
    identical = sorted((sorted(g) for g in by_set.values() if len(g) > 1), key=lambda g: (-len(g), g[0]))
    in_identical = {t for g in identical for t in g}

    # Covered by one bigger test: a superset must also run this test's rarest line, so only those are checked.
    subsumed = {}
    for t, ls in test_lines.items():
        if not ls or t in in_identical:
            continue
        rarest = min(ls, key=lambda ln: len(line_tests[ln]))
        best = None
        for o in line_tests[rarest]:
            if o == t:
                continue
            ol = test_lines[o]
            if len(ol) > len(ls) and ls <= ol and (best is None or len(ol) < len(test_lines[best])):
                best = o  # the smallest test that covers it all: the closest relative
        if best:
            subsumed[t] = best

    # No line of its own, but no single test covers it.
    shared = {}
    for t, ls in test_lines.items():
        if not ls or t in in_identical or t in subsumed:
            continue
        if all(len(line_tests[ln]) > 1 for ln in ls):
            shared[t] = sum(1 for ln in ls if len(line_tests[ln]) > 1)
    unique = {t: sum(1 for ln in ls if len(line_tests[ln]) == 1) for t, ls in test_lines.items()}
    return {
        "method_tests": method_tests, "no_code": no_code, "identical": identical,
        "subsumed": subsumed, "shared": shared, "unique": unique,
    }


def report(folder, test_lines, test_methods, where, files_read, durations, top, out_path):
    a = analyse(test_lines, test_methods)
    candidates = set(a["subsumed"]) | set(a["shared"]) | {t for g in a["identical"] for t in g}
    n = len(test_lines)
    dur = lambda t: f"{durations[t]:.2f} s" if t in durations else ""
    rel = lambda f: re.sub(r"^.*?/Assets/", "Assets/", f.replace("\\", "/"))
    L = []
    L.append("# Over-coverage: code run by many tests, and tests other tests already cover\n")
    L.append(f"Made by `overcoverage.py` from `{folder}` ({files_read} per-test coverage files, "
             f"{n} tests, {len(a['method_tests'])} game methods run, "
             f"{len({ln for ls in test_lines.values() for ln in ls})} game lines run).\n")
    L.append("Coverage here is lines of the project's own code (the assemblies the coverage run was filtered to) a test runs. Two tests running "
             "the same lines can still check different things: read both before merging or deleting. A method many tests "
             "run is often plumbing every test passes through (a logger, a lookup); it's the tests *for* it that pile up.\n")
    L.append(f"**Candidates**: {sum(len(g) for g in a['identical'])} tests in {len(a['identical'])} groups with identical "
             f"coverage (merge), {len(a['subsumed'])} covered by one bigger test (delete), {len(a['shared'])} covered by "
             f"several together (look), {len(a['no_code'])} running no game code.\n")

    L.append(f"\n## 1. The methods run by the most tests (top {top})\n")
    L.append("| tests | of all | of them candidates | method | where |\n|---:|---:|---:|---|---|")
    ranked = sorted(a["method_tests"].items(), key=lambda kv: (-len(kv[1]), kv[0]))[:top]
    for m, ts in ranked:
        f, sl = where.get(m, ("", 0))
        L.append(f"| {len(ts)} | {100 * len(ts) / max(n, 1):.0f}% | {len(ts & candidates)} | `{m}` | {rel(f)}:{sl} |")

    L.append("\n## 2. Identical coverage (merge candidates)\n")
    L.append("Each group runs exactly the same game lines. Keep the clearest, fold the others' assertions into it.\n")
    for g in a["identical"]:
        L.append(f"- {len(test_lines[g[0]])} lines: " + "; ".join(f"`{t}`{' (' + dur(t) + ')' if dur(t) else ''}" for t in g))

    L.append("\n## 3. Covered by one bigger test (delete candidates)\n")
    L.append("| test | its lines | covered by | that one's lines | time |\n|---|---:|---|---:|---:|")
    rows = sorted(a["subsumed"].items(), key=lambda kv: (-durations.get(kv[0], 0), -len(test_lines[kv[0]]), kv[0]))
    for t, b in rows:
        L.append(f"| `{t}` | {len(test_lines[t])} | `{b}` | {len(test_lines[b])} | {dur(t)} |")

    L.append(f"\n## 4. No line of their own, covered by several together (top {top}, weaker)\n")
    L.append("| test | its lines | time |\n|---|---:|---:|")
    rows = sorted(a["shared"], key=lambda t: (-durations.get(t, 0), -len(test_lines[t]), t))[:top]
    for t in rows:
        L.append(f"| `{t}` | {len(test_lines[t])} | {dur(t)} |")

    L.append("\n## 5. Running no game code\n")
    L.append("These read data (the text files, the scenes) or test helpers only. Fine for data checks; a test of game "
             "behaviour here isn't reaching the game.\n")
    for t in a["no_code"]:
        L.append(f"- `{t}`")

    text = "\n".join(L) + "\n"
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    return a, text


def selftest():
    """Four tests in OpenCover's shape: A = B exactly, C inside D, D with lines of its own, E with no game code."""
    def xml(test, hits):  # hits: {method: [(line, vc)]}
        sps = []
        meths = []
        for m, pts in hits.items():
            sp = "".join(f'<SequencePoint vc="{vc}" uspid="0" ordinal="0" offset="0" sl="{sl}" sc="0" el="{sl}" ec="0" '
                         f'bec="0" bev="0" fileid="1"><TrackedMethodRefs><TrackedMethodRef uid="0" vc="{vc}" />'
                         f'</TrackedMethodRefs></SequencePoint>' for sl, vc in pts)
            meths.append(f'<Method visited="true"><MetadataToken>1</MetadataToken><Name>System.Void Game.Thing::{m}()</Name>'
                         f'<FileRef uid="1" /><SequencePoints>{sp}</SequencePoints></Method>')
        mod = ("" if not hits else
               f'<Module hash="x"><ModuleName>Game.Runtime</ModuleName><Files><File uid="1" fullPath="C:/p/Assets/Scripts/Thing.cs" /></Files>'
               f'<Classes><Class><FullName>Game.Thing</FullName><Methods>{"".join(meths)}</Methods></Class></Classes>'
               f'<TrackedMethods><TrackedMethod uid="0" token="1" name="System.Void Tests.{test}()" strategy="Test" /></TrackedMethods></Module>')
        if not hits:  # a test with no game code still gets a file only if some module was hit; give it an empty tracked module
            mod = (f'<Module hash="x"><ModuleName>Game.Runtime</ModuleName><Files /><Classes />'
                   f'<TrackedMethods><TrackedMethod uid="0" token="1" name="System.Void Tests.{test}()" strategy="Test" /></TrackedMethods></Module>')
        return f'<?xml version="1.0"?><CoverageSession><Modules>{mod}</Modules></CoverageSession>'

    cases = {
        "A": {"Run": [(10, 1), (11, 1), (12, 0)]},
        "B": {"Run": [(10, 2), (11, 1)]},
        "C": {"Walk": [(20, 1)]},
        "D": {"Walk": [(20, 1), (21, 1)], "Sit": [(30, 3)]},
        "E": {},
    }
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "x-opencov", "EditMode"))
        for i, (t, h) in enumerate(cases.items()):
            with open(os.path.join(d, "x-opencov", "EditMode", f"TestCoverageResults_{i:04d}.xml"), "w") as fh:
                fh.write(xml(t, h))
        with open(os.path.join(d, "x-opencov", "TestCoverageResults_fullEmpty.xml"), "w") as fh:
            fh.write("<CoverageSession><Modules /></CoverageSession>")
        tl, tm, where, read = gather(d)
        add_untouched(tl, tm, {"Tests.A", "Tests.F"})
        a, text = report(d, tl, tm, where, read, {"Tests.C": 1.5}, 10, None)
    ok = True
    def check(cond, what):
        nonlocal ok
        print(("ok   " if cond else "FAIL ") + what)
        ok &= bool(cond)
    check(read == 5, f"five per-test files read, the fullEmpty skipped (read {read})")
    check(a["identical"] == [["Tests.A", "Tests.B"]], f"A and B identical ({a['identical']})")
    check(a["subsumed"] == {"Tests.C": "Tests.D"}, f"C covered by D ({a['subsumed']})")
    check("Tests.D" not in a["subsumed"] and a["unique"]["Tests.D"] == 2, "D keeps lines of its own")
    check(a["no_code"] == ["Tests.E", "Tests.F"], f"E and F (in the results only) run no game code ({a['no_code']})")
    check(len(a["method_tests"]["Game.Thing::Walk()"]) == 2, "Walk run by two tests")
    check(test_key("System.Void Ns.Outer/Inner.Method(System.Int32 a, System.String b)") == "Ns.Outer.Inner.Method", "test names")
    check(test_key("Ns.Outer+Inner.Method(1,\"x\")") == "Ns.Outer.Inner.Method", "NUnit names")
    check("| `Tests.C` | 1 | `Tests.D` | 3 | 1.50 s |" in text, "the delete table row")
    print("SELFTEST " + ("OK" if ok else "FAILED"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?", help="the coverage folder (unity_coverage.sh's $TEMP/kit-coverage/<tag>)")
    ap.add_argument("--results", nargs="*", help="NUnit result xmls, for each test's time")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "..", "docs", "test-triage", "overcoverage.md"))
    ap.add_argument("--top", type=int, default=60)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.folder:
        ap.error("give the coverage folder, or --selftest")
    tl, tm, where, read = gather(args.folder)
    if not tl:
        print(f"no per-test coverage under {args.folder}: was coverage.sh run with PER_TEST=1 (generateTestReferences)?")
        return 1
    results = args.results
    if results is None:
        results = glob.glob(os.path.join(args.folder, "EditMode.xml")) + glob.glob(os.path.join(args.folder, "PlayMode.xml"))
    durations, passed = read_durations(results)
    add_untouched(tl, tm, passed)
    a, _ = report(args.folder, tl, tm, where, read, durations, args.top, os.path.abspath(args.out))
    print(f"{len(tl)} tests; identical groups {len(a['identical'])}, covered by one other {len(a['subsumed'])}, "
          f"by several {len(a['shared'])}, no game code {len(a['no_code'])}")
    print(f"WROTE {os.path.abspath(args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
