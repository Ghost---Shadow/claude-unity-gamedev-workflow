*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# Human review

The user asks for one place to scroll through everything that was done: one markdown per week where every done task has at least one section, each with a before/after picture pair, so they can flag visual glitches quickly. Claude looks at every picture first and fixes errors before handing it over. The master session adds each section as soon as its task is merged, not at the end of the week.

## How it works
- One file per day, named for the day the work merged: `YYYY-MM-DD.md` (start from `YYYY-MM-DD.md` in this folder). Pictures go beside it in `YYYY-MM-DD/`, named `<report-id or box-id>-before.jpg` and `-after.jpg`, 1280 px wide (a raw report screenshot can be several MB; the repo cannot carry dozens a week).
- The master session adds a section the moment a task is merged, not at the end of the week.
- Each section: the todo box (number and the user's words), what changed in one or two lines, the commit, and the pair of pictures side by side.
- **Before** is the playtest report's own picture where the box came from a note (`<reports folder>/<id>/picture.png`), or a Unity service shot from main before the merge. **After** is a Unity service shot from the same place and angle after the merge (`python tools/unity/request.py shot x,y,z,yaw,pitch`), or a size lineup for a model. Aim the "after" as the game's camera would: the report's recorded `Camera:` line if it has one (make the bug report write it), else the heading off the HUD compass and the game rig's distance and height, never a default heading (see `docs/agents/unity-service/knowledge.md`). Read it full size for leaves or walls in the way.
- Claude looks at every pair before it goes in, and writes one italic line under it (what is the same, what is different, what the still cannot show). A pair that shows the fix did not take, or a new glitch, goes back to a builder; it is not handed to the user.
- A task with nothing to see (a log error, a save fix, a refactor) still gets a section, saying so and naming the test that covers it.
- A fix that happens only in play, or an object built only at runtime, cannot show in an edit-mode still: say so in the italic line, and mark the section *pending* until a played picture exists.
- The user flags a glitch by writing under the section (or in `playtest-issues.md` with the box id).
