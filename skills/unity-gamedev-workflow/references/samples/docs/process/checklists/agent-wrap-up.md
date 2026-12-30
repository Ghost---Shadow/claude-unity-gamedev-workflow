# Agent wrap-up (the agent)

A hook (`tools/hooks/agent_exit_checklist.py`, on SubagentStop) shows this list the first time a builder tries to finish. Answer each question in your report: yes, or no and why (a conditional item counts as yes when it doesn't apply). The lines below are examples of the kind that earn a place: each is a mistake that was made twice. Replace them with your project's own as they happen; look, tone and taste checks belong in `docs/art-and-taste.md`, not here.

## What you built

- [ ] **Placed something?** If so: did you stand at it, and is it clear of every door, path and neighbour, sitting on what's under it?
- [ ] **A new body or model?** If so: does it show at the right size, in a picture from the front and the side, with no second copy drawn?
- [ ] A new or changed model: does `python tools/blender/check_inside_out.py <its name>` end in INSIDE OUT OK, and do a walker's feet keep the ground (`python tools/unity/foot_speed.py <prefab> <speeds>`)?
- [ ] A rigged model whose weights or clips changed: does `python tools/blender/mend_skin_tears.py` (`--check`) find no torn skin in any clip, near and far?
- [ ] **Changed the generated world?** (a planner, a baker, a rebuild step.) If so: did you run your project's snapshot or landmark check on main and on your branch, the last run after your last commit, and paste the diff's summary into your report with every line explained (what moved, appeared or went, and the user's words that asked for it)? Something you didn't mean to touch is a bug, not noise.
- [ ] **Asked before?** If so: does it have a test that fails if it comes back?
- [ ] **A prompt or a menu?** If so: does it work on every input device the game supports, can the whole of each button be clicked, and is it gone when it isn't needed?
- [ ] **Two at once?** Is there only one sound per event, one handler per trigger, one copy per place?
- [ ] **A number?** If you changed one: did you change it in one place and re-run what hangs off it (the tests and pictures that read it)? Numbers bounce.
- [ ] **Reached the way a player does?** Did you go through what the player goes through (the same layer, the key, the real build), not just a test that calls the handler?

## Proof

- [ ] Do the tests for what you changed pass (queued, served by the unity-agent), as EditMode logic tests, not full-scene tests?
- [ ] Does `python tools/unity/offline_tests.py` end `OFFLINE OK` (every test that needs no engine, about a minute)? It holds the guards a small change breaks unseen.
- [ ] Does `python tools/lint/lint.py` end `LINT OK`? `compile_check.py` runs it too; with the editor open, run it alone. A test that only reads source text is a rule in `tools/lint/rules.py`, with its case in `selftest.py`.
- [ ] Is there an after picture of every visible fix (a before/after pair), named as the brief says?
- [ ] Have you looked at each picture yourself, and does your report say what it shows?

## Leaving

- [ ] Have you committed only your own paths, nothing from the never-commit list, and pushed?
- [ ] Is play off, the main scene open and not dirty, the saves-copy state erased, the heavy lock released and every temporary object destroyed?
- [ ] **The generated indexes remade?** The hook runs `python tools/index/generate-onboarding.py` in your worktree and hands you the diff: are the changed index files committed (never `todo-status.md`), and is the diff in your report? Is each missing `// Purpose:` line it names fixed?
- [ ] **Has Unity leaked?** Does `python tools/unity/editor_memory.py` say EDITOR OK or EDITOR SHUT? If it says EDITOR SWOLLEN, restart it with `KIT_HEAVY_MIN_FREE_MB=0 bash tools/heavy.sh python tools/unity/editor_memory.py --restart`: last of all, once nothing of yours is queued (it leaves an editor in play mode or with a scene unsaved alone, and never opens one that's shut). Is its last line in your report, with what you ran if that's what filled it, so a leak of the project's own gets mended and not just restarted away?
- [ ] **Your onboarding critique written?** Is `docs/onboarding-critiques/<you>-<date>.md` there: where the brief, onboarding or the tools cost you time (or one line saying nothing did)?
- [ ] **Your knowledge written?** Are your task's notes at the end of `docs/agents/<you>/history.md` (searched, not read), and any rule that outlives the task in `docs/agents/<you>/knowledge.md`, still a page under 12 KB with nothing untrue left in it?
- [ ] Does your report have one line per item (done, or couldn't and why), anything broken you saw, and anything you added (console commands, tools)? (The coordinator sees only your last message: repeat the whole report.)

## Cost (answer for what you added)

- [ ] Does every count, sample count, resolution or density you added start at the cheapest value that could work, raised only when a picture shows the gain?
- [ ] Does a new system or asset have a cheap far or unseen level, or does your report say why not?
- [ ] Does new streamed or play-built content load without blocking a frame (late means not shown, never a hitch)?
- [ ] Did you avoid re-saving source files, regenerating materials or re-importing unchanged assets?
- [ ] A new latch (a "has happened" flag): is it saved state, not a closure variable? Does every new outside texture, sound or model have its ledger row?
