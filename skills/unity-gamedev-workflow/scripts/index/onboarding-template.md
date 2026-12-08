# Onboarding: where things are

*For an agent new to {{project-name}}. Read "Rules" in full, then use the code map and `docs/generated/code-index.md` to find what your task needs and open only those files. When in doubt the code wins: fix this template if it is wrong.*

*Made by `python tools/index/generate-onboarding.py`: don't edit `docs/generated/onboarding.md` by hand. The prose is `tools/index/onboarding-template.md` (edit that); the code map is each script's first line, `// Purpose: <one line>`; the test helpers and the tools list are read from the code.*

## What the project is

<!-- Fill in: two or three lines (genre, engine version and render pipeline, platforms) and where the design docs live. -->
{{project-name}} is a Unity project. Design and story: `README.md` and `docs/`.

## Rules

<!-- Fill in or point at CLAUDE.md: the rules every agent must read before touching code. -->
- Read `CLAUDE.md` and `docs/agents/common-knowledge-and-mistakes.md` first. Then the box for your task in `todo.md`.
- Every script's first line is `// Purpose: <one line, 140 characters at most>`. The code map below is made from it.
- A new rule or gotcha goes in the doc it belongs to, not in your report.

## Read first, by task

| You're doing | Read |
|---|---|
| Anything | The rules above, then your box in `todo.md` |
| Finding a class or method | `docs/generated/code-index.md`: every type, its non-private members and the tests that name it. Grep it, don't read it: `grep -n "class Inventory" docs/generated/code-index.md` |
| Finding the test for a change | "Test helpers" below, then `docs/generated/playmode-tests.md` (`python tools/index/playmode_index.py --tier changed:<from>..<to>` prints the filter) |
| Finding an asset, a script or a doc by name | `python tools/search/asset_search.py <name>`: one go, no agent needed |
| Code nothing uses | `python tools/index/derelict_scan.py`, then read its leads: they are leads, not verdicts |
| Getting a picture or a test run from Unity | `docs/process/unity-service.md` and "How to ask Unity" below |

## How to run tests

- A new check is an EditMode test of plain logic. PlayMode only for what needs the engine, in the smallest scene that has it.
- `bash tools/unity/test.sh <tag> "<PlayMode filter>" "<EditMode filter>"` runs the named classes in a batch Unity; results land in the test output folder (`KIT_TEST_OUT`).
- `python tools/unity/results.py <results.xml>` prints the failures with their messages. Read the message before fixing.
- With the editor open, don't start a batch Unity: ask the service (below).

## How to ask Unity

- Pictures and EditMode test runs go through the open editor: `python tools/unity/request.py shot <view>`, `... lineup <paths>`, `... tests <Class;Class>`.
- A request is async: it prints an id at once. Carry on with something else, read the result later with `... status <id>`. Never wait on it.
- Look at every picture at full size before saying a look is done.

## Folder map

Every script's purpose, by folder. A name in brackets is another top-level type in the same file.

{{code-map}}

## Test helpers

Test files with no tests in them, and the helper classes other tests use. Use them before writing your own scan or stager.

{{test-helpers}}

## Tools

Everything under `tools/`, grouped by folder, each with its command.

{{tools-map}}
