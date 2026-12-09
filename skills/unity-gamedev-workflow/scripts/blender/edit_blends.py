"""Makes each model's .blend the source of truth for it: <models folder>/<id>/<id>.blend, which Unity imports directly (so
Blender is needed on the machine that imports). Models are looked up as <folder>/<id>/<id>.fbx or <id>.blend.

From <id>.fbx (a model from a generator, or one not yet converted):
- the FBX imported as it is (Blender's FBX importer reads the file's own axes and units): the same objects, names and
  material slot names (a Unity material remap goes by them);
- scene["kit_fbx"]: the FBX export settings (FBX_SETTINGS below). When Unity converts the .blend,
  unity_hook/kit_unity_fbx.py exports it with them, so Unity reads the FBX it always had (check_blends.py checks it);
- <id>.fbx.meta renamed <id>.blend.meta (the same GUID and import settings, the material remap with them), and the FBX
  deleted (--keep-fbx keeps it).
From an <id>.blend already there: it's opened and only its materials are wired again (after new maps), edits kept.

Each material keeps its name and gets a Cycles node tree wiring every map found, the pngs beside it:
    <id>_BaseColor (sRGB) -> Base Color, multiplied by the mask's G (ambient occlusion) in a Mix (Multiply) node;
    <id>_Map1 (a generator's own normal map, used when an <id>_Mask is there too) or else <id>_Normal (Non-Color)
        -> Normal Map node -> Normal;
    <id>_Mask (Non-Color, an HDRP-style mask: R metal, G occlusion, B detail, A smoothness) -> Separate Color:
        R -> Metallic, A -> Invert (1 - smoothness) -> Roughness.
The images are linked by relative path (not packed): a texture painted and saved in Blender is the one the game loads.
The scene renders with Cycles on the CPU (never an integrated or AMD GPU), and Solid mode shows the textures.

Headless, on the CPU (either line):
  python edit_blends.py --models <folder> [--all | <id> ...] [--keep-fbx]
  blender -b --factory-startup --python edit_blends.py -- --models <folder> [--all | <id> ...] [--keep-fbx]
  python edit_blends.py --models <folder> --fbx <id> <out.fbx>      the .blend written as an FBX, as Unity gets it
The folder is --models, else KIT_MODELS_DIR. Blender is KIT_BLENDER_EXE, else `blender` on PATH. Needs Python 3.8+ to launch,
Blender 3.6 or newer. Prints "MADE <id> ..." or "FAILED <id> ..." per model, then a count.
"""
import json
import os
import shutil
import subprocess
import sys
import traceback

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def _models_dir():
    if "--models" in sys.argv:
        return os.path.abspath(sys.argv[sys.argv.index("--models") + 1])
    return os.path.abspath(kitconfig.get("KIT_MODELS_DIR")) if kitconfig.get("KIT_MODELS_DIR") else None


def _without_models(argv):
    out, skip = [], False
    for a in argv:
        if skip:
            skip = False
        elif a == "--models":
            skip = True
        else:
            out.append(a)
    return out


ART = _models_dir()
if not ART:
    raise SystemExit("edit_blends: say where the models are: --models <folder> (or KIT_MODELS_DIR); each is <folder>/<id>/<id>.fbx or .blend")
BLENDER = kitconfig.blender_exe()

#: The FBX export settings the model's FBX was written with, which the hook exports the .blend with. Keep these equal to
#: the settings your FBX files were made with (check_blends.py shows any difference). Cameras are listed because an FBX that
#: carried one gave Unity a camera node; drop CAMERA if yours did not.
FBX_SETTINGS = {"object_types": ["MESH", "EMPTY", "ARMATURE", "CAMERA"], "apply_unit_scale": True, "apply_scale_options": "FBX_SCALE_ALL",
                "axis_forward": "-Z", "axis_up": "Y", "path_mode": "STRIP", "mesh_smooth_type": "FACE"}


def path_of(asset_id, ext):
    return os.path.join(ART, asset_id, asset_id + ext)


def model_ids():
    return sorted(d for d in os.listdir(ART)
                  if os.path.isfile(path_of(d, ".fbx")) or os.path.isfile(path_of(d, ".blend")))


def maps_of(asset_id):
    """The pngs a model's material wears in the game: colour, normal, mask. A missing one is None."""
    def png(suffix):
        path = os.path.join(ART, asset_id, f"{asset_id}{suffix}.png")
        return path if os.path.isfile(path) else None
    carries = png("_Map1") and png("_Mask")  # a generator's own normal map, which goes with its mask
    return {"colour": png("_BaseColor"), "normal": png("_Map1") if carries else png("_Normal"), "mask": png("_Mask")}


def run_blender(argv, timeout=3600):
    cmd = [BLENDER, "-b", "--factory-startup", "--python", os.path.abspath(__file__), "--"] + argv + (["--models", ART] if "--models" not in argv else [])
    return subprocess.run(cmd, timeout=timeout).returncode


def export_fbx(asset_id, out):
    """Plain Python: the model's .blend as an FBX (for a tool that wants an FBX). True if written."""
    if os.path.isfile(out):
        os.remove(out)
    run_blender(["--fbx", asset_id, os.path.abspath(out)], timeout=600)
    return os.path.isfile(out)


# ---------------------------------------------------------------------------------------------------------------- Blender

def image(nodes, path, x, y, data):
    import bpy
    node = nodes.new("ShaderNodeTexImage")
    node.location = (x, y)
    img = bpy.data.images.load(path, check_existing=True)
    img.reload()  # a map written since the file was last saved
    img.colorspace_settings.name = "Non-Color" if data else "sRGB"
    node.image = img
    node.label = os.path.basename(path)
    return node


def wire(mat, maps):
    """A material's node tree rebuilt: a Principled BSDF with every map wired (see the docstring). The name stays."""
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (150, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = 0.85  # MaterialSetupTool's 0.15 smoothness, when there's no mask
    bsdf.inputs["Metallic"].default_value = 0.0
    colour = image(nodes, maps["colour"], -900, 300, False) if maps["colour"] else None
    if maps["mask"]:
        mask = image(nodes, maps["mask"], -900, -50, True)
        mask.image.alpha_mode = "CHANNEL_PACKED"  # the alpha is smoothness, not coverage: R and G read as they are
        split = nodes.new("ShaderNodeSeparateColor")
        split.location = (-550, -50)
        links.new(mask.outputs["Color"], split.inputs["Color"])
        invert = nodes.new("ShaderNodeInvert")
        invert.location = (-250, -150)
        invert.label = "1 - smoothness"
        links.new(mask.outputs["Alpha"], invert.inputs["Color"])
        links.new(invert.outputs["Color"], bsdf.inputs["Roughness"])
        links.new(split.outputs["Red"], bsdf.inputs["Metallic"])
        if colour:
            ao = nodes.new("ShaderNodeMix")
            ao.data_type = "RGBA"
            ao.blend_type = "MULTIPLY"
            ao.location = (-250, 250)
            ao.label = "colour x occlusion"
            ao.inputs["Factor"].default_value = 1.0
            links.new(colour.outputs["Color"], ao.inputs["A"])
            links.new(split.outputs["Green"], ao.inputs["B"])
            links.new(ao.outputs["Result"], bsdf.inputs["Base Color"])
    elif colour:
        links.new(colour.outputs["Color"], bsdf.inputs["Base Color"])
    if maps["normal"]:
        normal = image(nodes, maps["normal"], -900, -450, True)
        bump = nodes.new("ShaderNodeNormalMap")
        bump.location = (-250, -450)
        links.new(normal.outputs["Color"], bump.inputs["Color"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def make(asset_id, keep_fbx):
    import bpy
    fbx, blend = path_of(asset_id, ".fbx"), path_of(asset_id, ".blend")
    from_fbx = os.path.isfile(fbx)
    if from_fbx:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=fbx)
    else:
        bpy.ops.wm.open_mainfile(filepath=blend)
    bpy.context.preferences.filepaths.save_version = 0  # no .blend1 beside it
    scene = bpy.context.scene
    maps = maps_of(asset_id)
    meshes = [o for o in scene.objects if o.type == "MESH"]
    if not meshes:
        raise RuntimeError("no mesh")
    mats = {s.material for o in meshes for s in o.material_slots if s.material}
    if not mats:  # a mesh with no slot: one made, named for the model
        mat = bpy.data.materials.new(asset_id)
        for o in meshes:
            o.data.materials.append(mat)
        mats = {mat}
    for mat in mats:
        wire(mat, maps)
    # Only the maps beside it stay (the FBX importer's own images, a map no longer worn, go).
    used = {n.image for m in bpy.data.materials if m.node_tree for n in m.node_tree.nodes if n.type == "TEX_IMAGE"}
    for img in list(bpy.data.images):
        if img not in used:
            bpy.data.images.remove(img)
    # Cycles on the CPU only (never a weak integrated GPU), a soft grey world to see it by.
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 64
    scene.cycles.preview_samples = 16
    if scene.world is None:
        world = bpy.data.worlds.new("Studio")
        world.use_nodes = True
        world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.6, 0.6, 0.6, 1.0)
        scene.world = world
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.shading.color_type = "TEXTURE"
    scene["kit_fbx"] = json.dumps(FBX_SETTINGS)
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True, relative_remap=True)
    absolute = [i.filepath for i in bpy.data.images if not i.filepath.startswith("//")]
    if absolute:
        raise RuntimeError(f"images not relative: {absolute}")
    if from_fbx and not keep_fbx:
        # The FBX's .meta becomes the .blend's: its GUID (every prefab and scene points at it) and import settings.
        if os.path.isfile(fbx + ".meta"):
            if os.path.isfile(blend + ".meta"):
                os.remove(fbx + ".meta")
            else:
                os.replace(fbx + ".meta", blend + ".meta")
        os.remove(fbx)
    missing = [k for k, v in maps.items() if not v]
    return len(meshes), sorted(m.name for m in mats), missing, "from the FBX" if from_fbx else "rewired"


def write_fbx(asset_id, out):
    """The .blend as an FBX with the hook's settings: what Unity reads."""
    import bpy
    bpy.ops.wm.open_mainfile(filepath=path_of(asset_id, ".blend"))
    settings = json.loads(bpy.context.scene["kit_fbx"])
    settings["object_types"] = set(settings["object_types"])
    bpy.ops.export_scene.fbx(filepath=out, use_selection=False, **settings)
    print(f"FBX {asset_id} -> {out}", flush=True)


def blender_main(argv):
    argv = _without_models(argv)
    if "--fbx" in argv:
        i = argv.index("--fbx")
        write_fbx(argv[i + 1], argv[i + 2])
        return
    keep = "--keep-fbx" in argv
    ids = model_ids() if (not argv or "--all" in argv) else [a for a in argv if not a.startswith("--")]
    made, failed = 0, []
    for asset_id in ids:
        try:
            count, mats, missing, how = make(asset_id, keep)
            made += 1
            note = f"; no {' or '.join(missing)} map" if missing else ""
            print(f"MADE {asset_id} ({how}): {count} mesh(es), material(s) {mats}{note}", flush=True)
        except Exception as e:  # one model's trouble doesn't stop the rest
            failed.append(asset_id)
            print(f"FAILED {asset_id}: {e}", flush=True)
            traceback.print_exc()
    print(f"EDIT BLENDS: {made} made, {len(failed)} failed{': ' + ', '.join(failed) if failed else ''}", flush=True)


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
    except ImportError:
        sys.exit(run_blender(sys.argv[1:]))
    else:
        blender_main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
