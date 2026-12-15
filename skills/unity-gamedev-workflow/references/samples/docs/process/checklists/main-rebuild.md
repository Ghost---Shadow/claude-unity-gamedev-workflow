# Main rebuild (the main session)

- [ ] Does it change only the delta (no reimports of unchanged assets, no rewriting identical ones), and is it you, the main session, running it?
- [ ] Before: is every scene saved and nothing dirty?
- [ ] After: is the main scene reopened through the bridge?
- [ ] Does your project's landmark check pass (the things that must exist: the count of each kind of site, bridge, door, spawn)?
- [ ] Where the world changed: is there a snapshot of it?
- [ ] Has the picture review run (`review/run.py`, the unity-agent serves, `run.py --collect`, the picture-reviewer writes the report)?
- [ ] Is every WRONG in it marked FIXED or ACCEPTED with the reason (the pre-commit gate checks)?
- [ ] Have you read the LOOK verdicts' pictures at full size?
- [ ] Have views that may not have streamed in been re-shot before you treat a change as real?
- [ ] Is the rebuild's diff only the delta (a second rebuild changes nothing), with any churn fixed at its source rather than left out of the commit?
- [ ] Is the unity-agent idle (its current request finished) before you start the rebuild or enter play?
