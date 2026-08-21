"""Smoke test: a creature answers to their own name, even a species' name.

From Moss's park, 2026-08-10. A glade held a sprite called Glimmer. The
room's own description said so --

    A bit of fuss wouldn't go amiss in here - Glimmer most of all.

and then, in the very next breath:

    > pet Glimmer
      All the glimmers -- no one to care for there right now.

The park named somebody, was asked for them by that name, and answered about
a species instead. Larch (a kin) hit it while working through a room of
animals due for cuddles, and there is no way round it from inside the game:
the creature has no other handle.

The documented precedence is room name > place > creature > kind word, so the
creature should always have won. The group resolver was skipping that for a
BARE single name -- its "these are all names" check deliberately needs two or
more, to keep a creature called 'Salt and Pepper' in one piece, and a lone
name fell past it into the species branch.

Naming a creature after a species is refused these days, but that guard
arrived after the creature did: a name pool can hand one out, and a species
can be invented long after the animal was named. So the collision cannot be
prevented at the door -- it has to work.

Run from the project root:   python dev/name_beats_species_smoke.py
Builds its own park in a temp dir. Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402

_failures = []


def check(ok, label, sample=""):
    print(("  ok   " if ok else "  FAIL ") + label
          + (f"  (got: {sample!r})" if not ok and sample else ""))
    if not ok:
        _failures.append(label)


def main():
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_namewins_")) / "park.json")
    t.command(save, "look")
    for _ in range(14):
        t.command(save, "dig 100")
    t.command(save, "build an indoor room")
    t.command(save, "adopt cat")
    state = E.load_state()
    state["rooms"][0]["creatures"][0]["name"] = "Mossling"   # a shipped species
    E.save_state(state)
    t.command(save, "go to Indoor 1")

    print("")
    print("-- the creature wins --")
    reply = t.command(save, "pet Mossling")
    check("Mossling" in reply and "no one to care for" not in reply,
          "'pet <name>' finds the creature, not the species", reply[:80])
    check("Mossling" in reply, "...and says their name back", reply[:80])

    print("")
    print("-- and the group words still mean groups --")
    check("cats" in t.command(save, "pet the cats").lower(),
          "'pet the cats' is still a group")
    check("Indoor 1" in t.command(save, "pet everyone"),
          "'pet everyone' is still everyone")
    check(len([c for c in E.all_creatures(E.load_state())]) == 2,
          "nobody was lost along the way")

    print("")
    print("-- and making the species SAYS so, rather than surprising you --")
    # The reverse has always been refused outright ("that's a kind of animal,
    # pick something else"). Making a species named after a living creature
    # was waved through in silence -- the same collision, guarded one way
    # round only. Not a refusal here: you may well want both, and the park
    # keeps them apart. It just shouldn't be a surprise.
    # A name that is a CREATURE but not yet a species -- the real case. (Using
    # a shipped species name here would hit the other refusal instead, which
    # is what the first draft of this check did.)
    state = E.load_state()
    state["rooms"][0]["creatures"][1]["name"] = "Fennel"
    E.save_state(state)
    t.command(save, "make a new critter")
    said = t.command(save, "fennel")
    check("already someone here called Fennel" in said,
          "the walkthrough warns that somebody has that name", said[:90])
    check("keep their name" in said, "...and says they keep it", said[:90])
    t.command(save, "cancel")
    t.command(save, "make a new critter")
    quiet = t.command(save, "zorbit")
    check(bool(quiet.strip()) and "already someone here" not in quiet,
          "and says nothing when there is no clash", quiet[:70])
    t.command(save, "cancel")

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        for f in _failures:
            print("   - " + f)
        return 1
    print("ALL PASS -- a creature answers to their own name.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
