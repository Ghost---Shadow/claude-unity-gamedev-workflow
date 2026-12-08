#!/bin/bash
# tools/unity/run.sh <limit-seconds> <unity args...>
# Batch Unity on this repo with a wall-clock limit. If it runs over (the test runner wedged, say), it kills that batch Unity
# and its import workers and nothing else: never the user's open editor, and never the batch Unity of another checkout (each
# checkout stops only its own, found by its absolute -projectPath).
# Exit code: Unity's, or 124 if it was stopped for taking too long, or 75 if memory never came free.
#
# Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
#   UNITY_EXE               path of the Unity editor binary (Unity.exe on Windows). REQUIRED, no default.
#   UNITY_PROJECT           the Unity project folder              default: found from ProjectSettings/ProjectVersion.txt
#   KIT_MIN_FREE_MB         free memory to wait for before starting Unity            default 1500
#   KIT_MEM_WAIT_ROUNDS     memory checks before giving up (exit 75)                 default 30
#   KIT_MEM_WAIT_S          seconds between memory checks                            default 10
#   KIT_WORKERS             Unity job workers (-job-worker-count)                    default 2
#   KIT_GPU_INDEX           if set, -force-device-index <n>: pin batch Unity to that GPU (see below)   default unset
#   KIT_COOLDOWN            seconds to wait after the last batch run                 default 0
#   KIT_LICENSE_WAIT_ROUNDS checks for a leftover licensing client (Windows)         default 30
#   KIT_LICENSE_POLL_S      seconds between those checks                             default 2
#   KIT_LOWER_PRIORITY_ROUNDS / KIT_LOWER_PRIORITY_POLL_S   how long (rounds x seconds) to keep lowering the batch
#                           Unity's priority while it starts up                      default 12 x 5
#   KIT_KILL_AFTER_S        grace between the stop signal and the kill               default 20
#   KIT_LEFTOVER_GLOBS      ';'-separated globs, relative to the project, of files a killed test run leaves behind
#                           (removed with their .meta after a watchdog stop)         default Assets/InitTestScene*.unity
# Examples:  UNITY_EXE="/path/to/Unity" bash tools/unity/run.sh 600 -batchmode -runTests -testPlatform EditMode -testResults out.xml
# -projectPath is added for you (the project above) when you do not pass one; a relative one is made absolute.
limit=$1; shift
HERE="$(cd "$(dirname "$0")" && pwd)"
KITCFG="$HERE/../kitconfig.py"
PY=""; for c in python3 python py; do "$c" -c "" >/dev/null 2>&1 && { PY="$c"; break; }; done   # first one that really runs (skips the Windows Store stub)
cfg() {  # cfg KEY DEFAULT
  local v="${!1}"
  if [ -z "$v" ] && [ -n "$PY" ] && [ -f "$KITCFG" ]; then v="$("$PY" "$KITCFG" get "$1" "$2" 2>/dev/null | tr -d '\r')"; fi
  echo "${v:-$2}"
}
IS_WIN=0; case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) IS_WIN=1;; esac
topath() { if command -v cygpath >/dev/null 2>&1; then cygpath -u "$1"; else echo "$1"; fi; }   # a Windows path as bash sees it
frompath() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else echo "$1"; fi; } # a path as Unity's command line has it

UEXE="$(cfg UNITY_EXE "")"
[ -z "$UEXE" ] && { echo "Set UNITY_EXE (the Unity editor binary), in the environment or kit.config.json."; exit 2; }
U="$(topath "$UEXE")"
cd "$HERE/../.."   # the repo root: relative args resolve from here
REPO="$(pwd)"
PROJ="$(cfg UNITY_PROJECT "")"
if [ -z "$PROJ" ] && [ -n "$PY" ]; then
  PROJ="$("$PY" -c "import sys; sys.path.insert(0, sys.argv[1]); import kitconfig; print(kitconfig.find_unity_project(sys.argv[2]) or '')" "$HERE/.." "$REPO" | tr -d '\r')"
fi
[ -z "$PROJ" ] && { echo "No Unity project found: set UNITY_PROJECT (a folder holding ProjectSettings/ProjectVersion.txt)."; exit 2; }
case "$PROJ" in /*|?:*) ;; *) PROJ="$REPO/$PROJ";; esac
PROJ_W="$(frompath "$PROJ")"

# free_mb: available memory in MB, or nothing when it cannot be probed (then the wait is skipped).
free_mb() {
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) powershell.exe -NoProfile -Command "[int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1KB)" 2>/dev/null | tr -d '\r' ;;
    Linux) awk '/^MemAvailable:/ { printf "%d\n", $2 / 1024 }' /proc/meminfo 2>/dev/null ;;
    Darwin) vm_stat 2>/dev/null | awk '/page size of/ { ps = $8 } /^Pages (free|inactive|speculative):/ { gsub("\\.", "", $3); n += $3 } END { if (ps) printf "%d\n", n * ps / 1048576 }' ;;
  esac
}
# Not with too little memory free: a batch Unity takes several GB, and a machine short of memory can go down hard.
# Wait up to KIT_MEM_WAIT_ROUNDS x KIT_MEM_WAIT_S seconds for KIT_MIN_FREE_MB to be free, then give up (exit 75).
MIN_FREE_MB="$(cfg KIT_MIN_FREE_MB 1500)"; ROUNDS="$(cfg KIT_MEM_WAIT_ROUNDS 30)"; WAIT_S="$(cfg KIT_MEM_WAIT_S 10)"
for i in $(seq 1 "$ROUNDS"); do
  f="$(free_mb)"
  [ -z "$f" ] && break
  [ "${f:-0}" -ge "$MIN_FREE_MB" ] && break
  [ "$i" -eq "$ROUNDS" ] && { echo "LOW MEMORY: only ${f} MB free, Unity not started. Close other software, or lower KIT_MIN_FREE_MB."; exit 75; }
  echo "Only ${f} MB free; waiting for ${MIN_FREE_MB} MB before starting Unity..."; sleep "$WAIT_S"
done

# (Windows) A licensing client left by a Unity that was stopped by force holds Unity's licence mutex for a while, and a new
# batch Unity then exits at once ("Another instance of Unity.Licensing.Client is already running"). Wait for it to go, only
# while no Unity at all is running (with one running, the client is that Unity's own), for a bounded time; no fixed sleep.
if [ "$IS_WIN" = 1 ]; then
  orphan_client() { powershell.exe -NoProfile -Command "if ((Get-Process Unity -ErrorAction SilentlyContinue) -eq \$null -and (Get-Process Unity.Licensing.Client -ErrorAction SilentlyContinue)) { 'yes' }" | tr -d '\r'; }
  LROUNDS="$(cfg KIT_LICENSE_WAIT_ROUNDS 30)"; LPOLL="$(cfg KIT_LICENSE_POLL_S 2)"
  for i in $(seq 1 "$LROUNDS"); do
    [ "$(orphan_client)" = "yes" ] || break
    [ "$i" -eq 1 ] && echo "A stopped Unity's licensing client is still running; waiting for it to exit..."
    sleep "$LPOLL"
  done
fi

# -projectPath made absolute (and added when missing), so the watchdog can tell this checkout's Unity from another's.
args=(); prev=""; have_proj=0
for a in "$@"; do
  if [ "$prev" = "-projectPath" ]; then
    have_proj=1
    case "$a" in /*|?:*) ;; *) a="$(frompath "$REPO/$a")";; esac
    PROJ_W="$a"
  fi
  args+=("$a"); prev="$a"
done
[ "$have_proj" = 0 ] && args+=(-projectPath "$PROJ_W")
set -- "${args[@]}"

# Gentle on the machine: a fraction of the CPU's threads for Unity's jobs, not all of them (KIT_WORKERS, default 2), and this
# checkout's batch Unity and its import workers at below-normal priority once they're up. A cool-down between runs is available
# (KIT_COOLDOWN seconds, default none) for machines that reset under repeated batch runs.
# Windows machines with a graphics driver that blue-screens when a DLL or EXE is loaded from a path of 280+ characters: keep
# project paths short, and never run Unity, tests or builds in a git worktree with its own Library (its long path counts);
# never copy Library, PackageCache or ScriptAssemblies into temp or a scratchpad.
stamp="${TMPDIR:-${TEMP:-/tmp}}/kit-unity-last-run"
cool="$(cfg KIT_COOLDOWN 0)"
if [ -f "$stamp" ]; then
  wait=$(( $(cat "$stamp") + cool - $(date +%s) ))
  [ "$wait" -gt 0 ] && { echo "Cooling down ${wait} s after the last run..."; sleep "$wait"; }
fi
workers="$(cfg KIT_WORKERS 2)"
PRIO_ROUNDS="$(cfg KIT_LOWER_PRIORITY_ROUNDS 12)"; PRIO_POLL="$(cfg KIT_LOWER_PRIORITY_POLL_S 5)"
if [ "$IS_WIN" = 1 ]; then
  ( for i in $(seq 1 "$PRIO_ROUNDS"); do
      sleep "$PRIO_POLL"
      powershell.exe -NoProfile -Command "
        Get-CimInstance Win32_Process -Filter \"Name='Unity.exe'\" | Where-Object { \$_.CommandLine -match '-batchmode' -and \$_.CommandLine.Contains('$PROJ_W') } | ForEach-Object {
          try { (Get-Process -Id \$_.ProcessId).PriorityClass = 'BelowNormal' } catch {} }" >/dev/null 2>&1
    done ) &
fi
# KIT_GPU_INDEX: on a machine with an integrated and a discrete GPU, pin batch Unity to the discrete one (usually adapter 0)
# rather than let it pick; leave it unset to let Unity choose.
gpu=(); gpu_index="$(cfg KIT_GPU_INDEX "")"
[ -n "$gpu_index" ] && gpu=(-force-device-index "$gpu_index")
timeout --kill-after="$(cfg KIT_KILL_AFTER_S 20)" "$limit" "$U" "$@" -job-worker-count "$workers" "${gpu[@]}"
code=$?
date +%s > "$stamp"
if [ $code -eq 124 ] || [ $code -eq 137 ]; then
  echo "WATCHDOG: Unity ran past ${limit}s and was stopped."
  if [ "$IS_WIN" = 1 ]; then
    powershell.exe -NoProfile -Command "
      \$mine = Get-CimInstance Win32_Process -Filter \"Name='Unity.exe'\" | Where-Object { \$_.CommandLine -match '-batchmode' -and (\$_.CommandLine -match '-runTests' -or \$_.CommandLine -match '-executeMethod') -and \$_.CommandLine.Contains('$PROJ_W') }
      foreach (\$p in \$mine) {
        Get-CimInstance Win32_Process -Filter \"ParentProcessId=\$(\$p.ProcessId)\" | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }
        Stop-Process -Id \$p.ProcessId -Force -ErrorAction SilentlyContinue
      }"
  else
    # Batch Unity processes of this project only (-batchmode and this project's path on the command line), children first.
    ps -axo pid=,command= | awk -v proj="$PROJ_W" 'index($0, "-batchmode") && index($0, proj) && (index($0, "-runTests") || index($0, "-executeMethod")) { print $1 }' | while read -r pid; do
      pkill -KILL -P "$pid" 2>/dev/null; kill -KILL "$pid" 2>/dev/null
    done
  fi
  # A killed test run leaves its scratch scenes behind: remove them (KIT_LEFTOVER_GLOBS, relative to the project).
  IFS=';' read -ra globs <<< "$(cfg KIT_LEFTOVER_GLOBS 'Assets/InitTestScene*.unity')"
  for g in "${globs[@]}"; do
    [ -n "$g" ] && rm -f "$PROJ"/$g "$PROJ"/$g.meta
  done
  exit 124
fi
exit $code
