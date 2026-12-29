"""What somebody else does is told as theirs, not as yours.

The feed keeps a move as it was typed and answered, and both windows used to show
it like that: "> dig 50", then "You step into the pond", under somebody else's
name. (The keeper, 29 Dec 2026: "when kin do moves, they show in the transcript
like you've done them. Like, if someone digs, it'll show the raw dig command".)

Run from project root:   python dev/others_moves_smoke.py    Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

import tff_feed                                        # noqa: E402

_failures = []


def told(text, want, who="Willow"):
    got = tff_feed.as_news(who, text)
    print("  %s %s" % ("ok  " if got == want else "FAIL", want.splitlines()[-1]))
    if got != want:
        print("       got: %r" % got)
        _failures.append(want)


told("> dig 50\nDug 50 times and found: 2 acorns.",
     "Dug 50 times and found: 2 acorns.")
told("> go pond\nYou step into the pond.", "Willow steps into the pond.")
told("> x\nYou've already fed them, and you're out of moss.",
     "Willow has already fed them, and Willow is out of moss.")
told("> x\nYou already have a room.", "Willow already has a room.")
told("> pet Bay\nBay leans into your hand and looks up at you.",
     "Bay leans into Willow's hand and looks up at Willow.")
told("> x\nYou don't have a room. You haven't got moss. You reach out.",
     "Willow doesn't have a room. Willow hasn't got moss. Willow reaches out.")
told("> zorp\nDid you mean 'move'? Tell me which one you mean.",
     "Did Willow mean 'move'? Tell me which one Willow means.")
told("> x\nSay 'you pick' and I'll choose. Would you like that?",
     "Say 'you pick' and I'll choose. Would Willow like that?")
told("> x\nA younger cat, and a youth.", "A younger cat, and a youth.")
# What a kin says along with its move is its own words, "you" and all.
told("Come here, you.\n> pet Bay\nBay purrs at you.",
     "Come here, you.\nBay purrs at Willow.")
# The park's own news is to everybody.
told("While you were away, Bay had kittens.",
     "While you were away, Bay had kittens.", who="the sanctuary")
# Somebody who never gave a name is called "you", which helps nobody.
told("> go pond\nYou step into the pond.", "Somebody steps into the pond.",
     who="you")

# Both windows use it.
for name in ("tff_console.pyw", "tff_term.py"):
    ok = "tff_feed.as_news(" in (ROOT / name).read_text(encoding="utf-8")
    print("  %s %s tells it that way" % ("ok  " if ok else "FAIL", name))
    ok or _failures.append(name)

print()
print("%d FAILED" % len(_failures) if _failures else "ALL PASS")
sys.exit(1 if _failures else 0)
