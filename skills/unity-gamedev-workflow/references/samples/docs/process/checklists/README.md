*Sample from the unity-gamedev-workflow kit: adapt to your project. Each list is a starting point; add a line when a mistake is made twice, and drop a line your project never needs.*

# Checklists

One file per moment: week start, session start, spawning an agent, an agent's start and wrap-up, a merge, a rebuild, a commit, a user's report, a wrap-up. Each line is a rule the user gave, short; the reason and the detail are in the linked doc. Go down the list at that moment, every time.

**Every item is a yes/no question.** Yes is the good answer; a no is put right before going on. A conditional item ("Is it a bug? If so, ...") counts as yes when it doesn't apply. Questions are easier to answer honestly in a report than commands are to tick.

Hooks show most of them by themselves (`tools/hooks/checklists.py`, wired in `.claude/settings.json` from `references/samples/claude/settings.hooks.json`); the rest are gone down by hand. A new standing rule from the user goes into the matching checklist, into `docs/agents/common-knowledge-and-mistakes.md` if every agent needs it, or into `docs/process/coordinator/`; never into private memory (the process is visible to agents, to other sessions and to the user).

| Checklist | Who | Shown by a hook |
|---|---|---|
| [Week start](week-start.md) | the main session | SessionStart on the work day (`KIT_WORK_DAY`) |
| [Session start](session-start.md) | the main session | SessionStart (every start, resume, clear and compact), after the coordinator's index |
| [Spawning an agent](spawn-agent.md) | the main session | PreToolUse on Agent (a builder) |
| [Agent start](agent-start.md) | the agent | SubagentStart (the three docs to read, the every-agent rules) |
| [Editor and play work](editor-and-play.md) | anyone | SubagentStart |
| [Agent wrap-up](agent-wrap-up.md) | the agent | SubagentStop (holds a builder once with it; it is the old agent exit checklist) |
| [Cleanup after an agent exits](cleanup-after-agent.md) | the main session | PostToolUse, the next tool call after a builder finished |
| [Before screenshot](before-screenshot.md) | anyone | PreToolUse on `request.py shot` |
| [After screenshot](after-screenshot.md) | anyone | PreToolUse on `request.py shot` |
| [Merge](merge.md) | the main session | PreToolUse on `git merge` |
| [Main rebuild](main-rebuild.md) | the main session | |
| [Building or redoing a landmark](landmark.md) | the main session | |
| [Commit](commit.md) | anyone | PreToolUse on `git commit` |
| [When the user reports something](user-reports.md) | the main session | UserPromptSubmit when the message reads like a report (bug, broken, still, wrong...) |
| [Session wrap-up](session-wrap-up.md) | the main session | |
| [Week wrap-up](week-wrap-up.md) | the main session | |

The rules every agent follows (no direct control, the request queue, the copy of the saves, the heavy lock, the editor left as found, commits) are not a checklist here: they are [common-knowledge's first section](../../agents/common-knowledge-and-mistakes.md#rules-for-every-agent), which the agent-start hook hands to every builder, so no brief repeats them.
