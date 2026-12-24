// Purpose: run in the open editor by `offline_tests.py --golden`: asks the engine the sums offline/Engine.cs stands in for.
using System; using System.Collections.Generic; using System.Globalization; using System.Linq; using System.Reflection; using System.Text; using UnityEngine;
var F = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static; var rng = new System.Random(7); var sb = new StringBuilder();
string N(params float[] v) => string.Join(" ", v.Select(x => x.ToString("R", CultureInfo.InvariantCulture)));
float R(float s) => (float)(rng.NextDouble() * 2 - 1) * s; Vector3 V(float s) => new Vector3(R(s), R(s), R(s)); Quaternion Q() => new Quaternion(R(1), R(1), R(1), R(1)).normalized;
float[] Flat(object o) => o is Vector3 v ? new[] { v.x, v.y, v.z } : o is Quaternion q ? new[] { q.x, q.y, q.z, q.w } : new[] { (float)o };
void Ask(Type t, string name, params object[] a) { var m = t.GetMethods(F).First(x => x.Name == name && x.GetParameters().Length == a.Length); var r = m.Invoke(null, a.ToArray()); sb.Append(name + "|" + N(a.SelectMany(Flat).ToArray()) + "|" + N(Flat(r)) + "\n"); }
var quat = typeof(Quaternion); var six = new[] { Vector3.right, Vector3.up, Vector3.forward, Vector3.left, Vector3.down, Vector3.back };
for (int i = 0; i < 30; i++)
{
    Ask(quat, "Internal_FromEulerRad", V(7)); Ask(quat, "Internal_ToEulerRad", Q()); Ask(quat, "Internal_AngleAxis", R(400), V(3)); Ask(quat, "Internal_Inverse", Q());
    foreach (var n in new[] { "Internal_Slerp", "Internal_SlerpUnclamped", "Internal_Lerp", "Internal_LerpUnclamped" }) { Ask(quat, n, Q(), Q(), R(1.6f)); var q = Q(); Ask(quat, n, q, q * Quaternion.Euler(V(12)), R(1.2f)); }
    Ask(quat, "Internal_FromToRotation", V(4), V(4)); Ask(quat, "Internal_LookRotation", V(4), Vector3.up); Ask(quat, "Internal_LookRotation", V(4), V(2));
    Ask(typeof(Mathf), "PerlinNoise", R(300), R(300)); Ask(typeof(Mathf), "GammaToLinearSpace", R(1.5f)); Ask(typeof(Mathf), "LinearToGammaSpace", R(1.5f));
}
foreach (var a in six) foreach (var b in six) { Ask(quat, "Internal_FromToRotation", a, b); Ask(quat, "Internal_LookRotation", a, b); }
foreach (var x in new[] { 90f, -90f, 89.5f, -89.5f, 180f, 270f }) foreach (var y in new[] { 0f, 40f, 200f }) { Ask(quat, "Internal_FromEulerRad", new Vector3(x, y, 25f) * Mathf.Deg2Rad); Ask(quat, "Internal_ToEulerRad", Quaternion.Euler(x, y, 0f)); Ask(quat, "Internal_ToEulerRad", Quaternion.Euler(x, y, 25f)); }
Ask(quat, "Internal_AngleAxis", 40f, Vector3.zero); foreach (var v in new[] { 0f, 0.002f, 0.04f, 0.5f, 1f, 2f }) { Ask(typeof(Mathf), "GammaToLinearSpace", v); Ask(typeof(Mathf), "LinearToGammaSpace", v); }
foreach (var s in new[] { "", "Speed", "SwingRight", "Base Layer.Walk", "naïve" }) sb.Append("StringToHash|" + s + "|" + Animator.StringToHash(s) + "\n");
return sb.ToString();
