"""bonding_smoke - the bonding clock belongs to the creature, not to the couple.

    "We have a problem, a lag problem. Like seriously. Muds don't have this
     issue and they're probably a lot bigger."

They were right, and this was most of it. The park kept a bonding timer for every
couple who could theoretically form. Six cats in a room meant nine timers; their
data center holds 828, and their save was carrying 96,156 of them -- 4.1 MB, well
over half the file -- rebuilt from scratch on every command and every heartbeat.
A plain `look` cost about a second and a half, and the heartbeat spent the same
again every five seconds while holding the lock their commands were queued behind.

The thing that made it safe to change: every one of those timers held the SAME
number. A couple's clock started when both halves became eligible and advanced
by the same delta as everyone else's, so nine timers in a room of six were nine
copies of "has it been half an hour yet", and who actually ended up with whom
was decided at the end by list order. There was no courtship in there to lose.

Two player-visible glitches came out with it, neither of them chosen -- both
fell out of the timers being rebuilt per-room each tick:

  * Moving a creature to another room wiped its bonding progress, and its
    partner's with it, because the clock belonged to the couple.
  * Losing whoever you were waiting alongside sent you back to zero, however
    long you'd already waited.

WHAT THIS FILE GUARDS, in order of how much it matters:

  1. The cost stops growing with the SQUARE of the room. This is the lag, and
     it's the one check that would have caught it years ago: a room of 40 must
     not carry hundreds of pieces of bonding bookkeeping. On the old code this
     check reads 400 against a budget of 40.
  2. Bonding survives a move, and survives losing your partner. Both fail on
     the old code -- straight to zero.
  3. A creature alone banks nothing. This is the guard rail on 2: if waiting
     time accrued with nobody there, moving a long-lonely creature into company
     would pair it instantly, with no getting-to-know-you at all.
  4. Siblings still can't pair, and a room where NOBODY can pair doesn't stall
     or churn. A park descended from a few founders grows rooms like this, and
     it's the case where a naive matcher quietly goes quadratic again.
  5. Pairs still form, at the same bar, both halves having waited it out.
     Everything above is worthless if the park stops making families.

Run from the project root:   python dev/bonding_smoke.py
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

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


THRESHOLD = 1800.0


def cat(cid, name, sex, parent=None):
    """A grown, unpaired, unretired creature -- the only kind bonding looks at.

    age_seconds is small on purpose: maturity here is wall-clock (`mature_at`),
    and a creature aged into its species' old age would be filtered out as
    too old to breed before any of this ran.
    """
    return {"id": cid, "name": name, "sex": sex, "species": "cat",
            "pair_id": None, "age_seconds": 100.0, "affection": 0.5,
            "parent_pair_id": parent, "mature_at": time.time() - 10000}


def room(name, creatures):
    return {"id": name, "name": name, "type": "indoor", "creatures": creatures,
            "meters": {}, "slot_count": max(4, len(creatures))}


def state_for(*rooms):
    return {"rooms": list(rooms), "next_pair_num": 1}


def bookkeeping(state):
    """Every piece of bonding state the park is carrying, however it's stored.

    Counts the creature-side clocks AND any couple-keyed map, so this measures
    the real cost on either shape of the code -- that's what lets it fail
    honestly against the version that kept a timer per couple.
    """
    n = len(state.get("pair_progress", {}) or {})
    for r in state.get("rooms", []):
        for c in r.get("creatures", []):
            if c.get("bonding_seconds"):
                n += 1
    return n


def main():
    E.load_types()
    E.load_text_assets()
    E.SETTINGS["pair_formation_seconds"] = THRESHOLD

    # ---- 1. the cost doesn't grow with the square of the room ----------
    # 20 males + 20 females, none related. Every couple could form, which on
    # the old code is 20*20 = 400 timers for 40 creatures. One clock each is
    # the whole point, so the budget is the number of creatures.
    big = [cat("m%d" % i, "M%d" % i, "M") for i in range(20)]
    big += [cat("f%d" % i, "F%d" % i, "F") for i in range(20)]
    st = state_for(room("Big Room", big))
    E.progress_pairing(st, 60.0)
    carried = bookkeeping(st)
    check(carried <= len(big), "a room of 40 carries at most 40 bonding clocks",
          "%d pieces of bookkeeping" % carried)

    # And it must stay flat as the room grows -- doubling the creatures should
    # roughly double the bookkeeping, not quadruple it.
    bigger = [cat("M%d" % i, "MM%d" % i, "M") for i in range(40)]
    bigger += [cat("F%d" % i, "FF%d" % i, "F") for i in range(40)]
    st2 = state_for(room("Bigger Room", bigger))
    E.progress_pairing(st2, 60.0)
    check(bookkeeping(st2) <= 2 * carried + 1,
          "doubling the room doubles the bookkeeping, not squares it",
          "%d -> %d" % (carried, bookkeeping(st2)))

    # ---- 2a. bonding survives a move ------------------------------------
    # Measured against the WALL CLOCK, not against what she had a moment ago:
    # a "she has at least what she had" check reads 0 >= 0 on code that keeps
    # nothing, and passes on the very bug it's here for.
    rosey = cat("r", "Rosey", "F")
    fen, bram = cat("f", "Fen", "M"), cat("b", "Bram", "M")
    a, b = room("Room A", [rosey, fen]), room("Room B", [bram])
    st = state_for(a, b)
    E.progress_pairing(st, 1500.0)          # 25 minutes with Fen
    a["creatures"].remove(rosey)
    b["creatures"].append(rosey)            # Rosey walks next door
    E.progress_pairing(st, 60.0)
    check(rosey.get("bonding_seconds", 0.0) >= 1500.0,
          "walking to another room doesn't wipe the 25 minutes she waited",
          "%.0fs" % rosey.get("bonding_seconds", 0.0))

    # ...and the one she LEFT keeps his too. The old clock belonged to the
    # couple, so her walking out reset him as well, though he never moved.
    check(fen.get("bonding_seconds", 0.0) >= 1500.0,
          "and the one left behind keeps his 25 minutes too",
          "%.0fs" % fen.get("bonding_seconds", 0.0))

    # ---- 2b. bonding survives losing your partner ------------------------
    # Rosey and Fen ALONE. That's what makes this sharp: with a third creature
    # already in the room, the old cross-product had Rosey quietly running a
    # second timer against him the whole time, so she'd pair on schedule and
    # the loss would look handled. It's only handled when there was somebody
    # else there already. Here Otto arrives after Fen is gone.
    rosey = cat("r", "Rosey", "F")
    fen, otto = cat("f", "Fen", "M"), cat("o", "Otto", "M")
    r = room("R", [rosey, fen])
    st = state_for(r)
    E.progress_pairing(st, 1500.0)          # 25 minutes with Fen
    r["creatures"].remove(fen)              # Fen leaves for the wild
    otto["bonding_seconds"] = 1500.0        # Otto has waited as long elsewhere
    r["creatures"].append(otto)             # ...and moves in
    formed = E.progress_pairing(st, 300.0)  # 5 more -> the half hour is up
    check(len(formed) == 1,
          "losing your partner doesn't send you back to the start",
          "%d pairs at the half hour" % len(formed))

    # ---- 3. alone banks nothing ------------------------------------------
    pip = cat("p", "Pip", "F")
    st = state_for(room("Empty", [pip]))
    E.progress_pairing(st, 100000.0)        # 27 hours by herself
    check(not pip.get("bonding_seconds"),
          "a creature alone banks no waiting time",
          "%.0fs" % pip.get("bonding_seconds", 0.0))

    # The point of that: dropped into company she still bonds properly.
    suitor = cat("s", "Sam", "M")
    st = state_for(room("Together", [pip, suitor]))
    check(not E.progress_pairing(st, 60.0),
          "and doesn't pair the instant she meets somebody")

    # ---- 4. siblings can't pair, and don't stall or churn -----------------
    sibs = [cat("s%d" % i, "Sib%d" % i, "F" if i < 4 else "M", parent="p1")
            for i in range(8)]
    st = state_for(room("One Litter", sibs))
    formed = E.progress_pairing(st, 5000.0)
    check(not formed, "eight siblings form no pairs", "%d" % len(formed))
    check(len(sibs) == 8 and bookkeeping(st) == 0,
          "a room where nobody can pair carries no bonding clocks at all -- "
          "with eight of them in it, so there was something to count",
          "%d" % bookkeeping(st))
    # Repeat ticks must not accumulate anything either -- this is the room
    # shape where a scan-per-creature would run forever finding nobody.
    for _ in range(5):
        E.progress_pairing(st, 5000.0)
    check(len(sibs) == 8 and bookkeeping(st) == 0,
          "and still none after five more ticks", "%d" % bookkeeping(st))

    # An outsider joins that litter -- now the girls have somebody.
    outsider = cat("out", "Willow", "M", parent="p2")
    st["rooms"][0]["creatures"].append(outsider)
    formed = E.progress_pairing(st, 5000.0)
    check(len(formed) == 1, "one unrelated newcomer pairs with one of them",
          "%d" % len(formed))

    # ---- 5. pairs still form, at the same bar ----------------------------
    six = [cat("c%d" % i, n, "F" if i < 3 else "M") for i, n in
           enumerate(["Rosey", "Mabel", "Tuppence", "Fen", "Bram", "Otto"])]
    st = state_for(room("Six", six))
    check(not E.progress_pairing(st, THRESHOLD - 60),
          "nobody pairs before the bonding time is up")
    formed = E.progress_pairing(st, 120.0)
    check(len(formed) == 3, "three couples out of six once it is",
          "%d" % len(formed))
    check(all(a["pair_id"] and a["pair_id"] == b["pair_id"]
              for a, b, _ in formed), "both halves share one pair id")
    check(all(a["species"] == b["species"] for a, b, _ in formed),
          "and each couple is the same species")
    check(bool(formed) and not any(c.get("bonding_seconds") for c in six),
          "a formed pair carries no leftover clock")

    # A newcomer arriving among the already-paired doesn't pair instantly.
    late = [cat("l1", "Late", "F"), cat("l2", "Later", "M")]
    st["rooms"][0]["creatures"].extend(late)
    check(not E.progress_pairing(st, 60.0),
          "and newcomers among them still wait their turn")

    # ---- 6. old saves shed the couple-timers on the way in ---------------
    # A park that has been running carries the old cross-product. It must not
    # survive the load: it was the bulk of the file, and every entry in it held
    # the same number, so there is nothing in it worth migrating. Written to
    # disk and loaded back through the real reader, because that's the path a
    # real park takes -- planting the key on a state object in memory would
    # test nothing.
    save = pathlib.Path(tempfile.mkdtemp()) / "old_park.json"
    raw = E.new_state()
    raw["pair_progress"] = {"a+b": 900.0, "a+c": 900.0, "b+c": 900.0}
    save.write_text(json.dumps(raw), encoding="utf-8")
    E.STATE_FILE = save
    loaded = E.load_state()
    check(loaded.get("rooms") is not None
          and "pair_progress" not in loaded,
          "an old park's couple-timers are dropped when it loads -- and the "
          "rest of the save came through, so it wasn't simply unreadable",
          "%d left" % len(loaded.get("pair_progress", {})))
    check(E.new_state().get("rooms") is not None
          and "pair_progress" not in E.new_state(),
          "and a fresh park never makes them")

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("bonding_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
