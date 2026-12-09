#!/usr/bin/env python3
"""Copies this skill's tooling into a project. Never overwrites a file that already exists (it says "kept").

    python install.py <repo-root> [--no-csharp] [--samples] [--seeds <memory-folder>]

  <repo-root>      your game repo (the folder that holds, or will hold, the Unity project folder and docs/)
  (always)         scripts/*  ->  <repo-root>/tools/*          (kitconfig.py, heavy.sh, unity/, index/, search/, hooks/, process/,
                   blender/, audit/, audio/, textures/)
                   a starter <repo-root>/kit.config.json (add it to your own .gitignore if it holds machine paths)
  --no-csharp      skip the Unity-side C#: scripts/unity/csharp/Editor -> <project>/Assets/Scripts/Editor/KitTools,
                   scripts/unity/csharp/Runtime -> <project>/Assets/Scripts/KitTools,
                   scripts/unity/csharp/Tests -> <project>/Assets/Tests/EditMode/KitTools (see scripts/unity/csharp/README.md for asmdefs)
  --samples        also copy references/samples: docs/* -> <repo-root>/docs/*, todo*.md and playtest-issues.md -> the repo root,
                   claude/*.md -> .claude/agents/, and references/art-and-taste.template.md -> docs/art-and-taste.md
  --seeds <dir>    split references/memory-seeds.md into one file per seed inside <dir> (your Claude Code project memory folder,
                   see /memory) and write the seed index lines to <dir>/MEMORY.seeds-index.md for you to merge into MEMORY.md

The hooks block (references/samples/claude/settings.hooks.json) is NOT merged for you: add it to .claude/settings.json yourself.
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
REFS = os.path.join(SKILL, "references")


def copy(src, dst):
    if os.path.exists(dst):
        print("kept   ", dst)
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    print("copied ", dst)


def copy_tree(src_root, dst_root, skip=()):
    for base, dirs, files in os.walk(src_root):
        dirs[:] = [d for d in dirs if d != "__pycache__" and os.path.join(base, d) not in skip]
        for f in files:
            src = os.path.join(base, f)
            if src in skip or f.endswith(".pyc"):
                continue
            copy(src, os.path.join(dst_root, os.path.relpath(src, src_root)))


def find_project(repo):
    sys.path.insert(0, HERE)
    import kitconfig
    return kitconfig.find_unity_project(repo)


def split_seeds(out_dir):
    lines = open(os.path.join(REFS, "memory-seeds.md"), encoding="utf-8").read().split("\n")
    os.makedirs(out_dir, exist_ok=True)
    i, n, index = 0, 0, []
    while i < len(lines):
        if lines[i].startswith("### ") and i + 1 < len(lines) and lines[i + 1] == "```markdown":
            name = lines[i][4:].strip()
            j = i + 2
            while lines[j] != "```":
                j += 1
            copy_text("\n".join(lines[i + 2:j]) + "\n", os.path.join(out_dir, name + ".md"))
            n += 1
            i = j
        elif lines[i].startswith("## The ready index"):
            j = i
            while not lines[j].startswith("- ["):
                j += 1
            while j < len(lines) and lines[j].startswith("- ["):
                index.append(lines[j])
                j += 1
            i = j
        i += 1
    copy_text("\n".join(index) + "\n", os.path.join(out_dir, "MEMORY.seeds-index.md"))
    print("%d seeds written to %s; merge MEMORY.seeds-index.md into MEMORY.md" % (n, out_dir))


def copy_text(text, dst):
    if os.path.exists(dst):
        print("kept   ", dst)
        return
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("wrote  ", dst)


def main(argv):
    args = argv[1:]
    if not args or args[0].startswith("-"):
        print(__doc__)
        return 2
    repo = os.path.abspath(args[0])
    csharp = "--no-csharp" not in args
    scripts_csharp = os.path.join(HERE, "unity", "csharp")
    copy_tree(HERE, os.path.join(repo, "tools"), skip={os.path.join(HERE, "install.py"), scripts_csharp})
    copy_text(json.dumps({
        "_about": "Settings for the kit's scripts. Environment variables of the same name win. See the README's settings table.",
        "UNITY_EXE": "",
        "UNITY_PROJECT": "",
        "KIT_MAIN_SCENE": "",
    }, indent=2) + "\n", os.path.join(repo, "kit.config.json"))
    if csharp:
        project = find_project(repo)
        if project:
            copy_tree(os.path.join(scripts_csharp, "Editor"), os.path.join(project, "Assets", "Scripts", "Editor", "KitTools"))
            copy_tree(os.path.join(scripts_csharp, "Runtime"), os.path.join(project, "Assets", "Scripts", "KitTools"))
            copy_tree(os.path.join(scripts_csharp, "Tests"), os.path.join(project, "Assets", "Tests", "EditMode", "KitTools"))
        else:
            print("no Unity project found under %s: C# skipped (set UNITY_PROJECT and rerun)" % repo)
    if "--samples" in args:
        s = os.path.join(REFS, "samples")
        copy_tree(os.path.join(s, "docs"), os.path.join(repo, "docs"))
        for f in os.listdir(s):
            if f.endswith(".md"):
                copy(os.path.join(s, f), os.path.join(repo, f))
        copy_tree(os.path.join(s, "claude"), os.path.join(repo, ".claude", "agents"),
                  skip={os.path.join(s, "claude", "settings.hooks.json")})
        copy(os.path.join(REFS, "art-and-taste.template.md"), os.path.join(repo, "docs", "art-and-taste.md"))
    if "--seeds" in args:
        k = args.index("--seeds")
        if k + 1 >= len(args):
            print("--seeds needs the memory folder")
            return 2
        split_seeds(os.path.abspath(args[k + 1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
