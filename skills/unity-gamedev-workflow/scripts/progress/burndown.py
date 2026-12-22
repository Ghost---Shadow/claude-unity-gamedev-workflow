"""Burndown chart, playtest-notes chart and ETA, drawn from git history and embedded in README.md.

The burndown: for each day in the repo's history, at that day's last commit, the open boxes in todo.md ("- [ ]") and in
todo.md plus todo-later.md, and the built ones (todo-done.md, its archives in docs/archive, todo.md's ticked boxes).

The playtest notes: every note added to playtest-issues.md (a top-level "- " or "* " line), dated by its report id
(YYYYMMDD-hhmmss) where it has one and by its commit otherwise, counted per week, as a scatter with a moving average (the
mean of the last WINDOW weekly points, this week's so far included). The average's recent change says whether fewer notes
are coming in; the forecast follows it down while it falls and holds it flat while it rises.

The ETA: from today, each working day (KIT_WORK_DAY; other days worked are overtime, never planned on) takes off the pace
(boxes built on working days per working day, over the last PACE_DAYS days; a day that closes many times the usual day's boxes
is bookkeeping, a move between files, and is left out), and every day adds the projected notes for its week times boxes per note
(how many boxes the newest "Playtest" section of todo.md and todo-later.md made from the notes in playtest-issues.md as it
stood when that section was written, the section's boxes too: as first written, before ticked ones moved to todo-done.md). The day the open count reaches 0 is the ETA; none if it never does within two years.

    python tools/progress/burndown.py            writes docs/progress/burndown.png, playtest-notes.png and the README section
    python tools/progress/burndown.py --print    the numbers only

The README section sits between <!-- burndown:start --> and <!-- burndown:end --> (added at the end the first time). Run it at
week start and at week wrap-up (docs/process/checklists/week-start.md, week-wrap-up.md). Needs matplotlib for the charts
(`pip install matplotlib`); --print needs nothing.

Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
  KIT_WORK_DAY               the user's working day(s), names or numbers (Monday = 0), comma-separated   default monday
  KIT_BURNDOWN_WINDOW        the moving average is the mean of the last this-many weekly points          default 5
  KIT_BURNDOWN_SLOPE_WEEKS   the average's change over this many weeks says rising or falling             default 4
  KIT_BURNDOWN_PACE_DAYS     the pace is measured over this many calendar days                           default 14
  KIT_PROJECT_NAME           the chart's title                                                            default the repo folder's name
  KIT_README                 the file the section is embedded in, relative to the repo root               default README.md
  KIT_PROGRESS_DIR           where the charts go, relative to the repo root                               default docs/progress
"""
import collections
import datetime as dt
import os
import re
import subprocess
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import kitconfig  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROGRESS = os.path.join(ROOT, *kitconfig.get("KIT_PROGRESS_DIR", "docs/progress").replace("\\", "/").split("/"))
PNG = os.path.join(PROGRESS, "burndown.png")
NOTES_PNG = os.path.join(PROGRESS, "playtest-notes.png")
README = os.path.join(ROOT, kitconfig.get("KIT_README", "README.md"))
NAME = kitconfig.get("KIT_PROJECT_NAME") or os.path.basename(ROOT)
START, END = "<!-- burndown:start -->", "<!-- burndown:end -->"
PACE_DAYS = kitconfig.get_int("KIT_BURNDOWN_PACE_DAYS", 14)
WINDOW = max(1, kitconfig.get_int("KIT_BURNDOWN_WINDOW", 5))  # the moving average: the mean of the last WINDOW weekly points
SLOPE_WEEKS = max(1, kitconfig.get_int("KIT_BURNDOWN_SLOPE_WEEKS", 4))  # the average's change over these weeks says rising or falling
HORIZON_DAYS = 730
WORK_DAYS = kitconfig.work_days()  # weekday numbers, Monday = 0; any other day worked is overtime
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WORK_TEXT = "/".join(DAY_NAMES[d][:3] for d in WORK_DAYS) or "none"
OPEN = re.compile(r"^\s*- \[ \]", re.M)
DONE = re.compile(r"^\s*- \[[xX]\]", re.M)
BOX = re.compile(r"^\s*- \[[ xX]\]", re.M)
NOTE = re.compile(r"^[-*] \S")
REPORT_ID = re.compile(r"\b20\d{6}-\d{6}\b")
AUTOMATIC = "(automatic note)"  # a line the game wrote itself (a hitch, a slow frame) carries this: it isn't the user's note
REPORT_DATE = re.compile(r"\b(20\d{2})(\d{2})(\d{2})-\d{6}\b")


def read(path):
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout


# ---------------------------------------------------------------- the burndown's history

def last_commit_per_day():
    days = {}
    for line in git("log", "--format=%H %ad", "--date=short", "--", "todo.md", "todo-done.md", "todo-later.md").splitlines():
        sha, day = line.split()
        days.setdefault(day, sha)  # newest first, so the first seen is the day's last
    return sorted(days.items())


def count(sha):
    todo = git("show", f"{sha}:todo.md")
    done = git("show", f"{sha}:todo-done.md")
    # Older sections of todo-done.md get archived to docs/archive/todo-done-*.md: they still count as built.
    for path in git("ls-tree", "--name-only", sha, "docs/archive/").split():
        if os.path.basename(path).startswith("todo-done"):
            done += git("show", f"{sha}:{path}")
    later = git("show", f"{sha}:todo-later.md")
    return len(OPEN.findall(todo)), len(OPEN.findall(later)), len(DONE.findall(todo)) + len(DONE.findall(done))


def series():
    rows = []
    for day, sha in last_commit_per_day():
        o, later, d = count(sha)
        rows.append((dt.date.fromisoformat(day), o, o + later, d))
    return rows


# ---------------------------------------------------------------- the playtest notes

def monday(day):
    return day - dt.timedelta(days=day.weekday())


def notes_per_week():
    """Notes added to playtest-issues.md, per week (Monday), dated by their report id where they have one. Each counts once, the first
    time it appears (an edit to an old note isn't a new one), and the game's own automatic lines don't count."""
    weeks = collections.Counter()
    commit_day = None
    seen = set()
    for line in git("log", "--reverse", "--format=@@%ad", "--date=short", "-p", "--", "playtest-issues.md").splitlines():
        if line.startswith("@@20"):
            commit_day = dt.date.fromisoformat(line[2:].strip())
            continue
        if not line.startswith("+") or line.startswith("+++") or not NOTE.match(line[1:]):
            continue
        if AUTOMATIC in line:
            continue
        rid = REPORT_ID.search(line)
        key = rid.group(0) if rid else re.sub(r"\W+", " ", line[1:]).strip().lower()[:80]
        if key in seen:
            continue
        seen.add(key)
        m = REPORT_DATE.search(line)
        day = commit_day
        if m:
            try:
                day = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                pass
        weeks[monday(day)] += 1
    if not weeks:
        return []
    first, last = min(weeks), monday(dt.date.today())
    out, w = [], first
    while w <= last:
        out.append((w, weeks.get(w, 0)))
        w += dt.timedelta(days=7)
    return out


def moving_average(weeks):
    """The moving average: at each weekly point, the mean of that point and the WINDOW - 1 before it (fewer at the start).
    [(week, average)]. This week's point, so far, counts (the chart shows it hollow)."""
    out = []
    for i, (w, _) in enumerate(weeks):
        win = [n for _, n in weeks[max(0, i - WINDOW + 1):i + 1]]
        out.append((w, sum(win) / len(win)))
    return out


def trend(weeks):
    """(the average's change per week over the last SLOPE_WEEKS, the average now). The forecast (projected_notes)
    follows that change down while it falls and holds the average flat while it rises."""
    series = moving_average(weeks)
    if not series:
        return 0.0, 0.0
    span = min(SLOPE_WEEKS, len(series) - 1)
    slope = (series[-1][1] - series[-1 - span][1]) / span if span else 0.0
    return slope, series[-1][1]


def projected_notes(slope, now, weeks_ahead):
    """Notes a week, weeks_ahead from now: a falling average goes on falling at its slope to 0; a rising one is held flat."""
    return max(0.0, now + min(0.0, slope) * weeks_ahead)


def boxes_per_note():
    """How many boxes the newest playtest list made: the boxes in todo.md's newest "Playtest" section and todo-later.md's
    "From playtest" block of the same number, over the notes in playtest-issues.md at the commit that wrote the section."""
    todo, later, issues = read("todo.md"), read("todo-later.md"), read("playtest-issues.md")
    m = re.search(r"^## (\d+)\. Playtest (\d+)[^\n]*$", todo, re.M)
    if m:
        # The notes the list was made from: playtest-issues.md as it stood when the section was first written (the file
        # is emptied for the next playtest afterwards, so today's copy holds only the newer reports).
        first = git("log", "--reverse", "--format=%H", "-S", m.group(0), "--", "todo.md").split()
        if first:
            try:
                issues = git("show", first[0] + ":playtest-issues.md")
            except Exception:
                pass
            # The boxes too, as the section was written: ticked boxes later move to todo-done.md, which would shrink it.
            try:
                then = git("show", first[0] + ":todo.md")
                tm = next((x for x in re.finditer(r"^## (\d+)\. Playtest (\d+)[^\n]*$", then, re.M) if x.group(0) == m.group(0)), None)
                if tm:
                    todo, m = then, tm
            except Exception:
                pass
    notes = sum(1 for l in issues.splitlines() if NOTE.match(l))
    if not m or not notes:
        return 0.6, 0, 0
    rest = todo[m.end():]
    nxt = re.search(r"^## ", rest, re.M)
    boxes = len(BOX.findall(rest[:nxt.start()] if nxt else rest))
    lm = re.search(rf"^### From playtest {m.group(2)}\b[^\n]*$", later, re.M)
    if lm:
        lrest = later[lm.end():]
        lnxt = re.search(r"^#{2,3} ", lrest, re.M)
        boxes += len(BOX.findall(lrest[:lnxt.start()] if lnxt else lrest))
    return boxes / notes, boxes, notes


# ---------------------------------------------------------------- the forecast

def working_days(a, b):
    """Working days after a, up to and including b."""
    return sum(1 for n in range(1, (b - a).days + 1) if (a + dt.timedelta(days=n)).weekday() in WORK_DAYS)


BULK_TIMES = 3.0  # a day closing more than this many times the usual day's boxes is bookkeeping (a move), not building
BULK_DAYS = 60  # the usual day: the median of the days that built something, over this many calendar days


def bookkeeping_cap(rows):
    """The most boxes one day can count as built: BULK_TIMES the median of the nonzero days of the last BULK_DAYS. A day that
    moves hundreds of boxes into todo-done.md would otherwise make the pace several times too high for weeks."""
    today = rows[-1][0]
    ds = sorted(rows[i][3] - rows[i - 1][3] for i in range(1, len(rows)) if rows[i][0] >= today - dt.timedelta(days=BULK_DAYS))
    ds = [d for d in ds if d > 0]
    return BULK_TIMES * ds[len(ds) // 2] if ds else float("inf")


def pace(rows):
    """Boxes built on working days, per working day, over the last PACE_DAYS calendar days. Overtime (boxes built on
    other days) still closes boxes in the chart, but the forecast doesn't count on it; nor does a bookkeeping day
    (see bookkeeping_cap)."""
    today = rows[-1][0]
    cap = bookkeeping_cap(rows)
    recent = [i for i, r in enumerate(rows) if r[0] >= today - dt.timedelta(days=PACE_DAYS)]
    built = sum(d for i in recent if i > 0 and rows[i][0].weekday() in WORK_DAYS
                for d in [rows[i][3] - rows[i - 1][3]] if d <= cap)
    return built / max(1, working_days(rows[recent[0]][0], today))


def project(start_day, open_now, per_day, slope, now_notes, ratio):
    """Day by day: working days take off the pace, every day adds its week's projected notes times boxes per note.
    The projected line, and the day it reaches 0 (None within HORIZON_DAYS)."""
    line, left, day = [(start_day, open_now)], float(open_now), start_day
    this_week = monday(start_day)
    for _ in range(HORIZON_DAYS):
        day += dt.timedelta(days=1)
        weeks_ahead = (monday(day) - this_week).days / 7
        left += projected_notes(slope, now_notes, weeks_ahead) * ratio / 7
        if day.weekday() in WORK_DAYS:
            left -= per_day
        line.append((day, max(0.0, left)))
        if left <= 0:
            return line, day
    return line[:120], None


# ---------------------------------------------------------------- drawing

def plt_():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def draw_burndown(rows, line_todo, eta_todo, line_all, eta_all):
    plt = plt_()
    days = [r[0] for r in rows]
    fig, ax = plt.subplots(figsize=(9, 4), dpi=110)
    ax.plot(days, [r[1] for r in rows], color="#d9822b", lw=2, label="Open: todo.md")
    ax.plot(days, [r[2] for r in rows], color="#2b7a9b", lw=2, label="Open: todo.md + todo-later.md")
    ax.plot([d for d, _ in line_todo], [v for _, v in line_todo], color="#d9822b", lw=1.5, ls="--",
            label=f"todo.md done: {eta_todo:%d %b %Y}" if eta_todo else "todo.md: not at this pace")
    ax.plot([d for d, _ in line_all], [v for _, v in line_all], color="#2b7a9b", lw=1.5, ls="--",
            label=f"Both done: {eta_all:%d %b %Y}" if eta_all else "Both: not at this pace")
    ax.set_ylim(bottom=0)
    ax.grid(alpha=0.25)
    ax.legend(loc="upper left", frameon=False)
    ax.set_title(f"{NAME}: burndown, with new notes projected (working days: {WORK_TEXT}; other days overtime)")
    fig.autofmt_xdate()
    fig.tight_layout()
    os.makedirs(os.path.dirname(PNG), exist_ok=True)
    fig.savefig(PNG)
    plt.close(fig)


def draw_notes(weeks, slope, now_notes):
    plt = plt_()
    this_week = monday(dt.date.today())
    fig, ax = plt.subplots(figsize=(9, 3.6), dpi=110)
    full = [(w, n) for w, n in weeks if w < this_week]
    part = [(w, n) for w, n in weeks if w >= this_week]
    ax.scatter([w for w, _ in full], [n for _, n in full], color="#2b7a9b", s=36, label="Notes reported that week")
    if part:
        ax.scatter([w for w, _ in part], [n for _, n in part], facecolors="none", edgecolors="#2b7a9b", s=36,
                   label="This week, so far")
    series = moving_average(weeks)
    word = "falling" if slope < 0 else "rising" if slope > 0 else "flat"
    ax.plot([w for w, _ in series], [v for _, v in series], color="#d9822b", lw=2,
            label=f"Moving average (last {WINDOW} points): {word}, {slope:+.0f} a week")
    if series:
        ahead = [series[-1][0] + dt.timedelta(days=7 * k) for k in range(0, 10)]
        ax.plot(ahead, [projected_notes(slope, now_notes, k) for k in range(len(ahead))], color="#d9822b", lw=1.5, ls="--",
                label=f"Forecast: from about {now_notes:.0f} a week" + (", following the fall" if slope < 0 else ", held flat"))
    ax.set_ylim(bottom=0)
    ax.grid(alpha=0.25)
    ax.legend(loc="upper left", frameon=False)
    ax.set_title("Playtest notes per week (playtest-issues.md)")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(NOTES_PNG)
    plt.close(fig)


# ---------------------------------------------------------------- the README

def section(rows, per_day, eta_todo, eta_all, slope, now_notes, ratio, boxes, notes):
    today, open_todo, open_all, built = rows[-1]
    when = lambda d: f"{d:%A %d %B %Y}" if d else "not at this pace (new boxes come in as fast as they're built)"
    word = "falling" if slope < 0 else "rising" if slope > 0 else "flat"
    return "\n".join([
        START,
        "## Burndown",
        "",
        "![Burndown](docs/progress/burndown.png)",
        "",
        f"**ETA, todo.md: {when(eta_todo)}.** **With todo-later.md: {when(eta_all)}.**",
        "",
        f"As of {today:%d %B %Y}: {open_todo} open in todo.md, {open_all} with todo-later.md, {built} built in all. "
        f"The pace is {per_day:.0f} boxes built a working day over the last {PACE_DAYS} days (working days: {WORK_TEXT}; "
        "boxes built on other days are overtime and aren't counted on). The dashed lines take off that pace and add the new boxes the playtest notes are "
        "expected to bring (below).",
        "",
        "![Playtest notes per week](docs/progress/playtest-notes.png)",
        "",
        f"Playtest notes are **{word}**: {slope:+.0f} a week over the last {SLOPE_WEEKS} weeks of its moving average (the mean of the last {WINDOW} weekly points), about {now_notes:.0f} "
        f"a week now. The newest list made {boxes} boxes from {notes} notes ({ratio:.2f} a note), so that's about "
        f"{now_notes * ratio:.0f} new boxes a week now" + (", falling with the average." if slope < 0 else ", held flat while it rises."),
        "",
        "*Drawn by `python tools/progress/burndown.py` from the git history of `todo.md`, `todo-later.md`, `todo-done.md` "
        "and `playtest-issues.md`.*",
        END,
    ])


def embed(text):
    with open(README, encoding="utf-8", newline="") as f:
        readme = f.read()
    nl = "\r\n" if "\r\n" in readme else "\n"
    text = text.replace("\n", nl)
    if START in readme and END in readme:
        readme = readme[:readme.index(START)] + text + readme[readme.index(END) + len(END):]
    else:
        readme = readme.rstrip() + nl + nl + text + nl
    with open(README, "w", encoding="utf-8", newline="") as f:
        f.write(readme)


def main():
    rows = series()
    if not rows:
        print("No history of todo.md / todo-done.md / todo-later.md in git yet: commit them first.")
        return
    per_day = pace(rows)
    weeks = notes_per_week()
    slope, now_notes = trend(weeks)
    ratio, boxes, notes = boxes_per_note()
    today = rows[-1][0]
    line_todo, eta_todo = project(today, rows[-1][1], per_day, slope, now_notes, ratio)
    line_all, eta_all = project(today, rows[-1][2], per_day, slope, now_notes, ratio)
    if "--print" in sys.argv:
        for w, n in weeks:
            print("week", w, "notes", n)
        print(f"trend {slope:+.1f}/week, now {now_notes:.0f}/week; {boxes} boxes from {notes} notes = {ratio:.2f}")
        print(f"built per working day {per_day:.1f}; ETA todo {eta_todo}, with later {eta_all}")
        return
    draw_burndown(rows, line_todo, eta_todo, line_all, eta_all)
    draw_notes(weeks, slope, now_notes)
    embed(section(rows, per_day, eta_todo, eta_all, slope, now_notes, ratio, boxes, notes))
    print(f"wrote the charts and README.md: ETA todo {eta_todo}, with later {eta_all}; notes {slope:+.1f}/week")


if __name__ == "__main__":
    main()
