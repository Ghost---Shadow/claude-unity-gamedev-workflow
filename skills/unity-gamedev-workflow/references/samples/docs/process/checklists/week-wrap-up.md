# Week wrap-up

- [ ] Is every box in the week's section ticked with its note, or carried to next week by a reference line (never moved)?
- [ ] Are the week's human-review files complete: every merged task with its pair, every play shot with its *Why play*?
- [ ] Is a playtest build due? If so: is the user not playing, and has the picture review run before it?
- [ ] Is no new work started past the stop line?
- [ ] Is `docs/process/coordinator/` tidied (the week's file retired or folded in), and the next week's file written if the user set a theme for it?
- [ ] Is the week's finished work moved out of `todo.md` into its own file, `docs/archive/todo-done-YYYYMMDD.md` (named for the day the week began), so `todo.md` stays small? `python tools/process/move_done.py`: dry run first, then `--apply`, **before** next week's section is opened. It moves ticked boxes with what's under them and sections with nothing open, stamps each open box left with its id (`- [ ] 12b-3: ...`), and remakes `todo-done.md`, the list of the weeks' files. Report pictures are copied into human review first, and it goes right before the burn-down, so that counts what's left.
- [ ] Is the burn-down regenerated (`python tools/progress/burndown.py`) once the week's boxes are ticked, and committed (`docs/progress/*.png`, the README section)?
- [ ] Has what piles up outside git (report folders, captures, builds, old worktrees) been measured (a dry run), and the size it would free told to the user? Delete only on their yes.
