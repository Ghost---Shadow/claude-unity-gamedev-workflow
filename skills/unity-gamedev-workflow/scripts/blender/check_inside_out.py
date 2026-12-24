"""Is any model inside out? Every .blend under a folder: each separate piece of each mesh, and whether its faces look inward.

    python tools/blender/check_inside_out.py [part of a path ...] [--folder <dir>] [--fix]

Unity draws only the front of a face, so a piece turned inside out shows its far side from within: what stands behind it shows through, and a face
looks hollow. A piece is judged by the volume its faces enclose: below nothing, they look inward. Points in the same place are joined first. Only
pieces that are closed, or nearly (an open edge in fifty at most), are judged: a sheet or a bowl has no inside. Colliders (COL_) are left out.
--folder: where to look (default KIT_MODELS_DIR, else the Unity project's Assets). --fix turns those pieces the right way out and saves the .blend:
look at each first, as a mouth's inside may be meant. Ends "INSIDE OUT OK", or exit 1.
"""
import concurrent.futures
import glob
import json
import os
import subprocess
import sys

SMALL = .02  # a piece this small a part of its mesh's faces is told of, not failed: a lash, a tooth


def pieces(me):
    """(volume, triangles, open edges, edges, polygons) of each separate piece."""
    import numpy as np
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    size = float(np.ptp(co, axis=0).max()) or 1.
    _, same = np.unique(np.round(co / size * 50000).astype(np.int64), axis=0, return_inverse=True)
    same = same.reshape(-1)
    up = list(range(int(same.max()) + 1))

    def top(x):
        while up[x] != x:
            up[x] = up[up[x]]
            x = up[x]
        return x
    for p in me.polygons:
        a = top(same[p.vertices[0]])
        for v in p.vertices[1:]:
            up[top(same[v])] = a
    me.calc_loop_triangles()
    out, mid = {}, {}
    for t in me.loop_triangles:
        k = top(same[t.vertices[0]])
        q = out.setdefault(k, [0., 0, {}, set()])
        o = mid.setdefault(k, co[t.vertices[0]])
        a, b, c = (co[i] - o for i in t.vertices)
        q[0] += float(np.dot(a, np.cross(b, c))) / 6 / size ** 3
        q[1] += 1
        q[3].add(t.polygon_index)
        for i in range(3):
            e = tuple(sorted((int(same[t.vertices[i]]), int(same[t.vertices[(i + 1) % 3]]))))
            if e[0] != e[1]:
                q[2][e] = q[2].get(e, 0) + 1
    return [(v, n_, sum(x == 1 for x in e.values()), len(e), p) for v, n_, e, p in out.values()]


def inside(argv):
    import bpy
    fix = argv[0] == "fix"
    with open(argv[1], encoding="utf-8") as f:
        files = json.load(f)
    for path in files:
        try:
            bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        except RuntimeError as e:
            print("INOUT " + json.dumps([path, "?", str(e)[:120], 0, 0]), flush=True)
            continue
        turned = False
        for me in {o.data for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("COL_")}:
            if not me.polygons:
                continue
            bad = [p for p in pieces(me) if p[0] < -1e-9 and p[2] * 50 <= p[3]]
            if not bad:
                continue
            print("INOUT " + json.dumps([path, me.name, len(bad), sum(p[1] for p in bad), len(me.loop_triangles)]), flush=True)
            if fix:
                for i in set().union(*(p[4] for p in bad)):
                    me.polygons[i].flip()
                me.update()
                turned = True
        if turned:
            with open(path, "rb") as f:
                packed = f.read(4) != b"BLEN"  # as it was
            bpy.context.preferences.filepaths.save_version = 0  # no .blend1 beside it: Unity would import it
            bpy.ops.wm.save_mainfile(filepath=path, compress=packed)


def main():
    folder = os.path.dirname(os.path.abspath(__file__))
    while not os.path.isfile(os.path.join(folder, "kitconfig.py")) and folder != os.path.dirname(folder):
        folder = os.path.dirname(folder)
    sys.path.insert(0, folder)
    import kitconfig
    given = sys.argv[1:]
    art = kitconfig.get("KIT_MODELS_DIR") or os.path.join(kitconfig.find_unity_project(up=True) or ".", "Assets")
    if "--folder" in given:
        k = given.index("--folder")
        art = given[k + 1]
        del given[k:k + 2]
    art = os.path.abspath(art)
    args = [a for a in given if not a.startswith("--")]
    files = sorted(f.replace("\\", "/") for f in glob.glob(art + "/**/*.blend", recursive=True))
    if args:
        files = [f for f in files if any(a.replace("\\", "/") in f for a in args)]
    if not files:
        sys.exit("INSIDE OUT FAILED: no .blend of that name")
    runs = []
    for i in range(min(2, len(files))):  # two at once: a Blender takes about 0.5 GB
        lists = os.path.join(os.environ.get("TEMP", "/tmp"), f"kit-inside-out-{os.getpid()}-{i}.json")
        with open(lists, "w", encoding="utf-8") as f:
            json.dump(files[i::2], f)
        runs.append(([kitconfig.blender_exe(), "--background", "--factory-startup", "--python", os.path.abspath(__file__), "--",
                      "fix" if "--fix" in sys.argv else "look", lists], lists))
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        done = list(pool.map(lambda x: subprocess.run(x[0], capture_output=True, text=True, encoding="utf-8", errors="replace"), runs))
    wrong = 0
    for r, (_, lists) in zip(done, runs):
        os.remove(lists)
        for line in sorted(r.stdout.splitlines()):
            if line.startswith("INOUT "):
                path, mesh, n, tris, whole = json.loads(line[6:])
                big = mesh == "?" or tris > whole * SMALL
                wrong += big
                print(f"{'INSIDE OUT' if big else 'small     '} {os.path.relpath(path, art)} {mesh}: {n} piece(s), {tris} of {whole} triangles")
        if r.returncode or "Traceback" in r.stderr + r.stdout:
            sys.exit("INSIDE OUT FAILED: " + (r.stderr + r.stdout)[-1500:])
    if "--fix" in sys.argv:
        print("turned the right way out, and saved")
        return
    print(f"{len(files)} files looked at" + ("" if wrong else "\nINSIDE OUT OK"))
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    if "--" in sys.argv:
        inside(sys.argv[sys.argv.index("--") + 1:])
    else:
        main()
