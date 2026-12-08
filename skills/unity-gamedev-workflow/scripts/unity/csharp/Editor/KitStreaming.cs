// Purpose: Optional: opens the additive scenes a project streams in play beside the open scene in the editor (near a point) and closes them unsaved.
using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace KitTools
{
    /// <summary>
    /// Only for a project that streams additive scenes at run time: in the editor the open scene then doesn't hold what those
    /// scenes hold. To look at one, or to take a picture of a place it makes, open it additively beside the open scene (which stays
    /// the active scene) and close it again without saving. The Unity service's shots do this round the camera
    /// (<see cref="KitCapture.Capture"/> calls <see cref="OpenNear"/> before and <see cref="CloseOpened"/> after). With no
    /// <see cref="Scenes"/> hook set, every method here does nothing. Menu: Tools > Kit > Streaming.
    /// </summary>
    public static class KitStreaming
    {
        /// <summary>How far from the Scene view's camera (m) the menu item opens scenes.</summary>
        public const float ViewReach = 250f;

        // PROJECT HOOK: the list of the project's streamed scenes (Scenes).
        /// <summary>
        /// PROJECT HOOK: how a project lists its streamed scenes: each one's asset path (Assets/.../x.unity) and a world position
        /// on the ground it covers (distance is measured on the ground plane, x and z). Set it from an [InitializeOnLoadMethod],
        /// e.g. from the table your streamer reads at run time. Null or empty: nothing is streamed.
        /// </summary>
        public static Func<IEnumerable<(string scenePath, Vector3 position)>> Scenes;

        // The scenes this tool opened, so closing leaves alone what a person opened by hand.
        private static readonly List<string> Opened = new List<string>();

        /// <summary>The paths in <paramref name="scenes"/> whose position lies within <paramref name="reach"/> m (ground plane) of <paramref name="p"/>. A pure function.</summary>
        public static List<string> Near(IEnumerable<(string scenePath, Vector3 position)> scenes, Vector3 p, float reach)
        {
            var near = new List<string>();
            if (scenes == null) return near;
            foreach (var (path, position) in scenes)
                if (!string.IsNullOrEmpty(path) && new Vector2(position.x - p.x, position.z - p.z).magnitude <= reach) near.Add(path);
            return near;
        }

        /// <summary>Opens every listed scene within <paramref name="reach"/> m of <paramref name="p"/> additively. Returns how many it opened.</summary>
        public static int OpenNear(Vector3 p, float reach)
        {
            if (Application.isPlaying || Scenes == null) return 0;
            int n = 0;
            foreach (string path in Near(Scenes(), p, reach))
            {
                if (!File.Exists(path) || SceneManager.GetSceneByPath(path).isLoaded) continue;
                EditorSceneManager.OpenScene(path, OpenSceneMode.Additive);
                Opened.Add(path);
                n++;
            }
            if (n > 0) Debug.Log($"KitStreaming: {n} scene(s) opened beside {SceneManager.GetActiveScene().name}.");
            return n;
        }

        /// <summary>Closes what <see cref="OpenNear"/> opened, unsaved; a scene with unsaved changes is left open and a warning logged.</summary>
        [MenuItem("Tools/Kit/Streaming/Close Opened Scenes")]
        public static void CloseOpened()
        {
            foreach (string path in Opened.ToArray())
            {
                var scene = SceneManager.GetSceneByPath(path);
                if (!scene.isLoaded) continue;
                if (scene.isDirty)
                {
                    Debug.LogWarning($"KitStreaming: {path} has unsaved changes: left open.");
                    continue;
                }
                EditorSceneManager.CloseScene(scene, true);
            }
            Opened.Clear();
        }

        [MenuItem("Tools/Kit/Streaming/Open Scenes Near The View")]
        public static void OpenNearTheView()
        {
            var view = SceneView.lastActiveSceneView;
            if (view == null)
            {
                Debug.LogWarning("KitStreaming: no Scene view open.");
                return;
            }
            OpenNear(view.camera.transform.position, ViewReach);
        }

        [MenuItem("Tools/Kit/Streaming/Open All Scenes")]
        public static void OpenAll() => OpenNear(Vector3.zero, float.MaxValue);
    }
}
