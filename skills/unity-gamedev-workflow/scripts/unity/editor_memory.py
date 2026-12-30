#!/usr/bin/env python3
"""Has the open Unity editor leaked? Says how much memory it holds, and starts it afresh if that's too much.

    python tools/unity/editor_memory.py                                   EDITOR OK, EDITOR SHUT or EDITOR SWOLLEN
    KIT_HEAVY_MIN_FREE_MB=0 bash tools/heavy.sh python tools/unity/editor_memory.py --restart     and if it's swollen, restarts it

Why: an editor never gives back all that pictures, test runs and rebuilds leave in it. Over a long session it grows to several times
its fresh size, until the machine has nothing left to give out and the editor dies, other programs with it. Only a restart helps. It's a
step of the agent exit checklist (docs/process/checklists/agent-wrap-up.md), so nobody has to remember it.

A shut editor is left shut. One in play mode, compiling, or with any open scene unsaved is left alone. Run --restart under heavy.sh, so
no queued picture or test meets an editor that's down. It opens the main scene again (KIT_MAIN_SCENE), or the scene that was open.

Exit codes: 0 fine, shut or restarted; 3 swollen and not restarted; 2 no project, or its memory can't be read here.

Settings (kitconfig: environment variable, then kit.config.json, then the default):
  KIT_EDITOR_SWOLLEN_MB       more than this held by the editor itself is swollen. Default 16000. Set it to about 1.6 times what yours
                              holds just after opening your main scene.
  KIT_EDITOR_MIN_COMMIT_MB    less than this left for programs to take is swollen too. Default 8000. On Windows it's the commit limit
                              (memory and page file together), which can run out while free memory still looks fine.
  UNITY_EXE                   the Unity editor binary: needed to open it again.
  KIT_EDITOR_ARGS             further arguments for it, separated by spaces (e.g. -force-device-index 0). Default none.
  UNITY_PROJECT, KIT_MAIN_SCENE, KIT_UNITY_CLI, KIT_BRIDGE_PORT       as service/serve.py reads them
"""
import argparse
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "service"))
import serve  # noqa: E402  (tools/unity/service/serve.py: the bridge)
import kitconfig  # noqa: E402  (serve.py put its folder on the path)

SWOLLEN_MB = kitconfig.get_int("KIT_EDITOR_SWOLLEN_MB", 16000)
MIN_COMMIT_MB = kitconfig.get_int("KIT_EDITOR_MIN_COMMIT_MB", 8000)
QUIT_LIMIT_S, OPEN_LIMIT_S, POLL_S = 600, 1500, 5
WINDOWS = os.name == "nt"

UNSAVED = r'''
var names = new System.Collections.Generic.List<string>();
for (int i = 0; i < UnityEngine.SceneManagement.SceneManager.sceneCount; i++)
{
    var scene = UnityEngine.SceneManagement.SceneManager.GetSceneAt(i);
    if (scene.isDirty) names.Add(scene.name.Length > 0 ? scene.name : "untitled");
}
return "unsaved:" + string.Join(", ", names);
'''
QUIT = 'UnityEditor.EditorApplication.delayCall += () => UnityEditor.EditorApplication.Exit(0); return "exiting";'
OPEN = 'UnityEditor.SceneManagement.EditorSceneManager.OpenScene("{scene}"); return "open";'


def out(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    except OSError:
        return ""


def is_editor(command, project):
    """Whether a command line is the open editor of `project` (not an import worker, a batch run or the Hub's helpers)."""
    if re.search(r"AssetImportWorker|-batchmode|--internal-", command, re.I):
        return False
    m = re.search(r'-projectpath[ =]+(?:"([^"]+)"|(\S+))', command, re.I)
    # A path with spaces and no quotes is cut at the first one: then it's enough that the project's path is in the line.
    return bool(m) and (serve.same_path(m.group(1) or m.group(2), project)
                        or os.path.normcase(os.path.abspath(project)) in os.path.normcase(command))


def processes():
    """(pid, command line) of what may be an editor."""
    if WINDOWS:
        text = out("powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process -Filter \"Name='Unity.exe'\" | ForEach-Object { \"$($_.ProcessId) $($_.CommandLine)\" }")
    else:
        text = out("ps", "-axo", "pid=,args=")
    rows = [l.strip().split(None, 1) for l in text.splitlines() if "unity" in l.lower()]
    return [(int(r[0]), r[1]) for r in rows if len(r) == 2 and r[0].isdigit()]


def editor_pid():
    return next((pid for pid, command in processes() if is_editor(command, serve.PROJECT)), None)


def held_mb(pid):
    """What the editor holds for itself (MB), or None: private memory on Windows, its resident memory elsewhere."""
    if WINDOWS:
        text = out("powershell", "-NoProfile", "-Command", f"[int]((Get-Process -Id {pid} -ErrorAction Stop).PrivateMemorySize64/1MB)").strip()
        return int(text) if text.isdigit() else None
    text = out("ps", "-o", "rss=", "-p", str(pid)).strip()
    return int(text) // 1024 if text.isdigit() else None


def commit_left_mb():
    """What the system can still promise to programs (MB), or None where that isn't known (macOS grows its swap as it goes)."""
    if WINDOWS:
        text = out("powershell", "-NoProfile", "-Command", "[int]((Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory/1024)").strip()
        return int(text) if text.isdigit() else None
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            info = dict(re.findall(r"^(\w+):\s+(\d+)", f.read(), re.M))
        return (int(info["MemAvailable"]) + int(info.get("SwapFree", 0))) // 1024
    except (OSError, KeyError):
        return None


def swollen(held, left):
    """Why an editor holding `held` MB, with `left` MB for programs to take, should be started afresh, or None."""
    if held > SWOLLEN_MB:
        return f"it holds {held} MB (over {SWOLLEN_MB})"
    if left is not None and left < MIN_COMMIT_MB:
        return f"only {left} MB is left for programs to take (under {MIN_COMMIT_MB})"
    return None


def bridge():
    ed = serve.editor()
    return serve.Bridge(*ed) if ed and serve.same_path(ed[1], serve.PROJECT) else None


def restart():
    """Why it wasn't restarted, or None once it answers again."""
    exe = kitconfig.get("UNITY_EXE")
    if not exe or not os.path.exists(exe):
        return "UNITY_EXE isn't set to the editor's binary, so it couldn't be opened again"
    b = bridge()
    if not b:
        return "its bridge doesn't answer (busy or hung): look at it by hand"
    scene, playing, compiling, _ = serve.scene_state(b)
    if playing or compiling:
        return "it is in play mode" if playing else "it is compiling: try again in a minute"
    unsaved = serve.unquote(b.eval(UNSAVED, timeout=serve.PING_TIMEOUT_S))
    if unsaved != "unsaved:":  # quitting this way drops unsaved changes without a word
        return "a scene isn't saved, or it didn't say: " + unsaved[:200]
    b.eval(QUIT, timeout=serve.PING_TIMEOUT_S)
    end = time.time() + QUIT_LIMIT_S
    while editor_pid():
        if time.time() > end:
            return f"it didn't quit in {QUIT_LIMIT_S // 60} minutes"
        time.sleep(POLL_S)
    print("it has quit; opening it again", flush=True)
    apart = {"creationflags": 0x00000208} if WINDOWS else {"start_new_session": True}  # so it outlives this script and its shell
    subprocess.Popen([exe, "-projectPath", serve.PROJECT, *kitconfig.get("KIT_EDITOR_ARGS", "").split()],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **apart)
    end = time.time() + OPEN_LIMIT_S
    while True:
        time.sleep(POLL_S)
        b = bridge()
        try:
            state = serve.unquote(b.eval(serve.STATE, timeout=serve.PING_TIMEOUT_S)).split("|") if b else []
        except (OSError, subprocess.SubprocessError):
            state = []
        # While the editor starts up or compiles, the bridge answers with an error text instead of the four fields.
        if len(state) == 4 and state[2] == "False":
            break
        if time.time() > end:
            return f"it didn't answer in {OPEN_LIMIT_S // 60} minutes after it was opened: look at its window"
    want = serve.MAIN_SCENE or scene
    if want and state[0] != want:
        b.eval(OPEN.replace("{scene}", serve.csharp_str(want)), timeout=serve.OPEN_SCENE_TIMEOUT_S)
    return None


def main():
    parser = argparse.ArgumentParser(description="Has the open Unity editor leaked? With --restart, start it afresh if so.")
    parser.add_argument("--restart", action="store_true", help="restart it if it's swollen (run this under tools/heavy.sh)")
    args = parser.parse_args()
    if not serve.PROJECT:
        print("No Unity project found: set UNITY_PROJECT to the folder that holds Assets and ProjectSettings.")
        return 2
    pid = editor_pid()
    if not pid:
        print("EDITOR SHUT: nothing to check, and leave it shut")
        return 0
    held, left = held_mb(pid), commit_left_mb()
    if held is None:
        print("the editor's memory can't be read here")
        return 2
    room = "" if left is None else f", {left} MB left for programs to take"
    why = swollen(held, left)
    if not why:
        print(f"EDITOR OK: it holds {held} MB{room}")
        return 0
    print(f"EDITOR SWOLLEN: {why}", flush=True)
    if not args.restart:
        print("restart it: KIT_HEAVY_MIN_FREE_MB=0 bash tools/heavy.sh python tools/unity/editor_memory.py --restart")
        return 3
    stopped = restart()
    if stopped:
        print("NOT RESTARTED:", stopped)
        return 3
    pid = editor_pid()
    print(f"EDITOR RESTARTED: it holds {held_mb(pid) if pid else '?'} MB now (was {held})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
