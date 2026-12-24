# Commit (anyone)

- [ ] Did you run `git status` first?
- [ ] Are you staging exact paths only (no `git add -A`, no `commit -a`)?
- [ ] Is nothing from the never-commit list staged (the IDE's solution file, auto-generated project files, test-scene leftovers, the user's own notes file, any generated file the project names)?
- [ ] Are there no secrets and no LFS, and is any scene near the host's size limit split rather than LFS'd?
- [ ] Does every outside texture or sound have its ledger row (source, licence, date, SHA-256)?
- [ ] Does the message end with the Co-Authored-By line?
- [ ] Will you **push** straight after?
- [ ] Is `todo-later.md` left unstaged, unless `git status` showed it clean before your own change?
- [ ] Is every script you commit reusable (under `tools/`, takes arguments, no machine paths), with one-off patches left in the scratchpad?
- [ ] Does each new tool under `tools/` have its line where the onboarding index lists tools? Without one nobody finds it.
- [ ] Does each new `.cs` start with a `// Purpose:` line (at most 140 characters) and have its `.meta`?
- [ ] Did it compile with no warnings under `Assets/` (the editor refreshed and `scriptCompilationFailed` false; in a worktree, `compile_check.py --tests --warnings` ends `COMPILE OK`)?
- [ ] Do the engine-free tests pass (`python tools/unity/offline_tests.py` ends `OFFLINE OK`)?
- [ ] In the main checkout, is a tracked file (todo.md above all) **edited inside the same locked script that commits it**, never left edited while waiting for the lock? The unity service won't switch branches over an uncommitted file the switch touches.
- [ ] Is a script that writes notes holding backticks written with a **quoted** heredoc (`<<'EOF'`)? Unquoted, the shell runs each backticked word and drops it from the note.
- [ ] Is HEAD on `main`, not detached on an agent branch the unity service checked out (`request.py list` shows none running)? In the main checkout, commit with `tools/process/commit_on_main.sh "message" path...`: it takes the heavy lock first, so the service can't switch branches between your check and your commit.
- [ ] Is each outside texture, sound or model also credited where the project lists credits?
- [ ] A change to the kit (this workflow's own repo): is it made there, not here, with a grep for the user's name, email and keys before pushing a public repo?
