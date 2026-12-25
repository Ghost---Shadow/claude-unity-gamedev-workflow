*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# <Project>: To do

*Sample from the unity-gamedev-workflow kit: adapt to your project. The layout is the lesson; the boxes below are invented.*

*What to build next, and only that, as boxes to tick.*

- **Built:** `todo-done.md` lists the weeks' files, `docs/archive/todo-done-YYYYMMDD.md`.
- **On hold, waiting or parked:** `todo-later.md`.
- **For a human:** `todo-human.md`.
- **Waiting for triage:** `playtest-issues.md` (the user's own notes; never edited by agents).
- **Before reporting to master:** `docs/process/checklists/agent-wrap-up.md`

Keep todo thin. It is not for writing reports.

Project-wide rules that apply to every box go here as one line each (for example: banned words, a file-size cap).

---

## NN. Playtest NN (dates, the build played): the week's mode

*The user's list is in `playtest-issues.md`. A note's id (`<report-id>`) is its report folder (`picture.png`, `details.txt`). Read the picture before building the box. Notes with no id are quoted. No line numbers: use the id.*

**The user's rule this week (their words):** for example "bug bash and tweaks only". Every box starts with one tag: **[bug]** something broken; **[tweak]** a small change to something that exists; **[later]** new or big, not this week (all in NNz); **[priority]** the user's priority list, built first, refactors included. A question the user asked ("is this a bug or a feature?") is a box that says "find out, fix if a bug". Where notes disagree, the later one wins.

### NN-priority. The user's "Priority" bullets (first)
- [x] **[priority]** The user's words, quoted. *(done: `<hash>`: what was built; the test that covers it)*
- [ ] **[priority]** Investigate, then refactor once NNd's fixes are merged: "<the user's words>". List the failure shapes of this playtest's notes in that area and what they share. Right result: a short doc of the shapes, then the refactor with a test per shape.

### NNa. Errors in the log
*`Player.log`: N exceptions, M error lines (the triage of the log, counted by source).*
- [ ] **[bug]** `<ExceptionType>: <message>` from `<Class.Method()>`, xN in the log: `<path to file>` changes a list while looping over it; loop over a copy. Right result: the log is clean after the same play; a test calls the method with a list that changes.

### NNb. A feature area (roads, menus, fights, ...)
- [ ] **[bug]** What is wrong, in the user's words (`<report-id>`): the cause if known; the fix; **Right result:** one line saying what done looks like, checkable by a test or a picture ("both lanes the same width; a test on the widths; a before/after picture").
  - *Watch (F-NN):* a predicted playtest note, in the user's voice, with the line that answers it ("It floats on the slope": every new thing sits on the ground, a test runs the float finder over the yard).
- [ ] **[tweak]** The pad's buttons clash (`<report-id>`).
  - **Decide: one job for each button.** The options in one line each. **Default (taken unless the user says otherwise):** option 1, because ... *Decided (the user, `<date>`): ...* (add this once they answer; leave the default until then.)
- [x] **[tweak]** A finished box keeps its place until the week's end, when it moves to the week's own `docs/archive/todo-done-YYYYMMDD.md`. *(done: `<hash>`: one line of how)*

### NNc. Numbered gates (a pattern found by the forecast, applying to many boxes)
- [ ] **Gate 1: everything placed is on the ground, clear of doors and roads.** Every box that places a thing runs the float and overlap finders; a thing that fails is not done.

### NNy. For another session (the area's owner builds it)
- [ ] **[tweak]** A box another session owns, with its session's name; the owner ticks it.

### NNz. Later (not this week)
- [ ] **[later]** New or big work the user named, parked with the reason; it moves to `todo-later.md` when the week ends.

---

## NN-1. The previous section (older sections stay below the newest, until their boxes are done)
- [ ] **[bug]** A box that is still open from last time, with the note on why: *(partly, `<date>`: what is done; what waits for what)*.
