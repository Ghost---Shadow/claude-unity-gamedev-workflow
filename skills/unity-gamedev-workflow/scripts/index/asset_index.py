#!/usr/bin/env python3
"""Makes an asset index: every model, texture, material, sound and prefab under the project's Assets, with its size and what uses it.

Needs: Python 3.8+. A plain scan, no Unity. Use: python asset_index.py [--out docs/generated/asset-index.md] [--check]
Each asset is listed a folder at a time with the scenes, prefabs, materials and other assets that name its GUID (in their YAML or a
model's .meta remap), and the code that names its path (a Resources path, an "Assets/..." path, or a folder the code builds the
name in). An asset nothing names is flagged UNUSED; one named only by unused things is flagged "unused (only by unused)". A path
built entirely at runtime, or a GUID inside a binary asset, isn't seen, so check an UNUSED one before deleting it. --check writes
nothing and fails if the file is out of date. UNITY_PROJECT names the project (else it is found from the working directory).
"""
import argparse
import os
import re
import sys
from collections import defaultdict, deque

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402


def find_project():
    return kitconfig.need_unity_project(os.getcwd(), up=True)


PROJECT = find_project()
REPO = os.getcwd()
ASSETS = os.path.join(PROJECT, "Assets")
PROJECT_SETTINGS = os.path.join(PROJECT, "ProjectSettings")
OUT = os.path.join(REPO, kitconfig.get("KIT_GENERATED_DIR", "docs/generated"), "asset-index.md")

KINDS = [
    ("Models", {".fbx", ".obj", ".blend", ".glb", ".gltf", ".dae"}),
    ("Textures", {".png", ".jpg", ".jpeg", ".tga", ".psd", ".exr", ".hdr", ".tif", ".tiff", ".bmp", ".svg"}),
    ("Materials", {".mat"}),
    ("Sounds", {".ogg", ".wav", ".mp3", ".aif", ".aiff", ".flac"}),
    ("Prefabs", {".prefab"}),
]
KIND_OF = {ext: kind for kind, exts in KINDS for ext in exts}
# Files whose text can name another asset's GUID (Unity's YAML, and a model's .meta material remap).
YAML_EXT = {".unity", ".prefab", ".mat", ".asset", ".controller", ".overrideController", ".anim", ".terrainlayer", ".lighting",
            ".mask", ".playable", ".signal", ".preset", ".spriteatlas", ".spriteatlasv2", ".shadergraph", ".shadersubgraph",
            ".vfx", ".flare", ".renderTexture", ".cubemap", ".guiskin", ".fontsettings", ".physicMaterial", ".physicsMaterial2D",
            ".brush", ".mixer", ".giparams"}
GUID_REF = re.compile(rb"guid: ?([0-9a-f]{32})")
SELF_GUID = re.compile(r"^guid: ([0-9a-f]{32})", re.M)
STRING = re.compile(r'(@?\$?@?)"((?:[^"\\\n]|\\.)*)"')
SHOWN = 4  # referrers named on a line; the rest counted


def rel(path):
    return os.path.relpath(path, ASSETS).replace(os.sep, "/")


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0


def walk():
    """Every file under Assets with its .meta's GUID: (guids by path, paths by guid)."""
    guid_of, path_of = {}, {}
    for root, dirs, files in os.walk(ASSETS):
        dirs.sort()
        for name in sorted(files):
            if not name.endswith(".meta"):
                continue
            target = os.path.join(root, name[:-5])
            if not os.path.exists(target):
                continue
            try:
                with open(os.path.join(root, name), encoding="utf-8", errors="replace") as f:
                    m = SELF_GUID.search(f.read(4096))
            except OSError:
                continue
            if m:
                guid_of[target] = m.group(1)
                path_of[m.group(1)] = target
    return guid_of, path_of


_WORDS = {}


def guid_words(guid):
    """A GUID as a binary asset stores it: four little-endian words, each word's hex digits lowest nibble first."""
    if guid not in _WORDS:
        _WORDS[guid] = tuple(sum(int(c, 16) << (4 * j) for j, c in enumerate(guid[i * 8:i * 8 + 8])) for i in range(4))
    return _WORDS[guid]


def binary_guids(data, path_of):
    """The GUIDs a binary asset (terrain data: its tree and detail prefabs, its layers) names, at any 4-byte alignment; None without numpy."""
    try:
        import numpy as np
    except ImportError:
        return None
    firsts = {}
    for guid in path_of:
        firsts.setdefault(guid_words(guid)[0], []).append(guid)
    keys = np.array(sorted(firsts), dtype=np.uint32)
    found = set()
    for shift in range(4):
        n = (len(data) - shift) // 4
        if n < 4:
            continue
        words = np.frombuffer(data, dtype="<u4", count=n, offset=shift)
        for i in np.nonzero(np.isin(words[:-3], keys))[0]:
            for guid in firsts[int(words[i])]:
                w = guid_words(guid)
                if int(words[i + 1]) == w[1] and int(words[i + 2]) == w[2] and int(words[i + 3]) == w[3]:
                    found.add(guid)
    return found


def guid_refs(guid_of, path_of):
    """Who names whom by GUID: referrers by referenced path. A binary file (no %YAML head) is skipped and counted."""
    by = defaultdict(set)
    skipped = 0
    sources = []
    for path in guid_of:
        if os.path.isdir(path):
            continue
        ext = os.path.splitext(path)[1]
        if ext in YAML_EXT:
            sources.append((path, path))
        if ext.lower() in KIND_OF and ext.lower() in KINDS[0][1]:
            sources.append((path, path + ".meta"))  # a model's material remap
    if os.path.isdir(PROJECT_SETTINGS):
        for name in sorted(os.listdir(PROJECT_SETTINGS)):
            if name.endswith(".asset"):
                sources.append(("ProjectSettings/" + name, os.path.join(PROJECT_SETTINGS, name)))
    for owner, path in sources:
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            continue
        if not path.endswith(".meta") and not data.startswith(b"%YAML"):
            found = binary_guids(data, path_of)
            if found is None:
                skipped += 1
                continue
        else:
            found = {m.decode() for m in GUID_REF.findall(data)}
        own = guid_of.get(owner)
        for guid in found:
            if guid == own:
                continue
            target = path_of.get(guid)
            if target is not None and target != owner:
                by[target].add(owner)
    return by, skipped


def code_strings():
    """Every string literal in the game's C# (Editor tools too), with its file: interpolations become a wildcard."""
    found = []
    for root, dirs, files in os.walk(ASSETS):
        dirs.sort()
        for name in sorted(files):
            if not name.endswith(".cs"):
                continue
            path = os.path.join(root, name)
            text = open(path, encoding="utf-8-sig", errors="replace").read()
            for m in STRING.finditer(text):
                s = m.group(2)
                if "/" not in s and "." not in s and len(s) < 3:
                    continue
                found.append((s, "$" in m.group(1), rel(path)))
    return found


def narrow(prefix):
    """A folder prefix worth counting: "Minigames/" or "Assets/Models/Animals/", not "Assets/" or "/" (they'd name everything)."""
    p = prefix.lower().strip("/")
    return len(p) >= 3 and p not in ("assets", "assets/resources", "resources", ".", "..") and "\x00" not in p


def code_refs(assets, strings):
    """Assets the code names: exact (its Resources path, its Assets path, or its file name) or by folder (a literal ending in "/" its path starts with)."""
    exact = defaultdict(set)
    folder = defaultdict(set)
    literal_files = defaultdict(set)
    prefixes = []
    patterns = []
    for s, interpolated, src in strings:
        t = s.replace("\\\\", "/").strip()
        if not t:
            continue
        if interpolated and "{" in t:
            # Only a path with a few letters of its own: "$\"{a}_{b}\"" would match every name.
            bare = re.sub(r"\{[^}]*\}", "\x00", t)
            if "/" not in bare or len(re.sub(r"[\x00/_.\- ]", "", bare)) < 4:
                continue
            rx = re.escape(bare).replace("\\\x00", "[^/]*").replace("\x00", "[^/]*")
            patterns.append((re.compile("^" + rx + "$", re.I), src))
            head = bare.split("\x00", 1)[0]
            if head.endswith("/") and narrow(head):
                prefixes.append((head.lower(), src))
            continue
        literal_files[t.lower()].add(src)
        if t.endswith("/") and narrow(t):
            prefixes.append((t.lower(), src))
    for path in assets:
        r = rel(path)
        stem_path = os.path.splitext(r)[0]
        keys = {r.lower(), stem_path.lower(), ("assets/" + r).lower(), os.path.basename(r).lower()}
        res = None
        low = r.lower()
        i = low.rfind("resources/")
        if i >= 0 and (i == 0 or low[i - 1] == "/"):
            res = stem_path[i + len("resources/"):]
            keys.add(res.lower())
        for k in keys:
            exact[path] |= literal_files.get(k, set())
        candidates = [res, stem_path, "Assets/" + r]
        for rx, src in patterns:
            if any(c and rx.match(c) for c in candidates):
                exact[path].add(src)
        # A folder only counts under Resources, where the game loads by a name it builds ("Minigames/" + name): an editor
        # tool's folder rule ("Assets/Art/") is about import settings, and what it builds is named by GUID anyway.
        if res is not None:
            # Resources.LoadAll("RuntimeVariants"): the folder's own name, no slash.
            res_folder = os.path.dirname(res).lower()
            if res_folder and "/" not in res_folder:
                folder[path] |= literal_files.get(res_folder, set())
            for p, src in prefixes:
                if ("assets/" + low).startswith(p) or res.lower().startswith(p):
                    folder[path].add(src)
    return exact, folder


def is_test(src):
    return src.startswith("Tests/") or "/Tests/" in src


def build(out_path):
    guid_of, path_of = walk()
    assets = sorted((p for p in guid_of if os.path.isfile(p) and os.path.splitext(p)[1].lower() in KIND_OF), key=lambda p: rel(p).lower())
    by, skipped = guid_refs(guid_of, path_of)
    # Code can name any file (AudioLibrary.asset, a Resources prefab): looked up for all, shown for the kinds indexed.
    files = sorted(p for p in guid_of if os.path.isfile(p) and not p.endswith(".cs"))
    exact, folder = code_refs(files, code_strings())
    tests = {p: {s for s in exact.get(p, ()) if is_test(s)} for p in files}
    for p in files:
        exact[p] = {s for s in exact.get(p, ()) if not is_test(s)}
        folder[p] = {s for s in folder.get(p, ()) if not is_test(s)}

    # Live: reached from a scene, the project settings, or anything the game's code (editor tools too, not tests) names,
    # through who-names-whom.
    names = defaultdict(set)
    for target, owners in by.items():
        for owner in owners:
            names[owner].add(target)
    roots = {p for p in guid_of if p.endswith(".unity") and "/Tests/" not in p.replace(os.sep, "/")}
    roots |= {o for owners in by.values() for o in owners if o.startswith("ProjectSettings/")}
    roots |= {p for p in exact if exact[p]} | {p for p in folder if folder[p]}
    live = set(roots)
    queue = deque(roots)
    while queue:
        at = queue.popleft()
        for nxt in names.get(at, ()):
            if nxt not in live:
                live.add(nxt)
                queue.append(nxt)

    rows = defaultdict(lambda: defaultdict(list))
    totals = defaultdict(lambda: [0, 0, 0, 0])  # count, bytes, unused count, unused bytes
    for path in assets:
        kind = KIND_OF[os.path.splitext(path)[1].lower()]
        r = rel(path)
        size = os.path.getsize(path)
        users = sorted(rel(o) if not o.startswith("ProjectSettings/") else o for o in by.get(path, ()))
        bits = []
        if users:
            shown = ", ".join(f"`{u}`" for u in users[:SHOWN])
            bits.append(f"by {shown}" + (f" and {len(users) - SHOWN} more" if len(users) > SHOWN else ""))
        if exact.get(path):
            srcs = sorted(exact[path])
            bits.append("code " + ", ".join(f"`{s}`" for s in srcs[:2]) + (f" and {len(srcs) - 2} more" if len(srcs) > 2 else ""))
        elif folder.get(path):
            srcs = sorted(folder[path])
            bits.append("code by folder " + ", ".join(f"`{s}`" for s in srcs[:2]) + (f" and {len(srcs) - 2} more" if len(srcs) > 2 else ""))
        if tests.get(path):
            srcs = sorted(tests[path])
            bits.append("tests " + ", ".join(f"`{s}`" for s in srcs[:2]) + (f" and {len(srcs) - 2} more" if len(srcs) > 2 else ""))
        flag = ""
        if path in live:
            pass
        elif not users and not exact.get(path) and not folder.get(path):
            flag = "**UNUSED**" + (" (but for tests)" if tests.get(path) else "")
        else:
            flag = "**unused** (only by unused" + (" or tests)" if tests.get(path) else ")")
        t = totals[kind]
        t[0] += 1
        t[1] += size
        if flag:
            t[2] += 1
            t[3] += size
        folder_name = os.path.dirname(r) or "(Assets)"
        line = f"- `{os.path.basename(r)}` {human(size)}" + (f" {flag}" if flag else "") + (": " + "; ".join(bits) if bits else "")
        rows[kind][folder_name].append(line)

    out = ["# Asset index", "",
           "*Generated by `tools/scripts/asset_index.py`: don't edit by hand, re-run it. Every model, texture, material, sound and prefab "
           "under `Assets`, a folder at a time, with its size and what uses it: \"by\" the files naming its GUID (scenes, "
           "prefabs, materials, a model's .meta remap, the project settings), \"code\" the C# naming its path or file name, \"code by "
           "folder\" C# building its name in that folder. **UNUSED**: nothing names it. **unused (only by unused)**: only unused things "
           "name it. A path built wholly at runtime or a GUID in a binary asset isn't seen: check before deleting. Grep it: "
           "`grep -n \"Name.fbx\" docs/generated/asset-index.md`, `grep -c UNUSED docs/generated/asset-index.md`.*", ""]
    out.append("| Kind | Count | Size | Flagged unused | Their size |")
    out.append("|---|---:|---:|---:|---:|")
    for kind, _ in KINDS:
        c, b, uc, ub = totals[kind]
        out.append(f"| {kind} | {c} | {human(b)} | {uc} | {human(ub)} |")
    if skipped:
        out.append("")
        out.append(f"*{skipped} binary asset file(s) weren't read for GUIDs (terrain data and the like).*")
    for kind, _ in KINDS:
        out.append("")
        out.append(f"## {kind}")
        for folder_name in sorted(rows[kind], key=str.lower):
            out.append("")
            out.append(f"### {folder_name}")
            out.extend(rows[kind][folder_name])
    text = "\n".join(out) + "\n"
    return text, totals


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[1])
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text, totals = build(a.out)
    if a.check:
        old = open(a.out, encoding="utf-8").read() if os.path.exists(a.out) else ""
        print("asset-index.md is up to date" if old == text else "docs/generated/asset-index.md is OUT OF DATE: run asset_index.py")
        return 0 if old == text else 1
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    summary = ", ".join(f"{k} {totals[k][0]} ({totals[k][2]} unused)" for k, _ in KINDS)
    print(f"{os.path.relpath(a.out, REPO)}: {len(text) // 1024} KB; {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
