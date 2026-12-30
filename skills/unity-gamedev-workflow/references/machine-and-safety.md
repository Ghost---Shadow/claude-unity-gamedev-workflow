# Machine limits and standing constraints

The machine's limits, and the rules that hold in every project. Everything machine-specific is a setting (`KIT_*` keys, listed in section 5), not a fact baked into a script: **ask the user once** what the hardware is and record the answers in `kit.config.json` or the environment.

## 1. The machine

- **RAM.** Ask the user how much RAM the machine has and how much headroom they want. The memory thresholds are settings: `KIT_MIN_FREE_MB` (batch and test guard) and `KIT_HEAVY_MIN_FREE_MB` (the wait before the heavy lock). Size them to your machine's RAM.
- **The SSD may be the bottleneck.** When RAM runs out the OS pages to disk and everything crawls; imports, bakes and Library copies all hammer it. Treat disk writes as a cost (section 2).
- **GPU.** If your machine has an integrated GPU as well as a discrete one, pin Unity batch runs and offline renders to the discrete one: set `KIT_GPU_INDEX` and `tools/unity/run.sh` adds `-force-device-index <n>`. For Blender, choose the device explicitly and fail rather than silently fall back to the CPU or the weaker GPU. If there is only one GPU, leave `KIT_GPU_INDEX` unset.
- **Long paths can crash a load.** On some OS or driver setups, a binary loaded from a very long path crashes or takes the machine down. The lesson holds even if yours does not: keep every path short (suggestion: under ~250 characters).
  - Put the repo in a short path.
  - Never run Unity in an agent worktree with its own Library (a worktree's path is longer, and it has no Library to reuse).
  - Keep temp and cache folders short; check the length of any new tool's install path.
- **Reboot checks.** After a crash or blue screen, before any git write: `.git/refs/heads/main` must not be NUL bytes (a torn write leaves it as zeros and the next commit corrupts the branch). Check the heavy lock folder is not left stale.
- **No builds while the user plays.** If the game's exe is running without the agent flag, the user is playing: no builds, no batch Unity, no tests that load the game.

## 2. Memory and heavy jobs

- **One heavy job at a time, machine-wide**: `bash tools/heavy.sh <cmd>`. It first waits until `KIT_HEAVY_MIN_FREE_MB` is available (free plus standby), then takes a mkdir lock (`KIT_HEAVY_LOCK`, in the OS temp folder by default) that records its holder's pid and command, then runs the command. The wait is before the lock: one job waiting on RAM once stalled every other job. **The wait never gives up** (`KIT_HEAVY_WAIT_ROUNDS` 0, the default): a job that fell through after a timeout ran anyway and paged. A waiter takes the lock over only when the holder's **process is gone** (crashed, killed, a reboot), never by the lock's age, so a long rebuild is never run over; a lock with no holder record is taken over after `KIT_HEAVY_STALE_MIN` minutes (2). It says on stderr every 5 minutes what it waits for and who holds the lock, and `bash tools/heavy.sh --status` prints the holder, whether it is alive and the free memory. Heavy: imports, bakes, builds, batch Unity, big renders, `compile_check.py`, a DCC-tool bake.
- **No batched or parallel imports.** Merge model batches first, import once, bake once per round. No Library copies (they cost minutes of SSD writes and gigabytes). Minimise re-imports: a script that changes an importer setting can reimport every model.
- **Build only the delta** (`build-only-the-delta`): rebuilds compare, then apply only what changed; churn in a rebuild's diff is a bug.
- The open editor **swells** over a long session (a few high-detail shots can triple its memory). Check its private memory before each heavy request. **Each agent checks it at its exit** (`python tools/unity/editor_memory.py`) and restarts it if it has swollen (`--restart`, under `heavy.sh`); set `KIT_EDITOR_SWOLLEN_MB` to about 1.6 times what a fresh editor holds on this project. If the user works in the editor themselves, ask first whether they want that. By hand, restart it **only when leaked and the user is away** (stop the service, take the heavy lock first, save nothing the user has not saved, reopen the project, confirm the bridge with `return "ok";`).
- **Free RAM doesn't show everything (Windows).** A long session of rebuilds, plays and shots can use up the **commit limit** while RAM looks free: shells fail to fork and the editor crashes. Read `(Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory/1024` too; when it is low (about 10,000 MB on a 16 GB machine), open an empty scene and unload before the next job, and if that gives back nothing, restart the editor with the scenes saved.
- **Test runs guard memory**: the runner is killed when available memory drops under `KIT_MIN_FREE_MB`. Never raise a test's scene size to dodge it.
- A 100 MB scene file is the line: **split into additive scenes**, never git LFS.

## 3. Timeouts and stopping jobs

- **Timeout on every command** (`timeout 600 python ...`, the `timeout` parameter, a wall-clock arg to `run.sh`). A hung job holds the heavy lock.
- Background long jobs (`run_in_background`) and read the result when it lands. **Never `&` a batch script in a foreground call** (it is orphaned and keeps holding Unity's lock).
- To stop a runaway job, stop the whole tree (the wrapper shell, the Unity process and its import workers): match process command lines for this project's path. **Never kill the user's editor.**
- A job stopped mid-run can leave `Temp/UnityLockfile` or a licensing client. Wait for the licensing client to exit; do not delete the lockfile of an open editor.
- Never edit scripts in a checkout while a batch run is going in it.

## 4. The user's standing constraints

These hold regardless of the task.

### Privacy
- **The user's name never appears in a shipped game, its credits, files or store text.** A tool that proposes the name for a credit line gets overruled.
- **No personal details to outside services**: not the name, the email, the machine's user folder, private notes. A request to an outside service (an API, an upload, a search) uses generic client names. If a service asks for contact details automatically, give none and ask.
- In kit files and memory seeds, paths use `<user>`, never a real account name.

### Money and payments
- **Never enter, ask for or store a credit card or any payment details.** A paid thing the request needs (a package, a generation, a licence) is bought by the user; the agent says what and where, then waits or does the free part. A download the user's request needs is its own yes: do it and say so.
- Payments, tax, ID and bank data, store agreements and age-rating forms go in `todo-human.md`: the user's own steps.
- Never click through a purchase, a trial or an account creation.

### Secrets
- **Never print an API key, token or the bridge's `evalToken`.** Keys live in environment variables (user-level, outside the repo); code reads them from the environment and never has a default or a hardcoded key name.
- Read the token file only for what is needed (`port`); do not paste its content into a prompt, a log, a commit or an agent brief.
- A secret that appears in output is not repeated in the reply; say where it was.

### Git
- Commit and push straight on `main` when work is done and checked; **always push after a commit**. Docs count as work.
- **Stage exact paths.** Never `git commit -a`, `git add -A` or `git add .`. Read `git status` first: another session's files or the user's notes are often in the tree.
- Never `git lfs`.
- Never commit the user's own notes file (`playtest-issues.md`) unless asked.
- End commit messages with the Co-Authored-By line the session gives you.
- Only reusable scripts (they take arguments, hold no machine paths) go in `tools/`; one-off probes and patches stay in the scratchpad.
- A master commit made while the checkout is on a detached HEAD lands in the wrong place; the guard hooks in `references/unity-editor-workflow.md` section 4 refuse it.

### Tools and the screen
- **If the user says a tool must never run** (for example anything that enumerates printers), obey it; ask once for the reason if it is not obvious, and record it.
- **Never capture the whole screen.** Capture a window or the editor's own render.
- On Windows, use `bash` for scripts that need POSIX tools and PowerShell for Windows ones; do not mix quoting rules (see `scripting-on-windows` in `references/coordinator-seeds.md`).
- A modal dialog in the editor blocks everything: never raise one under an open scene.

### The user's own steps
- Things only the user can do (play-testing, store forms, payment, signing in, a decision between their own designs) are listed, not attempted. Put them in `todo-human.md` with what exactly is needed.
- Do not ask permission questions for project work: the session may run in bypass-permissions mode and the user does not want a prompt for a normal edit. A needed download is its own yes. A real question is one only the user can answer.

### Taste
- Look, tone, banned words and the like are the user's own: see `references/art-and-taste.template.md`. They are not rules of this kit.

## 5. Quick reference

| Situation | Rule |
|---|---|
| Starting any heavy job | `bash tools/heavy.sh <cmd>`, with a timeout |
| Unity batch | `tools/unity/run.sh`, editor closed, background |
| Editor open | compile, shots, EditMode via the bridge and the queue |
| Free RAM under the threshold | stop, wait, do not retry in a loop |
| After a crash | check `main` ref is not NUL, the heavy lock, a stale Unity |
| The user is playing | no builds, no batch Unity |
| A path over ~250 characters | shorten it first |
| Anything with payment or a secret | the user's step; never print |

Settings behind this page (env var or `kit.config.json`, see `scripts/kitconfig.py`): `KIT_MIN_FREE_MB`, `KIT_HEAVY_MIN_FREE_MB`, `KIT_HEAVY_LOCK`, `KIT_HEAVY_STALE_MIN`, `KIT_HEAVY_POLL_S`, `KIT_HEAVY_WAIT_ROUNDS`, `KIT_GPU_INDEX`, `KIT_WORKERS`, `KIT_MIN_FREE_GB` (disk free for worktrees), `KIT_MAX_WORKTREES`.
