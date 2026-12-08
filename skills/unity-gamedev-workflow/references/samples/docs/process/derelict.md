*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# Derelict code: the scan and its leads workflow

Over a long project, features get dropped and their classes stay: types nothing makes, strings nothing reads, test-only helpers. Players never meet them, but every agent has to read past them, and the onboarding map lists them as live. A periodic sweep keeps this down.

## How to sweep

`python tools/index/derelict_scan.py <repo root> <out.json>` lists every top-level type under the code roots (`KIT_CODE_ROOTS`) with:

- the files that name it outside its own file;
- whether it is a MonoBehaviour on a scene, prefab or asset (found by its script's GUID) or added by `AddComponent<T>`;
- whether it is an entry point (`RuntimeInitializeOnLoadMethod`, `MenuItem`, a test);
- the localisation keys nothing names.

**Its lists are leads, not verdicts.** Each lead is then read by hand: most are live (an enum its own class uses, a test's helper). A typical first sweep of a large project: a dozen types named nowhere outside their own file, a few dozen named only by tests, and a short list of really dead ones.

## Verdicts, in a ledger

Record each sweep in this file, in three tables, so the next sweep doesn't re-argue them:

| Verdict | Meaning |
|---|---|
| **Wired in** | The feature was wanted: connect it (a scene, a prefab, a call) and add a test. |
| **Deleted** | Nothing makes it, nothing tests it, the game does it another way. Delete the code, its strings, its test and its credit line. |
| **Kept** | Looks dead but has a reason: only tests read it by design (a rules class the tests share), an editor tool run by `-executeMethod` from a doc or script, a component added by an editor baker, a type used only inside its own file. Write the reason down. |

Example rows (invented):

| What | Where | Verdict |
|---|---|---|
| `WidgetSpawner` | `Module/WidgetSpawner.cs` | **Wired in**: placed by the scene builder, test added. |
| `OldMinigame` | `Module/` | **Deleted**: no scene or prefab has it, no test uses it; the current one replaced it. |
| `SizeLineup` | `Editor/` | **Kept**: no menu item, run in batch with `-executeMethod` by `tools/`. |

## What a scan can't find

Write these under "For later" in the ledger rather than pretending they were swept:

- **Strings built at runtime.** Every localisation key is named by some code or data, counting the families read by a built key (a prefix plus an id). A dead line inside such a family needs each family's reader read.
- **Dead methods and fields inside live classes.** A type-level sweep only.
- **Generated docs.** `docs/generated/onboarding.md` and `docs/generated/code-index.md` still list deleted classes until `tools/index/generate-onboarding.py` is run again: run it after each sweep.
- **Code being refactored.** Don't delete in an area an agent is reshaping; re-run the scan once that lands.

## Leads workflow

1. The user (or a playtest note) says "there is derelict code for features that don't exist". Add a todo box.
2. Run the scan; read each lead; sort it into the three tables.
3. Where the user's note names a feature ("integrate or delete"), decide by what the game wants, and say so in the verdict.
4. A type with no user that waits on an open todo box is **Kept**, with the box named; delete it only if the user drops the box.
5. Re-run the scan after big refactors; note the totals (types scanned, unused keys) in a dated line, so a trend is visible.
