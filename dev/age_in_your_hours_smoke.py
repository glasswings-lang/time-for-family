"""A creature's age is printed in the hours the PLAYER lives in.

The bug this pins, from the keeper's park: cats adopted yesterday, waited a real
day, and the park said "6 hours old". Nothing was broken -- `age_seconds` runs
on the creature's own clock, which `lifecycle_pace` (shipped at 4) divides down,
so a real day banks six hours of it. That scaled number is the right one to
compare against the species life-stage thresholds, which are written in the same
units. It was also the number being PRINTED, next to a pile of durations that
are all plain wall-clock ("about 3 hours to give them a room", "ready again in
about 2 hours"). One sentence, the word 'hours' meaning two different lengths of
hour, and nothing to say which was which.

So this checks the two places a creature's age reaches the player -- the room
listing and the `look at <one>` detail -- and, just as importantly, checks that
the countdowns beside them did NOT get scaled with it. Scaling everything is the
easy over-correction and it would be just as wrong in the other direction.

Every age check is one assertion carrying both halves -- the real figure must
be present AND the scaled one absent (see rule 4 in CLAUDE.md: an absence check
that travels alone can't tell 'correct' from 'nothing happened'; an empty
reply, or a park that fell over, would satisfy `"6 hours" not in r` perfectly).

Run from project root:   python dev/age_in_your_hours_smoke.py
Exit 0 = clean.
"""

import pathlib
import re
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    sys.path.insert(0, str(ROOT))
    # Never touch the real player's user_data -- see dev/_sandbox.py.
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import atexit
    import shutil
    import tff_play
    import tff_play_core
    import tff_engine

    _tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_age_hours_smoke_"))
    atexit.register(shutil.rmtree, _tmp, ignore_errors=True)
    _ud = _tmp / "user_data"
    _td, _ty = _ud / "text", _ud / "types"
    shutil.copytree(ROOT / "assets" / "types", _ty)
    shutil.copytree(ROOT / "assets" / "text", _td)
    tff_engine.USER_DATA_DIR = _ud
    tff_engine.TEXT_DIR = _td
    tff_engine.TYPES_DIR = _ty
    tff_engine.SPECIES_DIR = _ty / "species"
    tff_engine.ROOM_TYPES_DIR = _ty / "room_types"
    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_engine.load_announcements(_td)
    tff_play_core._content_loaded = True

    save = _tmp / "age_smoke_state.json"
    save_s = str(save)
    aliases = _tmp / "age_smoke_aliases.json"
    tff_play_core._ALIASES_PATH_OVERRIDE = aliases

    def do(cmd):
        return tff_play.command(save_s, cmd)

    # --- a park with one room and two cats in it -------------------------
    do("look")
    tff_engine.STATE_FILE = save
    st = tff_engine.load_state()
    inv = st.setdefault(
        "inventory",
        {"common": {}, "uncommon": {}, "objects": {}, "treasures": {}})
    for nm in tff_engine.ITEMS_COMMON:
        inv["common"][nm] = 999
    for nm in tff_engine.ITEMS_UNCOMMON:
        inv["uncommon"][nm] = 999
    tff_engine.save_state(st)
    do("build an indoor room called Cozy Room")
    r = do("adopt cat")
    check("cozy room" in r.lower(), "two cats live in Cozy Room", r[:90])

    def set_park(pace, age_seconds, mature_in=None):
        """Pin the pace, the cats' banked age, and (optionally) how long until
        they grow up -- then stop the clock, so the numbers the park prints are
        exactly the ones this test chose. Returns the cats' names."""
        tff_engine.SETTINGS["lifecycle_pace"] = pace
        st = tff_engine.load_state()
        st.setdefault("settings", {})["lifecycle_pace"] = pace
        now = time.time()
        names = []
        for room in st["rooms"]:
            for cat in room["creatures"]:
                cat["age_seconds"] = age_seconds
                cat["mature_at"] = (now - 1 if mature_in is None
                                    else now + mature_in)
                names.append(cat["name"])
        st["last_tick"] = now
        tff_engine.save_state(st)
        return names

    # --- the room listing ------------------------------------------------
    # 6 hours on the creature's clock at pace 4 == a real day of waiting.
    names = set_park(4.0, 21600)
    r = do("look in Cozy Room")
    check("1 day" in r and "6 hours" not in r,
          "room listing: a day-old cat reads '1 day', not the scaled '6 hours'",
          r[:160])

    # --- the `look at <one>` detail --------------------------------------
    r = do("look at %s" % names[0])
    check("1 day" in r and "6 hours" not in r,
          "detail view: the same, precisely ('Age: 1 day')", r[:200])

    # --- pace 1: nothing is scaled twice ---------------------------------
    # The two clocks are the same clock here, so the printed age must be the
    # banked one exactly. Catches a fix that multiplies where it shouldn't.
    set_park(1.0, 21600)
    r = do("look in Cozy Room")
    check("6 hours" in r and "1 day" not in r,
          "pace 1: age prints as banked (6 hours), not inflated to a day",
          r[:160])

    # --- the countdowns beside it stay wall-clock ------------------------
    # `can breed in X` counts down to a real timestamp (mature_at), so it was
    # ALREADY in the player's hours and must not be scaled along with the age.
    # Read the tail on its own: the age sits in the same line and an
    # over-correction that scaled BOTH would still leave the right words
    # somewhere in the reply. Under an hour to go, so scaling by 4 is the
    # difference between 'minutes' and 'hours' -- unmissable either way.
    set_park(4.0, 21600, mature_in=3540)
    r = do("look in Cozy Room")
    tail = re.search(r"can breed in ([^,\n]+)", r)
    check(tail is not None,
          "a not-yet-grown cat still carries its countdown", r[:200])
    if tail:
        check("minute" in tail.group(1) and "hour" not in tail.group(1),
              "under an hour to grow up still counts in minutes -- the wait "
              "was not scaled along with the age", tail.group(1))

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All age-in-your-hours checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
