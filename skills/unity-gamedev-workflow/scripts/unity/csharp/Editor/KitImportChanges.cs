// Purpose: Compare-then-apply helpers for generators and importers, so a rebuild touches (and reimports) only what really changed.
// Use: KitImportChanges.Apply(importer, () => importer.x != wanted, () => importer.x = wanted); AssetContents.SavePrefab(root, path) saves a generated
// prefab only when its contents changed (a record is kept in Library/Kit/prefabs.keys). Unity 2022.3+; an Editor folder. Not compiled here.
using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Linq;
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

        /// <summary>Prefabs not saved because what was built is what the file holds (<see cref="AssetContents.SavePrefab"/>).</summary>
        public static int PrefabsKept;

        /// <summary>Prefabs saved, found the same but for Unity's file ids, and their old bytes put back (<see cref="AssetContents.SavePrefab"/>).</summary>
        public static int PrefabsPutBack;

        /// <summary>Prefabs saved (the comparison said they differed) whose file came out byte for byte as it was (<see cref="AssetContents.SavePrefab"/>).</summary>
        public static int PrefabsSavedSame;

        private static readonly Dictionary<Object, string> Watched = new Dictionary<Object, string>();
        private static readonly HashSet<string> WatchedFiles = new HashSet<string>();

        public static void ResetCounts() => Reimported = Rewritten = FilesWritten = SavesSkipped = PrefabsKept = PrefabsPutBack = PrefabsSavedSame = 0;

        public static string Summary() =>
            $"KitImportChanges: {Reimported} reimported, {Rewritten} assets rewritten, {FilesWritten} files written, {SavesSkipped} watched assets unchanged (not saved), " +
            $"prefabs: {PrefabsKept} kept, {PrefabsPutBack} put back, {PrefabsSavedSame} saved the same.";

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
        /// (<see cref="SaveChanged"/>, or <see cref="KitSaveOnlyChanged"/> whenever Unity saves). A tool that sets a generated asset's
        /// properties on every rebuild (a material's colours and numbers) wraps the load in this: setting a value to what it already
        /// is still marks the asset to be written and reimported. Every other object in the asset's file is watched too: a render
        /// pipeline's material file holds the material and a hidden data object, and a file is left out only when every object in it
        /// is as loaded (with the material alone watched, the count never matched and every file was written again).
        /// </summary>
        public static T Watch<T>(T asset) where T : Object
        {
            if (asset == null || Watched.ContainsKey(asset) || !AssetDatabase.Contains(asset)) return asset;
            Watched[asset] = EditorJsonUtility.ToJson(asset);
            string path = AssetDatabase.GetAssetPath(asset);
            if (WatchedFiles.Add(path))
                foreach (var other in AssetDatabase.LoadAllAssetsAtPath(path))
                    if (other != null && !Watched.ContainsKey(other)) Watched[other] = EditorJsonUtility.ToJson(other);
            return asset;
        }

        /// <summary>The paths to save, less those whose watched assets are all as they were loaded (each of those unmarked).</summary>
        public static string[] LeaveOutUnchanged(string[] paths)
        {
            if (Watched.Count == 0) return paths;
            var byPath = new Dictionary<string, List<Object>>();
            foreach (var kv in Watched)
            {
                if (kv.Key == null) continue;
                string path = AssetDatabase.GetAssetPath(kv.Key);
                if (!byPath.TryGetValue(path, out var list)) byPath[path] = list = new List<Object>();
                list.Add(kv.Key);
            }
            var kept = new List<string>();
            foreach (string path in paths)
            {
                bool same = byPath.TryGetValue(path, out var assets);
                if (same)
                    foreach (var asset in assets)
                        if (EditorJsonUtility.ToJson(asset) != Watched[asset]) { same = false; break; }
                // Anything else in the file (a sub-asset not watched) could have changed: only a file whose every loaded object
                // is watched and unchanged is left out.
                if (same && AssetDatabase.LoadAllAssetsAtPath(path).Length != assets.Count) same = false;
                if (!same) { kept.Add(path); continue; }
                foreach (var asset in assets) EditorUtility.ClearDirty(asset);
                SavesSkipped++;
            }
            // What's saved is now as on disk: watched from here as it is.
            foreach (string path in kept)
                if (byPath.TryGetValue(path, out var assets))
                    foreach (var asset in assets) Watched[asset] = EditorJsonUtility.ToJson(asset);
            return kept.ToArray();
        }

        /// <summary>
        /// Clears the dirty flag of every watched file whose objects are all as loaded, then saves what is left dirty
        /// (<c>AssetDatabase.SaveAssets</c>); what is saved is watched from then on as it is. Call it once, where the build saves.
        /// </summary>
        public static void SaveChanged()
        {
            var paths = new HashSet<string>();
            foreach (var asset in Watched.Keys)
                if (asset != null) paths.Add(AssetDatabase.GetAssetPath(asset));
            LeaveOutUnchanged(paths.ToArray());
            AssetDatabase.SaveAssets();
        }
    }

    /// <summary>
    /// A prefab, a volume profile or any set of objects described as text that's the same for the same contents, whatever ids
    /// Unity gave them: each object's type and every serialised property (a SerializedObject walked in full), with every reference
    /// written as what it points at (another object of the set by its place in it, an asset by its GUID and local id, anything
    /// else by the order it's first met) rather than by an id. Two prefabs built the same way describe the same, though
    /// <c>SaveAsPrefabAsset</c> would give the second new file ids (a scene's overrides point into a prefab by those ids, so churning
    /// ids rebuilds the scene's sections every time).
    /// </summary>
    public static class AssetContents
    {
        /// <summary>
        /// The text of <paramref name="objects"/>. <paramref name="ownFile"/>: the asset file they're saved in, if any (a reference into
        /// it is to one of its own objects, numbered like a scene object's, not by the file's GUID).
        /// </summary>
        public static string Describe(System.Collections.Generic.IList<UnityEngine.Object> objects, string ownFile = null)
        {
            var place = new System.Collections.Generic.Dictionary<UnityEngine.Object, int>();
            for (int i = 0; i < objects.Count; i++)
                if (objects[i] != null && !place.ContainsKey(objects[i])) place[objects[i]] = i;
            var met = new System.Collections.Generic.Dictionary<UnityEngine.Object, int>();
            string Token(UnityEngine.Object target)
            {
                if (target == null) return "null";
                if (place.TryGetValue(target, out int i)) return "#" + i;
                string path = AssetDatabase.GetAssetPath(target);
                if (!string.IsNullOrEmpty(path) && path != ownFile && AssetDatabase.TryGetGUIDAndLocalFileIdentifier(target, out string guid, out long local))
                    return guid + ":" + local;
                if (!met.TryGetValue(target, out int n)) met[target] = n = met.Count;
                return "local" + n + ":" + target.GetType().Name;
            }
            var text = new System.Text.StringBuilder();
            foreach (var o in objects)
            {
                if (o == null) { text.Append("null\n"); continue; }
                text.Append("== ").Append(o.GetType().FullName).Append('\n');
                Properties(o, text, Token);
            }
            return text.ToString();
        }

        private static readonly System.Collections.Generic.HashSet<string> NotContents = new() { "m_ObjectHideFlags", "m_PrefabInstance", "m_PrefabAsset" };

        /// <summary>Every serialised property of <paramref name="o"/>, a line each: its path and its value (a reference as <paramref name="token"/> says).</summary>
        private static void Properties(UnityEngine.Object o, System.Text.StringBuilder text, System.Func<UnityEngine.Object, string> token)
        {
            var inv = System.Globalization.CultureInfo.InvariantCulture;
            using var so = new SerializedObject(o);
            var p = so.GetIterator();
            bool enter = true;
            while (p.Next(enter))
            {
                enter = true;
                // Not contents: how the editor shows it, and the prefab plumbing a saved prefab's objects carry and a built hierarchy
                // doesn't (which nested model an object came from, m_CorrespondingSourceObject, is kept).
                if (NotContents.Contains(p.propertyPath)) { enter = false; continue; }
                text.Append(p.propertyPath).Append('=');
                switch (p.propertyType)
                {
                    // Not entered: a reference's own parts are m_FileID and m_PathID, an instance id in a built hierarchy (another
                    // every build) and a file id on disk. Walked, they made every prefab "differ" and its record miss
                    // (the only lines where built and disk differed).
                    case SerializedPropertyType.ObjectReference: text.Append(token(p.objectReferenceValue)); enter = false; break;
                    case SerializedPropertyType.ExposedReference: text.Append(token(p.exposedReferenceValue)); enter = false; break;
                    case SerializedPropertyType.Integer: text.Append(p.longValue.ToString(inv)); break;
                    case SerializedPropertyType.Enum:
                    case SerializedPropertyType.LayerMask:
                    case SerializedPropertyType.ArraySize:
                    case SerializedPropertyType.Character: text.Append(p.intValue.ToString(inv)); break;
                    case SerializedPropertyType.Boolean: text.Append(p.boolValue ? '1' : '0'); break;
                    case SerializedPropertyType.Float: text.Append(p.doubleValue.ToString("R", inv)); break;
                    case SerializedPropertyType.String: text.Append(p.stringValue); enter = false; break;
                    case SerializedPropertyType.Hash128: text.Append(p.hash128Value.ToString()); break;
                    case SerializedPropertyType.ManagedReference: text.Append(p.managedReferenceFullTypename); break;
                    case SerializedPropertyType.AnimationCurve:
                        foreach (var k in p.animationCurveValue?.keys ?? new UnityEngine.Keyframe[0])
                            text.Append(k.time.ToString("R", inv)).Append(',').Append(k.value.ToString("R", inv)).Append(',')
                                .Append(k.inTangent.ToString("R", inv)).Append(',').Append(k.outTangent.ToString("R", inv)).Append(';');
                        enter = false;
                        break;
                    case SerializedPropertyType.Gradient:
                        var g = p.gradientValue;
                        if (g != null)
                        {
                            foreach (var c in g.colorKeys) text.Append(c.time.ToString("R", inv)).Append(':').Append(c.color.ToString()).Append(';');
                            foreach (var a in g.alphaKeys) text.Append(a.time.ToString("R", inv)).Append(':').Append(a.alpha.ToString("R", inv)).Append(';');
                        }
                        enter = false;
                        break;
                    default: text.Append(p.propertyType); break; // a compound: its parts follow, each on its line
                }
                text.Append('\n');
            }
        }

        /// <summary>A hierarchy's objects in a fixed order: each GameObject, then its components in order, then its children, depth first.</summary>
        public static System.Collections.Generic.List<UnityEngine.Object> Hierarchy(UnityEngine.GameObject root)
        {
            var list = new System.Collections.Generic.List<UnityEngine.Object>();
            void Walk(UnityEngine.Transform t)
            {
                list.Add(t.gameObject);
                foreach (var c in t.GetComponents<UnityEngine.Component>()) list.Add(c);
                foreach (UnityEngine.Transform child in t) Walk(child);
            }
            if (root != null) Walk(root.transform);
            return list;
        }

        /// <summary>
        /// <paramref name="root"/> saved as the prefab at <paramref name="path"/>, unless the prefab there already is what it would
        /// save: then nothing is written, and the prefab keeps its file ids. The prefab asset, either way. The root isn't destroyed.
        /// <para>
        /// Three checks, cheapest first. (1) The record: this hierarchy described the same when the file, byte for byte as it is now,
        /// was last saved or kept (<c>Library/Kit/prefabs.keys</c>; two hierarchies built alike describe alike). (2) The prefab on disk
        /// describes the same. (3) Saved, the new file is the old one but for Unity's file ids (<see cref="UnityYaml.SameContents"/>):
        /// the old bytes are put back. (2) said "differs" for prefabs with two children of one name though their files came out the same
        /// every rebuild, so their file ids churned and the scenes using them were rebuilt each time. (3) puts their bytes back and logs
        /// where (2) saw a difference; (1) keeps them from the next rebuild on.
        /// </para>
        /// </summary>
        public static UnityEngine.GameObject SavePrefab(UnityEngine.GameObject root, string path)
        {
            var freshObjects = Hierarchy(root);
            string fresh = Describe(freshObjects);
            string freshKey = KitImportChanges.Sha256(System.Text.Encoding.UTF8.GetBytes(fresh));
            string file = System.IO.Path.GetFullPath(path);
            byte[] old = System.IO.File.Exists(file) ? System.IO.File.ReadAllBytes(file) : null;
            string oldHash = old != null ? KitImportChanges.Sha256(old) : null;

            if (old != null && PrefabRecords.Get(path) == PrefabRecords.Entry(freshKey, oldHash))
            {
                var kept = AssetDatabase.LoadAssetAtPath<UnityEngine.GameObject>(path);
                if (kept != null)
                {
                    KitImportChanges.PrefabsKept++;
                    return kept;
                }
            }

            var existing = old != null ? AssetDatabase.LoadAssetAtPath<UnityEngine.GameObject>(path) : null;
            string onDisk = null;
            int onDiskCount = -1;
            if (existing != null && existing.name == root.name)
            {
                var objects = Hierarchy(existing);
                onDiskCount = objects.Count;
                onDisk = Describe(objects, path);
                if (onDiskCount == freshObjects.Count && onDisk == fresh)
                {
                    KitImportChanges.PrefabsKept++;
                    PrefabRecords.Set(path, freshKey, oldHash);
                    return existing;
                }
            }

            var saved = PrefabUtility.SaveAsPrefabAsset(root, path);
            byte[] now = System.IO.File.Exists(file) ? System.IO.File.ReadAllBytes(file) : null;
            if (old != null && now != null && !SameBytes(old, now) &&
                UnityYaml.SameContents(System.Text.Encoding.UTF8.GetString(old), System.Text.Encoding.UTF8.GetString(now)))
            {
                System.IO.File.WriteAllBytes(file, old);
                AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceUpdate | ImportAssetOptions.ForceSynchronousImport);
                KitImportChanges.PrefabsPutBack++;
                Explain(path, fresh, freshObjects.Count, onDisk, onDiskCount);
                PrefabRecords.Set(path, freshKey, oldHash);
                return AssetDatabase.LoadAssetAtPath<UnityEngine.GameObject>(path);
            }
            // Saved byte for byte as it was: nothing imported, nothing for git, but a save all the same (every prefab whose
            // record missed), counted apart from the files that changed.
            if (old != null && now != null && SameBytes(old, now)) KitImportChanges.PrefabsSavedSame++;
            else KitImportChanges.Rewritten++;
            if (now != null) PrefabRecords.Set(path, freshKey, KitImportChanges.Sha256(now));
            return saved;
        }

        private static bool SameBytes(byte[] a, byte[] b)
        {
            if (a.Length != b.Length) return false;
            for (int i = 0; i < a.Length; i++)
                if (a[i] != b[i]) return false;
            return true;
        }

        /// <summary>
        /// Where the comparison of a hierarchy with its prefab on disk went wrong, for a prefab whose save turned out the same: both
        /// descriptions written to <c>Library/Kit/prefab-describe</c> and the first line that differs logged, to fix
        /// <see cref="Describe"/> by (until then the record keeps the prefab from the second rebuild on).
        /// </summary>
        private static void Explain(string path, string fresh, int freshCount, string onDisk, int onDiskCount)
        {
            string name = System.IO.Path.GetFileNameWithoutExtension(path);
            string why;
            if (onDisk == null) why = "the prefab on disk couldn't be loaded, or its root's name isn't the hierarchy's";
            else
            {
                var (line, a, b) = FirstDifference(fresh, onDisk);
                why = line < 0
                    ? $"the two described alike but held {freshCount} and {onDiskCount} objects"
                    : $"they first differ at line {line + 1}: built \"{a}\", on disk \"{b}\" ({freshCount} and {onDiskCount} objects)";
                try
                {
                    string dir = System.IO.Path.GetFullPath("Library/Kit/prefab-describe");
                    System.IO.Directory.CreateDirectory(dir);
                    System.IO.File.WriteAllText(System.IO.Path.Combine(dir, name + ".built.txt"), fresh);
                    System.IO.File.WriteAllText(System.IO.Path.Combine(dir, name + ".disk.txt"), onDisk);
                }
                catch (System.IO.IOException) { }
            }
            UnityEngine.Debug.Log($"AssetContents: {path} saved the same but for Unity's file ids, and put back as it was. " +
                                  $"The comparison before the save said it differed: {why} (Library/Kit/prefab-describe/{name}.*.txt).");
        }

        /// <summary>The first line (0-based) where two texts differ and the two lines there; -1 if they're the same.</summary>
        public static (int line, string a, string b) FirstDifference(string a, string b)
        {
            var x = a.Split('\n');
            var y = b.Split('\n');
            int n = System.Math.Max(x.Length, y.Length);
            for (int i = 0; i < n; i++)
            {
                string p = i < x.Length ? x[i] : "(end)", q = i < y.Length ? y[i] : "(end)";
                if (p != q) return (i, p, q);
            }
            return (-1, null, null);
        }

        /// <summary>A hierarchy in the scene and a prefab asset hold the same (names, components, their fields, what they point at).</summary>
        public static bool SamePrefab(UnityEngine.GameObject fresh, UnityEngine.GameObject asset, string assetPath)
        {
            var a = Hierarchy(fresh);
            var b = Hierarchy(asset);
            if (a.Count != b.Count) return false;
            // The roots' names and places: a prefab's root is saved where it was made, but its name is the file's.
            return Describe(a) == Describe(b, assetPath);
        }
    }

    /// <summary>
    /// What each generated prefab's hierarchy described as (a hash of <see cref="AssetContents.Describe"/>) when its file, by its
    /// hash, was last saved or kept: <c>Library/Kit/prefabs.keys</c>, this checkout's, a line a prefab.
    /// </summary>
    public static class PrefabRecords
    {
        public static string KeysPath = System.IO.Path.GetFullPath("Library/Kit/prefabs.keys");

        private static System.Collections.Generic.Dictionary<string, string> _entries;

        /// <summary>A record's text: the description's hash and the file's.</summary>
        public static string Entry(string describedHash, string fileHash) => describedHash + " " + fileHash;

        public static string Get(string path)
        {
            Load();
            return _entries.TryGetValue(path, out var e) ? e : null;
        }

        public static void Set(string path, string describedHash, string fileHash)
        {
            Load();
            string entry = Entry(describedHash, fileHash);
            if (_entries.TryGetValue(path, out var was) && was == entry) return;
            _entries[path] = entry;
            try
            {
                System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(KeysPath));
                var lines = new System.Collections.Generic.List<string>();
                foreach (var kv in _entries) lines.Add(kv.Key + "\t" + kv.Value);
                lines.Sort(System.StringComparer.Ordinal);
                System.IO.File.WriteAllLines(KeysPath, lines);
            }
            catch (System.IO.IOException e) { UnityEngine.Debug.LogWarning($"PrefabRecords: {KeysPath} unwritten: {e.Message}"); }
        }

        private static void Load()
        {
            if (_entries != null) return;
            _entries = new System.Collections.Generic.Dictionary<string, string>(System.StringComparer.Ordinal);
            if (!System.IO.File.Exists(KeysPath)) return;
            foreach (string line in System.IO.File.ReadAllLines(KeysPath))
            {
                int tab = line.IndexOf('\t');
                if (tab > 0) _entries[line.Substring(0, tab)] = line.Substring(tab + 1);
            }
        }
    }

    /// <summary>
    /// Unity's text YAML (a .prefab, a .controller, a .unity) with the file's own ids taken out: each object named by where it's
    /// first reached from the root (its references followed in the order the file writes them), and the objects written in that
    /// order. Two saves of the same contents read the same, whatever ids <c>SaveAsPrefabAsset</c> gave them (it keeps a child's id
    /// only when its name is unique among its siblings; two children called Corner got new ones every save).
    /// </summary>
    public static class UnityYaml
    {
        private static readonly System.Text.RegularExpressions.Regex Header =
            new(@"^--- !u!(\d+) &(-?\d+)( stripped)?\s*$", System.Text.RegularExpressions.RegexOptions.Compiled);

        /// <summary>A reference to an object of the same file: <c>{fileID: n}</c> with no GUID after it.</summary>
        private static readonly System.Text.RegularExpressions.Regex LocalRef =
            new(@"\{fileID: (-?\d+)\}", System.Text.RegularExpressions.RegexOptions.Compiled);

        /// <summary>Two files of the same contents but for their own ids (false if either can't be read so: fail safe).</summary>
        public static bool SameContents(string a, string b)
        {
            string x = Canonical(a), y = Canonical(b);
            return x != null && x == y;
        }

        private sealed class Doc
        {
            public string ClassId;
            public bool Stripped;
            public readonly System.Collections.Generic.List<string> Lines = new();
        }

        /// <summary>The text with its ids taken out (see the class); null if it isn't Unity YAML with a root to start from.</summary>
        public static string Canonical(string text)
        {
            if (text == null) return null;
            var docs = new System.Collections.Generic.Dictionary<string, Doc>(System.StringComparer.Ordinal);
            var order = new System.Collections.Generic.List<string>();
            var preamble = new System.Text.StringBuilder();
            Doc current = null;
            // The file's last line break off first: it'd be an empty line on whichever object the file writes last.
            foreach (string line in text.Replace("\r\n", "\n").TrimEnd('\n').Split('\n'))
            {
                var m = Header.Match(line);
                if (m.Success)
                {
                    string id = m.Groups[2].Value;
                    if (docs.ContainsKey(id)) return null; // two objects of one id: not a file to compare
                    current = new Doc { ClassId = m.Groups[1].Value, Stripped = m.Groups[3].Success };
                    docs[id] = current;
                    order.Add(id);
                    continue;
                }
                if (current == null) preamble.Append(line).Append('\n');
                else current.Lines.Add(line);
            }
            if (docs.Count == 0) return null;

            // The roots: a hierarchy's top (its Transform's father is none), each by its GameObject.
            var roots = new System.Collections.Generic.List<string>();
            foreach (string id in order)
            {
                var d = docs[id];
                if ((d.ClassId != "4" && d.ClassId != "224") || d.Stripped || !d.Lines.Exists(l => l.Trim() == "m_Father: {fileID: 0}")) continue;
                foreach (string l in d.Lines)
                    if (l.StartsWith("  m_GameObject:", System.StringComparison.Ordinal))
                    {
                        var r = LocalRef.Match(l);
                        if (r.Success && docs.ContainsKey(r.Groups[1].Value)) roots.Add(r.Groups[1].Value);
                    }
            }
            // A file with no hierarchy (a controller, an asset): its objects that nothing else in it points at.
            if (roots.Count == 0)
            {
                var pointedAt = new System.Collections.Generic.HashSet<string>(System.StringComparer.Ordinal);
                foreach (var kv in docs)
                    foreach (string l in kv.Value.Lines)
                        foreach (System.Text.RegularExpressions.Match r in LocalRef.Matches(l))
                            if (r.Groups[1].Value != kv.Key) pointedAt.Add(r.Groups[1].Value);
                foreach (string id in order)
                    if (!pointedAt.Contains(id)) roots.Add(id);
            }
            // Several roots, and whatever's left unreached, in an order of their own contents, not their ids.
            roots.Sort((p, q) => string.CompareOrdinal(Blank(docs[p]), Blank(docs[q])));

            var names = new System.Collections.Generic.Dictionary<string, int>(System.StringComparer.Ordinal);
            void Walk(string start)
            {
                var stack = new System.Collections.Generic.Stack<string>();
                stack.Push(start);
                var refs = new System.Collections.Generic.List<string>();
                while (stack.Count > 0)
                {
                    string id = stack.Pop();
                    if (names.ContainsKey(id) || !docs.TryGetValue(id, out var d)) continue;
                    names[id] = names.Count;
                    refs.Clear();
                    foreach (string l in d.Lines)
                        foreach (System.Text.RegularExpressions.Match r in LocalRef.Matches(l))
                            if (r.Groups[1].Value != "0") refs.Add(r.Groups[1].Value);
                    for (int i = refs.Count - 1; i >= 0; i--)
                        if (!names.ContainsKey(refs[i])) stack.Push(refs[i]);
                }
            }
            foreach (string root in roots) Walk(root);
            var left = order.FindAll(id => !names.ContainsKey(id));
            left.Sort((p, q) => string.CompareOrdinal(Blank(docs[p]), Blank(docs[q])));
            foreach (string id in left) Walk(id);

            var byName = new string[names.Count];
            foreach (var kv in names) byName[kv.Value] = kv.Key;
            var text2 = new System.Text.StringBuilder(text.Length);
            text2.Append(preamble);
            for (int n = 0; n < byName.Length; n++)
            {
                var d = docs[byName[n]];
                text2.Append("--- !u!").Append(d.ClassId).Append(" &N").Append(n).Append(d.Stripped ? " stripped" : "").Append('\n');
                foreach (string l in d.Lines)
                    text2.Append(LocalRef.Replace(l, r =>
                        r.Groups[1].Value != "0" && names.TryGetValue(r.Groups[1].Value, out int k) ? "{fileID: N" + k + "}" : r.Value)).Append('\n');
            }
            return text2.ToString();
        }

        /// <summary>An object's text with its references blanked: what it holds, whatever it points at.</summary>
        private static string Blank(Doc d)
        {
            var text = new System.Text.StringBuilder(d.ClassId).Append(d.Stripped ? " stripped" : "").Append('\n');
            foreach (string l in d.Lines) text.Append(LocalRef.Replace(l, r => r.Groups[1].Value == "0" ? r.Value : "{fileID: ?}")).Append('\n');
            return text.ToString();
        }
    }

    /// <summary>Unity's hook before it writes assets: unchanged watched ones are left out (<see cref="KitImportChanges.Watch"/>).</summary>
    public class KitSaveOnlyChanged : AssetModificationProcessor
    {
        private static string[] OnWillSaveAssets(string[] paths) => KitImportChanges.LeaveOutUnchanged(paths);
    }
}
