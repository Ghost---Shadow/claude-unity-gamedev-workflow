*Sample from the unity-gamedev-workflow kit: adapt to your project.*

# What's switched off (template)

Every gameplay feature, mission and mechanic that is in the code but off: where it's switched off, since when, why (the user's reason, in a phrase) and how to bring it back. Keep it up to date when a switch goes on or off.

"Switched off" means the player never meets the feature: no mission offered or on the board, no marker, no prompt, no spawn, no lines. A save that already had it keeps its flags; a mission under way is parked (put away by a `WithdrawWhen`-style rule, back when the switch goes on), not lost.

## 1. The one-class list (`Core/SwitchedOff.cs`)

One class, `SwitchedOff`, holds these, a public static bool each (true = off). **To switch one back on, set it to `false`**, delete its row here, and drop its case from the test that pins them. One EditMode test (`SwitchedOffTests.AsShipped_EverySwitchIsOff`) pins every switch as shipped, so no switch changes by accident; one test per switch checks what it hides. The PlayMode fixture turns them all on for the features' own older tests.

Why one class: a flag scattered across ten files is lost; one list can be read, pinned and reviewed at once.

| Switch | What's off | Where it's read | The reason |
|---|---|---|---|
| `FeatureA` (invented) | The feature's spawns, its mission and its fees; the building that hosts it still goes up. | `Module/FeatureA.cs` (`Off`, `Update`), `Missions/MissionBook.cs` (its mission) | "disable until further notice; it is already implemented" |
| `FeatureB` (invented) | Every placed instance of the decoration; its audio lines stay. | `Module/FeatureB.cs` (`Wanted`) | "it is ruining the mood" |
| `FeatureC` (invented) | The area isn't placed, its mission is never offered (a save that finished it keeps it finished, so it isn't paid twice later); the debug command says it's off. | `Module/FeatureCWorld.cs` (`Awake`) | "disable until further notice" |

## 2. Switches that live elsewhere

Older or local switches, one row each: where, since when (date, commit), the reason and how to bring it back.

| What's off | Where | Since | Reason | Bring it back |
|---|---|---|---|---|
| An optional co-op extra | `Net/ExtraShare.cs`: `Parked = true` (readonly) | <date> | "park it for now" | `Parked = false` |
| One collectible | `Module/Finds.cs`: `Off = true` on that entry | <date> | "makes no sense, disable it" | delete `Off = true` |

Minor, looks only: a held prop, a model switch. One line each with file and flag.

## 3. Tests switched off

- Which test groups are skipped, where (`Tests/PlayMode/<Fixture>.cs`), why (memory, disk, time) and the environment variable that turns them back on.
- Tests ignored with a feature (name the feature's row above).

## Not switched off, though it looks it

Flags that read like switches but are on, or are test and dev hooks (`Enabled` flags that tests turn off, instant-mode and auto-play dev hooks). List them so nobody "fixes" them.
