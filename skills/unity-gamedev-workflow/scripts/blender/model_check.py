"""
A quality check for a bought, scanned or generated model, in Blender: imports it (.glb/.gltf/.fbx/.obj), joins it into one
mesh with every transform baked in, optionally cleans it (weld by distance, normals out), stands it on the ground at the
size you want, reports it (triangles, materials, textures, size) and renders it from four sides next to a 1.75 m scale
figure, and optionally exports an FBX (plus its colour texture) for Unity.

  blender -b --factory-startup --python model_check.py -- <model> <preview dir> <x> <y> <z> [--fbx-out <dir>] [--name <name>]
          [--turn <degrees>] [--flip] [--clean] [--budget <triangles>] [--cut-above <share>] [--cut-below <share>]

<x> <y> <z> are the size wanted in metres, Unity axes (y up, z forward). The model is scaled to its height <y>, keeping its
proportions, and the report says how the rest (width x, depth z) compares: "CHECK size". It is stood on z = 0, centred.
  --turn <deg>   turn it about the vertical (default 0; a source that faces +X needs -90 to face Blender's front, -Y)
  --flip         head over heels, for a model made upside down
  --clean        merge by distance (1e-5), recalculate normals outward, drop custom normals, shade smooth by angle (40)
  --budget N     as --clean, then collapse to about N triangles and shade smooth at 60 degrees
  --cut-above S  take off everything above that share (0..1) of its height and close the hole (--cut-below: the same underneath)
  --fbx-out DIR  also write DIR/<name>.fbx and DIR/<name>_BaseColor.png (the first colour image found)
Writes <preview dir>/front.png, three_quarter.png, side.png, back.png. Cycles on the CPU only (never an AMD GPU).
Needs: Blender 3.6+ (4.1+ for --clean/--budget's smooth-by-angle operator), numpy only for the texture write (ships with Blender).
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:]
if len(args) < 5:
    sys.exit(__doc__)
SRC, PREVIEW = os.path.abspath(args[0]), os.path.abspath(args[1])
WANT = Vector((float(args[2]), float(args[4]), float(args[3])))  # Blender: x, y (depth), z (up)


def opt(flag, default=None):
    return args[args.index(flag) + 1] if flag in args else default


FBX_DIR = os.path.abspath(opt("--fbx-out")) if opt("--fbx-out") else None
NAME = opt("--name") or os.path.splitext(os.path.basename(SRC))[0]

bpy.ops.wm.read_factory_settings(use_empty=True)
ext = os.path.splitext(SRC)[1].lower()
if ext == ".fbx":
    bpy.ops.import_scene.fbx(filepath=SRC)
elif ext in (".glb", ".gltf"):
    bpy.ops.import_scene.gltf(filepath=SRC)
elif ext == ".obj":
    (bpy.ops.wm.obj_import if hasattr(bpy.ops.wm, "obj_import") else bpy.ops.import_scene.obj)(filepath=SRC)
else:
    sys.exit(f"model_check: can't read {ext} files")
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if not meshes:
    sys.exit("model_check: no mesh in " + SRC)
for o in bpy.context.scene.objects:
    o.select_set(o in meshes)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1:
    bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
# Bake every parent transform in, then drop the empties.
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
for o in list(bpy.context.scene.objects):
    if o != obj:
        bpy.data.objects.remove(o)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
obj.name = NAME

obj.data.transform(Matrix.Rotation(math.radians(float(opt("--turn", 0.0))), 4, "Z"))
budget = int(opt("--budget", 0))
if "--clean" in args or budget:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    if obj.data.has_custom_normals:
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    triangles = sum(len(f.vertices) - 2 for f in obj.data.polygons)
    if budget and triangles > budget:
        collapse = obj.modifiers.new("Budget", "DECIMATE")
        collapse.decimate_type = "COLLAPSE"
        collapse.ratio = budget / triangles
        collapse.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=collapse.name)
    try:
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(60 if budget else 40))
    except (AttributeError, RuntimeError):
        print("CHECK note: shade_smooth_by_angle is not in this Blender; shading left as it was")
if "--flip" in args:
    obj.data.transform(Matrix.Rotation(math.pi, 4, "X"))


def cut(share, above):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    zs = [v.co.z for v in bm.verts]
    line = min(zs) + (max(zs) - min(zs)) * share
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if (v.co.z > line if above else v.co.z < line)], context="VERTS")
    bmesh.ops.holes_fill(bm, edges=bm.edges, sides=0)
    bm.to_mesh(obj.data)
    bm.free()


if "--cut-above" in args:
    cut(float(opt("--cut-above")), True)
if "--cut-below" in args:
    cut(float(opt("--cut-below")), False)

me = obj.data
tris = sum(len(p.vertices) - 2 for p in me.polygons)
lo = Vector((min(v.co[i] for v in me.vertices) for i in range(3)))
hi = Vector((max(v.co[i] for v in me.vertices) for i in range(3)))
size = hi - lo
scale = WANT.z / size.z  # to the height wanted; the report says how the rest fits
centre = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
for v in me.vertices:
    v.co = (v.co - centre) * scale
size *= scale

mats = [m.name for m in bpy.data.materials if m.users]
images = [i.name for i in bpy.data.images if i.size[0]]
print(f"CHECK triangles {tris}, materials {len(mats)} {mats}, textures {len(images)} {images}")
print(f"CHECK size {size.x:.2f} x {size.z:.2f} x {size.y:.2f} m (x, height, z); wanted {WANT.x:.2f} x {WANT.z:.2f} x {WANT.y:.2f}; "
      f"x is {size.x / WANT.x * 100:.0f}% and z {size.y / WANT.y * 100:.0f}% of wanted")

os.makedirs(PREVIEW, exist_ok=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"  # CPU only: never an AMD GPU (its driver blue-screened some machines)
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.cycles.use_denoising = False
try:
    bpy.context.preferences.addons["cycles"].preferences.compute_device_type = "NONE"
except Exception:
    pass
scene.view_settings.view_transform = "Standard"  # the default AgX greys the colours; the engine shows them as painted
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "TEXTURE"
scene.render.resolution_x = scene.render.resolution_y = 640
scene.render.film_transparent = False
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
_bg = world.node_tree.nodes.get("Background")
if _bg is not None:
    _bg.inputs[0].default_value = (0.82, 0.84, 0.86, 1.0)  # an even light from all round
    _bg.inputs[1].default_value = 1.4

figure_x = size.x / 2 + 0.6
bpy.ops.mesh.primitive_cylinder_add(radius=0.18, depth=1.75, location=(figure_x, 0, 0.875))
person = bpy.context.active_object
person.name = "ScaleFigure"

cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.type = "ORTHO"
reach = max(size.x + 1.6, size.y + 1.6, size.z, 1.75)
cam_data.ortho_scale = reach * 1.15
target = Vector(((figure_x + 0.2 - size.x / 2) / 2, 0, max(size.z, 1.75) / 2))
for label, yaw in (("front", 0), ("three_quarter", 35), ("side", 90), ("back", 180)):
    a = math.radians(yaw)
    pos = target + Vector((math.sin(a), -math.cos(a), 0.35)).normalized() * reach * 3
    cam.location = pos
    cam.rotation_euler = (target - pos).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(PREVIEW, f"{label}.png")
    bpy.ops.render.render(write_still=True)
print(f"CHECK renders in {PREVIEW}")

if FBX_DIR:
    bpy.data.objects.remove(person)
    bpy.data.objects.remove(cam)  # the preview camera stays out of the model: in Unity every placed copy would be a camera
    os.makedirs(FBX_DIR, exist_ok=True)
    colour = next((i for i in bpy.data.images if i.size[0] and i.packed_file), None)
    if colour is not None:
        colour.filepath_raw = os.path.join(FBX_DIR, f"{NAME}_BaseColor.png")
        colour.file_format = "PNG"
        colour.save()
        print(f"CHECK colour texture as {NAME}_BaseColor.png")
    bpy.ops.export_scene.fbx(filepath=os.path.join(FBX_DIR, NAME + ".fbx"), use_selection=False,
                             apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL",
                             axis_forward="-Z", axis_up="Y", path_mode="STRIP", mesh_smooth_type="FACE")
    print(f"CHECK FBX in {FBX_DIR}")
