"""expand_reach_smoke - expand can reach every room, and the one you're in.

Three of the dead ends in the replayed stuck log were the same verb:

    expand all            -> "There's no room called 'all'."
    expand all aviary     -> "There's no room called 'all aviary'."
    expand by 30          -> "There's no room called 'by 30'."

Everything after the verb was being read as a room name, so there was no way
to grow every room at once, and no way to grow the room you were standing in
without typing its name.

WHAT THIS PINS, and the two rules underneath it:

- **A room's own name still wins.** The sweep is tried only after a real room
  name misses, so a room actually CALLED "all the aviaries" is itself. That is
  the room-name-beats-a-kind-word precedence the whole word-files arc was built
  on, and a sweep is the easiest place to break it.
- **"Every room" is vocabulary, not code.** The words come from
  park_words/everywhere.txt, so a keeper who says "the lot" can teach it
  without a code change.

Run from the project root:   python dev/expand_reach_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def slots(save):
    return {r.get("name", ""): int(r.get("slot_count", 0))
            for r in t._load(save).get("rooms", [])}


def stock(save, n=2000):
    """Enough common items that affordability is never what's under test."""
    st = t._load(save)
    inv = st.setdefault("inventory", {})
    inv["common"] = {"pebble": n}
    t._save(st)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_expand_")) / "p.json")
    t.command(save, "look")

    # Build each room ONCE. An earlier version dug-and-built in a loop until
    # three rooms existed, which built "the nook" twice on a lucky dig and left
    # every later check arguing with "which room did you mean - the nook or the
    # nook?".
    for name, phrase in (("the nook", "build an indoor room called the nook"),
                         ("the perch", "build an aviary called the perch"),
                         ("the yard", "build an outdoor room called the yard")):
        for _ in range(40):
            if name in slots(save):
                break
            t.command(save, "dig 400")
            t.command(save, phrase)
    check(sorted(slots(save)) == ["the nook", "the perch", "the yard"],
          "test setup: three rooms of two kinds, one each",
          str(sorted(slots(save))))

    print("\nexpand all -- every room grows")
    stock(save)
    before = slots(save)
    reply = t.command(save, "expand all")
    after = slots(save)
    check(all(after[r] > before[r] for r in before),
          "every room gained a slot", reply[:110])
    # Paired on purpose: "1 rooms" is absent from an empty reply too, and from
    # a reply that never mentioned rooms at all. It has to SAY the count first.
    check("3 rooms" in reply and "1 rooms" not in reply,
          "it counts rooms in English -- three of them, pluralised once",
          reply[:80])

    print("\nexpand all <kind> -- only that kind")
    stock(save)
    before = slots(save)
    reply = t.command(save, "expand all aviary")
    after = slots(save)
    grew = [r for r in before if after[r] > before[r]]
    check(grew == ["the perch"],
          "only the aviary grew", f"{grew} :: {reply[:90]}")

    print("\na kind you don't have, and a kind that isn't a thing")
    reply = t.command(save, "expand all sofa")
    check("no kind of room" in reply.lower(),
          "an unknown kind says so, and points at 'expand all'", reply[:110])

    print("\nexpand by N -- the room you're standing in")
    stock(save)
    t.command(save, "go to the nook")
    before = slots(save)["the nook"]
    reply = t.command(save, "expand by 3")
    check(slots(save)["the nook"] == before + 3,
          "three slots landed on the room you were in", reply[:90])

    print("\n...and standing nowhere, it still asks rather than guessing")
    t.command(save, "go to the park")
    reply = t.command(save, "expand by 2")
    check("which room" in reply.lower() or "your rooms are" in reply.lower(),
          "out in the park it asks which", reply[:110])

    print("\nrunning out partway is reported, not hidden")
    st = t._load(save)
    st.setdefault("inventory", {})["common"] = {"pebble": 6}
    t._save(st)
    before = slots(save)
    reply = t.command(save, "expand all")
    after = slots(save)
    grew = [r for r in before if after[r] > before[r]]
    check(0 < len(grew) < len(before),
          "some rooms grew and then it stopped", f"{grew}")
    check("stopped" in reply.lower() or "enough" in reply.lower()
          or "dig" in reply.lower(),
          "and it says why it stopped", reply[:140])

    # LAST, because it renames a room to something the sweep also answers to --
    # every check above would then be arguing with this one's leftovers.
    print("\nthe precedence rule: a room's own name beats the sweep")
    t.command(save, "rename the yard to all the aviaries")
    stock(save)
    before = slots(save)
    reply = t.command(save, "expand all the aviaries")
    after = slots(save)
    grew = [r for r in before if after[r] > before[r]]
    check(grew == ["all the aviaries"],
          "the room called 'all the aviaries' grew, and nothing else did",
          f"{grew} :: {reply[:90]}")

    print("")
    print("a near-miss on the room name is answerable, not a dead end")
    # From the keeper own session, 2026-08-19: three of six stuck commands in
    # one evening were this shape -- expand gryphan roost by 5, expand snale
    # jail by 118, expand sunbeam nook by 196. Every other verb that resolves
    # a room already offered the suggestion. Expand did not -- and expanding
    # is what you do most, once a room fills up.
    stock(save)
    _any_room = sorted(slots(save))[0]
    t.command(save, "rename %s to the gryphon roost" % _any_room)
    miss = t.command(save, "expand gryphan roost by 5")
    check("did you mean" in miss.lower() and "gryphon roost" in miss.lower(),
          "a typo-d room name offers the right room", miss[:110])
    check("yes" in miss.lower(),
          "and the offer is answerable (did_you_mean_smoke rule)", miss[:110])
    before = slots(save).get("the gryphon roost")
    t.command(save, "yes")
    after = slots(save).get("the gryphon roost")
    check(before is not None and after is not None and after > before,
          "and saying yes actually expands it", "%s -> %s" % (before, after))

    print("\ncontrol: the sweep really is reading the words file")
    check("all" in t._load_everywhere_words(),
          "'all' is in everywhere.txt, not hard-coded in the verb")

    print()
    if _failures:
        print(f"FAIL -- {len(_failures)} check(s) failed:")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- expand reaches every room, and the one you're in.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
