// Purpose: Lists what a scene has where, by name or position (KIT_PROBE), in batch: for finding what a playtest saw at a coordinate.
// Needs: Unity 2022.3+. Put it in an Editor folder.
// Batch: KIT_PROBE="Door;Lamp;@-317,-192" Unity -batchmode -quit -projectPath <project> -executeMethod KitTools.SceneProbe.Run [-probeScene Assets/Scenes/X.unity] -logFile out.log
// Writes Logs/scene_probe.txt. Positions in a scene file are local to their parents, so a coordinate can't be read from the YAML: ask this.
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace KitTools
{
    /// <summary>
    /// What a scene has where, for finding what a playtest saw ("what's the huge ??? at -317, -192"), in batch:
    /// <c>KIT_PROBE="Door;Lamp;@-317,-192"</c> lists the objects whose names hold each word, with where they are, and the big
    /// renderers within <see cref="Radius"/> of each, and of each "@x,z" point, with their paths. The scene is the one named by
    /// -probeScene, else the open one. Written to Logs/scene_probe.txt.
    /// </summary>
    public static class SceneProbe
    {
        public const float Radius = 70f, Big = 1.2f;

        [MenuItem("Tools/Kit/Scene Probe (KIT_PROBE)")]
        public static void Run()
        {
            string ask = System.Environment.GetEnvironmentVariable("KIT_PROBE") ?? "";
            string scene = Arg("-probeScene");
            if (!string.IsNullOrEmpty(scene)) EditorSceneManager.OpenScene(scene, OpenSceneMode.Single);
            var all = Object.FindObjectsByType<Transform>(FindObjectsInactive.Include, FindObjectsSortMode.None);
            var renderers = Object.FindObjectsByType<Renderer>(FindObjectsInactive.Include, FindObjectsSortMode.None);
            var text = new StringBuilder();
            foreach (var part in ask.Split(';').Select(p => p.Trim()).Where(p => p.Length > 0))
            {
                var centres = new List<(string, Vector3)>();
                if (part.StartsWith("@"))
                {
                    var xz = part.Substring(1).Split(',');
                    centres.Add((part, new Vector3(float.Parse(xz[0], System.Globalization.CultureInfo.InvariantCulture), 0f, float.Parse(xz[1], System.Globalization.CultureInfo.InvariantCulture))));
                }
                else
                    foreach (var t in all)
                        if (t.name.Contains(part) && centres.Count < 6)
                        {
                            text.AppendLine($"{PathOf(t)} at {t.position}");
                            if (t.parent == null || !t.parent.name.Contains(part)) centres.Add((t.name, t.position));
                        }
                foreach (var (name, at) in centres.Take(3))
                {
                    text.AppendLine($"== big things within {Radius} m of {name} {at}");
                    foreach (var r in renderers.Where(r => Flat(r.bounds.center - at) < Radius && r.bounds.size.y > Big)
                                 .OrderByDescending(r => r.bounds.size.y).Take(60))
                        text.AppendLine($"  {PathOf(r.transform)}  size {r.bounds.size}  at {r.bounds.center}  {(r.GetComponentInParent<Animator>() != null ? "animated" : "still")}");
                }
            }
            Directory.CreateDirectory("Logs");
            File.WriteAllText("Logs/scene_probe.txt", text.ToString());
            Debug.Log("[probe] written Logs/scene_probe.txt");
        }

        private static string Arg(string name)
        {
            var args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (args[i] == name) return args[i + 1];
            return null;
        }

        private static float Flat(Vector3 v) => new Vector2(v.x, v.z).magnitude;

        private static string PathOf(Transform t)
        {
            var path = t.name;
            for (var up = t.parent; up != null; up = up.parent) path = up.name + "/" + path;
            return path;
        }
    }
}
