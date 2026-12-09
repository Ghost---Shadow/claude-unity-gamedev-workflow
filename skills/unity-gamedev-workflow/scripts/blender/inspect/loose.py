"""A model's loose parts (pieces not joined to the rest), the 25 biggest with their faces, centre and size: for stray bits
and things a generator fused or left floating.

    blender -b --factory-startup --python loose.py -- <model.glb>
Needs Blender 3.6+.
"""
import bpy, sys
args = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=args[0])
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.context.view_layer.objects.active = meshes[0]
for o in meshes: o.select_set(True)
bpy.ops.object.join()
o = bpy.context.view_layer.objects.active
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.separate(type="LOOSE")
bpy.ops.object.mode_set(mode="OBJECT")
parts = [p for p in bpy.context.scene.objects if p.type == "MESH"]
print("PARTS", len(parts))
from mathutils import Vector
rows = []
for p in parts:
    vs = [p.matrix_world @ v.co for v in p.data.vertices]
    lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    rows.append((len(p.data.polygons), lo, hi))
rows.sort(key=lambda r: -r[0])
for n, lo, hi in rows[:25]:
    s = hi - lo
    print(f"PART {n:6d} faces  centre ({(lo.x+hi.x)/2:.2f},{(lo.y+hi.y)/2:.2f},{(lo.z+hi.z)/2:.2f}) size ({s.x:.2f},{s.y:.2f},{s.z:.2f})")
