"""
What an FBX holds, read straight from the file (Blender's own FBX parser, not its importer): its axes and
units, every node (bone, mesh, armature) with its parent and rest transform, each mesh's size and the bones
it is skinned to, its materials, and every take (Unity's clip) with its length and its motion. Given two
files, it prints every difference between them: how a model's .blend is checked against the FBX it replaced
(check_blends.py).

Run with Blender's Python (it reads io_scene_fbx), headless and on the CPU:
  blender -b --factory-startup --python fbx_contents.py -- <a.fbx> [<b.fbx>] [--json <out>]
Needs: Blender 3.6+ (its io_scene_fbx add-on, which is on by default).
One file: a summary. Two: a summary of the first and the differences ("CONTENTS SAME" or "CONTENTS DIFFER" last).
"""
import json
import math
import re
import sys

from io_scene_fbx import parse_fbx
from mathutils import Euler, Quaternion

KTIME_PER_SECOND = 46186158000
# Unity's FBX time modes (FBX's eMode): the frame rates they stand for.
TIME_MODES = {1: 120.0, 2: 100.0, 3: 60.0, 4: 50.0, 5: 48.0, 6: 30.0, 7: 30.0, 8: 29.97, 9: 29.97, 10: 25.0, 11: 24.0,
              13: 23.976, 15: 96.0, 16: 72.0, 17: 59.94, 18: 119.88}
# How far apart two files' motion may be before it counts as a difference: degrees, and a share of the model's height.
ANGLE_TOLERANCE = 0.5
MOVE_TOLERANCE = 0.002


def name_of(elem):
    raw = elem.props[1]
    return raw.split(b"\x00\x01")[0].decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)


def child(elem, key):
    for e in elem.elems:
        if e.id == key:
            return e
    return None


def props70(elem):
    out = {}
    p = child(elem, b"Properties70")
    if p is None:
        return out
    for e in p.elems:
        key = e.props[0].decode("utf-8", "replace")
        vals = [v.decode("utf-8", "replace") if isinstance(v, bytes) else v for v in e.props[4:]]
        out[key] = vals[0] if len(vals) == 1 else vals
    return out


def read(path):
    root, version = parse_fbx.parse(path)
    top = {e.id: e for e in root.elems}
    out = {"file": path, "fbx_version": version}

    creator = child(top[b"FBXHeaderExtension"], b"Creator") if b"FBXHeaderExtension" in top else None
    out["creator"] = creator.props[0].decode("utf-8", "replace") if creator is not None else ""
    gs = props70(top[b"GlobalSettings"]) if b"GlobalSettings" in top else {}
    out["global"] = {k: gs.get(k) for k in ("UpAxis", "UpAxisSign", "FrontAxis", "FrontAxisSign", "CoordAxis",
                                             "CoordAxisSign", "UnitScaleFactor", "OriginalUnitScaleFactor",
                                             "TimeMode", "CustomFrameRate")}
    mode = gs.get("TimeMode", 0)
    fps = gs.get("CustomFrameRate") if mode == 14 else TIME_MODES.get(mode, 30.0)
    if not fps or fps <= 0:
        fps = 30.0
    out["fps"] = fps

    objects = {}
    for e in top[b"Objects"].elems:
        objects[e.props[0]] = e
    # OO: a child object to its parent. OP: a curve node onto a node's property ("Lcl Rotation"), or a curve
    # into a curve node's channel ("d|X").
    parent_of, children_of, op_out, op_in = {}, {}, {}, {}
    for c in top[b"Connections"].elems:
        kind = c.props[0]
        a, b = c.props[1], c.props[2]
        if kind == b"OO":
            parent_of.setdefault(a, []).append(b)
            children_of.setdefault(b, []).append(a)
        elif kind == b"OP":
            prop = c.props[3].decode("utf-8", "replace")
            op_out.setdefault(a, []).append((b, prop))
            op_in.setdefault(b, []).append((a, prop))

    def obj_name(uid):
        e = objects.get(uid)
        return name_of(e) if e is not None else ("<scene>" if uid == 0 else str(uid))

    # Nodes: bones, meshes, armatures (Null), with their parent and rest transform.
    nodes = {}
    for uid, e in objects.items():
        if e.id != b"Model":
            continue
        p = props70(e)
        parents = [x for x in parent_of.get(uid, []) if x == 0 or (x in objects and objects[x].id == b"Model")]
        nodes[name_of(e)] = {
            "uid": uid,
            "type": e.props[2].decode("utf-8", "replace"),
            "parent": obj_name(parents[0]) if parents else "<scene>",
            "t": list(p.get("Lcl Translation", [0.0, 0.0, 0.0])),
            "r": list(p.get("Lcl Rotation", [0.0, 0.0, 0.0])),
            "s": list(p.get("Lcl Scaling", [1.0, 1.0, 1.0])),
            "pre": list(p.get("PreRotation", [0.0, 0.0, 0.0])),
        }
    out["nodes"] = {k: {kk: vv for kk, vv in v.items() if kk != "uid"} for k, v in nodes.items()}

    # Meshes: vertex and face counts, and the bones each is skinned to.
    meshes = {}
    for uid, e in objects.items():
        if e.id != b"Geometry":
            continue
        verts = child(e, b"Vertices")
        polys = child(e, b"PolygonVertexIndex")
        n_verts = len(verts.props[0]) // 3 if verts is not None else 0
        n_faces = sum(1 for i in polys.props[0] if i < 0) if polys is not None else 0
        owners = [obj_name(x) for x in parent_of.get(uid, []) if x in objects and objects[x].id == b"Model"]
        # A skin cluster per bone; "weighted" are the ones that move any vertex. Blender 2.79 wrote clusters only
        # for weighted bones, 5.x writes one for every bone, so a cluster with no weights is only noted.
        bones, weighted = set(), set()
        for skin in children_of.get(uid, []):
            if skin in objects and objects[skin].id == b"Deformer":
                for cluster in children_of.get(skin, []):
                    ce = objects.get(cluster)
                    idx = child(ce, b"Indexes") if ce is not None else None
                    for bone in children_of.get(cluster, []):
                        if bone in objects and objects[bone].id == b"Model":
                            bones.add(obj_name(bone))
                            if idx is not None and len(idx.props[0]) > 0:
                                weighted.add(obj_name(bone))
        meshes[owners[0] if owners else name_of(e)] = {"geometry": name_of(e), "verts": n_verts, "faces": n_faces,
                                                       "skinned_to": sorted(weighted), "clusters": sorted(bones)}
    out["meshes"] = meshes
    out["materials"] = sorted(name_of(e) for e in objects.values() if e.id == b"Material")

    # Takes: each AnimationStack, its length in frames, and its motion per node (sampled at every frame).
    by_uid = {v["uid"]: k for k, v in nodes.items()}
    takes = {}
    for uid, e in objects.items():
        if e.id != b"AnimationStack":
            continue
        p = props70(e)
        start, stop = p.get("LocalStart", 0), p.get("LocalStop", 0)
        frames = int(round((stop - start) / KTIME_PER_SECOND * fps)) + 1
        motion = {}
        for layer in children_of.get(uid, []):
            if layer not in objects or objects[layer].id != b"AnimationLayer":
                continue
            for cnode in children_of.get(layer, []):
                if cnode not in objects or objects[cnode].id != b"AnimationCurveNode":
                    continue
                for target, prop in op_out.get(cnode, []):
                    if target not in by_uid:
                        continue
                    curves = {}
                    for curve, channel in op_in.get(cnode, []):
                        ce = objects.get(curve)
                        if ce is None or ce.id != b"AnimationCurve":
                            continue
                        curves[channel] = (list(child(ce, b"KeyTime").props[0]), list(child(ce, b"KeyValueFloat").props[0]))
                    motion.setdefault(by_uid[target], {})[prop] = curves
        takes[name_of(e)] = {"start": start, "stop": stop, "frames": frames, "motion": motion}
    out["takes"] = takes
    return out


def load(path):
    return read(path)


def sample(curves, axis, t, rest):
    key = "d|" + axis
    if key not in curves:
        return rest
    times, values = curves[key]
    if not times:
        return rest
    if t <= times[0]:
        return values[0]
    if t >= times[-1]:
        return values[-1]
    lo, hi = 0, len(times) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if times[mid] <= t:
            lo = mid
        else:
            hi = mid
    f = (t - times[lo]) / (times[hi] - times[lo])
    return values[lo] + (values[hi] - values[lo]) * f


def pose_at(data, take, node, t):
    n = data["nodes"][node]
    m = data["takes"][take]["motion"].get(node, {})
    tr = [sample(m.get("Lcl Translation", {}), a, t, n["t"][i]) for i, a in enumerate("XYZ")]
    rot = [sample(m.get("Lcl Rotation", {}), a, t, n["r"][i]) for i, a in enumerate("XYZ")]
    sc = [sample(m.get("Lcl Scaling", {}), a, t, n["s"][i]) for i, a in enumerate("XYZ")]
    q = Euler([math.radians(x) for x in n["pre"]], "XYZ").to_quaternion() @ Euler([math.radians(x) for x in rot], "XYZ").to_quaternion()
    return tr, q, sc


def unit(data):
    return float(data["global"].get("UnitScaleFactor") or 1.0)


def height(data):
    """The model's size in metres, for judging how far a bone moved: the tallest bone's distance from the root."""
    best = 0.0
    for n in data["nodes"].values():
        best = max(best, math.sqrt(sum(x * x for x in n["t"])) * unit(data) / 100.0)
    return max(best, 0.1)


def summary(data):
    bones = sorted(k for k, v in data["nodes"].items() if v["type"] == "LimbNode")
    lines = [
        f"FILE {data['file']}",
        f"  creator {data['creator']}  fbx {data['fbx_version']}  fps {data['fps']}",
        "  global " + ", ".join(f"{k}={v}" for k, v in data["global"].items()),
        f"  nodes {len(data['nodes'])} ({len(bones)} bones): " + ", ".join(
            f"{k}[{v['type']}]" for k, v in sorted(data["nodes"].items()) if v["type"] != "LimbNode"),
        "  meshes " + "; ".join(f"{k}: {v['verts']} verts, {v['faces']} faces, {len(v['skinned_to'])} bones" for k, v in sorted(data["meshes"].items())),
        "  materials " + ", ".join(data["materials"]),
        "  takes " + ", ".join(f"{k} ({v['frames']} f)" for k, v in sorted(data["takes"].items())),
    ]
    return "\n".join(lines)


def compare(a, b, notes=None):
    """Every difference that matters to Unity; `notes` gathers the ones that don't (unweighted skin clusters)."""
    diffs = []
    notes = notes if notes is not None else []

    def say(s):
        diffs.append(s)

    # The far levels make_lods.py adds (X_LOD1, X_LOD2) weren't in the FBX a model replaced: noted, not compared.
    lod = re.compile(r"_LOD\d+$")
    for side in (a, b):
        for key in ("nodes", "meshes"):
            extra = [n for n in side.get(key, {}) if lod.search(n)]
            if extra:
                notes.append(f"{key} of far levels left out: {', '.join(sorted(extra))}")
                side[key] = {n: v for n, v in side[key].items() if not lod.search(n)}

    for k in ("UpAxis", "UpAxisSign", "FrontAxis", "FrontAxisSign", "CoordAxis", "CoordAxisSign"):
        if a["global"].get(k) != b["global"].get(k):
            say(f"global {k}: {a['global'].get(k)} != {b['global'].get(k)}")
    ua, ub = unit(a), unit(b)
    if abs(ua - ub) > 1e-6:
        say(f"global UnitScaleFactor: {ua} != {ub}")
    if abs(a["fps"] - b["fps"]) > 1e-3:
        say(f"fps: {a['fps']} != {b['fps']}")

    na, nb = set(a["nodes"]), set(b["nodes"])
    for n in sorted(na - nb):
        say(f"node only in the first: {n} [{a['nodes'][n]['type']}]")
    for n in sorted(nb - na):
        say(f"node only in the second: {n} [{b['nodes'][n]['type']}]")
    size = height(a)
    for n in sorted(na & nb):
        x, y = a["nodes"][n], b["nodes"][n]
        if x["type"] != y["type"]:
            say(f"node {n}: type {x['type']} != {y['type']}")
        if x["parent"] != y["parent"]:
            say(f"node {n}: parent {x['parent']} != {y['parent']}")
        # Rest transforms, in metres and in rotation.
        ta = [v * ua / 100.0 for v in x["t"]]
        tb = [v * ub / 100.0 for v in y["t"]]
        moved = math.sqrt(sum((p - q) ** 2 for p, q in zip(ta, tb)))
        if moved > MOVE_TOLERANCE * size:
            say(f"node {n}: rest position differs by {moved:.4f} m ({ta} vs {tb})")
        qa = Euler([math.radians(v) for v in x["pre"]], "XYZ").to_quaternion() @ Euler([math.radians(v) for v in x["r"]], "XYZ").to_quaternion()
        qb = Euler([math.radians(v) for v in y["pre"]], "XYZ").to_quaternion() @ Euler([math.radians(v) for v in y["r"]], "XYZ").to_quaternion()
        ang = math.degrees(qa.rotation_difference(qb).angle)
        ang = min(ang, 360.0 - ang)
        if ang > ANGLE_TOLERANCE:
            say(f"node {n}: rest rotation differs by {ang:.2f} deg")
        sa = [v * ua / 100.0 if x["parent"] == "<scene>" else v for v in x["s"]]
        sb = [v * ub / 100.0 if y["parent"] == "<scene>" else v for v in y["s"]]
        if any(abs(p - q) > 1e-3 * max(1.0, abs(p)) for p, q in zip(sa, sb)):
            say(f"node {n}: scale {x['s']} != {y['s']} (in metres {sa} vs {sb})")

    for m in sorted(set(a["meshes"]) | set(b["meshes"])):
        if m not in a["meshes"] or m not in b["meshes"]:
            say(f"mesh {m} only in the {'first' if m in a['meshes'] else 'second'}")
            continue
        x, y = a["meshes"][m], b["meshes"][m]
        for k in ("geometry", "verts", "faces"):
            if x[k] != y[k]:
                say(f"mesh {m}: {k} {x[k]} != {y[k]}")
        if x["skinned_to"] != y["skinned_to"]:
            say(f"mesh {m}: weighted to {len(x['skinned_to'])} bones != {len(y['skinned_to'])} "
                f"(only first: {sorted(set(x['skinned_to']) - set(y['skinned_to']))}, only second: {sorted(set(y['skinned_to']) - set(x['skinned_to']))})")
        if x["clusters"] != y["clusters"]:
            notes.append(f"mesh {m}: skin clusters {len(x['clusters'])} != {len(y['clusters'])}, the extra ones with no "
                         f"weights ({', '.join(sorted(set(y['clusters']) ^ set(x['clusters'])))})")
    if a["materials"] != b["materials"]:
        say(f"materials {a['materials']} != {b['materials']}")

    ta, tb = set(a["takes"]), set(b["takes"])
    for t in sorted(ta - tb):
        say(f"take only in the first: {t}")
    for t in sorted(tb - ta):
        say(f"take only in the second: {t}")
    for t in sorted(ta & tb):
        x, y = a["takes"][t], b["takes"][t]
        if x["frames"] != y["frames"]:
            say(f"take {t}: {x['frames']} frames != {y['frames']}")
        # The motion: every shared bone's local pose at every frame of the take.
        worst_ang, worst_move, where = 0.0, 0.0, ""
        frames = min(x["frames"], y["frames"])
        for n in sorted(na & nb):
            if a["nodes"][n]["type"] != "LimbNode" and n not in x["motion"] and n not in y["motion"]:
                continue
            for f in range(frames):
                tta = x["start"] + f * KTIME_PER_SECOND / a["fps"]
                ttb = y["start"] + f * KTIME_PER_SECOND / b["fps"]
                pa, qa, _ = pose_at(a, t, n, tta)
                pb, qb, _ = pose_at(b, t, n, ttb)
                ang = math.degrees(qa.rotation_difference(qb).angle)
                ang = min(ang, 360.0 - ang)
                mv = math.sqrt(sum((p * ua - q * ub) ** 2 for p, q in zip(pa, pb))) / 100.0
                if ang > worst_ang:
                    worst_ang, where = ang, f"{n} at frame {f}"
                worst_move = max(worst_move, mv)
        if worst_ang > ANGLE_TOLERANCE:
            say(f"take {t}: motion differs by up to {worst_ang:.2f} deg ({where})")
        if worst_move > MOVE_TOLERANCE * size:
            say(f"take {t}: a bone's position differs by up to {worst_move:.4f} m")
    return diffs


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out_json = None
    if "--json" in args:
        out_json = args[args.index("--json") + 1]
        args = args[:args.index("--json")] + args[args.index("--json") + 2:]
    a = load(args[0])
    print(summary(a))
    result = {"a": summary(a)}
    if len(args) > 1:
        b = load(args[1])
        print(summary(b))
        notes = []
        diffs = compare(a, b, notes)
        for d in diffs:
            print("  DIFF " + d)
        for n in notes:
            print("  NOTE " + n)
        print("CONTENTS SAME" if not diffs else f"CONTENTS DIFFER ({len(diffs)})")
        result.update({"b": summary(b), "diffs": diffs, "notes": notes})
    if out_json:
        with open(out_json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=1)


if __name__ == "__main__":
    main()
