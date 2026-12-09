// Purpose: Every file holding a material, less models remapped to .mat files (loading those ran the tests out of RAM).
// Needs: Unity 2022.3+. Put it in an Editor folder. Use: foreach (var path in MaterialFiles.Paths("Assets")) { ... }
using System.Collections.Generic;
using System.IO;
using UnityEditor;

namespace KitTools
{
    /// <summary>
    /// The files to load for "every material in the game". <c>FindAssets("t:Material")</c> lists the model files too, and loading one
    /// for its material loads the whole model, meshes, clips and all: the material checks did that to every model, which with every
    /// texture took the batch editor past the RAM and out to the SSD. A model whose materials are
    /// remapped to .mat files (its .meta's externalObjects) is left out, since those .mat files are in the list themselves; a model
    /// with materials of its own stays.
    /// </summary>
    public static class MaterialFiles
    {
        /// <summary>The paths, each once, under <paramref name="folder"/>.</summary>
        public static IEnumerable<string> Paths(string folder = "Assets")
        {
            var seen = new HashSet<string>();
            foreach (string guid in AssetDatabase.FindAssets("t:Material", new[] { folder }))
            {
                string path = AssetDatabase.GUIDToAssetPath(guid);
                if (!seen.Add(path)) continue;
                if (!path.EndsWith(".mat", System.StringComparison.OrdinalIgnoreCase) && RemapsItsMaterials(path)) continue;
                yield return path;
            }
        }

        /// <summary>Does a model's .meta send its materials to .mat files (externalObjects of type Material)?</summary>
        public static bool RemapsItsMaterials(string modelPath)
        {
            string meta = modelPath + ".meta";
            if (!File.Exists(meta)) return false;
            return RemapsItsMaterialsText(File.ReadAllText(meta));
        }

        /// <summary>The rule, on a .meta's text (testable without a file).</summary>
        public static bool RemapsItsMaterialsText(string metaText) =>
            metaText != null && metaText.Contains("type: UnityEngine:Material");
    }
}
