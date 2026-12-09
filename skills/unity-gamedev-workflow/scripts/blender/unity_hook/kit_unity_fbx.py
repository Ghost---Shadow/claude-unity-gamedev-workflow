"""A Blender startup script for importing .blend models into Unity so that every action becomes its own clip.

Unity imports a .blend by running Blender on it with its own Unity-BlenderToFBX.py, which exports one FBX with
fixed settings: no actions but the one on the armature ("bake_anim_use_all_actions=False"), as a single take
named after the scene, and every camera and light. That would leave each model with one clip called "Scene".
So, only when Blender runs Unity-BlenderToFBX.py and only for a .blend that carries scene["kit_fbx"] (a JSON string of
bpy.ops.export_scene.fbx keywords, written by edit_blends.py; see its FBX_SETTINGS), this swaps in those settings: every
action its own take ("<armature>|<action>"), the same scale, axes and bones. Every other export is untouched.
An armature may carry ob["kit_default_pose"] (a JSON dict of bone name -> 16 matrix numbers): the standing pose written
into the FBX, with no clip on the armature while it is written. Leave it out and the armature's current pose is used.

Needs: Blender 3.6+ (tested on 4.x/5.x; the FBX add-on io_scene_fbx), Unity's Unity-BlenderToFBX.py (it ships with the editor).
Install by copying into Blender's user startup folder (install_unity_hook.py does it), or load it for one run with
--python (check_blends.py does).
"""
import json
import sys

import bpy

_BUSY = [False]


def _unity_run():
    return any("Unity-BlenderToFBX" in a for a in sys.argv)


def _patch():
    import io_scene_fbx.export_fbx_bin as fbx_bin
    if getattr(fbx_bin.save, "_kit", False):
        return
    original = fbx_bin.save

    def save(operator, context, **keywords):
        raw = context.scene.get("kit_fbx")
        if _BUSY[0] or not raw or not _unity_run():
            return original(operator, context, **keywords)
        settings = json.loads(raw)
        settings["object_types"] = set(settings.get("object_types", ["ARMATURE", "MESH"]))
        print("kit_unity_fbx: exporting", bpy.data.filepath, "with the project's FBX settings", flush=True)
        _BUSY[0] = True
        muted, stood = [], []
        try:
            for ob in context.scene.objects:
                ad = ob.animation_data
                # NLA tracks would mix into each action as it's baked: kept out of the way for the export.
                if ad is not None:
                    for track in ad.nla_tracks:
                        if not track.mute:
                            track.mute = True
                            muted.append(track)
                # The model's standing pose (scene objects' node transforms in the FBX, Unity's default pose), if
                # one was kept on the armature, with no clip on the armature while it's written.
                raw_pose = ob.get("kit_default_pose") if ob.type == "ARMATURE" else None
                if raw_pose:
                    pose = json.loads(raw_pose)
                    stood.append((ob, ad.action if ad else None, ad.action_slot if ad else None,
                                  {pb.name: pb.matrix_basis.copy() for pb in ob.pose.bones}))
                    if ad is not None:
                        ad.action = None
                    from mathutils import Matrix
                    for pb in ob.pose.bones:
                        m = pose.get(pb.name)
                        pb.matrix_basis = Matrix([m[0:4], m[4:8], m[8:12], m[12:16]]) if m else Matrix.Identity(4)
            context.view_layer.update()
            return bpy.ops.export_scene.fbx(filepath=keywords["filepath"], check_existing=False, use_selection=False,
                                            **settings)
        finally:
            for track in muted:
                track.mute = False
            for ob, action, slot, before in stood:
                for pb in ob.pose.bones:
                    pb.matrix_basis = before[pb.name]
                if action is not None:
                    ob.animation_data.action = action
                    if slot is not None:
                        ob.animation_data.action_slot = slot
            _BUSY[0] = False

    save._kit = True
    fbx_bin.save = save


@bpy.app.handlers.persistent
def _on_load(*_args):
    _patch()


def register():
    # Installed as a startup script, this runs before Blender's add-ons are loaded, so the FBX exporter (an add-on) can't
    # be imported yet: patch after the file loads instead (load_post), which is before Unity's converter runs. Without
    # this the first ImportError stopped the handler being added, and Unity got one "Scene" clip a model.
    try:
        _patch()
    except ImportError:
        pass
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)


if __name__ == "__main__":
    register()
