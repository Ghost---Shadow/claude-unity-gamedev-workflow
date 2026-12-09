// Purpose: Finds reachable things with no collider: a mesh renderer in the walkable area, low enough to walk into, with no solid collider meeting it.
// Needs: Unity 2022.3+; ZFightScan.cs beside it (for PathOf). Put it in Assets/Scripts/KitTools/. Editor menu: Tools/Kit/Check Missing Colliders (open scene) in Editor/SceneAudit.cs.
using System;
using System.Collections.Generic;
using UnityEngine;

namespace KitTools
{
    /// <summary>
    /// The collision checker: every renderer a player can reach (inside <c>walkable</c>, its foot under <see cref="ReachHeight"/>,
    /// big enough to be walked into) must have a solid collider that its bounds meet: its own, a parent's, a child's or a neighbour's
    /// (a wall's one box covers what hangs on it). A trigger doesn't count. Tests run it on a scene they build; the editor menu or the
    /// Unity service hands it a built scene's renderers and colliders, and the list it gives is the fix list.
    /// </summary>
    public static class CollisionScan
    {
        /// <summary>The highest a renderer's foot may be and still count as reachable (m), the least it must measure across (m), and how far its bounds are shrunk to ask for a collider (m).</summary>
        public const float ReachHeight = 3f, LeastSize = 0.35f, Shrink = 0.04f;

        /// <summary>Whether a renderer's bounds are a thing to bump into: in the walkable ground, low enough, and big enough.</summary>
        public static bool Reachable(Bounds renderer, Bounds walkable)
        {
            if (renderer.size.magnitude < LeastSize) return false;
            if (renderer.min.y > walkable.min.y + ReachHeight) return false;
            return walkable.Intersects(new Bounds(new Vector3(renderer.center.x, walkable.center.y, renderer.center.z), new Vector3(renderer.size.x, walkable.size.y, renderer.size.z)));
        }

        /// <summary>Whether any of the solid colliders' bounds meets a renderer's bounds (shrunk a little, so a thing standing beside another isn't covered by it).</summary>
        public static bool Covered(Bounds renderer, IEnumerable<Bounds> solids)
        {
            var shrunk = new Bounds(renderer.center, Vector3.Max(renderer.size - Vector3.one * (Shrink * 2f), Vector3.one * 0.01f));
            foreach (var s in solids)
                if (s.Intersects(shrunk)) return true;
            return false;
        }

        /// <summary>
        /// A line for each reachable renderer with no solid collider meeting it, in <paramref name="renderers"/>' order, the first
        /// <paramref name="most"/>. <paramref name="skip"/>: a renderer to leave out (grass, a coin, a flame: by its transform).
        /// </summary>
        public static List<string> Missing(IList<Renderer> renderers, IList<Collider> colliders, Bounds walkable, Func<Transform, bool> skip = null, Func<Transform, string> name = null, int most = 400)
        {
            name ??= ZFightScan.PathOf;
            var solids = new List<Bounds>();
            foreach (var c in colliders)
                if (c != null && c.enabled && !c.isTrigger && c.gameObject.activeInHierarchy && !(c is TerrainCollider)) solids.Add(c.bounds);
            var lines = new List<string>();
            foreach (var r in renderers)
            {
                if (lines.Count >= most) break;
                if (r == null || !(r is MeshRenderer) || !r.enabled || !r.gameObject.activeInHierarchy) continue;
                if (skip != null && skip(r.transform)) continue;
                var b = r.bounds;
                if (!Reachable(b, walkable) || Covered(b, solids)) continue;
                lines.Add($"{name(r.transform)} at ({b.center.x:0}, {b.center.y:0.0}, {b.center.z:0}), {b.size.x:0.0} x {b.size.y:0.0} x {b.size.z:0.0} m");
            }
            return lines;
        }
    }
}
