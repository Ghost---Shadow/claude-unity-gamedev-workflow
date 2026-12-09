#!/bin/bash
# Purpose: code coverage of the project's own assemblies as an HTML report (the Istanbul way), or per-test coverage for the over-coverage report.
# Needs: run.sh beside this file (UNITY_EXE etc.), Unity's Code Coverage package (com.unity.testtools.codecoverage) in the project's
#        Packages/manifest.json, Python 3 (for overcoverage.py beside this file in PER_TEST mode).
# Use:   bash tools/unity/coverage.sh <tag> [edit|play|both] ["TestFilter"]
# Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
#   UNITY_PROJECT            the Unity project folder (default: found from ProjectSettings/ProjectVersion.txt)
#   KIT_COVERAGE_ASSEMBLIES  comma list of assemblies to measure, e.g. MyGame.Runtime,MyGame.Editor (required)
#   KIT_TEST_COPY            another checkout of the project to run in, so work in this one goes on (optional; it is put at this
#                            checkout's HEAD first: commit before you run); unset = run in the project itself
#   KIT_COVERAGE_OUT         where reports go (default <OS temp dir>/kit-coverage)
#   KIT_TEST_LIMIT           seconds for the run (default 3600)
#   PER_TEST=1               (a plain environment variable) coverage per test (one xml after each test, its lines alone), no HTML, then
#                            overcoverage.py ranks methods by how many tests run them and tests by what other tests already cover
# The report: <KIT_COVERAGE_OUT>/<tag>/Report/index.html (open it in a browser); the raw OpenCover xml beside it. EditMode alone is
# quick (a few minutes); PlayMode adds the small-scene tests. PER_TEST is slower: a coverage file is written after every test.
set -u
TAG=${1:?usage: coverage.sh <tag> [edit|play|both] [filter]}
MODE=${2:-edit}
FILTER=${3:-}
H="$(cd "$(dirname "$0")" && pwd)"
PY=""; for c in python3 python py; do "$c" -c "" >/dev/null 2>&1 && { PY="$c"; break; }; done   # first one that really runs (skips the Windows Store stub)
cfg() {  # cfg KEY DEFAULT: the environment, else kit.config.json (through kitconfig.py), else the default
  local v="${!1:-}"
  if [ -z "$v" ] && [ -n "$PY" ] && [ -f "$H/../kitconfig.py" ]; then v="$("$PY" "$H/../kitconfig.py" get "$1" "$2" 2>/dev/null | tr -d '\r')"; fi
  echo "${v:-$2}"
}
tmp="$("$PY" -c 'import tempfile;print(tempfile.gettempdir())' | tr -d '\r')"
command -v cygpath >/dev/null 2>&1 && tmp="$(cygpath -u "$tmp")"
ASM="$(cfg KIT_COVERAGE_ASSEMBLIES "")"
[ -n "$ASM" ] || { echo "Set KIT_COVERAGE_ASSEMBLIES, e.g. MyGame.Runtime,MyGame.Editor"; exit 2; }
PROJECT="$(cfg UNITY_PROJECT "")"
[ -n "$PROJECT" ] || PROJECT="$("$PY" -c "import sys; sys.path.insert(0, sys.argv[1]); import kitconfig; print(kitconfig.find_unity_project(sys.argv[2], up=True) or '')" "$H/.." "$(pwd)" | tr -d '\r')"
[ -n "$PROJECT" ] || { echo "No Unity project found: set UNITY_PROJECT."; exit 2; }
O="$(cfg KIT_COVERAGE_OUT "$tmp/kit-coverage")/$TAG"; rm -rf "$O"; mkdir -p "$O"
OW="$(cd "$O" && pwd -W 2>/dev/null || pwd)"

TEST_COPY="$(cfg KIT_TEST_COPY "")"
if [ -n "$TEST_COPY" ]; then
  REPO="$(git rev-parse --show-toplevel)"
  COPY="$TEST_COPY"
  git -C "$COPY" reset -q --hard && git -C "$COPY" clean -q -fd && git -C "$COPY" fetch -q "$REPO" HEAD && git -C "$COPY" checkout -q --detach FETCH_HEAD && git -C "$COPY" reset -q --hard FETCH_HEAD || { echo "the test copy couldn't be put at HEAD"; exit 1; }
  # The project's folder inside the repository, the same in the copy.
  REL="$(realpath --relative-to="$REPO" "$PROJECT" 2>/dev/null || echo .)"
  PROJECT="$COPY/$REL"
fi

INCLUDE="+${ASM//,/,+}"
FILTERS="assemblyFilters:$INCLUDE;pathFilters:-**/Tests/**,-**/Plugins/**"
OPTS="generateHtmlReport;generateHtmlReportHistory;generateBadgeReport;generateAdditionalMetrics;$FILTERS"
[ "${PER_TEST:-0}" = "1" ] && OPTS="generateTestReferences;$FILTERS"
run() {  # $1 platform
  bash "$H/run.sh" "$(cfg KIT_TEST_LIMIT 3600)" -batchmode -projectPath "$PROJECT" -runTests -testPlatform "$1" ${FILTER:+-testFilter "$FILTER"} \
    -testResults "$O/$1.xml" -logFile "$O/$1.log" -debugCodeOptimization -enableCodeCoverage \
    -coverageResultsPath "$OW" -coverageHistoryPath "$OW/history" -coverageOptions "$OPTS"
  echo "$1 exit $?"
}
case "$MODE" in
  edit) run EditMode ;;
  play) run PlayMode ;;
  both) run EditMode; run PlayMode ;;
esac
if [ "${PER_TEST:-0}" = "1" ]; then
  "$PY" "$H/overcoverage.py" "$O"
  exit $?
fi
R=$(find "$O" -name index.html -path "*Report*" | head -1)
if [ -n "$R" ]; then echo "REPORT $R"; grep -oE "Line coverage:</th><td[^>]*>[^<]*" "$R" | sed 's/<[^>]*>//g' | head -1; else echo "no report: is com.unity.testtools.codecoverage in the manifest? see $O/*.log"; fi
