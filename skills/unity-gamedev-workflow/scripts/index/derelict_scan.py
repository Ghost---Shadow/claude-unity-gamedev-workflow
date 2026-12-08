#!/usr/bin/env python3
"""
tools/index/derelict_scan.py [--out docs/generated/derelict.json]
The derelict-code sweep: every top-level type in the project's Assets with the files that name it outside its own (and whether
only tests do), whether it's a MonoBehaviour, on a scene/prefab/asset by its script's GUID, added by AddComponent<T>, or an
entry point (RuntimeInitializeOnLoadMethod, MenuItem, a test...); and, when a lines file is set, its keys that no code or data
names, a key built at runtime ("item.{id}", "count." + x) counted as read for its whole family. Read-only. Leads, not
verdicts: a type named only in its own file can still be live (an enum its class uses), and AddComponent<Qualified.Name> or
typeof(T) are missed. Writes JSON: {"types": [...], "unused_keys": [...], "prefixes": [...]}.

Settings (env var, else kit.config.json, else the default):
  UNITY_PROJECT       the Unity project folder; its Assets folder is scanned.   default: found from ProjectSettings/ProjectVersion.txt
  KIT_LINES_FILE      optional CSV of player-facing strings, first column the key (header row first), e.g. Assets/Resources/Text/en.csv.
                      Unset or missing: the unused-keys part is skipped. A relative path is taken from the repo root.
  KIT_GENERATED_DIR   where the JSON goes, under the repo root.                 default docs/generated
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

REPO = os.path.dirname(_d)  # tools/kitconfig.py -> the repo root above tools/
ROOT = Path(REPO)
PROJECT = kitconfig.find_unity_project(REPO)
if not PROJECT:
    sys.exit("derelict_scan: no Unity project found (ProjectSettings/ProjectVersion.txt); set UNITY_PROJECT")
ASSETS = Path(PROJECT) / "Assets"
_lines = kitconfig.get("KIT_LINES_FILE")
LINES_FILE = (Path(_lines) if os.path.isabs(_lines) else ROOT / _lines) if _lines else None
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(REPO, *kitconfig.get("KIT_GENERATED_DIR", "docs/generated").split("/"), "derelict.json"))
OUT = Path(ap.parse_args().out)


def rel(p):
    return str(p.relative_to(ROOT)).replace("\\", "/")


cs_files = list(ASSETS.rglob("*.cs"))
texts = {p: p.read_text(encoding="utf-8-sig", errors="replace") for p in cs_files}


def strip_comments(s):
    s = re.sub(r"/\*.*?\*/", " ", s, flags=re.S)
    s = re.sub(r"//[^\n]*", " ", s)
    return s


code = {p: strip_comments(t) for p, t in texts.items()}
tokens = {p: set(re.findall(r"\b[A-Za-z_]\w*\b", c)) for p, c in code.items()}

MODS = r"(?:(?:public|internal|private|protected|static|sealed|abstract|partial|readonly|unsafe|new|ref)\s+)*"
decl_re = re.compile(r"^([ \t]*)(?:\[[^\]\n]*\][ \t]*)*" + MODS + r"(class|struct|enum|interface|record)\s+([A-Za-z_]\w*)(?:<[^>\n]*>)?[ \t]*(?::[ \t]*([^{\n]+))?", re.M)

types = {}
for p, c in code.items():
    filescoped = re.search(r"^namespace\s+[\w.]+\s*;", c, re.M) is not None
    top = 0 if filescoped or not re.search(r"^namespace\b", c, re.M) else 4
    for m in decl_re.finditer(c):
        indent = len(m.group(1).expandtabs(4))
        name = m.group(3)
        t = types.setdefault(name, {"files": set(), "kind": m.group(2), "bases": set(), "nested": True})
        t["files"].add(p)
        if m.group(4):
            for b in re.split(r"[,\s]+", m.group(4)):
                b = re.sub(r"<.*", "", b).strip().split(".")[-1]
                if b and b != "where":
                    t["bases"].add(b)
        if indent <= top:
            t["nested"] = False

mb = {"MonoBehaviour", "NetworkBehaviour", "UIBehaviour", "StateMachineBehaviour", "Graphic", "MaskableGraphic", "BaseMeshEffect"}
changed = True
while changed:
    changed = False
    for n, t in types.items():
        if n not in mb and t["bases"] & mb:
            mb.add(n)
            changed = True

guid_of = {}
for p in cs_files:
    meta = Path(str(p) + ".meta")
    if meta.exists():
        m = re.search(r"guid:\s*([0-9a-f]{32})", meta.read_text(errors="replace"))
        if m:
            guid_of[p] = m.group(1)
used_guids = set()
for ext in ("*.unity", "*.prefab", "*.asset", "*.controller", "*.playable", "*.mat", "*.anim"):
    for f in ASSETS.rglob(ext):
        try:
            with open(f, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if "guid" in line:
                        for g in re.findall(r"guid:\s*([0-9a-f]{32})", line):
                            used_guids.add(g)
        except Exception:
            pass

entry_attr = re.compile(r"\[(RuntimeInitializeOnLoadMethod|MenuItem|InitializeOnLoad|InitializeOnLoadMethod|Test|UnityTest|TestFixture|CustomEditor|DidReloadScripts|PostProcessBuild|ContextMenu|CreateAssetMenu|SetUpFixture|OnOpenAsset|CustomPropertyDrawer)\b")

rows = []
for n, t in sorted(types.items()):
    if t["nested"]:
        continue
    own = t["files"]
    refs = [p for p in code if p not in own and n in tokens[p]]
    rows.append({"name": n, "kind": t["kind"], "files": [rel(p) for p in own], "mb": n in mb, "refs": len(refs),
                 "ref_files": [rel(p) for p in refs[:8]],
                 "ref_only_tests": bool(refs) and all("/Tests/" in rel(p) for p in refs),
                 "entry": any(entry_attr.search(code[p]) for p in own),
                 "in_scene": any(guid_of.get(p) in used_guids for p in own if p.stem == n),
                 "added": any(re.search(r"AddComponent<\s*" + re.escape(n) + r"\s*>", code[p]) for p in code),
                 "editor": any("/Editor/" in rel(p) for p in own), "tests": any("/Tests/" in rel(p) for p in own)})

if LINES_FILE is not None and LINES_FILE.is_file():
    en = LINES_FILE.read_text(encoding="utf-8-sig")
    keys = re.findall(r"^([A-Za-z0-9_][A-Za-z0-9_.\-]*),", en, flags=re.M)[1:]
    literals = set()
    for t in texts.values():
        for m in re.finditer(r"\"((?:[^\"\\n]|\.)*)\"", t):
            literals.add(m.group(1))
    for ext in ("*.json", "*.txt", "*.asset", "*.prefab"):
        for f in ASSETS.rglob(ext):
            if f.resolve() == LINES_FILE.resolve():
                continue
            try:
                data = f.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            for m in re.finditer(r"\b[a-z][a-z0-9_]*\.[A-Za-z0-9_]+\b", data):
                literals.add(m.group(0))
    prefixes = set()
    key_head = re.compile(r"^([a-z][a-z0-9_]*\.[A-Za-z0-9_]*)")
    for lit in literals:
        m = key_head.match(lit)
        if not m:
            continue
        rest = lit[len(m.group(1)):]
        if rest.startswith("{") or (rest == "" and (lit.endswith("_") or lit.endswith("."))):
            prefixes.add(m.group(1))
    unused = [k for k in keys if k not in literals and not any(k.startswith(pf) for pf in prefixes)]
else:
    unused, prefixes = [], set()
    print("(no KIT_LINES_FILE: unused-keys part skipped)")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps({"types": rows, "unused_keys": unused, "prefixes": sorted(prefixes)}, indent=1), encoding="utf-8")
print("types", len(rows), "unused keys", len(unused), "prefixes", len(prefixes), "->", rel(OUT) if str(OUT).startswith(str(ROOT)) else OUT)
