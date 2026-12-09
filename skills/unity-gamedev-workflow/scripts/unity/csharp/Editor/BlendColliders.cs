// Purpose: On model import, each COL_<Box|Sphere|Capsule|Mesh|Convex>_<name>[_HIT|_HURT][_TRIG] object becomes that Unity collider, its renderer gone.
// Needs: Unity 2022.3+; Runtime/ModelColliders.cs and Runtime/BlendCollider.cs (namespace KitTools). Put this in an Editor folder.
// Pairs with blender/write_colliders.py. Models are re-imported when this file changes (an AssetPostprocessor's version bumps it).
using UnityEditor;
using UnityEngine;

namespace KitTools
{
    /// <summary>
    /// The colliders a model's .blend carries. Every node of an imported model named
    /// <c>COL_&lt;Box|Sphere|Capsule|Mesh|Convex&gt;_&lt;name&gt;[_HIT|_HURT][_TRIG]</c> (<see cref="ModelColliders.TryParse"/>) gets that
    /// collider, sized from its mesh's bounds in its own space (a capsule along the longest side; a Mesh or Convex one of the mesh
    /// itself), a trigger with <c>_TRIG</c>, and a <see cref="BlendCollider"/> with its role; its renderer and mesh filter go. On a
    /// node parented to a bone it follows the bone. Runs early (order -20), before other model rules, so they never see a collider's mesh.
    /// </summary>
    public class BlendColliders : AssetPostprocessor
    {
        // Bump when the rules change, so every model is imported again with them.
        public override uint GetVersion() => 1;

        public override int GetPostprocessOrder() => -20;

        private void OnPostprocessModel(GameObject root) => Apply(root);

        /// <summary>Turns every <c>COL_</c> node under <paramref name="root"/> into its collider. How many it made.</summary>
        public static int Apply(GameObject root)
        {
            int made = 0;
            foreach (var t in root.GetComponentsInChildren<Transform>(true))
            {
                if (!ModelColliders.TryParse(t.name, out var parsed)) continue;
                var go = t.gameObject;
                Mesh mesh = null;
                if (go.TryGetComponent<MeshFilter>(out var filter)) mesh = filter.sharedMesh;
                if (mesh == null && go.TryGetComponent<SkinnedMeshRenderer>(out var skin)) mesh = skin.sharedMesh;
                if (mesh == null)
                {
                    Debug.LogWarning($"BlendColliders: {t.name} has no mesh to size it by; left as it is.");
                    continue;
                }
                ModelColliders.Make(go, parsed, mesh.bounds, mesh);
                foreach (var r in go.GetComponents<Renderer>()) Object.DestroyImmediate(r);
                if (filter != null) Object.DestroyImmediate(filter);
                made++;
            }
            return made;
        }
    }
}
