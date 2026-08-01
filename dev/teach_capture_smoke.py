"""Guard: a retry after an unknown word must never be swallowed as a lesson.

When the parser meets a word it doesn't know it opens a "tell me which one you
mean" question. The answer is meant to be narrow -- 'yes', or the one word that
names the right verb. The trouble is that a one-word ANSWER and a one-word
COMMAND are the same shape, so a player who simply tried something else got
their retry captured and written into the vocabulary permanently.

That is not a hypothetical. It is where nearly every wrong entry in a real
park's learned-word file came from -- unknown word, then whatever the player
typed next:

    the        -> out          creatures -> look       make     -> help
    bonds      -> l            rooms     -> look       refill   -> help
    lonely     -> l            areas     -> look       remember -> help
    purr       -> l            check     -> look       treasures-> out
    where      -> l            chinchilla-> look       release  -> pet
    next       -> l            floogle   -> look

Nobody sat down and taught the game that a chinchilla is a kind of looking.
They typed `chinchilla`, got "I don't know that word", typed `look`, and the
game learned. `the -> out` is the same accident and it is the dangerous one:
it lay dormant only because its target wasn't a verb token yet.

So a bare word that the game did NOT itself suggest now RUNS as a command
rather than teaching. Teaching still happens two ways, both of them deliberate:
saying yes to the game's own guess, and the explicit `teach x = y` form.

The asymmetry is the whole argument. A missed lesson costs one retry. A wrong
lesson is permanent, silent, and misroutes commands the player never connects
to the moment it was learned.

Run from the project root:   python dev/teach_capture_smoke.py
Builds its own park in a temp file. Exit 0 = clean.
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

import tff_play as t  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def learned():
    """The verb aliases the game has been TAUGHT (aliases.json only --
    the editable word files are not lessons and never change here)."""
    return dict(t._load_aliases().get("verbs", {}))


def run(save, text, who="Tester"):
    return str(t.command(save, text, who=who) or "")


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    save = str(tmp / "park.json")
    for _ in range(6):
        run(save, "dig 100")
    run(save, "build indoor")
    run(save, "adopt cat")

    # ── the capture, exactly as it happened in a real park ────────────────
    before = learned()
    out = run(save, "floogle")
    check("floogle" in out.lower() or "don't know" in out.lower(),
          "an unknown word is reported, not swallowed")

    out = run(save, "look")
    check("floogle" not in learned(),
          "a bare retry after an unknown word does NOT become a lesson")
    check(learned() == before,
          "...and nothing else is learned from it either")
    check("slots filled" in out or "Rooms" in out or "room" in out.lower(),
          "the retry RUNS -- the player gets the look they asked for")

    # Every single-word command in the park's real damage list, same shape.
    for junk, answer in (("chinchilla", "look"), ("bonds", "l"),
                         ("treasures", "out"), ("remember", "help"),
                         ("release", "pet")):
        run(save, junk)
        run(save, answer)
        check(junk not in learned(),
              f"'{junk}' then '{answer}' teaches nothing")

    # ── deliberate teaching still works, both ways ───────────────────────
    # 1. saying yes to the game's OWN guess. The game proposed it, so a yes
    #    is unambiguous -- this is the path that must survive.
    out = run(save, "pett the cat")
    check("pet" in out.lower(),
          "a near-miss still offers its guess")
    run(save, "yes")
    check(learned().get("pett") == "pet",
          "'yes' to the game's own suggestion still teaches")

    # 2. answering with the suggested word itself, which is equally explicit.
    run(save, "convirt")
    run(save, "convert")
    check(learned().get("convirt") == "convert",
          "answering with the word the game suggested still teaches")

    # ── structural words stay unteachable by every route ─────────────────
    run(save, "the")
    run(save, "out")
    check("the" not in learned(),
          "'the' is never learned, whatever the answer looks like")

    print()
    if _failures:
        print(f"FAILED: {len(_failures)}: {_failures}")
        return 1
    print("ALL CHECKS PASSED -- a retry is a retry, not a lesson.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
