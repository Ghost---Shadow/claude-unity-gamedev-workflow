*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# The picture-review tier

A test tier between the code tests (EditMode) and the user's playtests: fixed views of the world are pictured through the Unity service, and a cheap-model agent (`.claude/agents/picture-reviewer.md`, sample: references/samples/claude/picture-reviewer.md) reads every picture for what looks wrong or out of place, comparing each with the last run's picture of the same view. Code tests only check that something is there; this tier checks that the world still looks right after a rebuild.

## The pieces

- **`tools/unity/review/views.json`**: the fixed views, in groups. Each group has a `look_for` line saying what can go wrong in that kind of view. Each view has a stable `name` (runs are compared by it), a camera (`x,y,z,yaw,pitch`, or a capture-tool view name) and a time of day. A good first group is an aerial: each important area from straight above, north up.
- **`tools/unity/review/run.py`**: `run.py [group...]` queues the views as Unity service shots and writes `runs/<stamp>.json`; `run.py --collect` pairs each with its picture, the service's one-line description and the previous run's picture (`runs/<stamp>.collected.json`). The runs folder isn't committed.
- **The picture-reviewer agent**: reads the collected file, opens every picture at full size, gives each view OK, LOOK or WRONG, and writes `docs/test-runs/picture-review/<stamp>.md`.

## Edit mode, not play

Every view is an edit-mode shot through the Unity service (`request.py shot`): quick, no play session, and the same every run. What exists only in play (runtime-built vegetation, spawned props) is reviewed by baking it into its scene so edit mode shows it, not by switching the tier to play captures. A play capture stays a one-off for a specific check.

## Stills that lie

- **One view per editor call.** A second camera position rendered in the same call can come out without plain models near it (a floor gone, so what stands on it floats), and a skinned body keeps the first pose. One view, one call.
- **The first drawing is thrown away.** Far vegetation can be missing from a view's first drawing. Draw it once, small, give the editor a few ticks, then take the real one.
- **Before calling something missing or floating, shoot it again alone,** and look at the last run's picture of the same view.

## When it runs (the coordinator)

- After every rebuild that changes the world (terrain, vegetation, buildings, roads), and before a playtest build.
- `python tools/unity/review/run.py`, then a unity-agent serves the queue, then `run.py --collect`, then the picture-reviewer agent. Name the agents by area and task, for example `unity-service: Serve the picture review` and `picture-review: Read run <stamp>`.
- A WRONG verdict becomes a todo box under the current playtest's section, with the picture, and goes to the area's agent; LOOK verdicts are read by the coordinator at full size before they're dismissed or boxed.

## Adding views

Add a group to `views.json` with its `look_for`, or views to an existing group. A good view is one that has gone wrong before (a playtest note) or shows many systems at once.

- **A free camera is `x,y,z,yaw,pitch` with `y` above the world's zero, not above the ground.** Add the eye's or the aerial's height to the ground at that spot, check the centre ray doesn't end in a hillside, and put the ends of whatever the view is named for through the field of view: a centre ray can be right with most of the subject under the frame.
- **What a `look_for` calls normal must hold for every view in its group,** not only the one picture that showed it: the reviewer takes it literally, so a fault worded too widely is reported on every run.
