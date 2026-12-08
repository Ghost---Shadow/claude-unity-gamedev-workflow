#!/usr/bin/env python3
"""
tools/index/generate-onboarding.py [--check] [--no-index]
Makes docs/generated/onboarding.md, the new agent's map of the repo, from the code itself: the prose from the template
(tools/index/onboarding-template.md), the code map from each script's first line (`// Purpose: <one line>`) under the code roots,
a folder at a time; the test helpers (test files that hold no tests, or a class other tests use) from theirs, with their
members; and the tools, grouped by the tools/ sub-folder they live in, each with its command and what it's for, read from its
docstring or header comment. Run it after any change to these. Also remakes docs/generated/code-index.md (code_index.py) unless
--no-index, and docs/generated/todo-status.md when a todo file exists. --check writes nothing and fails if onboarding.md is out of
date. Exits 1 if a script or helper has no purpose line, naming it.

The template's placeholders: {{project-name}}, {{code-map}}, {{test-helpers}}, {{tools-map}}, and {{console}} (the commands of a dev
console, only when KIT_CONSOLE_FILE is set; empty otherwise).

Settings (env var, else kit.config.json, else the default):
  KIT_CODE_ROOTS         ';'-separated code folders.                  default <Unity project>/Assets/Scripts
  KIT_TEST_ROOTS         ';'-separated test folders.                  default <Unity project>/Assets/Tests
  KIT_GENERATED_DIR      output folder under the repo root.           default docs/generated
  KIT_PROJECT_NAME       the name {{project-name}} becomes.           default the Unity project folder's name
  KIT_ONBOARDING_TEMPLATE the template file.                          default onboarding-template.md beside this script
  KIT_ONBOARDING_NOTES   optional JSON file (relative to the repo root): {"folder_notes": {"Core": "one line under the Core
                         heading"}, "tool_groups": [{"heading": "Unity", "note": "...", "tools": ["tools/unity/request.py",
                         {"path": "tools/x.py", "usage": "python tools/x.py <arg>"}]}]}. Default none: folders get no note and
                         tools are grouped by their sub-folder of tools/. Tools a group list doesn't name go under "Other".
  KIT_TODO_FILE          the todo file todo-status.md is made from.   default todo.md (skipped when it doesn't exist)
  KIT_CONSOLE_FILE       optional C# file with `Register("name", "usage")` lines; lists them as {{console}}.   default none
  KIT_TOOL_LINE_MAX      longest "what it's for" for a tool before it is cut.   default 160
  KIT_TOOLS_DIR          the tools folder, relative to the repo root.  default tools
  KIT_GIT_TIMEOUT_S      seconds `git ls-files` may take.              default 60
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import code_index  # noqa: E402  (also puts kitconfig on the path)
import kitconfig  # noqa: E402

REPO = code_index.REPO
CODE_ROOTS = code_index.code_roots()
TEST_ROOTS = code_index.test_roots()
GEN = code_index.generated_dir()
TEMPLATE = kitconfig.get("KIT_ONBOARDING_TEMPLATE") or os.path.join(HERE, "onboarding-template.md")
OUT = os.path.join(GEN, "onboarding.md")
GIT_TIMEOUT_S = kitconfig.get_int("KIT_GIT_TIMEOUT_S", 60)
TOOLS_DIR = kitconfig.get("KIT_TOOLS_DIR", "tools").strip("/\\")
#: Longest a tool's "what it's for" may run before it's cut at its first top-level colon, or else at a word.
TOOL_LINE = kitconfig.get_int("KIT_TOOL_LINE_MAX", 160)
SKIP_TOOLS = ("__pycache__", os.sep + "out" + os.sep, os.sep + "bin" + os.sep, os.sep + "obj" + os.sep)
PURPOSE = re.compile(r"^﻿?// Purpose: (.+)$")


def read_notes():
    """The optional KIT_ONBOARDING_NOTES JSON: (folder notes, tool groups)."""
    path = kitconfig.get("KIT_ONBOARDING_NOTES")
    if not path:
        return {}, []
    import json
    path = path if os.path.isabs(path) else os.path.join(REPO, path)
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        print(f"KIT_ONBOARDING_NOTES {path}: {e}", file=sys.stderr)
        return {}, []
    groups = []
    for g in data.get("tool_groups", []):
        entries = []
        for t in g.get("tools", []):
            entries.append((t, None) if isinstance(t, str) else (t["path"], t.get("usage")))
        groups.append((g.get("heading", "Tools"), g.get("note", ""), entries))
    return data.get("folder_notes", {}), groups


def purpose_of(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        m = PURPOSE.match(f.readline().rstrip("\r\n"))
    return m.group(1).strip() if m else None


TOP_TYPE = re.compile(r"^    (?:\[[^\]]*\]\s*)*(?:public |internal )?(?:static |sealed |abstract |partial |readonly )*(?:class|struct|enum|interface) (\w+)", re.M)


def others(path):
    """The file's top-level types that aren't named after the file (Enemy.cs also holds EnemyAdd and EnemyArrow): small enums
    and helpers left out, so only classes over a few lines are named."""
    text = open(path, encoding="utf-8-sig", errors="replace").read()
    stem = os.path.basename(path).split(".")[0]
    found = []
    for m in TOP_TYPE.finditer(text):
        name = m.group(1)
        if name == stem or name in found:
            continue
        # A type a dozen lines or more long, or a class: an enum of three values isn't worth naming.
        body_end = text.find("\n    }", m.end())
        if "class" in m.group(0) and (body_end < 0 or text.count("\n", m.end(), body_end) >= 12):
            found.append(name)
    return found[:6]



def console_map():
    """The dev console's commands, from the Register("name", "usage") lines of KIT_CONSOLE_FILE (empty when it isn't set)."""
    path = kitconfig.get("KIT_CONSOLE_FILE")
    if not path:
        return ""
    path = path if os.path.isabs(path) else os.path.join(REPO, path)
    if not os.path.isfile(path):
        return ""
    reg = re.compile(r'Register\(\s*"([\w-]+)"\s*,\s*(?:"((?:[^"\\]|\\.)*)"|([^,]+))')
    rows = []
    for m in reg.finditer(open(path, encoding="utf-8-sig", errors="replace").read()):
        name, usage, expr = m.group(1), m.group(2), m.group(3)
        usage = usage.replace('\\"', '"') if usage else f"(usage from `{expr.strip()}`)"
        rows.append(f"- `{name}`: {usage[:150] + ('…' if len(usage) > 150 else '')}")
    return "\n".join(rows)


STATUS_OUT = os.path.join(GEN, "todo-status.md")


def todo_status():
    """todo-status.md: every open box in the todo file by section, with its note's status word and who wrote it, so a builder
    finds its boxes without a script. A box with no note may still be built: the table says 'none', not 'not built'. Returns the
    counts, or None when there is no todo file. Layout read: `## 12a. Title` sections, `- [ ]` / `- [x]` boxes, notes written
    `*Built (who) ...*`, `*Partly ...*`, `*Not built ...*`, `*Skipped ...*`."""
    path = os.path.join(REPO, kitconfig.get("KIT_TODO_FILE", "todo.md"))
    if not os.path.isfile(path):
        return None
    lines = open(path, encoding="utf-8").read().split("\n")
    sec, rows, cur = "", [], None
    for l in lines:
        m = re.match(r"^#{2,3} (\d+[a-z]?)\. (.*)", l)
        if m:
            sec, cur = m.group(1) + " " + m.group(2).strip(), None
            continue
        b = re.match(r"^\s*- \[( |x)\] (.*)", l)
        if b:
            cur = {"sec": sec, "open": b.group(1) == " ", "text": b.group(2)}
            rows.append(cur)
        elif cur is not None and l.startswith("  "):
            cur["text"] += " " + l.strip()

    def status(t):
        notes = re.findall(r"\*(Built|Partly|Not built|Skipped)([^*]*)\*", t)
        if not notes:
            return "none", ""
        word, rest = notes[-1]
        if word == "Skipped" and "major feature" in rest.lower():
            word = "Skipped (feature)"
        who = re.match(r"\s*\(([^)]*)\)", rest)
        return word, who.group(1) if who else ""
    out = ["# Todo status", "",
           "*Made by `python tools/index/generate-onboarding.py` from the todo file: every open box, by section, with the status word"
           " of its last note and who wrote it. \"none\" means no note: the box may still be built (`git log -S` a few of its words)."
           " A box is ticked only when it's built and its tests have passed.*", ""]
    counts = {}
    by_sec = {}
    for r in rows:
        if not r["open"]:
            continue
        word, who = status(r["text"])
        counts[word] = counts.get(word, 0) + 1
        title = re.match(r"\*\*(.+?)\*\*", r["text"])
        name = (title.group(1) if title else r["text"])[:110].rstrip(".")
        by_sec.setdefault(r["sec"], []).append((word, who, name))
    out.append("Open boxes: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])) + ".")
    for s, items in by_sec.items():
        out += ["", f"## {s}", "", "| Status | By | Box |", "|---|---|---|"]
        out += [f"| {w} | {who} | {n.replace('|', '/')} |" for w, who, n in items]
    os.makedirs(GEN, exist_ok=True)
    with open(STATUS_OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    return counts


def code_map(notes):
    """Every script's purpose line, by top folder of its code root (the root's name too when there are several roots)."""
    groups, missing = {}, []
    for root in CODE_ROOTS:
        for path in code_index.cs_files(root):
            rel = os.path.relpath(path, root).replace("\\", "/")
            if len(CODE_ROOTS) > 1:
                rel = os.path.basename(root.rstrip("/\\")) + "/" + rel
            p = purpose_of(path)
            if p is None:
                missing.append(rel)
                continue
            folder = rel.split("/")[0] if "/" in rel else "(root)"
            groups.setdefault(folder, []).append((rel[len(folder) + 1:] if "/" in rel else rel, p, others(path)))
    out = []
    for folder in sorted(groups, key=str.lower):
        out += [f"### {folder}", ""]
        if folder in notes:
            out += [notes[folder], ""]
        for rel, p, more in sorted(groups[folder], key=lambda r: r[0].lower()):
            out.append(f"- `{rel[:-3]}`" + (f" ({', '.join(more)})" if more else "") + f": {p}")
        out.append("")
    return "\n".join(out).rstrip("\n"), missing


#: The word a command starts with (not "--python", Blender's option, which is a step inside a blender command).
INTERP = r"(?<![\w-])(?:python3?|bash|blender|dotnet)\s"


def tool_head(path):
    """A tool's docstring, header comment or /// summary, as lines (stripped of their comment marks)."""
    with open(path, encoding="utf-8", errors="replace") as f:
        head = f.read(6000).splitlines()
    lines = []
    if path.endswith(".py"):
        m = re.search(r'^\s*(?:#[^\n]*\n|\s)*(?:"""|\'\'\')(.*?)(?:"""|\'\'\')', "\n".join(head), re.S)
        lines = [l.rstrip() for l in (m.group(1).splitlines() if m else [])]
    elif path.endswith(".cs"):
        lines = [l.strip()[3:].strip() for l in head if l.strip().startswith("///") and "summary>" not in l]
    if not lines:
        for l in head:
            s = l.strip()
            if s.startswith("#!") or (not s and not lines):
                continue
            if s.startswith("#"):
                lines.append(s[1:].rstrip())
            else:
                break
    # One logical line per command: a line ending in "\" or in " --" goes on with the next.
    joined = []
    for l in lines:
        if joined and (joined[-1].endswith("\\") or joined[-1].endswith(" --")):
            joined[-1] = joined[-1].rstrip("\\").rstrip() + " " + l.strip()
        else:
            joined.append(l)
    return joined


def own_name(rel):
    """The tool's name as its head writes it: its path, or its file name alone."""
    return re.compile(r"(?<![\w/-])(?:tools/(?:[\w-]+/)*)?" + re.escape(os.path.basename(rel)) + r"(?![\w])")


def is_command(rel, line):
    """A line of the head that's a command: it starts with python/bash/blender/dotnet, or with the tool's own path."""
    s = line.strip()
    return bool(re.match(INTERP, s + " ") or s.startswith((rel, "Usage", "usage", "--")))


def tool_usage(rel, lines):
    """The tool's command, read from its head: the first line that runs it (python/bash/blender/dotnet ... <itself>), or one
    that starts with its own path (given the interpreter its extension says). Trailing comments and asides are dropped."""
    own = own_name(rel)
    for l in lines:
        s = l.strip()
        if not own.search(s):
            continue
        m = re.search(INTERP + r"[^`\n]*", s)
        if m and own.search(m.group(0)):
            cmd = m.group(0)
        elif s.startswith(rel):
            cmd = ("python " if rel.endswith(".py") else "bash ") + s
        else:
            continue
        cmd = re.split(r"\s{3,}|\s{2,}(?=[#(])|\s#\s|\.\s+[A-Z]|:\s", cmd)[0].strip().rstrip(".:")
        return own.sub(rel, cmd, count=1)
    return ""


def tool_line(rel, lines):
    """What the tool is for: the first sentence of its head's first paragraph that isn't a command, with the asides naming a
    todo, a playtest, the user or a date dropped. A long one is cut at its first colon outside brackets (what comes after is
    the how), or else at a word."""
    para = []
    for l in lines:
        s = l.strip()
        if not s:
            if para:
                break
            continue
        if is_command(rel, s):
            if para:
                break
            continue
        para.append(s)
    text = " ".join(para).replace("e.g.", "e․g․").replace("i.e.", "i․e․")
    text = re.sub(r"\s*\((?:[^()]|\([^()]*\))*?(?:todo|playtest|the user|20\d\d-)(?:[^()]|\([^()]*\))*\)", "", text)
    cut = re.search(r"(?<=[a-z0-9\)\"'`])\.(\s|$)", text)
    if cut and cut.start() > 8:
        text = text[:cut.start() + 1]
    if len(text) > TOOL_LINE:
        depth = 0
        for i, c in enumerate(text):
            depth += (c in "([") - (c in ")]")
            if c == ":" and depth == 0 and 40 <= i and text[i + 1:i + 2] == " ":
                text = text[:i] + "."
                break
    if len(text) > TOOL_LINE:
        text = text[:TOOL_LINE].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    text = text.replace("e․g․", "e.g.").replace("i․e․", "i.e.")
    return text[:-1] + "." if text.endswith(":") else text


def committed_tools():
    """The tools' repo-relative paths: git's tracked .py/.sh files under the tools folder (so the map doesn't name someone's
    half-made script), or every one on disk when this isn't a git checkout."""
    try:
        r = subprocess.run(["git", "ls-files", TOOLS_DIR], cwd=REPO, capture_output=True, text=True, timeout=GIT_TIMEOUT_S)
        tracked = r.stdout.split() if r.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        tracked = []
    if not tracked:
        for d, _, names in os.walk(os.path.join(REPO, TOOLS_DIR)):
            tracked += [os.path.relpath(os.path.join(d, n), REPO).replace("\\", "/") for n in names]
    return {rel for rel in tracked
            if rel.endswith((".py", ".sh"))
            and not any(s in os.sep + os.path.join(REPO, rel) + os.sep for s in SKIP_TOOLS)
            and os.path.exists(os.path.join(REPO, rel))}


def auto_groups(tools):
    """One group per sub-folder of the tools folder (the folder's own files under "(root)")."""
    by = {}
    for rel in sorted(tools):
        parts = rel.split("/")[1:-1]
        by.setdefault(parts[0] if parts else "(root)", []).append((rel, None))
    return [(name, "", entries) for name, entries in sorted(by.items(), key=lambda kv: (kv[0] == "(root)", kv[0].lower()))]


def tools_map(groups):
    """The tools, each under its group, with its command and what it's for. `groups` is the notes file's tool groups; with none,
    one group per sub-folder. Returns the text and the problems: a group naming a tool that isn't there."""
    tools = committed_tools()
    if not groups:
        groups = auto_groups(tools)
    placed, problems, out = set(), [], []
    for head, note, entries in groups:
        block = []
        for rel, usage in entries:
            if rel not in tools:
                problems.append(f"the tool groups name {rel}, which isn't a committed tool")
                continue
            if rel in placed:
                problems.append(f"{rel} is in two tool groups")
            placed.add(rel)
            lines = tool_head(os.path.join(REPO, rel))
            usage = usage or tool_usage(rel, lines)
            what = tool_line(rel, lines)
            # An override in brackets is a note, not a command: a library or a script something else runs.
            shown = f"`{rel}` {usage}" if usage.startswith("(") else f"`{usage or rel}`"
            block.append(f"- {shown}" + (f": {what}" if what else ""))
        if block:
            out += [f"### {head}", ""] + ([note[0].upper() + note[1:], ""] if note else []) + block + [""]
    rest = sorted(tools - placed)
    if rest:
        out += ["### Other", ""]
        for rel in rest:
            lines = tool_head(os.path.join(REPO, rel))
            usage = tool_usage(rel, lines)
            what = tool_line(rel, lines)
            out.append(f"- `{usage or rel}`" + (f": {what}" if what else ""))
        out.append("")
    return "\n".join(out).rstrip("\n"), problems


TEST_ATTR = re.compile(r"\[(?:Test|UnityTest|TestCase|TestCaseSource)\b")
TOP_LEVEL = re.compile(r"^(?:    )?(?:\[[^\]\n]*\]\s*)*(?:public |internal |private )?(?:static |sealed |abstract |partial )*(?:class|struct) (\w+)", re.M)
MEMBER = (r"(?:\[[^\]\n]*\]\s*)*(public|protected|internal) (?:(?:static|virtual|override|abstract|readonly|sealed|new|const)\s+)*"
          r"[\w.<>\[\],?]+(?:<[^>\n]*>)?\s+(\w+)\s*(?:<[\w\s,]*>)?\s*(?:\(|=>|\{|=|;)")


def members(text, body):
    """The non-private members declared straight in a type (not in its nested types): at one indent in from it."""
    indent = 8 if re.search(r"^namespace ", text, re.M) else 4
    return re.finditer(r"^ {" + str(indent) + r"}" + MEMBER, body, re.M)


def code_only(text):
    """The text with its // and /// comments taken out, so a name in a comment isn't a use."""
    return re.sub(r"//[^\n]*", "", text)


def test_types(text):
    """The file's top-level classes and structs (namespace level, or none), each with its source and whether it holds tests."""
    ms = list(TOP_LEVEL.finditer(text))
    for i, m in enumerate(ms):
        body = text[m.start():ms[i + 1].start() if i + 1 < len(ms) else len(text)]
        yield m.group(1), body, bool(TEST_ATTR.search(body))


def test_helpers():
    """The tests' shared helpers: a file under the test roots with no test in it, or one declaring a class with no tests that
    another test file names (a LodShot helper in LodShotTests.cs). Returns the section's text and the helper files with no purpose
    line. Also lists the test classes' public statics other tests call."""
    files = {}
    for troot in TEST_ROOTS:
        for p in code_index.cs_files(troot):
            key = os.path.relpath(p, troot).replace("\\", "/")
            if len(TEST_ROOTS) > 1:
                key = os.path.basename(troot.rstrip("/\\")) + "/" + key
            files[key] = open(p, encoding="utf-8-sig", errors="replace").read()
    code = {rel: code_only(t) for rel, t in files.items()}

    def named_elsewhere(name, rel):
        return any(re.search(r"\b" + name + r"\b", c) for r, c in code.items() if r != rel)

    groups, missing, shared = {}, [], []
    for rel, text in sorted(files.items()):
        types = list(test_types(text))
        helpers = [(n, b) for n, b, has_tests in types if not has_tests and not n.endswith("Attribute")]
        is_helper = not TEST_ATTR.search(text) or any(named_elsewhere(n, rel) for n, _ in helpers)
        if not is_helper:
            # A test class's public statics that other test files call: stagers kept beside their tests.
            for name, body, has_tests in types:
                if has_tests:
                    for m in members(text, body):
                        if m.group(1) == "public" and " static " in m.group(0) and any(
                                re.search(r"\b" + name + r"\." + m.group(2) + r"\b", c) for r, c in code.items() if r != rel):
                            shared.append(f"`{name}.{m.group(2)}`")
            continue
        first = text.split("\n", 1)[0].rstrip("\r")
        p = PURPOSE.match(first)
        if not p:
            missing.append("tests: " + rel)
            continue
        listed = []
        for name, body in helpers:
            names = []
            for m in members(text, body):
                if m.group(2) not in (name, "ToString", "Equals", "GetHashCode") and m.group(2) not in names:
                    names.append(m.group(2))
            if names:
                listed.append(f"**{name}**: " + ", ".join(names[:24]) + (", …" if len(names) > 24 else ""))
        folder, stem = rel.split("/")[0], rel.split("/")[-1][:-3]
        extra = [n for n, _ in helpers if n != stem and helpers]
        line = f"- `{stem}`" + (f" ({', '.join(extra)})" if extra and len(extra) < 4 else "") + f": {p.group(1).strip()}"
        groups.setdefault(folder, []).append(line + (" " + "; ".join(listed) + "." if listed else ""))
    out = []
    for folder in sorted(groups):
        out += [f"### {folder}", ""] + groups[folder] + [""]
    if shared:
        out += ["### Kept beside their tests", "",
                "Public statics in test classes that other test files call: " + ", ".join(sorted(set(shared))) + "."]
    return "\n".join(out).rstrip("\n"), missing




def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--no-index", action="store_true")
    a = ap.parse_args()
    template = open(TEMPLATE, encoding="utf-8").read()
    notes, groups = read_notes()
    cmap, missing = code_map(notes)
    helpers, missing_helpers = test_helpers()
    missing += missing_helpers
    tmap, tool_problems = tools_map(groups)
    name = kitconfig.get("KIT_PROJECT_NAME") or os.path.basename((kitconfig.find_unity_project(REPO) or REPO).rstrip("/\\"))
    text = (template.replace("{{project-name}}", name).replace("{{code-map}}", cmap).replace("{{tools-map}}", tmap)
            .replace("{{test-helpers}}", helpers).replace("{{console}}", console_map()).rstrip("\n") + "\n")
    if missing:
        print("No `// Purpose:` first line in:\n  " + "\n  ".join(sorted(missing)))
    if tool_problems:
        print("Tools:\n  " + "\n  ".join(tool_problems))
    bad = bool(missing or tool_problems)
    if a.check:
        old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        print("onboarding.md is up to date" if old == text else "onboarding.md is OUT OF DATE: run tools/index/generate-onboarding.py")
        return 1 if old != text or bad else 0
    os.makedirs(GEN, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    counts = todo_status()
    if counts is not None:
        print(f"{code_index.repo_rel(STATUS_OUT)}: {counts}")
    print(f"onboarding.md: {len(text) // 1024} KB, {sum(1 for l in cmap.splitlines() if l.startswith('- '))} scripts, "
          f"{sum(1 for l in helpers.splitlines() if l.startswith('- '))} test helpers, "
          f"{sum(1 for l in tmap.splitlines() if l.startswith('- '))} tools")
    if not a.no_index:
        sys.argv = [sys.argv[0]]
        code_index.main()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
