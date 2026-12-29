#!/usr/bin/env python3
"""Copies this skill's tooling into a project. Never overwrites a file that already exists (it says "kept").

    python install.py <repo-root> [--no-csharp] [--samples] [--seeds]

  <repo-root>      your game repo (the folder that holds, or will hold, the Unity project folder and docs/)
  (always)         scripts/*  ->  <repo-root>/tools/*          (kitconfig.py, heavy.sh, unity/, index/, search/, hooks/, process/,
                   blender/, audit/, audio/, textures/, lint/)
                   a starter <repo-root>/kit.config.json (add it to your own .gitignore if it holds machine paths)
  --no-csharp      skip the Unity-side C#: scripts/unity/csharp/Editor -> <project>/Assets/Scripts/Editor/KitTools,
                   scripts/unity/csharp/Runtime -> <project>/Assets/Scripts/KitTools,
                   scripts/unity/csharp/Tests -> <project>/Assets/Tests/EditMode/KitTools (see scripts/unity/csharp/README.md for asmdefs)
  --samples        also copy references/samples: docs/* -> <repo-root>/docs/*, todo*.md and playtest-issues.md -> the repo root,
                   claude/*.md -> .claude/agents/,
                   claude/workflows/*.js -> .claude/workflows/, and references/art-and-taste.template.md -> docs/art-and-taste.md
  --seeds          split references/coordinator-seeds.md into one file per seed inside <repo-root>/docs/process/coordinator/ and write
                   the index there as README.md (the file the SessionStart hook, tools/hooks/checklists.py session, shows every
                   session). Since 0.3.0 the seeds are process documents in the repo, not private Claude memory files, so the
                   agents, other sessions and the user can all read them; if README.md already exists the index lines are printed
                   for you to merge. An old call `--seeds <memory-folder>` still works: the folder is ignored (with a note).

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


def _front_matter(body):
    """(name, description, rest) of a seed block: its `---` front matter turned into a title and an italic description line."""
    lines = body
    name, desc = "", ""
    if lines and lines[0] == "---":
        end = lines.index("---", 1)
        for l in lines[1:end]:
            if l.startswith("name:"):
                name = l[5:].strip().strip('"')
            elif l.startswith("description:"):
                desc = l[12:].strip().strip('"').replace('\\"', '"')
        lines = lines[end + 1:]
    while lines and not lines[0].strip():
        lines = lines[1:]
    return name, desc, lines


def split_seeds(out_dir):
    lines = open(os.path.join(REFS, "coordinator-seeds.md"), encoding="utf-8").read().split("\n")
    os.makedirs(out_dir, exist_ok=True)
    i, n, index = 0, 0, []
    while i < len(lines):
        if lines[i].startswith("### ") and i + 1 < len(lines) and lines[i + 1] == "```markdown":
            slug = lines[i][4:].strip()
            j = i + 2
            while lines[j] != "```":
                j += 1
            name, desc, rest = _front_matter(lines[i + 2:j])
            text = "# %s\n\n%s\n\n%s\n" % ((name or slug).replace("-", " ").capitalize(), "*%s*" % desc if desc else "", "\n".join(rest))
            copy_text(text.replace("\n\n\n", "\n\n"), os.path.join(out_dir, slug + ".md"))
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
    readme = os.path.join(out_dir, "README.md")
    if os.path.exists(readme):
        print("kept   ", readme)
        print("merge these index lines into it:")
        print("\n".join(index))
    else:
        copy_text("# The coordinator's own notes\n\n*What the main session alone needs: how the user wants Claude to work and talk with "
                  "them, their schedule and capacity, where the project stands. The SessionStart hook shows this index every session. "
                  "A new standing rule from the user goes into the matching checklist (`../checklists/`), into `docs/agents/"
                  "common-knowledge-and-mistakes.md` or an area's `knowledge.md` if agents need it, else into one of the files here; "
                  "never into private memory.*\n\n" + "\n".join(index) + "\n- [Checklists](../checklists/README.md) — one file per "
                  "moment, every item yes/no; hooks show them\n", readme)
    print("%d seeds written to %s" % (n, out_dir))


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
                  skip={os.path.join(s, "claude", "settings.hooks.json"), os.path.join(s, "claude", "workflows")})
        copy_tree(os.path.join(s, "claude", "workflows"), os.path.join(repo, ".claude", "workflows"))
        copy(os.path.join(REFS, "art-and-taste.template.md"), os.path.join(repo, "docs", "art-and-taste.md"))
    if "--seeds" in args:
        k = args.index("--seeds")
        if k + 1 < len(args) and not args[k + 1].startswith("-"):
            print("note: --seeds no longer takes a memory folder; the seeds go to %s (the process, not private memory)"
                  % os.path.join(repo, "docs", "process", "coordinator"))
        split_seeds(os.path.join(repo, "docs", "process", "coordinator"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
