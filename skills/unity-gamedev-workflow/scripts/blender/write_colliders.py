"""Writes colliders into model .blend files as COL_ objects, so they can be fixed by hand in Blender and Unity builds the real
colliders from them on import (unity editor script: unity/csharp/Editor/BlendColliders.cs).

  python write_colliders.py --models <folder> --shapes shapes.json            # every model in the shapes file
  python write_colliders.py --models <folder> --shapes shapes.json barrel     # only these ids
  python write_colliders.py ... --force                                       # write over COL_ objects already there (hand edits go)
  python write_colliders.py --models <folder> --list [--inventory in_blends.json]   # only record what every .blend has

Models are looked up as <folder>/<id>/<id>.blend (the folder is --models, else KIT_MODELS_DIR). Runs Blender in the
background (KIT_BLENDER_EXE, else `blender` on PATH), CPU only, nothing rendered. A .blend that already has COL_ objects is left
alone unless --force: once written, the .blend is the source, edited by hand. Saves with no .blend1.
With --inventory <file> it also writes a JSON file of every model's COL_ object names (for tests that read it without Blender).
Needs: Python 3.8+ to launch, Blender 3.6 or newer.

The shapes file: {"models": [{"id": "<id>", "shapes": [shape, ...]}, ...]} (a list, so Unity's JsonUtility reads it), each shape
in the model's game frame (x its right, y up, z its front, the way the game faces it; origin at its bounds' bottom centre;
metres of the model as made):
  {"kind": "Box", "name": "Body", "center": [x, y, z], "size": [x, y, z], "rotation": [x, y, z]}   # rotation optional (Unity Euler degrees)
  {"kind": "Sphere", "name": "Head", "center": [...], "radius": r}
  {"kind": "Capsule", "name": "Post", "center": [...], "radius": r, "height": h, "direction": 0|1|2}
  {"kind": "Mesh" | "Convex", "name": "Body", "source": "self"}   # a copy of the model's own mesh
  optional on any: "role": "HIT" | "HURT", "trigger": true
Each becomes COL_<Kind>_<name>[_HIT|_HURT][_TRIG], a child of the model's main object, on the "Colliders" collection (not
rendered), drawn as wire in front of the model. The Unity importer (unity/csharp/Editor/BlendColliders.cs) sizes each collider from that
object's mesh bounds, so a box's mesh is the box, a capsule's is a capsule along its longest side.
"""
import json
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

HERE = os.path.dirname(os.path.abspath(__file__))
SHAPES = os.path.join(HERE, "shapes.json")
BLENDER = kitconfig.blender_exe()
PREFIX = "COL_"
COLLECTION = "Colliders"
TIMEOUT = 1800


def col_name(shape):
    role = shape.get("role", "")
    return (PREFIX + shape["kind"] + "_" + shape["name"] + ("_" + role if role else "") + ("_TRIG" if shape.get("trigger") else ""))


# ---------------------------------------------------------------------------------------------------------------------
# Outside Blender: run it.
# ---------------------------------------------------------------------------------------------------------------------

def launch(argv):
    cmd = [BLENDER, "-b", "--factory-startup", "--python", os.path.abspath(__file__), "--"] + argv
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
    out = r.stdout + r.stderr
    for line in out.splitlines():
        if line.startswith("write_colliders:"):
            print(line)
    if r.returncode != 0 or "write_colliders: done" not in out:
        print(out[-3000:])
        sys.exit(1)


# ---------------------------------------------------------------------------------------------------------------------
# Inside Blender.
# ---------------------------------------------------------------------------------------------------------------------

def inside(argv):
    import bpy
    import bmesh
    from mathutils import Matrix, Vector

    force = "--force" in argv
    only_list = "--list" in argv
    def option(flag, default=None):
        return os.path.abspath(argv[argv.index(flag) + 1]) if flag in argv else default

    shapes_path = option("--shapes", SHAPES)
    ART = option("--models", kitconfig.get("KIT_MODELS_DIR"))
    if not ART:
        raise SystemExit("write_colliders: say where the models are: --models <folder> (or KIT_MODELS_DIR); each is <folder>/<id>/<id>.blend")
    IN_BLENDS = option("--inventory")
    ids = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] not in ("--shapes", "--models", "--inventory"))]
    doc = json.load(open(shapes_path)) if not only_list else {"models": []}
    models = {m["id"]: m["shapes"] for m in doc["models"]}
    todo = [] if only_list else (ids or sorted(models))

    bpy.context.preferences.filepaths.save_version = 0  # no <name>.blend1 beside it

    # The game frame (Unity's, after the game's turn to face the model's front +Z) to Blender's: Unity reads Blender's -Y
    # front as its -Z (then turned) and mirrors x for its left hand: game (x, y, z) = Blender (-x, z, -y).
    G2B = Matrix(((-1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0)))

    def unity_euler(deg):
        x, y, z = (math.radians(a) for a in (deg or [0.0, 0.0, 0.0]))
        rx = Matrix(((1, 0, 0), (0, math.cos(x), -math.sin(x)), (0, math.sin(x), math.cos(x))))
        ry = Matrix(((math.cos(y), 0, math.sin(y)), (0, 1, 0), (-math.sin(y), 0, math.cos(y))))
        rz = Matrix(((math.cos(z), -math.sin(z), 0), (math.sin(z), math.cos(z), 0), (0, 0, 1)))
        return ry @ rx @ rz  # Unity's Quaternion.Euler: z, then x, then y

    def game_axis(i):
        """Blender's axis (0 x, 1 y, 2 z) along game axis i."""
        return (0, 2, 1)[i]

    def box_mesh(name, half):
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co = Vector((v.co.x * 2 * half[0], v.co.y * 2 * half[1], v.co.z * 2 * half[2]))
        bm.to_mesh(me)
        bm.free()
        return me

    def sphere_mesh(name, radius):
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=radius)
        bm.to_mesh(me)
        bm.free()
        return me

    def capsule_mesh(name, radius, length, axis):
        """A capsule length long (end to end, at least 2 r) along Blender axis 0/1/2, made of rings."""
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        half = max(length * 0.5 - radius, 0.0)
        seg, rings = 16, 4
        profile = []  # (along, out)
        for i in range(rings, -1, -1):
            a = math.pi * 0.5 * i / rings
            profile.append((-half - radius * math.sin(a), radius * math.cos(a)))
        for i in range(0, rings + 1):
            a = math.pi * 0.5 * i / rings
            profile.append((half + radius * math.sin(a), radius * math.cos(a)))
        loops = []
        for along, out in profile:
            ring = []
            for j in range(seg if out > 1e-6 else 1):
                t = 2 * math.pi * j / seg
                p = [0.0, 0.0, 0.0]
                p[axis] = along
                p[(axis + 1) % 3] = out * math.cos(t)
                p[(axis + 2) % 3] = out * math.sin(t)
                ring.append(bm.verts.new(p))
            loops.append(ring)
        for a, b in zip(loops, loops[1:]):
            if len(a) == 1 and len(b) > 1:
                for j in range(seg):
                    bm.faces.new((a[0], b[j], b[(j + 1) % seg]))
            elif len(b) == 1 and len(a) > 1:
                for j in range(seg):
                    bm.faces.new((a[j], b[0], a[(j + 1) % seg]))
            elif len(a) > 1 and len(b) > 1:
                for j in range(seg):
                    bm.faces.new((a[j], b[j], b[(j + 1) % seg], a[(j + 1) % seg]))
        bm.normal_update()
        bm.to_mesh(me)
        bm.free()
        return me

    def collection(scene):
        coll = bpy.data.collections.get(COLLECTION)
        if coll is None:
            coll = bpy.data.collections.new(COLLECTION)
        if coll.name not in scene.collection.children:
            scene.collection.children.link(coll)
        coll.hide_render = True
        return coll

    def write(model_id, shapes):
        path = os.path.join(ART, model_id, model_id + ".blend")
        if not os.path.isfile(path):
            print(f"write_colliders: {model_id}: no .blend", flush=True)
            return False
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        scene = bpy.context.scene
        main = bpy.data.objects.get(model_id)
        if main is None or main.type != "MESH":
            print(f"write_colliders: {model_id}: no main object named {model_id}", flush=True)
            return False
        had = [o for o in bpy.data.objects if o.name.startswith(PREFIX)]
        if had and not force:
            print(f"write_colliders: {model_id}: keeps its {len(had)} COL_ objects (--force to write over)", flush=True)
            return False
        for o in had:
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
        # The model's bounds' bottom centre (every mesh of it, the wheels too), in Blender's world.
        lo, hi = [1e9] * 3, [-1e9] * 3
        for o in bpy.data.objects:
            if o.type != "MESH" or o.name.startswith(PREFIX):
                continue
            for v in o.data.vertices:
                p = o.matrix_world @ v.co
                for i in range(3):
                    lo[i] = min(lo[i], p[i])
                    hi[i] = max(hi[i], p[i])
        base = Vector(((lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5, lo[2]))
        coll = collection(scene)
        for shape in shapes:
            name = col_name(shape)
            kind = shape["kind"]
            if kind in ("Mesh", "Convex"):
                # A copy of the model's own mesh, not linked: Unity would name the one mesh both use after the first node (COL_
                # sorts first) and the model's mesh would change its name; and a copy can be thinned by hand without the look.
                me = main.data.copy()
                me.name = name
                me.materials.clear()
                while me.uv_layers:
                    me.uv_layers.remove(me.uv_layers[0])
                ob = bpy.data.objects.new(name, me)
                local = Matrix.Identity(4)
            else:
                centre = base + G2B @ Vector(shape["center"])
                turn = G2B @ unity_euler(shape.get("rotation")) @ G2B.transposed()
                world = Matrix.Translation(centre) @ turn.to_4x4()
                if kind == "Box":
                    s = shape["size"]
                    me = box_mesh(name, (s[0] * 0.5, s[2] * 0.5, s[1] * 0.5))
                elif kind == "Sphere":
                    me = sphere_mesh(name, shape["radius"])
                elif kind == "Capsule":
                    r, h = shape["radius"], shape["height"]
                    me = capsule_mesh(name, r, max(h, 2 * r), game_axis(int(shape.get("direction", 1))))
                else:
                    raise ValueError(f"{model_id}: unknown kind {kind}")
                ob = bpy.data.objects.new(name, me)
                local = main.matrix_world.inverted() @ world
            coll.objects.link(ob)
            ob.parent = main
            ob.matrix_parent_inverse = Matrix.Identity(4)
            ob.matrix_basis = local
            ob.display_type = "WIRE"
            ob.show_in_front = True
            ob.hide_render = True
        bpy.ops.wm.save_mainfile(filepath=path, check_existing=False)
        print(f"write_colliders: {model_id}: wrote {', '.join(col_name(s) for s in shapes)}", flush=True)
        return True

    wrote = 0
    for model_id in todo:
        if model_id not in models:
            print(f"write_colliders: {model_id}: not in {shapes_path}", flush=True)
            continue
        wrote += 1 if write(model_id, models[model_id]) else 0

    # What every .blend has now, for the tests (read from an empty file: Blender won't load from the one that's open).
    bpy.ops.wm.read_factory_settings(use_empty=True)
    found = {}
    for model_id in sorted(os.listdir(ART)):
        path = os.path.join(ART, model_id, model_id + ".blend")
        if not os.path.isfile(path):
            continue
        with bpy.data.libraries.load(path, link=False) as (data_from, _):
            names = sorted(n for n in data_from.objects if n.startswith(PREFIX))
        if names:
            found[model_id] = names
    if IN_BLENDS:
        with open(IN_BLENDS, "w") as fh:
            json.dump({"about": "Each model's COL_ objects, as its .blend has them (write_colliders.py --list --inventory writes this).",
                       "models": [{"id": k, "names": found[k]} for k in sorted(found)]}, fh, indent=1)
    print(f"write_colliders: wrote {wrote}; {len(found)} .blend files have COL_ objects", flush=True)
    print("write_colliders: done", flush=True)


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        in_blender = True
    except ImportError:
        in_blender = False
    if in_blender:
        inside(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    else:
        launch(sys.argv[1:])
