"""Front, side and top pictures of a model (.glb or .fbx) in its rest pose, to judge its shape and size; prints its size.

    blender -b --factory-startup --python views.py -- <out.png> <model>

Writes <out>_front.png, <out>_side.png and <out>_top.png (orthographic, Cycles on the CPU). Needs Blender 3.6+.
"""
import bpy, sys, os, math
from mathutils import Vector
args = sys.argv[sys.argv.index("--") + 1:]
out, f = args[0], args[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
if f.endswith(".glb"):
    bpy.ops.import_scene.gltf(filepath=f)
else:
    bpy.ops.import_scene.fbx(filepath=f)
arm = next((o for o in scene.objects if o.type == "ARMATURE"), None)
if arm and arm.animation_data:
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
bpy.context.view_layer.update()
pts = []
dg = bpy.context.evaluated_depsgraph_get()
for o in [o for o in scene.objects if o.type == "MESH"]:
    e = o.evaluated_get(dg)
    m = e.to_mesh()
    pts += [o.matrix_world @ v.co for v in m.vertices]
    e.to_mesh_clear()
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
c = (lo + hi) / 2
print("[size]", tuple(round(v, 3) for v in (hi - lo)))
size = max(hi - lo) * 1.1
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(cam)
cam.data.type = "ORTHO"
cam.data.ortho_scale = size
scene.camera = cam
scene.render.engine = "CYCLES"  # CPU only: never an AMD GPU (it blue-screened some machines)
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.cycles.use_denoising = False
if scene.world is None: scene.world = bpy.data.worlds.new("PreviewWorld")
scene.world.use_nodes = True
_bg = scene.world.node_tree.nodes.get("Background")
if _bg is not None: _bg.inputs[0].default_value = (0.8, 0.8, 0.8, 1.0); _bg.inputs[1].default_value = 1.4
scene.display.shading.color_type = "TEXTURE"
scene.display.shading.light = "STUDIO"
scene.render.resolution_x = scene.render.resolution_y = 500
views = {
    "front": ((c.x, lo.y - 10, c.z), (math.pi / 2, 0, 0)),       # looking +Y
    "side": ((hi.x + 10, c.y, c.z), (math.pi / 2, 0, math.pi / 2)),  # looking -X
    "top": ((c.x, c.y, hi.z + 10), (0, 0, 0)),
}
base = os.path.splitext(out)[0]
for k, (loc, rot) in views.items():
    cam.location = loc
    cam.rotation_euler = rot
    scene.render.filepath = base + "_" + k + ".png"
    bpy.ops.render.render(write_still=True)
print("[views]", base)
