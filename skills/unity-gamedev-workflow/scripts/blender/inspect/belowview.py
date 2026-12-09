"""Each model seen from straight below, in its rest pose: for holes, open bottoms and floating feet a side view hides.

    blender -b --factory-startup --python belowview.py -- <out dir> <model> [<model>...]

Writes <out dir>/<model file name>_below.png per model (.glb or .fbx), orthographic, Cycles on the CPU. Needs Blender 3.6+.
"""
import bpy, sys, os, math
from mathutils import Vector
args = sys.argv[sys.argv.index("--") + 1:]
out = args[0]
for f in args[1:]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    if f.endswith(".glb"):
        bpy.ops.import_scene.gltf(filepath=f)
    else:
        bpy.ops.import_scene.fbx(filepath=f)
    meshes = [o for o in scene.objects if o.type == "MESH"]
    arm = next((o for o in scene.objects if o.type == "ARMATURE"), None)
    if arm and arm.animation_data:
        arm.animation_data.action = None
        for pb in arm.pose.bones:
            pb.matrix_basis.identity()
    bpy.context.view_layer.update()
    pts = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in meshes:
        e = o.evaluated_get(dg)
        m = e.to_mesh()
        pts += [o.matrix_world @ v.co for v in m.vertices]
        e.to_mesh_clear()
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    c = (lo + hi) / 2
    size = max(hi.x - lo.x, hi.y - lo.y) * 1.05
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = size
    cam.location = (c.x, c.y, lo.z - 5)
    cam.rotation_euler = (3.14159, 0, 0)
    scene.camera = cam
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    scene.collection.objects.link(sun)
    scene.render.engine = "CYCLES"  # CPU only: never an AMD GPU (it blue-screened some machines)
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    if scene.world is None: scene.world = bpy.data.worlds.new("PreviewWorld")
    scene.world.use_nodes = True
    _bg = scene.world.node_tree.nodes.get("Background")
    if _bg is not None: _bg.inputs[0].default_value = (0.8, 0.8, 0.8, 1.0); _bg.inputs[1].default_value = 1.4
    scene.display.shading.color_type = "TEXTURE"
    scene.render.resolution_x = scene.render.resolution_y = 600
    name = os.path.splitext(os.path.basename(f))[0]
    scene.render.filepath = os.path.join(out, name + "_below.png")
    bpy.ops.render.render(write_still=True)
    print("[top]", name)
