// Purpose: LOD rules for models whose .blend carries X_LOD1/X_LOD2 copies: name reading, switch heights from world size, cross-fade.
// Needs: Unity 2022.3+. Put it in Assets/Scripts/KitTools/. Pairs with Editor/BlendLods.cs and blender/make_lods.py.
using UnityEngine;

namespace KitTools
{
    /// <summary>
    /// The LOD rules for models with Blender levels. blender/make_lods.py puts beside each mesh X of a model's .blend X_LOD1 (about
    /// half its faces) and X_LOD2 (about 15%); X keeps its name and is the first level. On import (Editor/BlendLods) the model gets
    /// one LODGroup: the first switch at <see cref="FirstSwitchMetres"/>, the second at <see cref="SecondSwitchMetres"/>, both as
    /// reckoned for the size the model has at import, cross-faded; a small prop alone is also culled past <see cref="PropCullMetres"/>.
    /// Tune the three distances and <see cref="ReferenceFov"/> to the game: they are plain constants, not measurements.
    /// </summary>
    public static class ModelLods
    {
        /// <summary>The first level (about half the faces) goes off at this distance (m) for a model at the size it's made.</summary>
        public const float FirstSwitchMetres = 60f;
        /// <summary>The second level (about 15%) goes off at this distance.</summary>
        public const float SecondSwitchMetres = 120f;
        /// <summary>A small prop (see BlendLods.IsSmallProp) is culled past this, and nothing else is.</summary>
        public const float PropCullMetres = 150f;
        /// <summary>The camera's field of view the distances are reckoned on (degrees).</summary>
        public const float ReferenceFov = 55f;

        /// <summary>The name suffix make_lods.py gives a far level's copy: X_LOD1, X_LOD2.</summary>
        public const string LevelSuffix = "_LOD";

        /// <summary>The level a node's name says it is: 1 or 2 for X_LOD1, X_LOD2 (any number after the suffix); 0 for anything else.</summary>
        public static int LevelOf(string name)
        {
            if (string.IsNullOrEmpty(name)) return 0;
            int at = name.LastIndexOf(LevelSuffix, System.StringComparison.Ordinal);
            if (at <= 0 || at + LevelSuffix.Length >= name.Length) return 0;
            int level = 0;
            for (int i = at + LevelSuffix.Length; i < name.Length; i++)
            {
                char c = name[i];
                if (c < '0' || c > '9') return 0;
                level = level * 10 + (c - '0');
                if (level > 99) return 0;
            }
            return level;
        }

        /// <summary>A far level's copy (X_LOD1, X_LOD2), not a model's own part: code that takes a model's parts (colliders, body mesh) skips it.</summary>
        public static bool IsLevelCopy(string name) => LevelOf(name) > 0;

        /// <summary>The first level's name for a level's copy (X for X_LOD2); the name itself for anything else.</summary>
        public static string LevelBase(string name) =>
            IsLevelCopy(name) ? name.Substring(0, name.LastIndexOf(LevelSuffix, System.StringComparison.Ordinal)) : name;

        private static float Span(float fov) => 2f * Mathf.Tan(Mathf.Clamp(fov, 1f, 179f) * 0.5f * Mathf.Deg2Rad);

        /// <summary>The share of the screen's height under which a LODGroup <paramref name="worldSize"/> across goes, so it does at <paramref name="metres"/> (LOD bias 1).</summary>
        public static float CullHeight(float worldSize, float metres, float fov = ReferenceFov) => worldSize / (Mathf.Max(metres, 0.01f) * Span(fov));

        /// <summary>
        /// The screen heights of a model's three levels, a LODGroup <paramref name="worldSize"/> across: the second level from
        /// <see cref="FirstSwitchMetres"/>, the third from <see cref="SecondSwitchMetres"/>, and the last cut at
        /// <see cref="PropCullMetres"/> for a small prop (<paramref name="cull"/>), never for anything else (0). Always falling,
        /// under the whole screen.
        /// </summary>
        public static float[] LevelHeights(float worldSize, bool cull, float fov = ReferenceFov)
        {
            float first = Mathf.Min(CullHeight(worldSize, FirstSwitchMetres, fov), 0.9f);
            float second = Mathf.Min(CullHeight(worldSize, SecondSwitchMetres, fov), first * 0.9f);
            float last = cull ? Mathf.Min(CullHeight(worldSize, PropCullMetres, fov), second * 0.9f) : 0f;
            return new[] { first, second, last };
        }

        /// <summary>A LODGroup's world size: its own size by its largest scale.</summary>
        public static float WorldSize(LODGroup group)
        {
            var s = group.transform.lossyScale;
            return group.size * Mathf.Max(Mathf.Abs(s.x), Mathf.Abs(s.y), Mathf.Abs(s.z));
        }

        /// <summary>Its switches fade over a moment, dithered, rather than popping.</summary>
        public static void CrossFade(LODGroup group)
        {
            if (group == null) return;
            group.fadeMode = LODFadeMode.CrossFade;
            group.animateCrossFading = true;
        }
    }
}
