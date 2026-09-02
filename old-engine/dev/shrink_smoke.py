"""shrink_smoke - a room can get smaller again.

    "You can't do anything but expand a room though."

They were right: the only thing the engine could do to a room's size was add to
it. That was a small gap while size meant nothing but capacity, and stopped
being small the moment how often a room needs tending started depending on how
FULL it is -- a tank expanded to a thousand spaces for fifty-five fish looks
after itself for a fortnight, and there was no way back.

WHAT THIS FILE GUARDS:

  1. It shrinks, by an amount or to a size, through the real command.
  2. It NEVER goes below what's living there. Taking the floor out from under
     somebody isn't a thing this game does -- it stops at exactly enough for
     everyone and says so, rather than refusing outright.
  3. It refuses kindly, never silently: a bigger number, a bare 'shrink', a
     room that isn't there. Each gets a sentence that says what to do next.
  4. The words are the player's -- every line registered and documented, so it
     reaches announcements.txt like everything else.
  5. It actually moves the care load, which is the entire reason it exists.

Run from the project root:   python dev/shrink_smoke.py
Sandboxed. Exit 0 = clean.
"""

import json
import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as P  # noqa: E402
import tff_announcements as A  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def park(fish=6, slots=200):
    now = time.time()
    creatures = [{"id": "f%d" % i, "name": "Fish %d" % i, "species": "fish",
                  "sex": "F" if i % 2 else "M", "pair_id": None,
                  "age_seconds": 10.0, "affection": 0.5, "mature_at": now - 100}
                 for i in range(fish)]
    room = {"id": "r1", "name": "the fish tank", "type": "aquatic",
            "creatures": creatures, "slot_count": slots,
            "meters": {"food": 1.0}}
    st = E.new_state()
    st["rooms"] = [room]
    return st


def write(st):
    save = pathlib.Path(tempfile.mkdtemp()) / "p.json"
    save.write_text(json.dumps(st), encoding="utf-8")
    return str(save)


def slots_of(save):
    return json.loads(pathlib.Path(save).read_text(encoding="utf-8"))["rooms"][0]["slot_count"]


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)

    # ---- 1. it shrinks, both ways ---------------------------------------
    save = write(park(fish=6, slots=200))
    P.command(save, "shrink the fish tank to 100", who="T")
    check(slots_of(save) == 100, "'shrink <room> to 100' sets the size",
          slots_of(save))
    P.command(save, "shrink the fish tank by 40", who="T")
    check(slots_of(save) == 60, "'shrink <room> by 40' takes that many off",
          slots_of(save))
    # A word a player might reach for instead.
    P.command(save, "downsize the fish tank to 30", who="T")
    check(slots_of(save) == 30, "'downsize' works too (same verb group)",
          slots_of(save))

    # ---- 2. never below the animals living there -------------------------
    r = P.command(save, "shrink the fish tank to 1", who="T")
    check(slots_of(save) == 6,
          "shrinking past the residents stops at exactly enough for them",
          slots_of(save))
    check("6" in r, "...and the reply says what it settled on", r[:80])

    # And when it's already exactly snug, it says so rather than doing nothing
    # in silence.
    r = P.command(save, "shrink the fish tank to 1", who="T")
    check(slots_of(save) == 6, "a second try doesn't squeeze it further",
          slots_of(save))
    check(len(r.strip()) > 0, "and still answers", r[:60])

    # ---- 3. it refuses kindly --------------------------------------------
    save2 = write(park(fish=2, slots=50))
    r = P.command(save2, "shrink the fish tank to 900", who="T")
    check(slots_of(save2) == 50, "a BIGGER number doesn't secretly expand it",
          slots_of(save2))
    check("smaller" in r.lower(), "and says to try a smaller one", r[:80])

    r = P.command(save2, "shrink", who="T")
    check("which room" in r.lower(), "a bare 'shrink' asks which room", r[:80])
    r = P.command(save2, "shrink the nowhere room to 3", who="T")
    check("no room" in r.lower() or "nowhere" in r.lower(),
          "a room that isn't there gets a plain miss", r[:80])

    # ---- 4. every line is the player's ----------------------------------
    for key in ("shrink_which_room", "shrink_not_smaller", "shrink_occupied",
                "shrink_done", "shrink_done_snug", "shrink_refund"):
        check(key in A.DEFAULT_ANNOUNCEMENTS and key in A._ANNOUNCEMENT_DOCS,
              "'%s' is shipped and documented" % key)

    # ---- 4b. shrinking a room you actually bought space for gives it back -
    # A room built plainly (as `park()` does above) has no purchase on
    # record, so shrinking it refunds nothing -- there is nothing to give
    # back. A room grown through the real `expand` command should get the
    # materials back when that growth is undone. This was a real bug, not a
    # hypothetical: shrink used to take space for free and give nothing
    # back, which quietly cost a player materials they'd earned.
    save4 = write(park(fish=2, slots=2))
    st4 = json.loads(pathlib.Path(save4).read_text(encoding="utf-8"))
    st4["inventory"] = {"common": {"twig": 50}, "uncommon": {},
                         "objects": {}, "treasures": {}}
    pathlib.Path(save4).write_text(json.dumps(st4), encoding="utf-8")
    P.command(save4, "expand the fish tank by 3", who="T")
    check(slots_of(save4) == 5, "expand grew the room to bootstrap the test",
          slots_of(save4))
    before_twigs = json.loads(
        pathlib.Path(save4).read_text(encoding="utf-8")
    )["inventory"]["common"].get("twig", 0)
    r = P.command(save4, "shrink the fish tank by 3", who="T")
    check(slots_of(save4) == 2, "shrink took the bought slots back off",
          slots_of(save4))
    after_twigs = json.loads(
        pathlib.Path(save4).read_text(encoding="utf-8")
    )["inventory"]["common"].get("twig", 0)
    check(after_twigs > before_twigs,
          "...and the twigs spent on them came back",
          "before=%d after=%d" % (before_twigs, after_twigs))
    check("get back" in r.lower(), "...and the reply says so", r[:120])

    # ---- 5. and it actually changes how much care the room wants ---------
    st = park(fish=6, slots=200)
    room = st["rooms"][0]
    counts = E.room_species_counts(room)
    before = E.room_meter_load(room, "food", counts)
    save3 = write(st)
    P.command(save3, "shrink the fish tank to 6", who="T")
    room2 = json.loads(pathlib.Path(save3).read_text(encoding="utf-8"))["rooms"][0]
    after = E.room_meter_load(room2, "food", E.room_species_counts(room2))
    check(after > before * 10,
          "a snug room needs looking after far more than a sparse one",
          "x%.2f -> x%.2f" % (before, after))

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("shrink_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
