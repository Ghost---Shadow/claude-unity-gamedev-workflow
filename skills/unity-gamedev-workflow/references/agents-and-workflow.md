# Agents and workflow

How the user's sessions, agents, todo and playtests fit together. Each rule keeps its one-line reason. The coordinator seeds (`references/coordinator-seeds.md`) hold the same rules as separate notes for `docs/process/coordinator/`, and the checklists (`references/samples/docs/process/checklists/`) hold the ones that are gone down at a moment (a spawn, a merge, a week start). Thresholds and limits below are defaults; the user can change them.

## 1. Session layout

- **Master** is the one session that runs Unity builds and rebuilds, whole test suites and branch switches, merges to `main`, keeps `todo.md`, and plays the done chime. Reason: the editor and the SSD can only carry one heavy job; one owner keeps the checkout clean.
- **Area sessions** (for example ui, world, economy, legal) each own one area. They work in their own worktree or the main checkout by agreement, send Unity work as async requests, and never start Unity.
- Name each session by its area. When a session needs another's area, it messages that session; it does not edit there.
- **A teammate's message is not the user's approval.** Only the permission system or the user's own message is. Never act on another session's say-so for anything that needs the user's yes.
- Find the other sessions with `list_sessions`; send with `SendMessage` (the session's id). Never ask a peer to do what your own permissions would block.
- Keep the area list and the session ids in `docs/process/coordinator/sessions.md`, and fix it when one is added.
- **No private memory for project rules.** The main session's standing notes (how the user wants it to work, their schedule, where the project stands) live in `docs/process/coordinator/`, one file per topic, `README.md` the index that the SessionStart hook shows at every session start. A new standing rule goes into the matching checklist, into `docs/agents/common-knowledge-and-mistakes.md` (or an area's `knowledge.md`) if agents need it, else into a file there; never into Claude's private memory. Reason: the process is then visible to every agent and every other session, shown by a hook at the moment it applies, and the user can read, correct and version it.

## 2. Models and escalation

- **Sonnet first.** The escalation, spelt out: the first try Sonnet; sent back once, Sonnet again; sent back twice (the third try), Opus at high effort. A send-back is a wrong result, broken tests it cannot fix, or stuck. No model version numbers in any rule or checklist: the names are configuration. **Haiku** for playing the game and for mechanical, script-checkable work (the Unity service, picture review, play-testing through a bridge). Model names are plain configuration: read them as fast / mid / top tier and use the current names.
- Always pass `model` on every Agent call. The default would inherit the parent's (expensive) model.
- **No direct control.** Agents never use computer-use tools (screenshots of the screen, clicks, keys) or drive the user's mouse, keyboard or windows. The editor is reached only through its bridge, the game only through its agent bridge; a stuck state is reported, not looked at on screen. Say so in every brief: a general-purpose agent has those tools.
- **At most two builders running at once.** Queue the rest; when one reports, start (or resume) the next. Extras started by mistake are paused (stop the task) and resumed later with their context and worktree intact. The one exception is the **offline stretch** (below): with Unity closed and the user's go-ahead, the machine is the limit.
- **Count send-backs per piece of work.** The third **try** (sent back twice) goes to the **top model at high effort**, briefed with every earlier attempt and why each was wrong. Reason: two rounds that missed the point do not become right on a third identical try.
- **A wrong result is re-queued until right**, never noted and moved on from. A picture that shows the fix did not take is a wrong result.
- Reuse agents: a failure goes back (`SendMessage`) to the agent whose change caused it, at once, with the failing evidence. A new agent starts from nothing.
- If the project has a Blender (or other DCC) session, it gets **no agents of any model**, searches go through a script, because it holds a live scene. (Conditional: ask the user.)
- The wrap-up thresholds (defaults, the user can change them): at **90% of the 5-hour limit or 95% of the weekly one**, agents commit and stop, master merges, then builds. Estimates are "about N% of the 5-hour limit (Sonnet / Opus)" plus the weekly %, never hours or days. Ask the user once how to read a time estimate (which days they work) and record it.

## 3. Briefing an agent

An agent's brief opens with the ticket, **in the user's own words**, and adds only what is particular to this run:
```
<the user's words for the ticket, quoted>
Ticket N in todo.md (boxes ...). <only what is new or different for this run: a changed assumption, a file another agent holds>
```
The **agent-start hook** (`tools/hooks/checklists.py agent-start`, SubagentStart) does the rest: it tells the agent to read, in order, `docs/agents/common-knowledge-and-mistakes.md`, `docs/agents/builder-brief.md` and `docs/agents/<area>/knowledge.md` (the area is the part of the agent's name before the colon, which the PreToolUse hook on Agent noted when it was spawned), and it hands over the "Rules for every agent" section of common-knowledge plus the agent-start and editor-and-play checklists. So a brief never lists the docs or repeats the rules. Without the hooks, say "Read the three docs ..., then ticket N" yourself.
- **Name:** `<area>: <task>` (for example `ui: settings menu`). The name is how you find it again to send a failure back.
- **Never retype the shared rules** in the prompt. They live in the three docs (and the rules for every agent are common-knowledge's first section); the prompt carries only the delta. A rule that recurs goes into the docs, not the next prompt.
- **Never give a clock deadline.** Give a scope. Agents cannot read the clock and a time limit makes them cut corners.
- The ticket is a box in `todo.md` with its own acceptance line. The agent ticks it only when its check passed.
- `docs/agents/builder-brief.md` (write it for the project; sample: `references/samples/docs/agents/`): where to work (its own worktree on its own branch), how to ask for Unity (async requests; section 6 of `references/unity-editor-workflow.md` for what never to do), what to write before reporting, the wrap-up checklist.
- `docs/agents/common-knowledge-and-mistakes.md`: starts with **"Rules for every agent"** (no direct control, queue shots and tests, no `-batchmode`, the copy of the saves for play, the shared editor and the heavy lock, leave the editor as found, timeouts, never touch the user's editor, the user's own steps, commits, no spawning, say what didn't work), then the mistakes already made, one line each. Start it with the generic ones in this kit; add a line each time an agent is sent back for the same cause twice.
- **Finding code:** agents **grep** `docs/generated/onboarding.md` and `docs/generated/code-index.md` for their words (`grep -i <word> docs/generated/onboarding.md`); reading either whole is the last resort.
- `docs/agents/<area>/knowledge.md`: written by the agent that did the area's work, read by the next. What the area is, where its code and tests are, traps, how to verify it.
- Every agent also writes `docs/onboarding-critiques/<area>-<date>.md` before its report: what slowed it down in the docs or code, so the next agent starts faster. The main session triages the folder at each week start (section 7).
- Agents work in worktrees on their own branches and **never chime**.

**The offline stretch.** With Unity closed, many builders can work at once: a plan of packages that share no files, a builder per package in its own worktree, a second agent reviewing each, up to three tries, one merge at a time, and everything owed to the editor kept in one file. A read-only bug hunt, whose finds a second agent tries to refute, can run beside it. See `references/offline-stretch.md`.

## 4. Worktrees

- One worktree per agent under `.claude/worktrees/`, one branch each. Never run Unity in one: a worktree has no Library, and its longer path feeds the long-path problem (`references/machine-and-safety.md`).
- After every merge, clean up: `python tools/process/worktrees.py --clean --keep <ids of agents still running>`. It lists worktrees, removes merged ones, and exits 1 past `KIT_MAX_WORKTREES` (default 6) worktrees or under `KIT_MIN_FREE_GB` (default 30) GB free (a signal to merge and clean before starting more).
- Merge preview before merging: `git merge-tree --write-tree --name-only HEAD main` (conflicts named, nothing touched).
- A builder's "built" can mean only "compiles". Check the test ran and the picture was looked at.
- Check `.meta` files exist for every new `.cs` or asset: a script without its meta gets a fresh GUID on the next import and loses its references.

## 5. Checklists (hooks show them at their moment)

`docs/process/checklists/` has one file per moment (samples in `references/samples/docs/process/checklists/`, README the index): week start, session start, spawning an agent, agent start, editor and play work, agent wrap-up, cleanup after an agent, before and after screenshot, merge, main rebuild, building or redoing a landmark, commit, when the user reports something, session wrap-up, week wrap-up. **Every item is a yes/no question**: yes is the good answer, a no is put right before going on, and a conditional item counts as yes when it doesn't apply. Each line is a rule the user gave; add one each time a mistake is made twice.

`tools/hooks/checklists.py` shows most of them by itself (all only add context, none blocks, any failure is swallowed with exit 0; wire them from `references/samples/claude/settings.hooks.json`):
- SessionStart: the coordinator's index, then session-start (and week-start on the first working day, `KIT_WORK_DAY`).
- PreToolUse on Agent: spawn-agent (builders only; it also notes the agent's area). SubagentStart: the three docs to read, the rules for every agent, agent-start, editor-and-play.
- PreToolUse on Bash: commit before `git commit`, merge before `git merge`, before-screenshot and after-screenshot before `request.py shot` (each at most once per 30 minutes per session). The Bash hook reads its input with `d=$(cat)` and runs under `"shell": "bash"`, because `$(</dev/stdin)` is empty in a Windows hook.
- UserPromptSubmit: user-reports, when the message reads like a report (bug, broken, still, wrong...).
- SubagentStop (`agent_exit_checklist.py`): holds a builder back once with **agent-wrap-up** (the old agent exit checklist: what you built, proof, leaving, cost), and leaves a marker so the next PostToolUse shows **cleanup-after-agent** to the main session.
- Non-builder agents (the Unity agent, picture reviewer, players, Claude's own searchers) are skipped through `KIT_NOT_BUILDERS` (a comma-separated list of agent types).

## 6. Merging

Master merges, in this order:
1. Merge preview (section 4); resolve conflicts on the branch, not in `main`.
2. Compile in the open editor, `.meta` check, the EditMode classes for what changed (one at a time; `references/unity-editor-workflow.md` section 3).
3. A picture of the change, read full size (`verify-with-pictures`). A visual change not shot is not merged.
4. Merge, push, then add the human-review pair (section 9), tick the todo box, clean the worktree.
5. Do not commit in the main checkout while it is detached (the Unity service may be on a branch): `python tools/unity/request.py list`.
6. A rebuilt generated file (the main scene, a big baked asset) is committed only after a picture review newer than the file, with no WRONG row left: `tools/hooks/pre_commit_gate.sh` as `.git/hooks/pre-commit` refuses it otherwise (`KIT_GATED_FILE`, `KIT_REVIEW_DIR`; section 9).

## 7. todo.md layout

Five files, never more:
- `todo.md`: **only what is next**, as `- [ ]` boxes in build order, lowest-hanging fruit first. Tags: `bug`, `tweak`, `later`, `priority`. A section per playtest, numbered (`## NN ...`), with the report ids the boxes cite. `Decide` boxes carry a default so work goes on without an answer (do not add a `Decide` for a feature the user did not name).
- `docs/archive/todo-done-YYYYMMDD.md`: one file a week; the week's ticked boxes move there at its end, so `todo.md` stays short. `todo-done.md` is the list of them.
- `todo-later.md`: big work parked, with why it is parked.
- `todo-human.md`: the user's own steps (store forms, payments, tax, anything only they can do), kept in one place so nothing hides in the agent todo.
- `playtest-issues.md`: **the user's notes, theirs alone**. Never edit or commit it unasked. Triage it into a numbered `todo.md` section; cite by report id, never by line number (lines move).
- Tick `[x]` during the week as work lands, not at the end.
- **Box ids:** `<section>-<n>`, n counting that section's boxes from 1 (`97c-14`). The user cites boxes by these ids, so a box never moves and is never reordered once written. A box the user reopens is un-ticked **where it stands**, with a note, and the week it is queued for gets a one-line reference by id (`- [ ] 97c-14: ...`). Moving it renumbers its section and the user's ids point at the wrong boxes.
- **Re-queue while the user reports.** When the user is going through pictures or the human review, each report (a new bug, a fix that didn't take) goes to a numbered next-week section, not into a fix on the spot. A section intro line may name what goes first ("First next week: 98-22") without being a box, so ids hold. A tool or feature they ask for in the middle (a lineup scene, a console command) is still built at once.
- Each box says what a right result looks like.
- Samples: `references/samples/todo.md` and its siblings.

**Week rituals** (`week-start.md`, `week-wrap-up.md`; the week-start list is shown by the hook on `KIT_WORK_DAY`):
- Week start: the next numbered section (priority bullets first, last week's open boxes referenced by id, none moved); **triage the onboarding critiques**: every file in `docs/onboarding-critiques/` is read, onboarding points go into `docs/agents/` (every-agent ones into common-knowledge's rules or a checklist), game issues into the week's todo section, tool and refactoring asks into `docs/refactoring-opportunities/`, and the triaged files are deleted (the folder, its README and the step stay); **regenerate the burn-down** (`python tools/progress/burndown.py`).
- Week wrap-up: boxes ticked or carried by reference, human review complete, the burn-down regenerated again once the week's boxes are ticked, ticked boxes moved to the week's own `docs/archive/todo-done-YYYYMMDD.md` with `tools/process/move_done.py` (it first stamps each open box left in a part-done section with its id, "12b-3: ...", so ids hold).
- `tools/progress/burndown.py` draws the open-box burn-down from the git history of the todo files, the playtest notes per week with a moving average (the mean of the last `KIT_BURNDOWN_WINDOW` weekly points), and an ETA that counts only the user's working days (`KIT_WORK_DAY`); boxes per note are counted from `playtest-issues.md` as it stood when the playtest's section was written (the file is emptied afterwards). It embeds the charts in the README.

## 8. The playtest ritual

The user playtests; the notes become the next todo. The loop is "RLHF in-context": the repo's history teaches the next forecast. Two rites, then the forecast.

**The in-game report key (F9), built before the first playtest.** The user notes a bug without leaving the game, so no Alt-Tab to a notes file. One key (a pad button held as a second) does all of it:
- **Picture first, then the box.** The picture is taken as the game was, menus off, before anything is drawn; then the game pauses under a one-line box. Every bound action is turned off while the box is up (nothing fires while typing), and given back after.
- **Enter** appends the line to `playtest-issues.md` with where the player was, what is in the middle of the picture (the camera's centre ray: "Name 37 m off at (x, z)"), the objects nearby by their full unique path ("Area > Fences > Fence #2"), and a link to the picture. **Esc** lets it go, the folder with it.
- **One folder per report** (`<persistentDataPath>/Reports/<stamp>/`): `picture.png`, `details.txt`, `report.txt`, the log's tail, the telemetry. `details.txt` carries the **camera as the service's own shot spec** (`Camera: x,y,z,yaw,pitch fov F`), so the human-review "after" shoots that exact line (section 9). Test it once: press the key, check the note, the folder, and that the `Camera:` line shoots the same view through the service.
- If the game has co-op, the same folder is what a friend sends from it (a button in the co-op menu does the same), and an AI partner's note command writes the same kind of report. Nothing leaves the machine except in a report's folder.
- Reports are the user's: a scene's reset never deletes them, and an agent's play must not file into the user's folder (`unity-editor-workflow.md` section 4: an agent's play runs on a copy of the saves).

**From a note to a fix, the before/after loop.** Each F9 note becomes a todo box that links its report. The report's `picture.png` is the **before**. The agent fixes it; at merge, master shoots the **after** from the report's `Camera:` line through the service, puts the pair in the week's human-review file (section 9), and looks at it first. A pair that shows the fix did not take goes back to the author and is re-queued. The user's look is the second one.

**Tag pairs.** Tag the repo at each playtest cut: `todo/NN` (what was asked, before the work) and `playtest/NN` (the build the user played). The pair from `git` shows what each todo produced and what the user then said.

**Forecast, score, re-forecast** (in `docs/playtest-forecast.md`; sample: `references/samples/docs/playtest-forecast.md`):
1. **Score the last forecast first.** For each predicted note, was it right, absent, or a surprise? Write the misses down with the cause.
2. Read the new `playtest-issues.md`. Pair the previous todo to its notes from git.
3. **Predict the open todo's notes** before the user plays it: what they will say about each item.
4. **Fold the predictions in**: build to the prediction where it is cheap (it saves a round trip), then re-predict, until the forecast converges (no new predicted note).
5. After the playtest, score again. The misses become priors.

**Process priors** (what the history of playtests says about verification, not about taste; the user's taste goes in `art-and-taste.template.md`, section "What players asked for"):
- A repeat of "fixed" means the fix was not verified by a picture or a player-path test. Look there first.
- Build **once before a playtest**, and only when the user asks. Check their game is not running first.

## 9. Human review and the picture-review tier

**Human review.** For each merged task: a **before/after pair** of pictures, in `docs/human-review/<date>.md` (the day the task merged; one file per day), with the images under `docs/human-review/<date>/<box>-before.jpg` and `-after.jpg` (1280 wide). Master adds the pair at merge. **Claude looks at the pair first**: a pair that shows the fix did not take goes back to the author (and is re-queued), not to the user. The user's check is the second look. Before: the report's own picture, or a shot from main before the merge. After: a shot from the same place after the merge. Camera traps: `references/unity-editor-workflow.md` section 5. Layout sample: `references/samples/docs/human-review/`.

**Picture-review tier.** A fixed set of views (`tools/unity/review/views.json`: a stable name, camera, time of day, and a `look_for` list per group), shot by `python tools/unity/review/run.py [group]` through the service, then read by the `picture-reviewer` (Haiku) agent: `run.py --collect`, then the agent writes `docs/test-runs/picture-review/<stamp>.md`, marking each view **OK / LOOK / WRONG** against the group's list and against the previous run's picture. Run it **after world-changing rebuilds and before playtest builds**. LOOK and WRONG go to the author, as todo boxes.

**Tackle first.** The week's human-review file opens with a section listing every box where Claude found nothing wrong, or could not show or reach the fix, tagged with its todo section, so the user spends their look there first. Pictures a section names are embedded, never left as bare file names.

**When play can't reach a case.** "Couldn't reach it in play" is not an answer: add the dev-console command (start encounter X, bring boss Y back, go home) or a **lineup scene** (every encounter, every terrain asset with its collider wireframe, every sign, on pads side by side; rebuilt when its source hash changes) that puts the case in front of the camera, and shoot it there. Edit-mode **points-of-interest labels** (floating ~10 m up, click to fly there, open bug ids shown as `BUG: <id>` at their coordinates) let the user find report sites without travelling.

**After a world rebuild, find the subject first.** A rebuild can move or remove what a report was about (a path, a creek, a prop). Before queueing the after shot, check the subject is still at the report's spot in today's world with a sample (a raycast, the terrain's paint, the object by name); if it moved, note the new spot and shoot there. An after of an empty place proves nothing (`after-screenshot.md`).

**Exposure.** Interiors shot in edit mode come out dark and tinted (the room's lamps only light in play, and the ambient is the sky's): shoot interiors in play, at a fixed daytime hour, lights on, exposure settled. Outdoor afters wait for auto-exposure to settle too, or come out blown.

## 10. Wrap-up and the chime

- The done chime plays **once, at the true end of all work, from the main session only**: a Stop hook plays `tools/done-chime.ogg` (`KIT_CHIME_FILE`) with the player in `KIT_STOP_CHIME_PLAYER` (default `ffplay -nodisp -autoexit -loglevel error -volume 100`) when nothing is running. A second hook plays it before an ask-the-user prompt (`chime_when_idle.py --now`). Agents never chime. Never play it by hand. Hook config sample: `references/samples/claude/settings.hooks.json`.
- Before the end: nothing running, the todo ticked, the branch pushed, worktrees cleaned.
- The final message names what was done, what was assumed, and what only the user can do.

## 11. Knowledge files that keep the system honest

- `docs/agents/common-knowledge-and-mistakes.md`: see section 3.
- `docs/onboarding-map` (generated): one line per code file from its `// Purpose:` comment (140 characters at most), regenerated by `tools/index/generate-onboarding.py`. A new file gets its Purpose line; a missing one fails a check.
- `docs/generated/asset-index.md` (generated by `tools/index/asset_index.py`, `--check` for a hook): every model, texture, material, sound and prefab with its size and what uses it. Check an UNUSED one by hand before deleting it (a name built at runtime or a GUID inside a binary asset is not seen).
- **Duplicate-code scans** (`tools/audit/dupes.py`, `near_dupes.py`) and the **string scan** (`tools/audit/find_strings.py`: player-visible text not yet in the translation file) are leads read by hand, like the derelict scan.
- **Ledgers** (`references/samples/docs/ledgers/`): every outside texture, sound or model gets a row (source, licence, date, SHA-256) before it enters the project.
- A **switched-off ledger**: every feature that is in the code but off, and how to turn it on again.
- An **over-coverage report** is a signal about single responsibility and mock seams (a class with too many reasons to change shows up as too much test setup), **not a delete list**.
