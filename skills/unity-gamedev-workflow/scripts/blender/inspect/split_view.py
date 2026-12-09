"""A vehicle's FBX pictured with its wheels coloured apart from its body (side, three-quarter and from under): to check the
wheels came out as meshes of their own (named Wheel*), apart from the body.

    blender -b --factory-startup --python split_view.py -- <vehicle.fbx> <out dir> [--body]

--body hides the wheels. Writes side.png, three_quarter.png and under.png. Needs Blender 3.6+.
The "Wheel" prefix is the convention to change for other split parts (grep for it below).
"""
import bpy, sys, math, os
from mathutils import Vector
args = sys.argv[sys.argv.index("--") + 1:]
fbx, out = args[0], args[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=fbx)
scene = bpy.context.scene
scene.render.engine = "CYCLES"  # CPU only: never an AMD GPU (it blue-screened some machines)
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.cycles.use_denoising = False
if scene.world is None: scene.world = bpy.data.worlds.new("PreviewWorld")
scene.world.use_nodes = True
_bg = scene.world.node_tree.nodes.get("Background")
if _bg is not None: _bg.inputs[0].default_value = (0.8, 0.8, 0.8, 1.0); _bg.inputs[1].default_value = 1.4
scene.display.shading.color_type = "OBJECT"
scene.render.resolution_x, scene.render.resolution_y = 640, 400
objs = [o for o in scene.objects if o.type == "MESH"]
for o in objs:
    o.color = (0.9, 0.3, 0.2, 1) if o.name.startswith("Wheel") else (0.75, 0.78, 0.82, 1)
pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
lo = Vector((min(p[i] for p in pts) for i in range(3))); hi = Vector((max(p[i] for p in pts) for i in range(3)))
target = (lo + hi) / 2
reach = max(hi - lo) * 1.2
cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = reach
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
world = bpy.data.worlds.new("w"); scene.world = world; world.color = (0.1, 0.1, 0.12)
for o in objs:
    o.hide_render = o.name.startswith("Wheel") and "--body" in args
for label, yaw, elev in (("side", 90, 0.0), ("three_quarter", 35, 0.35), ("under", 60, -0.6)):
    a = math.radians(yaw)
    pos = target + Vector((math.sin(a), -math.cos(a), elev)).normalized() * reach * 3
    cam.location = pos
    cam.rotation_euler = (target - pos).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(out, f"{label}.png")
    bpy.ops.render.render(write_still=True)
