"""breeding_scale_smoke - breeding a big room stays linear in the pairs.

    "breedin the AI stuff especially *lagged* like a bitch"

One `breed` in their data center -- 3,044 creatures, 828 pairs -- took **152
seconds**. Not a stall, not the disk, not the screen reader: the command itself,
with the park answering nobody for two and a half minutes.

The shape of it: `attempt_breed_all` called `attempt_breed` once per ready pair,
and each of those calls re-derived the WHOLE room before using the single pair
it had just been handed -- re-finding the room, re-deriving every eligible pair,
re-reading every name in the park, and finding each pair's member by scanning
the room's whole creature list. Roughly two billion comparisons to do 669
litters' worth of work.

WHAT THIS FILE GUARDS, and why it counts CALLS rather than seconds:

  1. The per-room work happens a fixed number of times, not once per pair. A
     stopwatch would pass or fail on how busy the machine is; a counter says
     exactly what went wrong. On the old code these read one-per-pair.
  2. Finding a pair's member doesn't scan the room. Same reason.
  3. No two babies conceived in ONE command get the same name. This was a real
     bug, not just slowness: newborns wait in `expecting` rather than in the
     room, so taken_names() couldn't see them, and every litter in a 669-litter
     command was named against a park that knew about none of the others.
  4. Breeding still WORKS -- every ready pair conceives exactly once. All the
     speed in the world is worthless if the litters stop arriving.

Run from the project root:   python dev/breeding_scale_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402

_failures = []

PAIRS = 40


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def build_room(pairs=PAIRS):
    """A room of `pairs` bonded, grown, off-cooldown couples."""
    now = time.time()
    creatures = []
    for i in range(pairs):
        pid = "p%d" % i
        for sex in ("M", "F"):
            creatures.append({
                "id": "c%d%s" % (i, sex), "name": "Cat %d%s" % (i, sex),
                "species": "cat", "sex": sex, "pair_id": pid,
                "age_seconds": 100.0, "affection": 1.0,
                "mature_at": now - 10000, "parent_pair_id": None,
            })
    room = {"id": "r1", "name": "Big Room", "type": "indoor",
            "creatures": creatures, "slot_count": pairs * 8,
            "meters": {"food": 1.0, "water": 1.0}}
    return {"rooms": [room], "village": [], "den": [], "expecting": [],
            "remembered": [], "last_breed_per_pair": {}, "next_pair_num": 1}


def main():
    E.load_types()
    E.load_text_assets()
    E.SETTINGS["breed_min_care"] = 0.0
    E.SETTINGS["breed_success_chance"] = 1.0

    state = build_room()

    # ---- 1 & 2. count the per-room work during ONE breed-everyone ----
    counts = {}

    def counted(name, fn):
        def wrapper(*a, **kw):
            counts[name] = counts.get(name, 0) + 1
            return fn(*a, **kw)
        return wrapper

    # Only wrap what exists, so this measures REAL behaviour against a build
    # that hasn't got the pair index yet, instead of dying on a missing name
    # and reporting nothing about the thing it's here to catch.
    originals = {n: getattr(E, n) for n in
                 ("taken_names", "eligible_pairs", "_members_by_pair",
                  "find_room") if hasattr(E, n)}
    for n, fn in originals.items():
        setattr(E, n, counted(n, fn))
    try:
        results, blocking, nesting = E.attempt_breed_all(state, "r1")
    finally:
        for n, fn in originals.items():
            setattr(E, n, fn)

    # A handful is fine -- a couple of these are legitimately called once for
    # the room and once more for its diagnosis. One PER PAIR is the bug.
    budget = 4
    for name in ("taken_names", "eligible_pairs", "_members_by_pair"):
        if name not in originals:
            continue
        n = counts.get(name, 0)
        check(n <= budget,
              "%s runs a fixed number of times, not once per pair" % name,
              "%d calls for %d pairs" % (n, PAIRS))
    check(counts.get("find_room", 0) <= budget,
          "the room is found once, not re-found for every pair",
          "%d calls for %d pairs" % (counts.get("find_room", 0), PAIRS))

    # ---- 4. it still breeds -------------------------------------------
    check(bool(results) and blocking is None,
          "nothing blocked the room", str(blocking))
    conceived = [r for r in results if r[0] == "conceived"]
    check(len(conceived) == PAIRS,
          "every ready pair conceived exactly once",
          "%d of %d" % (len(conceived), PAIRS))

    # ---- 3. and no two babies share a name ----------------------------
    names = []
    for rec in state.get("expecting", []):
        for baby in rec.get("babies", []) or []:
            names.append(str(baby.get("name", "")).strip().lower())
    check(len(names) > PAIRS, "the litters actually carry babies",
          "%d babies" % len(names))
    dupes = len(names) - len(set(names))
    check(len(names) > PAIRS and dupes == 0,
          "no two babies conceived in one command share a name",
          "%d repeats among %d" % (dupes, len(names)))

    # ...and none of them is named after somebody already living there.
    living = {str(c.get("name", "")).strip().lower()
              for c in state["rooms"][0]["creatures"]}
    clash = [n for n in names if n in living]
    check(not clash, "and none takes the name of someone already home",
          ", ".join(clash[:3]))

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("breeding_scale_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
