// Purpose: Prefabs side by side in a new empty scene against a metre ruler, shot side-on (orthographic), with each one's height logged.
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
    /// Batch: -executeMethod KitTools.KitLineup.Batch -lineup "Assets/a.prefab,Assets/b.prefab" -lineupOut file.png.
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

        public static void Batch()
        {
            string list = "", output = "lineup.png";
            var args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == "-lineup") list = args[i + 1];
                if (args[i] == "-lineupOut") output = args[i + 1];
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
                // Left edge at x, feet on the floor (y = 0), centred in depth.
                go.transform.position += new Vector3(x - b.min.x, -b.min.y, -b.center.z);
                x += b.size.x + Gap;
                heights[prefab.name] = b.size.y;
                tallest = Mathf.Max(tallest, b.size.y);
                Debug.Log($"KitLineup: {prefab.name} height {b.size.y.ToString("F2", CultureInfo.InvariantCulture)} m, length {b.size.x.ToString("F2", CultureInfo.InvariantCulture)} m");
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
