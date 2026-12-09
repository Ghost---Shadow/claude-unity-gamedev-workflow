"""Each model's bone tree, indented, with every bone's head in world space: to find a bone's name or where it sits.

    blender -b --factory-startup --python bones.py -- <model> [<model>...]

Models are .glb or .fbx. Needs Blender 3.6+.
"""
import bpy, sys
args = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
for f in args:
    before = set(bpy.data.objects)
    if f.endswith(".glb"):
        bpy.ops.import_scene.gltf(filepath=f)
    else:
        bpy.ops.import_scene.fbx(filepath=f)
    arm = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
    print("==", f)
    def visit(b, d):
        h = arm.matrix_world @ b.head_local
        print("  " * d + b.name, "(%.2f %.2f %.2f)" % tuple(h))
        for c in b.children:
            visit(c, d + 1)
    for b in arm.data.bones:
        if b.parent is None:
            visit(b, 0)
