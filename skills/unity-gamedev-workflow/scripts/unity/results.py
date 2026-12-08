"""A test run's results: the totals, then each test that didn't pass with its message. Read it before fixing a failure.

    python tools/unity/results.py <results.xml>

The results files are <KIT_TEST_OUT>/<tag>_edit.xml and <tag>_play.xml (written by tools/unity/test.sh; the folder defaults to
<OS temp dir>/kit-tests).
"""
import os
import sys
import xml.etree.ElementTree as ET

MESSAGE_CHARS = 2500   # how much of each failure message is printed

if len(sys.argv) < 2:
    sys.exit(__doc__)
if not os.path.exists(sys.argv[1]):
    sys.exit("no results file: Unity didn't run the tests (a compile error, or the project open in an editor?)")
r = ET.parse(sys.argv[1]).getroot()
print({k: r.get(k) for k in ("total", "passed", "failed", "skipped", "duration")})
for tc in r.iter("test-case"):
    if tc.get("result") != "Passed":
        print(tc.get("fullname"), tc.get("result"))
        m = tc.find("failure/message")
        if m is not None:
            print((m.text or "")[:MESSAGE_CHARS])
