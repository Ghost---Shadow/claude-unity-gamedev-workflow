// Purpose: One camera per scene, none in a prefab or imported from a model, and the shot service's temporary camera is gone after a capture.
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.Rendering;

namespace KitTools.Tests
{
    /// <summary>
    /// A past mistake worth guarding: every generated model came out of the modelling tool with the camera its preview was
    /// rendered with, so the scene held thousands of cameras, one in each placed model, and in play each culled the terrain on the
    /// first frame. These read the files' text (a camera is a <c>--- !u!20</c> block in a scene or prefab, and a model brings its
    /// cameras in only with <c>importCameras: 1</c> in its .meta), so nothing is loaded. Screens that draw a picture of their own
    /// make their camera at run time, into a texture; so does <see cref="KitCapture"/>, and the last test checks it cleans up.
    /// Run with the project folder as the working directory (the Unity test runner's default).
    /// </summary>
    [Timeout(60000)]
    [Category("AssetAudit")]
    public class OneCameraTests
    {
        // PROJECT HOOK: how many cameras a scene may hold (MaxCamerasPerScene).
        /// <summary>The most cameras a scene may hold (the player's). PROJECT HOOK: raise it, or list the scenes that hold none, if yours differ.</summary>
        private const int MaxCamerasPerScene = 1;

        private static readonly Regex CameraBlock = new Regex(@"^--- !u!20 ", RegexOptions.Multiline);

        private static int Cameras(string path) => CameraBlock.Matches(File.ReadAllText(path)).Count;

        [Test]
        public void EveryScene_HoldsAtMostOneCamera()
        {
            var wrong = Directory.GetFiles("Assets", "*.unity", SearchOption.AllDirectories)
                .Select(p => (path: p.Replace('\\', '/'), count: Cameras(p)))
                .Where(s => s.count > MaxCamerasPerScene)
                .Select(s => $"{s.path}: {s.count} cameras").ToList();
            Assert.IsEmpty(wrong, "A scene has one camera, the player's:\n" + string.Join("\n", wrong));
        }

        [Test]
        public void NoPrefab_CarriesACamera()
        {
            var wrong = Directory.GetFiles("Assets", "*.prefab", SearchOption.AllDirectories)
                .Where(p => Cameras(p) > 0).Select(p => p.Replace('\\', '/')).ToList();
            Assert.IsEmpty(wrong, "Every placed copy of these would be a camera of its own:\n" + string.Join("\n", wrong));
        }

        [Test]
        [Timeout(240000)] // every .meta under Assets: a big project's metas can take it past 60 s
        public void NoModel_ImportsACameraOrALight()
        {
            var wrong = Directory.GetFiles("Assets", "*.meta", SearchOption.AllDirectories)
                .Select(p => (path: p.Replace('\\', '/'), text: File.ReadAllText(p)))
                .Where(m => m.text.Contains("ModelImporter:") && (m.text.Contains("importCameras: 1") || m.text.Contains("importLights: 1")))
                .Select(m => m.path).ToList();
            Assert.IsEmpty(wrong, $"{wrong.Count} models import their cameras or lights (turn them off in the model importer):\n"
                                  + string.Join("\n", wrong.Take(40)));
        }

        [Test]
        public void ACapture_LeavesNoCameraBehind()
        {
            if (SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null) Assert.Ignore("No graphics device (-nographics): nothing can be rendered.");
            int before = Resources.FindObjectsOfTypeAll<Camera>().Length;
            string dir = Path.Combine(Path.GetTempPath(), "kit-onecamera-" + System.Guid.NewGuid().ToString("N"));
            try
            {
                string note = KitCapture.Capture(dir, 64, 36, 1, "0,10,0,0,90");
                Assert.IsTrue(note.StartsWith("wrote"), note);
                Assert.IsTrue(File.Exists(Path.Combine(dir, "shot.png")), "the picture is written");
            }
            finally
            {
                if (Directory.Exists(dir)) Directory.Delete(dir, true);
            }
            Assert.AreEqual(before, Resources.FindObjectsOfTypeAll<Camera>().Length, "the capture's temporary camera is destroyed");
        }
    }
}
