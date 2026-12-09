"""Three levels of detail in every model's .blend.

Beside each mesh object X (not a COL_ collider, not already a level) this adds X_LOD1 (about half its faces) and X_LOD2
(about 15%), decimated (Collapse) from X, sharing its materials. X itself is the first level
and keeps its name, so everything that finds it by name (code, prefabs, the scenes' overrides) still does; unity/csharp/Editor/BlendLods.cs
makes the LODGroup from the _LOD1/_LOD2 names on import.
  - A static mesh's levels are its children, at no offset: they follow it wherever it's moved, turned or animated (a
    wheel, a door, the windmill's rotor), and a one-node model stays one node (Unity puts its stand-up turn on that root).
  - A rigged mesh's (an Armature modifier) are its siblings under the same parent, each with the Armature modifier and
    the vertex groups: the decimation is applied before the armature, so the far levels deform with the same bones.
  - A mesh with shape keys is left alone (Blender can't apply a modifier under shape keys) and said so.
The levels go in collections LOD1 and LOD2, hidden in the viewport (the eye in the outliner shows them); the FBX Unity
reads still has them. Nothing else in the file changes. A tool that edits a model's mesh afterwards runs this with --redo.

    python make_lods.py <a.blend> [b.blend ...] [--redo] [--dry]    (Blender itself, one file at a time)
    blender -b --factory-startup <file.blend> --python make_lods.py -- [--redo] [--dry]
Needs: Python 3.8+ to launch, Blender 3.6+ (Decimate modifier). Saves each .blend in place (--dry saves nothing).
One line of JSON per file: each mesh's faces at the three levels, what was skipped and why.
"""
import json
import os
import shutil
import re
import subprocess
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

BLENDER = kitconfig.blender_exe()
MARK = "MAKE_LODS "
LEVEL = re.compile(r"_LOD(\d+)$")
# The share of the first level's faces each level keeps, and the fewest it's taken to. A small prop's LOD2 at 5% (or a box)
# was tried on a small can: a crumpled, black-faceted lump. 15% keeps its silhouette, so every mesh gets it.
RATIO = {1: 0.5, 2: 0.15}
FLOOR = {1: 48, 2: 24}


def target_ratio(faces, level):
    """The decimate ratio for a mesh of this many faces at this level (1 or 2): its share, never under the floor."""
    if faces <= 0:
        return 1.0
    want = max(faces * RATIO[level], min(faces, FLOOR[level]))
    return min(1.0, want / faces)


def is_level(name):
    return LEVEL.search(name) is not None


def lod_collection(bpy, level):
    name = f"LOD{level}"
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    lc = bpy.context.view_layer.layer_collection.children.get(name)
    if lc is not None:
        lc.hide_viewport = True  # the eye: hidden, but in the view layer, so the FBX export still writes it
    return col


def decimated(bpy, ob, level, ratio, rigged):
    """A copy of ob, decimated by ratio, as level `level`; returns it."""
    copy = ob.copy()
    copy.data = ob.data.copy()
    copy.data.name = f"{ob.data.name}_LOD{level}"
    copy.name = f"{ob.name}_LOD{level}"
    copy.animation_data_clear()
    for col in list(copy.users_collection):
        col.objects.unlink(copy)
    lod_collection(bpy, level).objects.link(copy)
    if not rigged:
        # A child at no offset: its world is its parent's.
        from mathutils import Matrix
        copy.parent = ob
        copy.parent_type = "OBJECT"
        copy.matrix_parent_inverse = Matrix.Identity(4)
        copy.matrix_basis = Matrix.Identity(4)
    # Only the decimation is applied (first, so before any Armature modifier); the rest of the stack stays as LOD0's.
    mod = copy.modifiers.new("LODDecimate", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = False
    while copy.modifiers[0] != mod:
        with bpy.context.temp_override(object=copy, active_object=copy):
            bpy.ops.object.modifier_move_up(modifier=mod.name)
    with bpy.context.temp_override(object=copy, active_object=copy, selected_objects=[copy]):
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return copy


def remove_levels(bpy):
    gone = 0
    for ob in [o for o in bpy.data.objects if is_level(o.name) and o.type == "MESH"]:
        data = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if data is not None and data.users == 0:
            bpy.data.meshes.remove(data)
        gone += 1
    return gone


def in_blender(argv):
    import bpy
    redo, dry = "--redo" in argv, "--dry" in argv
    out = {"file": os.path.basename(bpy.data.filepath), "meshes": [], "skipped": []}
    # Some files were saved in Edit mode (the bench, the barn owl): a modifier can only be applied in Object mode.
    if bpy.context.mode != "OBJECT" and bpy.context.object is not None:
        with bpy.context.temp_override(active_object=bpy.context.object, object=bpy.context.object):
            bpy.ops.object.mode_set(mode="OBJECT")
        out["was_in"] = "edit mode"
    if redo and not dry:
        out["removed"] = remove_levels(bpy)
    names = {o.name for o in bpy.data.objects}
    sources = [o for o in bpy.context.scene.objects
               if o.type == "MESH" and not o.name.startswith("COL_") and not is_level(o.name)]
    made = 0
    for ob in sources:
        faces = len(ob.data.polygons)
        rigged = any(m.type == "ARMATURE" for m in ob.modifiers)
        if faces == 0:
            out["skipped"].append({"mesh": ob.name, "why": "no faces"})
            continue
        if ob.data.shape_keys is not None:
            out["skipped"].append({"mesh": ob.name, "why": "shape keys (a modifier can't be applied under them)"})
            continue
        if f"{ob.name}_LOD1" in names and f"{ob.name}_LOD2" in names:
            out["skipped"].append({"mesh": ob.name, "why": "has its levels (--redo makes them again)"})
            continue
        row = {"mesh": ob.name, "rigged": rigged, "faces": [faces]}
        for level in (1, 2):
            ratio = target_ratio(faces, level)
            if dry:
                row["faces"].append(round(faces * ratio))
                continue
            copy = decimated(bpy, ob, level, ratio, rigged)
            row["faces"].append(len(copy.data.polygons))
            made += 1
        out["meshes"].append(row)
    if made and not dry:
        bpy.ops.wm.save_mainfile(filepath=bpy.data.filepath, check_existing=False, compress=True)
        out["saved"] = True
    print(MARK + json.dumps(out), flush=True)


def from_shell(args):
    flags = [a for a in args if a.startswith("--")]
    files = [a for a in args if not a.startswith("--")]
    bad = 0
    for f in files:
        try:
            r = subprocess.run([BLENDER, "-b", "--factory-startup", f, "--python", os.path.abspath(__file__), "--", *flags],
                               capture_output=True, text=True, timeout=int(kitconfig.get("KIT_LOD_TIMEOUT_S", "600")))
            line = next((ln for ln in r.stdout.splitlines() if ln.startswith(MARK)), None)
            if line:
                print(line[len(MARK):], flush=True)
                continue
            err = (r.stderr or r.stdout)[-600:]
        except subprocess.TimeoutExpired:
            err = "timed out"
        bad += 1
        print(json.dumps({"file": os.path.basename(f), "path": f, "error": err}), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        bpy = None
    if bpy is not None:
        in_blender(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    else:
        sys.exit(from_shell(sys.argv[1:]))
