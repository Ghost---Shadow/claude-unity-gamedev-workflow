# Editor and play work (anyone)

- [ ] Do the [rules for every agent](../../agents/common-knowledge-and-mistakes.md#rules-for-every-agent) hold (no direct control, the queue, no `-batchmode`, the copy of the saves, one heavy job at a time)?
- [ ] Are edit-mode shots and EditMode tests **queued** (`request.py shot ...` / `request.py tests "A;B"`) for the unity-agent to serve?
- [ ] Is a solo look or play check done **in the open editor**, not in a built game? A build is only for co-op between two copies and for the one before a playtest.
- [ ] After a code change, did it compile in the editor, and did you **check the new code is loaded** (reflection), not just "no errors"?
- [ ] Is the editor off any scene you `git checkout` (switched to an empty scene first), and is the main scene reopened through the bridge after a rebuild or a branch change?
- [ ] Play mode: is the copy of the saves in use (the stamp `Kit.AgentEvalAt` is fresh, or your own switch is on) and the heavy lock held, and do you **leave play the moment the check is done**?
- [ ] After play: is the main scene reopened not dirty, the saves-copy state erased, the lock released, and the user's save untouched?
- [ ] Does every play-mode shot say **why it can't be taken in edit mode** (*Why play:* a live character or animal, an effect, UI, a moving collision, the sky's clock, an interior's lights)? Is anything baked into the scene with no such reason shot in edit mode?
- [ ] Are interiors shot in play (lamps on, daytime, exposure settled)?
- [ ] Where a lineup or test scene exists, are you looking there rather than in the game?
- [ ] Can't reach a state in play: did you add the console command or the lineup, rather than stop at "couldn't reach"?
- [ ] Do you wait on the editor with `serve.wait_ready` (or one exact token), capped at a minute or two, not a hand-rolled loop?
- [ ] If the editor died: did you glance at its log above the crash line for a repeating line from our scripts, then reopen and redo, without a long hunt?
- [ ] Do your EditMode tests run one class at a time (no whole-suite run, no main-scene test), with logic tests off the disk?
- [ ] Did you stop every headless game copy you started, and open no windowed copy while the user is at the computer?
- [ ] Main session: right after queuing, is `python tools/unity/request.py wait <ids...>` started **as a background job**, so the finish arrives as a notice, and is the unity-agent running? (A queued request sends no notice, and the service agent exits quietly on an empty queue.)
