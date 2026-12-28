"""The park's own life reaches the shared feed, so it is heard without asking.

The console polls that feed every second and paints, chimes and speaks whatever
is new -- which is why other players' moves and new arrivals just turn up. Pairs
forming and creatures crossing a life stage were computed on every beat and
thrown away, so the park lived in silence while you were sitting in it.

Run:  python dev/world_voice_smoke.py
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_server as S      # noqa: E402
import tff_play as P        # noqa: E402
import tff_engine as E      # noqa: E402

_fails = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _fails.append(label)


A = {"name": "Pip"}
B = {"name": "Bramble"}

print("A pair forming is said out loud:")
lines = S._life_feed_lines([(A, B, "Cozy Room")], None)
check(len(lines) == 1 and "Pip" in lines[0] and "Bramble" in lines[0],
      "one new pair becomes one feed line naming both")
check("Cozy Room" in lines[0], "...and says where")

print("\nMany at once stay ONE line:")
many = [({"name": "N%d" % i}, {"name": "M%d" % i}, "R") for i in range(9)]
lines = S._life_feed_lines(many, None)
check(len(lines) == 1,
      "nine pairs is one line, not nine -- a line each floods a screen reader")
check("more" in lines[0], "...and the names are capped with a tally")
check(" and " in lines[0] and ", and D and" not in lines[0],
      "...without a doubled 'and' where the cap meets the join")

print("\nLife stages:")
lines = S._life_feed_lines([], [("Vega", ["adult", "elder"], "")])
check(len(lines) == 1 and "Vega" in lines[0] and "elder" in lines[0],
      "one new elder is named")
lines = S._life_feed_lines(
    [], [("A", ["egg", "wing"], ""), ("B", ["egg", "wing"], ""),
         ("E", ["adult", "elder"], "")], None, [("C", "c"), ("D", "c")])
check(len(lines) == 3,
      "each way through, and settling, are separate lines, one each")

print("\nNothing to say means nothing said:")
check(S._life_feed_lines([], None) == [], "a quiet beat produces no lines")
check(S._life_feed_lines([], [], [], []) == [], "...and neither do empty groups")
check(S._life_feed_lines(None, "garbage") == [],
      "bad input is silent, never a crash -- a beat must not stop the clock")

print("\nFriendships — the quieter thing, and the commoner one:")
lines = S._life_feed_lines([], None, [("Pip", "Bramble", "Cozy Room")])
check(len(lines) == 1 and "Pip" in lines[0] and "friends" in lines[0],
      "two creatures becoming friends is said")
lines = S._life_feed_lines([], None, [("A%d" % i, "B%d" % i, "R")
                                      for i in range(6)])
check(len(lines) == 1 and "more" in lines[0],
      "six friendships is one capped line -- these happen far more than pairs")

print("\nMeters running low — nothing watched for this at all:")
room = {"name": "Cozy Room", "type": "indoor",
        "meters": {"food": 0.8, "water": 0.9}}
state = {"rooms": [room]}
check(S._meter_feed_lines(state) == [], "a well-kept room says nothing")

room["meters"]["food"] = 0.3
first = S._meter_feed_lines(state)
check(len(first) == 1 and "Cozy Room" in first[0],
      "a meter slipping low is said once, naming the room")

# The check that matters. The beat runs every five seconds; without a one-shot
# this becomes a nag forever, which is worse than the silence it replaced.
check(S._meter_feed_lines(state) == [] and S._meter_feed_lines(state) == [],
      "...and NOT again on the next beat, or the next")

room["meters"]["food"] = 0.9
check(S._meter_feed_lines(state) == [], "refilling it is not itself news")
room["meters"]["food"] = 0.1
check(len(S._meter_feed_lines(state)) == 1,
      "...but it re-arms, so the NEXT time it dips you hear about it")

check(isinstance(room.get("meters_low_noticed"), dict),
      "the one-shot is remembered on the room, so a restart doesn't re-nag")

two = S._meter_feed_lines(
    {"rooms": [{"name": "Yard", "type": "outdoor",
                "meters": {"food": 0.1, "water": 0.1}}]})
check(len(two) == 1, "two low meters is ONE line, not two")

# The threshold is the band the game already calls low, never a number of its
# own -- otherwise the park announces "getting low" about a meter it describes
# as fine, and the two drift apart with nothing to catch it.
check(P._meter_word(0.3) == "getting low" and P._meter_word(0.8) == "fine",
      "positive control: the band this leans on is the one it claims to use")

check(S._meter_feed_lines({"rooms": [{"meters": {"food": "banana"}}]}) == [],
      "a meter that isn't a number is skipped, not a crash")

print("\nAmbient arrives on its own, once per interval:")
E.SETTINGS["ambient_interval_seconds"] = 1200
P._AMBIENT_LAST_WINDOW.clear()
first = P._ambient_moment("/tmp/park.json")
check(bool(first), "the heartbeat can claim an ambient moment")
check(bool(first) and P._ambient_moment("/tmp/park.json") == "",
      "...and the SAME park won't produce a second one in the same window")
check(bool(P._ambient_moment("/tmp/other.json")),
      "...while a different park is unaffected")

# The `look` path and the heartbeat share one marker on purpose: both run in
# the server process, and the same observation twice is worse than either way
# of delivering it.
P._AMBIENT_LAST_WINDOW.clear()
claimed = P._ambient_moment("/tmp/shared.json")
E.STATE_FILE = pathlib.Path("/tmp/shared.json")
check(bool(claimed) and P._ambient_moment() == "",
      "a look can't repeat what the heartbeat just said about the same park")

# Positive control: if the interval were ignored, every call would speak and
# the two checks above would pass for the wrong reason.
P._AMBIENT_LAST_WINDOW.clear()
n = sum(1 for _ in range(5) if P._ambient_moment("/tmp/control.json"))
check(n == 1, "positive control: 5 calls in one window produce exactly 1")

print("\n" + "=" * 48)
if _fails:
    print("FAILED: %d check(s): %s" % (len(_fails), _fails))
    sys.exit(1)
print("ALL PASS -- the park speaks for itself.")
