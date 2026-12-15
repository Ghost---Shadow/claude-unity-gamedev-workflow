#!/usr/bin/env python3
"""Move todo.md's ticked boxes, word for word, to todo-done.md (week wrap-up).

    python tools/process/move_done.py            dry run: per section, how many boxes are ticked and open, and what would be stamped
    python tools/process/move_done.py --apply    stamp, then move

Boxes ("- [x] ...") are grouped under the section (`## 12. Title`) or sub-section (`### 12b. Title`) they sit in. In a section that
is part done, every open box that has no id of its own yet is first stamped with its current one, "- [ ] 12b-3: ...", where the number
is the box's place in its section counting the ticked ones too, so that the ids the user knows still hold after the ticked boxes
have gone. A section with nothing ticked is left alone. The moved boxes go into todo-done.md, each section's heading as a "####"
line over its boxes, under a new "### Moved from todo.md, <date>" block placed right after the first line of todo-done.md that
starts with KIT_DONE_HEADING (default "## Built since"); with no such line the block is added at the end of the file.

Run it from anywhere; it works on the repo root's files. Copy the ticked boxes' report pictures into human review first.

Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
  KIT_TODO_FILE        the open list, relative to the repo root                              default todo.md
  KIT_TODO_DONE_FILE   the done list                                                         default todo-done.md
  KIT_DONE_HEADING     the todo-done heading (a line prefix) the new block goes under         default "## Built since"
"""
import datetime
import os
import re
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TODO = os.path.join(ROOT, kitconfig.get("KIT_TODO_FILE", "todo.md"))
DONE = os.path.join(ROOT, kitconfig.get("KIT_TODO_DONE_FILE", "todo-done.md"))
HEADING = kitconfig.get("KIT_DONE_HEADING", "## Built since")
BOX = re.compile(r"^- \[([ xX])\] ")
HAS_ID = re.compile(r"^- \[[ xX]\] \d+[a-z]?(?:-[a-z]+)?-\d+:")
H2 = re.compile(r"^## (\d+)\.")
H3 = re.compile(r"^### (\d+[a-z]?(?:-[a-z]+)?)\.")


def main():
    apply = "--apply" in sys.argv
    lines = open(TODO, encoding="utf-8").read().split("\n")
    units = []  # [key, heading line index, [box line indices]]
    cur = None
    for i, l in enumerate(lines):
        m = H2.match(l) or (H3.match(l) if cur is not None else None)
        if m:
            cur = [m.group(1), i, []]
            units.append(cur)
        elif cur is not None and BOX.match(l):
            cur[2].append(i)
    moved, stamped, report = [], 0, []
    for key, head, boxes in units:
        ticked = [i for i in boxes if lines[i][3] in "xX"]
        opened = [i for i in boxes if lines[i][3] == " "]
        if not ticked:
            continue
        report.append("%s: %d ticked, %d open" % (key, len(ticked), len(opened)))
        for n, i in enumerate(boxes, 1):
            if lines[i][3] == " " and not HAS_ID.match(lines[i]):
                lines[i] = "- [ ] %s-%d: %s" % (key, n, lines[i][6:])
                stamped += 1
        moved.append((lines[head], [lines[i] for i in ticked], ticked))
    print("\n".join(report))
    print("stamped", stamped, "moving", sum(len(t) for _, t, _ in moved), "(dry run: --apply to do it)" if not apply else "")
    if not apply or not moved:
        return 0
    drop = set(i for _, _, t in moved for i in t)
    open(TODO, "w", encoding="utf-8", newline="\n").write("\n".join(l for i, l in enumerate(lines) if i not in drop))
    done = open(DONE, encoding="utf-8").read().split("\n")
    at = next((i + 1 for i, l in enumerate(done) if l.startswith(HEADING)), len(done))
    block = ["", "### Moved from todo.md, %s" % datetime.date.today().isoformat(), "",
             "*Ticked boxes moved word for word. Open boxes left behind in a part-done section carry their id in their own text "
             "(\"12b-3: ...\"), so the ids hold.*"]
    for head, ticked_lines, _ in moved:
        block += ["", "#### " + head.lstrip("# ").strip(), ""] + ticked_lines
    done[at:at] = block
    open(DONE, "w", encoding="utf-8", newline="\n").write("\n".join(done))
    return 0


if __name__ == "__main__":
    sys.exit(main())
