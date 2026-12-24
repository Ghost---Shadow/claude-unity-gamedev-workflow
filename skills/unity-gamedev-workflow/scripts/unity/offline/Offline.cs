// Purpose: runs EditMode tests outside Unity by reflection; a test that calls the engine is reported as "engine", not failed.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using System.Reflection; using System.Runtime.Loader; using System.Threading; using System.Diagnostics;
static class Offline
{
    static bool Has(MemberInfo m, string a) => m.GetCustomAttributesData().Any(x => x.AttributeType.Name == a);
    static bool Engine(Exception e)
    {
        for (; e != null; e = e.InnerException)
        {
            if (e is TypeInitializationException || e is System.Security.SecurityException || e is EntryPointNotFoundException || e is DllNotFoundException || e is MissingMethodException || e is MethodAccessException || e is BadImageFormatException) return true;
            if (e.Message.Contains("ECall") || e.Message.Contains("internal call")) return true;
            if (e is NullReferenceException && (e.StackTrace ?? "").Split('\n')[0].Contains("UnityEngine.")) return true;
        }
        return false;
    }
    // What of the engine a test asked for, and which line of ours asked: the innermost exception's first frame, and its first of ours.
    static string Asked(Exception e)
    {
        while (e.InnerException != null) e = e.InnerException;
        var at = (e.StackTrace ?? "").Split('\n').Select(x => x.Trim()).Where(x => x.StartsWith("at ")).Select(x => x.Substring(3).Split('(')[0]).ToArray();
        return (at.FirstOrDefault() ?? e.GetType().Name + " " + e.Message.Split('\n')[0].Trim()) + "|" + (at.FirstOrDefault(x => x.StartsWith(Stand.Ours_)) ?? "-");
    }
    // A test's cases from its parameters' [Values] and [Range], every combination as NUnit makes them; one empty case with no
    // parameters; null where a parameter's values can't be told ([ValueSource], [Random], or none given).
    static List<object[]> Combined(MethodInfo m)
    {
        var made = new List<object[]> { new object[0] };
        foreach (var p in m.GetParameters())
        {
            var by = p.GetCustomAttributes().FirstOrDefault(x => x.GetType().Name is "ValuesAttribute" or "RangeAttribute"); if (by == null) return null;
            object[] values = null;
            foreach (var get in by.GetType().GetMethods().Where(x => x.Name == "GetData" && x.GetParameters().Length == 1))
                try
                {
                    var asked = get.GetParameters()[0].ParameterType; object given = p;
                    if (!asked.IsInstanceOfType(p)) given = by.GetType().Assembly.GetTypes().First(x => x.Name == "ParameterWrapper").GetConstructors().First(c => c.GetParameters().Length == 2).Invoke(new object[] { Activator.CreateInstance(by.GetType().Assembly.GetTypes().First(x => x.Name == "MethodWrapper"), m.DeclaringType, m), p });
                    values = ((System.Collections.IEnumerable)get.Invoke(by, new[] { given })).Cast<object>().ToArray(); break;
                }
                catch (Exception) { }
            if (values == null || values.Length == 0) return null;
            made = made.SelectMany(c => values.Select(v => c.Append(v).ToArray())).ToList();
        }
        return made.Count == 1 && made[0].Length == 0 ? new List<object[]> { null } : made;
    }
    static int Main(string[] a)
    {
        var where = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (var l in File.ReadAllLines(a[1])) if (File.Exists(l)) where.TryAdd(Path.GetFileNameWithoutExtension(l), l);
        AssemblyLoadContext.Default.Resolving += (c, n) => where.TryGetValue(n.Name, out var p) ? c.LoadFromAssemblyPath(p) : null;
        // The engine's sums and settings we answer ourselves (Engine.cs), once they agree with what the editor said.
        {
            var golden = Path.Combine(Path.GetDirectoryName(typeof(Offline).Assembly.Location), "engine_golden.txt"); var wrong = Stand.Check(golden);
            if (wrong.Count > 0) { Console.WriteLine($"STAND-INS WRONG: {wrong.Count} answers of Engine.cs aren't the editor's"); foreach (var w in wrong.Take(40)) Console.WriteLine("  " + w); return 3; }
            var no = Stand.Hook(n => where.TryGetValue(n, out var at) ? AssemblyLoadContext.Default.LoadFromAssemblyPath(at) : null);
            if (no != null) Console.WriteLine("no stand-ins for the engine here (another Unity version?): " + no); // the tests that want them then need the editor, as before
        }
        var only = a.Length > 2 && a[2] != "" ? new HashSet<string>(a[2].Split(';')) : null;
        var skipm = a.Length > 4 && File.Exists(a[4]) ? new HashSet<string>(File.ReadAllLines(a[4])) : new HashSet<string>(); double cap = a.Length > 3 ? double.Parse(a[3]) : 60; var all = Stopwatch.StartNew();
        Type[] types; var asm = AssemblyLoadContext.Default.LoadFromAssemblyPath(a[0]);
        try { types = asm.GetTypes(); } catch (ReflectionTypeLoadException e) { types = e.Types.Where(t => t != null).ToArray(); Console.WriteLine("types not loaded: " + e.LoaderExceptions.Length); }
        bool stuck = false; int pass = 0, eng = 0, fail = 0, skip = 0, slow = 0; var slowOnce = new HashSet<string>(); var whole = new List<string>(); var bad = new List<string>(); int left = 0;
        var F = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;
        foreach (var t in types.Where(t => t.IsClass && !t.IsAbstract && !t.ContainsGenericParameters).OrderBy(t => t.FullName, StringComparer.Ordinal))
        {
            if (only != null && !only.Contains(t.Name)) continue;
            var ms = t.GetMethods(F); var tests = ms.Where(m => Has(m, "TestAttribute") || Has(m, "TestCaseAttribute")).ToArray(); if (tests.Length == 0) continue;
            if (all.Elapsed.TotalSeconds > cap) { left += tests.Length; continue; }
            int p0 = pass, n = 0; bool short_ = ms.Any(m => Has(m, "UnityTestAttribute") || Has(m, "TestCaseSourceAttribute") || Has(m, "TheoryAttribute"));
            foreach (var m in tests)
            {
                if (skipm.Contains(t.Name + "." + m.Name) || (slowOnce.Contains(t.Name) && a.Length > 5 && int.Parse(a[5]) < 60)) { short_ = true; continue; }
                if (Has(m, "IgnoreAttribute") || Has(m, "ExplicitAttribute") || Has(t, "ExplicitAttribute")) { skip++; continue; }
                var cases = m.GetCustomAttributes().Where(x => x.GetType().Name == "TestCaseAttribute").Select(x => (object[])x.GetType().GetProperty("Arguments").GetValue(x)).ToList();
                if (cases.Count == 0) { cases = Combined(m); if (cases == null) { skip++; short_ = true; continue; } }
                foreach (var c in cases)
                {
                    if (a.Length > 4) File.AppendAllText(a[4] + ".now", t.Name + "." + m.Name + "\n");
                    n++; Exception ex = null; bool done = false;
                    var th = new Thread(() =>
                    {
                        object o = null;
                        try
                        {
                            o = Activator.CreateInstance(t, true);
                            foreach (var s in ms.Where(x => Has(x, "OneTimeSetUpAttribute") || Has(x, "SetUpAttribute")).OrderBy(x => Has(x, "SetUpAttribute"))) s.Invoke(s.IsStatic ? null : o, null);
                            object[] args = c; if (args != null) { var ps = m.GetParameters(); args = args.Select((v, i) => v != null && i < ps.Length && ps[i].ParameterType != v.GetType() && v is IConvertible && !ps[i].ParameterType.IsEnum && ps[i].ParameterType.IsPrimitive ? Convert.ChangeType(v, ps[i].ParameterType) : v).ToArray(); }
                            m.Invoke(m.IsStatic ? null : o, args);
                        }
                        catch (Exception e) { ex = e; }
                        finally { foreach (var s in ms.Where(x => Has(x, "TearDownAttribute"))) try { s.Invoke(s.IsStatic ? null : o, null); } catch (Exception e) { ex ??= e; } }
                        done = true;
                    }) { IsBackground = true };
                    Stand.Stuck = null; th.Start(); var since = Stopwatch.StartNew(); int most = a.Length > 5 ? int.Parse(a[5]) * 1000 : 6000;
                    while (!th.Join(5) && Stand.Stuck == null && since.ElapsedMilliseconds < most) { }
                    if (Stand.Stuck != null)
                    {
                        eng++; stuck = true;
                        if (a.Length > 4) { File.AppendAllText(a[4] + ".eng", t.Name + "." + m.Name + "\n"); File.AppendAllText(a[4] + ".why", t.Name + "." + m.Name + "|" + Stand.Stuck + "\n"); }
                        break;
                    }
                    while (ex is TargetInvocationException && ex.InnerException != null) ex = ex.InnerException;
                    if (!done) { slow++; slowOnce.Add(t.Name); if (a.Length > 4) File.AppendAllText(a[4] + ".slow", t.Name + "." + m.Name + "\n"); bad.Add($"SLOW {t.Name}.{m.Name}"); }
                    else if (ex == null || ex.GetType().Name == "SuccessException") { pass++; if (a.Length > 4) File.AppendAllText(a[4] + ".ok", t.Name + "." + m.Name + "\n"); }
                    else if (ex.GetType().Name is "IgnoreException" or "InconclusiveException") skip++;
                    else if (Engine(ex)) { eng++; if (a.Length > 4) { File.AppendAllText(a[4] + ".eng", t.Name + "." + m.Name + "\n"); File.AppendAllText(a[4] + ".why", t.Name + "." + m.Name + "|" + Asked(ex) + "\n"); } }
                    // A test stopped halfway leaves what it changed: one that fails after it is asked again in a process of its own.
                    else if (stuck) { if (a.Length > 4) File.AppendAllText(a[4] + ".again", t.Name + "." + m.Name + "\n"); break; }
                    else { fail++; if (a.Length > 4) File.AppendAllText(a[4] + ".fail", $"{t.Name}.{m.Name}|{ex.GetType().Name}|{ex.Message.Trim().Replace("\r", "").Replace("\n", " / ")}\n"); bad.Add($"FAIL {t.Name}.{m.Name}: {ex.GetType().Name}: {ex.Message.Trim().Split('\n')[0]}"); }
                }
            }
            // Every test it has ran here and passed: nothing of it is owed to the editor. (Its name, and how many cases.)
            if (pass - p0 == n && n > 0 && !short_) { whole.Add(t.Name); if (a.Length > 4) File.AppendAllText(a[4] + ".whole", t.Name + "|" + n + "\n"); }
        }
        Console.WriteLine($"passed {pass}, needs the engine {eng}, failed {fail}, skipped {skip}, slow {slow}, not reached {left}; {all.Elapsed.TotalSeconds:0.0} s; classes that ran whole and green {whole.Count}");
        foreach (var b in bad.Take(only != null ? 200 : 45)) Console.WriteLine(b.Length > 230 ? b.Substring(0, 230) : b);
        
        return fail > 0 ? 1 : 0;
    }
}
