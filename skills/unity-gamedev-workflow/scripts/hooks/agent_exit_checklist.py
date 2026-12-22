#!/usr/bin/env python3
"""SubagentStop hook: the first time a builder tries to finish, hold it back once with the agent wrap-up checklist.

The checklist is the project's own docs/process/checklists/agent-wrap-up.md (the old "agent exit checklist"; KIT_CHECKLIST_FILE
changes the path) when that file exists, else the generic list below. Every item is a yes/no question the agent answers in its
report.
Claude Code passes the hook's input as JSON on stdin; `stop_hook_active` is true when the agent is already finishing because of
a Stop hook, so the second try goes through (no loop). Printing {"decision": "block", "reason": ...} keeps the agent going with
the reason as its next instruction. When it lets a builder go it leaves a marker in .claude/hook-state/, so that
`checklists.py cleanup` shows the main session the cleanup-after-agent list on its next tool call.
In a worktree it also remakes the generated indexes there and hands the agent their diff (give the hook a 600 s timeout).
Any failure lets the agent finish: a hook must never trap one.

Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
  KIT_NOT_BUILDERS    ','-separated subagent types that build nothing and skip the checklist (the hook's input names the
                      agent's type)   default unity-agent,picture-reviewer,Explore,Plan,web-fetch,claude-code-guide,statusline-setup
                      Add the types of your own players, testers or reviewers: asking them for onboarding or knowledge files
                      their own rules forbid just wastes a turn.
  KIT_CHECKLIST_FILE  path of the project's checklist, relative to the project root   default docs/process/checklists/agent-wrap-up.md
Wire it in .claude/settings.json under hooks.SubagentStop (see references/samples/claude/settings.hooks.json).
"""
import json
import os
import re
import subprocess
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

Answer each question in your report: yes, or no and why (a conditional one counts as yes when it doesn't apply).

- [ ] **Asked before?** If so: does it have a test that fails if it comes back (a regression test, not a smoke test)?
- [ ] **A number?** If you changed one: did you change it in one place and re-run what hangs off it (the tests and pictures that read it)?
- [ ] **Reached the way a player does?** Does the feature work from the real start, not only through a debug key or a direct call?
- [ ] **Two at once?** Does it still work with two of them: two players, two instances, two saves?
- [ ] **Your onboarding critique written?** Is `docs/onboarding-critiques/<area>-<date>.md` there: where the brief, the docs or the tools cost you time (or one line saying nothing did)?
- [ ] **Your knowledge written?** Is `docs/agents/<area>/knowledge.md` up to date: where things live, and the traps you hit?
- [ ] **The ticket's box ticked only with the evidence named** (the test class, the picture)?"""


GENERATED = ["docs/generated/onboarding.md", "docs/generated/code-index.md", "docs/generated/asset-index.md"]


def worktree_of(root, data):
    """The agent's own worktree (.claude/worktrees/agent-<id>), or its cwd if that is one; None for the main checkout, which is never touched."""
    agent = re.sub(r"\W", "", str(data.get("agent_id") or ""))
    for path in ([os.path.join(root, ".claude", "worktrees", "agent-" + agent)] if agent else []) + [str(data.get("cwd") or "")]:
        if path and os.path.isdir(path) and os.path.normcase(os.path.abspath(path)) != os.path.normcase(os.path.abspath(root)) \
                and os.path.exists(os.path.join(path, ".git")):
            return path
    return None


def remake_indexes(tree):
    """Remakes the generated indexes in the agent's worktree; the diff for the agent to commit and paste, or why it couldn't."""
    script = os.path.join("tools", "index", "generate-onboarding.py")
    if not os.path.isfile(os.path.join(tree, script)):
        return ""
    def git(*args):
        return subprocess.run(["git"] + list(args), cwd=tree, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60).stdout
    try:
        run = subprocess.run([sys.executable, script], cwd=tree, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=400)
        head = ""
        if run.returncode != 0:
            # Only the problems in files this branch touched are the agent's.
            mine = [f for f in (git("diff", "--name-only", "main...HEAD") + git("status", "--porcelain")).split() if "/" in f]
            found = [x.strip() for x in (run.stdout + run.stderr).splitlines() if any(f in x.replace("\\", "/") for f in mine)]
            if found:
                head = "generate-onboarding.py found these in your files (fix them, then run it again):\n" + "\n".join(found[:30]) + "\n\n"
        stat = git("diff", "--stat", "--", *GENERATED).strip()
        lines = [x for x in git("diff", "-U0", "--", GENERATED[0]).splitlines() if x[:1] in ("+", "-") and not x.startswith(("+++", "---"))][:80]
    except (OSError, subprocess.SubprocessError) as e:
        return "The index script didn't finish (%s): run `python tools/index/generate-onboarding.py` yourself." % type(e).__name__
    if not stat:
        return head + "The generated indexes are remade and unchanged by your work."
    return (head + "The generated indexes are remade in your worktree. Commit those files (never todo-status.md) and paste this into your "
            "report:\n```\n" + stat + "\n```\nonboarding.md's changed lines:\n```\n" + "\n".join(lines) + "\n```")


def main():
    try:
        data = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0
    not_builders = {t.strip() for t in _get("KIT_NOT_BUILDERS", DEFAULT_NOT_BUILDERS).split(",") if t.strip()}
    if str(data.get("agent_type") or "") in not_builders:
        return 0
    root = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    if data.get("stop_hook_active"):
        # Let it go, and leave a marker so the main session's next tool call shows cleanup-after-agent.md
        # (tools/hooks/checklists.py cleanup).
        try:
            state = os.path.join(root, ".claude", "hook-state")
            os.makedirs(state, exist_ok=True)
            session = re.sub(r"\W", "", str(data.get("session_id") or ""))
            agent = re.sub(r"\W", "", str(data.get("agent_id") or "agent"))
            with open(os.path.join(state, "cleanup-%s-%s" % (session, agent)), "w", encoding="utf-8") as f:
                f.write(str(data.get("agent_type") or agent))
        except OSError:
            pass
        return 0
    checklist = GENERIC_CHECKLIST
    try:
        path = os.path.join(root, _get("KIT_CHECKLIST_FILE", os.path.join("docs", "process", "checklists", "agent-wrap-up.md")))
        with open(path, encoding="utf-8") as f:
            text = f.read().strip()
        if text:
            checklist = text
    except OSError:
        pass
    # Only the agent's LAST message reaches the coordinator: a report written before this hold is lost unless it's repeated.
    reason = ("Before you report back, go through the checklist below and do what's missing. Then write your WHOLE final "
              "report again in your next message, in full (the coordinator sees only your last message, never one before "
              "this), followed by each question answered yes, or no and why.\n\n" + checklist)
    tree = worktree_of(root, data)
    if tree:
        reason += "\n\n" + remake_indexes(tree)
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
