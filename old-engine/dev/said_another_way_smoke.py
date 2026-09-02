"""said_another_way_smoke -- three ways the park argued with itself.

All three came out of the 2026-08-22 play-log replay, and two of them are the
same fault: the park naming a thing in one breath and refusing to know it in
the next.

1. `let grain bin accept mice` answered "I don't know the word 'let'" -- one
   line after obeying `let mice live in the grain bin`. `let` was never the
   problem; the SHAPE was. Fixed as lines in park_words/phrasings.txt, not as
   a branch: the same sentence from the room's end rather than the animal's.
   The read-only `accepts <room>` ("what can live here?") must survive
   untouched, and does, because the new shapes need a real ROOM in front and
   the word "accepts" is not one. That is the slot check doing its job.

2. `rename grane bin to the seed store` LISTED "the grain bin" in its own
   reply and would not offer it, while `go grane bin` asked "did you mean the
   grain bin?" one line later. The play log shows four spellings tried in a
   row. Only reached when nothing resolves at all, so it leaves alone the
   resolution ORDER rename is careful about (see raw_phrase_smoke: a room the
   player NAMED must beat a fuzzy creature hit).

3. `invent an owl` replied "A owl!". The game's own _an() helper was three
   modules away and unused. Now a `_say` key too, so the sentence is
   rewordable like everything else the park says.

Run from project root:   python dev/said_another_way_smoke.py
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

_fail = []


def check(cond, label, sample=""):
    print(("  PASS  " if cond else "  FAIL  ") + label
          + ("" if cond else f"\n          got: {sample!r}"))
    if not cond:
        _fail.append(label)


def main():
    E.load_types(); E.load_text_assets(); E.load_announcements(E.TEXT_DIR)
    save = _sandbox.save_path("another_way.json")
    P.command(save, "look")
    for _ in range(40):
        b = P.command(save, "build an indoor room called the grain bin")
        if "built" in b.lower():
            break
        P.command(save, "dig 400")

    print("\nthe same sentence from the room's end")
    for phrase in ("let grain bin accept mice",
                   "let the grain bin accepts mice",
                   "let the grain bin take mice"):
        r = P.command(save, phrase)
        # Paired: "no longer blames 'let'" is equally true of an empty reply,
        # so it has to also SAY something about mice and that room.
        low = r.lower()
        # The refusal QUOTES YOUR SENTENCE BACK ("I didn't understand 'the
        # grain bin accepts mice'"), so looking for the words you typed finds
        # them in the refusal too. That check passed on the broken code, which
        # is worse than no check -- CLAUDE.md rule 1. So the wall's own
        # phrases have to be ruled out explicitly.
        walled = ("don't know the word" in low or "didn't understand" in low
                  or "can't learn it" in low)
        check("mice" in low and "grain bin" in low and not walled,
              f"{phrase!r} is understood", r[:140])

    print("\n...without eating the read-only question")
    r = P.command(save, "accepts the grain bin")
    check("can house" in r.lower() or "brownie" in r.lower(),
          "'accepts <room>' still answers what can live there", r[:140])

    print("\na typo'd room in rename is a question, not a list")
    r = P.command(save, "rename grane bin to the seed store")
    check("did you mean" in r.lower() and "grain bin" in r.lower(),
          "rename offers the room it can plainly see", r[:160])
    r = P.command(save, "yes")
    check("seed store" in r.lower() and "renamed" in r.lower(),
          "...and 'yes' renames it to what you actually asked for", r[:160])

    print("\nand the article")
    P.command(save, "cancel")
    r = P.command(save, "invent an owl")
    check("an owl" in r.lower() and "a owl" not in r.lower(),
          "'invent an owl' says An owl, not A owl", r[:120])
    P.command(save, "cancel")
    r = P.command(save, "invent a badger")
    check("a badger" in r.lower() and "an badger" not in r.lower(),
          "...and a consonant still gets 'A'", r[:120])

    print()
    if _fail:
        print(f"FAILED {len(_fail)} check(s):")
        for f in _fail:
            print("  - " + f)
        return 1
    print("ALL PASS -- the park stops arguing with itself.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
