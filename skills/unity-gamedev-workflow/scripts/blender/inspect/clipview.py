"""An animation clip of an FBX, posed at four points through it and pictured from the side: to see a clip without Unity.

    blender -b --factory-startup --python clipview.py -- <model.fbx> <clip> <out dir>

<clip> is the take's name ("Walk", or "Armature|Walk"). Writes <clip>_0.png to <clip>_3.png. A .blend model's clips are
its Actions: open it in Blender instead, or convert it as Unity does (check_blends.py --keep). Needs Blender 3.6+.
"""
import bpy, sys, os, math
from mathutils import Vector
args = sys.argv[sys.argv.index("--") + 1:]
fbx, clip, out = args[0], args[1], args[2]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.fbx(filepath=fbx)
arm = next(o for o in sc.objects if o.type == "ARMATURE")
act = next(a for a in bpy.data.actions if a.name.endswith("|" + clip) or a.name == clip)
arm.animation_data_create(); arm.animation_data.action = act
f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.type = "ORTHO"; cam.data.ortho_scale = 3.2
sc.camera = cam
sc.render.engine = "CYCLES"  # CPU only: never an AMD GPU (it blue-screened some machines)
sc.cycles.device = "CPU"
sc.cycles.samples = 16
sc.cycles.use_denoising = False
if sc.world is None: sc.world = bpy.data.worlds.new("PreviewWorld")
sc.world.use_nodes = True
_bg = sc.world.node_tree.nodes.get("Background")
if _bg is not None: _bg.inputs[0].default_value = (0.8, 0.8, 0.8, 1.0); _bg.inputs[1].default_value = 1.4
sc.display.shading.color_type = "TEXTURE"
sc.render.resolution_x = 640; sc.render.resolution_y = 360
cam.location = (8, 0, 0.9); cam.rotation_euler = (math.pi/2, 0, math.pi/2)
os.makedirs(out, exist_ok=True)
for k in range(4):
    sc.frame_set(f0 + int((f1 - f0) * k / 4))
    sc.render.filepath = os.path.join(out, f"{clip}_{k}.png")
    bpy.ops.render.render(write_still=True)
print("done", f0, f1)
