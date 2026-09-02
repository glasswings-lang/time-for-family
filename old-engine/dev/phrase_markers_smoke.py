"""Smoke test: one readable line can stand for a whole family of questions.

'what animals are there in the nook' was recognised by a regex in tff_play.
Between it and its sibling they covered about 1,280 phrasings -- every
combination of what/whats/who, nine words for animals, are/is/'s, there,
live/living/lives. A player could not see any of it, reword it, or translate
it, and writing all 1,280 into a text file would have produced a file nobody
could read. That is why this one earned a small syntax rather than a list.

park_words/phrasings.txt now understands two markers:

    the word          must be there
    [the word]        may be there
    this|or|that      must be there, any one of them
    [this|or|that]    may be there, any one of them

and the whole family fits on eight lines.

Pinned here:
  1. every shape the old patterns handled still works
  2. a plain phrase with no markers behaves exactly as before (control)
  3. an ordinary command is untouched (control)
  4. a line a PLAYER writes with markers works the same as a shipped one
  5. an empty phrase matches nothing, rather than everything

Check 5 looks paranoid and is not: a phrase that compiles to "match anything"
would rewrite every command typed into the game, and a blank line in a
hand-edited file is the most ordinary mistake there is.

Run from the project root:   python dev/phrase_markers_smoke.py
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

import tff_play  # noqa: E402
import tff_play_core  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="markers-"))
    tff_play_core.set_vocab_dir(tmp)
    n = tff_play._normalize_input

    print("  every shape the old patterns handled:")
    for text, want in (
            ("what animals are there in the nook", "look the nook"),
            ("whats in the nook", "look the nook"),
            ("who lives in the nook", "look the nook"),
            ("what's living in the nook", "look the nook"),
            ("what species are in the nook", "look the nook"),
            ("what critters are there in the nook", "look the nook"),
            ("what can i adopt into the nook", "accepts the nook"),
            ("what animals can live in the nook", "accepts the nook"),
            ("who could stay inside the nook", "accepts the nook"),
    ):
        check(n(text) == want, "'%s' -> %s" % (text, want))

    print("\n  and nothing else moved (controls):")
    check(n("where is Pebble") == "look Pebble",
          "a plain phrasing with no markers still rewrites")
    check(n("pet the grey cat") == "pet the grey cat",
          "an ordinary command is untouched")

    print("\n  a line you write yourself works the same:")
    path = tmp / "phrasings.txt"
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\nhows [the] [poor] wee|little in = look\n")
    check(n("hows the poor wee in the nook") == "look the nook",
          "a player's marked-up line rewrites")
    check(n("hows little in the nook") == "look the nook",
          "...with the optional words left out")

    print("\n  an empty phrase matches nothing, not everything:")
    pat = tff_play._phrase_pattern("   ")
    import re
    check(isinstance(pat, str)
          and re.compile(pat).match("pet the grey cat") is None,
          "a blank line cannot rewrite every command")

    tff_play_core.set_vocab_dir(None)

    print()
    if _failures:
        print("%d FAILED:" % len(_failures))
        for f in _failures:
            print("  " + f)
        return 1
    print("phrase-markers smoke: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
