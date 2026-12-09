"""A generated or scanned model made lighter by hand: welds it (merge by distance), turns its faces out, drops its custom
normals, collapses it to a triangle budget keeping its UVs, and shades it smooth by angle. A model can be made high and
brought down here rather than trusting a generator's own low-poly pass. (weld_and_clean.py is the fuller version.)

  blender -b --factory-startup --python decimate.py -- <in.glb> <out.glb> <triangles> [angle degrees, 40]
  Triangles 0 keeps them all, for the normals alone. Needs Blender 4.1+ (shade_smooth_by_angle operator).
"""
import bmesh, bpy, math, sys

args = sys.argv[sys.argv.index("--") + 1:]
source, out, budget = args[0], args[1], int(args[2])
angle = float(args[3]) if len(args) > 3 else 40.0

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=source)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.context.view_layer.objects.active = meshes[0]
for o in meshes:
    o.select_set(True)
if len(meshes) > 1:
    bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active

mesh = obj.data
bm = bmesh.new()
bm.from_mesh(mesh)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(mesh)
bm.free()
if mesh.has_custom_normals:
    bpy.ops.mesh.customdata_custom_splitnormals_clear()

before = sum(len(p.vertices) - 2 for p in mesh.polygons)
if budget > 0 and before > budget:
    collapse = obj.modifiers.new("Budget", "DECIMATE")
    collapse.decimate_type = "COLLAPSE"
    collapse.ratio = budget / before
    collapse.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=collapse.name)
bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle))
after = sum(len(p.vertices) - 2 for p in obj.data.polygons)
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True)
print(f"DECIMATED {before} to {after} triangles: {out}")
