// Purpose: Every player build gets a third-party notices file beside its exe (the licences of libraries that ship in it ask for it).
// Needs: Unity 2022.3+. Put it in an Editor folder. Keep the notices text in <project folder>/THIRD-PARTY-NOTICES.txt (beside Assets).
// A build with no such file fails on purpose: a licence such as MIT asks for its notice "in all copies", so a build must not ship without it.
// Delete this file if the project ships no third-party code that needs a notice.
using System.IO;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace KitTools
{
    /// <summary>
    /// Every player build gets <see cref="FileName"/> beside its exe. The text lives in the project folder, outside Assets, so it's
    /// one file to keep up to date; a build script that zips the build folder takes it along with the rest.
    /// </summary>
    public sealed class ThirdPartyNotices : IPostprocessBuildWithReport
    {
        public const string FileName = "THIRD-PARTY-NOTICES.txt";

        public int callbackOrder => 0;

        /// <summary>The notices' text, in the project folder (beside Assets).</summary>
        public static string Source => Path.Combine(Path.GetDirectoryName(Application.dataPath), FileName);

        public void OnPostprocessBuild(BuildReport report)
        {
            string folder = Path.GetDirectoryName(report.summary.outputPath);
            if (string.IsNullOrEmpty(folder)) return;
            if (!File.Exists(Source)) throw new BuildFailedException($"ThirdPartyNotices: {Source} is missing; a build can't ship without it.");
            File.Copy(Source, Path.Combine(folder, FileName), true);
        }
    }
}
