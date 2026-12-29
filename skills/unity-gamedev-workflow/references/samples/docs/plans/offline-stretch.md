*Sample from the unity-gamedev-workflow kit: adapt to your project. How a run goes: the kit's `references/offline-stretch.md`.*

# The offline stretch: what can be built with Unity closed

## Rules for builders
- Stay inside your package's files. Put a new rule's logic where an engine-free test can call it.
- Compile (`tools/unity/compile_check.py --tests --warnings`) and run `tools/unity/offline_tests.py` before every commit; put their last lines in your report.
- Every box you close needs: what was built, what the editor still owes (test, rebake, picture, play check), and a shot entry for everything that can be seen.
- Don't tick boxes and don't edit `todo.md`.

## Packages

### ui-<name>
- **Boxes:** <todo box ids>
- **Files:** <the only files or folders it may change>
- **Do:** <what to build, cheapest first>
- **Done offline when:** <the test that must pass>
- **Owed:** <pictures, editor tests, play checks>

## Waiting for the user's word
<box id: the question, and the default you would take>

## Where a bug hunt is worth most
1. Saves and load order.
2. Fight and level endings (win, lose, leave half way, quit and load).
3. Joining, leaving and co-op messages.
4. Money, rewards and unlocks.
5. Settings, input and screens.

## Where it stands
<date, time: what was started (worktrees, branches), what merged (commit), what stopped half way and where>
