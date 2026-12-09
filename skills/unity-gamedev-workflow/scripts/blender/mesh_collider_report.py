#!/usr/bin/env python3
"""
Mesh-collider triage: every .blend under the Unity project's Assets that carries a COL_Mesh_ object (a non-convex MeshCollider
in Unity), its triangles (read from Blender, CPU, one background run per .blend), how many scenes/prefabs name that .blend (its
GUID in *.unity and *.prefab) and how many scripts name its file name, sorted by instances x triangles. Then the MeshColliders the
code makes by hand (AddComponent<MeshCollider>) and the ones saved in scenes. A non-convex MeshCollider is tested triangle by
triangle; a box or convex hull is one cheap shape, so the top entries are the ones to swap for COL_Box / COL_Convex in the .blend.

    python mesh_collider_report.py [--out mesh-colliders.md] [--no-blender] [--project <Unity project folder>]

Needs: Python 3.8+; Blender 3.6+ (KIT_BLENDER_EXE, else `blender` on PATH) unless --no-blender (triangles then show "?").
The project folder is --project, else UNITY_PROJECT, else the nearest folder with Assets and ProjectSettings.
Reads only: no .blend is saved. The colliders themselves are written by write_colliders.py.
"""
import argparse
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

BLENDER = kitconfig.blender_exe()
SKIP_FOLDERS = ("Plugins", "Packages", "ThirdParty")  # folders whose .blend / scripts are not yours; edit to taste

BLENDER_SIDE = r'''
import bpy, json, sys
out = sys.argv[sys.argv.index("--") + 1]
res = {}
dg = bpy.context.evaluated_depsgraph_get()
for o in bpy.data.objects:
    if o.type == "MESH" and o.name.startswith("COL_Mesh"):
        m = o.evaluated_get(dg).to_mesh()
        m.calc_loop_triangles()
        res[o.name] = len(m.loop_triangles)
        o.evaluated_get(dg).to_mesh_clear()
json.dump(res, open(out, "w"))
'''


def find_project():
    return kitconfig.need_unity_project(os.getcwd(), up=True)


def walk(root, exts):
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_FOLDERS]
        for f in files:
            if f.endswith(exts):
                yield os.path.join(base, f)


def mesh_collider_triangles(blend):
    """{COL_Mesh object name: triangles} for one .blend, or None if Blender failed."""
    with tempfile.TemporaryDirectory() as d:
        script, out = os.path.join(d, "t.py"), os.path.join(d, "o.json")
        with open(script, "w") as f:
            f.write(BLENDER_SIDE)
        try:
            subprocess.run([BLENDER, "-b", "--factory-startup", blend, "--python", script, "--", out],
                           capture_output=True, timeout=300)
            with open(out) as f:
                return json.load(f)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None


def guid_of(path):
    try:
        with open(path + ".meta", encoding="utf-8") as f:
            m = re.search(r"^guid: ([0-9a-f]{32})", f.read(), re.M)
        return m.group(1) if m else None
    except OSError:
        return None


def count_guids(assets, guids):
    """How many times each GUID is named in scenes and prefabs (a placed instance, or a reference to it)."""
    counts = collections.Counter()
    pat = re.compile(r"guid: ([0-9a-f]{32})")
    for p in walk(assets, (".unity", ".prefab")):
        with open(p, encoding="utf-8", errors="replace") as f:
            for g in pat.findall(f.read()):
                if g in guids:
                    counts[g] += 1
    return counts


def code_mentions(assets, names):
    blob = []
    for p in walk(assets, (".cs",)):
        with open(p, encoding="utf-8-sig", errors="replace") as f:
            blob.append(f.read())
    blob = "\n".join(blob)
    return {n: len(re.findall(r'"' + re.escape(n) + r'"', blob)) for n in names}


def code_sites(assets):
    rows = []
    for p in walk(assets, (".cs",)):
        rel = os.path.relpath(p, assets).replace("\\", "/")
        with open(p, encoding="utf-8-sig", errors="replace") as f:
            for n, line in enumerate(f, 1):
                if "AddComponent<MeshCollider>" in line:
                    rows.append((rel, n, line.strip()[:110]))
    return rows


def scene_colliders(assets):
    rows = []
    for p in walk(assets, (".unity",)):
        with open(p, encoding="utf-8", errors="replace") as f:
            t = f.read()
        blocks = re.findall(r"^MeshCollider:\n(.*?)(?=^--- )", t, re.M | re.S)
        if blocks:
            convex = sum(1 for b in blocks if re.search(r"m_Convex: 1", b))
            rows.append((os.path.relpath(p, assets).replace("\\", "/"), len(blocks), convex))
    return sorted(rows, key=lambda r: -r[1])


def main():
    ap = argparse.ArgumentParser(description="Which .blend models carry COL_Mesh colliders, and what they cost.")
    ap.add_argument("--out", default="mesh-colliders.md")
    ap.add_argument("--no-blender", action="store_true")
    ap.add_argument("--project", default=None)
    a = ap.parse_args()
    project = os.path.abspath(a.project) if a.project else find_project()
    assets = os.path.join(project, "Assets")
    rows = []
    blends = sorted(walk(assets, (".blend",)))
    guids = {b: guid_of(b) for b in blends}
    inst = count_guids(assets, {g for g in guids.values() if g})
    ment = code_mentions(assets, {os.path.splitext(os.path.basename(b))[0] for b in blends})
    for b in blends:
        name = os.path.splitext(os.path.basename(b))[0]
        tris_by_obj = None if a.no_blender else mesh_collider_triangles(b)
        if not a.no_blender and not tris_by_obj:
            continue  # no COL_Mesh object in it (or Blender failed)
        tris = sum(tris_by_obj.values()) if tris_by_obj else None
        n = inst.get(guids[b], 0)
        rows.append((os.path.relpath(b, assets).replace("\\", "/"), tris, n, ment.get(name, 0), (tris or 0) * max(1, n)))
    rows.sort(key=lambda r: -r[4])
    out = ["# Mesh colliders: where they are and what they cost", "",
           "*Made by mesh_collider_report.py. A non-convex MeshCollider is tested triangle by triangle; a box or a convex hull is "
           "one cheap shape. Cost here is triangles x instances. Rerun it after a collider change.*", "",
           "## .blend files with a `COL_Mesh_` object", "",
           "Instances are the scenes' and prefabs' references to the .blend; `by code` is how many scripts name the file's name in "
           "quotes (runtime placements, so the real count is higher than the scenes').", "",
           "| .blend | COL_Mesh triangles | In scenes/prefabs | By code | Triangles x instances |", "|---|---|---|---|---|"]
    for rel, tris, n, m, score in rows:
        out.append(f"| {rel} | {tris if tris is not None else '?'} | {n} | {m} | {score if tris is not None else '?'} |")
    out += ["", "## Colliders the code makes by hand", "", "| File | Line | Code |", "|---|---|---|"]
    for rel, n, line in code_sites(assets):
        out.append(f"| `{rel}` | {n} | `{line.replace('|', '/')}` |")
    out += ["", "## Mesh colliders saved in scenes", "", "| Scene | MeshColliders | Convex |", "|---|---|---|"]
    for rel, n, c in scene_colliders(assets):
        out.append(f"| `{rel}` | {n} | {c} |")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print(f"wrote {a.out}: {len(rows)} models")


if __name__ == "__main__":
    sys.exit(main())
