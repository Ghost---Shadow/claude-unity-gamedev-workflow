# Merge (the main session, after an agent reports)

- [ ] Have you read the diff?
- [ ] Have its tests run and passed (queued, served by the unity-agent)?
- [ ] Is it merged to main, and its worktree and branch removed (only once its HEAD is in main and nothing is uncommitted)?
- [ ] Did it touch the world or a scene? If so, have you gone down [Main rebuild](main-rebuild.md)?
- [ ] Is there a before/after pair for the task in today's human-review file, **read by you first**?
- [ ] Is a pair that's not visible or wrong sent back to its author (the second try on the same model, the third on the top model at high effort), not just noted?
- [ ] For a world change: are the before and after overview images in the review?
- [ ] Is the todo box ticked with a one-line note (commit ids, where the pictures are), and only once the after shows it?
- [ ] Have failures gone back to their author straight away, grouped by cause?
- [ ] Were files that every branch edits (text tables, registries) merged by key, with deletions kept, not by hand?
- [ ] Does every new `.cs` in the merge have its `.meta`?
- [ ] If the merge changes a scene the editor has open: was the editor moved to an empty scene first, so no reload dialog blocks the bridge?
- [ ] Where there's nothing to see, does the human-review section name the test instead?
- [ ] If a bug got through to the user, was its view added to the picture-review `views.json`?
