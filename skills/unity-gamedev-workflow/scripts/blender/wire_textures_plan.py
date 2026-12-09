"""
Writes a plan (each model .blend -> its materials -> the texture or colour the Unity material that replaces it uses) for
wire_textures_blender.py, which wires them into each .blend so Blender shows what Unity shows. A model's Unity materials are
read from its .blend.meta (the importer's material remap) and the .mat files those point to, found by GUID.

    python wire_textures_plan.py plan.json [--project <Unity project>] [--folder Assets/Art/Characters ...]
    blender -b --factory-startup X.blend --python wire_textures_blender.py -- plan.json <the .blend's path as in the plan>

--folder (repeatable, relative to the project; default Assets) limits which .blend files get an entry. The project is
--project, else UNITY_PROJECT, else the nearest folder with Assets and ProjectSettings. Plan keys are paths relative to the
project, with forward slashes; texture paths are relative to the .blend.
Reads _BaseColorMap / _MainTex (texture) and _BaseColor (colour) from the materials: HDRP/URP Lit and the built-in
Standard shader. Needs Python 3.8+ only (no Blender, no Unity).
"""
import glob
import json
import os
import re
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402


def find_project():
    return kitconfig.need_unity_project(os.getcwd(), up=True)


def main(argv):
    args = [a for a in argv]
    project = os.path.abspath(args[args.index("--project") + 1]) if "--project" in args else find_project()
    folders = [args[i + 1] for i, a in enumerate(args) if a == "--folder"] or ["Assets"]
    skip = {i + 1 for i, a in enumerate(args) if a in ("--project", "--folder")} | {i for i, a in enumerate(args) if a in ("--project", "--folder")}
    rest = [a for i, a in enumerate(args) if i not in skip]
    out = os.path.abspath(rest[0] if rest else "blendtex_plan.json")  # before the chdir below
    os.chdir(project)
    guid = {}
    for meta in glob.glob("Assets/**/*.meta", recursive=True):
        try:
            with open(meta, encoding="utf-8", errors="ignore") as f:
                m = re.search(r"^guid: ([0-9a-f]{32})", f.read(), re.M)
        except OSError:
            continue
        if m:
            guid[m.group(1)] = meta[:-5]
    plan = {}
    blends = []
    for folder in folders:
        blends += glob.glob(folder.rstrip("/") + "/**/*.blend", recursive=True)
    for blend in sorted(set(blends)):
        if not os.path.exists(blend + ".meta"):
            continue
        with open(blend + ".meta", encoding="utf-8") as f:
            meta = f.read()
        mats = {}
        for name, g in re.findall(r"type: UnityEngine:Material\n\s+assembly: [^\n]+\n\s+name: ([^\n]+)\n\s+second: \{fileID: \d+, guid: ([0-9a-f]{32})", meta):
            matpath = guid.get(g)
            entry = {"mat": matpath}
            if matpath and os.path.exists(matpath):
                with open(matpath, encoding="utf-8") as f:
                    mt = f.read()
                for prop in ("_BaseColorMap", "_MainTex"):
                    mm = re.search(r"- " + prop + r":\n\s+m_Texture: \{fileID: \d+, guid: ([0-9a-f]{32})", mt)
                    if mm and mm.group(1) in guid:
                        entry["tex"] = os.path.relpath(guid[mm.group(1)], os.path.dirname(blend)).replace("\\", "/")
                        break
                cm = re.search(r"- _BaseColor: \{r: ([\d.e-]+), g: ([\d.e-]+), b: ([\d.e-]+), a: ([\d.e-]+)\}", mt)
                if cm:
                    entry["color"] = [float(x) for x in cm.groups()]
            mats[name.strip()] = entry
        plan[blend.replace("\\", "/")] = mats
    with open(out, "w") as f:
        json.dump(plan, f, indent=1)
    for b, ms in plan.items():
        print(os.path.basename(b), {k: (v.get("tex") or ("color" if "color" in v else "NONE")) for k, v in ms.items()})


if __name__ == "__main__":
    main(sys.argv[1:])
