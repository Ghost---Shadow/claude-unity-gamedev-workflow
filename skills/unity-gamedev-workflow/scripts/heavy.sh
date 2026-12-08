#!/usr/bin/env bash
# Purpose: run one heavy command at a time machine-wide (compiles, dotnet runs, Unity shots/tests); others wait their turn.
#   tools/heavy.sh <command...>     waits for enough free memory and the lock, runs the command, frees the lock
# Memory is waited for BEFORE the lock: a job that holds the lock while it waits for RAM stalls every other job.
# With the editor open, compile and shoot inside it instead (the bridge), not through here.
#
# Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
#   KIT_HEAVY_LOCK         lock directory                                   default <OS temp dir>/kit-heavy.lock
#   KIT_HEAVY_MIN_FREE_MB  free memory to wait for before taking the lock   default 1500
#   KIT_HEAVY_STALE_MIN    a lock older than this is a crashed holder's     default 40   (minutes)
#   KIT_HEAVY_POLL_S       seconds between checks                           default 15
#   KIT_HEAVY_WAIT_ROUNDS  memory checks per lock attempt before trying    default 40
#                          the lock anyway (so a machine that never frees that much does not wait forever)
# The free-memory probe: Windows = the "Available MBytes" performance counter (PowerShell); Linux = MemAvailable in
# /proc/meminfo; macOS = vm_stat (free + inactive + speculative pages). If none works the memory wait is skipped.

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
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
      powershell.exe -NoProfile -Command "[int](Get-Counter '\Memory\Available MBytes').CounterSamples[0].CookedValue" 2>/dev/null | tr -d '\r' ;;
    Linux)
      awk '/^MemAvailable:/ { printf "%d\n", $2 / 1024 }' /proc/meminfo 2>/dev/null ;;
    Darwin)
      vm_stat 2>/dev/null | awk '/page size of/ { ps = $8 } /^Pages (free|inactive|speculative):/ { gsub("\\.", "", $3); n += $3 } END { if (ps) printf "%d\n", n * ps / 1048576 }' ;;
  esac
}

LOCK="$(cfg KIT_HEAVY_LOCK "$(os_tmp)/kit-heavy.lock")"
MIN_FREE_MB="$(cfg KIT_HEAVY_MIN_FREE_MB 1500)"
STALE_MIN="$(cfg KIT_HEAVY_STALE_MIN 40)"
POLL_S="$(cfg KIT_HEAVY_POLL_S 15)"
ROUNDS="$(cfg KIT_HEAVY_WAIT_ROUNDS 40)"

while true; do
  for _ in $(seq 1 "$ROUNDS"); do
    f="$(free_mb)"
    [ -z "$f" ] && break                       # no probe on this machine: do not wait for memory
    [ "$f" -ge "$MIN_FREE_MB" ] 2>/dev/null && break
    sleep "$POLL_S"
  done
  if mkdir "$LOCK" 2>/dev/null; then break; fi
  # A lock older than KIT_HEAVY_STALE_MIN minutes is a crashed holder's: take it over.
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin "+$STALE_MIN" 2>/dev/null)" ]; then rmdir "$LOCK" 2>/dev/null; continue; fi
  sleep "$POLL_S"
done
trap 'rmdir "$LOCK" 2>/dev/null' EXIT
"$@"
