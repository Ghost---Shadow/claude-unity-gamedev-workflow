"""The lowest and highest point of a .blend's meshes as Blender evaluates them (armature deform applied), in the scene's
own space (Blender Z-up; Unity reads it as the model root's Y). Two poses: the rig's rest pose, and frame 0 of its idle
action if it has one. Output is one line of JSON per file: "rest"/"idle"/"posed" are [lowest z, highest z]; "x" and
"y" are the rest pose's footprint ([lo, hi] on Blender's X and Y; Unity's X and -Z for a usual import); "roots" are the
scene's top-level objects (name, type, location), since the model root Unity makes is the scene's origin.

    blender -b <file.blend> --python mesh_extent.py
    python mesh_extent.py <a.blend> [b.blend ...]   (runs Blender itself; KIT_BLENDER_EXE overrides its path)
    python mesh_extent.py --all [--out mesh-extents.jsonl] [--batch 12]
        every .blend under the Unity project's Assets (UNITY_PROJECT, else found from the working directory),
        several files per Blender run (each run under a timeout)
Needs: Python 3.8+ to launch, Blender 3.6+. Reads only; never saves a .blend.
"""
import json
import os
import shutil
import re
import subprocess
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

BLENDER = kitconfig.blender_exe()
MARK = "MESH_EXTENT "
HERE = os.path.dirname(os.path.abspath(__file__))
def find_project():
    return kitconfig.need_unity_project(os.getcwd(), up=True)


def extent(bpy, footprint=False):
    deps = bpy.context.evaluated_depsgraph_get()
    lo, hi = [float("inf")] * 3, [float("-inf")] * 3
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH" or ob.name.startswith("COL_") or ob.hide_render or re.search(r"_LOD\d+$", ob.name):
            continue
        ev = ob.evaluated_get(deps)
        mesh = ev.to_mesh()
        m = ev.matrix_world
        for v in mesh.vertices:
            p = m @ v.co
            for i in range(3):
                if p[i] < lo[i]:
                    lo[i] = p[i]
                if p[i] > hi[i]:
                    hi[i] = p[i]
        ev.to_mesh_clear()
    if footprint:
        return (lo[2], hi[2]), (lo[0], hi[0]), (lo[1], hi[1])
    return lo[2], hi[2]


def measure(bpy):
    out = {"file": os.path.basename(bpy.data.filepath)}
    rigs = [ob for ob in bpy.context.scene.objects if ob.type == "ARMATURE"]
    for rig in rigs:
        rig.data.pose_position = "REST"
    bpy.context.view_layer.update()
    out["rest"], out["x"], out["y"] = extent(bpy, footprint=True)
    for rig in rigs:
        rig.data.pose_position = "POSE"
    idle = None
    for rig in rigs:
        for act in bpy.data.actions:
            if "idle" in act.name.lower():
                idle = act
                if rig.animation_data is None:
                    rig.animation_data_create()
                rig.animation_data.action = act
                break
    if idle is not None:
        bpy.context.scene.frame_set(int(idle.frame_range[0]))
        out["idle"] = extent(bpy)
        out["idleAction"] = idle.name
    else:
        bpy.context.scene.frame_set(bpy.context.scene.frame_current)
        out["posed"] = extent(bpy)
    out["rigged"] = bool(rigs)
    out["roots"] = [[ob.name, ob.type, [round(c, 5) for c in ob.matrix_world.translation]]
                    for ob in bpy.context.scene.objects if ob.parent is None]
    return out


def in_blender():
    import bpy
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not argv:
        print(MARK + json.dumps(measure(bpy)), flush=True)
        return
    for f in argv:  # several files in one run
        try:
            bpy.ops.wm.open_mainfile(filepath=f, load_ui=False)
            print(MARK + json.dumps(measure(bpy)), flush=True)
        except Exception as e:  # one bad file mustn't stop the rest
            print(MARK + json.dumps({"file": os.path.basename(f), "error": repr(e)[-400:]}), flush=True)


def run(files, timeout):
    """One Blender run over files; a line of JSON per file (an error line for any the run never reached)."""
    lines = {}
    try:
        r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python", os.path.abspath(__file__), "--", *files],
                           capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        text, err = r.stdout, (r.stderr or r.stdout)[-400:]
    except subprocess.TimeoutExpired as e:
        text, err = (e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")), "timed out"
    for line in text.splitlines():
        if line.startswith(MARK):
            d = json.loads(line[len(MARK):])
            lines[d["file"]] = d
    return [lines.get(os.path.basename(f), {"file": os.path.basename(f), "error": err}) for f in files]


def all_blends():
    found = []
    for root, _, names in os.walk(os.path.join(find_project(), "Assets")):
        found += [os.path.join(root, n) for n in names if n.endswith(".blend")]
    return sorted(found)


def from_shell(args):
    out_path, batch, files = None, 1, []
    i = 0
    while i < len(args):
        if args[i] == "--all":
            files += all_blends()
        elif args[i] == "--out":
            out_path, i = args[i + 1], i + 1
        elif args[i] == "--batch":
            batch, i = int(args[i + 1]), i + 1
        else:
            files.append(args[i])
        i += 1
    sink = open(out_path, "w", encoding="utf-8", newline="\n") if out_path else None
    try:
        for start in range(0, len(files), batch):
            chunk = files[start:start + batch]
            for d in run(chunk, 120 + 60 * len(chunk)):
                line = json.dumps(d)
                print(line, flush=True)
                if sink:
                    sink.write(line + "\n")
                    sink.flush()
    finally:
        if sink:
            sink.close()


if __name__ == "__main__":
    try:
        import bpy  # noqa: F401
        in_blender()
    except ImportError:
        from_shell(sys.argv[1:])
