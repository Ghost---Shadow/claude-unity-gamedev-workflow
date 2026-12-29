#!/usr/bin/env python3
"""
tools/process/offline_shots.py add <result.json> | status
The pictures owed by what was built with the editor closed: docs/plans/offline-shots.md is the index, docs/plans/offline-shots/ has
a file for each package (one ticked-off entry a picture, and what has nothing to see with its test) and the listing agents' notes
(set-ups the entries lean on, doubts). `add` takes the result of the offline-shots workflow (its task output file, or its bare
list). A package already listed is refused, so ticks are never written over; its line under "Still being built" goes. `status`
counts what's open and ticked, and writes the counts into the index, under "## Listed" (the last section of the index).
"""
import json
import os
import re
import sys

DOC = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs", "plans", "offline-shots.md"))
FOLDER = DOC[:-3]
NEW_INDEX = "# The pictures owed\n\n## Listed\n"


def flat(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def section(name, shots, nothing, notes, number):
    out = [f"# {name}: pictures owed", "", "*How to work through it: [the index](../offline-shots.md)."
           + (f" Set-ups and doubts: [{notes}]({notes})." if notes else "") + "*", ""]
    for shot in shots:
        number += 1
        out.append(f"- [ ] **S{number}** ({flat(shot['box'])}, {shot['mode']}) **{flat(shot['title'])}**")
        for label, key in (("Way", "way"), ("Must show", "shows"), ("Wrong if", "wrong"), ("Before", "before"), ("Why play", "why")):
            if flat(shot.get(key, "")):
                out.append(f"  - {label}: {flat(shot[key])}")
    if nothing:
        out += [""] * bool(shots) + ["Nothing to see:"] + [f"- {flat(n['what'])}: {flat(n['test'])}" for n in nothing]
    return out, number


def results(path):
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    return data.get("result", data) if isinstance(data, dict) else data


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.rstrip("\n") + "\n")


def index():
    return read(DOC) if os.path.exists(DOC) else NEW_INDEX


def packages():
    return sorted(n for n in os.listdir(FOLDER) if n.endswith(".md") and not n.startswith("notes-")) if os.path.isdir(FOLDER) else []


def add(path):
    text, files = index(), {}
    number = max([int(n) for name in packages() for n in re.findall(r"\*\*S(\d+)\*\*", read(os.path.join(FOLDER, name)))] or [0])
    for group in results(path):
        if group.get("failed"):
            print("FAILED, not listed:", ", ".join(group["group"]))
            continue
        stray = {s["package"] for s in group["shots"] + group["nothing"]} - set(group["group"])
        if stray:
            sys.exit(f"entries for a package that isn't in the group, nothing written: {sorted(stray)}")
        notes = ""
        if group.get("notes", "").strip():
            notes = f"notes-{group['group'][0]}.md"
            files[notes] = f"# Notes with the pictures of {', '.join(group['group'])}\n\n" + group["notes"].strip()
        for name in group["group"]:
            if f"{name}.md" in packages() or f"{name}.md" in files:
                sys.exit(f"{name} is listed already: edit docs/plans/offline-shots/{name}.md by hand")
            shots = [s for s in group["shots"] if s["package"] == name]
            nothing = [n for n in group["nothing"] if n["package"] == name]
            lines, number = section(name, shots, nothing, notes, number)
            files[f"{name}.md"] = "\n".join(lines)
            text = re.sub(rf"^- `{re.escape(name)}`.*\n", "", text, flags=re.M)
            print(f"{name}: {len(shots)} pictures, {len(nothing)} with nothing to see")
    for name, body in files.items():
        write(os.path.join(FOLDER, name), body)
    write(DOC, text)
    status()


def status():
    rows, open_all = [], 0
    for name in packages():
        body = read(os.path.join(FOLDER, name))
        todo, done = body.count("- [ ] **S"), body.count("- [x] **S")
        open_all += todo
        rows.append(f"| [{name[:-3]}](offline-shots/{name}) | {todo} | {done} |")
    text = index()
    at = text.find("## Listed")
    head = text[:at] if at >= 0 else text.rstrip("\n") + "\n\n"
    write(DOC, head + f"## Listed: {open_all} open\n*Written by `offline_shots.py status`.*\n\n| Package | Open | Ticked |\n|---|---|---|\n" + "\n".join(rows))
    print(f"{open_all} pictures open in {len(rows)} packages")


if __name__ == "__main__":
    if sys.argv[1:2] == ["add"] and len(sys.argv) == 3:
        add(sys.argv[2])
    elif sys.argv[1:] == ["status"]:
        status()
    else:
        sys.exit(__doc__)
