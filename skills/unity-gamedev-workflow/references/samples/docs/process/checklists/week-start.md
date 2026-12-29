# Week start

- [ ] Does the week's todo section exist in `todo.md` (the next number), with its date?
- [ ] Are last week's open boxes referenced in it by their ids, and **none moved** (moving renumbers the user's ids)?
- [ ] Do the **Priority** bullets come first (refactors included), then bugs and tweaks, then the rest?
- [ ] Is every feature in it one the user's own notes name (no unasked features, not even as "Decide" boxes)?
- [ ] Is today's human-review file (`docs/human-review/<YYYY-MM-DD>.md`, one per day, the day the work merged) started when the first task merges?
- [ ] Have you read usage (the 5-hour and the weekly figure) before planning the week?
- [ ] Are your estimates in % of the 5-hour limit (and weekly %), not hours or days, counting only the user's working days (`KIT_WORK_DAY`, `docs/process/coordinator/`)?
- [ ] If the user has set a reduced capacity (a launch list only, fewer playtests), is everything planned inside it, with no playtest proposed beyond the calendar?
- [ ] Did a playtest's notes come in? If so, did they go through the playtest ritual (pair todo to notes from git, forecast, fold in, re-forecast until nothing new), with notes that only wish for new features dropped?
- [ ] Are the onboarding critiques triaged: every file in `docs/onboarding-critiques/` read, onboarding points into `docs/agents/` (every-agent ones into common-knowledge's rules or a checklist), game issues into the week's todo section, tool and refactoring asks into `docs/refactoring-opportunities/`, and the triaged files deleted (the folder's README and the step stay)?
- [ ] **Is the kit updated?** Last week's process changes in this project (`git log --since=<last week start> -- docs/process docs/agents tools/hooks tools/process tools/progress .claude/settings.json`) carried, made generic, back into the kit (its checklist samples, hooks, scripts and CHANGELOG), then grepped for personal names, emails, project names, places, keys and machine paths before pushing (the kit is public).
- [ ] Did last week's wrap-up move its finished work into `docs/archive/todo-done-YYYYMMDD.md` (`python tools/process/move_done.py` moves nothing from last week's sections)? If not, move it now: `--apply --week <the day last week began, YYYYMMDD>`.
- [ ] Is the burn-down regenerated (`python tools/progress/burndown.py`) and committed with the new week's section (`docs/progress/*.png`, the README section)?
- [ ] Is the editor log (`<Unity project>/Logs/Editor.log`) triaged (exceptions first, `grep -oE '^[A-Za-z.]*Exception[^(]{0,120}' | sort | uniq -c`: one thrown every frame hides among the rest; error sources counted, any hitch lines your game logs noted, a "Reloading assemblies" after entering play marked as making later bugs phantoms)?
- [ ] Do the test classes that check the assets really check them? `editor_tests.py` prints NOT CHECKED for every test that was skipped or inconclusive, and why: reference files gone stale switch a check off with nobody seeing it.
- [ ] Is there a newer Unity version than the project's? If so, are its release notes read for your crashes and for what it breaks, and the choice to move or stay written down (never moved just before a demo or a playtest)?
