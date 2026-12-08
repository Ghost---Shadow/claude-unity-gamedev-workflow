#!/bin/bash
# tools/unity/test.sh <tag> ["PlayModeClassA;PlayModeClassB"] ["EditModeClassA;EditModeClassB"]
# Only the relevant tests: compiles and runs the EditMode classes named (plus KIT_ALWAYS_EDIT_TESTS), then the PlayMode classes
# named, and, when KIT_SAVE_PATH is set, checks that save file's md5 before and after (a test must never touch the real save).
# The whole suite is the coordinator's to run, not an agent's. Results and logs go to <KIT_TEST_OUT>/<tag>_*.
# Run it in the background: the EditMode part takes about a minute with the compile, a PlayMode class a few minutes.
# Batch Unity cannot open a project the editor has open: with the editor running, use tools/unity/editor_tests.py instead.
#
# Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py). run.sh adds its own:
#   UNITY_EXE, UNITY_PROJECT, KIT_WORKERS, KIT_GPU_INDEX, KIT_MIN_FREE_MB, KIT_LEFTOVER_GLOBS   (see run.sh's header)
#   KIT_TEST_OUT            results and logs folder                                  default <OS temp dir>/kit-tests
#   KIT_SAVE_PATH           a save file whose md5 is compared before and after       default unset (no check)
#   KIT_ALWAYS_EDIT_TESTS   ';'-separated EditMode classes run on every call (a guard test, say)   default none
#   KIT_EDIT_LIMIT_S        wall-clock limit of the EditMode run                     default 600
#   KIT_PLAY_LIMIT_PER_CLASS_S  limit per PlayMode class, plus KIT_PLAY_LIMIT_BASE_S default 600 / 300
#   KIT_TEST_LIMIT          overrides the PlayMode limit outright (seconds)          default unset
H="$(cd "$(dirname "$0")" && pwd)"
KITCFG="$H/../kitconfig.py"
PY=""; for c in python3 python py; do "$c" -c "" >/dev/null 2>&1 && { PY="$c"; break; }; done   # first one that really runs (skips the Windows Store stub)
cfg() {  # cfg KEY DEFAULT
  local v="${!1}"
  if [ -z "$v" ] && [ -n "$PY" ] && [ -f "$KITCFG" ]; then v="$("$PY" "$KITCFG" get "$1" "$2" 2>/dev/null | tr -d '\r')"; fi
  echo "${v:-$2}"
}
tmp="$("$PY" -c 'import tempfile;print(tempfile.gettempdir())' | tr -d '\r')"
command -v cygpath >/dev/null 2>&1 && tmp="$(cygpath -u "$tmp")"
O="$(cfg KIT_TEST_OUT "$tmp/kit-tests")"; mkdir -p "$O"
SAVE="$(cfg KIT_SAVE_PATH "")"
md5_of() { [ -n "$SAVE" ] && md5sum "$SAVE" 2>/dev/null | cut -d' ' -f1; }
before="$(md5_of)"
[ -n "$SAVE" ] && echo "save md5 before: $before"
tag="${1:?usage: test.sh <tag> [playmode classes] [editmode classes]}"
rm -f "$O/${tag}_edit.xml" "$O/${tag}_play.xml" "$O/${tag}_edit.log" "$O/${tag}_play.log"
always="$(cfg KIT_ALWAYS_EDIT_TESTS "")"
edit="${always}${always:+${3:+;}}${3}"
# A wedged run stops at its limit, not hours on: a limit per PlayMode class plus a base. KIT_TEST_LIMIT (seconds) overrides it.
classes=$(echo "$2" | tr ';' '\n' | grep -c .)
limit="$(cfg KIT_TEST_LIMIT $(( classes * $(cfg KIT_PLAY_LIMIT_PER_CLASS_S 600) + $(cfg KIT_PLAY_LIMIT_BASE_S 300) )))"
if [ -n "$edit" ]; then
  bash "$H/run.sh" "$(cfg KIT_EDIT_LIMIT_S 600)" -batchmode -runTests -testPlatform EditMode -testFilter "$edit" -testResults "$O/${tag}_edit.xml" -logFile "$O/${tag}_edit.log"; echo "edit exit $?"
  grep -E "error CS" "$O/${tag}_edit.log" | sort -u | head -40
  "$PY" "$H/results.py" "$O/${tag}_edit.xml"
else
  echo "No EditMode classes named (and KIT_ALWAYS_EDIT_TESTS is empty): EditMode part skipped."
fi
if [ -n "$2" ]; then
  bash "$H/run.sh" "$limit" -batchmode -runTests -testPlatform PlayMode -testFilter "$2" -testResults "$O/${tag}_play.xml" -logFile "$O/${tag}_play.log"; echo "play exit $?"
  "$PY" "$H/results.py" "$O/${tag}_play.xml"
fi
if [ -n "$SAVE" ]; then
  after="$(md5_of)"
  echo "save md5 after: $after"
  [ "$before" = "$after" ] || echo "SAVE CHANGED: stop and tell the coordinator"
fi
echo TESTS DONE
