#!/usr/bin/env python3
"""
tools/unity/compile_check.py [--tests] [--warnings] [--only <text>] [--rsp-project <other project>] [--force] [--no-lint]
Compiles the project's scripts with Unity's own compiler (Roslyn from the editor's DotNetSdk), without running Unity.
EDITOR CLOSED ONLY: with the editor open on this project, compile through it (AssetDatabase.Refresh over the bridge, then read the
console; references/unity-editor-workflow.md section 2): a second compiler beside it costs minutes of RAM and SSD. It refuses when
<project>/Temp/UnityLockfile exists (the editor or a batch run has the project open) unless --force. A git worktree the editor is
not on has no lockfile: use it there with --rsp-project (the main checkout's project, whose Library holds Unity's last compile).
It takes the options from Unity's last compile (Library/Bee/.../*.rsp) and
every .cs under Assets/<KIT_RUNTIME_DIR> as it stands now, so new files count.
--rsp-project (same as KIT_RSP_PROJECT) takes the options from another checkout's Library.
--tests compiles the EditMode and PlayMode tests and the editor scripts too, against what it just built. --only keeps errors
whose path has that text, for working beside someone else's half-finished file. --warnings prints every warning in Assets/ too
(each file:line once; the packages' are left out) and fails on any: keep the editor's console clean. Runs one at a time: a lock
queues the rest (a machine can power off under load). After the compile it runs the rules on the code's text (lint/lint.py) and
fails on a fault; --no-lint leaves them out. A git worktree builds into a temp folder of its own, so builders don't overwrite
each other's assemblies. Prints the errors and "COMPILE OK" or "COMPILE FAILED".
Unity must have compiled the project once (the .rsp files come from that compile).

Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
  UNITY_EXE              the Unity editor binary; the DotNetSdk is found next to it (Data/DotNetSdk, or ../DotNetSdk on macOS).
                         REQUIRED, no default.
  UNITY_PROJECT          the Unity project folder          default found from ProjectSettings/ProjectVersion.txt
  KIT_PROJECT_NAME       default the project folder's name  KIT_ASSEMBLY_PREFIX  default KIT_PROJECT_NAME
                         assemblies are <prefix>.Runtime, <prefix>.Editor, <prefix>.EditModeTests, <prefix>.PlayModeTests
  KIT_RUNTIME_DIR        runtime code folder under Assets   default Scripts        (editor scripts: <it>/Editor)
  KIT_TESTS_DIR          tests folder under Assets          default Tests           (<it>/EditMode and <it>/PlayMode)
  KIT_EXTRA_ASSEMBLIES   ','-separated extra assemblies built on their own first, e.g. a render pipeline's code; each entry is
                         Name=Folder[|package[|DEFINE]]: Folder is under Assets (its editor half is Folder/Editor, built as
                         Name.Editor); the entry is built only when `package` is in Packages/manifest.json (omit it to always
                         build); the runtime then references it and gets -define:DEFINE.   default none (no extra assemblies)
  KIT_RSP_PROJECT        another checkout's Unity project whose Library has Unity's last compile (a git worktree has none
                         of its own): its options and references, with this checkout's sources.   default unset
  KIT_COMPILE_LOCK_WAIT_S   how long to queue for the lock                      default 1500
  KIT_COMPILE_LOCK_STALE_S  a lock older than this is a dead run's              default 600
  KIT_COMPILE_TIMEOUT_S     one compiler run                                    default 900
"""
import argparse
import glob
import os
import re
import subprocess
import sys
import tempfile
import time

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PROJECT = kitconfig.find_unity_project(REPO)
if not PROJECT:
    sys.exit("COMPILE FAILED: no Unity project found: set UNITY_PROJECT (a folder holding ProjectSettings/ProjectVersion.txt).")
NAME = kitconfig.get("KIT_PROJECT_NAME") or os.path.basename(os.path.normpath(PROJECT))
PREFIX = kitconfig.get("KIT_ASSEMBLY_PREFIX") or NAME
RUNTIME_DIR = kitconfig.get("KIT_RUNTIME_DIR", "Scripts").strip("/\\")
TESTS_DIR = kitconfig.get("KIT_TESTS_DIR", "Tests").strip("/\\")
RSP_PROJECT = kitconfig.get("KIT_RSP_PROJECT")
LOCK = os.path.join(tempfile.gettempdir(), "kit-compile.lock")
WAIT = kitconfig.get_int("KIT_COMPILE_LOCK_WAIT_S", 1500)
STALE = kitconfig.get_int("KIT_COMPILE_LOCK_STALE_S", 600)
COMPILE_TIMEOUT = kitconfig.get_int("KIT_COMPILE_TIMEOUT_S", 900)
LOCK_POLL_S = 4
MAX_ERRORS_SHOWN = 40
MAX_WARNINGS_SHOWN = 200
RUNTIME = PREFIX + ".Runtime"
EDITOR = PREFIX + ".Editor"
SAFE_NAME = re.sub(r"[^A-Za-z0-9_.-]", "_", NAME)
# In a linked worktree .git is a file: its builds go in a folder of their own. offline_tests.py reads what is built here.
WORKTREE = "@" + os.path.basename(REPO) if os.path.isfile(os.path.join(REPO, ".git")) else ""
OUT = os.path.join(tempfile.gettempdir(), "kit-compile-" + SAFE_NAME + WORKTREE)


def dotnet_sdk_dir():
    exe = kitconfig.get("UNITY_EXE")
    if not exe:
        sys.exit("COMPILE FAILED: set UNITY_EXE (the Unity editor binary): the compiler is the editor's own DotNetSdk.")
    base = os.path.dirname(os.path.abspath(exe))
    for candidate in (os.path.join(base, "Data", "DotNetSdk"), os.path.join(base, "..", "DotNetSdk"), os.path.join(base, "DotNetSdk")):
        if os.path.isdir(candidate):
            return os.path.abspath(candidate)
    sys.exit(f"COMPILE FAILED: no DotNetSdk next to {exe}")


def parse_extras():
    """KIT_EXTRA_ASSEMBLIES -> [(assembly, folder, package or None, define or None)]."""
    out = []
    for entry in (kitconfig.get("KIT_EXTRA_ASSEMBLIES") or "").split(","):
        entry = entry.strip()
        if not entry or "=" not in entry:
            continue
        name, rest = entry.split("=", 1)
        parts = [p.strip() for p in rest.split("|")]
        out.append((name.strip(), parts[0].strip("/\\"), parts[1] if len(parts) > 1 and parts[1] else None,
                    parts[2] if len(parts) > 2 and parts[2] else None))
    return out


EXTRAS = parse_extras()


def drop_reference(asmdef):
    """PROJECT HOOK: return a substring of a `-r:` reference to drop from Unity's last compile when the asmdef (a path under
    Assets, such as "Scripts/<prefix>.Runtime.asmdef") no longer names that assembly, or None. Unity's last compile still lists
    a reference the asmdef has since dropped; the default keeps every reference."""
    return None


def installed(package):
    if not package:
        return True
    with open(os.path.join(PROJECT, "Packages", "manifest.json"), encoding="utf-8") as f:
        return f'"{package}"' in f.read()


def lock():
    end = time.time() + WAIT
    while True:
        try:
            os.mkdir(LOCK)
            return
        except FileExistsError:
            if time.time() - os.path.getmtime(LOCK) > STALE:  # left by something that died
                try:
                    os.rmdir(LOCK)
                except OSError:
                    pass
            if time.time() > end:
                sys.exit("COMPILE FAILED: waited too long for the lock.")
            time.sleep(LOCK_POLL_S)


def template(name, fallback=None):
    """Unity's last compile options for an assembly: Library/Bee/artifacts/<some hash>.dag/<name>.rsp. The hash folder is
    discovered, not named: of the candidates, the newest one built for the editor (it defines UNITY_EDITOR), else the newest."""
    base = RSP_PROJECT or PROJECT
    found = glob.glob(os.path.join(base, "Library", "Bee", "artifacts", "*", name + ".rsp"))
    if not found and fallback:
        # An assembly Unity hasn't compiled yet (a new asmdef): its neighbour's options and references stand in.
        return template(fallback)
    if not found:
        sys.exit(f"No {name}.rsp: Unity hasn't compiled here yet.")
    found.sort(key=os.path.getmtime)

    def for_editor(path):
        with open(path, encoding="utf-8") as f:
            return "-define:UNITY_EDITOR" in f.read()
    editor = [p for p in found if for_editor(p)]
    with open((editor or found)[-1], encoding="utf-8") as f:
        return [line.rstrip("\n") for line in f]


def sources(folder, skip=()):
    out = []
    for path in glob.glob(os.path.join(PROJECT, "Assets", folder, "**", "*.cs"), recursive=True):
        rel = os.path.relpath(path, PROJECT).replace("\\", "/")
        if not any(rel.startswith(s) for s in skip):
            # Whole paths when compiling from another checkout's settings (run from there, its relative references resolve).
            out.append(f'"{path}"' if RSP_PROJECT else f'"{rel}"')
    return out


def build(name, folder, skip, out, refs, extra=(), fallback=None, drop=None):
    keep = []
    for line in template(name, fallback):
        if drop and line.startswith("-r:") and drop in line:
            continue  # a reference the assembly no longer has (Unity's last compile may still list it)
        if line.startswith(("-out:", "-refout:", "/out:", "/refout:")) or line.startswith('"Assets/') or line.startswith('"Assets\\'):
            continue
        for old, new in refs.items():
            if old in line:
                line = '-r:"' + new.replace("\\", "/") + '"'
        if line not in keep:
            keep.append(line)
    # References and defines the template may not have yet (a new asmdef's, before Unity compiles it once).
    keep += [line for line in extra if line not in keep]
    keep.append(f"-out:{out}")
    keep += sources(folder, skip)
    rsp = out + ".rsp"
    with open(rsp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(keep) + "\n")
    sdk = dotnet_sdk_dir()
    dotnet = os.path.join(sdk, "dotnet.exe" if os.name == "nt" else "dotnet")
    # Whichever SDK the editor ships: the newest found.
    found = sorted(glob.glob(os.path.join(sdk, "sdk", "*", "Roslyn", "bincore", "csc.dll")))
    if not found:
        sys.exit(f"COMPILE FAILED: no csc.dll under {sdk}")
    csc = found[-1]
    r = subprocess.run([dotnet, csc, "@" + rsp], cwd=RSP_PROJECT or PROJECT, capture_output=True, text=True, timeout=COMPILE_TIMEOUT)
    return r.stdout + r.stderr


def lint_faults():
    """The rules on the code's text (tools/lint), printed here; none when the folder isn't installed."""
    folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lint")
    if not os.path.isfile(os.path.join(folder, "lint.py")):
        return []
    sys.path.insert(0, folder)
    import lint
    faults = lint.project_faults()
    lint.report(faults)
    return faults


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tests", action="store_true")
    parser.add_argument("--warnings", action="store_true")
    parser.add_argument("--only")
    parser.add_argument("--rsp-project", help="another checkout's Unity project whose Library has Unity's last compile (same as KIT_RSP_PROJECT)")
    parser.add_argument("--force", action="store_true", help="compile although the project looks open in Unity (a stale Temp/UnityLockfile)")
    parser.add_argument("--no-lint", action="store_true", help="leave out the rules on the code's text (tools/lint)")
    args = parser.parse_args()
    if args.rsp_project:
        global RSP_PROJECT
        RSP_PROJECT = args.rsp_project
    if not args.force and os.path.exists(os.path.join(PROJECT, "Temp", "UnityLockfile")):
        sys.exit("COMPILE REFUSED: Unity has this project open (Temp/UnityLockfile exists). Compile through the open editor instead "
                 "(references/unity-editor-workflow.md section 2); after a crash that left the file behind, run again with --force.")
    out = OUT
    os.makedirs(out, exist_ok=True)
    lock()
    try:
        runtime = os.path.join(out, RUNTIME + ".dll")
        for stale in [RUNTIME + ".dll", EDITOR + ".dll", PREFIX + ".EditModeTests.dll", PREFIX + ".PlayModeTests.dll"] + [p[0] + s for p in EXTRAS for s in (".dll", ".Editor.dll")]:
            if os.path.exists(os.path.join(out, stale)):
                os.remove(os.path.join(out, stale))  # never let the tests compile against an older build (another checkout's, or a failed one)
        # The extra assemblies (KIT_EXTRA_ASSEMBLIES), each built on its own where its package is installed; the runtime
        # references them and defines their symbol; their editor halves (<folder>/Editor) come after the editor scripts.
        text, refs, extra, extras_built = "", {}, [], []
        for name, folder, package, define in EXTRAS:
            if not installed(package):
                continue
            dll = os.path.join(out, name + ".dll")
            text += build(name, folder, (f"Assets/{folder}/Editor/",), dll, {}, ("-define:" + define,) if define else (), RUNTIME)
            if os.path.exists(dll):
                refs = dict(refs, **{name + ".ref.dll": dll, name + ".dll": dll})
                extra += ['-r:"' + dll.replace("\\", "/") + '"'] + (["-define:" + define] if define else [])
                extras_built.append((name, folder))
        text += build(RUNTIME, RUNTIME_DIR, [f"Assets/{RUNTIME_DIR}/Editor/"] + [f"Assets/{p[1]}/" for p in EXTRAS], runtime, refs,
                      extra, drop=drop_reference(f"{RUNTIME_DIR}/{RUNTIME}.asmdef"))
        if args.tests and not os.path.exists(runtime):
            # The runtime code failed: the tests would only echo it as "missing" members. Show the real errors alone.
            print(f"The runtime code (Assets/{RUNTIME_DIR}) didn't compile, so the tests weren't compiled: fix these first.")
        elif args.tests:
            refs = dict(refs, **{RUNTIME + ".ref.dll": runtime, RUNTIME + ".dll": runtime})
            # The editor scripts first: the tests are checked against them as they stand now, not as Unity last built them.
            editor = os.path.join(out, EDITOR + ".dll")
            text += build(EDITOR, f"{RUNTIME_DIR}/Editor", (), editor, refs, extra, drop=drop_reference(f"{RUNTIME_DIR}/Editor/{EDITOR}.asmdef"))
            if os.path.exists(editor):
                refs = dict(refs, **{EDITOR + ".ref.dll": editor, EDITOR + ".dll": editor})
                for name, folder in extras_built:
                    half = os.path.join(out, name + ".Editor.dll")
                    text += build(name + ".Editor", folder + "/Editor", (), half, refs,
                                  extra + ['-r:"' + runtime.replace("\\", "/") + '"', '-r:"' + editor.replace("\\", "/") + '"'], EDITOR)
            for name, folder in ((PREFIX + ".EditModeTests", f"{TESTS_DIR}/EditMode"), (PREFIX + ".PlayModeTests", f"{TESTS_DIR}/PlayMode")):
                text += build(name, folder, (), os.path.join(out, name + ".dll"), refs)
    finally:
        os.rmdir(LOCK)
    errors = sorted({line.strip() for line in text.splitlines() if " error " in line})
    shown = [e for e in errors if not args.only or args.only.replace("/", "\\") in e or args.only in e]
    for line in shown[:MAX_ERRORS_SHOWN]:
        print(line[:260])
    warned = []
    if args.warnings:
        # Ours only: a path under this checkout's Assets (whole paths when compiling from another checkout's settings).
        assets = os.path.join(PROJECT, "Assets").replace("\\", "/").lower()
        for line in text.splitlines():
            line = line.strip()
            if " warning " not in line or "(" not in line:
                continue
            path = line[:line.index("(")].replace("\\", "/")
            whole = path if os.path.isabs(path) else os.path.join(RSP_PROJECT or PROJECT, path).replace("\\", "/")
            if whole.lower().startswith(assets + "/"):
                warned.append(os.path.relpath(whole, PROJECT).replace("\\", "/") + line[line.index("("):])
        warned = sorted(set(warned))
        for line in warned[:MAX_WARNINGS_SHOWN]:
            print(line)  # whole: an obsolete API's message ends with what to use instead
        if warned:
            kinds = {}
            for line in warned:
                kind = line.split(" warning ", 1)[1].split(":", 1)[0]
                kinds[kind] = kinds.get(kind, 0) + 1
            print(f"{len(warned)} warnings in Assets/: " + ", ".join(f"{k} {n}" for k, n in sorted(kinds.items(), key=lambda kv: -kv[1])))
    failed = shown or warned or (not args.no_lint and lint_faults())
    print("COMPILE FAILED" if failed else "COMPILE OK" + (f" (other files have {len(errors)} errors)" if errors else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
