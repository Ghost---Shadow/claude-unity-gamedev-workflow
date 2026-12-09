// Purpose: Finds z-fighting: pairs of faces in one plane, facing one way, that overlap; usable from tests, the editor and a dev console.
// Needs: Unity 2022.3+ (Unity 6 fine). Put it in Assets/Scripts/KitTools/ (runtime assembly, no editor references). Meshes must be
// Read/Write enabled (mesh.isReadable) or they are skipped (the count of skipped ones comes back from SkippedUnreadable).
// Use it: KitTools.ZFightScan.Pairs(renderers) -> one line per fighting pair; the editor menu Tools/Kit/Check Z-Fighting (open scene)
// in Editor/SceneAudit.cs runs it over the open scene and writes Logs/zfight-<scene>.txt.
using System;
using System.Collections.Generic;
using UnityEngine;

namespace KitTools
{
    /// <summary>
    /// The z-fighting checker: faces of static meshes facing the same way in the same plane (within <see cref="Coplanar"/>) that
    /// overlap, from two renderers or within one mesh. A pair is reported once, however many of its faces fight.
    /// How it works: every triangle (the mesh's first LOD level, in world space) gets a plane key (its normal rounded to 1/40 and its
    /// distance from the origin in steps of 2 x <see cref="Coplanar"/>); only triangles under the same or a neighbouring key are
    /// compared, so a whole scene is a few passes over the triangles, not n squared. Two triangles fight when their normals agree to
    /// about 1.8 degrees, they lie within <see cref="Coplanar"/> of one plane, and they overlap by more than an edge's width (a
    /// separating-axis test in the plane). Triangles of one mesh that share an edge (a quad's two halves) don't count.
    /// </summary>
    public static class ZFightScan
    {
        /// <summary>How near two faces have to lie to the one plane to fight (m), and the least face that counts (m^2).</summary>
        public const float Coplanar = 0.002f, LeastFace = 0.01f;

        /// <summary>Meshes passed over by the last <see cref="Pairs"/> because they weren't readable (Read/Write off).</summary>
        public static int SkippedUnreadable { get; private set; }

        private struct Face
        {
            public int Renderer;
            public Vector3 A, B, C, Normal;
        }

        /// <summary>
        /// Pairs of renderers (or one with itself) with faces fighting, one line a pair with where; the first <paramref name="most"/>.
        /// <paramref name="skip"/>: a renderer to leave out (its transform); <paramref name="name"/>: how a renderer is named in a line.
        /// </summary>
        public static List<string> Pairs(IList<Renderer> renderers, Func<Transform, bool> skip = null, Func<Transform, string> name = null, int most = 400)
        {
            name ??= PathOf;
            SkippedUnreadable = 0;
            var faces = new List<Face>();
            var byPlane = new Dictionary<(int, int, int, int), List<int>>();
            for (int r = 0; r < renderers.Count; r++)
            {
                var renderer = renderers[r];
                if (!(renderer is MeshRenderer) || !renderer.enabled || !renderer.gameObject.activeInHierarchy) continue;
                if (skip != null && skip(renderer.transform)) continue;
                var filter = renderer.GetComponent<MeshFilter>();
                var mesh = filter != null ? filter.sharedMesh : null;
                if (mesh == null) continue;
                if (!mesh.isReadable) { SkippedUnreadable++; continue; }
                var toWorld = renderer.transform.localToWorldMatrix;
                var v = mesh.vertices;
                for (int sub = 0; sub < mesh.subMeshCount; sub++)
                {
                    if (mesh.GetTopology(sub) != MeshTopology.Triangles) continue;
                    // Its first level only: a mesh's own LOD levels share its index buffer, and a far level's faces lie over the near one's.
                    var tris = mesh.lodCount > 1 ? mesh.GetTriangles(submesh: sub, meshLod: 0, applyBaseVertex: true) : mesh.GetTriangles(sub);
                    for (int t = 0; t + 2 < tris.Length; t += 3)
                    {
                        var a = toWorld.MultiplyPoint3x4(v[tris[t]]);
                        var b = toWorld.MultiplyPoint3x4(v[tris[t + 1]]);
                        var c = toWorld.MultiplyPoint3x4(v[tris[t + 2]]);
                        var cross = Vector3.Cross(b - a, c - a);
                        float area = cross.magnitude * 0.5f;
                        if (area < LeastFace) continue;
                        var n = cross / (area * 2f);
                        var key = PlaneKey(n, Vector3.Dot(n, a));
                        if (!byPlane.TryGetValue(key, out var list)) byPlane[key] = list = new List<int>();
                        list.Add(faces.Count);
                        faces.Add(new Face { Renderer = r, A = a, B = b, C = c, Normal = n });
                    }
                }
            }
            var found = new List<string>();
            var told = new HashSet<(int, int)>();
            foreach (var pair in byPlane)
            {
                var (nx, ny, nz, d) = pair.Key;
                // The planes either side, so two faces either side of a step aren't missed.
                var near = new List<int>(pair.Value);
                foreach (int dd in new[] { d - 1, d + 1 })
                    if (byPlane.TryGetValue((nx, ny, nz, dd), out var more)) near.AddRange(more);
                var own = new HashSet<int>(pair.Value);
                foreach (int i in pair.Value)
                    foreach (int j in near)
                    {
                        if (j <= i && own.Contains(j)) continue;
                        var f = faces[i];
                        var g = faces[j];
                        var key = f.Renderer < g.Renderer ? (f.Renderer, g.Renderer) : (g.Renderer, f.Renderer);
                        if (told.Contains(key)) continue;
                        if (Vector3.Dot(f.Normal, g.Normal) < 0.9995f) continue;
                        if (Mathf.Abs(Vector3.Dot(f.Normal, g.A - f.A)) > Coplanar) continue;
                        if (f.Renderer == g.Renderer && SharesTwo(f, g)) continue;
                        if (!Overlaps(f, g)) continue;
                        told.Add(key);
                        var at = (f.A + f.B + f.C) / 3f;
                        string with = f.Renderer == g.Renderer ? "itself" : name(renderers[g.Renderer].transform);
                        found.Add($"{name(renderers[f.Renderer].transform)} and {with} at ({at.x:0.0}, {at.y:0.00}, {at.z:0.0})");
                        if (found.Count >= most) return found;
                    }
            }
            return found;
        }

        /// <summary>Every mesh renderer with its bounds within <paramref name="radius"/> of <paramref name="centre"/>, checked (for a dev console's "zfight").</summary>
        public static List<string> Around(Vector3 centre, float radius, int most = 200)
        {
            var near = new List<Renderer>();
            foreach (var r in UnityEngine.Object.FindObjectsByType<MeshRenderer>(FindObjectsSortMode.None))
                if (r.bounds.SqrDistance(centre) <= radius * radius) near.Add(r);
            return Pairs(near, null, null, most);
        }

        /// <summary>A transform's path from its root, the scene's way ("World/Street/Diner/Walls").</summary>
        public static string PathOf(Transform t)
        {
            var parts = new List<string>();
            for (var p = t; p != null; p = p.parent) parts.Insert(0, p.name);
            return string.Join("/", parts);
        }

        private static (int, int, int, int) PlaneKey(Vector3 n, float d) =>
            (Mathf.RoundToInt(n.x * 40f), Mathf.RoundToInt(n.y * 40f), Mathf.RoundToInt(n.z * 40f), Mathf.FloorToInt(d / (Coplanar * 2f)));

        /// <summary>Two faces of one mesh with an edge in common: a quad's halves, not one over the other.</summary>
        private static bool SharesTwo(Face f, Face g)
        {
            int same = 0;
            foreach (var p in new[] { f.A, f.B, f.C })
                foreach (var q in new[] { g.A, g.B, g.C })
                    if ((p - q).sqrMagnitude < 1e-8f) same++;
            return same >= 2;
        }

        /// <summary>Two faces in one plane cover some of the same ground (more than a shared edge), by the separating axes in the plane.</summary>
        private static bool Overlaps(Face f, Face g)
        {
            var u = (f.B - f.A).normalized;
            var w = Vector3.Cross(f.Normal, u);
            Vector2 P(Vector3 p) => new Vector2(Vector3.Dot(p - f.A, u), Vector3.Dot(p - f.A, w));
            var a = new[] { P(f.A), P(f.B), P(f.C) };
            var b = new[] { P(g.A), P(g.B), P(g.C) };
            foreach (var tri in new[] { a, b })
                for (int e = 0; e < 3; e++)
                {
                    var edge = tri[(e + 1) % 3] - tri[e];
                    var axis = new Vector2(-edge.y, edge.x).normalized;
                    float aMin = float.MaxValue, aMax = float.MinValue, bMin = float.MaxValue, bMax = float.MinValue;
                    foreach (var p in a) { float x = Vector2.Dot(p, axis); aMin = Mathf.Min(aMin, x); aMax = Mathf.Max(aMax, x); }
                    foreach (var p in b) { float x = Vector2.Dot(p, axis); bMin = Mathf.Min(bMin, x); bMax = Mathf.Max(bMax, x); }
                    // A millimetre's overlap or less is an edge touching, not a face over a face.
                    if (aMax - bMin <= 0.001f || bMax - aMin <= 0.001f) return false;
                }
            return true;
        }
    }
}
