#!/usr/bin/env bash
# Purpose: run one heavy command at a time machine-wide (compiles, dotnet runs, Unity shots/tests); others wait their turn.
#   tools/heavy.sh <command...>     waits for enough free memory and the lock, runs the command, frees the lock
#   tools/heavy.sh --status         who holds the lock, whether that process is alive, and the free memory
# Memory is waited for BEFORE the lock: a job that holds the lock while it waits for RAM stalls every other job.
# With the editor open, compile and shoot inside it instead (the bridge), not through here.
#
# Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
#   KIT_HEAVY_LOCK         lock directory                                   default <OS temp dir>/kit-heavy.lock
#   KIT_HEAVY_MIN_FREE_MB  free memory to wait for before taking the lock   default 1500
#   KIT_HEAVY_STALE_MIN    a lock with no holder file (a reboot or a killed shell left it) older than this is taken over   default 2   (minutes)
#   KIT_HEAVY_POLL_S       seconds between checks                           default 15
#   KIT_HEAVY_WAIT_ROUNDS  0 (the default) = wait for memory for as long as it takes; N = after N checks take the lock anyway
#                          (only for a machine that can never free that much: a job that falls through runs and pages)
#   KIT_HEAVY_WAIT_S       a waiter gives up after this many seconds behind the lock, naming its holder: exit 75   default 1800 (0 = never)
#   KIT_HEAVY_MAX_S        a holder's command is stopped after this many seconds and the lock freed: exit 124      default 2700 (0 = never)
#                          (a longer job sets it higher for itself)
# How it holds together:
#  - The lock folder holds holder.txt (pid, since, cmd). A waiter takes the lock over only when that pid is gone (crashed,
#    killed, a reboot), never by the lock's age, so a long rebuild is never run over.
#  - The free-memory probe: Git Bash/MSYS = MemFree in /proc/meminfo (there it is the available physical memory; no PowerShell
#    per poll), else the "Available MBytes" performance counter (PowerShell); Linux = MemAvailable in /proc/meminfo; macOS = vm_stat
#    (free + inactive + speculative pages). If none works, that is said and the memory wait is skipped.
#  - Waiting says so on stderr every 5 minutes (what it waits for, who holds the lock), so a stuck queue shows.
#  - The whole body is one { } block, read before it runs, so an edit to this file can't change a copy already running.
{

HERE="$(cd "$(dirname "$0")" && pwd)"
PY=""; for c in python3 python py; do "$c" -c "" >/dev/null 2>&1 && { PY="$c"; break; }; done   # first one that really runs (skips the Windows Store stub)

# cfg KEY DEFAULT: the environment, else kit.config.json (through kitconfig.py), else the default.
cfg() {
  local v="${!1}"
  if [ -z "$v" ] && [ -n "$PY" ] && [ -f "$HERE/kitconfig.py" ]; then
    v="$("$PY" "$HERE/kitconfig.py" get "$1" "$2" 2>/dev/null | tr -d '\r')"
  fi
  echo "${v:-$2}"
}

os_tmp() {
  local t=""
  [ -n "$PY" ] && t="$("$PY" -c 'import tempfile;print(tempfile.gettempdir())' 2>/dev/null | tr -d '\r')"
  [ -z "$t" ] && t="${TMPDIR:-${TEMP:-/tmp}}"
  if command -v cygpath >/dev/null 2>&1; then t="$(cygpath -u "$t")"; fi
  echo "$t"
}

free_mb() {  # prints available MB, or nothing when it cannot be probed
  local kb
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
      kb=$(awk '/^MemFree:/ {print $2}' /proc/meminfo 2>/dev/null)
      if [ -n "$kb" ]; then echo $((kb / 1024)); return; fi
      powershell.exe -NoProfile -Command "[int](Get-Counter '\Memory\Available MBytes').CounterSamples[0].CookedValue" 2>/dev/null | tr -d '\r' ;;
    Linux)
      awk '/^MemAvailable:/ { printf "%d\n", $2 / 1024 }' /proc/meminfo 2>/dev/null ;;
    Darwin)
      vm_stat 2>/dev/null | awk '/page size of/ { ps = $8 } /^Pages (free|inactive|speculative):/ { gsub("\.", "", $3); n += $3 } END { if (ps) printf "%d\n", n * ps / 1048576 }' ;;
  esac
}

LOCK="$(cfg KIT_HEAVY_LOCK "$(os_tmp)/kit-heavy.lock")"
MIN_FREE_MB="$(cfg KIT_HEAVY_MIN_FREE_MB 1500)"
STALE_MIN="$(cfg KIT_HEAVY_STALE_MIN 2)"
POLL_S="$(cfg KIT_HEAVY_POLL_S 15)"
WAIT_S="$(cfg KIT_HEAVY_WAIT_S 1800)"
MAX_S="$(cfg KIT_HEAVY_MAX_S 2700)"
ROUNDS="$(cfg KIT_HEAVY_WAIT_ROUNDS 0)"

holder_pid() { sed -n 's/^pid=//p' "$LOCK/holder.txt" 2>/dev/null | head -1; }

# Whether process $1 is still running (tasklist on Windows, kill -0 elsewhere).
alive() {
  [ -n "$1" ] || return 1
  if command -v tasklist >/dev/null 2>&1; then
    tasklist //FI "PID eq $1" //NH 2>/dev/null | grep -q " $1 "
  else
    kill -0 "$1" 2>/dev/null
  fi
}

holder_line() {
  if [ -f "$LOCK/holder.txt" ]; then
    local pid; pid=$(holder_pid)
    echo "held by pid $pid ($(alive "$pid" && echo alive || echo GONE)) since $(sed -n 's/^since=//p' "$LOCK/holder.txt"): $(sed -n 's/^cmd=//p' "$LOCK/holder.txt")"
  elif [ -d "$LOCK" ]; then
    echo "held (no holder.txt: just taken)"
  else
    echo "free"
  fi
}

if [ "$1" = "--status" ]; then
  echo "lock: $(holder_line)"
  echo "free memory: $(free_mb) MB (jobs wait for $MIN_FREE_MB)"
  exit 0
fi

# A nested call (a job run under heavy.sh that calls heavy.sh again, e.g. a script that runs Blender through it) would wait on
# its own lock forever: the holder exports KIT_HEAVY_HELD, and a heavy.sh that sees it is already inside the lock and just runs.
# One lock only: never take a second lock while holding this one, and never wait for this one while holding another.
if [ -n "$KIT_HEAVY_HELD" ]; then exec "$@"; fi

me=$(cat /proc/$$/winpid 2>/dev/null || echo $$)   # the Windows pid under Git Bash, so tasklist can find it
waited=0; lock_waited=0
say() { echo "heavy.sh [$me]: $* (waited ${waited}s)" >&2; }
progress() { [ "$waited" -gt 0 ] && [ $((waited % 300)) -lt "$POLL_S" ] && say "$*"; }

while true; do
  # Memory first, for as long as it takes (or ROUNDS checks when a limit is set).
  checks=0
  while true; do
    f="$(free_mb)"
    if [ -z "$f" ] || ! [ "$f" -eq "$f" ] 2>/dev/null; then
      [ "$waited" -eq 0 ] && echo "heavy.sh: free memory can't be read on this machine; not waiting for memory" >&2
      break
    fi
    [ "$f" -ge "$MIN_FREE_MB" ] && break
    checks=$((checks + 1))
    [ "$ROUNDS" -gt 0 ] && [ "$checks" -ge "$ROUNDS" ] && break
    progress "waiting for memory: ${f} MB free, need ${MIN_FREE_MB}; lock $(holder_line)"
    sleep "$POLL_S"; waited=$((waited + POLL_S))
  done

  if mkdir "$LOCK" 2>/dev/null; then
    printf 'pid=%s\nsince=%s\ncmd=%s\n' "$me" "$(date '+%Y-%m-%d %H:%M:%S')" "$*" > "$LOCK/holder.txt"
    break
  fi

  # Taken. The holder crashed if its process is gone; give a just-made lock a moment to get its holder.txt.
  pid=$(holder_pid)
  if [ -n "$pid" ] && ! alive "$pid"; then
    say "lock holder pid $pid is gone (crashed or killed): taking the lock over"
    rm -f "$LOCK/holder.txt"; rmdir "$LOCK" 2>/dev/null
    continue
  fi
  if [ -z "$pid" ] && [ -n "$(find "$LOCK" -maxdepth 0 -mmin "+$STALE_MIN" 2>/dev/null)" ]; then
    say "lock without a holder for over $STALE_MIN minutes: taking it over"
    rmdir "$LOCK" 2>/dev/null
    continue
  fi
  progress "waiting for the lock: $(holder_line)"
  if [ "$WAIT_S" -gt 0 ] && [ "$lock_waited" -ge "$WAIT_S" ]; then
    say "GIVING UP after ${WAIT_S}s behind the lock: $(holder_line)"
    exit 75
  fi
  lock_waited=$((lock_waited + POLL_S))
  sleep "$POLL_S"; waited=$((waited + POLL_S))
done
trap 'rm -f "$LOCK/holder.txt"; rmdir "$LOCK" 2>/dev/null' EXIT
if [ "$MAX_S" -gt 0 ] && command -v timeout >/dev/null 2>&1; then
  KIT_HEAVY_HELD="$me" timeout -k 30 "$MAX_S" "$@"
  rc=$?
  [ "$rc" -eq 124 ] && echo "heavy.sh: STOPPED after holding the lock ${MAX_S}s (KIT_HEAVY_MAX_S): $*" >&2
  exit $rc
fi
KIT_HEAVY_HELD="$me" "$@"
exit $?
}
