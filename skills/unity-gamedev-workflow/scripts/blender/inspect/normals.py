"""A mesh's soundness, welded: its boundary (hole) edges, non-manifold edges, faces flipped against their neighbours, and
islands: for a model that shades dark in patches or shows holes.

    blender -b --factory-startup --python normals.py -- <model.glb|model.fbx>
Needs Blender 3.6+. (weld_and_clean.py --report-only gives the numbers before and after a weld for any model.)
"""
import bpy, bmesh, sys
args = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
(bpy.ops.import_scene.fbx if args[0].endswith(".fbx") else bpy.ops.import_scene.gltf)(filepath=args[0])
print("PROBE blender", bpy.app.version_string)
for o in bpy.context.scene.objects:
    if o.type != "MESH":
        continue
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    before = [f.normal.copy() for f in bm.faces]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    flipped = sum(1 for f, n in zip(bm.faces, before) if f.normal.dot(n) < 0)
    islands = 0
    seen = set()
    for f in bm.faces:
        if f.index in seen: continue
        islands += 1
        stack = [f]
        while stack:
            g = stack.pop()
            if g.index in seen: continue
            seen.add(g.index)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen: stack.append(h)
    print(f"PROBE welded: verts {len(bm.verts)} boundary edges {sum(1 for e in bm.edges if e.is_boundary)} "
          f"non-manifold {sum(1 for e in bm.edges if not e.is_manifold)} flipped-by-recalc {flipped} islands {islands}")
    bm.free()
