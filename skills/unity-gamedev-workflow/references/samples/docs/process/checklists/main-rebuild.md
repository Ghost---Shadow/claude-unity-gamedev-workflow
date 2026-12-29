# Main rebuild (the main session)

- [ ] Does it change only the delta (no reimports of unchanged assets, no rewriting identical ones), and is it you, the main session, running it?
- [ ] Before: is every scene saved and nothing dirty?
- [ ] After: is the main scene reopened through the bridge?
- [ ] Does your project's landmark check pass (the things that must exist: the count of each kind of site, bridge, door, spawn)?
- [ ] Where the world changed: is there a snapshot of it?
- [ ] Have the scene audits run on the rebuilt scene (faces fighting in one plane, untextured materials, missing colliders, and whatever else you scan for), and is each new line looked at, then fixed or recorded as kept?
- [ ] Has the picture review run (`review/run.py`, the unity-agent serves, `run.py --collect`, the picture-reviewer writes the report)?
- [ ] Is every WRONG in it marked FIXED or ACCEPTED with the reason (the pre-commit gate checks)?
- [ ] Have you read the LOOK verdicts' pictures at full size?
- [ ] Have views that may not have streamed in been re-shot before you treat a change as real?
- [ ] Is the rebuild's diff only the delta (a second rebuild changes nothing), with any churn fixed at its source rather than left out of the commit?
- [ ] Is the unity-agent idle (its current request finished) before you start the rebuild or enter play?
- [ ] After a merge: did the editor **compile the merged code before the build started**, in a separate bridge call (refresh in one; check `isCompiling` and `scriptCompilationFailed` are false and one changed member gives its new value; build in the next)? Refresh and build in one call builds on the old assemblies.
- [ ] Putting a rebuild's output back with `git checkout`: was the editor moved to an empty scene first, then the scene reopened? A scene changed on disk under the open editor raises a dialog that blocks the bridge.
