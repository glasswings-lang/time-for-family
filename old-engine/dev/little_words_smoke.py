"""Smoke test: the little words the parser steps over are yours to change.

'pet the grey cat' and 'pet grey cat' mean the same thing because 'the' is on
a list the parser peels off the front of an object phrase. Same for 'move
Mittens INTO the pond' and 'look AT the memorial'.

That list -- articles, common prepositions, possessives, twenty-five words --
was a frozenset in tff_vocab. Which meant the game could only ever be played
in English: nobody could add the articles of another language, and nobody
could turn off a shipped word that collided with something they had named a
room. It is the most basic vocabulary in the parser and it was the least
reachable.

It is now park_words/little_words.txt, seeded from the built-ins and file-is-
truth thereafter, like every other word file.

Pinned here:
  1. a word added to the file is peeled off the front of a phrase
  2. a shipped word turned off with 'word = off' stops being peeled
  3. the built-ins still work when the file is untouched (control)
  4. the file is actually created on first use, with the shipped words in it
  5. a room's own name still wins over a little word inside it
  6. the same for joining_words.txt -- the words that split "A to B"

Checks 1 and 2 are the ones that would have been impossible before. Check 3 is
the control: without it, a change that broke peeling entirely would make 2
pass for the wrong reason.

Run from the project root:   python dev/little_words_smoke.py
Builds its own vocabulary folder in a temp dir. Exit 0 = clean.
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

import tff_parse  # noqa: E402
import tff_play_core  # noqa: E402
import tff_vocab  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def head_of(text, words):
    """What the parser thinks the object actually is, once the little words at
    the front have been peeled."""
    p = tff_parse.parse(text, little_words=words)
    objs = p.get("objects") or []
    return objs[0]["head"] if objs else ""


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="littlewords-"))
    tff_play_core.set_vocab_dir(tmp)
    path = tmp / "little_words.txt"

    words = tff_vocab.little_words(tmp)
    check(path.exists(), "the file is created on first use")
    check("the" in path.read_text(encoding="utf-8"),
          "...with the shipped words in it, as editable lines")

    print("\n  the built-ins still work (control):")
    check(head_of("pet the grey cat", words) == "grey cat",
          "'the' is peeled off the front")
    check(head_of("look at the memorial", words) == "memorial",
          "so is a leading preposition")
    # 'move' takes TWO objects and splits on 'into', so the little word to
    # check there is the 'the' on the far side of the separator -- objects[0]
    # is Mittens, correctly. (An earlier version of this test asserted
    # otherwise and failed on working code.)
    two = tff_parse.parse("move Mittens into the pond", little_words=words)
    check([o["head"] for o in two["objects"]] == ["Mittens", "pond"],
          "...and both halves of a two-object command are peeled")

    print("\n  a word you add is yours:")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\nze\n")
    words = tff_vocab.little_words(tmp)
    check("ze" in words, "the added word is in the set")
    check(head_of("pet ze grey cat", words) == "grey cat",
          "...and the parser peels it, same as 'the'")

    print("\n  a word you turn off stops being peeled:")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\nup = off\n")
    words = tff_vocab.little_words(tmp)
    check("the" in words and "up" not in words,
          "the turned-off word has left the set")
    check(head_of("look up the hill", words).startswith("up"),
          "...and the parser keeps it as part of what you typed")
    check("the" in words,
          "turning one off did not disturb the others (control)")

    print("\n  and a room's own name still wins:")
    # 'the front yard' must survive as a name even though 'the' is a little
    # word -- the parser keeps the raw phrase alongside the peeled head.
    p = tff_parse.parse("look at the front yard", little_words=words)
    raw = (p.get("objects") or [{}])[0].get("raw", "")
    check("front yard" in raw,
          "the whole phrase is still available for name matching")

    print("\n  and the joining words are a file too:")
    jpath = tmp / "joining_words.txt"
    joins = tff_vocab.joining_words(tmp)
    check(jpath.exists(), "joining_words.txt is created on first use")
    p = tff_parse.parse("move Mittens to Indoor 1", joining_words=joins)
    check(p["separator"] == "to", "'to' still splits two objects (control)")

    with open(jpath, "a", encoding="utf-8") as fh:
        fh.write("\nnach\n")
    joins = tff_vocab.joining_words(tmp)
    p = tff_parse.parse("move Mittens nach Indoor 1", joining_words=joins)
    check(p["separator"] == "nach",
          "a joining word you add splits a command the same way")
    check([o["head"] for o in p["objects"]] == ["Mittens", "Indoor 1"],
          "...and both sides come out whole")

    with open(jpath, "a", encoding="utf-8") as fh:
        fh.write("\nonto = off\n")
    joins = tff_vocab.joining_words(tmp)
    check("to" in joins and "onto" not in joins,
          "a joining word you turn off is gone")
    check("to" in joins, "...and the others are untouched (control)")

    print("\n  and the 'let X live in Y' frame reads the same files:")
    import tff_play
    species, room = tff_play._letlive_split("let the mice live in the mouse house")
    check((species, room) == ("mice", "the mouse house"),
          "the shipped frame still splits species from room (control)")
    check(room.startswith("the "),
          "...keeping the room's article, so 'the mouse house' resolves")
    species, room = tff_play._letlive_split("let ze mice live in the mouse house")
    check(species == "mice",
          "an article added to little_words.txt is peeled here too")

    print("\n  and its own words are a file now, both directions:")
    frame = tmp / "living_frame.txt"
    tff_play._load_living_frame()
    check(frame.exists(), "living_frame.txt is created on first use")

    with open(frame, "a", encoding="utf-8") as fh:
        fh.write("\nlass = start\n")
    # Invalidate the cache where it LIVES. It moved from tff_play into
    # tff_play_core on 2026-08-31 with `_load_living_frame`, its only reader,
    # and is deliberately not re-exported upward -- a private mtime cache is
    # nobody else's business. Poking the defining module is also the durable
    # form: it keeps working wherever the reader moves next. (Same lesson as
    # dig_finds_smoke and tff_engine.do_dig.)
    tff_play_core._LIVING_FRAME_CACHE["mtime"] = None
    species, _ = tff_play._letlive_split("lass the mice live in the mouse house")
    check(species == "mice", "a start word you add begins the sentence")

    # The reason removal matters: a word the sentence steps over is a word a
    # room or creature cannot be found by inside that sentence. Turning it off
    # is how a player gets their name back -- the same shape as the Wisp
    # collision, one layer up, and until now there was no way out of it.
    with open(frame, "a", encoding="utf-8") as fh:
        fh.write("\nsome = off\n")
    tff_play_core._LIVING_FRAME_CACHE["mtime"] = None
    start, mid = tff_play._load_living_frame()
    check("let" in start and "some" not in start,
          "a word you turn off is no longer stepped over")
    check("let" in start and "live" in mid,
          "...and the rest of the frame is untouched (control)")

    tff_play_core.set_vocab_dir(None)

    print()
    if _failures:
        print("%d FAILED:" % len(_failures))
        for f in _failures:
            print("  " + f)
        return 1
    print("little-words smoke: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
