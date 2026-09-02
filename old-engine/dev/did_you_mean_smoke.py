"""Smoke test: a "did you mean X?" always tells you how to answer it.

Every did-you-mean in the park is answerable -- say 'yes' and it runs the
thing it guessed. But three of them never said so, and one actively said the
wrong thing:

    look meaters -> "Did you mean meters? Say it again and I'll sort it."

Saying it again re-runs the typo and fails the same way. The keeper followed that
instruction literally and looped six times in one session. The machinery was
fine the whole time; the sentence was wrong.

So this pins the invariant, not the wording:

    if a suggestion can be answered with 'yes', the message must say 'yes',
    and answering with 'yes' must actually resolve it.

Reword the lines freely in announcements.txt -- keep the word 'yes' in them
and this stays green.

Run from the project root:   python dev/did_you_mean_smoke.py
Builds its own park in a temp file. Exit 0 = clean.
"""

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

import tff_announcements as A  # noqa: E402
import tff_play as t  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def build_park(save):
    """A park with two indoor rooms (so a room miss has options) and a pair.

    The adopted pair get random starter names, and the creature did-you-mean
    case below types a one-letter typo of one of them. With random names that
    typo occasionally landed closer to the OTHER cat (or ambiguous between the
    two), so 'yes' resolved to the wrong creature and the check failed ~1 run in
    12 on otherwise-good code. Rename them to fixed, distinctive names so the
    typo is unambiguously nearest its own creature -- deterministic, without
    weakening what the test asserts."""
    for _ in range(14):
        t.command(save, "dig 100")
    t.command(save, "build indoor")
    t.command(save, "build indoor")
    t.command(save, "adopt cat")
    state = json.loads(pathlib.Path(save).read_text(encoding="utf-8"))
    born = [c["name"] for r in state["rooms"] for c in r["creatures"]]
    # Distinctive, well-separated names (no two within a couple of edits of each
    # other, so a one-letter typo can only point back at its own).
    fixed = ["Pebblewishy", "Thornberryco", "Marigoldino", "Bramblewickon"]
    for old, new in zip(born, fixed):
        t.command(save, f"rename {old} to {new}")
    return fixed[:len(born)]


def main():
    tmp = tempfile.mkdtemp()
    save = str(pathlib.Path(tmp) / "park.json")
    names = build_park(save)
    if not names:
        print("could not seed a creature -- park setup failed")
        return 1
    creature = names[0]

    print("The shipped wording says how to answer:")
    # These are the keys whose suggestion is resolved by answering 'yes'.
    for key in ("dym_meter", "dym_creature", "dym_room", "dym_verb",
                "dym_species"):
        text = A.DEFAULT_ANNOUNCEMENTS[key]
        check("yes" in text.lower(), f"{key} tells the player to say yes")
        check("say it again" not in text.lower(),
              f"{key} does not tell the player to retype the typo")

    print("\nAnd answering 'yes' actually resolves it:")
    cases = [
        ("look meaters", "meters", ("care meters", "no care meters")),
        (f"pet {creature[:-1]}x", "creature", (creature.lower(),)),
        ("care for indor 1", "room", ("indoor 1",)),
    ]
    for cmd, label, expected in cases:
        miss = t.command(save, cmd)
        check("did you mean" in miss.lower(),
              f"'{cmd}' offers a suggestion")
        check("yes" in miss.lower(),
              f"the {label} suggestion says to answer 'yes'")
        resolved = t.command(save, "yes").lower()
        check(any(e in resolved for e in expected)
              and "did you mean" not in resolved,
              f"answering 'yes' resolves the {label} suggestion")

    print("\nA NAMED player can answer their own suggestion:")
    # The console always passes --name, so this is how the game is really
    # played. Pending state is per-player; the _DidYouMean handler forgot to
    # pass `who`, filing the question under nobody -- so 'say yes' was broken
    # for every real player while passing perfectly in a no-name test.
    miss = t.command(save, "look meaters", who="keeper")
    check("did you mean" in miss.lower(), "a named player gets the suggestion")
    resolved = t.command(save, "yes", who="keeper").lower()
    check("meter" in resolved and "did you mean" not in resolved,
          "and answering 'yes' as that player resolves it")

    print("\nBut it stays THEIR question, not the park's:")
    t.command(save, "look meaters", who="keeper")
    stranger = t.command(save, "yes", who="wren").lower()
    check(bool(stranger.strip()) and "care meters" not in stranger,
          "another player's 'yes' does nothing")
    mine = t.command(save, "yes", who="keeper").lower()
    check("meter" in mine,
          "and the asker's 'yes' still works afterwards")

    print("\nAnd the loop that started this is gone:")
    first = t.command(save, "look meaters")
    again = t.command(save, "look meeters")
    check("did you mean" in again.lower(),
          "a second typo still gets a suggestion (not a wall)")
    check("did you mean" in first.lower()
          and "say it again" not in first.lower(),
          "the reply never asks for the typo to be retyped")

    print("\nEvery verb asks, including the one that used to argue with itself:")
    # `autobreed sky` answered "There's no room called 'sky'" and then listed
    # "the night sky" in the same sentence -- the one verb that dead-ended
    # where go / move / expand / care all offer you the room. Found by
    # replaying the play log, 2026-08-22. The keeper: "The sky stuff should
    # absolutely ask what you mean there, every other thing does."
    for _ in range(40):
        b = t.command(save, "build a glade room called the night sky",
                      who="keeper")
        if "built" in b.lower():
            break
        t.command(save, "dig 400", who="keeper")
    ab = t.command(save, "autobreed sky", who="keeper")
    check("did you mean" in ab.lower() and "night sky" in ab.lower(),
          "'autobreed <part of a room name>' asks which room")
    settled = t.command(save, "yes", who="keeper").lower()
    # Paired: "no longer a refusal" is equally true of an empty reply.
    check("night sky" in settled and "no room called" not in settled,
          "...and 'yes' actually settles it on that room")

    print("\n" + "=" * 56)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s):")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- every suggestion says how to answer it, and it works.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
