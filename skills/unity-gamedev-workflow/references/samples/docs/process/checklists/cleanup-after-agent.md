# Cleanup after an agent exits (the main session)

- [ ] Have you read its whole report?
- [ ] Has everything it says is broken become a fix now (this week's box) or a next-week line?
- [ ] Have you **read each of its pictures yourself** before they go into the human review, and sent wrong ones back to it (the second try on the same model, the third on the top model at high effort)?
- [ ] Are its commits on main and pushed (`git log`)?
- [ ] Are its uncommitted files (pictures, notes) committed by you with exact paths, or deleted if stray?
- [ ] Is its worktree removed (`git worktree remove --force`, `git branch -d`), once its HEAD is in main and nothing is uncommitted?
- [ ] Is the editor as it should be: play off, the main scene open and not dirty, the saves-copy state erased, the heavy lock free (the holder's pid gone), no headless game copies left?
- [ ] Are its knowledge and onboarding critique committed, and has anything in them that every agent needs gone into common-knowledge or a checklist?
- [ ] Did it break a rule? If so, has the rule gone into common-knowledge or the matching checklist so the next one doesn't?
- [ ] Is the next agent in the queue started into the free slot (two builders at most, unless the user lifted the limit: `spawn-agent.md`)?
- [ ] After a TaskStop: are the script's own children (bash, timeout, Unity, game copies) gone and the memory back?
