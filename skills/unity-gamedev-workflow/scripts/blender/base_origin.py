"""Puts a static model's origin at its base: the scene's lowest point at z 0 and its footprint centred on x 0,
y 0, with nothing about its shape or size changed. Unity's model root is the scene's origin, so that's where a placer
puts the model, and a model whose base isn't there floats or sinks. (Measure with mesh_extent.py first).

Only the root objects move: a mesh root with no children has the offset written into its mesh (so its own origin stays at
the scene's origin, however Unity collapses a single root), any other root is moved as a whole. Rigged models are
refused: a rig's origin is its feet by design, and its clips are keyed about it.

    python base_origin.py <a.blend> [b.blend ...]      (runs Blender itself, one file at a time)
Needs: Python 3.8+ to launch, Blender 3.6+ (KIT_BLENDER_EXE, else `blender` on PATH). mesh_extent.py must sit beside it. Saves each .blend in place.
Prints "MOVED <file> by (dx, dy, dz)", "ALREADY <file>" or "SKIPPED <file>: why". Measure again after:
    python mesh_extent.py <a.blend>
"""
import os
import shutil
import subprocess
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

BLENDER = kitconfig.blender_exe()
MARK = "BASE_ORIGIN "
TOLERANCE = 0.001  # metres (Blender units): closer than this is already at the base


def in_blender():
    import bpy
    from mathutils import Matrix, Vector
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from mesh_extent import extent
    name = os.path.basename(bpy.data.filepath)
    if any(ob.type == "ARMATURE" for ob in bpy.context.scene.objects):
        print(MARK + f"SKIPPED {name}: rigged (a rig's origin is its feet; its clips are keyed about it)")
        return
    (lo, _), (x0, x1), (y0, y1) = extent(bpy, footprint=True)
    shift = Vector((-(x0 + x1) / 2, -(y0 + y1) / 2, -lo))
    if shift.length < TOLERANCE:
        print(MARK + f"ALREADY {name}")
        return
    for ob in [o for o in bpy.context.scene.objects if o.parent is None]:
        if ob.type in ("CAMERA", "LIGHT"):
            continue
        if ob.type == "MESH" and not ob.children and ob.data.users == 1:
            local = ob.matrix_world.inverted().to_3x3() @ shift
            ob.data.transform(Matrix.Translation(local))
            ob.data.update()
        else:
            ob.matrix_world = Matrix.Translation(shift) @ ob.matrix_world
    bpy.context.view_layer.update()
    bpy.context.preferences.filepaths.save_version = 0  # no .blend1 beside it for Unity to find
    bpy.ops.wm.save_mainfile(compress=True)
    print(MARK + f"MOVED {name} by ({shift.x:.4f}, {shift.y:.4f}, {shift.z:.4f})")


def from_shell(files):
    for f in files:
        r = subprocess.run([BLENDER, "-b", "--factory-startup", f, "--python", os.path.abspath(__file__)],
                           capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
        for line in r.stdout.splitlines():
            if line.startswith(MARK):
                print(line[len(MARK):])
                break
        else:
            print(f"FAILED {os.path.basename(f)}: " + (r.stderr or r.stdout)[-400:])


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        in_blender()
    except ImportError:
        from_shell(sys.argv[1:])
