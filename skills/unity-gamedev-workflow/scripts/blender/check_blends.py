"""Checks each model's .blend against the FBX it replaced: converts the .blend the way Unity does (Blender running Unity's own
Unity-BlenderToFBX.py, with unity_hook/kit_unity_fbx.py loaded as it is once installed), then compares that FBX with the old
one (fbx_contents.py): the same nodes and bones, rest poses, meshes, materials, take names, frame counts, scale, and motion.
Use it when you move a model from FBX to .blend, or after changing the hook or edit_blends.py's FBX_SETTINGS.

  python check_blends.py --folder <Assets/Art> --all         # every .blend under the folder (also KIT_MODELS_DIR)
  python check_blends.py <a.blend> [<b.blend>=<ref.fbx>] ...
      [--rev <commit>]     # where the old FBX are read from git (default: the commit before each one was removed)
      [--keep <dir>]       # keep the converted FBX there

The old FBX: <a.fbx> beside the .blend if it's still there, else read from git (run it inside the repo). Prints
"SAME <name>" or "DIFFER <name>" and the differences, then a count; exits 1 if any differ or fail.
Needs: Python 3.8+, git, Blender 3.6+ (KIT_BLENDER_EXE), and Unity's Unity-BlenderToFBX.py: set KIT_UNITY_BLENDER_SCRIPT to
<Unity install>/Editor/Data/Tools/Unity-BlenderToFBX.py (the path differs per Unity version).
"""
import os
import shutil
import subprocess
import sys
import tempfile

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.getcwd()  # git is run here; the .blend paths are shown relative to it
BLENDER = kitconfig.blender_exe()
UNITY_SCRIPT = kitconfig.get("KIT_UNITY_BLENDER_SCRIPT", "")  # <Unity install>/Editor/Data/Tools/Unity-BlenderToFBX.py
HOOK = os.path.join(HERE, "unity_hook", "kit_unity_fbx.py")
CONTENTS = os.path.join(HERE, "fbx_contents.py")
TIMEOUT = 600


def git(*args):
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, timeout=120)


def old_fbx(blend, rev, scratch):
    """The FBX this .blend replaced: beside it, or out of git."""
    fbx = os.path.splitext(blend)[0] + ".fbx"
    if os.path.isfile(fbx):
        return fbx
    rel = os.path.relpath(fbx, REPO).replace("\\", "/")
    if rev is None:
        gone = git("log", "-1", "--format=%H", "--diff-filter=D", "--", rel).stdout.decode().strip()
        if not gone:
            raise RuntimeError(f"no FBX beside it and none removed in git: {rel}")
        rev = gone + "^"
    data = git("show", f"{rev}:{rel}")
    if data.returncode != 0:
        raise RuntimeError(f"git show {rev}:{rel} failed: {data.stderr.decode().strip()}")
    out = os.path.join(scratch, "old_" + os.path.basename(fbx))
    with open(out, "wb") as fh:
        fh.write(data.stdout)
    return out


def convert(blend, out):
    """As Unity converts it: Blender in the background, the hook loaded, then Unity's own script."""
    r = subprocess.run([BLENDER, "-b", blend, "--python", HOOK, "--python", UNITY_SCRIPT, "--", out],
                       capture_output=True, text=True, timeout=TIMEOUT)
    if not os.path.isfile(out):
        raise RuntimeError("conversion wrote nothing: " + (r.stdout + r.stderr)[-800:])
    if "kit_unity_fbx: exporting" not in r.stdout:
        raise RuntimeError("the hook didn't take the export (does the .blend have scene['kit_fbx']?)")


def compare(old, new):
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python", CONTENTS, "--", old, new],
                       capture_output=True, text=True, timeout=TIMEOUT)
    lines = [l for l in r.stdout.splitlines() if l.startswith(("  DIFF ", "  NOTE ", "CONTENTS "))]
    takes = [l for l in r.stdout.splitlines() if l.strip().startswith("takes ")]
    return lines, takes


def main():
    args = sys.argv[1:]
    rev = keep = None
    if "--rev" in args:
        rev = args[args.index("--rev") + 1]
    if "--keep" in args:
        keep = args[args.index("--keep") + 1]
    skip = {i + 1 for i, a in enumerate(args) if a in ("--rev", "--keep", "--folder")}
    rest = [a for i, a in enumerate(args) if i not in skip and not a.startswith("--")]
    pairs = []
    if "--all" in args:
        for folder in [os.path.abspath(f) for f in ([args[args.index("--folder") + 1]] if "--folder" in args else [kitconfig.get("KIT_MODELS_DIR", ".")])]:
            for root, _d, files in os.walk(folder):
                pairs += [(os.path.join(root, f), None) for f in sorted(files) if f.lower().endswith(".blend")]
    for a in rest:
        blend, _, ref = a.partition("=")
        pairs.append((os.path.abspath(blend), os.path.abspath(ref) if ref else None))
    if not os.path.isfile(UNITY_SCRIPT):
        sys.exit(f"Unity's Unity-BlenderToFBX.py isn't at {UNITY_SCRIPT!r}: set KIT_UNITY_BLENDER_SCRIPT to <Unity install>/Editor/Data/Tools/Unity-BlenderToFBX.py")

    bad = 0
    with tempfile.TemporaryDirectory(prefix="kit-blends-") as scratch:
        for blend, ref in pairs:
            name = os.path.relpath(blend, REPO) if blend.startswith(REPO) else blend
            try:
                old = ref or old_fbx(blend, rev, scratch)
                out_dir = keep or scratch
                os.makedirs(out_dir, exist_ok=True)
                new = os.path.join(out_dir, os.path.splitext(os.path.basename(blend))[0] + ".fbx")
                convert(blend, new)
                lines, takes = compare(old, new)
                same = any(l == "CONTENTS SAME" for l in lines)
                print(("SAME   " if same else "DIFFER ") + name, flush=True)
                if takes:
                    print("    " + takes[-1].strip(), flush=True)
                for l in lines:
                    if l.startswith(("  DIFF", "  NOTE")):
                        print("  " + l, flush=True)
                if not lines:
                    print("    (the compare printed nothing: it failed)", flush=True)
                bad += 0 if same else 1
            except Exception as e:
                print(f"FAILED {name}: {e}", flush=True)
                bad += 1
    print(f"checked {len(pairs)}: {len(pairs) - bad} the same, {bad} differ or failed", flush=True)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
