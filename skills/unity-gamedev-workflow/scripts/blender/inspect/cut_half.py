"""Keeps one half of a model, cut through its middle along an axis: to send a tool or a check one side of a symmetric model.

    blender -b --factory-startup --python cut_half.py -- <in.glb> <out dir> <x|y> <lo|hi>

Writes <out dir>/model.glb and prints where it cut. Needs Blender 3.6+.
"""
import bpy, bmesh, sys, os
args = sys.argv[sys.argv.index("--") + 1:]
src, out, axis, keep = args[0], args[1], "xyz".index(args[2]), args[3]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
mid = (min(p[axis] for p in pts) + max(p[axis] for p in pts)) / 2
for o in meshes:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    mw = o.matrix_world
    gone = [v for v in bm.verts if ((mw @ v.co)[axis] > mid) == (keep == "lo")]
    bmesh.ops.delete(bm, geom=gone, context="VERTS")
    bm.to_mesh(o.data)
    bm.free()
os.makedirs(out, exist_ok=True)
bpy.ops.export_scene.gltf(filepath=os.path.join(out, "model.glb"), export_format="GLB")
print("[half]", out, "cut at", round(mid, 3))
