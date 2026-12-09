"""A still of a model from its .blend, with every PBR map wired (edit_blends.py): Cycles on the CPU (never a weak or AMD GPU),
a three-quarter front view, soft light from all round and a low sun. Useful as the reference picture for a texturing tool,
and for before and after pictures of a model's maps.

  python model_still.py <model.blend> <out.png> [--size 768] [--samples 24] [--yaw 35] [--flat]
  --flat: no normal or mask map (the colour alone, lit).
Needs: Python 3.8+ to launch, Blender 3.6+ (KIT_BLENDER_EXE, else `blender` on PATH). The model's front is taken as -Y (Blender's).
"""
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

BLENDER = kitconfig.blender_exe()


def still(blend, out, size=768, samples=24, yaw=35.0, flat=False, timeout=600):
    """Plain Python: render it. True if the picture was written."""
    if os.path.isfile(out):
        os.remove(out)
    blend = os.path.abspath(blend)
    argv = [BLENDER, "-b", "--factory-startup", blend, "--python", os.path.abspath(__file__), "--",
            os.path.abspath(out), str(size), str(samples), str(yaw)] + (["--flat"] if flat else [])
    subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    return os.path.isfile(out)


def render(out, size, samples, yaw, flat):
    import bpy
    from mathutils import Vector
    scene = bpy.context.scene
    meshes = [o for o in scene.objects if o.type == "MESH"]
    if flat:
        for mat in bpy.data.materials:
            if not mat.node_tree:
                continue
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            for name, value in (("Normal", None), ("Roughness", 0.85), ("Metallic", 0.0)):
                for link in list(bsdf.inputs[name].links):
                    mat.node_tree.links.remove(link)
                if value is not None:
                    bsdf.inputs[name].default_value = value
            colour = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image
                           and n.image.colorspace_settings.name == "sRGB"), None)
            if colour is not None:
                mat.node_tree.links.new(colour.outputs["Color"], bsdf.inputs["Base Color"])
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    try:
        bpy.context.preferences.addons["cycles"].preferences.compute_device_type = "NONE"
    except Exception:
        pass
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.film_transparent = False
    world = bpy.data.worlds.new("StillWorld")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.78, 0.8, 0.82, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
    scene.world = world
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    mid, radius = (lo + hi) / 2, max((hi - lo).length / 2, 0.05)
    sun = bpy.data.objects.new("StillSun", bpy.data.lights.new("StillSun", "SUN"))
    scene.collection.objects.link(sun)
    sun.data.energy = 3.0
    sun.data.angle = math.radians(8)
    sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
    cam = bpy.data.objects.new("StillCam", bpy.data.cameras.new("StillCam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.lens = 50
    a = math.radians(yaw)
    direction = Vector((math.sin(a), -math.cos(a), 0.45)).normalized()  # the front is -Y
    fov = 2 * math.atan(36 / 2 / cam.data.lens)
    cam.location = mid + direction * (radius / math.sin(fov / 2)) * 1.05
    cam.rotation_euler = (mid - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start, cam.data.clip_end = radius * 0.01, radius * 50
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        args = sys.argv[1:]
        if len(args) < 2:
            sys.exit(__doc__)
        def opt(name, default):
            return type(default)(args[args.index(name) + 1]) if name in args else default
        ok = still(args[0], args[1], opt("--size", 768), opt("--samples", 24), opt("--yaw", 35.0), "--flat" in args)
        print("STILL " + args[1] if ok else "FAILED " + args[0])
        sys.exit(0 if ok else 1)
    else:
        a = sys.argv[sys.argv.index("--") + 1:]
        render(a[0], int(a[1]), int(a[2]), float(a[3]), "--flat" in a)
