"""creation_seed_smoke -- 'make a room type' must not name the room type "Type".

Found by playing, 2026-08-22. `make a room type` answered "'Type' it is" and
went straight past the name question, so a keeper who typed the command
CLAUDE.md documents ended up with a room type called Type.

The cause is worth more than the bug. `room type = room` had been in the
shipped creation words the whole time. _extract_creation_seed strips every
creation noun out of the phrase to see what name is left -- iterating a SET,
so in whatever order it came out. `room` came first, left " type" behind, and
`room type` could no longer match the phrase it exists for. **The word file
was right; the reader ate it.**

Longest-first fixes it, and it is the same rule already written down for
park_words/area_phrasings.txt: sorted longest-first on load so `belongs in` is
tried before `is in` can match inside it. Any list of phrases where one is a
prefix of another needs this. A keeper adding `sea creature = animal` to
create.txt would have hit it next, and would have had no way to know why.

So the checks come in two halves. The first is the bug. The second is the
RULE, tested with a phrase nobody has shipped -- because a fix that only
handles 'room type' is a special case, and the next prefix collision would
land exactly the same way.

Run from project root:   python dev/creation_seed_smoke.py
Sandboxed. Exit 0 = clean.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as P  # noqa: E402

_failures = []


def check(cond, label, sample=""):
    print(("  PASS  " if cond else "  FAIL  ") + label
          + ("" if cond else f"   (got: {sample!r})"))
    if not cond:
        _failures.append(label)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = _sandbox.save_path("creation_seed.json")
    P.command(save, "look", who="K")

    def start(line):
        """The first reply to a creation trigger, from a clean slate."""
        P.command(save, "cancel", who="K")
        return P.command(save, line, who="K")

    print("\nsaying 'a kind of room' the four natural ways")
    for phrase in ("make a room type", "make a room kind",
                   "make a kind of room", "make a type of room"):
        r = start(phrase)
        # Paired on purpose: "it didn't name it Type" is equally true of an
        # empty reply, an unknown verb, or the park falling over.
        asked = "what's it called" in r.lower() or "called?" in r.lower()
        check(asked and "'type' it is" not in r.lower()
              and "'kind' it is" not in r.lower(),
              f"{phrase!r} asks for a name instead of inventing one", r[:120])

    print("\n...without breaking the ones that DO carry a name")
    r = start("make a glimmer room")
    check("glimmer" in r.lower() and "what's it called" not in r.lower(),
          "'make a glimmer room' still takes 'glimmer' as the name", r[:120])
    r = start("make a room")
    check("what's it called" in r.lower() or "called?" in r.lower(),
          "'make a room' still asks", r[:120])
    r = start("make a critter")
    check("animal" in r.lower() and "called" in r.lower(),
          "'make a critter' still starts the animal questions", r[:120])

    print("\nthe RULE, not the special case: a longer phrase wins over a"
          " shorter one inside it")
    # Nothing ships 'sea creature'; a keeper could add it tomorrow. Without
    # longest-first, 'creature' is stripped first and 'sea' becomes the name.
    path = E.TEXT_DIR / "park_words" / "create.txt"
    path.write_text(path.read_text(encoding="utf-8")
                    + "\nsea creature = animal\n", encoding="utf-8")
    r = start("make a sea creature")
    check("called" in r.lower() and "'sea' it is" not in r.lower(),
          "a keeper's own two-word creation word isn't eaten by its first word",
          r[:120])

    print()
    if _failures:
        print(f"FAILED {len(_failures)} check(s):")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- naming a kind of thing is still a question, not a guess.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
