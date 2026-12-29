"""
The rules lint.py runs. Each takes a lint.Tree and gives a list of faults, empty when the rule holds. RULES at the bottom lists
them with what to do instead. These hold for any Unity project: add your own (a rule of yours needs its case in selftest.py).
"""
import os
import re

import allowed
import kitconfig

CODE = kitconfig.get("KIT_RUNTIME_DIR", "Scripts").strip("/\\")
TESTS = kitconfig.get("KIT_TESTS_DIR", "Tests").strip("/\\")
MAX_PURPOSE = 140  # one line of the onboarding map


def _name(path):
    return path.rsplit("/", 1)[-1]


def _scripts(tree):
    """(path from Assets, path from the code folder) of each game script."""
    return [(p, p[len(CODE) + 1:]) for p in tree.paths(CODE, ".cs")]


def _in_editor(rel):
    return rel.startswith("Editor/") or "/Editor/" in rel


# --- ?? on a Unity object ---

COALESCE = re.compile(r"GetComponent(InChildren|InParent)?<[\w.]+>\(\)\s*\?\?")
KINDS = ("Material|Texture|Texture2D|Texture3D|RenderTexture|Cubemap|Mesh|Shader|ComputeShader|Sprite|GameObject|Transform|"
         "AudioClip|AnimationClip|Font|PhysicsMaterial")
STATIC_KEPT = re.compile(r"\bstatic (?:" + KINDS + r") ([\w, ]+)[;=]")
TESTED = re.compile(r"(?<![\w.])(\w+) \?\?")


def unity_null(tree):
    """In the editor a missing component is a stand-in that == null calls null and ?? keeps; so is a destroyed thing in a static."""
    found = []
    for path, _ in _scripts(tree):
        lines = tree.lines(path)
        found += [f"{path}:{i + 1}: ?? after GetComponent" for i, line in enumerate(lines) if COALESCE.search(line)]
        kept = {name.strip() for m in STATIC_KEPT.finditer(tree.text(path)) for name in m.group(1).split(",")}
        for i, line in enumerate(lines):
            found += [f"{path}:{i + 1}: {line.strip()}" for m in TESTED.finditer(line) if m.group(1) in kept]
    return found


# --- an editor tool's scene searches ---

SEARCH = re.compile(r"(?:FindObjectsByType|FindObjectsOfTypeAll)(?:<(?:\w+\.)*(\w+)>|\((\w+)\))")


def steady_search(tree):
    """A tool that writes a scene or an asset in the order a scene search came gives a different file each run."""
    found, used = [], set()
    for path, rel in _scripts(tree):
        parts = rel.split("/")
        if not _in_editor(rel) or any(p in allowed.CHECK_ONLY_FOLDERS for p in parts):
            continue
        for i, line in enumerate(tree.lines(path)):
            for m in SEARCH.finditer(re.sub(r"//.*", "", line)):
                what = m.group(1) or m.group(2)
                may = next((a for a in allowed.STEADY_SEARCH if a[0] == _name(path) and a[1] in (what, "*")), None)
                if may:
                    used.add(may[:2])
                else:
                    found.append(f"{path}:{i + 1}: {line.strip()}")
    if tree.whole:
        found += [f"{f} {w}: allowed, but no longer there: take it out" for f, w, _ in allowed.STEADY_SEARCH if (f, w) not in used]
    return found


# --- purpose lines ---

def purpose_lines(tree):
    """Every script says what it's for on its first line: the line the onboarding map is made from."""
    head = "// Purpose:"
    found = []
    for path, _ in _scripts(tree):
        first = (tree.lines(path) or [""])[0].rstrip()
        said = first[len(head):].strip() if first.startswith(head) else ""
        if not said or len(said) > MAX_PURPOSE:
            found.append(path)
    return found


# --- numbers that change at every launch ---

HASHED = re.compile(r"(?<!override int )\bGetHashCode\(\)")


def stable_hash(tree):
    """GetHashCode and an object's id aren't promised to hold from one launch or machine to the next: never save, seed or sort by them."""
    found = []
    for path, _ in _scripts(tree):
        lines = tree.lines(path)
        found += [f"{path}:{i + 1}: sorts by an object's id" for i, line in enumerate(lines)
                  if re.search(r"Get(Instance|Entity)I[Dd]\(\)\.CompareTo", line)]
        if _name(path) not in allowed.GET_HASH_CODE:
            found += [f"{path}:{i + 1}: {line.strip()}" for i, line in enumerate(lines)
                      if HASHED.search(line) and not line.lstrip().startswith("//")]
    return found


# --- per-frame position writes ---

WRITE = re.compile(r"(\.position\s*(\+|-|\*)?=[^=])|(\.Translate\()|(\.SetPositionAndRotation)")
HEADER = re.compile(r"^\s*(?:(?:public|private|protected|internal|static|override|virtual|sealed|new|async|unsafe)\s+)*"
                    r"([\w<>\[\],\.\?]+)\s+(\w+)\s*\([^;{]*\)\s*(?:where [^{]*)?(?:\{.*)?$")
NOT_METHODS = ("if", "for", "while", "switch", "foreach", "return", "using", "else", "lock", "catch", "new ")
FRAMES = {"Update", "FixedUpdate", "LateUpdate", "OnAnimatorMove"}


def position_writes(lines):
    """(line, method, text) of each position write made in a per-frame method or a coroutine, the method found by brace depth."""
    hits, depth, stack, pending = [], 0, [], None
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("//"):
            continue
        m = HEADER.search(line)
        if m and not s.startswith(NOT_METHODS) and m.group(1) not in ("return", "new", "else"):
            pending = (m.group(2), m.group(1))
        opens, closes = line.count("{"), line.count("}")
        if pending and opens > 0:
            stack.append((pending[0], pending[1], depth))
            pending = None
        elif pending and s and s != "{" and not m and not s.startswith("{"):
            pending = None
        depth += opens - closes
        if stack and WRITE.search(line):
            name, returns, _ = stack[-1]
            if name in FRAMES or returns.startswith("IEnumerator"):
                hits.append((i + 1, name, s[:140]))
        while stack and depth <= stack[-1][2] and closes > 0:
            stack.pop()
    return hits


def body_mover(tree):
    """Writing a moving collider's position frame after frame takes it through walls."""
    over = []
    for path, rel in _scripts(tree):
        if _in_editor(rel):
            continue
        hits = position_writes(tree.lines(path))
        if not hits:
            continue
        lines = [f"{path}:{line} ({method}) {text}" for line, method, text in hits]
        if rel not in allowed.POSITION_WRITES:
            over += [f"{path} is not listed, and writes a position per frame {len(hits)} time(s)"] + lines
        else:
            most, why = allowed.POSITION_WRITES[rel]
            if len(hits) > most:
                over += [f"{path} writes a position per frame {len(hits)} times; it's allowed {most} ({why})"] + lines
    if tree.whole:
        over += [f"{CODE}/{rel}: listed, but renamed or deleted: drop or rename its entry"
                 for rel in allowed.POSITION_WRITES if not tree.exists(f"{CODE}/{rel}")]
    return over


# name, rule, what to do about a fault
RULES = (
    ("unity-null", unity_null, "?? and ??= ask C#, not Unity, whether it's null: write \"if (x == null) x = ...\"."),
    ("steady-search", steady_search, "a search's order reaches a file: sort what it found by name and place (or list it in tools/lint/allowed.py)."),
    ("purpose-lines", purpose_lines, f"the first line must be '// Purpose: <what it's for, at most {MAX_PURPOSE} characters>'."),
    ("stable-hash", stable_hash, "this number can change each launch: use a hash of your own (or say why in tools/lint/allowed.py)."),
    ("body-mover", body_mover, "move a body with a collider through physics, not transform.position; no collider: list it in allowed.py."),
)
