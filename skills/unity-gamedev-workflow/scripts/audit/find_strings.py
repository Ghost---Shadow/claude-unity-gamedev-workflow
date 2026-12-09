"""Dumps every string literal in a project's C# (not Editor) and sorts them, so player-readable text that doesn't go through the
localisation call can be found and moved there, and string-typed logic can be found and made enums.

Needs: Python 3.8+. A line scan, not a parser; run from the repository root.
    python find_strings.py                 # a summary
    python find_strings.py --csv OUT.csv   # every literal: file,line,kind,text,code
Settings (kitconfig: environment, then kit.config.json): KIT_CODE_ROOTS  the code folders, the first is scanned (default <Unity project>/Assets/Scripts)
                        KIT_LOC_API    regex for the localisation call whose argument is a key (default: Loc\\.(Get|Has|Format|Or))
                        KIT_DEV_ONLY   regex of paths whose text only developers read (default: /Editor/|/Tests/|Console|Telemetry)

Kinds:
  key        the argument of the localisation call (already translated)
  dev        Debug.Log*, exceptions, asserts, console help, [Tooltip]/[Header], nameof
  path       Resources/asset paths, file names, URLs
  shader     shader/material property names (_Name), shader names (HDRP/...)
  object     names given to or looked up on GameObjects (new GameObject("x"), Find("x"), .name ==, AddComponent)
  ident      single tokens with no spaces (ids, flags, save keys, animator params, cue names): logic, not text
  player     likely player-facing: words with spaces, sentence punctuation, or text set on UI (.text =, Label, Say...)
  short      a lone word that may be player-facing (e.g. "Hull") on a line that sets UI or draws GUI
"""
import csv
import os
import re
import sys
from collections import Counter, defaultdict

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

ROOT = os.getcwd()
SCRIPTS = kitconfig.code_root(ROOT)
LIT = re.compile(r'(\$@|@\$|\$|@)?"((?:[^"\\\n]|\\.|"")*)"')
UI_HINT = re.compile(r"\.text\s*[+]?=|GUI\.|GUILayout\.|Label|Button\(|Say\(|Message|Banner|Toast|Tell\(|Show\(|Prompt|Title|Hint|Subtitle|Caption|NewLabel|Announce|Notice|Card|Line\(|Speak|Bark|InteractionPrompt|Description|Step\(")
DEV = re.compile(r"Debug\.(Log|LogWarning|LogError|Assert)|throw new|Exception\(|Assert\.|Register\(|\[Tooltip|\[Header|\[ContextMenu|\[MenuItem|nameof\(|Profiler|ProfilerMarker|Conditional")
KEY = re.compile(kitconfig.get("KIT_LOC_API", r"Loc\.(Get|Has|Format|Or)") + r"\s*\(\s*$")
OBJ = re.compile(r"new GameObject\(\s*$|\.Find\(\s*$|FindChild|\.name\s*==\s*$|\.name\s*=\s*$|CompareTag\(\s*$|StartsWith\(\s*$|EndsWith\(\s*$|Contains\(\s*$|\.tag\s*==\s*$")
PATHISH = re.compile(r"^[\w\-]+(/[\w\-\.\[\]]+)+$|\.(png|wav|ogg|json|csv|txt|fbx|blend|mat|prefab|asset|unity|exe|dll)$|^https?://|^Assets/")
# Developer-only code: nobody but the team reads its text (a console, telemetry, tuning tools, tests).
DEV_ONLY = re.compile(kitconfig.get("KIT_DEV_ONLY", r"/Editor/|/Tests/|Console|Telemetry"))
SHADER = re.compile(r"^_[A-Z][A-Za-z0-9_]*$|^(HDRP|Hidden|Shader Graphs|Universal Render Pipeline|Sprites|UI|Unlit|Standard|Legacy Shaders)/")

def classify(text, before, line, rel=""):
    if not text.strip(): return "empty"
    if DEV_ONLY.search(rel): return "devfile"
    if KEY.search(before): return "key"
    if DEV.search(line): return "dev"
    if SHADER.search(text): return "shader"
    if PATHISH.search(text): return "path"
    if OBJ.search(before): return "object"
    words = re.findall(r"[A-Za-z]{2,}", text)
    spaced = " " in text.strip() and len(words) >= 2
    if spaced or re.search(r"[.!?…:]\s*$", text) and words:
        return "player" if words else "ident"
    if re.fullmatch(r"[\w.\-:#/+]*", text):
        return "short" if words and UI_HINT.search(line) and re.search(r"[A-Za-z]{3,}", text) else "ident"
    return "player" if words and UI_HINT.search(line) else "ident"

def main():
    rows = []
    for dirpath, dirs, files in os.walk(SCRIPTS):
        if os.sep + "Editor" in dirpath + os.sep: continue
        for fn in files:
            if not fn.endswith(".cs"): continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, ROOT).replace("\\", "/")
            for n, line in enumerate(open(path, encoding="utf-8-sig", errors="replace"), 1):
                code = line.split("//")[0] if '"' not in line.split("//")[0][:0] else line
                s = line.lstrip()
                if s.startswith("//") or s.startswith("///") or s.startswith("*"): continue
                for m in LIT.finditer(line):
                    text = m.group(2)
                    kind = classify(text, line[:m.start()], line, rel)
                    rows.append((rel, n, kind, text, line.strip()[:200]))
    by_kind = Counter(r[2] for r in rows)
    print("literals by kind:", dict(by_kind.most_common()))
    per_file = defaultdict(int)
    for r in rows:
        if r[2] in ("player", "short"): per_file[r[0]] += 1
    print(f"\nfiles with likely player-facing literals: {len(per_file)}; top 25:")
    for f, c in sorted(per_file.items(), key=lambda x: -x[1])[:25]:
        print(f"  {c:4d}  {f}")
    print("\nsome player-facing ones:")
    for r in [r for r in rows if r[2] == "player"][:25]:
        print(f"  {r[0]}:{r[1]}  {r[3][:80]!r}")
    if "--csv" in sys.argv:
        out = sys.argv[sys.argv.index("--csv") + 1]
        with open(out, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f); w.writerow(["file", "line", "kind", "text", "code"]); w.writerows(rows)
        print(f"\nwritten {len(rows)} rows -> {out}")

if __name__ == "__main__":
    main()
