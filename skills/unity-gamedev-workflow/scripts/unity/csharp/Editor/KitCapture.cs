// Purpose: Renders views of the open scene to PNGs from a temporary camera in edit mode (no Play mode): named views or a free camera.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Object = UnityEngine.Object;

namespace KitTools
{
    /// <summary>
    /// A picture of the open scene without entering Play mode, for look-dev review and the Unity service's shots
    /// (tools/unity/request.py shot). A temporary camera (<see cref="HideFlags.DontSave"/>) renders into a RenderTexture; it and
    /// the texture are destroyed in a finally, so no camera is left behind (OneCameraTests checks that). Nothing is saved.
    /// Menu: Tools > Kit > Capture Views (every view in <see cref="Views"/> to Screenshots/ next to Assets). Batch:
    /// -executeMethod KitTools.KitCapture.CaptureBatch -captureDir DIR [-captureOnly a,b] [-captureScene Assets/x.unity]
    /// [-captureSize 1600x900] [-captureRenders 32] [-captureTime noon|golden|night].
    /// A free camera is "x,y,z,yaw,pitch": world position (metres), yaw 0 looks along +z (90 along +x), pitch positive looks down.
    /// </summary>
    public static class KitCapture
    {
        /// <summary>Camera lens and clip planes of every shot.</summary>
        public const float FieldOfView = 55f, NearClip = 0.1f, FarClip = 20000f;

        /// <summary>Renders per picture when the caller doesn't say; temporal effects (TAA, auto exposure, fog) converge over them.</summary>
        public const int DefaultRenders = 32;

        /// <summary>A free camera under the ground is lifted to the ground plus this many metres.</summary>
        public const float DefaultEyeHeight = 1.7f;

        // The ground search for a free camera: from this far above it, this far down, ignoring hits above it by more than the margin.
        private const float RayStartAbove = 300f, RayLength = 600f, RayMargin = 3f;
        // A camera less than this far above the ground counts as under it (so a camera in the grass is lifted too).
        private const float GroundTolerance = 0.3f;

        // PROJECT HOOK: the named viewpoints (Views).
        /// <summary>
        /// PROJECT HOOK: the project's named viewpoints (position and the point looked at, world space). A name given to
        /// <see cref="Capture"/> matches every view whose name contains it, one PNG each. Keep names stable: picture reviews
        /// compare each run with the last by name. Fill this table from your own places (a project's [InitializeOnLoadMethod]
        /// may also add to it).
        /// </summary>
        public static readonly Dictionary<string, (Vector3 position, Vector3 lookAt)> Views =
            new Dictionary<string, (Vector3 position, Vector3 lookAt)>
            {
                { "example_street", (new Vector3(0f, 1.8f, -20f), new Vector3(0f, 1.5f, 20f)) },
                { "example_overview", (new Vector3(30f, 40f, -40f), new Vector3(0f, 0f, 0f)) },
            };

        // PROJECT HOOK: the sun presets per time of day (SunAngles).
        /// <summary>
        /// PROJECT HOOK: the sun's rotation (x = pitch, y = yaw, in degrees) for each time of day a shot can ask for. Edit mode has no
        /// day/night system running, so the scene's directional light is rotated for the picture and put back after.
        /// </summary>
        public static readonly Dictionary<string, Vector2> SunAngles = new Dictionary<string, Vector2>
        {
            { "noon", new Vector2(65f, 30f) },
            { "golden", new Vector2(7f, 60f) },
            { "night", new Vector2(-40f, 60f) },
        };

        // PROJECT HOOK: exposure snap for a still (HoldExposure), pipeline specific.
        /// <summary>
        /// PROJECT HOOK: snap the render pipeline's automatic exposure (or any other slow-adapting effect) for a still. Return an
        /// IDisposable whose Dispose puts it back, or leave this null (nothing is snapped). A pipeline-specific project sets it,
        /// e.g. from an [InitializeOnLoadMethod], where it can use the pipeline's own types.
        /// </summary>
        public static Func<IDisposable> HoldExposure;

        // PROJECT HOOK: render-pipeline set-up of the temporary camera (ConfigureCamera).
        /// <summary>
        /// PROJECT HOOK: set up the temporary camera for your render pipeline, called once after it is made (HDRP: add its
        /// additional camera data and choose antialiasing; URP: the same with its data component). Leave null for the built-in
        /// pipeline.
        /// </summary>
        public static Action<Camera> ConfigureCamera;

        /// <summary>Parses "x,y,z,yaw,pitch" (invariant culture, spaces allowed); false when it isn't one.</summary>
        public static bool TryParseFree(string view, out Vector3 position, out float yaw, out float pitch)
        {
            position = Vector3.zero;
            yaw = pitch = 0f;
            if (string.IsNullOrEmpty(view)) return false;
            string[] parts = view.Split(',');
            if (parts.Length != 5) return false;
            var n = new float[5];
            for (int i = 0; i < 5; i++)
                if (!float.TryParse(parts[i].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out n[i])) return false;
            position = new Vector3(n[0], n[1], n[2]);
            yaw = n[3];
            pitch = n[4];
            return true;
        }

        /// <summary>The rotation that looks along +z at yaw 0 and +x at yaw 90, pitched down for positive pitch.</summary>
        public static Quaternion Facing(float yaw, float pitch) => Quaternion.Euler(pitch, yaw, 0f);

        /// <summary>
        /// The highest ground under (x, z) of <paramref name="at"/>: the active terrains' height and any collider hit by a ray from
        /// above, or negative infinity where there is none.
        /// </summary>
        public static float GroundBelow(Vector3 at)
        {
            float ground = float.NegativeInfinity;
            foreach (var t in Terrain.activeTerrains)
            {
                if (t == null || t.terrainData == null) continue;
                var tp = t.GetPosition();
                var ts = t.terrainData.size;
                if (at.x >= tp.x && at.x <= tp.x + ts.x && at.z >= tp.z && at.z <= tp.z + ts.z)
                    ground = Mathf.Max(ground, t.SampleHeight(at) + tp.y);
            }
            Physics.SyncTransforms();
            var start = new Vector3(at.x, at.y + RayStartAbove, at.z);
            foreach (var hit in Physics.RaycastAll(start, Vector3.down, RayLength, ~0, QueryTriggerInteraction.Ignore))
                if (hit.point.y <= at.y + RayMargin) ground = Mathf.Max(ground, hit.point.y);
            return ground;
        }

        /// <summary>
        /// Renders the picture(s) of <paramref name="view"/> into <paramref name="outDir"/> and returns a one-line note for the log.
        /// <paramref name="view"/>: a free camera "x,y,z,yaw,pitch" (written as shot.png, and lifted to the ground plus
        /// <paramref name="eyeHeight"/> if it is under it), or part of a name in <see cref="Views"/> (comma-separated parts allowed;
        /// empty = every view), written as &lt;name&gt;.png. <paramref name="time"/>: a key of <see cref="SunAngles"/>, or "pitch,yaw",
        /// or empty for the scene's own sun. <paramref name="reach"/> &gt; 0: scenes <see cref="KitStreaming"/> lists within that many
        /// metres of each camera are opened beside the open scene for the picture and closed after.
        /// </summary>
        public static string Capture(string outDir, int width, int height, int renders, string view = "", string time = "",
            float reach = 0f, float eyeHeight = DefaultEyeHeight)
        {
            var notes = new System.Text.StringBuilder();
            var shots = new List<(string file, Vector3 position, Quaternion rotation, bool free)>();
            if (TryParseFree(view, out var free, out float yaw, out float pitch))
                shots.Add(("shot", free, Facing(yaw, pitch), true));
            else
            {
                string[] parts = (view ?? "").Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);
                var names = new List<string>(Views.Keys);
                names.Sort(StringComparer.Ordinal);
                foreach (string name in names)
                {
                    if (parts.Length > 0 && !Array.Exists(parts, p => name.Contains(p.Trim()))) continue;
                    var (position, lookAt) = Views[name];
                    var look = lookAt - position;
                    shots.Add((name, position, look.sqrMagnitude > 0f ? Quaternion.LookRotation(look) : Quaternion.identity, false));
                }
            }
            if (shots.Count == 0) return $"no picture: no view matches '{view}' (a name in KitCapture.Views, or x,y,z,yaw,pitch)";
            Directory.CreateDirectory(outDir);
            renders = Mathf.Max(1, renders);

            var sun = FindSun();
            var sunWas = sun != null ? sun.transform.rotation : Quaternion.identity;
            IDisposable exposure = null;
            GameObject go = null;
            RenderTexture rt = null;
            Texture2D tex = null;
            Camera cam = null;
            int written = 0;
            bool opened = false;
            try
            {
                if (!string.IsNullOrEmpty(time))
                {
                    if (sun == null) notes.Append("; no directional light, the sun was not rotated");
                    else if (TryParseSun(time, out var angles)) sun.transform.rotation = Quaternion.Euler(angles.x, angles.y, 0f);
                    else notes.Append($"; unknown time '{time}', the scene's sun kept");
                }
                if (HoldExposure != null) exposure = HoldExposure();
                go = new GameObject("KitCaptureCamera") { hideFlags = HideFlags.DontSave };
                cam = go.AddComponent<Camera>();
                cam.fieldOfView = FieldOfView;
                cam.nearClipPlane = NearClip;
                cam.farClipPlane = FarClip;
                ConfigureCamera?.Invoke(cam);
                rt = new RenderTexture(width, height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
                cam.targetTexture = rt;
                tex = new Texture2D(width, height, TextureFormat.RGBA32, false);
                foreach (var shot in shots)
                {
                    var position = shot.position;
                    if (reach > 0f && KitStreaming.OpenNear(position, reach) > 0) opened = true;
                    try
                    {
                        if (shot.free)
                        {
                            float ground = GroundBelow(position);
                            if (ground > position.y - GroundTolerance)
                            {
                                notes.Append($"; lifted {(ground + eyeHeight - position.y).ToString("F1", CultureInfo.InvariantCulture)} m off the ground");
                                position.y = ground + eyeHeight;
                            }
                        }
                        go.transform.SetPositionAndRotation(position, shot.rotation);
                        var clock = System.Diagnostics.Stopwatch.StartNew();
                        for (int i = 0; i < renders; i++) cam.Render();
                        RenderTexture.active = rt;
                        tex.ReadPixels(new Rect(0, 0, width, height), 0, 0);
                        tex.Apply();
                        File.WriteAllBytes(Path.Combine(outDir, shot.file + ".png"), tex.EncodeToPNG());
                        written++;
                        Debug.Log($"KitCapture: {shot.file} ~{clock.Elapsed.TotalMilliseconds / renders:F1} ms/render");
                    }
                    finally
                    {
                        if (reach > 0f) KitStreaming.CloseOpened();
                    }
                }
            }
            finally
            {
                RenderTexture.active = null;
                if (cam != null) cam.targetTexture = null;
                if (go != null) Object.DestroyImmediate(go);
                if (rt != null) Object.DestroyImmediate(rt);
                if (tex != null) Object.DestroyImmediate(tex);
                if (exposure != null) exposure.Dispose();
                if (sun != null) sun.transform.rotation = sunWas;
                if (opened) EditorUtility.UnloadUnusedAssetsImmediate();
            }
            Debug.Log($"KitCapture: wrote {written} picture(s) to {outDir}");
            return $"wrote {written} picture(s) to {outDir}{notes}";
        }

        /// <summary>The scene's sun: RenderSettings.sun, else the first directional light.</summary>
        public static Light FindSun()
        {
            if (RenderSettings.sun != null) return RenderSettings.sun;
            foreach (var l in Object.FindObjectsByType<Light>(FindObjectsSortMode.None))
                if (l.type == LightType.Directional) return l;
            return null;
        }

        private static bool TryParseSun(string time, out Vector2 angles)
        {
            if (SunAngles.TryGetValue(time.Trim(), out angles)) return true;
            string[] p = time.Split(',');
            angles = Vector2.zero;
            return p.Length == 2
                && float.TryParse(p[0].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out angles.x)
                && float.TryParse(p[1].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out angles.y);
        }

        [MenuItem("Tools/Kit/Capture Views")]
        public static void CaptureMenu()
        {
            string dir = Path.GetFullPath(Path.Combine(Application.dataPath, "../Screenshots"));
            Debug.Log("KitCapture: " + Capture(dir, 1600, 900, DefaultRenders));
        }

        public static void CaptureBatch()
        {
            string dir = Arg("-captureDir", "Screenshots"), only = Arg("-captureOnly", ""), scene = Arg("-captureScene", "");
            string time = Arg("-captureTime", ""), size = Arg("-captureSize", "1600x900");
            int renders = int.TryParse(Arg("-captureRenders", ""), out int r) ? r : DefaultRenders;
            string[] wh = size.ToLowerInvariant().Split('x');
            int w = wh.Length == 2 && int.TryParse(wh[0], out int pw) ? pw : 1600;
            int h = wh.Length == 2 && int.TryParse(wh[1], out int ph) ? ph : 900;
            if (scene.Length > 0) EditorSceneManager.OpenScene(scene, OpenSceneMode.Single);
            Debug.Log("KitCapture: " + Capture(dir, w, h, renders, only, time));
        }

        private static string Arg(string name, string fallback)
        {
            var args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (args[i] == name) return args[i + 1];
            return fallback;
        }
    }
}
