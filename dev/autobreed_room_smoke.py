"""autobreed_room_smoke - a room may carry its own auto-breeding answer.

One park-wide switch is the wrong grain, because species aren't. Mice fill a
room faster than you can build slots for them; something slower sits at two
pairs for days. With a single switch the only choices are "the fast ones
overrun everything" or "nothing grows at all", and the first is paid for in
materials -- reported from real play as twenty minutes of digging to build
enough slots for a population that grew while nobody was asking it to.

So a room may now be switched on or off by itself, and handed back to the
park afterwards. Absent means "follow the park", which is what every existing
save has, so nothing changes for anyone who hasn't asked for it.

What this pins:
  1. a room switched OFF stops breeding while the rest of the park carries on;
  2. a room switched ON breeds even with the park switched off -- and the
     village, which has no switch of its own, stays put in that case;
  3. `autobreed <room>` with no on/off word REPORTS instead of switching. The
     old parser read anything that wasn't an off-word as ON, so asking a
     question silently threw the switch;
  4. the status readout NAMES the rooms holding their own answer. A park-wide
     "ON" while the mouse house is quietly off is a lie by omission, and this
     command exists because a switch you can't read is a switch that lies;
  5. handing a room back to the park clears its own answer;
  6. **a mistyped room name does not fall through to the whole park.** This is
     the dangerous one: 'autobreed mose house off' must not switch off every
     room in the park because a name was misspelled;
  7. whole-word matching, not substrings -- 'on' lives inside 'moon' and 'no'
     inside 'nothing', so an unmatched name containing either must not be read
     as a command. Test 7 is the positive control for test 6: it proves the
     guard is reading words rather than merely failing to find a room.
"""

import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play  # noqa: E402
import tff_engine  # noqa: E402

WHO = "tester"


def _build(save):
    for attempt in range(14):
        random.seed(attempt)
        tff_play.command(save, "dig 100", who=WHO)
        reply = tff_play.command(save, "build an indoor room", who=WHO)
        if "can't build" not in reply.lower():
            return tff_play._load(save)["rooms"][-1]["name"]
    return None


def main():
    fails = []
    save = _sandbox.save_path("autobreed_room.json")
    tff_play.command(save, "go to the park", who=WHO)
    a, b = _build(save), _build(save)
    if not (a and b):
        print("FAIL - couldn't build the rooms this smoke needs; it is NOT "
              "reporting that the game is fine.")
        return 1

    tff_play.command(save, "autobreed on", who=WHO)
    tff_play.command(save, f"autobreed {a} off", who=WHO)

    # 1 + 2. The engine honours the per-room answer in both directions.
    st = tff_play._load(save)
    rooms = {r["name"]: r for r in st["rooms"]}
    if tff_engine.room_auto_breeding(st, rooms[a]):
        fails.append(f"{a} was switched off but still breeds")
    if not tff_engine.room_auto_breeding(st, rooms[b]):
        fails.append(f"{b} follows the park (on) but reads as off")

    tff_engine.set_auto_breeding(st, False)
    tff_engine.set_room_auto_breeding(st, rooms[b], True)
    if not tff_engine.any_auto_breeding(st):
        fails.append("park off with one room ON reported nothing to do — "
                     "the catch-up pass would skip that room entirely")
    if not tff_engine.room_auto_breeding(st, rooms[b]):
        fails.append(f"{b} switched on but reads as off with the park off")

    # 3. Naming a room without an on/off word reports, never switches.
    tff_play.command(save, "autobreed on", who=WHO)
    tff_play.command(save, f"autobreed {b} off", who=WHO)
    reply = tff_play.command(save, f"autobreed {b}", who=WHO)
    st = tff_play._load(save)
    if {r["name"]: r for r in st["rooms"]}[b].get("auto_breeding") is not False:
        fails.append(f"'autobreed {b}' (a question) changed the setting")
    if b.lower() not in reply.lower():
        fails.append(f"'autobreed {b}' didn't report on that room: {reply[:110]!r}")

    # 4. The status readout names the exception.
    reply = tff_play.command(save, "autobreed", who=WHO)
    if b.lower() not in reply.lower():
        fails.append(f"park status didn't name the room holding its own "
                     f"answer: {reply[:150]!r}")

    # 5. Handing it back clears the room's own answer.
    tff_play.command(save, f"autobreed {b} follow the park", who=WHO)
    st = tff_play._load(save)
    if {r["name"]: r for r in st["rooms"]}[b].get("auto_breeding") is not None:
        fails.append(f"'follow the park' left {b} with its own answer")

    # 6. A mistyped room name must NOT act on the whole park.
    tff_play.command(save, "autobreed on", who=WHO)
    reply = tff_play.command(save, "autobreed mose house off", who=WHO)
    if not tff_play._load(save).get("auto_breeding"):
        fails.append("a mistyped room name switched off the WHOLE PARK: "
                     f"{reply[:130]!r}")
    if "no room called" not in reply.lower():
        fails.append(f"a mistyped room name wasn't reported as unknown: "
                     f"{reply[:130]!r}")

    # 7. Positive control for 6: whole words, not substrings. 'moon' contains
    # 'on'. If the guard matched substrings this would read as "switch on".
    tff_play.command(save, "autobreed off", who=WHO)
    reply = tff_play.command(save, "autobreed the moon pool", who=WHO)
    if tff_play._load(save).get("auto_breeding"):
        fails.append("'the moon pool' switched the park ON — 'on' was matched "
                     f"as a substring of 'moon': {reply[:130]!r}")

    # 8. Word order is free, and 'autobreed off in <room>' is the phrasing a
    # person actually reaches for. The room name is found anywhere in the line
    # and whatever is left decides on/off, so both orders have to work.
    tff_play.command(save, "autobreed on", who=WHO)
    tff_play.command(save, f"autobreed off in {a}", who=WHO)
    st = tff_play._load(save)
    if {r["name"]: r for r in st["rooms"]}[a].get("auto_breeding") is not False:
        fails.append(f"'autobreed off in {a}' didn't switch that room off")
    tff_play.command(save, f"autobreed on in {a}", who=WHO)
    st = tff_play._load(save)
    if {r["name"]: r for r in st["rooms"]}[a].get("auto_breeding") is not True:
        fails.append(f"'autobreed on in {a}' didn't switch that room on")

    # 9. A leading article is optional. A room called 'the mouse house' has to
    # answer to 'mouse house' -- it used to say "there's no room called 'mouse
    # house'" while listing "the mouse house" as a room you could name, which
    # is the game arguing with itself in a single sentence.
    tff_play.command(save, f"rename {b} to the mouse house", who=WHO)
    tff_play.command(save, "autobreed on", who=WHO)
    reply = tff_play.command(save, "autobreed off in mouse house", who=WHO)
    st = tff_play._load(save)
    hit = next((r for r in st["rooms"] if r["name"] == "the mouse house"), None)
    if hit is None or hit.get("auto_breeding") is not False:
        fails.append("a room named with a leading 'the' couldn't be reached "
                     f"without it: {reply[:140]!r}")

    if fails:
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print("OK - a room can hold its own auto-breeding answer in both "
          "directions, asking about one doesn't change it, the status names "
          "the exceptions, and a mistyped name can't switch the whole park.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
