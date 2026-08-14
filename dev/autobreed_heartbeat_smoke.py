"""autobreed_heartbeat_smoke - the per-room switch works while you're PLAYING.

`autobreed_room_smoke` pins that a room may carry its own auto-breeding answer.
It tests the engine helpers and the parser, and it passed the whole time the
feature was broken -- because the thing that was broken is neither of those.

There are two places that auto-breed. The offline catch-up
(`E.catch_up_auto_breeding`) asks `any_auto_breeding` first and then each room
for its own answer, which is correct. The server heartbeat -- the one running
while somebody is actually in the park -- looked only at the PARK-wide flag and
then bred every room without asking. So:

  * park OFF, one room ON  -> that room never bred while you were there;
  * park ON, one room OFF  -> that room bred anyway.

The per-room switch worked while you were away and was ignored while you were
looking at it, which is close to the hardest version of this to notice: set it,
watch nothing happen, come back tomorrow and find it had happened after all.

And a third thing, the one that had no test at all: auto-breeding was the only
pass on the beat whose RESULTS were still thrown away. Pairs, life stages,
friendships, meters and the den all feed lines; this one bred in silence, so a
litter simply appeared. The words existed and were registered
(`auto_breed_conceived_one` / `_many`) and had never had a caller.

The gate is checked by SPYING on the breed call rather than by breeding for
real: what went wrong is which rooms get asked, and a fixture elaborate enough
to conceive would test the engine's breeding rules instead -- which
`breeding_scale_smoke` and friends already do.

Run from the project root:   python dev/autobreed_heartbeat_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_server as S  # noqa: E402

_failures = []


def check(cond, label, detail=""):
    if cond:
        print("  ok    %s" % label)
    else:
        print("  FAIL  %s %s" % (label, detail))
        _failures.append(label)


def _room(rid, name, auto=None):
    r = {"id": rid, "name": name, "creatures": [], "slots": 10,
         "meters": {"food": 1.0, "water": 1.0}, "type": "indoor"}
    if auto is not None:
        r["auto_breeding"] = auto
    return r


def _bred_rooms(park_on, room_settings):
    """Run one heartbeat and report which room ids were offered for breeding.

    room_settings: {room_id: True/False/None} -- None means "follow the park".
    """
    rooms = [_room(rid, "room %s" % rid, auto)
             for rid, auto in room_settings.items()]
    now = E.time.time()
    state = {"rooms": rooms, "village": [], "den": [], "expecting": [],
             "last_tick": now - 7200, "auto_breeding": park_on}
    asked = []
    real = E.attempt_breed
    E.attempt_breed = lambda st, room_id, **kw: (asked.append(room_id), ("no_pairs", None))[1]
    try:
        S.tick_world(state, now, 1.0)
    finally:
        E.attempt_breed = real
    return set(asked)


print("the per-room auto-breeding switch, while the park is running")

# ---- positive control ------------------------------------------------
# Prove the spy sees a breed offer at all before any "it wasn't offered"
# result below is believed. Park on, room following the park.
control = _bred_rooms(True, {"a": None})
check(control == {"a"},
      "positive control: the spy sees a breed offer when one happens",
      "(saw %r)" % (control,))

# ---- park OFF, one room switched ON ----------------------------------
# The reported case. `any_auto_breeding`'s own note is written for exactly
# this: "a park switched off can still have one room that was switched on."
out = _bred_rooms(False, {"a": True, "b": None})
# Both halves in ONE condition, deliberately: "b didn't breed" is equally true
# of a beat that fell over, so it has to travel with something positive from
# the same run (rule 4).
check("a" in out and "b" not in out,
      "a room switched ON breeds even with the park off, while a room "
      "following the OFF park stays put", "(bred %r)" % (out,))

# ---- park ON, one room switched OFF ----------------------------------
# The other direction, and the one that costs materials: a room deliberately
# held back filled up anyway, and the slots had to be dug by hand.
out = _bred_rooms(True, {"a": False, "b": None})
check("b" in out and "a" not in out,
      "a room switched OFF is left alone while the rest of the park breeds",
      "(bred %r)" % (out,))

# ---- everything off --------------------------------------------------
out = _bred_rooms(False, {"a": None, "b": None})
check(out == set(), "a park with nothing switched on breeds nothing",
      "(bred %r)" % (out,))

# ---- the news gets said ----------------------------------------------
# The pass used to compute this and drop it. One line however many pairs
# caught -- these arrive unasked and are read aloud.
now = E.time.time()
room = _room("a", "living room")
rec_one = {"id": "e1", "from_pair": "p1", "room_id": "a", "species": "cat",
           "babies": [{"id": "b1"}, {"id": "b2"}], "due_at": now + 600}
lines = S._autobreed_feed_lines({}, [(room, rec_one)], now)
check(len(lines) == 1, "one expecting pair produces a line",
      "(got %r)" % (lines,))
check(bool(lines) and "living room" in lines[0],
      "...naming the room it happened in", "(got %r)" % (lines,))

many = [(room, rec_one), (_room("b", "the loft"), dict(rec_one, id="e2"))]
lines = S._autobreed_feed_lines({}, many, now)
check(len(lines) == 1, "two pairs still produce ONE line, not two",
      "(got %r)" % (lines,))

check(S._autobreed_feed_lines({}, [], now) == [],
      "nothing conceived says nothing at all")

print()
if _failures:
    print("%d FAILURE(S): %s" % (len(_failures), ", ".join(_failures)))
    sys.exit(1)
print("OK - the per-room switch is honoured while the park runs, and "
      "auto-breeding says what it did.")
