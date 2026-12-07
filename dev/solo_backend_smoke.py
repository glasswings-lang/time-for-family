"""Playing on your own computer works for ordinary moves (7 Dec 2026).

The console's Solo mode goes through tff_client.LocalBackend. Since 19 Aug
2026 its every move except 'remember' crashed: it handed the nickname layer
`self._save`, a name that never existed (it is `self.save_path`). Nothing
checked that path, because the server and the kins use another one; the
keeper only knew the game "felt like a mess".

Pinned: through LocalBackend on a sandboxed park, a nickname is remembered,
the nickname then reaches the room, and ordinary moves answer.
"""

import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _sandbox  # noqa: E402
_sandbox.install()

import tff_client  # noqa: E402

fails = []


def check(label, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        if detail:
            print("        " + str(detail)[:300])
        fails.append(label)


b = tff_client.LocalBackend(str(_sandbox.save_path("solo_park.json")), "Tester")


def say(cmd):
    try:
        return b.command(cmd) or ""
    except Exception as e:      # the bug this pins was a crash
        return "CRASHED: %r" % (e,)


for cmd in ("dig 50",) * 4 + ("build indoor", "adopt cat"):
    out = say(cmd)
    check("solo '%s' answers without crashing" % cmd, not out.startswith("CRASHED"), out)

out = say("remember indoor 1 as the nook")
check("a nickname is remembered", "the nook" in out and not out.startswith("CRASHED"), out)
out = say("go to the nook")
check("...and the nickname takes you to the room", "Indoor 1" in out or "the nook" in out, out)
out = say("pet")
check("...and an ordinary move there answers", out and not out.startswith("CRASHED"), out)

print()
if fails:
    print("FAILED: %d check(s)" % len(fails))
    sys.exit(1)
print("All solo-play checks passed.")
