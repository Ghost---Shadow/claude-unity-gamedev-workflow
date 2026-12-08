// Purpose: Compare-then-apply helpers for generators and importers, so a rebuild touches (and reimports) only what really changed.
using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using UnityEditor;
using Object = UnityEngine.Object;

namespace KitTools
{
    /// <summary>
    /// "Build only the delta": a rebuild changes only what changed. Setting an importer's fields to the values they already hold
    /// still marks it changed, <c>SaveAndReimport</c> then reimports the file, and thousands of needless reimports cost minutes
    /// and memory. Writing a generated asset again, the same or not, is a reimport too. So every generator compares first and
    /// applies only on a difference:
    /// <list type="bullet">
    /// <item><see cref="Apply"/>: an importer's settings, reimported only if the caller's check says they differ.</item>
    /// <item><see cref="CopyIfDifferent"/>: a freshly built ScriptableObject or material copied over the file's asset only if its serialised text differs.</item>
    /// <item><see cref="WriteIfDifferent"/>: a generated text or binary file written only if the bytes differ.</item>
    /// <item><see cref="Watch"/> and <see cref="SaveChanged"/>: assets a tool sets values on every run are remembered as loaded; those that came out unchanged are un-dirtied before the save.</item>
    /// </list>
    /// Every helper counts what it did; log <see cref="Summary"/> at the end of a build (a build that changed nothing should say 0).
    /// </summary>
    public static class KitImportChanges
    {
        /// <summary>Importers reimported through <see cref="Apply"/>, assets and files rewritten, watched assets found unchanged; since <see cref="ResetCounts"/>.</summary>
        public static int Reimported, Rewritten, FilesWritten, SavesSkipped;

        private static readonly Dictionary<Object, string> Watched = new Dictionary<Object, string>();

        public static void ResetCounts() => Reimported = Rewritten = FilesWritten = SavesSkipped = 0;

        public static string Summary() =>
            $"KitImportChanges: {Reimported} reimported, {Rewritten} assets rewritten, {FilesWritten} files written, {SavesSkipped} watched assets unchanged (not saved).";

        /// <summary>
        /// Sets and reimports only when <paramref name="differs"/> says a setting isn't yet what's wanted; otherwise nothing is
        /// touched. The check has to be the caller's, field by field: setting the same values marks the importer changed, and
        /// comparing serialised text of an importer or writing its .meta to compare it can itself set off a reimport.
        /// True if it reimported.
        /// </summary>
        public static bool Apply(AssetImporter importer, Func<bool> differs, Action set)
        {
            if (importer == null || !differs()) return false;
            set();
            importer.SaveAndReimport();
            Reimported++;
            return true;
        }

        /// <summary>
        /// <paramref name="fresh"/>'s contents copied into <paramref name="existing"/> and marked dirty, only when they differ.
        /// For an asset whose fields serialise in full (a ScriptableObject, a material); <paramref name="fresh"/> isn't destroyed.
        /// </summary>
        public static bool CopyIfDifferent(Object fresh, Object existing)
        {
            fresh.name = existing.name;
            if (EditorJsonUtility.ToJson(fresh) == EditorJsonUtility.ToJson(existing)) return false;
            EditorUtility.CopySerialized(fresh, existing);
            EditorUtility.SetDirty(existing);
            Rewritten++;
            return true;
        }

        /// <summary>Writes <paramref name="bytes"/> to <paramref name="path"/> only if the file is missing or holds other bytes. True if it wrote.</summary>
        public static bool WriteIfDifferent(string path, byte[] bytes)
        {
            if (File.Exists(path) && Sha256(File.ReadAllBytes(path)) == Sha256(bytes)) return false;
            Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path)));
            File.WriteAllBytes(path, bytes);
            FilesWritten++;
            return true;
        }

        public static bool WriteIfDifferent(string path, string text) => WriteIfDifferent(path, new UTF8Encoding(false).GetBytes(text));

        /// <summary>SHA-256 of <paramref name="bytes"/>, hex.</summary>
        public static string Sha256(byte[] bytes)
        {
            using (var sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-", "");
        }

        /// <summary>
        /// Remembers <paramref name="asset"/>'s contents as loaded, so that a save which would write it back unchanged is skipped
        /// (<see cref="SaveChanged"/>). A tool that sets a generated asset's properties on every rebuild (a material's colours and
        /// numbers) wraps the load in this: setting a value to what it already is still marks the asset to be written and reimported.
        /// A file holding several objects (a material with a render pipeline's extra data) should have all of them watched.
        /// </summary>
        public static T Watch<T>(T asset) where T : Object
        {
            if (asset != null && !Watched.ContainsKey(asset) && AssetDatabase.Contains(asset))
                Watched[asset] = EditorJsonUtility.ToJson(asset);
            return asset;
        }

        /// <summary>
        /// Clears the dirty flag of every watched asset that is as it was loaded, then saves what is left dirty
        /// (<c>AssetDatabase.SaveAssets</c>); what is saved is watched from then on as it is. Call it once, where the build saves.
        /// </summary>
        public static void SaveChanged()
        {
            var keys = new List<Object>(Watched.Keys);
            foreach (var asset in keys)
            {
                if (asset == null || EditorJsonUtility.ToJson(asset) != Watched[asset]) continue;
                EditorUtility.ClearDirty(asset);
                SavesSkipped++;
            }
            AssetDatabase.SaveAssets();
            foreach (var asset in keys)
                if (asset != null) Watched[asset] = EditorJsonUtility.ToJson(asset);
        }
    }
}
