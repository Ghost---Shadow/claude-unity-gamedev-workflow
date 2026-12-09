// Purpose: Prefabs side by side in a new empty scene against a metre ruler, shot side-on (orthographic), with each one's height logged.
// Use: the Unity service's `request.py lineup <prefab paths>` calls Shoot(); or batch (editor closed):
//   -executeMethod KitTools.KitLineup.Batch -lineup "Assets/a.prefab,Assets/b.prefab" -lineupOut file.png [-lineupExtents extents.jsonl]
// -lineupExtents: the lines blender/mesh_extent.py --all prints ("file" and "rest" lowest/highest point), so a model stands on its real feet.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

namespace KitTools
{
    /// <summary>
    /// "Are these two prefabs the same size?" answered with a picture, not the code's numbers. Puts the prefabs in a row in a new
    /// scene, a metre ruler behind them (a thin bar every 10 cm, a thicker one every metre), and renders an orthographic side view, so
    /// sizes compare fairly. Each prefab's height goes to the log as "KitLineup: name height h m".
    /// <para>
    /// NOTE: this calls <c>EditorSceneManager.NewScene</c> (single mode), which REPLACES the open scene with a throwaway one that
    /// is never saved. Never run it over unsaved work; the Unity service checks the open scene is clean first and reopens the main
    /// scene for its next shot.
    /// </para>
    /// <para>
    /// Where each model's feet and top are is measured from what is drawn (<see cref="SeenExtent"/>: the model alone, side-on, against a
    /// key colour; rays on a baked mesh left models a few centimetres up or sunk, as the baked mesh isn't quite the drawn one), and
    /// when <c>-lineupExtents</c> gives Blender's own numbers for a model, those stand it and the picture checks them.
    /// </para>
    /// Batch: -executeMethod KitTools.KitLineup.Batch -lineup "Assets/a.prefab,Assets/b.prefab" -lineupOut file.png [-lineupExtents extents.jsonl].
    /// </summary>
    public static class KitLineup
    {
        /// <summary>Yaw each prefab is turned to (a model facing +z shows its side to a camera looking along +z); change for models facing another way.</summary>
        public const float SideYaw = 90f;

        private const int DefaultRenders = 24;
        private const float Gap = 0.4f, FloorThickness = 0.3f, MinTallest = 0.5f;

        // PROJECT HOOK: names left out of a prefab's height (IgnoredNameParts).
        /// <summary>PROJECT HOOK: renderers whose name (or parent's name) holds one of these are left out of a prefab's height (markers, cues, shadow blobs).</summary>
        public static string[] IgnoredNameParts = { "Marker", "Cue", "Shadow" };

        // PROJECT HOOK: the floor and ruler material (MakeMaterial).
        /// <summary>
        /// PROJECT HOOK: make a simple coloured material for the floor and the ruler. The default copies the current render
        /// pipeline's default material (any pipeline) or uses Standard (built-in); a project can swap its own shader in.
        /// </summary>
        public static Func<Color, Material> MakeMaterial = DefaultMaterial;

        private const int ProbeLayer = 31;
        private const int ProbeSize = 1024;
        private static readonly Color Key = new Color(1f, 0f, 1f);

        /// <summary>Blender's own lowest and highest point of a model's rest pose by .blend name (blender/mesh_extent.py), from -lineupExtents.</summary>
        private static readonly Dictionary<string, Vector2> Extents = new Dictionary<string, Vector2>();

        public static void Batch()
        {
            string list = "", output = "lineup.png", extentsFile = "";
            var args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == "-lineup") list = args[i + 1];
                if (args[i] == "-lineupOut") output = args[i + 1];
                if (args[i] == "-lineupExtents") extentsFile = args[i + 1];
            }
            Extents.Clear();
            if (extentsFile.Length > 0 && File.Exists(extentsFile))
                foreach (string line in File.ReadAllLines(extentsFile))
                {
                    // {"file": "Dog.blend", "rest": [lo, hi], ...}: the rest pose's numbers.
                    var m = System.Text.RegularExpressions.Regex.Match(line, @"""file"": ""([^""]+)\.blend"".*?""rest"": \[([-0-9.e]+), ([-0-9.e]+)\]");
                    if (m.Success)
                        Extents[m.Groups[1].Value] = new Vector2(float.Parse(m.Groups[2].Value, CultureInfo.InvariantCulture),
                            float.Parse(m.Groups[3].Value, CultureInfo.InvariantCulture));
                }
            Shoot(list.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries), output);
        }

        /// <summary>"name 1.20 m; name 0.85 m; " for the log or the service's result (invariant culture).</summary>
        public static string Describe(Dictionary<string, float> heights)
        {
            var text = new StringBuilder();
            foreach (var kv in heights) text.Append(kv.Key).Append(' ').Append(kv.Value.ToString("F2", CultureInfo.InvariantCulture)).Append(" m; ");
            return text.ToString();
        }

        /// <summary>The prefabs at <paramref name="paths"/> (Assets/...) in a row, shot to <paramref name="output"/>; returns each one's height in metres by name.</summary>
        public static Dictionary<string, float> Shoot(IList<string> paths, string output, int width = 1920, int height = 1080, int renders = DefaultRenders)
        {
            EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
            var heights = new Dictionary<string, float>();
            float x = 0f, tallest = MinTallest;
            foreach (string path in paths)
            {
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path.Trim());
                if (prefab == null) { Debug.LogWarning($"KitLineup: no prefab at {path}"); continue; }
                var go = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
                go.transform.SetPositionAndRotation(Vector3.zero, Quaternion.Euler(0f, SideYaw, 0f));
                var b = BoundsOf(go);
                // Left edge at x, feet near the floor (y = 0), centred in depth; then stood on it by what is drawn.
                go.transform.position += new Vector3(x - b.min.x, -b.min.y, -b.center.z);
                var (bottom, top) = SeenExtent(go);
                // Blender's own numbers, when given (blender/mesh_extent.py): the model's lowest and highest point in its .blend, at its
                // model root's scale. They stand it; the picture checks.
                var model = ModelRoot(go);
                if (model != null && Extents.TryGetValue(model.name, out var ext))
                {
                    float blendBottom = model.TransformPoint(new Vector3(0f, ext.x, 0f)).y, blendTop = model.TransformPoint(new Vector3(0f, ext.y, 0f)).y;
                    Debug.Log($"KitLineup:   blender {prefab.name}: {model.name} {blendBottom.ToString("F3", CultureInfo.InvariantCulture)}..{blendTop.ToString("F3", CultureInfo.InvariantCulture)} m " +
                              $"(drawn {bottom.ToString("F3", CultureInfo.InvariantCulture)}..{top.ToString("F3", CultureInfo.InvariantCulture)}; feet differ by {((bottom - blendBottom) * 100f).ToString("F1", CultureInfo.InvariantCulture)} cm)");
                    bottom = blendBottom; top = blendTop;
                }
                go.transform.position += Vector3.up * -bottom;
                float modelHeight = top - bottom;
                x += b.size.x + Gap;
                heights[prefab.name] = modelHeight;
                tallest = Mathf.Max(tallest, modelHeight);
                Debug.Log($"KitLineup: {prefab.name} height {modelHeight.ToString("F2", CultureInfo.InvariantCulture)} m, length {b.size.x.ToString("F2", CultureInfo.InvariantCulture)} m");
            }
            float span = Mathf.Max(x - Gap, 1f);
            Ruler(Mathf.Ceil(tallest), span);

            // The floor: a slab whose top is y = 0, so it shows as a band under the row from the level camera.
            var floor = GameObject.CreatePrimitive(PrimitiveType.Cube);
            floor.transform.position = new Vector3(span * 0.5f, -FloorThickness * 0.5f, 0f);
            floor.transform.localScale = new Vector3(span + 2f, FloorThickness, 3f);
            floor.GetComponent<Renderer>().sharedMaterial = MakeMaterial(new Color(0.45f, 0.42f, 0.38f));

            var camGO = new GameObject("KitLineupCamera");
            var cam = camGO.AddComponent<Camera>();
            cam.orthographic = true;
            float spanY = tallest * 1.25f;
            cam.orthographicSize = Mathf.Max(spanY * 0.5f, span * 0.5f * height / width) + 0.1f;
            // Level with the middle of the picture, so the ruler behind reads true.
            camGO.transform.SetPositionAndRotation(new Vector3(span * 0.5f, cam.orthographicSize - 0.25f, -10f), Quaternion.identity);
            cam.nearClipPlane = 0.1f;
            cam.farClipPlane = 50f;
            KitCapture.ConfigureCamera?.Invoke(cam);
            var rt = new RenderTexture(width, height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
            cam.targetTexture = rt;
            var tex = new Texture2D(width, height, TextureFormat.RGBA32, false);
            try
            {
                for (int i = 0; i < Mathf.Max(1, renders); i++) cam.Render();
                RenderTexture.active = rt;
                tex.ReadPixels(new Rect(0, 0, width, height), 0, 0);
                tex.Apply();
                Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(output)));
                File.WriteAllBytes(output, tex.EncodeToPNG());
                Debug.Log($"KitLineup: wrote {output}");
            }
            finally
            {
                RenderTexture.active = null;
                cam.targetTexture = null;
                Object.DestroyImmediate(camGO);
                Object.DestroyImmediate(rt);
                Object.DestroyImmediate(tex);
            }
            return heights;
        }

        /// <summary>The model's bounds from its posed vertices: skinned meshes if it has any (the body), else its mesh renderers minus the ignored names.</summary>
        private static Bounds BoundsOf(GameObject go)
        {
            var renderers = new List<Renderer>(go.GetComponentsInChildren<SkinnedMeshRenderer>());
            if (renderers.Count == 0)
                foreach (var r in go.GetComponentsInChildren<MeshRenderer>())
                    if (!Ignored(r.name) && !Ignored(r.transform.parent != null ? r.transform.parent.name : "")) renderers.Add(r);
            Bounds? total = null;
            foreach (var r in renderers)
            {
                if (!r.enabled) continue;
                var rb = Tight(r);
                if (total == null) total = rb; else { var t = total.Value; t.Encapsulate(rb); total = t; }
                Debug.Log($"KitLineup:   {go.name}/{r.name} {rb.min.y.ToString("F2", CultureInfo.InvariantCulture)}..{rb.max.y.ToString("F2", CultureInfo.InvariantCulture)} m");
            }
            return total ?? new Bounds(go.transform.position, Vector3.one * 0.1f);
        }

        /// <summary>A renderer's bounds from its posed vertices: a skinned mesh's own bounds are loose (set for culling, not size).</summary>
        private static Bounds Tight(Renderer r)
        {
            Mesh mesh;
            bool baked = false;
            if (r is SkinnedMeshRenderer skinned) { mesh = new Mesh(); skinned.BakeMesh(mesh, true); baked = true; }
            else { var filter = r.GetComponent<MeshFilter>(); mesh = filter != null ? filter.sharedMesh : null; }
            if (mesh == null || mesh.vertexCount == 0) return r.bounds;
            var m = baked ? Matrix4x4.TRS(r.transform.position, r.transform.rotation, Vector3.one) : r.transform.localToWorldMatrix;
            var verts = mesh.vertices;
            var b = new Bounds(m.MultiplyPoint3x4(verts[0]), Vector3.zero);
            foreach (var v in verts) b.Encapsulate(m.MultiplyPoint3x4(v));
            if (baked) Object.DestroyImmediate(mesh);
            return b;
        }

        /// <summary>
        /// The prefab's model root: the highest child named as a .blend we have numbers for (a prefab holds its model as "Dog",
        /// with the mesh "Dog" inside it). Null when -lineupExtents gave none.
        /// </summary>
        private static Transform ModelRoot(GameObject go)
        {
            Transform best = null;
            int bestDepth = int.MaxValue;
            foreach (var tr in go.GetComponentsInChildren<Transform>(true))
            {
                if (!Extents.ContainsKey(tr.name)) continue;
                int depth = 0;
                for (var p = tr; p != null && p != go.transform; p = p.parent) depth++;
                if (depth < bestDepth) { best = tr; bestDepth = depth; }
            }
            return best;
        }

        /// <summary>
        /// The model's lowest and highest points as drawn: it alone (its renderers on a layer of their own) is rendered side-on by an
        /// orthographic camera against a key colour, and the lowest and highest rows with any of it in are its feet and its top, to a
        /// couple of millimetres. Markers and cues (<see cref="IgnoredNameParts"/>) are hidden for the picture.
        /// </summary>
        private static (float bottom, float top) SeenExtent(GameObject go)
        {
            var layers = new Dictionary<GameObject, int>();
            var area = new Bounds(go.transform.position, Vector3.zero);
            bool any = false;
            // A rigged model: its skinned meshes and what hangs off its bones (a carried bag), nothing else on the prefab (a lamp's glow, a
            // ground ring). Unrigged: every renderer but the ignored names.
            var skinned = go.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach (var r in go.GetComponentsInChildren<Renderer>())
            {
                layers[r.gameObject] = r.gameObject.layer;
                if (!r.enabled || r is ParticleSystemRenderer || Ignored(r.name) || Ignored(r.transform.parent != null ? r.transform.parent.name : "")) continue;
                if (skinned.Length > 0 && !(r is SkinnedMeshRenderer) && !OnABone(r.transform, skinned)) continue;
                r.gameObject.layer = ProbeLayer;
                if (!any) { area = r.bounds; any = true; } else area.Encapsulate(r.bounds);
            }
            float half = Mathf.Max(area.extents.x, area.extents.y) + 0.1f;
            var camGO = new GameObject("KitLineupProbeCamera");
            var cam = camGO.AddComponent<Camera>();
            cam.orthographic = true;
            cam.orthographicSize = half;
            cam.cullingMask = 1 << ProbeLayer;
            cam.nearClipPlane = 0.1f;
            cam.farClipPlane = 50f;
            camGO.transform.SetPositionAndRotation(new Vector3(area.center.x, area.center.y, area.center.z - 10f), Quaternion.identity);
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = Key;
            cam.allowMSAA = false;
            var rt = new RenderTexture(ProbeSize, ProbeSize, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
            cam.targetTexture = rt;
            var tex = new Texture2D(ProbeSize, ProbeSize, TextureFormat.RGBA32, false);
            int low = -1, high = -1;
            try
            {
                for (int i = 0; i < 8; i++) cam.Render();
                RenderTexture.active = rt;
                tex.ReadPixels(new Rect(0, 0, ProbeSize, ProbeSize), 0, 0);
                tex.Apply();
                var px = tex.GetPixels32();
                // The background as it came out (exposure can darken the key colour): the corner's colour, matched loosely.
                var bg = px[0];
                for (int row = 0; row < ProbeSize; row++)
                    for (int col = 0; col < ProbeSize; col++)
                    {
                        var c = px[row * ProbeSize + col];
                        if (Mathf.Abs(c.r - bg.r) + Mathf.Abs(c.g - bg.g) + Mathf.Abs(c.b - bg.b) < 40) continue;
                        if (low < 0) low = row;
                        high = row;
                        break;
                    }
            }
            finally
            {
                RenderTexture.active = null;
                cam.targetTexture = null;
                Object.DestroyImmediate(camGO);
                Object.DestroyImmediate(rt);
                Object.DestroyImmediate(tex);
                foreach (var pair in layers) pair.Key.layer = pair.Value;
            }
            if (low < 0) return (area.min.y, area.max.y);
            float metresPerRow = 2f * half / ProbeSize, baseY = area.center.y - half;
            float bottom = baseY + low * metresPerRow, top = baseY + (high + 1) * metresPerRow;
            Debug.Log($"KitLineup:   seen {go.name} {bottom.ToString("F3", CultureInfo.InvariantCulture)}..{top.ToString("F3", CultureInfo.InvariantCulture)} m (rows {low}..{high})");
            return (bottom, top);
        }

        private static bool OnABone(Transform t, SkinnedMeshRenderer[] skinned)
        {
            foreach (var s in skinned)
                if (s.rootBone != null && t.IsChildOf(s.rootBone)) return true;
            return false;
        }

        private static bool Ignored(string name)
        {
            foreach (string part in IgnoredNameParts)
                if (name.IndexOf(part, StringComparison.OrdinalIgnoreCase) >= 0) return true;
            return false;
        }

        /// <summary>A board behind the row, <paramref name="length"/> m long and <paramref name="metres"/> m high: a thin bar every 10 cm, a thicker one every metre.</summary>
        private static void Ruler(float metres, float length)
        {
            var light = MakeMaterial(new Color(0.92f, 0.92f, 0.88f));
            var dark = MakeMaterial(new Color(0.15f, 0.15f, 0.15f));
            var board = GameObject.CreatePrimitive(PrimitiveType.Quad);
            board.transform.position = new Vector3(length * 0.5f, metres * 0.5f, 1.5f);
            board.transform.localScale = new Vector3(length + 2f, metres + 0.6f, 1f);
            board.GetComponent<Renderer>().sharedMaterial = light;
            for (int i = 0; i <= metres * 10; i++)
            {
                var bar = GameObject.CreatePrimitive(PrimitiveType.Quad);
                bar.transform.position = new Vector3(length * 0.5f, i * 0.1f, 1.4f);
                bar.transform.localScale = new Vector3(length + 2f, i % 10 == 0 ? 0.02f : 0.004f, 1f);
                bar.GetComponent<Renderer>().sharedMaterial = dark;
            }
        }

        private static Material DefaultMaterial(Color color)
        {
            var pipeline = GraphicsSettings.currentRenderPipeline;
            var material = pipeline != null && pipeline.defaultMaterial != null
                ? new Material(pipeline.defaultMaterial)
                : new Material(Shader.Find("Standard"));
            material.color = color;
            return material;
        }
    }
}
