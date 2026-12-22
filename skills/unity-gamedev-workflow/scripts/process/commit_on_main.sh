#!/usr/bin/env bash
# Purpose: commit and push exact paths on main under the heavy lock, so the Unity service can't switch branches mid-commit.
#   tools/process/commit_on_main.sh "message" path [path...]
# The service checks agents' branches out in the main checkout while it holds the lock (tools/heavy.sh). A commit made between "is
# HEAD main?" and "git commit" could land on an agent's branch; under the lock the check and the commit can't be split.
# Settings: KIT_MAIN_BRANCH (default main). Any Co-Authored-By line is the caller's to put in the message.
set -u
[ $# -ge 2 ] || { echo "usage: commit_on_main.sh \"message\" path [path...]" >&2; exit 2; }
here=$(cd "$(dirname "$0")/../.." && pwd)
cd "$here" || exit 1
KIT_HEAVY_MIN_FREE_MB=${KIT_HEAVY_MIN_FREE_MB:-0} exec bash "$(dirname "$0")/../heavy.sh" bash -c '
  msg=$1; shift
  main=${KIT_MAIN_BRANCH:-main}
  b=$(git symbolic-ref --short -q HEAD)
  if [ "$b" != "$main" ]; then echo "HEAD is ${b:-detached}, not $main: not committing" >&2; exit 3; fi
  git add -- "$@" || exit 4
  git diff --cached --quiet && { echo "nothing to commit in those paths"; exit 0; }
  git commit -q -m "$msg" || exit 5
  git push -q || exit 6
  git log --oneline -1
' commit_on_main "$@"
