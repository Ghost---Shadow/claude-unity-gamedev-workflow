*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# Agent worktrees and the disk

Every builder agent works in its own git worktree under `.claude/worktrees/agent-*`: a full checkout of the project, several GB
with the art. They don't go away by themselves when their branch is merged.

**What goes wrong:** a day of agents leaves dozens of worktrees, nearly all already merged, and the disk fills (a low-disk
warning, then failed imports). Removing the merged ones frees tens of GB at once. A rule of "keep a worktree until the user has
seen its work" lets them pile up; the rule below replaces it.

## The rule (the coordinator, the main session)

- **After every merge of an agent's branch, remove its worktree and branch**, unless that agent is still running or the user is
  about to ask it for more (then name it with `--keep`):

      python tools/process/worktrees.py --clean --keep <agent-id-of-a-running-agent>

  It removes only worktrees whose branch is merged into main and that hold nothing uncommitted, and prints the free disk.
- **Before starting more agents**, run `python tools/process/worktrees.py`. It exits 1 (and says so) past `KIT_MAX_WORKTREES`
  worktrees or under `KIT_MIN_FREE_GB` GB free: clean up first. An unmerged one is merged or its agent asked about, never
  deleted unseen.
- An agent whose worktree is gone can't be resumed well (its transcript points at the old folder). Follow-ups then go to a
  fresh agent briefed with that area's `knowledge.md`, which every agent writes before it reports.
- A parked checkout or branch you keep on purpose (an experiment waiting for the user's check) is named in `--keep` or lives
  outside `.claude/worktrees/`, so the clean-up never touches it.
