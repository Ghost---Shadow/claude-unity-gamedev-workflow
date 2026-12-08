*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# Human review: week of YYYY-MM-DD

*Sample from the unity-gamedev-workflow kit: adapt to your project. Copy this file to the week's Monday (for example `<year>-<month>-<day>.md`), replace the placeholders, delete this note and the two example sections once real ones exist.*

Playtest NN's fixes (todo section NN). See [README](README.md) for how this works.

Before is the playtest report's picture (1280 wide). After shots are taken from the same spot once the scene is rebuilt; until then a section says *pending*.

## NN-priority. The user's "Priority" bullets (first, every week)

### NN-priority-1

**[priority]** The user's words for the box, quoted, shortened with an ellipsis if long.

**Changed:** the files or systems touched (`<short commit hash>`)

*Nothing to see in a picture (code, log or doc change); covered by the test named above where there is one.*

## NNa. Example area A (a room's lighting)

### NNa-1

**[bug]** The corridor lamp is dark when the door opens (`<report-id>`): light the lamp from the room's state, not from a flag that was never set; a test on the lamp's intensity.

**Changed:** the lamp reads the room state (`<short commit hash>`)

| Before (report `<report-id>`) | After |
|---|---|
| ![before](YYYY-MM-DD/<report-id>-before.jpg) | ![after](YYYY-MM-DD/<report-id>-after.jpg) |

*Claude: same corridor and view as the before. The lamp is lit and its glow is not clipped. Nothing new looks wrong.*

## NNb. Example area B (a menu)

### NNb-1

**[tweak]** The settings title is cut off on narrow windows (`<report-id>`): wrap it or shrink it, keep the back button visible.

**Changed:** the title wraps at the panel's width (`<short commit hash>`)

| Before (report `<report-id>`) | After |
|---|---|
| ![before](YYYY-MM-DD/<report-id>-before.jpg) | *pending: the menu builds at play; a played picture is queued* |

*Claude: the before shows the clipped title. The fix is covered by `<TestClass>`; the after waits for a played picture.*
