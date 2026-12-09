#!/bin/sh
# Purpose: refuse a commit of a rebuilt generated file (a scene, a big baked asset) that no review has looked at since it was built.
# Needs: git and a POSIX shell. Install: call it from .git/hooks/pre-commit (or your hook manager): sh tools/hooks/pre_commit_gate.sh
# Settings (environment variable, else kit.config.json, else the default; see tools/kitconfig.py):
#   KIT_GATED_FILE      the staged path to guard, relative to the repository (e.g. Game/Assets/Scenes/Main.unity). Required; no value = no gate.
#   KIT_REVIEW_DIR      folder of review reports, relative to the repository (default docs/test-runs/picture-review); newest *.md counts
#   KIT_LANDMARK_CHECK  optional command run first (e.g. "python tools/my_landmarks_check.py --staged"); a non-zero exit refuses the commit
# Why: a rebuild that silently lost a feature (a bridge, a room) was committed unseen and found only in play. The gate asks that a
# review report newer than the file exists and has no WRONG row left (mark each FIXED or ACCEPTED with the reason).
root=$(git rev-parse --show-toplevel)
HERE=$(cd "$(dirname "$0")" && pwd)
cfg() {  # cfg KEY: the environment, else kit.config.json through kitconfig.py (looked for beside tools/ and at the repo root)
  eval "v=\${$1:-}"
  if [ -z "$v" ]; then
    for py in python3 python py; do
      "$py" -c "" >/dev/null 2>&1 || continue
      for k in "$HERE/../kitconfig.py" "$root/tools/kitconfig.py"; do
        [ -f "$k" ] && { v=$("$py" "$k" get "$1" "" 2>/dev/null | tr -d '\r'); break; }
      done
      break
    done
  fi
  printf '%s' "$v"
}
KIT_GATED_FILE=$(cfg KIT_GATED_FILE); KIT_REVIEW_DIR=$(cfg KIT_REVIEW_DIR); KIT_LANDMARK_CHECK=$(cfg KIT_LANDMARK_CHECK)
[ -n "$KIT_GATED_FILE" ] || exit 0
git diff --cached --name-only | grep -qx "$KIT_GATED_FILE" || exit 0

if [ -n "$KIT_LANDMARK_CHECK" ]; then
  if ! (cd "$root" && sh -c "$KIT_LANDMARK_CHECK"); then
    echo "Refused: $KIT_LANDMARK_CHECK failed (above). Fix the generator, or accept the change on purpose in its list." >&2
    exit 1
  fi
fi

gated="$root/$KIT_GATED_FILE"
dir="$root/${KIT_REVIEW_DIR:-docs/test-runs/picture-review}"
report=$(ls -t "$dir"/*.md 2>/dev/null | head -1)
if [ -z "$report" ] || [ "$report" -ot "$gated" ]; then
  echo "Refused: no review since $KIT_GATED_FILE was rebuilt. Run the review, then commit (reports go in $dir)." >&2
  exit 1
fi
# A view marked WRONG: its row in the table ("| WRONG |") or its heading ("view: WRONG"); not "no WRONG views" in the summary.
pat='[|] *WRONG *[|]|: *WRONG([^A-Za-z]|$)'
if grep -qE "$pat" "$report"; then
  echo "Refused: the review $report still has WRONG views:" >&2
  grep -nE "$pat" "$report" | head -10 >&2
  echo "Fix them, or mark each FIXED or ACCEPTED in the report with the reason." >&2
  exit 1
fi
exit 0
