#!/usr/bin/env python3
"""At the week's end, move todo.md's finished work word for word into that week's own file, docs/archive/todo-done-YYYYMMDD.md, so todo.md stays small.

    python tools/process/move_done.py                     dry run: what would move, by section
    python tools/process/move_done.py --apply             move it, and remake todo-done.md, the short list of the weeks' files
    python tools/process/move_done.py --apply --week 20261221   into another week's file

The file is named for the day the week began: the newest "(from YYYY-MM-DD" in a "## N." heading that isn't after today.
What moves: a ticked box with everything indented under it (unless something under it is still open); a ticked box under an open one; and a
section or subsection with no open box left, heading and notes too, except the newest section, which is this week's.
A box left open in a section that others leave keeps its id in its own text ("- [ ] 12b-3: ..."), so the ids the user cites hold.

Run it from anywhere; it works on the repo root's files. Copy the ticked boxes' report pictures into human review first.

Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
  KIT_TODO_FILE        the open list, relative to the repo root       default todo.md
  KIT_TODO_DONE_FILE   the list of the weeks' files                   default todo-done.md
  KIT_ARCHIVE_DIR      where the weeks' files go                      default docs/archive
"""
import datetime
import glob
import os
import re
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TODO = kitconfig.get("KIT_TODO_FILE", "todo.md")
DONE = kitconfig.get("KIT_TODO_DONE_FILE", "todo-done.md")
ARCHIVE = kitconfig.get("KIT_ARCHIVE_DIR", "docs/archive")
BOX = re.compile(r"^(\s*)- \[([ xX])\] ")
ID = re.compile(r"^- \[[ xX]\] (\d+[a-z]*(?:-[a-z]+)?-\d+)\b")
SECTION = re.compile(r"^## (\d+)\. ")
PART = re.compile(r"^### (\d+[a-z]*(?:-[a-z]+)?)\. ")
BEGAN = re.compile(r"^## \d+\. .*?\(from (\d{4}-\d{2}-\d{2})")


def week_of(lines, today):
    days = [m.group(1) for m in map(BEGAN.match, lines) if m and m.group(1) <= today.isoformat()]
    return max(days).replace("-", "") if days else today.strftime("%Y%m%d")


def indent(line):
    return len(line) - len(line.lstrip())


def under(lines, at, end):
    """The end of the box at `at`: it, and all that's indented further under it (blank lines between them too)."""
    last = at
    for i in range(at + 1, end):
        if not lines[i].strip():
            continue
        if indent(lines[i]) <= indent(lines[at]):
            break
        last = i
    return last + 1


def is_open(line):
    m = BOX.match(line)
    return bool(m) and m.group(2) == " "


def is_ticked(line):
    m = BOX.match(line)
    return bool(m) and m.group(2) in "xX"


def split(lines):
    """(what stays, what moves, a report line for each section touched). What moves is (heading, its lines) in order."""
    heads = [i for i, l in enumerate(lines) if SECTION.match(l) or PART.match(l) or re.match(r"^#{1,2} ", l)]
    units = [(h, heads[k + 1] if k + 1 < len(heads) else len(lines)) for k, h in enumerate(heads)]
    sections = [int(SECTION.match(lines[h]).group(1)) for h, _ in units if SECTION.match(lines[h])]
    newest = max(sections, default=None)
    stay, moved, report = lines[:heads[0]] if heads else list(lines), [], []
    whole_until = None
    for k, (h, end) in enumerate(units):
        section, part = SECTION.match(lines[h]), PART.match(lines[h])
        if not section and not part:
            stay += lines[h:end]
            continue
        # A section's own end is its last part's.
        reach = end
        if section:
            for h2, e2 in units[k + 1:]:
                if not PART.match(lines[h2]):
                    break
                reach = e2
        if whole_until is not None and h < whole_until:
            moved.append((lines[h], lines[h + 1:end]))
            continue
        whole_until = None
        this_week = section and int(section.group(1)) == newest
        had_box = any(BOX.match(l) for l in lines[h:reach])
        if not this_week and not any(is_open(l) for l in lines[h:reach]) and (section or had_box or part):
            if section:
                whole_until = reach
            moved.append((lines[h], lines[h + 1:end]))
            report.append("%s: all of it" % (section or part).group(1))
            continue
        # Part of it: box by box.
        key = (section or part).group(1)
        goes, kept, ticked, number, body = [], [lines[h]], 0, 0, h + 1
        tops = [i for i in range(h + 1, end) if BOX.match(lines[i]) and indent(lines[i]) == 0]
        leaving = any(is_ticked(lines[i]) and not any(is_open(l) for l in lines[i:under(lines, i, end)]) for i in tops)
        i = body
        parent = None
        while i < end:
            line = lines[i]
            if BOX.match(line):
                stop = under(lines, i, end)
                if indent(line) == 0:
                    number += 1
                    parent = None
                    if leaving and is_open(line) and not ID.match(line):
                        line = "- [ ] %s-%d: %s" % (key, number, line[6:])
                if is_ticked(line) and not any(is_open(l) for l in lines[i:stop]):
                    if indent(line) > 0 and parent:
                        goes.append("*Under %s:*" % parent)
                        parent = None
                    goes += lines[i:stop]
                    ticked += 1
                    i = stop
                    continue
                if indent(line) == 0:
                    m = ID.match(line)
                    parent = m.group(1) if m else line[6:66]
            kept.append(line)
            i += 1
        stay += kept
        if goes:
            moved.append((lines[h], goes))
            report.append("%s: %d ticked" % (key, ticked))
    return stay, moved, report


def page(week, moved, now):
    """The week's file after a move: `now` is what it held."""
    day = "%s-%s-%s" % (week[:4], week[4:6], week[6:])
    out = now.rstrip("\n").split("\n") if now else ["# Done in the week from %s" % day, "", "*Moved word for word from `todo.md`; `todo-done.md` lists every week's file.*"]
    for head, body in moved:
        while body and not body[-1].strip():
            body = body[:-1]
        out += ["", "#" + head if head.startswith("## ") else head] + ([""] if body and body[0].strip() else []) + body
    return "\n".join(out) + "\n"


def index():
    """todo-done.md: every week's file, the newest first, with its sections and how much is in it."""
    out = ["# Done", "",
           "What's built, by the week it was finished in: one file a week in `docs/archive/`, moved there word for word at the week's end by `python tools/process/move_done.py --apply`, which also writes this list. "
           "What to build next is in `todo.md`; what's on hold is in `todo-later.md`. To find a box by its id: `grep -n \"12b-3\" docs/archive/todo-done-*.md`.", "",
           "| Week from | Boxes | Sections |", "|---|---|---|"]
    for path in sorted(glob.glob(ARCHIVE + "/todo-done-2*.md"), reverse=True):
        text = open(path, encoding="utf-8").read()
        week = re.search(r"(\d{8})", os.path.basename(path)).group(1)
        keys = []
        for m in re.finditer(r"^#{2,5} (?:From todo\.md )?(\d+)[a-z]*(?:-[a-z]+)?\b", text, re.M):
            if m.group(1) not in keys:
                keys.append(m.group(1))
        out.append("| [%s-%s-%s](%s) | %d | %s |" % (week[:4], week[4:6], week[6:], path.replace("\\", "/"), len(re.findall(r"^\s*- \[[xX]\]", text, re.M)), ", ".join(keys) or "by feature"))
    return "\n".join(out) + "\n"


def main():
    os.chdir(ROOT)
    lines = open(TODO, encoding="utf-8").read().split("\n")
    week = sys.argv[sys.argv.index("--week") + 1] if "--week" in sys.argv else week_of(lines, datetime.date.today())
    assert re.fullmatch(r"\d{8}", week), "--week takes YYYYMMDD"
    stay, moved, report = split(lines)
    path = "%s/todo-done-%s.md" % (ARCHIVE, week)
    print("\n".join(report) or "nothing to move")
    print("%d of %d lines to %s" % (len(lines) - len(stay), len(lines), path))
    if "--apply" not in sys.argv:
        return
    if os.path.exists(DONE) and re.search(r"^\s*- \[[xX]\]", open(DONE, encoding="utf-8").read(), re.M):
        sys.exit("todo-done.md still holds boxes, and this rewrites it: move them into %s/todo-done-YYYYMMDD.md files first" % ARCHIVE)
    if moved:
        os.makedirs(ARCHIVE, exist_ok=True)
        now = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
        open(path, "w", encoding="utf-8", newline="\n").write(page(week, moved, now))
        open(TODO, "w", encoding="utf-8", newline="\n").write("\n".join(stay))
    open(DONE, "w", encoding="utf-8", newline="\n").write(index())


if __name__ == "__main__":
    main()
