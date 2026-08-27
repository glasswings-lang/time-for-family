"""new_kind_of_smoke -- 'make a new kind of cat' is a walkthrough, not a wall.

It used to answer "I don't know what a 'cat' is yet. If it's a kind of room,
add a line to create.txt saying: cat = room" -- about an animal the game
ships. Worse, park_words/create.txt's own header PROMISED that phrasing
invents a species, so the file a keeper reads described a feature that was
never there.

The keeper's design, 2026-08-22, and the reason for the shape: it should "tell you,
then walk you through a flow that's the same SHAPE as, say, editing one, except
this one doesn't edit. Why that particular shape? Because edit, for rooms at
least, tells you what things already are."

So the checks are: it says you already have them; the questions carry what the
existing animal is; a NEW species comes out; and the one it was based on is
untouched.

Also pinned here, found while writing the above: _rooms_to_types split on
r",|<backspace>and<backspace>". Someone wrote a word-boundary escape in a
non-raw context long ago and the file carried two 0x08 bytes ever since, so it
could never split on "and" -- "the owl roost and the glade" arrived as ONE
part, matched no room, and went through as a single nonsense entry. That is
the word-boundary hazard CLAUDE.md already records, in the form nobody can see.

Run from project root:   python dev/new_kind_of_smoke.py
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
          + ("" if cond else f"\n          got: {sample!r}"))
    if not cond:
        _failures.append(label)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = _sandbox.save_path("new_kind_of.json")
    P.command(save, "look", who="K")

    print("\nasking for an animal the park already has")
    for phrase in ("make a new kind of cat", "make a new cat", "make a cat"):
        P.command(save, "cancel", who="K")
        r = P.command(save, phrase, who="K")
        low = r.lower()
        # Paired: "no dead end" alone is also true of an empty reply.
        check(("already have" in low or "already" in low)
              and "i don't know what a 'cat' is" not in low,
              f"{phrase!r} says you already have them, instead of the old wall",
              r[:150])

    print("\n...and it walks the same shape as editing -- what things ARE now")
    P.command(save, "cancel", who="K")
    P.command(save, "make a new kind of cat", who="K")
    P.command(save, "tuftcat / tuftcats", who="K")
    r = P.command(save, "a cat with tufted ears", who="K")
    check("for cat right now" in r.lower() and "colour" in r.lower()
          or "color" in r.lower(),
          "a question carries what the animal it's based on has now", r[:200])

    seen = 0
    for _ in range(26):
        rr = P.command(save, "you pick", who="K")
        if "for cat right now" in rr.lower():
            seen += 1
    check(seen >= 5,
          f"most of the walkthrough carries it, not just one question "
          f"(saw {seen})", str(seen))

    print("\nit MAKES one, and it doesn't EDIT the one you named")
    E.load_types()
    made = "tuftcat" in E.SPECIES_DATA
    cat_ok = "cat" in E.SPECIES_DATA
    check(made and cat_ok,
          "a new species exists and the original is still there",
          f"tuftcat={made} cat={cat_ok}")
    if made and cat_ok:
        check(E.SPECIES_DATA["cat"].get("spec", {}).get("name", "").lower()
              == "cat",
              "the original still answers to its own name",
              str(E.SPECIES_DATA["cat"].get("spec", {}).get("name")))

    print("\nan actually-unknown thing is still an unknown thing")
    P.command(save, "cancel", who="K")
    r = P.command(save, "make a pond", who="K")
    check("pond" in r.lower() and "create.txt" in r.lower(),
          "'make a pond' still names the word that missed and points at the file",
          r[:150])

    print("\nand the word-boundary fix: 'X and Y' is two rooms, not one phrase")
    got = P._rooms_to_types("aviary and glade")
    check(isinstance(got, str) and "," in got and "aviary" in got.lower(),
          "'aviary and glade' splits on 'and' into two parts", repr(got))
    got2 = P._rooms_to_types("aviary, glade")
    check(isinstance(got2, str) and "aviary" in got2.lower(),
          "...and a comma still works exactly as before", repr(got2))

    print()
    if _failures:
        print(f"FAILED {len(_failures)} check(s):")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- a new kind of something is a conversation, not a wall.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
