*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# Playtest forecast

Predictions of what the user's next playtest notes will say, made before they play, so the cheap ones can be built first. Predictions live here and never in `playtest-issues.md` (the user's own). Never add a feature a forecast only wishes for: a line that only wishes for a new feature is logged as "dropped".

## The loop
1. **Pair the history.** Tag the repo at each playtest cut: `todo/NN` (the commit played against, what was asked) and `playtest/NN` (the commit where the list is complete). The list is `git diff todo/NN playtest/NN -- playtest-issues.md`. Push the tags; never rewrite main to tidy them.
2. **Score the last forecast first** (table below). Only the first real list scores the first forecast; with no history yet, start by pairing from the first playtest.
3. Read the new `playtest-issues.md`, newest list first, raw. Pair the previous todo to its notes.
4. **Forecast** the open todo's notes (rounds A, B, C ... below). Check each candidate against the code first and drop what is already handled.
5. **Fold the predictions in:** a Watch line on the box (or a numbered gate at the top of the todo for a pattern), build to it where it is cheap, then forecast again.
6. Stop when a round adds almost nothing new (it has converged).
7. After the playtest, score again. The misses become priors (section "Prior" below).

## Score of the last forecast
*(Fill in when a new list lands. One row per predicted note. Verdict: **right** (the note came), **absent** (no such note), **surprise** (a real note nobody predicted).)*

| Predicted note | Verdict | Cause of a miss (and what to change) |
|---|---|---|
| | | |

Tally: right N, absent N, surprise N. Misses to carry into the prior: ...

## Forecast for playtest NN (the open todo, section NN)

### Round A (blind: the todo as written, no Watch lines)
Write every concrete line, in the user's voice: the thing, what is wrong, what they will ask for. A false alarm costs nothing and may be a real problem they missed. No vague lines ("fights need tuning").

- *Area:* "line the user would write" -> the todo box it belongs to, or "new"
- *Area:* ...

### Round B (the todo with round A's Watch lines built)
Only what round A did not already predict. Mark each line **new**, **repeat of A** or **dropped (wish)**.

- ...

### Round C (and so on, one letter per round)
Stop when a round has nothing new. Record the convergence: "round C added 0 new lines".

## Prior (starting rules; revise after the first two real lists)
A prior, not a law. After your project's first two lists, score it and rewrite what did not hold. Keep it free of past notes (that would be the labels in the weights); keep a rule only if it held on lists it was not drawn from. Written as do / don't pairs so each rule carries its contrast. What your players tend to ask for (taste, difficulty, look) is your own: record it in `art-and-taste.md`, section "What players asked for".

- **Do** read every earlier list raw, newest first, plus the commit subjects since the last one. **Don't** forecast from the todo and this file alone.
- **Do** size the list by what is unplayed: a big build gives a long list. **Don't** size it by commit count.
- **Do** expect a thing named in any recent list to come back when its fix was checked only by a test. **Don't** expect every old note back. (A repeat of "fixed" means the fix was not verified by a picture or a player-path test: look there first.)
- **Do** write every concrete line the rules call for, in the user's voice: the thing, what is wrong, what they will ask for. **Don't** write vague lines ("needs tuning").
- **Do** check each candidate against the code first and drop what is already handled.
- Build **once before a playtest**, and only when the user asks. Check their game is not running first.
