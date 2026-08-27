"""A RATCHET on checks that only say something ISN'T there.

    check("baby" not in line, "...and it stops saying its own word")

That is true when the word was correctly replaced. It is also true when the
reply is empty, when the command was never understood, when the feature does
not exist yet, and when the park fell over and said nothing at all. An absence
proves nothing on its own, because silence satisfies it.

Paired, it is fine and it is the normal way to write these:

    check("wee one" in line, "the park says YOUR word")        <- positive
    check("baby" not in line, "...and stops saying its own")   <- absence

The first one proves the park spoke. The second then means what it looks like.
Alone, an absence check is a hole with a green tick over it.

Found 2026-08-12 by the keeper, twice in one session, asking the same question
both times: "what were the ones that didn't fail on the old code, and were
they meant to pass?" Three of seven new checks turned out to pass on code
where the feature did not exist at all -- not because they were wrong, but
because absence is what a missing feature also looks like.

WHAT THIS COUNTS is checks whose condition is ONLY an absence -- no `and`, no
`or`, nothing positive anywhere in it. It does not try to work out whether a
positive check sits next to it; adjacency is not something a scanner can read
honestly, and guessing at it would make this number a lie in the other
direction. So the number is an upper bound on the risk, not a list of bugs.
Most of the ones it counts are perfectly good and sit beside a positive check.

The point is the RATCHET. A new lonely absence has to justify itself against a
number that only goes down.

Run from the project root:   python dev/lonely_absence_smoke.py
Reads source only; touches nothing. Exit 0 = clean.
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEV = ROOT / "dev"

# Measured 2026-08-12 at 133 and never once lowered, until the keeper looked at
# the number on 2026-08-21 and said it didn't look as good. It was right: a
# ratchet only stops a pile GROWING, and everyone had been reading "holding at
# 133" as good news for nine days. It was a backlog nobody had touched.
#
# Cleared to ZERO the same day, every one the same way: give the absence a
# positive assertion FROM THE SAME REPLY, in the same expression, so the check
# can tell "the word was correctly replaced" from "the park said nothing at
# all". Pairing on the line above doesn't count and shouldn't -- the detector
# can't see it, and neither can the next person reading just that check.
#
# **It is 0 now, so this has stopped being a ratchet and started being a
# rule.** A new lonely absence fails the build. That is the right setting: the
# whole point is that the failure mode is invisible, and there is no longer a
# backlog to hide a new one in.
MAX_LONELY = 0

_ABSENCE = re.compile(r'not in |not \w+\(|is None|== ""|== 0\b')
_POSITIVE = re.compile(r'\band\b|\bor\b')


def lonely(src):
    """Conditions in this file that assert only an absence."""
    out = []
    for cond in re.findall(r'check\(\s*(.{0,160}?),\s*\n?\s*["\']', src, re.S):
        if _ABSENCE.search(cond) and not _POSITIVE.search(cond):
            out.append(" ".join(cond.split())[:70])
    return out


def main():
    total = 0
    found = {}
    for path in sorted(DEV.glob("*_smoke.py")):
        if path.name == pathlib.Path(__file__).name:
            continue          # our own controls are check() calls in a string
        src = path.read_text(encoding="utf-8", errors="replace")
        hits = lonely(src)
        total += len(hits)
        if hits:
            found[path.name] = hits

    print("checks that assert ONLY an absence: %d" % total)
    for name in sorted(found, key=lambda n: -len(found[n]))[:6]:
        print("   %3d  %s" % (len(found[name]), name))

    # A ratchet that cannot detect anything passes forever. Prove it sees one.
    planted = 'check("wisp" not in reply,\n          "nobody said wisp")'
    if len(lonely(planted)) != 1:
        print("\n  FAIL  the detector can't spot a planted lonely absence")
        return 1
    print("\n  ok    positive control: a planted lonely absence is spotted")

    # ...and that it does NOT flag a paired one, or the number is noise.
    paired = 'check("wee" in reply and "baby" not in reply,\n          "yours")'
    if lonely(paired):
        print("  FAIL  the detector flags a PAIRED check -- the count is noise")
        return 1
    print("  ok    negative control: a paired check is left alone")

    if total > MAX_LONELY:
        print("\n  FAIL  %d new lonely absence check(s). An absence is also "
              "true of silence." % (total - MAX_LONELY))
        print("        Pair it with a positive assertion from the same reply,")
        print("        so the check can tell 'correct' from 'nothing "
              "happened'. Do not raise MAX_LONELY.")
        return 1
    if total < MAX_LONELY:
        print("\n  ok    down from %d to %d -- please set MAX_LONELY = %d."
              % (MAX_LONELY, total, total))
        return 0
    print("  ok    holding at %d; none of them is new" % MAX_LONELY)
    return 0


if __name__ == "__main__":
    sys.exit(main())
