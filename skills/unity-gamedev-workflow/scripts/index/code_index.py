#!/usr/bin/env python3
"""
tools/index/code_index.py [--out docs/generated/code-index.md] [--private]
The project's code at the level of types and members, for an agent that needs to know where something is without reading the
files: every class, struct, interface and enum under the code roots, by folder and file, with its methods, properties, fields
and events and the first sentence of each one's /// summary. Re-run it after code changes; it's made, not written, so it never
goes stale by hand. Private members are left out (they're found from their public neighbours) unless --private; Unity's own
messages (Awake, Update...) always are. A plain line scan, not a C# parser: a declaration split oddly over lines may come out
short, never wrong about where it lives.

Settings (env var, else kit.config.json, else the default):
  KIT_CODE_ROOTS      ';'-separated code folders to index.         default <Unity project>/Assets/Scripts
  KIT_TEST_ROOTS      ';'-separated test folders, searched for the test classes that name each type (EditMode ones first).
                                                                    default <Unity project>/Assets/Tests
  KIT_GENERATED_DIR   where the output goes, under the repo root.   default docs/generated
  UNITY_PROJECT       the Unity project folder.                     default: found from ProjectSettings/ProjectVersion.txt
A relative root is taken from the repo root (the folder above tools/).
"""
import argparse
import os
import re
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

REPO = os.path.dirname(_d)  # tools/kitconfig.py -> the repo root above tools/


def project_dir():
    return kitconfig.find_unity_project(REPO) or REPO


def roots(key, default_rel):
    """The folders a ';'-separated setting names (relative ones from the repo root), else the project's default one."""
    raw = kitconfig.get(key)
    if raw:
        out = [r.strip() for r in raw.split(";") if r.strip()]
        return [r if os.path.isabs(r) else os.path.abspath(os.path.join(REPO, r)) for r in out]
    return [os.path.join(project_dir(), *default_rel.split("/"))]


def code_roots():
    return roots("KIT_CODE_ROOTS", "Assets/Scripts")


def test_roots():
    return roots("KIT_TEST_ROOTS", "Assets/Tests")


def generated_dir():
    return os.path.join(REPO, *kitconfig.get("KIT_GENERATED_DIR", "docs/generated").split("/"))


def repo_rel(path):
    return os.path.relpath(path, REPO).replace("\\", "/")


def cs_files(root):
    found = []
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in ("__pycache__", ".git")]
        found += [os.path.join(d, n) for n in names if n.endswith(".cs")]
    return found


MODS = r"(?:public|internal|protected|private|static|sealed|abstract|partial|readonly|override|virtual|async|extern|new|unsafe|const|volatile|ref)"
TYPE = re.compile(rf"^(\s*)((?:{MODS}\s+)*)(class|struct|interface|enum|record)\s+(\w+)")
# A member: modifiers, a type, a name, then ( for a method, { or => for a property, = or ; for a field. Constructors have no type.
MEMBER = re.compile(rf"^(\s*)((?:{MODS}\s+)+)(?:(event)\s+)?([\w<>\[\],\.\?: ()]+?\s+)?(@?\w+)\s*(<[^()]*?>)?\s*(\(|\{{|=>|=|;)")
CTOR = re.compile(rf"^\s*((?:{MODS}\s+)+)(\w+)\s*\(")
UNITY = {"Awake", "Start", "Update", "LateUpdate", "FixedUpdate", "OnEnable", "OnDisable", "OnDestroy", "OnGUI", "OnValidate",
         "Reset", "OnDrawGizmos", "OnDrawGizmosSelected", "OnTriggerEnter", "OnTriggerExit", "OnTriggerStay", "OnCollisionEnter",
         "OnCollisionExit", "OnCollisionStay", "OnApplicationQuit", "OnApplicationFocus", "OnAnimatorIK", "OnAnimatorMove",
         "OnBecameVisible", "OnBecameInvisible", "OnRenderObject", "OnControllerColliderHit"}
KEYWORDS = {"if", "for", "foreach", "while", "switch", "return", "using", "lock", "catch", "else", "new", "throw", "case", "get",
            "set", "add", "remove", "where", "nameof", "typeof", "default", "fixed"}


def summary(doc):
    text = " ".join(doc)
    m = re.search(r"<summary>(.*?)(</summary>|$)", text, re.S)
    text = m.group(1) if m else text
    text = re.sub(r'<(?:see|seealso)\s+(?:cref|langword|href)="([^"]*)"\s*/>', lambda g: g.group(1).split(".")[-1], text)
    text = re.sub(r"<paramref name=\"(\w+)\"\s*/>", r"\1", text)
    text = re.sub(r"</?\w+[^>]*>", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    cut = re.search(r"(?<=[a-z0-9\)\"'])\.(\s|$)", text)
    if cut and cut.start() > 20:
        text = text[:cut.start() + 1]
    return text[:160] + ("…" if len(text) > 160 else "")


def params(lines, i, start):
    """The parameter list from the ( at lines[i][start], over as many lines as it takes (up to 6)."""
    out, depth = [], 0
    for k in range(i, min(i + 6, len(lines))):
        s = lines[k][start:] if k == i else lines[k].strip()
        for ch in s:
            out.append(ch)
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return re.sub(r"\s+", " ", "".join(out))
        out.append(" ")
    return re.sub(r"\s+", " ", "".join(out)).strip() + "…)"


def scan(path, private):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        lines = f.read().splitlines()
    types, stack, doc = [], [], []  # stack: (indent, type entry)
    namespace = ""
    for i, line in enumerate(lines):
        s = line.strip()
        ns = re.match(r"namespace\s+([\w.]+)", s)
        if ns:
            namespace = ns.group(1)
            doc = []
            continue
        if s.startswith("///"):
            doc.append(s[3:].strip())
            continue
        if s.startswith("[") or not s or s.startswith("//") or s.startswith("#"):
            if not (s.startswith("[") or not s):
                doc = []
            continue
        indent = len(line) - len(line.lstrip())
        while stack and indent <= stack[-1][0] and not s.startswith("{") and not s.startswith("}"):
            stack.pop()
        t = TYPE.match(line)
        if t and "(" not in line.split(t.group(4))[0]:
            mods = t.group(2)
            if "private" in mods and not private and stack:
                # Kept on the stack, hidden, so its members aren't taken for the outer type's.
                stack.append((indent, {"name": t.group(4), "entry": None}))
                doc = []
                continue
            outer = ".".join(e["name"] for _, e in stack)
            # Internal: said so, or a top-level type with no access word (C#'s default). A test can't reach it.
            internal = "internal" in mods or (not stack and not re.search(r"public|protected|private", mods))
            entry = {"kind": t.group(3), "name": (outer + "." if outer else "") + t.group(4), "doc": summary(doc), "line": i + 1,
                     "members": [], "ns": namespace, "internal": internal}
            types.append(entry)
            stack.append((indent, {"name": t.group(4), "entry": entry}))
            doc = []
            continue
        m = MEMBER.match(line)
        if not m:
            # A property whose getter's block starts on the next line: `public Vector3 Site` then `{`.
            nxt = next((l.strip() for l in lines[i + 1:i + 3] if l.strip()), "")
            if nxt.startswith("{") and re.search(r"\w$", s):
                m = MEMBER.match(line + " {")
        c = CTOR.match(line)
        if c and stack and stack[-1][1]["entry"] is not None and c.group(2) == stack[-1][1]["name"]:
            owner = stack[-1][1]["entry"]
            if private or re.search(r"public|internal|protected", c.group(1)):
                owner["members"].append({"kind": "ctor", "sig": c.group(2) + params(lines, i, line.index("(", c.end(2))), "type": "",
                                         "static": "", "doc": summary(doc), "line": i + 1})
            doc = []
            continue
        if m and stack:
            mods, event, typ, name, generic, opener = m.group(2), m.group(3), (m.group(4) or "").strip(), m.group(5), m.group(6) or "", m.group(7)
            owner = stack[-1][1]["entry"]
            if owner is None:
                doc = []
                continue
            visible = private or not ("private" in mods or not re.search(r"public|internal|protected", mods))
            if name in KEYWORDS or typ in KEYWORDS or (opener == "(" and name in UNITY) or not visible:
                doc = []
                continue
            if opener == "(":
                sig = name + generic + params(lines, i, line.index("(", m.start(7)))
                kind = "ctor" if not typ or name == owner["name"].split(".")[-1] else "method"
            else:
                sig = name
                kind = "event" if event else ("const" if "const" in mods else ("prop" if opener in ("{", "=>") else "field"))
            static = "static " if "static" in mods and kind != "const" else ""
            names = [sig]
            if kind in ("field", "const", "event"):
                # Several declared together (`public Vector3 Entry, StepsOut, Wake;`, `const float A = 1f, B = 2f;`): one
                # entry each, with the type alone.
                parts = split_top(typ)
                if len(parts) > 1 or (parts and len(parts[0].split()) > 1 and parts[0].split()[-1][:1].isupper() and "<" not in parts[0].split()[-1]):
                    first = parts[0].split()
                    if len(first) > 1:
                        typ = " ".join(first[:-1])
                        names = [first[-1]] + [p.strip() for p in parts[1:] if p.strip()] + names
                if opener == "=":
                    rest = line[m.end(7):]
                    names += [p.split("=")[0].strip() for p in split_top(rest)[1:] if re.match(r"\s*\w+\s*=", p)]
            for nm in names:
                owner["members"].append({"kind": kind, "sig": nm, "type": typ if kind not in ("ctor",) else "", "static": static,
                                         "doc": summary(doc), "line": i + 1})
        doc = []
    return types


def split_top(s):
    """s split at the commas outside (), <>, [] and quotes."""
    out, depth, cur, quote = [], 0, "", None
    for ch in s:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "(<[{":
            depth += 1
        elif ch in ")>]}":
            depth -= 1
        elif ch == "," and depth == 0:
            out.append(cur)
            cur = ""
            continue
        elif ch == ";" and depth == 0:
            break
        cur += ch
    out.append(cur)
    return [p for p in out if p.strip()]


def tests_naming():
    """Type name -> the test classes (file names) that name it, EditMode first."""
    found = {}
    paths = []
    for root in test_roots():
        paths += cs_files(root)
    paths.sort(key=lambda p: ("PlayMode" in p, p))
    for path in paths:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            words = set(re.findall(r"\b[A-Z]\w+\b", f.read()))
        for w in words:
            found.setdefault(w, []).append(os.path.basename(path)[:-3])
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(generated_dir(), "code-index.md"))
    ap.add_argument("--private", action="store_true")
    a = ap.parse_args()
    croots = code_roots()
    files = []  # (root, path, rel-to-root, display rel)
    for root in croots:
        for p in cs_files(root):
            rel = os.path.relpath(p, root).replace("\\", "/")
            shown = rel if len(croots) == 1 else os.path.basename(root.rstrip("/\\")) + "/" + rel
            files.append((root, p, rel, shown))
    files.sort(key=lambda t: t[3].lower())
    tests = tests_naming()
    where = ", ".join("`" + repo_rel(r) + "`" for r in croots)
    out = ["# Code index", "",
           f"*Made by `python tools/index/code_index.py`; don't edit by hand, re-run it. Every type under {where}"
           " and its non-private members, with the first sentence of each `///` summary (cut: open the file for the rest). Search"
           " it rather than reading it through: `grep -n \"class Inventory\" docs/generated/code-index.md` finds a type, `grep -n \"AddItem(\"` a"
           " method. Each type says its namespace, whether it's internal (a test can't"
           " reach it), and the test classes that name it (read them before changing it). `path:line` opens the declaration.*", ""]
    folder, count_t, count_m = None, 0, 0
    for root, path, rel, shown in files:
        top = shown.split("/")[0] if "/" in shown else "(root)"
        if top != folder:
            folder = top
            out += ["", f"## {folder}", ""]
        types = scan(path, a.private)
        out.append(f"### `{shown}`")
        for t in types:
            count_t += 1
            ns = f"{t['ns'] or 'global'}" + (", internal" if t["internal"] else "")
            head = f"- **{t['kind']} {t['name']}** ({ns}; {repo_rel(path)}:{t['line']})"
            out.append(head + (f": {t['doc']}" if t["doc"] else ""))
            simple = t["name"].split(".")[-1]
            named = tests.get(simple, [])
            if named and len(simple) >= 4:
                out.append("  - tests: " + ", ".join(named[:8]) + (f" and {len(named) - 8} more" if len(named) > 8 else ""))
            for m in t["members"]:
                count_m += 1
                typ = f" → `{m['type']}`" if m["type"] and m["kind"] in ("method", "prop", "field", "event", "const") else ""
                tag = "" if m["kind"] == "method" else f"{m['kind']} "
                out.append(f"  - {tag}{m['static']}`{m['sig']}`{typ} :{m['line']}" + (f": {m['doc']}" if m["doc"] else ""))
        out.append("")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print(f"{len(files)} files, {count_t} types, {count_m} members -> {repo_rel(a.out)} ({os.path.getsize(a.out) // 1024} KB)")


if __name__ == "__main__":
    sys.exit(main())
