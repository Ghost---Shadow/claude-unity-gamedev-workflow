#!/usr/bin/env python3
"""SubagentStop hook: the first time a subagent tries to finish, hold it back once with the exit checklist.

The checklist is the project's own docs/process/agent-exit-checklist.md when that file exists (KIT_CHECKLIST_FILE changes the
path), else the generic list below.
Claude Code passes the hook's input as JSON on stdin; `stop_hook_active` is true when the agent is already finishing because of
a Stop hook, so the second try goes through (no loop). Printing {"decision": "block", "reason": ...} keeps the agent going with
the reason as its next instruction. Any failure lets the agent finish: a hook must never trap one.

Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
  KIT_NOT_BUILDERS    ','-separated subagent types that build nothing and skip the checklist (the hook's input names the
                      agent's type)   default unity-agent,picture-reviewer,Explore,Plan,web-fetch,claude-code-guide,statusline-setup
                      Add the types of your own players, testers or reviewers: asking them for onboarding or knowledge files
                      their own rules forbid just wastes a turn.
  KIT_CHECKLIST_FILE  path of the project's checklist, relative to the project root   default docs/process/agent-exit-checklist.md
Wire it in .claude/settings.json under hooks.SubagentStop (see references/samples/claude/settings.hooks.json).
"""
import json
import os
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
try:
    import kitconfig
    _get = kitconfig.get
except Exception:  # a hook must never trap an agent: fall back to the environment alone
    def _get(key, default=None):
        return os.environ.get(key) or default

DEFAULT_NOT_BUILDERS = "unity-agent,picture-reviewer,Explore,Plan,web-fetch,claude-code-guide,statusline-setup"

GENERIC_CHECKLIST = """## Before reporting back to the main session

Tick each line that applies, in your report, or say why it doesn't apply.

- [ ] **Something the user asked for before?** It gets a test that fails if it comes back (a regression test, not a smoke test).
- [ ] **A number changed?** It is changed in one place, and everything that hangs off it is re-run (a scale, a range, a price: the tests and pictures that read it).
- [ ] **Reached the way a player does it?** Not through a debug key or a direct call: the feature works from the real start.
- [ ] **Two at once?** The feature still works with two of them: two players, two instances, two saves.
- [ ] **Onboarding critique written?** `docs/onboarding-critiques/<area>-<date>.md`: where the brief, the docs or the tools cost you time (or one line saying nothing did).
- [ ] **Knowledge written?** `docs/agents/<area>/knowledge.md`: where things live, and the traps you hit.
- [ ] **The ticket's box ticked only with the evidence named:** the test class, the picture."""


def main():
    try:
        data = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0
    if data.get("stop_hook_active"):
        return 0
    not_builders = {t.strip() for t in _get("KIT_NOT_BUILDERS", DEFAULT_NOT_BUILDERS).split(",") if t.strip()}
    if str(data.get("agent_type") or "") in not_builders:
        return 0
    root = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    checklist = GENERIC_CHECKLIST
    try:
        path = os.path.join(root, _get("KIT_CHECKLIST_FILE", os.path.join("docs", "process", "agent-exit-checklist.md")))
        with open(path, encoding="utf-8") as f:
            text = f.read().strip()
        if text:
            checklist = text
    except OSError:
        pass
    # Only the agent's LAST message reaches the coordinator: a report written before this hold is lost unless it's repeated.
    reason = ("Before you report back, go through the exit checklist below and do what's missing. Then write your WHOLE final "
              "report again in your next message, in full (the coordinator sees only your last message, never one before "
              "this), followed by the ticked list (or why a line doesn't apply).\n\n" + checklist)
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
