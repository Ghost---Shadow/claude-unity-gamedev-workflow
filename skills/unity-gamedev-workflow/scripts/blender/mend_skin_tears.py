"""Purpose: skin that tears as an animal moves, found in every clip and mended: where neighbouring points hang on quite different bones, their weights are smoothed, and only there.

    blender -b <animal>.blend --python tools/blender/mend_skin_tears.py -- [--check] [--only Clip,Clip] [--rounds 12]

An edge is torn when, in any of nine frames of a clip, it's over twice its length at rest and 2% of the animal's size more. Points in the same place, or at a seam that almost meets, count as one and share their weights; a jaw's and a lip's are left alone.
Each round takes the torn edges' points and two rings round them, and moves each one's weights half way to its neighbours', until none is torn or it's stopped helping.
The model and its far versions are done alike, and the file's saved if anything changed. --check changes nothing. One line a mesh: TEAR <mesh>: <torn before> -> <after>, the worst clip.
"""
import sys

import bpy
import numpy as np
from mathutils.kdtree import KDTree

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
check = "--check" in args
only = args[args.index("--only") + 1].split(",") if "--only" in args else None
rounds = int(args[args.index("--rounds") + 1]) if "--rounds" in args else 12
FRAMES, TWICE, SLACK, RINGS, MOST = 9, 2.0, .02, 2, 4


def poses(rig):
    """Each sampled frame's bone matrices against their rest: (clip, [bones, 4, 4]), in the rig's space."""
    rig.data.pose_position = "POSE"
    if rig.animation_data is None:
        rig.animation_data_create()
    was = rig.animation_data.action
    rest = {b.name: b.matrix_local.inverted() for b in rig.data.bones}
    names = [b.name for b in rig.data.bones]
    out = []
    for action in bpy.data.actions:
        if only and action.name.split("|")[-1] not in only:
            continue
        rig.animation_data.action = action
        if hasattr(action, "slots") and rig.animation_data.action_slot is None and action.slots:
            rig.animation_data.action_slot = action.slots[0]
        first, last = action.frame_range
        for f in np.linspace(first, last, FRAMES):
            bpy.context.scene.frame_set(int(f), subframe=float(f) % 1)
            out.append((action.name.split("|")[-1], np.array([np.array(rig.pose.bones[n].matrix @ rest[n]) for n in names])))
    rig.animation_data.action = was
    return names, out


def seams(me, at):
    """Which point each vertex is: those in one place are one, and so are an open edge's within a 500th of the size (a seam that almost meets)."""
    size = np.linalg.norm(np.ptp(at, axis=0))
    first = np.arange(len(at))

    def root(i):
        while first[i] != i:
            first[i] = first[first[i]]
            i = first[i]
        return i

    joined, uses = set(), {}
    for polygon in me.polygons:
        for key in polygon.edge_keys:
            uses[key] = uses.get(key, 0) + 1
    rim = {v for key, times in uses.items() if times == 1 for v in key}
    tree = KDTree(max(1, len(rim)))
    for i in rim:
        tree.insert(at[i], i)
    tree.balance()
    for i in rim:
        for _, j, _ in tree.find_range(at[i], size * .002):
            if j != i and (min(i, j), max(i, j)) not in uses:
                joined.add((i, j))
    for i, j in joined:
        first[root(j)] = root(i)
    return np.unique([root(i) for i in range(len(at))], return_inverse=True)[1].reshape(-1)


def mend(obj, rig, names, frames):
    me = obj.data
    count = len(me.vertices)
    at = np.empty(count * 3)
    me.vertices.foreach_get("co", at)
    to_rig = np.array(rig.matrix_world.inverted() @ obj.matrix_world)
    at = np.c_[at.reshape(-1, 3), np.ones(count)] @ to_rig.T
    one = seams(me, at[:, :3])
    n = one.max() + 1
    members = np.bincount(one, minlength=n)[:, None]
    points = np.zeros((n, 4))
    np.add.at(points, one, at)
    points /= members
    bone = {name: i for i, name in enumerate(names)}
    group = {g.index: bone[g.name] for g in obj.vertex_groups if g.name in bone}
    own = np.zeros((count, len(names)))
    for v in me.vertices:
        for g in v.groups:
            if g.group in group:
                own[v.index, group[g.group]] += g.weight
    own /= np.maximum(own.sum(1, keepdims=True), 1e-9)
    weights = np.zeros((n, len(names)))
    np.add.at(weights, one, own)
    weights /= members
    ends = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ends)
    ends = np.unique(np.sort(one[ends.reshape(-1, 2)], axis=1), axis=0)
    ends = ends[ends[:, 0] != ends[:, 1]]
    a, b = ends.T
    rest = np.linalg.norm(points[a, :3] - points[b, :3], axis=1)
    size = np.linalg.norm(np.ptp(points[:, :3], axis=0))
    # A mouth is meant to open: what hangs on a jaw or a lip is left alone.
    mouth = weights[:, [i for i, name in enumerate(names) if "jaw" in name.lower() or "lip" in name.lower()]].sum(1) > .1
    lips = mouth[a] | mouth[b]
    degree = np.maximum(np.bincount(np.r_[a, b], minlength=n), 1)[:, None]

    def torn(w):
        bad, worst, clip = np.zeros(len(a), bool), 0.0, ""
        for name, m in frames:
            moved = np.einsum("nb,bij,nj->ni", w, m, points)[:, :3]
            over = np.linalg.norm(moved[a] - moved[b], axis=1) - rest * TWICE - size * SLACK
            over[lips] = -1
            bad |= over > 0
            if over.max() > worst:
                worst, clip = over.max(), name
        return bad, worst / size, clip

    bad, worst, clip = torn(weights)
    before, best, kept = int(bad.sum()), int(bad.sum()), weights
    was = (worst, clip)
    if not check:
        w = weights.copy()
        for _ in range(rounds):
            if not bad.any():
                break
            near = np.zeros(n, bool)
            near[ends[bad].ravel()] = True
            for _ in range(RINGS):
                hit = near[a] | near[b]
                near[ends[hit].ravel()] = True
            near &= ~mouth
            for _ in range(3):
                mean = np.zeros_like(w)
                np.add.at(mean, a, w[b])
                np.add.at(mean, b, w[a])
                w[near] = (w[near] + (mean / degree)[near]) / 2
            low = np.sort(w, axis=1)[:, -MOST][:, None]
            w[w < low] = 0
            w /= w.sum(1, keepdims=True)
            bad, worst, clip = torn(w)
            if bad.sum() < best:
                best, kept = int(bad.sum()), w.copy()
    changed = np.abs(kept[one] - own).max(1) > 1e-3
    if changed.any() and not check:
        groups = {i: obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name) for i, name in enumerate(names) if kept[:, i].any() or own[:, i].any()}
        for v in np.nonzero(changed)[0]:
            for i, g in groups.items():
                share = kept[one[v], i]
                if share > 1e-4:
                    g.add([int(v)], float(share), "REPLACE")
                elif own[v, i] > 0:
                    g.remove([int(v)])
    print(f"TEAR {obj.name}: {before} -> {best} of {len(a)} edges, worst {was[0] * 100:.0f}% of its size in {was[1]}, {0 if check else int(changed.sum())} points smoothed", flush=True)
    return bool(changed.any()) and not check


rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
scene_frame = bpy.context.scene.frame_current
names, frames = poses(rig)
dirty = [mend(o, rig, names, frames) for o in list(bpy.data.objects) if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers)]
bpy.context.scene.frame_set(scene_frame)
if any(dirty):
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_mainfile(compress=True)
