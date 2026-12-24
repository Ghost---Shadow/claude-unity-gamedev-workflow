// Purpose: the few engine functions that are only sums or settings, answered here so tests that use them run without Unity.
// Unity's managed assemblies reach the engine through a table of function pointers per module, fetched once through one static
// pointer (BindingsLoader._getBindingsFunctionsForModule). Outside Unity nobody has set it. Hook sets it to a table of our own that
// holds the functions below; any other engine call stops the test that made it (Missing), which is then "needs the editor".
// Each sum is checked against answers taken from the real editor (engine_golden.txt; offline_tests.py --golden takes them again)
// every run before a test is: one that disagrees stops the run.
using System; using System.Collections.Generic; using System.Globalization; using System.IO; using System.Linq; using System.Reflection; using System.Runtime.InteropServices; using System.Text;
static unsafe class Stand
{
#pragma warning disable CS0649 // filled by the engine's side
    /// <summary>What the project's own types are named by (offline_tests.py passes its assembly prefix).</summary>
    public static readonly string Ours_ = Environment.GetEnvironmentVariable("KIT_OFFLINE_PREFIX") ?? "Assembly-CSharp";
    struct V { public float x, y, z; }
    struct Q { public float x, y, z, w; }
    struct Str { public char* begin; public int length; }
    struct Out { public void* data; public int size, capacity, owner; }

    static Q Mul(Q a, Q b) => new Q { x = a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y, y = a.w * b.y + a.y * b.w + a.z * b.x - a.x * b.z, z = a.w * b.z + a.z * b.w + a.x * b.y - a.y * b.x, w = a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z };
    static float Dot(Q a, Q b) => a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w;
    static float Dot(V a, V b) => a.x * b.x + a.y * b.y + a.z * b.z;
    static V Cross(V a, V b) => new V { x = a.y * b.z - a.z * b.y, y = a.z * b.x - a.x * b.z, z = a.x * b.y - a.y * b.x };
    static V Scaled(V a, float s) => new V { x = a.x * s, y = a.y * s, z = a.z * s };
    static Q Unit(Q q) { float m = MathF.Sqrt(Dot(q, q)); return m < 1e-6f ? new Q { w = 1 } : new Q { x = q.x / m, y = q.y / m, z = q.z / m, w = q.w / m }; }
    static Q Mix(Q a, Q b, float s, float t) => new Q { x = a.x * s + b.x * t, y = a.y * s + b.y * t, z = a.z * s + b.z * t, w = a.w * s + b.w * t };
    static Q About(V axis, float half) { float s = MathF.Sin(half); return new Q { x = axis.x * s, y = axis.y * s, z = axis.z * s, w = MathF.Cos(half) }; }
    // A rotation from the three directions its axes point in (right, up, forward).
    static Q FromAxes(V r, V u, V f)
    {
        float t = r.x + u.y + f.z; Q q;
        if (t > 0) { float s = MathF.Sqrt(t + 1), i = 0.5f / s; q = new Q { w = 0.5f * s, x = (u.z - f.y) * i, y = (f.x - r.z) * i, z = (r.y - u.x) * i }; }
        else if (r.x >= u.y && r.x >= f.z) { float s = MathF.Sqrt(r.x - u.y - f.z + 1), i = 0.5f / s; q = new Q { x = 0.5f * s, w = (u.z - f.y) * i, y = (r.y + u.x) * i, z = (r.z + f.x) * i }; }
        else if (u.y >= f.z) { float s = MathF.Sqrt(u.y - f.z - r.x + 1), i = 0.5f / s; q = new Q { y = 0.5f * s, w = (f.x - r.z) * i, z = (u.z + f.y) * i, x = (u.x + r.y) * i }; }
        else { float s = MathF.Sqrt(f.z - r.x - u.y + 1), i = 0.5f / s; q = new Q { z = 0.5f * s, w = (r.y - u.x) * i, x = (f.x + r.z) * i, y = (f.y + u.z) * i }; }
        return Unit(q);
    }

    [UnmanagedCallersOnly] static void FromEuler(V* e, Q* o) => *o = Mul(Mul(About(new V { y = 1 }, e->y * 0.5f), About(new V { x = 1 }, e->x * 0.5f)), About(new V { z = 1 }, e->z * 0.5f));
    [UnmanagedCallersOnly] static void AngleAxis(float degrees, V* axis, Q* o)
    {
        float m = MathF.Sqrt(Dot(*axis, *axis));
        *o = m > 1e-6f ? About(Scaled(*axis, 1 / m), degrees * (MathF.PI / 360f)) : new Q { w = 1 };
    }
    [UnmanagedCallersOnly] static void Inverse(Q* q, Q* o) => *o = new Q { x = -q->x, y = -q->y, z = -q->z, w = q->w };
    static Q Slerped(Q a, Q b, float t)
    {
        float d = Dot(a, b); if (d < 0) { d = -d; b = new Q { x = -b.x, y = -b.y, z = -b.z, w = -b.w }; }
        if (d >= 0.95f) return Unit(Mix(a, b, 1 - t, t));
        float angle = MathF.Acos(d), i = 1 / MathF.Sin(angle); return Mix(a, b, MathF.Sin(angle * (1 - t)) * i, MathF.Sin(angle * t) * i);
    }
    static Q Lerped(Q a, Q b, float t) => Unit(Dot(a, b) < 0 ? Mix(a, b, 1 - t, -t) : Mix(a, b, 1 - t, t));
    [UnmanagedCallersOnly] static void Slerp(Q* a, Q* b, float t, Q* o) => *o = Slerped(*a, *b, Math.Clamp(t, 0f, 1f));
    [UnmanagedCallersOnly] static void SlerpFree(Q* a, Q* b, float t, Q* o) => *o = Slerped(*a, *b, t);
    [UnmanagedCallersOnly] static void Lerp(Q* a, Q* b, float t, Q* o) => *o = Lerped(*a, *b, Math.Clamp(t, 0f, 1f));
    [UnmanagedCallersOnly] static void LerpFree(Q* a, Q* b, float t, Q* o) => *o = Lerped(*a, *b, t);
    static Q FromToOf(V a, V b)
    {
        float m = MathF.Sqrt(Dot(a, a) * Dot(b, b)); if (m < 1e-12f) return new Q { w = 1 };
        float d = Dot(a, b) / m; var c = Scaled(Cross(a, b), 1 / m);
        if (d > -0.999999f) return Unit(new Q { x = c.x, y = c.y, z = c.z, w = 1 + d });
        var side = Cross(new V { x = 1 }, a); if (Dot(side, side) < 1e-6f * Dot(a, a)) side = Cross(new V { y = 1 }, a);
        side = Scaled(side, 1 / MathF.Sqrt(Dot(side, side))); return new Q { x = side.x, y = side.y, z = side.z };
    }
    [UnmanagedCallersOnly] static void FromTo(V* a, V* b, Q* o) => *o = FromToOf(*a, *b);
    [UnmanagedCallersOnly] static void Look(V* forward, V* up, Q* o)
    {
        float m = MathF.Sqrt(Dot(*forward, *forward)); if (m < 1e-5f) { *o = new Q { w = 1 }; return; }
        var f = Scaled(*forward, 1 / m); var r = Cross(*up, f); float n = MathF.Sqrt(Dot(r, r));
        if (n < 1e-5f) { *o = f.z < -0.99999f ? new Q { x = 1 } : FromToOf(new V { z = 1 }, f); return; }
        r = Scaled(r, 1 / n); *o = FromAxes(r, Cross(f, r), f);
    }
    [UnmanagedCallersOnly] static void ToEuler(Q* q, V* o)
    {
        var u = Unit(*q); float s = 2 * (u.w * u.x - u.y * u.z);
        if (MathF.Abs(s) > 0.99999f) { *o = new V { x = MathF.Asin(Math.Clamp(s, -1f, 1f)), y = MathF.Atan2(2 * (u.w * u.y - u.x * u.z), 1 - 2 * (u.y * u.y + u.z * u.z)) }; return; }
        *o = new V { x = MathF.Asin(s), y = MathF.Atan2(2 * (u.x * u.z + u.w * u.y), 1 - 2 * (u.x * u.x + u.y * u.y)), z = MathF.Atan2(2 * (u.x * u.y + u.w * u.z), 1 - 2 * (u.x * u.x + u.z * u.z)) };
    }
    static readonly byte[] P = { 151,160,137,91,90,15,131,13,201,95,96,53,194,233,7,225,140,36,103,30,69,142,8,99,37,240,21,10,23,190,6,148,247,120,234,75,0,26,197,62,94,252,219,203,117,35,11,32,57,177,33,88,237,149,56,87,174,20,125,136,171,168,68,175,74,165,71,134,139,48,27,166,77,146,158,231,83,111,229,122,60,211,133,230,220,105,92,41,55,46,245,40,244,102,143,54,65,25,63,161,1,216,80,73,209,76,132,187,208,89,18,169,200,196,135,130,116,188,159,86,164,100,109,198,173,186,3,64,52,217,226,250,124,123,5,202,38,147,118,126,255,82,85,212,207,206,59,227,47,16,58,17,182,189,28,42,223,183,170,213,119,248,152,2,44,154,163,70,221,153,101,155,167,43,172,9,129,22,39,253,19,98,108,110,79,113,224,232,178,185,112,104,218,246,97,228,251,34,242,193,238,210,144,12,191,179,162,241,81,51,145,235,249,14,239,107,49,192,214,31,181,199,106,157,184,84,204,176,115,121,50,45,127,4,150,254,138,236,205,93,222,114,67,29,24,72,243,141,128,195,78,66,215,61,156,180 };
    static float Fade(float t) => t * t * t * (t * (t * 6 - 15) + 10);
    static float Grad(int h, float x, float y) { h &= 15; float u = h < 8 ? x : y, v = h < 4 ? y : h == 12 || h == 14 ? x : 0; return ((h & 1) == 0 ? u : -u) + ((h & 2) == 0 ? v : -v); }
    [UnmanagedCallersOnly] static float Perlin(float x, float y)
    {
        x = MathF.Abs(x); y = MathF.Abs(y); int X = (int)MathF.Floor(x) & 255, Y = (int)MathF.Floor(y) & 255; x -= MathF.Floor(x); y -= MathF.Floor(y);
        float u = MathF.Min(Fade(x), 1), v = MathF.Min(Fade(y), 1); int A = P[X] + Y, B = P[(X + 1) & 255] + Y;
        int At(int i) => P[P[i & 255]];
        float a = Grad(At(A), x, y), b = Grad(At(B), x - 1, y), c = Grad(At(A + 1), x, y - 1), d = Grad(At(B + 1), x - 1, y - 1);
        float top = a + u * (b - a), low = c + u * (d - c); return (top + v * (low - top) + 0.69f) / (0.793f + 0.69f);
    }
    [UnmanagedCallersOnly] static float ToLinear(float v) => v <= 0.04045f ? v / 12.92f : v < 1 ? MathF.Pow((v + 0.055f) / 1.055f, 2.4f) : MathF.Pow(v, 2.2f);
    [UnmanagedCallersOnly] static float ToGamma(float v) => v <= 0 ? 0 : v <= 0.0031308f ? 12.92f * v : v < 1 ? 1.055f * MathF.Pow(v, 0.4166667f) - 0.055f : MathF.Pow(v, 0.45454545f);
    static int Crc(string s) { uint c = ~0u; foreach (var b in Encoding.UTF8.GetBytes(s)) { c ^= b; for (int i = 0; i < 8; i++) c = (c & 1) != 0 ? (c >> 1) ^ 0xEDB88320u : c >> 1; } return (int)~c; }
    static string Text(Str* s) => s->begin == null ? "" : new string(s->begin, 0, s->length);
    [UnmanagedCallersOnly] static int Hash(Str* s) => Crc(Text(s));

    // Settings: none kept, and never the player's own. A test that sets one reads it back.
    static readonly Dictionary<string, object> Prefs = new();
    static T Kept<T>(string k, T none) => Prefs.TryGetValue(k, out var v) && v is T t ? t : none;
    static byte Keep(string k, object v) { Prefs[k] = v; return 1; }
    // A string handed over: whoever reads it frees it, with Free.
    static void Say(string s, Out* o) { var p = (char*)NativeMemory.Alloc((nuint)(s.Length * 2 + 2)); s.AsSpan().CopyTo(new Span<char>(p, s.Length)); *o = new Out { data = p, size = s.Length }; }
    [UnmanagedCallersOnly] static void* Malloc(int n) => NativeMemory.Alloc((nuint)n);
    [UnmanagedCallersOnly] static void Free(void* p) => NativeMemory.Free(p);
    [UnmanagedCallersOnly] static byte SetInt(Str* k, int v, byte* e) => Keep(Text(k), v);
    [UnmanagedCallersOnly] static byte SetFloat(Str* k, float v, byte* e) => Keep(Text(k), v);
    [UnmanagedCallersOnly] static byte SetText(Str* k, Str* v, byte* e) => Keep(Text(k), Text(v));
    [UnmanagedCallersOnly] static int GetInt(Str* k, int none, byte* e) => Kept(Text(k), none);
    [UnmanagedCallersOnly] static float GetFloat(Str* k, float none, byte* e) => Kept(Text(k), none);
    [UnmanagedCallersOnly] static void GetText(Str* k, Str* none, byte* e, Out* o) => Say(Kept(Text(k), Text(none)), o);
    [UnmanagedCallersOnly] static byte HasKey(Str* k, byte* e) => (byte)(Prefs.ContainsKey(Text(k)) ? 1 : 0);
    [UnmanagedCallersOnly] static void DeleteKey(Str* k, byte* e) => Prefs.Remove(Text(k));
    [UnmanagedCallersOnly] static void DeleteAll(byte* e) => Prefs.Clear();
    [UnmanagedCallersOnly] static void Save(byte* e) { }
    // As in the open editor, out of play.
    [UnmanagedCallersOnly] static byte No(byte* e) => 0;
    [UnmanagedCallersOnly] static int English(byte* e) => 10; // SystemLanguage.English: never the computer's own
    [UnmanagedCallersOnly] static IntPtr Marker(Str* name, ushort category, ushort flags, int metadata) => IntPtr.Zero; // the profiler's off
    [UnmanagedCallersOnly] static void DataPath(Out* o) => Say(Path.GetFullPath("Assets").Replace('\\', '/'), o);

    static readonly (string module, string type, string method, IntPtr f)[] Ours =
    {
        ("CoreModule", "UnityEngine.Quaternion", "Internal_FromEulerRad_Injected", (IntPtr)(delegate* unmanaged<V*, Q*, void>)&FromEuler),
        ("CoreModule", "UnityEngine.Quaternion", "Internal_ToEulerRad_Injected", (IntPtr)(delegate* unmanaged<Q*, V*, void>)&ToEuler),
        ("CoreModule", "UnityEngine.Quaternion", "Internal_AngleAxis_Injected", (IntPtr)(delegate* unmanaged<float, V*, Q*, void>)&AngleAxis),
        ("CoreModule", "UnityEngine.Quaternion", "Internal_Inverse_Injected", (IntPtr)(delegate* unmanaged<Q*, Q*, void>)&Inverse),
        ("CoreModule", "UnityEngine.Quaternion", "Internal_Slerp_Injected", (IntPtr)(delegate* unmanaged<Q*, Q*, float, Q*, void>)&Slerp),
        ("CoreModule", "UnityEngine.Quaternion", "Internal_SlerpUnclamped_Injected", (IntPtr)(delegate* unmanaged<Q*, Q*, float, Q*, void>)&SlerpFree),
        ("CoreModule", "UnityEngine.Quaternion", "Internal_Lerp_Injected", (IntPtr)(delegate* unmanaged<Q*, Q*, float, Q*, void>)&Lerp),
        ("CoreModule", "UnityEngine.Quaternion", "Internal_LerpUnclamped_Injected", (IntPtr)(delegate* unmanaged<Q*, Q*, float, Q*, void>)&LerpFree),
        ("CoreModule", "UnityEngine.Quaternion", "Internal_FromToRotation_Injected", (IntPtr)(delegate* unmanaged<V*, V*, Q*, void>)&FromTo),
        ("CoreModule", "UnityEngine.Quaternion", "Internal_LookRotation_Injected", (IntPtr)(delegate* unmanaged<V*, V*, Q*, void>)&Look),
        ("CoreModule", "UnityEngine.Mathf", "PerlinNoise_Injected", (IntPtr)(delegate* unmanaged<float, float, float>)&Perlin),
        ("CoreModule", "UnityEngine.Mathf", "GammaToLinearSpace_Injected", (IntPtr)(delegate* unmanaged<float, float>)&ToLinear),
        ("CoreModule", "UnityEngine.Mathf", "LinearToGammaSpace_Injected", (IntPtr)(delegate* unmanaged<float, float>)&ToGamma),
        ("CoreModule", "UnityEngine.PlayerPrefs", "TrySetInt_Injected", (IntPtr)(delegate* unmanaged<Str*, int, byte*, byte>)&SetInt),
        ("CoreModule", "UnityEngine.PlayerPrefs", "TrySetFloat_Injected", (IntPtr)(delegate* unmanaged<Str*, float, byte*, byte>)&SetFloat),
        ("CoreModule", "UnityEngine.PlayerPrefs", "TrySetSetString_Injected", (IntPtr)(delegate* unmanaged<Str*, Str*, byte*, byte>)&SetText),
        ("CoreModule", "UnityEngine.PlayerPrefs", "GetInt_Injected", (IntPtr)(delegate* unmanaged<Str*, int, byte*, int>)&GetInt),
        ("CoreModule", "UnityEngine.PlayerPrefs", "GetFloat_Injected", (IntPtr)(delegate* unmanaged<Str*, float, byte*, float>)&GetFloat),
        ("CoreModule", "UnityEngine.PlayerPrefs", "GetString_Injected", (IntPtr)(delegate* unmanaged<Str*, Str*, byte*, Out*, void>)&GetText),
        ("CoreModule", "UnityEngine.PlayerPrefs", "HasKey_Injected", (IntPtr)(delegate* unmanaged<Str*, byte*, byte>)&HasKey),
        ("CoreModule", "UnityEngine.PlayerPrefs", "DeleteKey_Injected", (IntPtr)(delegate* unmanaged<Str*, byte*, void>)&DeleteKey),
        ("CoreModule", "UnityEngine.PlayerPrefs", "DeleteAll_Injected", (IntPtr)(delegate* unmanaged<byte*, void>)&DeleteAll),
        ("CoreModule", "UnityEngine.PlayerPrefs", "Save_Injected", (IntPtr)(delegate* unmanaged<byte*, void>)&Save),
        ("ScriptingModule", "UnityEngine.Bindings.BindingsAllocator", "Malloc_Internal_Injected", (IntPtr)(delegate* unmanaged<int, void*>)&Malloc),
        ("ScriptingModule", "UnityEngine.Bindings.BindingsAllocator", "Free_Injected", (IntPtr)(delegate* unmanaged<void*, void>)&Free),
        ("CoreModule", "UnityEngine.Application", "get_isPlaying_Injected", (IntPtr)(delegate* unmanaged<byte*, byte>)&No),
        ("CoreModule", "UnityEngine.Application", "get_isBatchMode_Injected", (IntPtr)(delegate* unmanaged<byte*, byte>)&No),
        ("CoreModule", "UnityEngine.Application", "get_dataPath_Injected", (IntPtr)(delegate* unmanaged<Out*, void>)&DataPath),
        ("CoreModule", "UnityEngine.Application", "get_systemLanguage_Injected", (IntPtr)(delegate* unmanaged<byte*, int>)&English),
        ("CoreModule", "Unity.Profiling.LowLevel.Unsafe.ProfilerUnsafeUtility", "CreateMarker_Injected", (IntPtr)(delegate* unmanaged<Str*, ushort, ushort, int, IntPtr>)&Marker),
        ("AnimationModule", "UnityEngine.Animator", "StringToHash_Injected", (IntPtr)(delegate* unmanaged<Str*, int>)&Hash),
    };
    /// <summary>What a test asked the engine for that isn't here, and the first line of ours that asked ("what|who"); null while none has.</summary>
    public static volatile string Stuck;
    // Every other engine function. Nothing can be thrown through a native call, so the test's own thread stops here for good and the
    // runner goes on to the next. Stopped inside a type's initializer it would hold that type from every later test: then the process
    // ends instead, and the runner starts another.
    [UnmanagedCallersOnly] static void Missing()
    {
        var at = new System.Diagnostics.StackTrace(1).GetFrames().Select(f => f.GetMethod()).Where(m => m != null).ToArray();
        string Name(MethodBase m) => m == null ? "-" : (m.DeclaringType?.FullName ?? "") + "." + m.Name;
        if (at.Any(m => m.Name == ".cctor")) Environment.FailFast(null);
        Stuck = Name(at.FirstOrDefault()) + "|" + Name(at.FirstOrDefault(m => (m.DeclaringType?.FullName ?? "").StartsWith(Ours_)));
        System.Threading.Thread.Sleep(System.Threading.Timeout.Infinite);
    }
    static readonly Dictionary<(ulong, ulong), IntPtr> Tables = new();
    [UnmanagedCallersOnly] static IntPtr Table(ulong a, ulong b) => Tables.TryGetValue((a, b), out var t) ? t : IntPtr.Zero;

    /// <summary>Gives the managed assemblies our table. What it couldn't, or null.</summary>
    public static string Hook(Func<string, Assembly> load)
    {
        const BindingFlags F = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance | BindingFlags.DeclaredOnly;
        // Unity 7 only: before it the engine's calls can't be answered from here.
        foreach (var m in Ours.GroupBy(o => o.module))
        {
            var asm = load("UnityEngine." + m.Key); var holder = asm?.GetType("UnityEngine_" + m.Key + "_BindingsFunctionPointers"); if (holder == null) return m.Key + " has no table";
            var il = holder.TypeInitializer.GetMethodBody().GetILAsByteArray(); if (il[0] != 0x21 || il[9] != 0x21) return m.Key + ": its table is asked for another way";
            var fields = holder.GetNestedTypes(F).Single().GetFields(F); var table = (IntPtr*)NativeMemory.Alloc((nuint)fields.Length, (nuint)sizeof(IntPtr));
            for (int i = 0; i < fields.Length; i++) table[i] = (IntPtr)(delegate* unmanaged<void>)&Missing;
            foreach (var o in m)
            {
                var body = asm.GetType(o.type)?.GetMethod(o.method, F)?.GetMethodBody()?.GetILAsByteArray(); FieldInfo at = null;
                for (int i = 0; body != null && i + 4 < body.Length && at == null; i++)
                    if (body[i] == 0x7B) try { at = asm.ManifestModule.ResolveField(BitConverter.ToInt32(body, i + 1)); } catch (ArgumentException) { }
                int n = Array.IndexOf(fields, at); if (n < 0) return o.type + "." + o.method + " isn't in the table"; table[n] = o.f;
            }
            Tables[(BitConverter.ToUInt64(il, 1), BitConverter.ToUInt64(il, 10))] = (IntPtr)table;
        }
        var loader = load("UnityEngine.ScriptingModule")?.GetType("UnityEngine.Bindings.BindingsLoader")?.GetField("_getBindingsFunctionsForModule", F); if (loader == null) return "no BindingsLoader";
        loader.SetValue(null, (IntPtr)(delegate* unmanaged<ulong, ulong, IntPtr>)&Table); return null;
    }

    /// <summary>Each line of the file is a function, what the editor was asked and what it said. Where ours says otherwise.</summary>
    public static List<string> Check(string file)
    {
        var wrong = new List<string>(); var asked = new HashSet<string>();
        foreach (var line in File.ReadLines(file))
        {
            var p = line.Split('|'); if (p.Length < 3) continue; asked.Add(p[0]);
            if (p[0] == "StringToHash") { if (Crc(p[1]) != int.Parse(p[2])) wrong.Add(line); continue; }
            float[] Read(string s) => s.Split(' ').Select(x => float.Parse(x, CultureInfo.InvariantCulture)).ToArray();
            var a = Read(p[1]); var said = Read(p[2]); var r = new float[4];
            fixed (float* i = a, o = r)
                switch (p[0])
                {
                    case "Internal_FromEulerRad": ((delegate* unmanaged<V*, Q*, void>)&FromEuler)((V*)i, (Q*)o); break;
                    case "Internal_ToEulerRad": ((delegate* unmanaged<Q*, V*, void>)&ToEuler)((Q*)i, (V*)o); break;
                    case "Internal_AngleAxis": ((delegate* unmanaged<float, V*, Q*, void>)&AngleAxis)(i[0], (V*)(i + 1), (Q*)o); break;
                    case "Internal_Inverse": ((delegate* unmanaged<Q*, Q*, void>)&Inverse)((Q*)i, (Q*)o); break;
                    case "Internal_Slerp": ((delegate* unmanaged<Q*, Q*, float, Q*, void>)&Slerp)((Q*)i, (Q*)(i + 4), i[8], (Q*)o); break;
                    case "Internal_SlerpUnclamped": ((delegate* unmanaged<Q*, Q*, float, Q*, void>)&SlerpFree)((Q*)i, (Q*)(i + 4), i[8], (Q*)o); break;
                    case "Internal_Lerp": ((delegate* unmanaged<Q*, Q*, float, Q*, void>)&Lerp)((Q*)i, (Q*)(i + 4), i[8], (Q*)o); break;
                    case "Internal_LerpUnclamped": ((delegate* unmanaged<Q*, Q*, float, Q*, void>)&LerpFree)((Q*)i, (Q*)(i + 4), i[8], (Q*)o); break;
                    case "Internal_FromToRotation": ((delegate* unmanaged<V*, V*, Q*, void>)&FromTo)((V*)i, (V*)(i + 3), (Q*)o); break;
                    case "Internal_LookRotation": ((delegate* unmanaged<V*, V*, Q*, void>)&Look)((V*)i, (V*)(i + 3), (Q*)o); break;
                    case "PerlinNoise": r[0] = ((delegate* unmanaged<float, float, float>)&Perlin)(i[0], i[1]); break;
                    case "GammaToLinearSpace": r[0] = ((delegate* unmanaged<float, float>)&ToLinear)(i[0]); break;
                    case "LinearToGammaSpace": r[0] = ((delegate* unmanaged<float, float>)&ToGamma)(i[0]); break;
                    default: wrong.Add("nothing here answers " + line); continue;
                }
            for (int k = 0; k < said.Length; k++) if (!(MathF.Abs(said[k] - r[k]) <= 2e-5f * MathF.Max(1, MathF.Abs(said[k])))) { wrong.Add(line + "  ours: " + string.Join(" ", r.Take(said.Length))); break; }
        }
        foreach (var o in Ours.Where(o => o.type is "UnityEngine.Quaternion" or "UnityEngine.Mathf" or "UnityEngine.Animator")) if (!asked.Contains(o.method.Replace("_Injected", ""))) wrong.Add("the editor was never asked for " + o.method);
        return wrong;
    }
}
