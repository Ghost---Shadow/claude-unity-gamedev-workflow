# Week wrap-up

- [ ] Is every box in the week's section ticked with its note, or carried to next week by a reference line (never moved)?
- [ ] Are the week's human-review files complete: every merged task with its pair, every play shot with its *Why play*?
- [ ] Is a playtest build due? If so: is the user not playing, and has the picture review run before it?
- [ ] Is no new work started past the stop line?
- [ ] Is `docs/process/coordinator/` tidied (the week's file retired or folded in), and the next week's file written if the user set a theme for it?
- [ ] Are ticked boxes moved word for word to `todo-done.md` under their section number (`python tools/process/move_done.py`: dry run first, then `--apply`; it stamps each open box left in a part-done section with its current id, `- [ ] 12b-3: ...`, so the ids the human uses hold), with their report pictures copied into human review first? (Right before the burn-down, so it counts what's left.)
- [ ] Is the burn-down regenerated (`python tools/progress/burndown.py`) once the week's boxes are ticked, and committed (`docs/progress/*.png`, the README section)?
