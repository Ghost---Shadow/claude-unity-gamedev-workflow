// Purpose: Colliders authored in a model's .blend (COL_ objects): their names read, sized from a mesh's bounds, made on import, HasOwn.
// Needs: Unity 2022.3+. Put it in Assets/Scripts/KitTools/ with BlendCollider.cs. Pairs with Editor/BlendColliders.cs
// (the importer) and blender/write_colliders.py (writes the COL_ objects into a .blend).
using System;
using System.Collections.Generic;
using UnityEngine;

namespace KitTools
{
    /// <summary>The collider a <c>COL_</c> object's name asks for.</summary>
    public enum ColliderShape { Box, Sphere, Capsule, Mesh, Convex }

    /// <summary>What a <c>COL_</c> collider is for: a plain solid, one that deals blows (<c>_HIT</c>) or one that takes them (<c>_HURT</c>).</summary>
    public enum ColliderRole { Solid, Hit, Hurt }

    /// <summary>
    /// A model's colliders live in its .blend: objects named <c>COL_&lt;Box|Sphere|Capsule|Mesh|Convex&gt;_&lt;name&gt;[_HIT|_HURT][_TRIG]</c>,
    /// sized and placed in Blender, kept on a <c>Colliders</c> collection, so they can be fixed by hand there. On import
    /// (Editor/BlendColliders) each becomes the Unity collider its name says, on its own node (a bone's, if it's parented to one),
    /// sized from its mesh's bounds, its renderer gone. Code that would give a model a collider of its own asks
    /// <see cref="HasOwn"/> first and keeps the model's.
    /// </summary>
    public static class ModelColliders
    {
        public const string Prefix = "COL_";

        /// <summary>A <c>COL_</c> name read.</summary>
        public struct Parsed
        {
            public ColliderShape Shape;
            /// <summary>Its own name, between the shape and the suffixes ("Forearm.L" in COL_Capsule_Forearm.L_HIT).</summary>
            public string Part;
            public ColliderRole Role;
            public bool Trigger;
        }

        /// <summary>
        /// Reads <c>COL_&lt;Shape&gt;_&lt;name&gt;[_HIT|_HURT][_TRIG]</c>: the shape (any case), its name, and the suffixes in either
        /// order. A Blender copy's ".001" at the end is let be. False for anything else, a name with no part among them.
        /// </summary>
        public static bool TryParse(string name, out Parsed parsed)
        {
            parsed = default;
            if (string.IsNullOrEmpty(name) || !name.StartsWith(Prefix, StringComparison.OrdinalIgnoreCase)) return false;
            string rest = name.Substring(Prefix.Length);
            // Blender's copies: COL_Box_Body.001 (and COL_Box_Body_HIT.001).
            int dot = rest.LastIndexOf('.');
            if (dot > 0 && dot < rest.Length - 1 && IsDigits(rest, dot + 1)) rest = rest.Substring(0, dot);
            int bar = rest.IndexOf('_');
            if (bar <= 0) return false;
            if (!Enum.TryParse(rest.Substring(0, bar), true, out ColliderShape shape) || !Enum.IsDefined(typeof(ColliderShape), shape)) return false;
            if (int.TryParse(rest.Substring(0, bar), out _)) return false; // Enum.TryParse takes "1" as Sphere
            string part = rest.Substring(bar + 1);
            var role = ColliderRole.Solid;
            bool trigger = false;
            for (bool more = true; more;)
            {
                more = false;
                if (EndsWith(ref part, "_TRIG")) { trigger = true; more = true; }
                else if (role == ColliderRole.Solid && EndsWith(ref part, "_HIT")) { role = ColliderRole.Hit; more = true; }
                else if (role == ColliderRole.Solid && EndsWith(ref part, "_HURT")) { role = ColliderRole.Hurt; more = true; }
            }
            if (part.Length == 0) return false;
            parsed = new Parsed { Shape = shape, Part = part, Role = role, Trigger = trigger };
            return true;
        }

        /// <summary>The name a shape is written under in a .blend (the inverse of <see cref="TryParse"/>).</summary>
        public static string Name(ColliderShape shape, string part, ColliderRole role = ColliderRole.Solid, bool trigger = false) =>
            Prefix + shape + "_" + part + (role == ColliderRole.Hit ? "_HIT" : role == ColliderRole.Hurt ? "_HURT" : "") + (trigger ? "_TRIG" : "");

        private static bool IsDigits(string s, int from)
        {
            for (int i = from; i < s.Length; i++)
                if (s[i] < '0' || s[i] > '9') return false;
            return true;
        }

        private static bool EndsWith(ref string part, string suffix)
        {
            if (part.Length <= suffix.Length || !part.EndsWith(suffix, StringComparison.OrdinalIgnoreCase)) return false;
            part = part.Substring(0, part.Length - suffix.Length);
            return true;
        }

        /// <summary>
        /// A capsule round <paramref name="bounds"/>: along its longest side (<paramref name="direction"/> 0 x, 1 y, 2 z), as
        /// long as that side, as thick as the wider of the other two.
        /// </summary>
        public static void CapsuleOf(Bounds bounds, out float radius, out float height, out int direction)
        {
            var s = bounds.size;
            direction = s.x >= s.y && s.x >= s.z ? 0 : s.y >= s.z ? 1 : 2;
            float a = s[(direction + 1) % 3], b = s[(direction + 2) % 3];
            radius = Mathf.Max(a, b) * 0.5f;
            height = Mathf.Max(s[direction], radius * 2f);
        }

        /// <summary>A sphere round <paramref name="bounds"/>: as wide as its widest side.</summary>
        public static float SphereRadius(Bounds bounds) => Mathf.Max(bounds.extents.x, bounds.extents.y, bounds.extents.z);

        /// <summary>
        /// The collider <paramref name="parsed"/> asks for, put on <paramref name="node"/> and fitted to <paramref name="bounds"/>
        /// (its mesh's, in the node's own space); <paramref name="mesh"/> for a Mesh or Convex one. With the
        /// <see cref="BlendCollider"/> mark that says it came from the model.
        /// </summary>
        public static Collider Make(GameObject node, Parsed parsed, Bounds bounds, Mesh mesh)
        {
            Collider made;
            switch (parsed.Shape)
            {
                case ColliderShape.Box:
                    var box = node.AddComponent<BoxCollider>();
                    box.center = bounds.center;
                    box.size = bounds.size;
                    made = box;
                    break;
                case ColliderShape.Sphere:
                    var sphere = node.AddComponent<SphereCollider>();
                    sphere.center = bounds.center;
                    sphere.radius = SphereRadius(bounds);
                    made = sphere;
                    break;
                case ColliderShape.Capsule:
                    var capsule = node.AddComponent<CapsuleCollider>();
                    CapsuleOf(bounds, out float radius, out float height, out int direction);
                    capsule.center = bounds.center;
                    capsule.radius = radius;
                    capsule.height = height;
                    capsule.direction = direction;
                    made = capsule;
                    break;
                default:
                    var meshCollider = node.AddComponent<MeshCollider>();
                    meshCollider.sharedMesh = mesh;
                    meshCollider.convex = parsed.Shape == ColliderShape.Convex;
                    made = meshCollider;
                    break;
            }
            made.isTrigger = parsed.Trigger;
            var mark = node.GetComponent<BlendCollider>();
            if (mark == null) mark = node.AddComponent<BlendCollider>();
            mark.Role = parsed.Role;
            mark.Part = parsed.Part;
            return made;
        }

        /// <summary>Whether <paramref name="go"/> (or anything under it) wears colliders from its model's .blend.</summary>
        public static bool HasOwn(GameObject go) => go != null && go.GetComponentInChildren<BlendCollider>(true) != null;

        /// <summary>Its colliders from the .blend, on it and under it.</summary>
        public static List<Collider> Own(GameObject go)
        {
            var found = new List<Collider>();
            if (go == null) return found;
            foreach (var mark in go.GetComponentsInChildren<BlendCollider>(true))
                found.AddRange(mark.GetComponents<Collider>());
            return found;
        }
    }
}
