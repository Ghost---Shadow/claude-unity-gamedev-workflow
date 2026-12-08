#!/usr/bin/env python3
"""
tools/index/playmode_index.py [--tier <tier>] [--out docs/generated/playmode-tests.md]
The PlayMode tests mapped and put in tiers, so a run tests what a change can break and no more (a full suite can take hours). Each
class: what it checks (its summary), its scene (the one it loads, a scene attribute on it, or the main scene), its tests, the
systems it reaches (its `using <RootNamespace>.*` lines), and its measured time and flaky tests from every past run's results in
$KIT_TEST_OUT/*_play.xml. Writes docs/generated/playmode-tests.md; with --tier, prints that tier's filter for tools/unity/test.sh
instead: `bash tools/unity/test.sh <tag> "$(python tools/index/playmode_index.py --tier smoke)" ""`.
Tiers: single (by hand: a test's full name, no tool needed), smoke (before a playtest build), changed:<rev range> (a todo block or a
merge: the classes that name the changed scripts' types), wide:<rev range>, system:<Name> (a broad change to one system), nightly
(everything but the probes), pictures (every class that takes pictures), probes (tools that measure, only when asked). Picture
tests are in every tier like any other class, not a tier of their own: otherwise the game is built blind. A run that took pictures
isn't done till they've been looked at, full size.

Settings (env var, else kit.config.json, else the default):
  KIT_PLAYMODE_ROOT      folder of the PlayMode test files.                 default <first KIT_TEST_ROOTS entry>/PlayMode
  KIT_TEST_ROOTS         ';'-separated test folders.                        default <Unity project>/Assets/Tests
  KIT_TEST_OUT           folder of past results (*_play.xml).               default <OS temp dir>/kit-tests
  KIT_ROOT_NAMESPACE     namespace whose sub-namespaces count as systems.   default KIT_ASSEMBLY_PREFIX, else KIT_PROJECT_NAME, else the project folder name
  KIT_SMOKE_CLASSES      ','-separated class names of the smoke tier; classes with [Category("Smoke")] join them.   default none
  KIT_SCENE_ATTRS        ','-separated attribute names that say which scene/size of scene a test or class runs in, e.g. Small,Large.   default none
  KIT_SHARED_FIXTURES    ','-separated base classes whose scene is the main scene (a LoadScene call in such a class is not its own).   default none
  KIT_MAIN_SCENE         the main scene's path; its file name is the label of a test with no other scene.   default label "Main"
  KIT_PICTURE_MARKERS    ','-separated words; a class whose name holds one takes pictures.   default Shot,Screenshot
  KIT_PROBE_MARKER       a class whose name holds this is a probe (measures and prints; no tier but "probes" runs it).   default Probe
  KIT_PICTURES_DIR       where the picture tests put their pictures, to read after a run.   default <OS temp dir>/kit-pictures
  KIT_NEAR_USES          a class naming a changed script's type this often is "near" it.   default 3
  KIT_FLAKY_FLIPS        pass/fail flips across past runs that make a test flaky.   default 3
  KIT_UNMEASURED_S       seconds assumed for a test never timed when its class has no timed test.   default 10
  KIT_TIER_IGNORE_FOLDERS ','-separated code folder names that say nothing about which tests to run.   default Editor,Core,Common
  KIT_CODE_ROOTS         code folders, to tell a changed script from other files.   default <Unity project>/Assets/Scripts
  KIT_GENERATED_DIR      output folder under the repo root.                 default docs/generated
  KIT_GIT_TIMEOUT_S      seconds the `git diff` of a changed:/wide: tier may take.   default 300
"""
import argparse
import glob
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import code_index  # noqa: E402

REPO = code_index.REPO


def csv(key, default=""):
    return [x.strip() for x in kitconfig.get(key, default).split(",") if x.strip()]


_proj = code_index.project_dir()
TESTS = kitconfig.get("KIT_PLAYMODE_ROOT") or os.path.join(code_index.test_roots()[0], "PlayMode")
if not os.path.isabs(TESTS):
    TESTS = os.path.join(REPO, TESTS)
RESULTS = kitconfig.get("KIT_TEST_OUT") or os.path.join(tempfile.gettempdir(), "kit-tests")
ROOT_NS = (kitconfig.get("KIT_ROOT_NAMESPACE") or kitconfig.get("KIT_ASSEMBLY_PREFIX") or kitconfig.get("KIT_PROJECT_NAME")
           or os.path.basename(_proj.rstrip("/\\")))
SCENES = tuple(csv("KIT_SCENE_ATTRS"))
SHARED_FIXTURES = csv("KIT_SHARED_FIXTURES")
_main = kitconfig.get("KIT_MAIN_SCENE")
MAIN_LABEL = os.path.splitext(os.path.basename(_main))[0] if _main else "Main"
PICTURE_MARKERS = csv("KIT_PICTURE_MARKERS", "Shot,Screenshot")
PROBE_MARKER = kitconfig.get("KIT_PROBE_MARKER", "Probe")
PICTURES = kitconfig.get("KIT_PICTURES_DIR") or os.path.join(tempfile.gettempdir(), "kit-pictures")
NEAR_USES = kitconfig.get_int("KIT_NEAR_USES", 3)  # a class that names a changed script's type this often is about it, not passing through it
FLAKY_FLIPS = kitconfig.get_int("KIT_FLAKY_FLIPS", 3)
UNMEASURED_S = kitconfig.get_float("KIT_UNMEASURED_S", 10)
GIT_TIMEOUT_S = kitconfig.get_int("KIT_GIT_TIMEOUT_S", 300)
IGNORE_FOLDERS = set(csv("KIT_TIER_IGNORE_FOLDERS", "Editor,Core,Common"))
# Before a playtest build: one class for each loop a player meets in the first hour, the quickest that covers it. Picked by hand
# from the measured times in the generated doc, or marked [Category("Smoke")]; keep it short.
SMOKE = csv("KIT_SMOKE_CLASSES")
SMOKE_CATEGORY = re.compile(r'Category\(\s*"Smoke"\s*\)')


def parse_tests():
    classes = {}
    for path in sorted(glob.glob(os.path.join(TESTS, "*.cs"))):
        text = open(path, encoding="utf-8-sig", errors="replace").read()
        lines = text.splitlines()
        nsm = re.search(r"^namespace\s+([\w.]+)", text, re.M)
        namespace = nsm.group(1) if nsm else ""
        usings = sorted({m.group(1) for m in re.finditer(r"^using " + re.escape(ROOT_NS) + r"\.(\w+)", text, re.M)})
        doc, attrs, current = [], [], None
        for i, line in enumerate(lines):
            s = line.strip()
            if s.startswith("///"):
                doc.append(s[3:].strip())
                continue
            if s.startswith("["):
                attrs += re.findall(r"\[?\s*(\w+)(?:\([^)]*\))?\s*[,\]]", s)
                continue
            m = re.match(r"(?:public|internal)\s+(?:sealed\s+|abstract\s+)*class\s+(\w+)", s)
            if m:
                abstract = "abstract" in s
                summary = re.sub(r"<see cref=\"([^\"]*)\"\s*/>", lambda g: g.group(1).split(".")[-1], " ".join(doc))
                summary = re.sub(r"</?\w+[^>]*>", "", summary)
                summary = re.sub(r"\s*\((?:[^()]|\([^()]*\))*?(?:playtest|todo|the user|20\d\d-)(?:[^()]|\([^()]*\))*\)", "", summary)
                summary = re.sub(r"\s+", " ", summary).strip()
                cut = re.search(r"(?<=[a-z0-9\)\"'])\.(\s|$)", summary)
                if cut and cut.start() > 8:
                    summary = summary[:cut.start() + 1]
                if len(summary) > 160:
                    summary = summary[:157].rsplit(" ", 1)[0] + "…"
                current = None if abstract or "Attribute" in s else m.group(1)
                if current:
                    own = None
                    shared = any(re.search(r"class\s+\w+\s*:\s*(?:[\w.]+\s*,\s*)*" + re.escape(b) + r"\b", s) for b in SHARED_FIXTURES)
                    if not shared:
                        m2 = re.search(r'LoadScene\(\s*"([^"]+)"', text)
                        own = m2.group(1).split("/")[-1] if m2 else None
                    classes[current] = {"file": os.path.basename(path), "summary": summary, "attrs": set(attrs), "tests": {},
                                        "usings": usings, "own": own, "text": text, "ns": namespace,
                                        "smoke": bool(SMOKE_CATEGORY.search(text))}
                doc, attrs = [], []
                continue
            m = re.match(r"public\s+(?:IEnumerator|void|async\s+Task)\s+(\w+)\s*\(", s)
            if m and current and ("Test" in attrs or "UnityTest" in attrs or any(a.startswith("TestCase") for a in attrs)):
                classes[current]["tests"][m.group(1)] = set(attrs)
            if s and not s.startswith("//"):
                doc, attrs = ([], []) if not s.startswith("[") else (doc, attrs)
    return classes


def full(c, name):
    """A class's NUnit full name: its namespace and its name."""
    return (c["ns"] + "." if c["ns"] else "") + name


def parse_results():
    """fullname -> list of (mtime, result, seconds), oldest first."""
    seen = {}
    for path in sorted(glob.glob(os.path.join(RESULTS, "*_play.xml")), key=os.path.getmtime):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        t = os.path.getmtime(path)
        for tc in root.iter("test-case"):
            name = tc.get("fullname") or ""
            name = re.sub(r"\(.*\)$", "", name)
            seen.setdefault(name, []).append((t, tc.get("result"), float(tc.get("duration") or 0)))
    return seen


def scene_of(cls, test_attrs):
    """The scene a test runs in: the class's own LoadScene, else one a scene attribute names (the test's, then the class's), else the main scene."""
    if cls.get("own"):
        return cls["own"]
    for s in SCENES:
        if s in test_attrs or s in cls["attrs"]:
            return s
    return MAIN_LABEL


def summarise(classes, results):
    rows = []
    for name, c in classes.items():
        explicit_class = "Explicit" in c["attrs"]
        secs, measured, flaky, failing, scenes, explicit = 0.0, 0, [], [], {}, 0
        for t, attrs in c["tests"].items():
            if explicit_class or "Explicit" in attrs:
                explicit += 1
            sc = scene_of(c, attrs)
            scenes[sc] = scenes.get(sc, 0) + 1
            runs = results.get(full(c, name) + "." + t, [])
            if runs:
                measured += 1
                secs += runs[-1][2]
                # Flaky: flipped between passing and failing FLAKY_FLIPS times or more (a test that failed and was then fixed
                # flips once; a regression and its fix, twice).
                seq = [r == "Passed" for _, r, _ in runs if r not in ("Skipped", "Inconclusive")]
                if sum(1 for a, b in zip(seq, seq[1:]) if a != b) >= FLAKY_FLIPS:
                    flaky.append(t)
                if runs[-1][1] not in ("Passed", "Skipped"):
                    failing.append(t)
        n = len(c["tests"])
        # A probe measures and prints (a tool, not a check): the only kind left out of the tiers. Pictures are checks.
        probe = PROBE_MARKER in name
        pictures = any(w in name for w in PICTURE_MARKERS) or "ScreenCapture." in c["text"]
        rows.append({"name": name, **c, "n": n, "explicit": explicit, "secs": secs, "measured": measured, "flaky": flaky,
                     "failing": failing, "scenes": scenes, "probe": probe, "pictures": pictures,
                     "explicit_class": probe})
    return sorted(rows, key=lambda r: r["name"].lower())


def est(r):
    """Seconds for the class: measured, plus the class's mean (or 10 s) for each unmeasured test."""
    if r["n"] == 0:
        return 0
    mean = r["secs"] / r["measured"] if r["measured"] else UNMEASURED_S
    return r["secs"] + mean * (r["n"] - r["measured"])


def fmt(secs):
    return f"{secs / 60:.1f} min" if secs >= 90 else f"{secs:.0f} s"


def changed_classes(rows, rev, wide):
    """Test classes for the scripts changed in <rev> (a range like main..branch, or one commit), and the test files changed
    there. Near: a class whose name holds the script's name or its folder's (Inventory, Combat), or that names its type at least
    NEAR_USES times. Wide: any class that names it at all. [Explicit] classes are left out."""
    import subprocess
    rng = rev if ".." in rev else f"{rev}^..{rev}"
    diff = subprocess.run(["git", "diff", "-U0", rng, "--", "*.cs"], cwd=REPO, capture_output=True, text=True, timeout=GIT_TIMEOUT_S,
                          encoding="utf-8", errors="replace").stdout
    # A file whose changed lines are all comments or blank (the purpose lines, a reworded summary) can't break a test.
    files, current, code = [], None, False
    for line in diff.splitlines() + ["diff --git end"]:
        if line.startswith("diff --git"):
            if current and code:
                files.append(current)
            current, code = None, False
        elif line.startswith("+++ b/"):
            current = line[6:]
        elif line[:1] in "+-" and not line.startswith(("+++", "---")):
            body = line[1:].strip()
            if body and not body.startswith("//"):
                code = True
    code_prefixes = [code_index.repo_rel(c).rstrip("/") + "/" for c in code_index.code_roots()]
    play_prefix = code_index.repo_rel(TESTS).rstrip("/") + "/"
    types, words, direct = set(), set(), set()
    for f in files:
        if not f.endswith(".cs") or not os.path.exists(os.path.join(REPO, f)):
            continue
        if f.startswith(play_prefix):
            direct.add(os.path.basename(f))
            continue
        inside = next((c for c in code_prefixes if f.startswith(c)), None)
        if inside:
            # The file's own type (Combat.Duo.cs is Combat): nested and helper types have names too common to match on.
            stem = os.path.basename(f).split(".")[0]
            types.add(stem)
            words.add(stem)
            parts = f[len(inside):].split("/")[:-1]
            words.update(p for p in parts if p not in IGNORE_FOLDERS)
    pattern = re.compile(r"\b(" + "|".join(sorted(types, key=len, reverse=True)) + r")\b") if types else None
    out = []
    for r in rows:
        if r["explicit_class"] or not r["n"]:
            continue
        uses = len(pattern.findall(r["text"])) if pattern else 0
        named = any(w in r["name"] for w in words)
        if r["file"] in direct or named or uses >= (1 if wide else NEAR_USES):
            out.append(r["name"])
    return out


def is_smoke(r):
    return r["name"] in SMOKE or r["smoke"]


def filter_for(rows, tier):
    if tier == "smoke":
        names = [r["name"] for r in rows if is_smoke(r)]
    elif tier == "nightly":
        names = [r["name"] for r in rows if not r["explicit_class"] and r["n"]]
    elif tier == "probes":
        names = [r["name"] for r in rows if r["probe"]]
    elif tier == "pictures":
        names = [r["name"] for r in rows if r["pictures"] and not r["probe"]]
    elif tier.startswith("changed:"):
        names = changed_classes(rows, tier.split(":", 1)[1], wide=False)
    elif tier.startswith("wide:"):
        names = changed_classes(rows, tier.split(":", 1)[1], wide=True)
    elif tier.startswith("system:"):
        sysname = tier.split(":", 1)[1]
        names = [r["name"] for r in rows if sysname in r["usings"] and not r["explicit_class"] and r["n"]]
    else:
        sys.exit(f"unknown tier {tier}: smoke, changed:<range>, wide:<range>, system:<Name>, nightly, pictures, probes")
    return ";".join(full(classes_by_name[n], n) for n in names)


def write_doc(rows, out):
    total = sum(est(r) for r in rows if not r["explicit_class"])
    smoke = [r for r in rows if is_smoke(r)]
    systems = sorted({u for r in rows for u in r["usings"]})
    o = ["# PlayMode tests", "",
         "*Made by `python tools/index/playmode_index.py`: don't edit by hand, re-run it (after new tests, or after test runs, for fresh"
         f" times). Times are each test's latest run in `{RESULTS.replace(os.sep, '/')}/*_play.xml`; a test never run counts its class's mean.*", "",
         f"{len(rows)} classes, {sum(r['n'] for r in rows)} tests, about {fmt(total)} for everything but the probes,"
         f" {sum(1 for r in rows if r['pictures'] and not r['probe'])} of them taking pictures.", "",
         "**Pictures are checks, in every tier**, not a tier of their own: a game built without looking at its pictures is built blind,"
         f" and graphical bugs pile up. A run that took pictures isn't done till every new one in `{PICTURES.replace(os.sep, '/')}`"
         " (newer than the run's start) has been read at full size, one at a time, never as a contact sheet, against what the test's"
         " summary says should be there. Say in the report which pictures were looked at and what was wrong in them. No picture test"
         " is [Explicit]; only probes and timing tests are.", "",
         "## Tiers: what to run when", "",
         "| Tier | When | What | Time | Command |", "|---|---|---|---|---|",
         "| **Single** | After each fix | The test(s) for the box, by full name | seconds to minutes | `bash tools/unity/test.sh <tag> \"<Namespace>.<Class>.<Test>\" \"\"` |",
         f"| **Changed** | A todo block is done, or a branch is merged | For the scripts the range changed (comment-only changes skipped): classes named after the script or its folder, classes using its type {NEAR_USES}+ times, and changed test files | minutes to an hour | `bash tools/unity/test.sh <tag> \"$(python tools/index/playmode_index.py --tier changed:<from>..<to>)\" \"\"` (it prints the count and time first) |",
         "| **Wide** | Before a playtest build after a change to something many systems lean on | Every class that names a changed script's type at all | up to the nightly | `--tier wide:<from>..<to>` |",
         "| **System** | A broad rework of one system | Every class that `using`s that system, see below | varies | `--tier system:<Name>` |",
         f"| **Smoke** | Before a playtest build, and after a merge of several branches | {len(smoke)} classes: one per core loop, and the pictures a player sees first | ~{fmt(sum(est(r) for r in smoke))} | `--tier smoke` |",
         f"| **Nightly** | Overnight, at most once a day, and before a release build | Everything but the probes, pictures included | ~{fmt(total)} | `--tier nightly` |",
         "| **Pictures** | After a change to how anything looks, when Changed didn't pick its pictures | Every picture class | — | `--tier pictures` |",
         "| **Probes** | Only when asked | Tools that measure and print, not checks | — | `--tier probes` |",
         "", "Pass a tier's filter, never a bare pattern like the project's root namespace (that runs the probes too). A crash during the"
         " picture tests is a bug in the game to fix, not a reason to leave the pictures out. PlayMode runs go in a test copy of the"
         " project when the editor is open, one at a time.", "",
         "## Smoke", ""]
    for r in smoke:
        o.append(f"- `{r['name']}` ({r['n']} tests, {fmt(est(r))}): {r['summary']}")
    o += ["", "## By system", "", "Run a system's classes when a todo block in it is done. A class is listed under every system it reaches.", ""]
    for s in systems:
        rs = [r for r in rows if s in r["usings"] and not r["explicit_class"] and r["n"]]
        o.append(f"- **{s}** ({len(rs)} classes, ~{fmt(sum(est(r) for r in rs))}): " + ", ".join(f"`{r['name']}`" for r in rs))
    flaky = [r for r in rows if r["flaky"]]
    failing = [r for r in rows if r["failing"]]
    o += ["", "## Flaky and failing", "", "*Flaky: flipped between passing and failing three or more times across the runs on record; don't trust one"
          " result of these, and don't pick them for smoke. Failing: failed on its latest run (a fix since may not have been run).*", ""]
    for r in flaky:
        o.append(f"- flaky `{r['name']}`: " + ", ".join(r["flaky"]))
    for r in failing:
        o.append(f"- failing `{r['name']}`: " + ", ".join(r["failing"]))
    o += ["", "## Every class", "", "| Class | Scene | Tests | Time | Checks |", "|---|---|---|---|---|"]
    for r in rows:
        if not r["n"]:
            continue
        scene = ", ".join(f"{k} {v}" for k, v in sorted(r["scenes"].items(), key=lambda kv: -kv[1]))
        tests = f"{r['n']}" + (" pictures" if r["pictures"] else "") + (" probe" if r["probe"] else "")
        time = fmt(est(r)) + ("" if r["measured"] == r["n"] else f" ({r['measured']}/{r['n']} timed)")
        o.append(f"| `{r['name']}` | {scene} | {tests} | {time} | {r['summary'].replace('|', '/')} |")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(o) + "\n")
    print(f"{len(rows)} classes -> {code_index.repo_rel(out)}; nightly ~{fmt(total)}, smoke ~{fmt(sum(est(r) for r in smoke))}")


def main():
    global classes_by_name
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier")
    ap.add_argument("--out", default=os.path.join(code_index.generated_dir(), "playmode-tests.md"))
    a = ap.parse_args()
    classes_by_name = parse_tests()
    rows = summarise(classes_by_name, parse_results())
    missing = [s for s in SMOKE if s not in {r["name"] for r in rows}]
    if missing:
        print("smoke classes not found: " + ", ".join(missing), file=sys.stderr)
    if a.tier:
        f = filter_for(rows, a.tier)
        picked = [n for n in f.split(";") if n]
        short = {n.split(".")[-1] for n in picked}
        print(f"{a.tier}: {len(picked)} classes, ~{fmt(sum(est(r) for r in rows if r['name'] in short))}", file=sys.stderr)
        print(f)
    else:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        write_doc(rows, a.out)


classes_by_name = {}

if __name__ == "__main__":
    sys.exit(main())
