"""Stop hook: play the done chime only when everything is idle, not on every stop.

Idle means: every background task this session started in the last KIT_CHIME_WINDOW_HOURS hours (agents, background shell
commands, monitors, workflows) has reported back (a task notification with a final status, or a stop), and no batch Unity or background
Blender is running. The user's own open Unity Editor or Blender doesn't count (it would keep the chime silent all day).

It also plays whenever the work needs the user, busy or not: at a stop whose turn ended asking them something (an ask in the
wrap-up), and, as a PreToolUse hook on AskUserQuestion with --now, the moment a question is put to them mid-turn.

The hook reads the session's transcript (its path comes on stdin as JSON) and never blocks the stop.

    "Stop" hook command: python "$CLAUDE_PROJECT_DIR/tools/hooks/chime_when_idle.py"
    "PreToolUse" (matcher AskUserQuestion): python "$CLAUDE_PROJECT_DIR/tools/hooks/chime_when_idle.py" --now
    python tools/hooks/chime_when_idle.py --check <transcript.jsonl>   prints what's still running, plays nothing

Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
  KIT_CHIME_FILE          the sound file                                  default tools/done-chime.ogg (next to the hooks folder)
  KIT_STOP_CHIME_PLAYER   the player command; ffplay is run silently with its own flags (-nodisp -autoexit), any other
                          player is run as `<player> <file>`              default ffplay
  KIT_CHIME_WINDOW_HOURS  tasks started longer ago than this are ignored   default 12
  KIT_BUSY_PROCESSES      ','-separated process names that count as work still running. `unity` counts only as a batch run
                          (-batchmode without -parentPid), `blender` only in background mode (-b / --background); any other
                          name counts whenever it runs                    default unity,blender
"""
import datetime as dt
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
except Exception:  # a hook must never fail loudly: fall back to the environment alone
    def _get(key, default=None):
        return os.environ.get(key) or default

HERE = os.path.dirname(os.path.abspath(__file__))
CHIME = _get("KIT_CHIME_FILE") or os.path.join(os.path.dirname(HERE), "done-chime.ogg")
PLAYER = _get("KIT_STOP_CHIME_PLAYER", "ffplay")
try:
    WINDOW_HOURS = float(_get("KIT_CHIME_WINDOW_HOURS", "12"))
except ValueError:
    WINDOW_HOURS = 12.0
BUSY_NAMES = [n.strip().lower() for n in _get("KIT_BUSY_PROCESSES", "unity,blender").split(",") if n.strip()]
PLAYER_TIMEOUT_S = 20      # how long the player may run
PROCESS_PROBE_TIMEOUT_S = 20

STARTED = [
    re.compile(r"agentId: (\w+)"),
    re.compile(r"running in background with ID: (\w+)"),
    re.compile(r"moved to the background \(ID: (\w+)\)"),
    re.compile(r"Monitor started[^\n]*?ID: (\w+)"),
    re.compile(r"Workflow launched in background\. Task ID: (\w+)"),
]
ENDED = [
    re.compile(r"<task-id>(\w+)</task-id>\s*(?:<tool-use-id>[^<]*</tool-use-id>\s*)?(?:<output-file>[^<]*</output-file>\s*)?<status>(?:completed|failed|killed|stopped|timed_out|cancelled)</status>"),
    re.compile(r"Successfully stopped task: (\w+)"),
    re.compile(r'"task_id":"(\w+)"'),
    # A foreground agent ends in its own tool result, with its usage, and never gets a task notification.
    re.compile(r"agentId: (\w+) \(use SendMessage[^)]*\)[^<]{0,80}<usage>"),
]
# A resumed session reports the last session's unfinished tasks in one notice: several <task-id>s, then one <status>stopped</status>
# and "Task ids: a, b" in its summary (without this, such ids would keep the chime silent for good).
ORPHANS = re.compile(r"(?:<task-id>[^<]*</task-id>\s*)+<status>(?:completed|failed|killed|stopped|timed_out|cancelled)</status>")
ORPHAN_IDS = re.compile(r"didn't finish before the previous session ended\. Task ids: ([\w, ]+)")


def texts(entry):
    """Every string inside a transcript entry, so a tool result's text is found wherever it nests."""
    if isinstance(entry, str):
        yield entry
    elif isinstance(entry, dict):
        for v in entry.values():
            yield from texts(v)
    elif isinstance(entry, list):
        for v in entry:
            yield from texts(v)


def running(transcript):
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=WINDOW_HOURS)
    started, ended = {}, set()
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            stamp = entry.get("timestamp") if isinstance(entry, dict) else None
            try:
                when = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else None
            except ValueError:
                when = None
            for text in texts(entry):
                for pattern in STARTED:
                    for tid in pattern.findall(text):
                        if when is None or when >= since:
                            started.setdefault(tid, when)
                for pattern in ENDED:
                    ended.update(pattern.findall(text))
                for block in ORPHANS.findall(text):
                    ended.update(re.findall(r"<task-id>(\w+)</task-id>", block))
                for ids in ORPHAN_IDS.findall(text):
                    ended.update(t.strip() for t in ids.split(",") if t.strip())
    return sorted(t for t in started if t not in ended)


def asks_user(transcript):
    """Whether the turn that just ended put a question to the user: a wrap-up with an ask, or AskUserQuestion, after their
    last message."""
    asked = False
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict):
                continue
            content = (entry.get("message") or {}).get("content")
            if entry.get("type") == "user":
                if isinstance(content, str) or (isinstance(content, list) and any(
                        isinstance(c, dict) and c.get("type") == "text" for c in content)):
                    asked = False  # the user spoke: any question before this is answered
                continue
            if entry.get("type") != "assistant" or not isinstance(content, list):
                continue
            for c in content:
                if not isinstance(c, dict) or c.get("type") != "tool_use":
                    continue
                name, args = c.get("name", ""), c.get("input") or {}
                # PROJECT HOOK: a wrap-up tool of your own whose `ask` argument puts a question to the user (name ends in wrap_up).
                if name == "AskUserQuestion" or (name.endswith("wrap_up") and args.get("ask")):
                    asked = True
    return asked


def process_lines():
    """(name, command line) of every running process, lower-cased; empty when the list cannot be read."""
    try:
        if os.name == "nt":
            script = ("Get-CimInstance Win32_Process | ForEach-Object { $_.Name + '|' + $_.CommandLine }")
            out = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True,
                                 timeout=PROCESS_PROBE_TIMEOUT_S).stdout.lower()
            return [tuple(line.partition("|")[::2]) for line in out.splitlines()]
        out = subprocess.run(["ps", "-axo", "comm=,args="], capture_output=True, text=True,
                             timeout=PROCESS_PROBE_TIMEOUT_S).stdout.lower()
        rows = []
        for line in out.splitlines():
            parts = line.strip().split(None, 1)
            if parts:
                rows.append((os.path.basename(parts[0]), parts[1] if len(parts) > 1 else ""))
        return rows
    except Exception:
        return []


def busy_processes():
    """Batch Unity and background Blender only (KIT_BUSY_PROCESSES): an editor the user has open is theirs, not work still running."""
    busy = []
    for name, cmd in process_lines():
        base = re.sub(r"\.exe$", "", name)
        if base not in BUSY_NAMES:
            continue
        # the editor's own import workers run -batchMode with -parentPid: they're the open editor, not a batch run
        if base == "unity":
            if "-batchmode" in cmd and "-parentpid" not in cmd:
                busy.append("unity (batch)")
        elif base == "blender":
            if re.search(r"(^|\s)(-b|--background)(\s|$)", cmd):
                busy.append("blender (background)")
        else:
            busy.append(base)
    return busy


def chime():
    cmd = [PLAYER]
    if os.path.basename(PLAYER).lower().startswith("ffplay"):
        cmd += ["-nodisp", "-autoexit", "-loglevel", "error", "-volume", "100"]
    cmd.append(CHIME)
    try:
        subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=PLAYER_TIMEOUT_S)
    except Exception:
        pass


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--now":
        chime()
        return
    if len(sys.argv) > 2 and sys.argv[1] == "--check":
        left = running(sys.argv[2])
        print("still running:", left or "nothing", "| processes:", busy_processes() or "none",
              "| asks the user:", asks_user(sys.argv[2]))
        return
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    transcript = data.get("transcript_path")
    if not transcript or not os.path.exists(transcript):
        return
    if asks_user(transcript) or not (running(transcript) or busy_processes()):
        chime()


if __name__ == "__main__":
    main()
