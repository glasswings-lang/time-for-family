"""A name of several words pluralises the RIGHT word.

From the keeper's dig report, a hundred digs at a time, for months:

    Dug 100 times and found: ... 3 bell on a strings, ... 3 toy mouses, ...

Two separate faults, both in `pluralize`:

1. **A name joined by a little word.** "bell on a string" took the -s on the
   last word because that was the only rule there was. The head is the noun:
   *bells* on a string. The existing "already ends in s" guard caught "bundle
   of letters" and hid how narrow the rule underneath it was.

2. **The player's own plurals.txt never reached a compound name.** The lookup
   only ever tried the WHOLE name, so `mouse = mice` -- the example printed in
   that file's own header, under "add your own" -- did nothing for "toy mouse".
   The file was advertising a capability it did not have.

The joining words come from little_words.txt, the same list the parser steps
over, so this works in a translated park too. That is checked here rather than
assumed: the head rule is driven off the file, and turning the English word off
has to change the answer, or the file isn't really the source.

Run from project root:   python dev/plural_heads_smoke.py
Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine
    import tff_vocab

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_plural_smoke_"))
    td = tmp / "text"
    shutil.copytree(ROOT / "assets" / "text", td)
    tff_engine.TEXT_DIR = td
    words = td / "park_words"
    words.mkdir(parents=True, exist_ok=True)

    def plural(name, n=3):
        return tff_engine.pluralize(name, n)

    print("the names that were wrong in the real dig report\n")
    check(plural("bell on a string") == "bells on a string",
          "'bell on a string' -> 'bells on a string'",
          plural("bell on a string"))
    check(plural("pebble with a hole through it")
          == "pebbles with a hole through it",
          "'pebble with a hole through it' keeps its tail",
          plural("pebble with a hole through it"))
    check(plural("pressed flower in wax paper")
          == "pressed flowers in wax paper",
          "'pressed flower in wax paper' -> flowers, not papers",
          plural("pressed flower in wax paper"))
    check(plural("toy mouse") == "toy mice",
          "'toy mouse' -> 'toy mice', via the shipped irregular",
          plural("toy mouse"))

    print("\nand the ones that were already right stay right")
    check(plural("bundle of letters") == "bundle of letters",
          "a name already saying 'more than one' is left alone",
          plural("bundle of letters"))
    check(plural("jar of buttons") == "jar of buttons",
          "so is 'jar of buttons'", plural("jar of buttons"))
    check(plural("glass") == "glasses",
          "a single word ending in s still takes -es", plural("glass"))
    check(plural("moss-covered stone") == "moss-covered stones",
          "a compound with no joining word still takes its tail",
          plural("moss-covered stone"))
    check(plural("leaf") == "leaves",
          "the shipped irregulars still work whole", plural("leaf"))
    check(plural("bell on a string", 1) == "bell on a string",
          "one of a thing is never pluralised at all",
          plural("bell on a string", 1))

    print("\nthe head rule really is driven by little_words.txt")
    # A word the game has never heard of, added by hand. If the joining words
    # come from the file, this starts working with no code changed -- which is
    # the whole claim, and is what a park playing in another language depends
    # on. Asserting the new behaviour alone would pass just as happily on a
    # hard-coded list of English prepositions, which is the thing being avoided.
    lw = words / "little_words.txt"
    base = lw.read_text(encoding="utf-8") if lw.exists() else ""
    before = plural("hat yonder pole")
    lw.write_text(base + "\nyonder\n", encoding="utf-8")
    after = plural("hat yonder pole")
    check(before == "hat yonder poles" and after == "hats yonder pole",
          "a joining word invented in the file moves the -s to the head, "
          "with nothing recompiled", f"{before!r} -> {after!r}")

    print("\nthe player's own plurals.txt still wins outright")
    (words / "plurals.txt").write_text(
        "bell on a string = a whole peal of bells\nmouse = meeces\n",
        encoding="utf-8")
    tff_vocab._PLURALS_CACHE = {"mtime": None, "data": None}
    check(plural("bell on a string") == "a whole peal of bells",
          "a whole-name entry beats the head rule",
          plural("bell on a string"))
    check(plural("toy mouse") == "toy meeces",
          "and the player's word for the last one beats the shipped irregular",
          plural("toy mouse"))

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All plural-head checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
