#!/usr/bin/env python3
"""
tools/unity/offline_tests.py [Class ...] [--no-compile] [--forget] [--learn]
Runs the EditMode tests that need no Unity engine without the editor, in about a minute: it compiles (compile_check.py --tests --force,
which only reads the project, so the editor may be open) and then calls the test methods from a small .NET program (offline/Offline.cs).
With no names it runs every class whose file names no engine object; with names, those classes. A test that turns out to call the engine
kills its process: it is put on a list (kit-offline-<project>/engine.txt in the temp folder), left out from then on and counted as "needs
the editor", never as passed. A class with a test over 6 s goes on slow.txt the same way and runs only when named.
--learn tries every EditMode class, whatever its file names, and remembers the ones that run whole (whole.txt); from then on the plain run
tries them all too. With names, a class every test of which ran and passed is said to be "WHOLE". --forget empties the lists.
This doesn't stand in for the queue's test runs: setup is run per test, [UnityTest] and [TestCaseSource] are left out ([Values] and [Range]
run), and "needs the editor" is still owed. Ends "OFFLINE OK" or "OFFLINE FAILED" (exit 1).
Settings: those of compile_check.py (UNITY_EXE, KIT_ASSEMBLY_PREFIX, KIT_TESTS_DIR...), and KIT_OFFLINE_NEEDS_EDITOR: tests (Class.Method,
separated by ;) that fail outside the editor for want of it, not for a fault.
"""
import argparse
import concurrent.futures
import ctypes
import glob
import os
import re
import subprocess
import sys
import tempfile
import time

import compile_check

BUILT = compile_check.OUT
OUT = os.path.join(tempfile.gettempdir(), os.path.basename(BUILT).replace("kit-compile-", "kit-offline-"))
ENGINE = os.path.join(OUT, "engine.txt")
SLOW = os.path.join(OUT, "slow.txt")
WHOLE = os.path.join(OUT, "whole.txt")
TESTS = os.path.join(compile_check.PROJECT, "Assets", *compile_check.TESTS_DIR.split("/"), "EditMode")
SHARDS, SECONDS = 4, 100
EDITOR = set(compile_check.kitconfig.get_list("KIT_OFFLINE_NEEDS_EDITOR") or [])
NEEDS = re.compile(r"GameObject|AddComponent|Resources\.Load|AssetDatabase|ScriptableObject|SceneManager|Terrain\b|new Mesh|Material\b|"
                   r"Physics\.|LogAssert|Texture2D|Application\.|Shader\.|UnityEditor|JsonUtility|PlayerPrefs|Object\.")


def lines(path):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8", errors="replace") as f:
        return {line.rstrip("\n") for line in f if line.strip()}


def candidates(every=False):
    found = []
    for folder, _, files in os.walk(TESTS):
        for name in files:
            if name.endswith(".cs"):
                with open(os.path.join(folder, name), encoding="utf-8-sig", errors="replace") as f:
                    code = re.sub(r"//.*", "", f.read())
                if re.search(r"\[(Test|TestCase)\b", code) and (every or not NEEDS.search(code)):
                    found += re.findall(r"\bclass (\w+)", code)
    return sorted(found)


def prepare():
    """Compiles the runner and lists where each assembly is; the dotnet to run it with."""
    sdk = compile_check.dotnet_sdk_dir()
    dotnet = os.path.join(sdk, "dotnet.exe")
    csc = sorted(glob.glob(os.path.join(sdk, "sdk", "*", "Roslyn", "bincore", "csc.dll")))[-1]
    framework = sorted(glob.glob(os.path.join(sdk, "shared", "Microsoft.NETCore.App", "*")))[-1]
    refs = [f for f in glob.glob(os.path.join(framework, "*.dll"))
            if re.match(r"(System|mscorlib|netstandard|Microsoft\.Win32)", os.path.basename(f)) and "Native" not in f]
    r = subprocess.run([dotnet, csc, "-nologo", "-langversion:latest", "-warn:0", "-out:" + os.path.join(OUT, "Offline.dll")]
                       + ["-r:" + f for f in refs] + [os.path.join(os.path.dirname(os.path.abspath(__file__)), "offline", "Offline.cs")],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit("OFFLINE FAILED: the runner didn't compile\n" + r.stdout[-2000:])
    version = os.path.basename(framework)
    with open(os.path.join(OUT, "Offline.runtimeconfig.json"), "w") as f:
        f.write('{"runtimeOptions":{"tfm":"net%s","framework":{"name":"Microsoft.NETCore.App","version":"%s"}}}'
                % (".".join(version.split(".")[:2]), version))
    project = compile_check.RSP_PROJECT or compile_check.PROJECT
    where = glob.glob(os.path.join(BUILT, "*.dll")) + glob.glob(os.path.join(project, "Library", "ScriptAssemblies", "*.dll"))
    for rsp in glob.glob(os.path.join(BUILT, compile_check.PREFIX + ".E*.rsp")) + glob.glob(os.path.join(BUILT, compile_check.RUNTIME + ".dll.rsp")):
        for line in lines(rsp):
            m = re.match(r'[-/]r(?:eference)?:"?([^"]+)"?', line.strip())
            if m and not re.search(r"[\\/]ref[\\/]|\.ref\.dll|NetStandard|DotNetSdk", m.group(1)):
                where.append(os.path.join(project, m.group(1)))
    with open(os.path.join(OUT, "refs.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(where))
    return dotnet


def shard(dotnet, i, classes, engine, end, each):
    """Runs its classes to the end, starting again past each test that brings the process down. (the runner's last line, or why it stopped)"""
    key = os.path.join(OUT, f"shard{i}")
    crashed = set()
    while True:
        done = lines(key + ".ok") | lines(key + ".eng") | lines(key + ".slow") | {x.split("|")[0] for x in lines(key + ".fail")}
        with open(key, "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(done | engine | crashed)))
        left = end - time.time()
        if left < 3:
            return "out of time", crashed
        try:
            r = subprocess.run([dotnet, os.path.join(OUT, "Offline.dll"), os.path.join(BUILT, compile_check.PREFIX + ".EditModeTests.dll"),
                                os.path.join(OUT, "refs.txt"), ";".join(classes), str(int(left)), key, str(each)], cwd=compile_check.PROJECT,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=left)
        except subprocess.TimeoutExpired:
            return "out of time", crashed
        if "passed " in r.stdout:
            return "done", crashed
        with open(key + ".now", encoding="utf-8") as f:
            crashed.add(f.read().split("\n")[-2])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("classes", nargs="*")
    parser.add_argument("--no-compile", action="store_true")
    parser.add_argument("--forget", action="store_true")
    parser.add_argument("--learn", action="store_true", help="tries every EditMode class, whatever it names, and remembers what each needs")
    parser.add_argument("--seconds", type=int, default=0)
    args = parser.parse_args()
    os.makedirs(OUT, exist_ok=True)
    for known in (ENGINE, SLOW, WHOLE):
        if args.forget and os.path.exists(known):
            os.remove(known)
    if not args.no_compile and subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "compile_check.py"), "--tests", "--force"]).returncode:
        sys.exit("OFFLINE FAILED: it doesn't compile")
    for old in glob.glob(os.path.join(OUT, "shard*")):
        os.remove(old)
    if os.name == "nt":
        ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002)  # inherited: a crash ends its process at once, with no report
    dotnet = prepare()
    # A class with a test over the quick limit (they build a whole world) is left out of the quick run and run when it's named.
    known_slow, engine = lines(SLOW), lines(ENGINE)
    learnt = {x.split("|")[0] for x in lines(WHOLE)}
    classes = args.classes or sorted((set(candidates(args.learn or bool(learnt))) | learnt) - known_slow)
    seconds = args.seconds or (420 if args.learn else SECONDS)
    start = time.time()
    with concurrent.futures.ThreadPoolExecutor(SHARDS) as pool:
        ends = list(pool.map(lambda i: shard(dotnet, i, classes[i::SHARDS], engine, start + seconds, 95 if args.classes else 6),
                             range(min(SHARDS, len(classes)))))  # a part with no class would run them all
    found = lambda end: set().union(*(lines(p) for p in glob.glob(os.path.join(OUT, "shard?" + end))))
    # Failing for want of the editor, which only what they say tells: no log scope, no assets to look through, no HDRP tools loaded.
    wants = {x for x in found(".fail") if re.search(r"No log scope is available|No render pipeline's editor tools", x) or x.split("|")[0] in EDITOR}
    failed = found(".fail") - wants
    passed = found(".ok") - {x.split("|")[0] for x in found(".fail")}
    engine |= {x.split("|")[0] for x in wants}
    engine |= found(".eng").union(*(c for _, c in ends))
    with open(ENGINE, "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(engine)))
    # The classes with nothing left for the editor: what a request for them can be answered with at once (service/serve.py).
    whole = {x.split("|")[0]: x for x in lines(WHOLE) if x.split("|")[0] not in set(classes)}
    whole.update({x.split("|")[0]: x for x in found(".whole")})
    with open(WHOLE, "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(whole.values())))
    names = set(classes)
    owed = {x for x in engine if x.split(".")[0] in names}
    for line in sorted(failed):
        print("FAIL " + line[:240])
    if args.classes:
        for name in sorted(names & set(whole)):
            print(f"WHOLE {name}: {whole[name].split('|')[1]} passed, nothing owed to the editor")
        for line in sorted(owed):
            print("needs the editor: " + line)
    slow = found(".slow")
    for line in sorted(slow):
        print("not finished (slow): " + line)
    if not args.classes:
        with open(SLOW, "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(known_slow | {x.split(".")[0] for x in slow})))
        if known_slow:
            print("left out, slow (name them to run them): " + " ".join(sorted(known_slow)))
    stopped = sum(end != "done" for end, _ in ends)
    print(f"{len(passed)} test methods passed, {len(failed)} failed, {len(owed)} need the editor, in {time.time() - start:.0f} s"
          + (f"; {stopped} of {len(ends)} parts ran out of time: run it again, it goes on from what it learned" if stopped else ""))
    if not passed and not failed and not owed:
        sys.exit("OFFLINE FAILED: nothing ran")
    print("OFFLINE FAILED" if failed else "OFFLINE NOT FINISHED" if stopped else "OFFLINE OK")
    sys.exit(1 if failed or stopped else 0)


if __name__ == "__main__":
    main()
