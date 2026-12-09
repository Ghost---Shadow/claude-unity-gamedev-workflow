"""Each mesh's size, rotation and scale in each model: to check a model comes in at the size and way up the engine wants. Needs Blender 3.6+.

    blender -b --factory-startup --python dims.py -- <model> [<model>...]

Models are .glb or .fbx; prints a DIMS line a mesh.
"""
import bpy, sys
args = sys.argv[sys.argv.index("--") + 1:]
for f in args:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if f.endswith(".fbx"): bpy.ops.import_scene.fbx(filepath=f)
    else: bpy.ops.import_scene.gltf(filepath=f)
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            print("DIMS", f.split("/")[-1], o.name, tuple(round(d, 3) for d in o.dimensions), "rot", tuple(round(r, 3) for r in o.rotation_euler), "scale", tuple(round(s, 3) for s in o.scale))
