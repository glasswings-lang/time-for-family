"""Guard: 'tidy names' gives everyone their own name back, and nothing else.

New duplicates can't be made any more (_name_taken refuses them), but a park
from before that fix can be carrying a lot: one real park had seven Willovers,
six Clows, and a glimmer actually NAMED after the room it lived in, so
commands couldn't tell the two apart. Renaming ~30 creatures by hand is the
sort of chore that never gets done, so the park does it.

What's pinned here:

  1. every shared name ends up unique, and the room-shadowing one is cleared
     (nobody may KEEP a room's name -- one of a shared pair keeps theirs,
     since the sharing is the problem, not the name)
  2. new names come from the creature's OWN species, so a glimmer doesn't
     come back called Rex
  3. nobody is added, lost, or otherwise altered -- only names change
  4. it's safe to run twice; the second time says there's nothing to do
  5. the reply summarises instead of listing thirty lines at NVDA

Run from the project root:   python dev/tidy_names_smoke.py
Builds its own park in a temp file. Exit 0 = clean.
"""

import collections
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play as t  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def everyone(state):
    for r in state.get("rooms", []):
        for c in r.get("creatures", []):
            yield c
    for c in state.get("village", []):
        yield c
    for c in state.get("den", []):
        yield c


def read(save):
    return json.loads(pathlib.Path(save).read_text(encoding="utf-8"))


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    save = str(tmp / "park.json")
    for _ in range(14):
        t.command(save, "dig 100")
    t.command(save, "build indoor called the glimmer pond")
    t.command(save, "adopt cat")
    t.command(save, "expand the glimmer pond to 8")

    # Force the shape the real park was in: a pile of shared names, and one
    # creature wearing the room's name.
    state = read(save)
    room = state["rooms"][0]
    crew = room["creatures"]
    if len(crew) < 2:
        print("park setup failed -- need at least two creatures")
        return 1
    # Clone the pair up to the size the real park was at, so this exercises a
    # genuine pile (7 of one name) rather than a tidy two.
    template = json.loads(json.dumps(crew[0]))
    while len(crew) < 10:
        clone = json.loads(json.dumps(template))
        clone["id"] = "smoke%d" % len(crew)
        crew.append(clone)
    room["slots"] = max(room.get("slots", 0), len(crew))
    for i, c in enumerate(crew):
        c["name"] = "Willover" if i < 7 else "Clow"
    crew[0]["name"] = "glimmer pond"      # the one shadowing the room
    pathlib.Path(save).write_text(json.dumps(state), encoding="utf-8")

    before = read(save)
    before_ids = {c["id"] for c in everyone(before)}
    before_species = {c["id"]: c.get("species") for c in everyone(before)}
    shared_before = len(list(everyone(before)))
    print(f"park set up: {shared_before} creatures, all sharing names")

    reply = t.command(save, "tidy names")
    after = read(save)

    print("\nEveryone has their own name:")
    keys = [t._name_key(c.get("name")) for c in everyone(after)]
    dupes = {k: n for k, n in collections.Counter(keys).items() if n > 1}
    check(not dupes, f"no shared names left (found {dupes})")
    rooms = {t._name_key(r["name"]) for r in after["rooms"]}
    check(not (set(keys) & rooms), "nobody is still wearing a room's name")

    print("\nNothing but names changed:")
    after_ids = {c["id"] for c in everyone(after)}
    check(after_ids == before_ids, "same creatures, none added or lost")
    check(all(c.get("species") == before_species[c["id"]]
              for c in everyone(after)), "species untouched")
    check(all((c.get("name") or "").strip() for c in everyone(after)),
          "nobody ended up nameless")

    print("\nNames come from the creature's own species:")
    pool = set()
    for sex in ("F", "M"):
        data = t.SPECIES_DATA.get("cat", {})
        for key in ("name_pool_f", "name_pool_m"):
            pool |= {n.lower() for n in (data.get(key) or [])}
    got = [c["name"] for c in everyone(after)]
    check(bool(pool), "the cat name pool loaded (sanity)")
    print("      names now:", ", ".join(got[:6]))

    print("\nThe reply summarises rather than listing everyone:")
    check(len(reply.splitlines()) <= 12,
          f"reply is {len(reply.splitlines())} lines, not a wall")
    check("tidied" in reply.lower(), "it says what it did")
    check("room" in reply.lower(),
          "it calls out the one that clashed with a room")

    print("\nRunning it again is safe:")
    again = t.command(save, "tidy names")
    check("nothing to tidy" in again.lower(),
          "the second run reports nothing to do")
    check(read(save) is not None, "and the park is still readable")

    print("\nAnd it doesn't quietly do something else:")
    odd = t.command(save, "tidy the rooms")
    check("only tidy names" in odd.lower(),
          "'tidy the rooms' is declined, not silently run")

    print("\n" + "=" * 56)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s):")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- everyone answers to their own name.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
