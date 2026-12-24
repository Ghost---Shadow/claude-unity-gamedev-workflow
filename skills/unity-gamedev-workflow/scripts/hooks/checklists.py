#!/usr/bin/env python3
"""Hooks that put the matching checklist (docs/process/checklists/) in front of the session at its moment.

Registered in .claude/settings.json (references/samples/claude/settings.hooks.json); the first argument names the moment:

  session          SessionStart: the coordinator's index (docs/process/coordinator/README.md), then session-start, and
                   week-start on the first working day (KIT_WORK_DAY).
  spawn            PreToolUse on Agent: spawn-agent, when the agent is a builder; notes the agent's area (its name is
                   "<area>: <task>") in .claude/hook-state/ for agent-start.
  agent-start      SubagentStart: the three docs to read first (common-knowledge, the builder brief, and the area's
                   knowledge file named from the name the spawn hook noted), the "Rules for every agent" section of
                   common-knowledge, agent-start and editor-and-play, to a builder.
  bash             PreToolUse on Bash: commit before `git commit`, merge before `git merge`, the before and after
                   screenshot lists before `request.py shot` (each at most once every 30 minutes per session and agent).
  prompt           UserPromptSubmit: user-reports, when the message reads like a report (bug, broken, still, ...).
  cleanup          PostToolUse: cleanup-after-agent once a builder has finished (agent_exit_checklist.py leaves a marker
                   in .claude/hook-state/ when it lets one go); shown to the main session on its next tool call.

Every one only adds context (hookSpecificOutput.additionalContext); none blocks. Any failure prints nothing and the exit
code is 0: a hook must never get in the way of the work. Add .claude/hook-state/ to .gitignore.

Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
  KIT_WORK_DAY          the user's working day(s) of the week: names or numbers (Monday = 0), comma-separated, or none.
                        The week-start list is shown at the first session start on the first of them   default monday
  KIT_NOT_BUILDERS      ','-separated subagent types that build nothing (the unity-agent, the picture-reviewer, Claude's
                        own searchers and planners; add your player and tester agents)
                        default unity-agent,picture-reviewer,Explore,Plan,web-fetch,claude-code-guide,statusline-setup
  KIT_CHECKLISTS_DIR    the checklists, relative to the project root                         default docs/process/checklists
  KIT_COORDINATOR_DIR   the coordinator's notes (README.md is the index shown at session start)   default docs/process/coordinator

The hook reads its input as JSON on stdin. In a Windows hook `$(</dev/stdin)` is empty: the Bash matcher's command reads it
with `d=$(cat)` and runs under `"shell": "bash"` (see the sample settings).
"""
import glob
import json
import os
import re
import sys
import time

_d = os.path.dirname(os.path.abspath(__file__))
while _d and not os.path.isfile(os.path.join(_d, "kitconfig.py")) and _d != os.path.dirname(_d):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
try:
    import kitconfig
    _get = kitconfig.get
    _work_days = kitconfig.work_days
except Exception:  # a hook must never get in the way: fall back to the environment alone
    def _get(key, default=None):
        return os.environ.get(key) or default

    def _work_days(default="monday"):
        return (0,)

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
LISTS = os.path.join(ROOT, *_get("KIT_CHECKLISTS_DIR", "docs/process/checklists").replace("\\", "/").split("/"))
COORDINATOR = os.path.join(ROOT, *_get("KIT_COORDINATOR_DIR", "docs/process/coordinator").replace("\\", "/").split("/"))
STATE = os.path.join(ROOT, ".claude", "hook-state")
NOT_BUILDERS = {t.strip() for t in _get("KIT_NOT_BUILDERS", "unity-agent,picture-reviewer,Explore,Plan,web-fetch,claude-code-guide,"
                                                            "statusline-setup").split(",") if t.strip()}
REPORT_WORDS = re.compile(r"\b(bug|broken|still|doesn'?t|does not|didn'?t|not working|wrong|missing|why (is|are|did|does)|"
                          r"can'?t|cannot|crash\w*|stuck|again)\b", re.I)
EVERY_SECONDS = 30 * 60
INTRO = "Checklist for this moment (docs/process/checklists/; every item is a yes/no question: go down it, put right each no):\n\n"


def read(name):
    """A checklist's text, or '' when the project has no such file (then nothing is shown for it)."""
    try:
        with open(os.path.join(LISTS, name + ".md"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def common_rules():
    """The "## Rules for every agent" section of docs/agents/common-knowledge-and-mistakes.md, up to the next "## "."""
    try:
        with open(os.path.join(ROOT, "docs", "agents", "common-knowledge-and-mistakes.md"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return ""
    m = re.search(r"^## Rules for every agent\n.*?(?=^## |\Z)", text, re.M | re.S)
    return m.group(0).strip() if m else ""


def say(event, text):
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


def throttled(session, key):
    """True if this checklist was shown to this session less than EVERY_SECONDS ago; else marks it shown now."""
    os.makedirs(STATE, exist_ok=True)
    path = os.path.join(STATE, "shown-%s-%s" % (re.sub(r"\W", "", session or "x"), key))
    try:
        if time.time() - os.path.getmtime(path) < EVERY_SECONDS:
            return True
    except OSError:
        pass
    open(path, "w").close()
    return False


def start_docs(session, agent_type):
    """The three docs every builder reads first: the hook names them, so the brief can open with the ticket. The area comes
    from the oldest unclaimed spawn of this type the spawn hook noted in the last ten minutes (the agent's name is
    "<area>: <task>")."""
    area = ""
    path = os.path.join(STATE, "spawns-%s.jsonl" % re.sub(r"\W", "", session))
    try:
        with open(path, encoding="utf-8") as f:
            rows = [json.loads(l) for l in f if l.strip()]
        for r in rows:
            if not r.get("claimed") and r.get("type") == agent_type and time.time() - r.get("t", 0) < 600:
                r["claimed"] = True
                area = r.get("name", "").split(":", 1)[0].strip() if ":" in r.get("name", "") else ""
                break
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows if time.time() - r.get("t", 0) < 3600)
    except (OSError, ValueError):
        pass
    knowledge = ("docs/agents/%s/knowledge.md" % area if area
                 else "docs/agents/<your area>/knowledge.md (your area: your name's part before the colon)")
    return ("Before anything else, read these three, in this order: docs/agents/common-knowledge-and-mistakes.md, "
            "docs/agents/builder-brief.md, " + knowledge
            + (" (it may not exist yet: then you start it at your wrap-up)" if area else "")
            + ". Then grep the area's history.md, if it has one, for the names in your ticket (what was tried before; don't read it through). "
            "Your brief then gives your ticket, with the user's own words.")


def main(mode):
    try:
        data = json.load(sys.stdin)
    except (ValueError, OSError):
        data = {}
    session = str(data.get("session_id") or "")
    in_subagent = bool(data.get("agent_id"))

    if mode == "session":
        text = read("session-start")
        days = _work_days()
        if days and time.localtime().tm_wday == days[0]:  # the first working day of the week
            text = read("week-start") + "\n\n" + text
        try:  # the coordinator's index: standing rules and where the project stands, every session
            with open(os.path.join(COORDINATOR, "README.md"), encoding="utf-8") as f:
                index = f.read().strip() + "\n\n"
        except OSError:
            index = ""
        say("SessionStart", index + (INTRO + text if text.strip() else ""))
    elif mode == "spawn":
        tool = data.get("tool_input") or {}
        if in_subagent or str(tool.get("subagent_type") or "") in NOT_BUILDERS:
            return
        # Note the agent's area (its name is "<area>: <task>") so agent-start can name its knowledge file.
        try:
            os.makedirs(STATE, exist_ok=True)
            with open(os.path.join(STATE, "spawns-%s.jsonl" % re.sub(r"\W", "", session)), "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": time.time(), "type": str(tool.get("subagent_type") or "general-purpose"),
                                    "name": str(tool.get("description") or "")}) + "\n")
        except OSError:
            pass
        text = read("spawn-agent")
        say("PreToolUse", INTRO + text if text else "")
    elif mode == "agent-start":
        if str(data.get("agent_type") or "") in NOT_BUILDERS:
            return
        parts = [start_docs(session, str(data.get("agent_type") or "general-purpose")), INTRO + common_rules(),
                 read("agent-start"), read("editor-and-play")]
        say("SubagentStart", "\n\n".join(p for p in parts if p.strip()))
    elif mode == "bash":
        cmd = str((data.get("tool_input") or {}).get("command") or "")
        picks = []
        if re.search(r"\bgit\b[^|;&]*\bcommit\b", cmd):
            picks.append("commit")
        if re.search(r"\bgit\b[^|;&]*\bmerge\b(?!-)", cmd):
            picks.append("merge")
        if re.search(r"request\.py\s+shot\b", cmd):
            picks += ["before-screenshot", "after-screenshot"]
        picks = [p for p in picks if not throttled(session + (data.get("agent_id") or ""), p)]
        text = "\n\n".join(t for t in (read(p) for p in picks) if t)
        if text:
            say("PreToolUse", INTRO + text)
    elif mode == "prompt":
        if REPORT_WORDS.search(str(data.get("prompt") or "")):
            text = read("user-reports")
            if text:
                say("UserPromptSubmit", "If this message reports a bug or a still-broken fix, or gives a rule: " + INTRO + text)
    elif mode == "cleanup":
        if in_subagent:
            return
        marks = glob.glob(os.path.join(STATE, "cleanup-%s-*" % re.sub(r"\W", "", session)))
        if not marks:
            return
        names = []
        for m in marks:
            try:
                with open(m, encoding="utf-8") as f:
                    names.append(f.read().strip())
                os.remove(m)
            except OSError:
                pass
        text = read("cleanup-after-agent")
        if text:
            say("PostToolUse", "A builder agent has finished (" + ", ".join(n for n in names if n) + "). " + INTRO + text)


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "")
    except Exception:
        pass
    sys.exit(0)
