"""Turns each animated model's FBX into a .blend to animate in: the mesh and the armature as the game has them, every take as
a named Action (the clip's name, "Idle", "Gallop"), each with a fake user so none is lost, the first clip on the armature and
the scene's frames set to it, and a camera and a light in a "Preview" collection for looking at it. Names are kept exactly
as they were (Unity's sub-assets, the prefabs' bones go by them).

Each .blend also carries the settings its FBX was exported with (scene["kit_fbx"], see PRESETS below): unity_hook/kit_unity_fbx.py
exports with them when Unity converts the .blend, so Unity gets the same takes, scale and bones as the FBX gave it. The
armature also keeps its standing pose (ob["kit_default_pose"]), so the model's default pose in Unity stays what it was.

Run headless, on the CPU (no rendering):
  blender -b --factory-startup --python make_blends.py -- <model.fbx> [...] [--out-dir <dir>] [--preset default|legacy_cm]
  blender -b --factory-startup --python make_blends.py -- --all --folder <Assets/Art> [--preset ...]
A .blend is written beside its FBX (<Name>.blend), or into --out-dir. "MADE <path> ..." is logged per model.
Presets: "default" is a Y-up, metre-scaled export (FBX_SCALE_UNITS); "legacy_cm" is for FBX files from tools that wrote a
unit of 1 cm with the roots scaled 100 (FBX_SCALE_NONE). Pick the one whose FBX scale Unity read right, then run
check_blends.py. Needs: Blender 3.6+ (importer/exporter add-on io_scene_fbx), fbx_contents.py beside this file.
"""
import json
import os
import sys
import traceback

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fbx_contents  # noqa: E402

_COMMON = {
    "object_types": ["ARMATURE", "MESH"],
    "axis_forward": "-Z",
    "axis_up": "Y",
    "path_mode": "STRIP",
    "add_leaf_bones": False,
    "mesh_smooth_type": "FACE",
    "bake_anim": True,
    "bake_anim_use_all_bones": True,
    "bake_anim_use_nla_strips": False,
    "bake_anim_use_all_actions": True,
    "bake_anim_force_startend_keying": True,
}
PRESETS = {
    # A Y-up, metre-scaled export with only deforming bones (a rig built in Blender or by a generator).
    "default": dict(_COMMON, apply_scale_options="FBX_SCALE_UNITS", primary_bone_axis="Y", secondary_bone_axis="X",
                    use_armature_deform_only=True, bake_anim_simplify_factor=0.0),
    # FBX files written by tools that used a unit of 1 cm and scaled the roots 100 (Blender 2.79's exporter, many asset
    # packs). Their "_end" leaf bones come in as bones and go out as bones (add_leaf_bones is off).
    "legacy_cm": dict(_COMMON, apply_scale_options="FBX_SCALE_NONE", bake_anim_simplify_factor=0.0),
}


def settings_for(path, preset="default"):
    return preset, PRESETS[preset]


def log(*a):
    print("[blends]", *a, flush=True)


def standing_pose(fbx):
    """
    The pose the FBX's bones stand in when no clip plays (its nodes' own transforms), read by importing it with
    no animation: by bone, its pose as Blender holds it (matrix_basis, 16 numbers). The hook exports in this pose,
    so the model's default pose in Unity stays what it was (the protagonist's A-pose, a horse's first Idle frame).
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=fbx, use_anim=False, ignore_leaf_bones=False, automatic_bone_orientation=False)
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    return {pb.name: [x for row in pb.matrix_basis for x in row] for pb in arm.pose.bones}


def make(fbx, out_dir=None, preset="default"):
    pose = standing_pose(fbx)
    contents = fbx_contents.read(fbx)
    skinned = set()
    for m in contents["meshes"].values():
        skinned |= set(m["clusters"])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0  # no .blend1 beside it for Unity to find
    scene = bpy.context.scene
    bpy.ops.import_scene.fbx(filepath=fbx, use_anim=True, ignore_leaf_bones=False, automatic_bone_orientation=False)

    arms = [o for o in scene.objects if o.type == "ARMATURE"]
    meshes = [o for o in scene.objects if o.type == "MESH"]
    if len(arms) != 1:
        raise RuntimeError(f"{len(arms)} armatures")
    arm = arms[0]
    arm["kit_default_pose"] = json.dumps(pose)
    # The bones the mesh had a skin cluster for in the FBX deform, the rest don't (Blender 2.79's packs: the "_end"
    # bones). A model exported with deforming bones only keeps every bone it had.
    if skinned:
        for b in arm.data.bones:
            b.use_deform = b.name in skinned

    # The importer names each action "<object>|<take>", the take being "<armature>|<clip>": back to the clip's name.
    clips, odd = [], []
    for act in list(bpy.data.actions):
        take = act.name[len(arm.name) + 1:] if act.name.startswith(arm.name + "|") else act.name
        clip = take[len(arm.name) + 1:] if take.startswith(arm.name + "|") else take
        if clip == take:
            odd.append(take)
        act["kit_take"] = take  # the take as the FBX had it: what Unity names the clip
        act.use_fake_user = True
        clips.append((clip, act))
    for clip, act in clips:
        act.name = clip
    if odd:
        log("takes not named <armature>|<clip>, kept whole:", odd)

    # Nothing but the armature carries the motion (the importer leaves rigged meshes unanimated).
    for o in meshes:
        if o.animation_data:
            o.animation_data_clear()
    if arm.animation_data is None:
        arm.animation_data_create()
    for track in list(arm.animation_data.nla_tracks):
        arm.animation_data.nla_tracks.remove(track)
    names = sorted(a.name for a in bpy.data.actions)
    first = bpy.data.actions.get("Idle") or (bpy.data.actions[names[0]] if names else None)
    if first is not None:
        arm.animation_data.action = first
        if first.slots:
            arm.animation_data.action_slot = first.slots[0]
        f0, f1 = first.frame_range
        scene.frame_start, scene.frame_end = int(round(f0)), int(round(f1))
        scene.frame_set(scene.frame_start)

    # A camera and a light to look at it by, kept out of the export (the hook exports armatures and meshes only).
    preview = bpy.data.collections.new("Preview")
    scene.collection.children.link(preview)
    from mathutils import Vector
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    if pts:
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    else:
        lo, hi = Vector((-1, -1, 0)), Vector((1, 1, 2))
    mid, size = (lo + hi) / 2, max((hi - lo).length, 0.5)
    cam = bpy.data.objects.new("PreviewCamera", bpy.data.cameras.new("PreviewCamera"))
    preview.objects.link(cam)
    cam.location = mid + Vector((size * 1.3, -size * 1.3, size * 0.6))
    cam.rotation_euler = (mid - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_end = max(100.0, size * 20)
    scene.camera = cam
    sun = bpy.data.objects.new("PreviewLight", bpy.data.lights.new("PreviewLight", "SUN"))
    preview.objects.link(sun)
    sun.rotation_euler = (0.8, 0.2, 0.6)

    # Open on the Animation workspace if the file has it.
    try:
        ws = bpy.data.workspaces.get("Animation")
        for w in bpy.context.window_manager.windows:
            if ws is not None:
                w.workspace = ws
    except Exception:
        pass

    kind, settings = settings_for(fbx, preset)
    scene["kit_fbx"] = json.dumps(settings)
    scene["kit_kind"] = kind
    scene["kit_source"] = os.path.basename(fbx)

    stem = os.path.splitext(os.path.basename(fbx))[0]
    out = os.path.join(out_dir or os.path.dirname(fbx), stem + ".blend")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    log("MADE", out, "| armature", arm.name, "| meshes", [o.name for o in meshes], "| clips", names, "| first",
        first.name if first else None, f"{scene.frame_start}-{scene.frame_end}", "| kind", kind)
    return out


def all_fbx(folders):
    found = []
    for folder in folders:
        for root, _dirs, files in os.walk(folder):
            found += [os.path.join(root, f) for f in files if f.lower().endswith(".fbx")]
    return sorted(found)


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    def take(flag, default=None):
        nonlocal args
        if flag not in args:
            return default
        value = args[args.index(flag) + 1]
        args = [a for i, a in enumerate(args) if a != flag and (i == 0 or args[i - 1] != flag)]
        return value

    out_dir = take("--out-dir")
    preset = take("--preset", "default")
    folder = take("--folder", kitconfig.get("KIT_MODELS_DIR", "."))
    files = all_fbx([os.path.abspath(folder)]) if "--all" in args else [os.path.abspath(a) for a in args if a != "--all"]
    failed = []
    for f in files:
        try:
            make(f, out_dir, preset)
        except Exception as e:
            traceback.print_exc()
            failed.append((f, str(e)))
            log("FAILED", f, e)
    log(f"done: {len(files) - len(failed)} made, {len(failed)} failed")


if __name__ == "__main__":
    main()
