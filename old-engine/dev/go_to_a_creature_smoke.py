"""'go to <creature>' walks you to where they are.

Run: python dev/go_to_a_creature_smoke.py

    > go to Thatcher
      There's no room called 'Thatcher'. Did you mean the data center?
    > where is Thatcher
      Lives in: the owl roost.

The park knew. Asked to walk there it fell through to a fuzzy guess at a ROOM
name, landed on something unrelated, and offered it as an answerable
suggestion -- so saying yes marched you to the wrong end of the park. A wrong
answer you can say yes to is worse than a refusal.

Going to somebody is not a strange thing to want. It is most of why you would
walk anywhere in this park.

The precedence this must not disturb, in order:
  * a REAL room name still wins -- a room somebody named is a place, and that
    rule predates this;
  * then an exact creature;
  * only then the fuzzy room guess, which is where this used to land.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
_sandbox.install()

import tff_play as P

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


SAVE = _sandbox.save_path("goto.json")


def say(line):
    return " ".join(P.command(SAVE, line, who="tester").split())


# A park with somebody in it. Digging finds random things, so one batch is
# not reliably enough for a room -- keep digging until the build takes, rather
# than letting the whole smoke turn on a dice roll.
for _ in range(12):
    say("dig 60")
    if "Can't build" not in say("build indoor"):
        break
say("adopt cat")
state = json.loads(pathlib.Path(SAVE).read_text(encoding="utf-8"))
room = state["rooms"][0]
room_name = room["name"]
who = room["creatures"][0]["name"]
check(bool(who) and bool(room_name), "the park has a room with somebody in it")

# ── the thing itself ──────────────────────────────────────────────────────
say("leave")
went = say("go to %s" % who)
check(room_name in went, "going to a creature lands you in their room")
# Not just "the name appears" -- it appears in the refusal too ("There's no
# room called 'Mittens'"), so that check passed on the broken code. It has to
# be the name in a reply that ISN'T a refusal.
check(who in went and "no room called" not in went.lower(),
      "...and says whose room you came for")
check(room_name in went and "no room called" not in went.lower(),
      "...instead of refusing")                       # paired with both above
check("You're in %s" % room_name in say("where"),
      "...and you are really standing there afterwards")

# ── a real room name still wins ───────────────────────────────────────────
say("leave")
by_room = say("go to %s" % room_name)
check(room_name in by_room and "no room called" not in by_room.lower(),
      "a real room name still walks you there")

# ── an unrelated word still refuses, and does not invent a creature ───────
say("leave")
miss = say("go to zzzznowhere")
check("zzzznowhere" in miss, "an unknown place is still named back")
check("no room called" in miss.lower() or "did you mean" in miss.lower(),
      "...and still refuses or asks, rather than walking you somewhere")

# ── the village counts as somewhere they can be ──────────────────────────
say("leave")
vill = state.get("village") or []
if vill:
    vname = vill[0]["name"]
    gone = say("go to %s" % vname)
    check(vname in gone and "no room called" not in gone.lower(),
          "going to somebody in the village works too")
else:
    print("        (no villagers in this park -- village path not exercised)")

print()
if _failures:
    print("FAILED (%d):" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("All go-to-a-creature checks passed.")
