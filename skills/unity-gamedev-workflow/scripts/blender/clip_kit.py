"""Shared by scripts that make a new action out of an old one (a one-off script per new clip). A new action starts as a copy
of one already in the file (Idle, every bone keyed), and on every frame of it some bones are turned on top, in the
armature's own space: so a clip that loops still loops, and every bone and the armature object stay keyed on every frame
(a bone left unkeyed would stand in the model's standing pose in the game).

    # my_clip.py, run:  blender -b --factory-startup model.blend --python my_clip.py
    import clip_kit                  # (put this folder on sys.path first)
    def pose(kit, f, t):             # f the frame, t its time in seconds from the first
        kit.turn("Head", "X", -20)   # about the bone's own head, the armature's X axis
    clip_kit.layer("Idle", "Choke", pose)      # makes (or remakes) the action, with a fake user
    clip_kit.save()

Render a look at it with clip_kit.render(prefix, "Choke", frames) (Workbench, side and front, never saved).
Needs: Blender 3.6+ (tested on 4.x/5.x: uses action slots when there are any). Bone and axis names are your rig's.
"""
import math
import sys

import bpy
from mathutils import Matrix, Vector


def log(*a):
    print("[clip_kit]", *a, flush=True)


def args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


class Kit:
    def __init__(self, arm):
        self.arm = arm
        self.Wi = arm.matrix_world.inverted()

    def update(self):
        bpy.context.view_layer.update()

    def bone(self, name):
        return self.arm.pose.bones[name]

    def head(self, name):
        """A bone's head where it's posed now, in the world."""
        return self.arm.matrix_world @ self.bone(name).head

    def tail(self, name):
        return self.arm.matrix_world @ self.bone(name).tail

    def turn(self, name, axis, degrees, pivot=None):
        """Turns a bone (and so everything under it) <degrees> about a world axis ("X", "Y", "Z" or a vector) through
        its own head, or through <pivot> (world)."""
        if abs(degrees) < 1e-6:
            return
        pb = self.bone(name)
        h = pb.head.copy() if pivot is None else self.Wi @ Vector(pivot)
        ax = Vector({"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[axis]) if isinstance(axis, str) else Vector(axis)
        ax = (self.Wi.to_3x3() @ ax).normalized()
        rot = Matrix.Rotation(math.radians(degrees), 4, ax)
        pb.matrix = Matrix.Translation(h) @ rot @ Matrix.Translation(-h) @ pb.matrix
        self.update()

    def move(self, name, offset):
        """Moves a bone by a world offset."""
        pb = self.bone(name)
        pb.matrix = Matrix.Translation(self.Wi.to_3x3() @ Vector(offset)) @ pb.matrix
        self.update()

    def aim(self, name, direction, amount=1.0):
        """Turns a bone so it points along a world direction (<amount> of the way)."""
        pb = self.bone(name)
        h = pb.head.copy()
        q = (pb.tail - pb.head).rotation_difference(self.Wi.to_3x3() @ Vector(direction))
        if amount < 1.0:
            from mathutils import Quaternion
            q = Quaternion().slerp(q, amount)
        pb.matrix = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ pb.matrix
        self.update()


def armature():
    return next(o for o in bpy.data.objects if o.type == "ARMATURE")


def layer(source, name, pose, frames=None, replace=False, from_frame=None):
    """Makes action <name> from action <source> (or remakes <source> itself: <name> the same): each frame of <source> (or <frames> of it, from its first) posed, then
    <pose>(kit, f, t) turns bones on top, then every bone and the armature object keyed. <from_frame>(f) maps a new
    frame to the source's (a held pose: lambda f: 1). Refuses to replace an action already there unless <replace>."""
    scene = bpy.context.scene
    arm = armature()
    src = bpy.data.actions[source]
    if name in bpy.data.actions and not replace:
        log(f"{name} is already in {bpy.data.filepath}: --force to replace it")
        sys.exit(1)
    first, last = int(src.frame_range[0]), int(src.frame_range[1])
    count = frames if frames else last - first + 1
    fps = scene.render.fps / scene.render.fps_base
    poses = []
    for i in range(count):
        f = first + i
        sf = from_frame(f) if from_frame else f
        arm.animation_data.action = src
        scene.frame_set(sf)
        poses.append(({pb.name: pb.matrix_basis.copy() for pb in arm.pose.bones},
                      (arm.location.copy(), arm.rotation_euler.copy(), arm.scale.copy())))
    # The old one goes only now its poses are read (a clip remade from itself: <name> == <source>).
    if name in bpy.data.actions:
        arm.animation_data.action = None
        bpy.data.actions.remove(bpy.data.actions[name])
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    kit = Kit(arm)
    for i, (bones, obj) in enumerate(poses):
        f = first + i
        arm.animation_data.action = None
        arm.location, arm.rotation_euler, arm.scale = obj
        for pb in arm.pose.bones:
            pb.matrix_basis = bones[pb.name]
        kit.update()
        pose(kit, f, (f - first) / fps)
        arm.animation_data.action = action
        for path in ("location", "rotation_euler", "scale"):
            arm.keyframe_insert(path, frame=f, group="Object Transforms")
        for pb in arm.pose.bones:
            for path in ("location", "rotation_quaternion", "scale"):
                pb.keyframe_insert(path, frame=f, group=pb.name)
    arm.animation_data.action = bpy.data.actions.get("Idle") or src
    scene.frame_set(first)
    log(f"{name}: frames {first}-{first + count - 1} from {source}")
    return action


def save():
    """Blender's own save, in place, no .blend1 beside it."""
    import os
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_mainfile()
    stale = bpy.data.filepath + "1"
    if os.path.exists(stale):
        os.remove(stale)
    log(f"saved {bpy.data.filepath}")


def render(prefix, action, frames, views=("side", "front"), size=(800, 640)):
    """Workbench pictures of <action> at <frames> (never saved in the file): <prefix>_<action>_<frame>_<view>.png."""
    scene = bpy.context.scene
    arm = armature()
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.visible_get()]
    hidden = [o for o in bpy.data.objects if o.type in ("CAMERA", "LIGHT") and not o.hide_render]
    for o in hidden:
        o.hide_render = True
    engine, cam_before = scene.render.engine, scene.camera
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.render.resolution_x, scene.render.resolution_y = size
    data = bpy.data.cameras.new("ClipKitCam")
    data.type = "ORTHO"
    cam = bpy.data.objects.new("ClipKitCam", data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    before = arm.animation_data.action
    arm.animation_data.action = bpy.data.actions[action]
    # One framing for every frame: the box over all of them.
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for f in frames:
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        for m in meshes:
            e = m.evaluated_get(dg)
            me = e.to_mesh()
            for v in me.vertices:
                p = m.matrix_world @ v.co
                lo = Vector(map(min, lo, p)); hi = Vector(map(max, hi, p))
            e.to_mesh_clear()
    c = (lo + hi) / 2
    span = max(hi - lo) * 1.15 / min(1.0, size[1] / size[0])
    data.ortho_scale = span
    shots = {"side": (Vector((span * 3, 0, 0)), (math.pi / 2, 0, math.pi / 2)),
             "front": (Vector((0, -span * 3, 0)), (math.pi / 2, 0, 0)),
             "back": (Vector((0, span * 3, 0)), (math.pi / 2, 0, math.pi)),
             "top": (Vector((0, 0, span * 3)), (0, 0, 0)),
             "quarter": (Vector((span * 2.1, -span * 2.1, span * 0.8)), (math.radians(78), 0, math.radians(45)))}
    out = []
    for f in frames:
        scene.frame_set(f)
        for v in views:
            off, rot = shots[v]
            cam.location = c + off
            cam.rotation_euler = rot
            scene.render.filepath = f"{prefix}_{action}_{f}_{v}.png"
            bpy.ops.render.render(write_still=True)
            out.append(scene.render.filepath)
    arm.animation_data.action = before
    scene.camera = cam_before
    bpy.data.objects.remove(cam)
    bpy.data.cameras.remove(data)
    for o in hidden:
        o.hide_render = False
    scene.render.engine = engine
    log("rendered " + ", ".join(out))
    return out
