#!/usr/bin/env python3
"""
Mesh cleanup in one pass: merge by distance (weld duplicate vertices), delete loose and zero-area geometry, turn faces
outward, drop custom normals, optionally collapse to a triangle budget and shade smooth by angle. It reports each mesh
before and after (vertices, faces, triangles, boundary/hole edges, non-manifold edges, faces flipped by the recalculation,
loose vertices, zero-area faces, islands), so a model that shades dark in patches or shows holes can be diagnosed.
This is Blender's "Merge by Distance" (Mesh > Clean Up), the way to fix a model whose edges look doubled or whose
faces z-fight at a seam.

  python weld_and_clean.py <in> <out> [options]          # runs Blender itself
  blender -b --factory-startup --python weld_and_clean.py -- <in> <out> [options]
  <in>:  .blend, .fbx, .glb/.gltf or .obj.   <out>: .blend, .fbx, .glb or .obj (by its extension); "-" writes nothing.
  --report-only        measure and print, change nothing (then <out> is not needed: pass -)
  --merge-dist D       the weld distance in Blender units (metres), default 1e-5; 0 skips the merge
  --keep-loose         keep loose vertices/edges and zero-area faces (default: they are deleted)
  --no-recalc          keep the faces' winding (default: recalculate normals outward)
  --keep-normals       keep custom split normals (default: they are cleared, so smooth shading is recomputed)
  --budget N           collapse each joined model to about N triangles (needs --join); 0 keeps all
  --join               join all mesh objects into one first (default: each mesh object is cleaned on its own)
  --smooth DEG         shade smooth by angle (default off; 40 is a good start)
  --inplace            for a .blend <in>: save over it (otherwise <out> is written)

Meshes with shape keys are reported but not merged (a weld would change their vertex count). Shared mesh data is cleaned once.
Needs: Python 3.8+ to launch; Blender 3.6 or newer (4.1+ for --smooth's operator; older versions skip it with a note), on
PATH or in KIT_BLENDER_EXE. Runs on the CPU, renders nothing. Prints "WELD <object>: ..." lines and "WELD DONE".
"""
import math
import os
import shutil
import subprocess
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

MARK = "WELD "
BLENDER = kitconfig.blender_exe()


def launch(argv):
    cmd = [BLENDER, "-b", "--factory-startup", "--python", os.path.abspath(__file__), "--"] + argv
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    out = r.stdout + r.stderr
    for line in out.splitlines():
        if line.startswith(MARK):
            print(line)
    if r.returncode != 0 or MARK + "DONE" not in out:
        print(out[-3000:])
        sys.exit(1)


def measure(bm, bmesh):
    """The soundness numbers of a bmesh (unchanged)."""
    before = [f.normal.copy() for f in bm.faces]
    probe = bm.copy()
    bmesh.ops.recalc_face_normals(probe, faces=probe.faces)
    flipped = sum(1 for f, n in zip(probe.faces, before) if f.normal.dot(n) < 0)
    probe.free()
    seen, islands = set(), 0
    for f in bm.faces:
        if f.index in seen:
            continue
        islands += 1
        stack = [f]
        while stack:
            g = stack.pop()
            if g.index in seen:
                continue
            seen.add(g.index)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        stack.append(h)
    return {
        "verts": len(bm.verts), "faces": len(bm.faces), "tris": sum(len(f.verts) - 2 for f in bm.faces),
        "boundary": sum(1 for e in bm.edges if e.is_boundary), "nonmanifold": sum(1 for e in bm.edges if not e.is_manifold),
        "flipped": flipped, "loose": sum(1 for v in bm.verts if not v.link_edges),
        "zero_area": sum(1 for f in bm.faces if f.calc_area() < 1e-10), "islands": islands,
    }


def fmt(m):
    return " ".join(f"{k}={v}" for k, v in m.items())


def inside(argv):
    import bpy
    import bmesh

    def opt(flag, default=None, cast=str):
        return cast(argv[argv.index(flag) + 1]) if flag in argv else default

    value_flags = {"--merge-dist", "--budget", "--smooth"}
    pos = [a for i, a in enumerate(argv) if not a.startswith("--") and not (i > 0 and argv[i - 1] in value_flags)]
    if not pos:
        raise SystemExit(__doc__)
    source, out = pos[0], (pos[1] if len(pos) > 1 else "-")
    report_only = "--report-only" in argv
    merge_dist = opt("--merge-dist", 1e-5, float)
    budget = opt("--budget", 0, int)
    smooth = opt("--smooth", None, float)

    ext = os.path.splitext(source)[1].lower()
    if ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(source))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        path = os.path.abspath(source)
        if ext == ".fbx":
            bpy.ops.import_scene.fbx(filepath=path)
        elif ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=path)
        elif ext == ".obj":
            (bpy.ops.wm.obj_import if hasattr(bpy.ops.wm, "obj_import") else bpy.ops.import_scene.obj)(filepath=path)
        else:
            raise SystemExit(f"weld_and_clean: can't read {ext} files")

    scene = bpy.context.scene
    if "--join" in argv and not report_only:
        meshes = [o for o in scene.objects if o.type == "MESH"]
        if len(meshes) > 1:
            for o in scene.objects:
                o.select_set(False)
            for o in meshes:
                o.select_set(True)
            bpy.context.view_layer.objects.active = meshes[0]
            bpy.ops.object.join()

    done = set()
    for obj in [o for o in scene.objects if o.type == "MESH"]:
        mesh = obj.data
        if mesh.name in done:
            continue
        done.add(mesh.name)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.faces.ensure_lookup_table()
        before = measure(bm, bmesh)
        print(MARK + f"{obj.name}: before {fmt(before)}", flush=True)
        if report_only:
            bm.free()
            continue
        if mesh.shape_keys is not None:
            print(MARK + f"{obj.name}: has shape keys, left alone", flush=True)
            bm.free()
            continue
        if merge_dist > 0:
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge_dist)
            bmesh.ops.dissolve_degenerate(bm, dist=merge_dist, edges=bm.edges)
        if "--keep-loose" not in argv:
            bm.faces.ensure_lookup_table()
            bad = [f for f in bm.faces if f.calc_area() < 1e-10]
            if bad:
                bmesh.ops.delete(bm, geom=bad, context="FACES")
            loose = [v for v in bm.verts if not v.link_edges]
            if loose:
                bmesh.ops.delete(bm, geom=loose, context="VERTS")
            lone = [e for e in bm.edges if not e.link_faces]
            if lone:
                bmesh.ops.delete(bm, geom=lone, context="EDGES")
        if "--no-recalc" not in argv:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        if mesh.has_custom_normals and "--keep-normals" not in argv:
            with bpy.context.temp_override(object=obj, active_object=obj):
                bpy.ops.mesh.customdata_custom_splitnormals_clear()
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.faces.ensure_lookup_table()
        print(MARK + f"{obj.name}: after  {fmt(measure(bm, bmesh))}", flush=True)
        bm.free()
        if budget > 0 and "--join" in argv:
            tris = sum(len(p.vertices) - 2 for p in mesh.polygons)
            if tris > budget:
                mod = obj.modifiers.new("Budget", "DECIMATE")
                mod.decimate_type = "COLLAPSE"
                mod.ratio = budget / tris
                mod.use_collapse_triangulate = True
                with bpy.context.temp_override(object=obj, active_object=obj):
                    bpy.ops.object.modifier_apply(modifier=mod.name)
                print(MARK + f"{obj.name}: collapsed {tris} -> {sum(len(p.vertices) - 2 for p in obj.data.polygons)} triangles", flush=True)
        if smooth is not None:
            try:
                with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
                    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(smooth))
            except (AttributeError, RuntimeError) as e:
                print(MARK + f"{obj.name}: shade smooth by angle unavailable here ({e})", flush=True)

    if report_only or out == "-":
        print(MARK + "DONE", flush=True)
        return
    target = os.path.abspath(source if "--inplace" in argv and ext == ".blend" else out)
    oext = os.path.splitext(target)[1].lower()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if oext == ".blend":
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=target, compress=True)
    elif oext == ".fbx":
        bpy.ops.export_scene.fbx(filepath=target, use_selection=False)
    elif oext in (".glb", ".gltf"):
        bpy.ops.export_scene.gltf(filepath=target, export_format="GLB" if oext == ".glb" else "GLTF_SEPARATE")
    elif oext == ".obj":
        (bpy.ops.wm.obj_export if hasattr(bpy.ops.wm, "obj_export") else bpy.ops.export_scene.obj)(filepath=target)
    else:
        raise SystemExit(f"weld_and_clean: can't write {oext} files")
    print(MARK + f"wrote {target}", flush=True)
    print(MARK + "DONE", flush=True)


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        in_blender = True
    except ImportError:
        in_blender = False
    if in_blender:
        inside(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    else:
        if len(sys.argv) < 2:
            sys.exit(__doc__)
        launch(sys.argv[1:])
