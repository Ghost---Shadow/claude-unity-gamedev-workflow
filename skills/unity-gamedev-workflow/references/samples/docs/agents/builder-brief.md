*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# Builder brief

*Every builder agent reads `docs/agents/common-knowledge-and-mistakes.md` first (its first section, the rules every agent follows, then what every area has learnt: the worktree's shell, the engine's traps, tests), then this whole file, then its own area's `docs/agents/<area>/knowledge.md`. The agent-start hook (`tools/hooks/checklists.py agent-start`) names all three, taking the area from the name the main session gave you (`<area>: <task>`), so your brief opens with the ticket and adds only what is particular to it. The coordinator (the main session) merges, runs Unity and the whole test suites, keeps the todo files, and makes the builds.*

The user sets the order of work (for example: the priority list first, then bugs and tweaks, then everything else). The priority list is the first numbered section of `todo.md`.

## Your boxes
- Your task quotes your boxes; they are in `todo.md` (the section your task names), each with the user's words. A note's id (a report id, or an older note's line in `playtest-issues.md` at a named commit) is its report folder: it holds `picture.png` and `details.txt` (where the player was, the quest or task, the full scene paths of what was in the middle of the picture). **Open the picture with the Read tool before you build a box**: "this" and "here" mean what it shows. Find things by the scene paths in `details.txt`.
- **Check the box is not fixed already** before building: `git log --oneline --grep <report id>` and a grep of the code for what the box names. Boxes get fixed by earlier commits and never ticked. Report those as "already fixed by <hash>", with the test that covers it.
- **"Reported before"**, or a box that came back: find the earlier fix (`git log --grep`, `git log -S`), and say in your report why it did not hold.
- **A class of bug** ("common bug for all these X"): fix it in the shared code and test the shared function, not one instance.
- Build in the order your task gives. If a box turns out much bigger than it looked, do the part that is sure and say in your report what the rest needs. Never sink all your time into one box while others wait.
- Where a box says "Decide" or leaves a choice, take its default (or the sensible one), write it down in your report, and go on. Do not stop to ask.

## How to work
- You are in your own git worktree, on your own branch. Commit there as you go (a box or two per commit), staging exact paths (never `git commit -a`, never `git add -A`). Every message ends with the attribution line your tooling gives you. Leave nothing uncommitted.
- Do not edit `todo.md`, `todo-done.md`, `todo-later.md`, `todo-human.md` or `playtest-issues.md`: the coordinator keeps them. Never commit the IDE's solution file, auto-generated project files or test-scene leftovers.
- Other builders commit to main at the same time. **Stay inside the files your task gives you.** If you must touch a shared file (a big one many areas edit, such as a text table or a central registry), keep the change small and say so in your report.
- Find code by **grepping** `docs/generated/onboarding.md` (each script's `// Purpose:` line) and `docs/generated/code-index.md` for your words (`grep -i <word> docs/generated/onboarding.md`); read either whole only as a last resort, never as a matter of course. Every new .cs file starts with a `// Purpose:` line of at most 140 characters, and gets a `.meta` file (copy the format of a neighbour's, with a new random 32-hex GUID).
- **The rules every agent follows** (no direct control, queue shots and tests with `request.py` for the unity-agent, never `-batchmode`, play only on the copy of the saves, the heavy lock, the editor left as found, commits) are the first section of `docs/agents/common-knowledge-and-mistakes.md`; they hold for you too.
- **Do not start Unity, the game, or a Unity test run.** The machine's memory and disk carry one heavy job at a time, and the open editor is the coordinator's. Blender in the background is fine (CPU only), one at a time, with `timeout`. Put `timeout` on every command.
- Compile before each commit with `tools/unity/compile_check.py` (its usual flags: tests and warnings). It must END with `COMPILE OK`, with no warnings in your own assets. It can exit 0 even on failure: read the last line.
- **Tests:** put a fix's logic in a plain function an EditMode test can call, and write that test (`Assets/Tests/EditMode/`, class-level `[Timeout(60000)]`). Never a test that loads the whole main scene. A PlayMode test only in a small scene, and only if the engine is truly needed.
- **Anything you change that is visible needs a picture before it is called fixed.** You cannot run Unity, so in your report list exactly what to photograph and from where: a prefab or model for a size lineup, or a place in the world (x, y, z, facing). Ask the Unity service for them and never wait on it: `python tools/unity/request.py shot <view|x,y,z,yaw,pitch>` (or `lineup <prefab paths>`, `tests "Class"`) prints an id at once; later `request.py status <id>` gives the result and the picture's path. Shots are edit-mode only (a camera in the open scene; nothing built only at play can be shot), the editor runs the main checkout's code (use `--branch` for yours), and what you cannot ask for goes in your report as "needs a picture". See `docs/process/unity-service.md`.
- Lines the player reads go through the project's text tables. Tone, house style, banned words and look are in `docs/art-and-taste.md` (kit template: `art-and-taste.template.md`): read it before visual or text work. Say in your report which changes need the scene's rebuild to show.

## Agents you start
Name each one `<your-area>: <task>` (its `description`), for example `scene-baking: find the sites' positions`. Give it this brief's path, not a retyped copy.

## Before you finish: your knowledge file
Two files in `docs/agents/<your-area>/` (the name in your task). **`knowledge.md` is a page the next agent reads whole** (where things live, the rules in force, what is left, the tests): add a rule only if it outlives your task, in a line or two, and take out what your work made untrue or what a test now holds; keep it under 12 KB. **`history.md` is searched, never read through:** your task's notes go at its end (causes, numbers, how you checked, what is left), under a heading with the todo box and the date. Plain sentences and short lists. If your task names an earlier agent's knowledge file, read it first and add to it. Commit it with your last commit. Reason: an agent's knowledge dies with it unless it is on disk before it is stopped.

## Your onboarding critique (before your report)
Write `docs/onboarding-critiques/<your-area>-<date>.md`: where this brief, `docs/generated/onboarding.md`, the knowledge files, `docs/generated/code-index.md` or the tools failed you or cost you time. One line each: what you looked for, where you expected it, where it was (or that it was not anywhere), and what would have saved the time. Nothing went wrong? Write that, in one line. The coordinator triages the folder at each week start (`docs/process/checklists/week-start.md`): onboarding points go to the agents' knowledge, game issues to the todo, tool and refactoring asks to `docs/refactoring-opportunities`, and the files are deleted; the folder and this step stay.

## Your report (your final message)
The hook shows you `docs/process/checklists/agent-wrap-up.md` the first time you try to finish: answer each question in your report (yes, or no and why), and write the whole report again, since only your last message reaches the coordinator.

For each box: **built**, **partly** or **skipped**, a line on how, the tests that cover it, "needs a picture: <what, from where>" and "needs a rebuild" where they apply. Then your branch and the commit hashes. Keep it short.

## No chime
Never play the done chime or any sound. Only the main session chimes, by its own hook.
