// Purpose: With KIT_TEST_MEMLOG set, logs each EditMode test's time and the editor's memory after it to a CSV, to find the tests that bloat it.
using System;
using System.IO;
using NUnit.Framework.Interfaces;
using UnityEngine.Profiling;
using UnityEngine.TestRunner;
#if UNITY_EDITOR_WIN
using System.Runtime.InteropServices;
#endif

[assembly: TestRunCallback(typeof(KitTools.Tests.TestMemoryLog))]

namespace KitTools.Tests
{
    /// <summary>
    /// A whole EditMode run can grow the editor past the machine's RAM, which is then paged to the SSD (slow, and wear). Off unless
    /// the environment variable KIT_TEST_MEMLOG names a CSV file; then one row per test: its name, seconds, the process's private
    /// memory, Unity's native reserved and allocated memory, the managed heap, and how many textures and meshes are loaded. The
    /// rows that jump are the tests that leak or load too much. Unity's own run callback is used, since its runner ignores NUnit's
    /// assembly-wide test actions. Needs the EditMode test assembly to reference UnityEngine.TestRunner (the default).
    /// </summary>
    public sealed class TestMemoryLog : ITestRunCallback
    {
        private static readonly string LogFile = Environment.GetEnvironmentVariable("KIT_TEST_MEMLOG");

        public void RunStarted(ITest testsToRun)
        {
            if (string.IsNullOrEmpty(LogFile)) return;
            Write("test,seconds,private_mb,native_reserved_mb,native_allocated_mb,mono_heap_mb,managed_mb,textures,meshes");
            Row("(start)", 0);
        }

        public void RunFinished(ITestResult testResults) { }

        public void TestStarted(ITest test) { }

        public void TestFinished(ITestResult result)
        {
            if (string.IsNullOrEmpty(LogFile) || result.Test.IsSuite) return;
            Row(result.Test.FullName, result.Duration);
        }

        private static void Row(string name, double seconds)
        {
            const double Mb = 1024.0 * 1024.0;
            long priv = PrivateBytes();
            int textures = UnityEngine.Resources.FindObjectsOfTypeAll<UnityEngine.Texture>().Length;
            int meshes = UnityEngine.Resources.FindObjectsOfTypeAll<UnityEngine.Mesh>().Length;
            Write(string.Format(System.Globalization.CultureInfo.InvariantCulture, "\"{0}\",{1:F3},{2:F0},{3:F0},{4:F0},{5:F0},{6:F0},{7},{8}",
                name.Replace("\"", "'"), seconds, priv / Mb, Profiler.GetTotalReservedMemoryLong() / Mb,
                Profiler.GetTotalAllocatedMemoryLong() / Mb, Profiler.GetMonoHeapSizeLong() / Mb, GC.GetTotalMemory(false) / Mb, textures, meshes));
        }

#if UNITY_EDITOR_WIN
        /// <summary>The process's private bytes as Windows counts them (Mono's Process.PrivateMemorySize64 can read 0 there).</summary>
        private static long PrivateBytes()
        {
            try
            {
                var counters = new MemoryCounters { cb = (uint)Marshal.SizeOf(typeof(MemoryCounters)) };
                return GetProcessMemoryInfo(GetCurrentProcess(), ref counters, counters.cb) ? (long)counters.PrivateUsage : 0;
            }
            catch (Exception) { return 0; }
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct MemoryCounters
        {
            public uint cb, PageFaultCount;
            public UIntPtr PeakWorkingSetSize, WorkingSetSize, QuotaPeakPagedPoolUsage, QuotaPagedPoolUsage,
                QuotaPeakNonPagedPoolUsage, QuotaNonPagedPoolUsage, PagefileUsage, PeakPagefileUsage, PrivateUsage;
        }

        [DllImport("kernel32.dll")] private static extern IntPtr GetCurrentProcess();
        [DllImport("psapi.dll", SetLastError = true)] private static extern bool GetProcessMemoryInfo(IntPtr process, ref MemoryCounters counters, uint size);
#else
        private static long PrivateBytes()
        {
            try { return System.Diagnostics.Process.GetCurrentProcess().PrivateMemorySize64; }
            catch (Exception) { return 0; }
        }
#endif

        private static void Write(string line)
        {
            try { File.AppendAllText(LogFile, line + "\n"); }
            catch (IOException) { }
        }
    }
}
