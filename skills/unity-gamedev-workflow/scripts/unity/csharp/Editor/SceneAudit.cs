// Purpose: Walks a scene for what a player finds by chance: untextured materials, boxes overlapping in one plane, per-triangle z-fights.
// Needs: Unity 2022.3+; Assets/Scripts/KitTools/ZFightScan.cs (the runtime file beside this folder). Put this file in an Editor folder.
// Menu: Tools/Kit/Scene Audit (open scene), Check Z-Fighting (open scene), Check Missing Colliders (open scene) (also needs CollisionScan.cs).
// Batch (never with the editor open on the same project; use the unity service instead):
//   Unity -batchmode -quit -projectPath <project> -executeMethod KitTools.SceneAudit.Run      [-auditScene Assets/Scenes/X.unity] [-auditSkip Lettering,Decal]
//   Unity -batchmode -quit -projectPath <project> -executeMethod KitTools.SceneAudit.ZFight   [-auditScene Assets/Scenes/X.unity] [-auditSkip ...]
//   Unity -batchmode -quit -projectPath <project> -executeMethod KitTools.SceneAudit.Collisions [-auditScene ...] [-auditSkip ...]
// Reports: Logs/scene-audit.txt, Logs/zfight-<scene>.txt, Logs/collisions-<scene>.txt (relative to the project folder).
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
    /// Walks a scene for what a player finds by chance: renderers on a plain material with no map, biggest first, and pairs of
    /// boxes with a face in the same plane, overlapping (a kit's usual z-fights). <see cref="ZFight"/> is the careful one: every
    /// triangle of every static mesh renderer against its neighbours in the same plane (<see cref="KitTools.ZFightScan"/>).
    /// Only worth reading from the top: a far hill's list is long.
    /// </summary>
    public static class SceneAudit
    {
        public const string ReportPath = "Logs/scene-audit.txt";
        /// <summary>Faces this near each other fight in the depth buffer; pairs that meet in less than this much area don't show.</summary>
        private const float SamePlane = 0.004f, Overlap = 0.02f;
        private const float HashCell = 12f;
        private const int Listed = 200;

        [MenuItem("Tools/Kit/Scene Audit (open scene)")]
        public static void Run()
        {
            var renderers = Open(out _);
            var report = new StringBuilder();
            var plain = Plain(renderers);
            report.AppendLine($"# Plain: {plain.Count} groups, by what's on show");
            foreach (var line in plain.Take(Listed)) report.AppendLine(line);
            var fights = Fights(renderers);
            report.AppendLine();
            report.AppendLine($"# Same plane: {fights.Count} pairs, biggest first");
            foreach (var line in fights.Take(Listed)) report.AppendLine(line);
            Directory.CreateDirectory("Logs");
            File.WriteAllText(ReportPath, report.ToString());
            Debug.Log($"SceneAudit: {plain.Count} plain groups, {fights.Count} same-plane pairs, in {ReportPath}");
        }

        /// <summary>
        /// The per-triangle z-fight check over the open scene's mesh renderers (or the scene named by -auditScene), written to
        /// Logs/zfight-&lt;scene&gt;.txt; "none" when clean.
        /// </summary>
        [MenuItem("Tools/Kit/Check Z-Fighting (open scene)")]
        public static void ZFight()
        {
            var renderers = Open(out var scene);
            var pairs = ZFightScan.Pairs(renderers.Cast<Renderer>().ToList());
            string file = Path.Combine("Logs", $"zfight-{scene.name}.txt");
            Directory.CreateDirectory("Logs");
            File.WriteAllLines(file, pairs.Count == 0 ? new[] { "none" } : pairs.ToArray());
            string unread = ZFightScan.SkippedUnreadable > 0 ? $" ({ZFightScan.SkippedUnreadable} meshes skipped: Read/Write is off in their import settings)" : "";
            if (pairs.Count == 0) Debug.Log($"SceneAudit: no faces fighting in {scene.path} ({renderers.Count} renderers){unread}.");
            else Debug.LogWarning($"SceneAudit: {pairs.Count} pairs of faces fighting in {scene.path}, listed in {file}{unread}:\n" + string.Join("\n", pairs.GetRange(0, Mathf.Min(20, pairs.Count))));
        }

        /// <summary>
        /// Renderers a player can reach with no solid collider meeting them (<see cref="KitTools.CollisionScan"/>), written to
        /// Logs/collisions-&lt;scene&gt;.txt. The walkable area is the active terrains' bounds, else every renderer's.
        /// Batch: -executeMethod KitTools.SceneAudit.Collisions [-auditScene ...] [-auditSkip Grass,Coin].
        /// </summary>
        [MenuItem("Tools/Kit/Check Missing Colliders (open scene)")]
        public static void Collisions()
        {
            var renderers = Open(out var scene);
            Bounds walkable = default;
            bool any = false;
            foreach (var t in Terrain.activeTerrains)
            {
                var b = new Bounds(t.transform.position + t.terrainData.size * 0.5f, t.terrainData.size);
                if (any) walkable.Encapsulate(b); else { walkable = b; any = true; }
            }
            if (!any)
                foreach (var r in renderers)
                    if (any) walkable.Encapsulate(r.bounds); else { walkable = r.bounds; any = true; }
            var colliders = Object.FindObjectsByType<Collider>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
            var lines = CollisionScan.Missing(renderers.Cast<Renderer>().ToList(), colliders, walkable);
            string file = Path.Combine("Logs", $"collisions-{scene.name}.txt");
            Directory.CreateDirectory("Logs");
            File.WriteAllLines(file, lines.Count == 0 ? new[] { "none" } : lines.ToArray());
            Debug.Log($"SceneAudit: {lines.Count} reachable renderers without a collider in {scene.path}, listed in {file}");
        }

        /// <summary>The scene named by -auditScene (opened), else the open one; its enabled mesh renderers, less the -auditSkip name prefixes.</summary>
        private static List<MeshRenderer> Open(out UnityEngine.SceneManagement.Scene scene)
        {
            string path = Arg("-auditScene");
            if (!string.IsNullOrEmpty(path)) EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
            scene = EditorSceneManager.GetActiveScene();
            var skip = (Arg("-auditSkip") ?? "").Split(',', System.StringSplitOptions.RemoveEmptyEntries);
            return Object.FindObjectsByType<MeshRenderer>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .Where(r => r.enabled && !skip.Any(s => r.name.StartsWith(s))).ToList();
        }

        private static string Arg(string name)
        {
            var args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (args[i] == name) return args[i + 1];
            return null;
        }

        private static string PathOf(Transform t)
        {
            var names = new List<string>();
            for (int i = 0; t != null && i < 4; t = t.parent, i++) names.Insert(0, t.name);
            return string.Join("/", names);
        }

        private static bool HasMap(Material m)
        {
            // Built-in (_MainTex), URP (_BaseMap) and HDRP (_BaseColorMap) base colour slots.
            foreach (string slot in new[] { "_BaseColorMap", "_BaseMap", "_MainTex" })
                if (m.HasProperty(slot) && m.GetTexture(slot) != null) return true;
            return false;
        }

        private static List<string> Plain(List<MeshRenderer> renderers)
        {
            var groups = new Dictionary<string, (float area, int count, Vector3 at)>();
            foreach (var r in renderers)
                foreach (var m in r.sharedMaterials)
                {
                    if (m == null || HasMap(m)) continue;
                    var size = r.bounds.size;
                    float area = size.x * size.y + size.y * size.z + size.x * size.z;
                    string key = $"{m.name} on {PathOf(r.transform.parent)}";
                    groups.TryGetValue(key, out var g);
                    groups[key] = (g.area + area, g.count + 1, g.count == 0 ? r.bounds.center : g.at);
                }
            return groups.OrderByDescending(g => g.Value.area)
                .Select(g => $"{g.Value.area,9:0} m2  x{g.Value.count,-4} at ({g.Value.at.x:0}, {g.Value.at.y:0}, {g.Value.at.z:0})  {g.Key}").ToList();
        }

        private static List<string> Fights(List<MeshRenderer> renderers)
        {
            // Only meshes that are boxes in the world: their bounds are their faces, which is where a kit's z-fights are.
            var boxes = renderers.Where(r => r.GetComponent<MeshFilter>()?.sharedMesh != null
                    && r.GetComponent<MeshFilter>().sharedMesh.vertexCount <= 24 && Square(r.transform.rotation)).ToList();
            var cells = new Dictionary<Vector3Int, List<MeshRenderer>>();
            foreach (var r in boxes)
            {
                var b = r.bounds;
                for (int x = Cell(b.min.x); x <= Cell(b.max.x); x++)
                for (int y = Cell(b.min.y); y <= Cell(b.max.y); y++)
                for (int z = Cell(b.min.z); z <= Cell(b.max.z); z++)
                {
                    var key = new Vector3Int(x, y, z);
                    if (!cells.TryGetValue(key, out var list)) cells[key] = list = new List<MeshRenderer>();
                    list.Add(r);
                }
            }
            var seen = new HashSet<(int, int)>();
            var found = new List<(float area, string line)>();
            foreach (var list in cells.Values)
                for (int i = 0; i < list.Count; i++)
                for (int j = i + 1; j < list.Count; j++)
                {
                    int a = list[i].GetInstanceID(), b = list[j].GetInstanceID();
                    if (!seen.Add((Mathf.Min(a, b), Mathf.Max(a, b)))) continue;
                    float area = Shared(list[i].bounds, list[j].bounds);
                    if (area >= Overlap)
                        found.Add((area, $"{area,8:0.00} m2  at ({list[i].bounds.center.x:0}, {list[i].bounds.center.y:0}, {list[i].bounds.center.z:0})  {PathOf(list[i].transform)}  /  {PathOf(list[j].transform)}"));
                }
            return found.OrderByDescending(f => f.area).Select(f => f.line).ToList();
        }

        private static int Cell(float v) => Mathf.FloorToInt(v / HashCell);

        private static bool Square(Quaternion q)
        {
            var e = q.eulerAngles;
            bool Right(float a) => Mathf.Abs(Mathf.DeltaAngle(a, Mathf.Round(a / 90f) * 90f)) < 0.5f;
            return Right(e.x) && Right(e.y) && Right(e.z);
        }

        /// <summary>The area two boxes share in a face on the same side: they fight over it. Stacked boxes, each hiding the other's face, don't.</summary>
        private static float Shared(Bounds a, Bounds b)
        {
            float best = 0f;
            for (int axis = 0; axis < 3; axis++)
            {
                int u = (axis + 1) % 3, v = (axis + 2) % 3;
                float over = Mathf.Min(a.max[u], b.max[u]) - Mathf.Max(a.min[u], b.min[u]);
                float across = Mathf.Min(a.max[v], b.max[v]) - Mathf.Max(a.min[v], b.min[v]);
                if (over <= 0f || across <= 0f) continue;
                // Undersides don't show.
                bool top = Mathf.Abs(a.max[axis] - b.max[axis]) < SamePlane, bottom = axis != 1 && Mathf.Abs(a.min[axis] - b.min[axis]) < SamePlane;
                if (top || bottom) best = Mathf.Max(best, over * across);
            }
            return best;
        }
    }
}
