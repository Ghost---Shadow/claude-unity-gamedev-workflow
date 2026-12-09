// Purpose: On model import, the .blend's X_LOD1 and X_LOD2 copies (blender/make_lods.py) and X become one LODGroup on the root.
// Needs: Unity 2022.3+; Runtime/ModelLods.cs and Runtime/ModelColliders.cs (namespace KitTools). Put this in an Editor folder.
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace KitTools
{
    /// <summary>
    /// A model's .blend carries its far levels as objects (blender/make_lods.py): beside each mesh X, X_LOD1 and X_LOD2, decimated
    /// from it (a static one's as its children at no offset, a rigged one's as its siblings on the same bones). X keeps its name, so
    /// whatever finds it by name still does. On import this makes one LODGroup on the model's root: level 0 every renderer but the
    /// copies, level 1 and 2 the copies (and any renderer without a copy, so nothing vanishes), switching at
    /// <see cref="ModelLods.FirstSwitchMetres"/> and <see cref="ModelLods.SecondSwitchMetres"/> at the size it's made, cross-faded,
    /// and cut at <see cref="ModelLods.PropCullMetres"/> for a small prop only. Any LODGroup the importer made of the suffixes
    /// itself goes first. Runs after <see cref="BlendColliders"/> (order -10 against -20).
    /// </summary>
    public class BlendLods : AssetPostprocessor
    {
        // Bump when the rules change, so every model is imported again with them.
        public override uint GetVersion() => 1;

        public override int GetPostprocessOrder() => -10;

        /// <summary>
        /// Which models are small props (culled far off). Given the model's folder name (models are usually kept as
        /// Folder/Name/Name.blend); replace it with your own rule, e.g. a path prefix or a list of names.
        /// </summary>
        public static System.Func<string, bool> IsSmallProp = folder => false;

        private void OnPostprocessModel(GameObject root)
        {
            string folder = Path.GetFileName(Path.GetDirectoryName(assetPath));
            Apply(root, IsSmallProp != null && IsSmallProp(folder));
        }

        /// <summary>The renderers of a model with Blender levels: each level's, level 0 first. Null if it has no copies.</summary>
        public static List<Renderer>[] Levels(GameObject root)
        {
            var all = root.GetComponentsInChildren<Renderer>(true).Where(r => !r.name.StartsWith(ModelColliders.Prefix)).ToList();
            if (!all.Any(r => ModelLods.IsLevelCopy(r.name))) return null;
            var levels = new List<Renderer>[3];
            levels[0] = all.Where(r => !ModelLods.IsLevelCopy(r.name)).ToList();
            for (int level = 1; level < 3; level++)
            {
                var copies = all.Where(r => ModelLods.LevelOf(r.name) == level).ToList();
                var covered = new HashSet<string>(copies.Select(r => ModelLods.LevelBase(r.name)));
                // A part without a copy at this level stays drawn in it (a mesh with shape keys, a part added by hand).
                levels[level] = copies.Concat(levels[0].Where(r => !covered.Contains(r.name))).ToList();
            }
            return levels;
        }

        /// <summary>The root's LODGroup of the model's Blender levels; false (and nothing changed) for a model without them.</summary>
        public static bool Apply(GameObject root, bool smallProp)
        {
            var levels = Levels(root);
            if (levels == null) return false;
            foreach (var made in root.GetComponentsInChildren<LODGroup>(true)) Object.DestroyImmediate(made);
            var group = root.AddComponent<LODGroup>();
            group.SetLODs(levels.Select((r, i) => new LOD(0.5f / (i + 1), r.ToArray())).ToArray());
            group.RecalculateBounds();
            var heights = ModelLods.LevelHeights(ModelLods.WorldSize(group), smallProp);
            group.SetLODs(levels.Select((r, i) => new LOD(heights[i], r.ToArray())).ToArray());
            ModelLods.CrossFade(group);
            return true;
        }

        /// <summary>Every renderer that's in a Blender level (none for a model without them).</summary>
        public static HashSet<Renderer> InLevels(GameObject root)
        {
            var levels = Levels(root);
            return levels == null ? new HashSet<Renderer>() : new HashSet<Renderer>(levels.SelectMany(l => l));
        }
    }
}
