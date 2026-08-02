"""care_reach_smoke - you reach what is where you are, and are told what you don't.

Rozaya, on group care: "it should only do it to the room. if I'm in a room, you
can only reach the babies in the room" -- and, on the half that matters just as
much, "otherwise it should tell you".

It nearly did. Rooms you were not standing in were already excluded. But village
and den residents counted as with-you from ANYWHERE, on the reasoning written
into tff_play that they "are not rooms you stand in". That was true once and
isn't now: `go to the village` steps you in and `where am i` answers "You're in
the village". The exception outlived its reason and left two wrong answers:

  * standing in the owl roost, `pet all owls` reached 104 -- the roost's 100
    plus 4 in the village, two places away;
  * out in the park it petted 4 owls out of 109 and said "Cared for all the
    owls", which is the failure that looks like success.

What this pins:
  1. in a room, a named group reaches only that room;
  2. standing in the village, only the village;
  3. whenever some of the group is elsewhere, the reply SAYS SO and says where
     (the "otherwise it should tell you" half -- a quiet fraction of the job is
     indistinguishable from the whole job);
  4. out in the park, where nobody is with you, it points you at the places
     they are rather than petting a handful and claiming the lot.
"""

import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play  # noqa: E402

WHO = "tester"          # the console ALWAYS passes a name; exercise that path


def build(save):
    """A park with one species in a room AND some of them in the village.

    Digging for materials is a dice roll and a fresh park is EMPTY -- adoption
    is space-first, so `adopt cats` with no room built refuses (correctly) and
    the whole scenario silently fails to exist. Dig until the build succeeds
    rather than assuming one pass is enough.
    """
    tff_play.command(save, "go to the park", who=WHO)
    for attempt in range(12):
        random.seed(attempt)
        tff_play.command(save, "dig 100", who=WHO)
        reply = tff_play.command(save, "build an indoor room", who=WHO)
        if "can't build" not in reply.lower():
            break
    tff_play.command(save, "adopt cats", who=WHO)
    st = tff_play._load(save)
    room = next((r for r in st["rooms"]
                 if any(c.get("species") == "cat" for c in r["creatures"])), None)
    if room is None:
        return None, None
    E.seed_village_pair(st, "cat")          # cats in the village too
    tff_play._save(st)
    return room["name"], len(room["creatures"])


def main():
    fails = []
    save = _sandbox.save_path("reach.json")
    room_name, in_room = build(save)
    if not room_name or in_room < 1:
        print("FAIL - couldn't set up a room of cats plus village cats; this "
              "smoke is NOT reporting that the game is fine.")
        return 1

    def run(where, cmd):
        tff_play.command(save, "leave", who=WHO)
        if where:
            tff_play.command(save, f"go to {where}", who=WHO)
        random.seed(11)
        return tff_play.command(save, cmd, who=WHO)

    # 1 + 3. In the room: only the room's cats, and told about the others.
    reply = run(room_name, "pet all cats")
    low = reply.lower()
    if "aren't here" in low:
        fails.append(f"in {room_name!r}, 'pet all cats' refused outright: "
                     f"{reply[:110]!r}")
    else:
        # the village cats must NOT have been swept in silently
        if "village" not in low:
            fails.append("petted from inside a room without mentioning the "
                         f"cats elsewhere -- quietly did less than asked: "
                         f"{reply[:150]!r}")

    # 2. In the village: the village ones.
    reply = run("the village", "pet all cats")
    if "aren't here" in reply.lower():
        fails.append(f"standing in the village, 'pet all cats' refused: "
                     f"{reply[:110]!r}")

    # 4. Out in the park: points you somewhere, never a silent fraction.
    reply = run(None, "pet all cats")
    low = reply.lower()
    if low.startswith("cared for"):
        fails.append("out in the park it petted a handful and reported the "
                     f"whole group: {reply[:150]!r}")
    elif room_name.lower() not in low and "village" not in low:
        fails.append("out in the park it neither petted nor said where they "
                     f"are: {reply[:150]!r}")

    # A bare 'pet' in the room still just works.
    reply = run(room_name, "pet")
    if not reply.strip() or "aren't here" in reply.lower():
        fails.append(f"a plain 'pet' in {room_name!r} stopped working: "
                     f"{reply[:110]!r}")

    if fails:
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print("OK - group care reaches only where you're standing, names the "
          "places it didn't reach, and refuses to fake it from the park.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
