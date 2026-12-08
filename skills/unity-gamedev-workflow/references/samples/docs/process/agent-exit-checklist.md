*Sample from the unity-gamedev-workflow kit: adapt to your project.*

## Before reporting back to the main session

A hook (`tools/hooks/agent_exit_checklist.py`, on SubagentStop) shows this list the first time an agent tries to finish. Tick each line that applies, in your report, or say why it doesn't apply. The lines below are examples of the kind that earn a place: each is a mistake that was made twice. Replace them with your project's own as they happen.

- [ ] **Asked before?** It gets a test that fails if it comes back, or it isn't fixed.
- [ ] **Two at once?** Two handlers on one event, two instances on one trigger, two copies in one place.
- [ ] **A number?** Change it once, then re-run what hangs off it (a length, a range, a price: the tests and pictures that read it). Numbers bounce.
- [ ] **Reached the way a player does?** A test that calls a handler directly proves nothing about the input path. Go through what the player goes through: the same layer, the same key, the real build.
- [ ] **Your onboarding critique written?** `docs/onboarding-critiques/<you>-<date>.md`: where the brief, onboarding or the tools cost you time (or one line saying nothing did).
- [ ] **Your knowledge written?** `docs/agents/<you>/knowledge.md`: where things live, and the traps you hit.
- [ ] **Your project's own lines** (what a feature of yours must satisfy: input paths, save compatibility, co-op, ...). Add one each time an agent is sent back for the same cause twice. Look, tone and taste checks belong in `docs/art-and-taste.md`, not here.
