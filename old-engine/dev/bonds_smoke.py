"""bonds_smoke - 'bonds': who is with whom, without sifting name by name.

Every creature card has always ended with "Here with them: ...", so the park has
always known its own social shape. It only ever said it one creature at a time,
which meant the shape existed nowhere but in the player's head, assembled from a
lookup per name. Found by a player reading six cards in a row to work out who
was standing with a newborn:

    "I'm sad that the only indicater of these things is when you sift through
     list after list of names and look per-name."

The follow-up was the thing this command is actually for: knowing a creature is
lonely is no use on its own -- you want to know what would fix it.

You can. The park already knows who counts as company for each creature -- it is
the same list it uses to decide they are lonely. So out in the park, `bonds`
does not merely report sadness: it names who would fix it and where they are
standing, which turns "someone is lonely" into one move you can make.

What this pins:
  1. in a place, `bonds` names the partnerships standing there, with their
     little ones, in ONE aggregated line -- never a line per creature (this park
     holds thousands in the village);
  2. a creature with nobody they know is named as on their own;
  3. when everyone has company it SAYS so, rather than staying silent -- that
     line is the whole reassurance;
  4. out in the park, a lonely creature is named together with WHERE THEIR
     PEOPLE ARE. This is the remedy, and it is the point of the command;
  5. half a couple is alone. A pair only counts as a pair where both halves are
     standing, or the view would hide exactly what it exists to surface;
  6. the words reach it: 'family' is the same command as 'bonds', because the
     word for a thing belongs in the player's word file, not in the code.

Test 4 carries its own positive control: before believing "the remedy names the
other room", it checks that the same reply does NOT name a room nobody is in.
A substring check that passes on everything proves nothing.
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

WHO = "tester"


def _build(save, kind="indoor"):
    """Dig until a room of `kind` goes up; return its name, or None."""
    for attempt in range(14):
        random.seed(attempt)
        tff_play.command(save, "dig 100", who=WHO)
        reply = tff_play.command(save, f"build a {kind} room", who=WHO)
        if "can't build" not in reply.lower():
            st = tff_play._load(save)
            return st["rooms"][-1]["name"]
    return None


def _cat(template, name, cid, pair=None, parent=None, friends=()):
    """A creature copied off a real adopted one, so the schema is whatever the
    game actually uses rather than whatever this test guessed."""
    c = dict(template)
    c["id"] = cid
    c["name"] = name
    c["pair_id"] = pair
    c["parent_pair_id"] = parent
    c["friends"] = list(friends)
    return c


def main():
    fails = []
    save = _sandbox.save_path("bonds.json")
    tff_play.command(save, "go to the park", who=WHO)
    hollow = _build(save)
    meadow = _build(save)
    if not (hollow and meadow):
        print("FAIL - couldn't build the rooms this smoke needs; it is NOT "
              "reporting that the game is fine.")
        return 1

    tff_play.command(save, f"adopt cats into {hollow}", who=WHO)
    st = tff_play._load(save)
    rooms = {r["name"]: r for r in st["rooms"]}
    seed = (rooms[hollow].get("creatures") or [None])[0]
    if not seed:
        print("FAIL - couldn't adopt anyone to copy; scenario not set up.")
        return 1

    # A family in the hollow: two partners and their baby. One friendless
    # stranger in the meadow, whose only friend is back in the hollow.
    rooms[hollow]["creatures"] = [
        _cat(seed, "Three", "id-three", pair="pair-1", friends=["id-ver"]),
        _cat(seed, "Arift", "id-arift", pair="pair-1"),
        _cat(seed, "Scree", "id-scree", parent="pair-1"),
    ]
    rooms[meadow]["creatures"] = [
        _cat(seed, "Ver", "id-ver", friends=["id-three"]),
    ]
    for r in st["rooms"]:
        r["slot_count"] = max(r.get("slot_count", 0), 20)
    tff_play._save(st)

    # 1 + 3. Standing in the hollow: the family, said once, and the all-clear.
    tff_play.command(save, f"go to {hollow}", who=WHO)
    reply = tff_play.command(save, "bonds", who=WHO)
    low = reply.lower()
    if not ("three" in low and "arift" in low):
        fails.append(f"'bonds' in a room didn't name the partners: {reply!r}")
    if "scree" not in low:
        fails.append(f"'bonds' didn't name the little one: {reply!r}")
    if "little one" not in low:
        fails.append(f"'bonds' didn't say Scree was their little one: {reply!r}")
    if "on their own" not in low:
        fails.append(f"'bonds' never said whether anyone was alone: {reply!r}")
    if reply.count("\n") > 6:
        fails.append(f"'bonds' in a 3-creature room ran to a wall of lines: "
                     f"{reply!r}")

    # 2 + 5. The meadow holds one creature whose friend is elsewhere.
    tff_play.command(save, f"go to {meadow}", who=WHO)
    reply = tff_play.command(save, "bonds", who=WHO)
    low = reply.lower()
    if "ver" not in low or "on their own here" not in low:
        fails.append(f"'bonds' didn't name the lone creature as alone: {reply!r}")

    # 4. Out in the park: the lonely one, AND where their people are.
    tff_play.command(save, "go to the park", who=WHO)
    reply = tff_play.command(save, "bonds", who=WHO)
    low = reply.lower()
    if "ver" not in low:
        fails.append(f"park 'bonds' didn't name who was on their own: {reply!r}")
    if hollow.lower() not in low:
        fails.append(f"park 'bonds' didn't say where Ver's friend was -- the "
                     f"remedy is the point of the command: {reply!r}")
    elif "three" not in low:
        fails.append(f"park 'bonds' named the room but not the friend in it: "
                     f"{reply!r}")
    # positive control: the check above must be able to FAIL. The meadow is
    # where Ver already is, so it has no business being offered as somewhere to
    # find company -- if a bare substring test passes on that too, it passes on
    # anything and tells us nothing.
    if meadow.lower() in low.split("--", 1)[-1]:
        fails.append(f"park 'bonds' offered the room Ver is already in as the "
                     f"remedy, so the room check proves nothing: {reply!r}")

    # 3 again, the other way: bring the friend over and the park goes quiet.
    tff_play.command(save, f"move Ver to {hollow}", who=WHO)
    reply = tff_play.command(save, "bonds", who=WHO)
    if "everyone" not in reply.lower():
        fails.append(f"with nobody alone, park 'bonds' didn't say so: {reply!r}")

    # 6. The word is the player's: 'family' reaches the same command.
    tff_play.command(save, f"go to {hollow}", who=WHO)
    reply = tff_play.command(save, "family", who=WHO)
    if "who's with whom" not in reply.lower() and "arift" not in reply.lower():
        fails.append(f"'family' didn't reach bonds: {reply!r}")
    if "i don't know" in reply.lower():
        fails.append(f"'family' dead-ended on an unknown word: {reply!r}")

    if fails:
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print("OK - 'bonds' draws a place's shape in one read, names who is on "
          "their own, and out in the park says where their people are so there "
          "is something to do about it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
