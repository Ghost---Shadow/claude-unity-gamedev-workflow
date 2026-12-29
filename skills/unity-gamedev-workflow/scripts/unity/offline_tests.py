#!/usr/bin/env python3
"""
tools/unity/offline_tests.py [Class ...] [--no-compile] [--forget] [--learn]
Runs the EditMode tests that need no Unity engine without the editor, in about a minute: it compiles (compile_check.py --tests --force,
which only reads the project, so the editor may be open) and then calls the test methods from a small .NET program (offline/Offline.cs).
With no names it runs every class whose file names no engine object; with names, those classes. A test that turns out to call the engine
is stopped and put on a list (kit-offline-<project>/engine.txt in the temp folder), left out from then on and counted as "needs
the editor", never as passed. A class with a test over 6 s goes on slow.txt the same way and runs only when named.
On Unity 7 a few engine calls that are only sums or settings (rotations, noise, PlayerPrefs, Animator.StringToHash, the language) are
answered by offline/Engine.cs. Every run first checks its sums against answers a real editor gave (offline/engine_golden.txt) and stops
if one differs; --golden asks the open editor again (after a Unity upgrade, or for a new sum: add it to offline/golden.cs too).
--why counts which engine calls stopped the tests, most first: one call answered here can free many tests.
A class found slow is run once more by itself and goes on slow.txt only if it's slow alone too (a busy machine isn't the test's
fault). A git worktree's first run starts from the main checkout's lists, not from nothing.
--learn tries every EditMode class, whatever its file names, and remembers the ones that run whole (whole.txt); from then on the plain run
tries them all too. With names, a class every test of which ran and passed is said to be "WHOLE". --forget empties the lists; with class names, only what's known of those (a test freed from the
engine is tried again only after it). A class named that doesn't exist fails the run.
This doesn't stand in for the queue's test runs: setup is run per test, [UnityTest] and [TestCaseSource] are left out ([Values] and [Range]
run), and "needs the editor" is still owed. Ends "OFFLINE OK" or "OFFLINE FAILED" (exit 1).
Settings: those of compile_check.py (UNITY_EXE, KIT_ASSEMBLY_PREFIX, KIT_TESTS_DIR...), and KIT_OFFLINE_NEEDS_EDITOR: tests (Class.Method,
separated by ;) that fail outside the editor for want of it, not for a fault.
"""
import argparse
import collections
import concurrent.futures
import ctypes
import glob
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

import compile_check

BUILT = compile_check.OUT
OUT = os.path.join(tempfile.gettempdir(), os.path.basename(BUILT).replace("kit-compile-", "kit-offline-"))
ENGINE = os.path.join(OUT, "engine.txt")
SLOW = os.path.join(OUT, "slow.txt")
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "offline")
GOLDEN = os.path.join(HERE, "engine_golden.txt")
WHOLE = os.path.join(OUT, "whole.txt")
TESTS = os.path.join(compile_check.PROJECT, "Assets", *compile_check.TESTS_DIR.split("/"), "EditMode")
SHARDS, SECONDS = 4, 100
ALONE = 20  # a class that takes longer than this by itself (s, the start of .NET included) is left to be named
EDITOR = set(compile_check.kitconfig.get_list("KIT_OFFLINE_NEEDS_EDITOR") or [])
NEEDS = re.compile(r"GameObject|AddComponent|Resources\.Load|AssetDatabase|ScriptableObject|SceneManager|Terrain\b|new Mesh|Material\b|"
                   r"Physics\.|LogAssert|Texture2D|Application\.|Shader\.|UnityEditor|JsonUtility|PlayerPrefs|Object\.")


def lines(path):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8", errors="replace") as f:
        return {line.rstrip("\n") for line in f if line.strip()}


def write(path, said):
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(said)))


def start_from_main():
    """A worktree with no lists of its own takes a copy of the main checkout's: finding them afresh costs every builder a long run."""
    main_lists = os.path.join(tempfile.gettempdir(), "kit-offline-" + compile_check.SAFE_NAME)
    names = [os.path.basename(p) for p in (ENGINE, SLOW, WHOLE)]
    if os.path.normcase(main_lists) == os.path.normcase(OUT) or any(os.path.exists(os.path.join(OUT, n)) for n in names):
        return
    took = [shutil.copy(os.path.join(main_lists, n), OUT) for n in names if os.path.exists(os.path.join(main_lists, n))]
    if took:
        print("the lists of what needs the engine: a copy of the main checkout's")


def declared_classes():
    """Every class named in an EditMode test file."""
    found = set()
    for folder, _, files in os.walk(TESTS):
        for name in files:
            if name.endswith(".cs"):
                with open(os.path.join(folder, name), encoding="utf-8-sig", errors="replace") as f:
                    found.update(re.findall(r"\bclass (\w+)", f.read()))
    return found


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
    r = subprocess.run([dotnet, csc, "-nologo", "-langversion:latest", "-warn:0", "-unsafe", "-out:" + os.path.join(OUT, "Offline.dll")]
                       + ["-r:" + f for f in refs] + [os.path.join(HERE, "Offline.cs"), os.path.join(HERE, "Engine.cs")],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit("OFFLINE FAILED: the runner didn't compile\n" + r.stdout[-2000:])
    shutil.copy(GOLDEN, OUT)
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
    crashed, rounds = set(), 0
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
        if "STAND-INS WRONG" in r.stdout:
            sys.exit("OFFLINE FAILED: " + r.stdout[:6000])
        if "passed " in r.stdout:
            settled = lines(key + ".ok") | lines(key + ".eng") | {x.split("|")[0] for x in lines(key + ".fail")}
            rounds += 1
            if lines(key + ".again") - settled and rounds < 4:  # failed after another was stopped halfway: again, with those left out
                continue
            return "done", crashed
        with open(key + ".now", encoding="utf-8") as f:
            crashed.add(f.read().split("\n")[-2])
        frames = [x.strip()[3:].split("(")[0] for x in r.stderr.split("\n") if x.strip().startswith("at ")]
        with open(key + ".died", "a", encoding="utf-8") as f:  # .NET says on its way down what it was calling
            f.write("|".join([f"died {len(crashed)}", next((x for x in frames if x.startswith("Unity") and not re.search(r"Bindings|cctor", x)), "(nothing said)"),
                              next((x for x in frames if x.startswith(compile_check.PREFIX)), "-")]) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("classes", nargs="*")
    parser.add_argument("--no-compile", action="store_true")
    parser.add_argument("--forget", action="store_true")
    parser.add_argument("--learn", action="store_true", help="tries every EditMode class, whatever it names, and remembers what each needs")
    parser.add_argument("--seconds", type=int, default=0)
    parser.add_argument("--why", action="store_true", help="counts what the tests that needed the engine asked it for, trying again those known to need it")
    parser.add_argument("--golden", action="store_true", help="asks the open editor again for the answers offline/Engine.cs is checked against")
    args = parser.parse_args()
    if args.golden:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "service"))
        import serve
        said = serve.unquote(serve.Bridge(*serve.editor()).eval(io.open(os.path.join(HERE, "golden.cs"), encoding="utf-8").read().split("\n", 1)[1], timeout=60))
        said = said.replace("\\n", "\n")
        if said.count("|") < 800:
            sys.exit("OFFLINE FAILED: the editor's answer isn't one: " + said[:600])
        with io.open(GOLDEN, "w", encoding="utf-8", newline="\n") as f:
            f.write(said)
        sys.exit(print(said.count("\n"), "answers written to", GOLDEN))
    os.makedirs(OUT, exist_ok=True)
    start_from_main()
    if args.forget:  # emptied, not removed: a worktree with no lists would take the main one's again
        for known in (ENGINE, SLOW, WHOLE):
            write(known, {x for x in lines(known) if args.classes and re.split(r"[.|]", x)[0] not in args.classes})
    if not args.no_compile and subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "compile_check.py"), "--tests", "--force", "--no-lint"]).returncode:
        sys.exit("OFFLINE FAILED: it doesn't compile")  # --no-lint above: a rule's fault is no reason to run no test
    # Without the last compile's own assemblies the tests would run against Unity's old ones, and every new type's test would be
    # remembered as needing the editor.
    missing = [n for n in ("Runtime", "Editor", "EditModeTests") if not os.path.exists(os.path.join(BUILT, f"{compile_check.PREFIX}.{n}.dll"))]
    if missing:
        sys.exit("OFFLINE FAILED: the last compile left no " + ", ".join(missing) + ": run it without --no-compile")
    for old in glob.glob(os.path.join(OUT, "shard*")):
        os.remove(old)
    if os.name == "nt":
        ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002)  # inherited: a crash ends its process at once, with no report
    dotnet = prepare()
    os.environ["KIT_OFFLINE_PREFIX"] = compile_check.PREFIX  # whose stack frames are the project's own
    # A class with a test over the quick limit (they build a whole world) is left out of the quick run and run when it's named.
    known_slow, engine = lines(SLOW), set() if args.why else lines(ENGINE)
    learnt = {x.split("|")[0] for x in lines(WHOLE)}
    gone = sorted(set(args.classes) - declared_classes())
    if gone:  # a deleted or misspelt class would otherwise end OFFLINE OK with nothing said
        sys.exit("OFFLINE FAILED: no such EditMode test class: " + " ".join(gone))
    classes = args.classes or sorted((set(candidates(args.learn or bool(learnt))) | learnt) - known_slow)
    seconds = args.seconds or (420 if args.learn else SECONDS)
    start = time.time()
    with concurrent.futures.ThreadPoolExecutor(SHARDS) as pool:
        ends = list(pool.map(lambda i: shard(dotnet, i, classes[i::SHARDS], engine, start + seconds, 95 if args.classes else 6),
                             range(min(SHARDS, len(classes)))))  # a part with no class would run them all
    found = lambda end: set().union(*(lines(p) for p in glob.glob(os.path.join(OUT, "shard?" + end))))
    # Failing for want of the editor, which only what they say tells: no log scope, no assets to look through, no HDRP tools loaded.
    wants = {x for x in found(".fail") if re.search(r"No log scope is available|_BindingsFunctionPointers' threw|No render pipeline's editor tools", x) or x.split("|")[0] in EDITOR}
    failed = found(".fail") - wants
    failed |= {x + "|not settled|it failed after another test was stopped halfway, and wasn't asked again" for x in
               found(".again") - found(".ok") - found(".eng") - {x.split("|")[0] for x in found(".fail")}}
    passed = found(".ok") - {x.split("|")[0] for x in found(".fail")}
    engine |= {x.split("|")[0] for x in wants}
    engine |= found(".eng").union(*(c for _, c in ends))
    if args.why:
        engine |= lines(ENGINE) - passed  # those not reached this time are still known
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
    again = 0
    if not args.classes:
        for name in sorted({x.split(".")[0] for x in slow}):  # alone before it's believed
            began = time.time()
            alone = subprocess.run([sys.executable, os.path.abspath(__file__), name, "--no-compile"], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
            took = time.time() - began
            again += alone.returncode != 0 and "FAIL " in alone.stdout
            print(f"{name} by itself, {took:.0f} s: " + "; ".join(x[:240] for x in alone.stdout.splitlines()
                  if x.startswith("FAIL ") or " passed, " in x and " failed, " in x))
            if took > ALONE:
                known_slow.add(name)
        write(SLOW, known_slow)
        if known_slow:
            print("left out, slow (name them to run them): " + " ".join(sorted(known_slow)))
    stopped = sum(end != "done" for end, _ in ends)
    print(f"{len(passed)} test methods passed, {len(failed)} failed, {len(owed)} need the editor, in {time.time() - start:.0f} s"
          + (f"; {stopped} of {len(ends)} parts ran out of time: run it again, it goes on from what it learned" if stopped else ""))
    if args.why:
        asked = [x.split("|") for x in list(found(".why")) + [y for q in glob.glob(os.path.join(OUT, "shard?.died")) for y in lines(q)]]
        died = set().union(*(c for _, c in ends))
        for title, i in (("asked the engine for", 1), ("from", 2)):
            print(f"-- {title} (tests, most first)")
            for what, n in collections.Counter(x[i] for x in asked if len(x) > i).most_common(40):
                print(f"{n:5}  {what[:150]}")
        print(f"-- {len(died)} brought the process down")
        for x in sorted(died)[:40]:
            print("       " + x)
    if not passed and not failed and not owed:
        sys.exit("OFFLINE FAILED: nothing ran")
    if again:
        sys.exit("OFFLINE FAILED: a slow class failed when run by itself")
    print("OFFLINE FAILED" if failed else "OFFLINE NOT FINISHED" if stopped else "OFFLINE OK")
    sys.exit(1 if failed or stopped else 0)


if __name__ == "__main__":
    main()
