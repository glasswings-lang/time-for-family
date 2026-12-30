"""No part of the game too big to read whole.

WHAT THIS IS FOR
----------------
The keeper, 30 Dec 2026: "the goal of the size limit isn't to constrain the
code, it's to stop poor claude from having to waid through dence, unrelated
python to get to a part of the game in particular."

The keeper can't read the code, so the sessions that come after are the only
readers it has, and a file too long to read whole gets searched and skimmed.
That is how things get missed.

Until that day this counted every statement in the whole game, added together.
It complained about a tidy new file and said nothing about one file growing to
8,500 lines.

THE RULE
--------
**RATCHET: `MAX_FILE_LINES` is 1500.** No file of the game is longer than that.
Something new goes in its own file.

The files that were already longer are listed in TOO_BIG at the length they
were. They may only get SHORTER, until they're split by subject and come off
the list. Never raise a number there: move something out instead.

Lines, not statements: it's the reading that costs, and comments are read too.
Don't cut a reason out to fit; move a whole subject out, reasons and all.

Run from project root:   python dev/engine_size_smoke.py    Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

MAX_FILE_LINES = 1500

TOO_BIG = {
    "tff_announcements.py": 3659,
    "tff_engine.py": 8504,
    "tff_play.py": 2991,
    "tff_play_authoring.py": 3294,
    "tff_play_core.py": 3571,
    "tff_play_who.py": 1702,
    "tff_vocab.py": 1817,
}


def too_long(lengths, pinned):
    """What's over: [(file, its lines, what it may have)]."""
    return [(name, n, pinned.get(name, MAX_FILE_LINES))
            for name, n in sorted(lengths.items())
            if n > pinned.get(name, MAX_FILE_LINES)]


lengths = {p.name: len(p.read_text(encoding="utf-8").splitlines())
           for p in [*ROOT.glob("*.py"), *ROOT.glob("*.pyw")]}
failures = 0


def check(cond, label):
    global failures
    print(("  ok   " if cond else "  FAIL ") + label)
    failures += not cond


check("tff_engine.py" in lengths, "the game's files were found (%d)" % len(lengths))
over = too_long(lengths, TOO_BIG)
for name, n, most in over:
    print("       %s is %d lines and may have %d: move a subject into its own "
          "file" % (name, n, most))
check(not over, "no file of the game has grown too long to read")
for name, most in sorted(TOO_BIG.items()):
    now = lengths.get(name, 0)
    if now <= MAX_FILE_LINES:
        print("  note %s fits now: take it off TOO_BIG" % name)
    elif now < most:
        print("  note %s is down to %d: set that in TOO_BIG" % (name, now))
check(too_long({"new.py": MAX_FILE_LINES + 1, "old.py": 2001}, {"old.py": 2000})
      == [("new.py", 1501, 1500), ("old.py", 2001, 2000)],
      "control: a new long file and a grown old one are both caught")

print("\n%s" % ("FAILURES: %d" % failures if failures else "ALL PASS"))
sys.exit(1 if failures else 0)
