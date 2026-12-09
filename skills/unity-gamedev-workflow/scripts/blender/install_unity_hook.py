"""Puts unity_hook/kit_unity_fbx.py in Blender's user startup folder, so that when Unity imports one of the project's .blend
models every action comes through as its own clip. Needed once per machine that opens the Unity project, and again after
Blender moves to a new version (its settings folder is per version). A machine that only plays a built exe needs nothing.

  python install_unity_hook.py            # the Blender in use (KIT_BLENDER_EXE, else `blender` on PATH)
  python install_unity_hook.py --check    # says where it is installed, changes nothing
  python install_unity_hook.py --remove

Needs: Python 3.8+, Blender 3.6+. The settings folder is %APPDATA%/Blender Foundation/Blender (Windows),
~/Library/Application Support/Blender (macOS) or ~/.config/blender (Linux); set KIT_BLENDER_CONFIG to override it.
"""
import filecmp
import os
import re
import shutil
import subprocess
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "unity_hook", "kit_unity_fbx.py")
BLENDER = kitconfig.blender_exe()
if kitconfig.get("KIT_BLENDER_CONFIG"):
    CONFIG = kitconfig.get("KIT_BLENDER_CONFIG")
elif sys.platform == "win32":
    CONFIG = os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender")
elif sys.platform == "darwin":
    CONFIG = os.path.expanduser("~/Library/Application Support/Blender")
else:
    CONFIG = os.path.expanduser("~/.config/blender")


def version():
    out = subprocess.run([BLENDER, "-b", "--factory-startup", "--version"], capture_output=True, text=True, timeout=120).stdout
    m = re.search(r"Blender (\d+)\.(\d+)", out)
    if not m:
        sys.exit(f"couldn't read Blender's version from {BLENDER}")
    return f"{m.group(1)}.{m.group(2)}"


def main():
    target_dir = os.path.join(CONFIG, version(), "scripts", "startup")
    target = os.path.join(target_dir, os.path.basename(HOOK))
    if "--check" in sys.argv:
        for v in sorted(os.listdir(CONFIG)) if os.path.isdir(CONFIG) else []:
            p = os.path.join(CONFIG, v, "scripts", "startup", os.path.basename(HOOK))
            if os.path.isfile(p):
                print(f"{v}: installed{'' if filecmp.cmp(p, HOOK, shallow=False) else ' (an older copy: install again)'}")
        print(f"in use: {target}: {'installed' if os.path.isfile(target) else 'NOT installed'}")
        return
    if "--remove" in sys.argv:
        if os.path.isfile(target):
            os.remove(target)
        print("removed", target)
        return
    os.makedirs(target_dir, exist_ok=True)
    shutil.copyfile(HOOK, target)
    print("installed", target)


if __name__ == "__main__":
    main()
