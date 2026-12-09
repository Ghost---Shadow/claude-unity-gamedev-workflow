// Purpose: Lists every animated model's clips as Unity imported them, beside the takes in the file and the .meta's clip list.
// Needs: Unity 2022.3+. Put it in an Editor folder. Batch: -executeMethod KitTools.ModelClipReport.Run [-clipFolders Assets/Art/Characters,Assets/Art/Animals]
// (default folder: Assets). Writes Logs/model-clips.txt. ReimportAndRun forces every model through its importer first.
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEngine;

namespace KitTools
{
    /// <summary>
    /// For each model under the -clipFolders (default Assets; a .blend or an .fbx): the takes Unity found in the file
    /// (<c>ModelImporter.defaultClipAnimations</c>), the clips the .meta asks for (<c>clipAnimations</c>: name, take, frames), and
    /// the clips that came out (<c>LoadAllAssetsAtPath</c>), with any clip whose take wasn't found named. Written to
    /// <c>Logs/model-clips.txt</c> and the log. The check for a pipeline that moves models from FBX to .blend files.
    /// Batch: <c>-executeMethod KitTools.ModelClipReport.Run</c>.
    /// </summary>
    public static class ModelClipReport
    {
        /// <summary>
        /// Converts every model again (a .blend's conversion is cached by its content, so a change to Blender's import hook
        /// isn't seen till each is forced), then reports. Batch: <c>-executeMethod KitTools.ModelClipReport.ReimportAndRun</c>.
        /// </summary>
        private static string[] Folders()
        {
            var args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (args[i] == "-clipFolders") return args[i + 1].Split(',', System.StringSplitOptions.RemoveEmptyEntries);
            return new[] { "Assets" };
        }

        public static void ReimportAndRun()
        {
            foreach (string root in Folders())
            foreach (string guid in AssetDatabase.FindAssets("t:Model", new[] { root }))
                AssetDatabase.ImportAsset(AssetDatabase.GUIDToAssetPath(guid), ImportAssetOptions.ForceUpdate);
            Run();
        }

        public static void Run()
        {
            var text = new StringBuilder();
            int models = 0, missing = 0;
            foreach (string root in Folders())
            foreach (string guid in AssetDatabase.FindAssets("t:Model", new[] { root }))
            {
                string path = AssetDatabase.GUIDToAssetPath(guid);
                if (!(AssetImporter.GetAtPath(path) is ModelImporter importer)) continue;
                models++;
                var takes = importer.defaultClipAnimations.Select(c => c.takeName).ToArray();
                var asked = importer.clipAnimations;
                var made = AssetDatabase.LoadAllAssetsAtPath(path).OfType<AnimationClip>()
                    .Where(c => !c.name.StartsWith("__preview__")).ToArray();
                text.AppendLine($"{path}: {takes.Length} takes in the file, {asked.Length} clips asked, {made.Length} made");
                text.AppendLine($"  takes: {string.Join(", ", takes)}");
                foreach (var clip in asked)
                {
                    bool found = takes.Contains(clip.takeName);
                    if (!found) missing++;
                    text.AppendLine($"  asked {clip.name} <- take {clip.takeName} [{clip.firstFrame:0}-{clip.lastFrame:0}]{(found ? string.Empty : "  ** TAKE NOT IN THE FILE **")}");
                }
                text.AppendLine($"  made: {string.Join(", ", made.Select(c => $"{c.name} ({c.length:0.00} s)"))}");
            }
            text.Insert(0, $"[ModelClipReport] {models} models, {missing} asked clips whose take isn't in the file\n");
            string outPath = Path.Combine(Path.GetDirectoryName(Application.dataPath) ?? ".", "Logs", "model-clips.txt");
            File.WriteAllText(outPath, text.ToString());
            Debug.Log(text.ToString());
        }
    }
}
