"""_sources - which files a source-reading smoke should read. One place.

Not a test. A helper, like `_sandbox`, and it exists for the same reason that
one does: **the fix for the same thing written in six places is one shared
call, not six copies drifting apart.**

WHAT WENT WRONG (2026-08-26)
----------------------------
Six smokes work by reading the text layer's source and counting something.
Each held its own hand-written list of filenames. On one day, six modules were
split out of `tff_play.py`, and every one of those lists went stale at once:

  * `raw_phrase_smoke`          "improved" 10 -> 7   (fake; still 10)
  * `verb_leak_smoke`           "improved"  2 -> 1   (fake; still 2 -- and it
                                                      had already been lowered
                                                      and committed)
  * `hardcoded_sentences_smoke` "improved" 71 -> 43  (fake; still 71)
  * `announcement_registry_smoke` reported nothing wrong at all, while quietly
    no longer covering nine of the ten modules that speak to a player
  * `ratchet_numbers_smoke` read only CLAUDE.md, and would have gone silent the
    moment the ratchet numbers moved into docs/

Not one of them said a word. Nobody edited a smoke. The numbers simply got
better, which reads as progress, and two of them were nearly locked in.

Converting each to a `glob` fixed that instance -- but left six copies of the
same glob PATTERN, four of them assuming a module is called `tff_play*`. Rename
one bucket and all four go blind again, together, in silence.

THE PART THAT MAKES IT SAFE
---------------------------
Globbing is not enough on its own, because a glob that matches nothing still
returns cleanly and every caller reports a lovely empty result.

So each function here **refuses to return a suspiciously small answer.** If the
pattern stops matching -- a renamed module, a moved directory, a typo -- it
raises, and every smoke that uses it fails loudly on the spot. A checker that
has lost sight of its subject should crash, not congratulate you.

The floors are deliberately well below today's real counts. They are not
ratchets and must not be tightened to today's number; they exist to catch
"the glob broke", not "somebody added a module".
"""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Well below the real counts (10 / 14 / 27 as of 2026-08-26). A floor is here
# to catch a glob that has stopped matching, not to police how many modules
# exist. Raising one to today's count would turn a safety net into a chore.
_MIN_TEXT_LAYER = 6
_MIN_SPEAKING = 8
_MIN_MODULES = 15


def _checked(paths, floor, what, pattern):
    paths = sorted(set(paths))
    if len(paths) < floor:
        raise AssertionError(
            "dev/_sources.%s found only %d file(s) with %s -- expected at least "
            "%d. The pattern has probably stopped matching (a module renamed, a "
            "directory moved). FIX THE PATTERN. Do not lower the floor: a smoke "
            "reading an empty set reports no problems, which is exactly how "
            "three ratchets in this project reported improvements that had not "
            "happened." % (what, len(paths), pattern, floor))
    return paths


def text_layer():
    """Every module a player's typed line can travel through.

    What `raw_phrase_smoke`, `verb_leak_smoke` and friends are actually about.
    """
    return _checked(ROOT.glob("tff_play*.py"), _MIN_TEXT_LAYER,
                    "text_layer", "tff_play*.py")


def speaking():
    """Every module that can say something to a player.

    The text layer plus the ones that talk to you from outside a turn: the
    server, the carer's suggestions, the nickname layer, the client.

    Built ON TOP of text_layer() rather than re-globbing, and that is
    load-bearing. The first version globbed again and padded the result with
    four fixed filenames -- so when six buckets were renamed as a test, this
    function still returned nine files, cleared its own floor, and the smoke
    using it passed while covering almost none of the game. The two functions
    that leaned on text_layer() failed loudly at the same moment.

    A padded count hides a broken pattern. Derive, don't re-derive.
    """
    extra = [ROOT / n for n in ("tff_server.py", "tff_carer.py",
                                "tff_aliases.py", "tff_client.py")]
    return _checked(text_layer() + [p for p in extra if p.exists()],
                    _MIN_SPEAKING, "speaking", "text_layer() + the four talkers")




def all_modules():
    """Every module in the project, for the checks that must miss nothing."""
    return _checked(list(ROOT.glob("tff_*.py")) + list(ROOT.glob("tff_*.pyw")),
                    _MIN_MODULES, "all_modules", "tff_*.py / tff_*.pyw")


def docs():
    """CLAUDE.md and every document under docs/.

    For checks that read what is WRITTEN about the code. Kept here because the
    ratchet-numbers smoke went blind the same way when CLAUDE.md was cut down
    and its numbers moved into docs/TESTING.md.
    """
    found = [ROOT / "CLAUDE.md"] + list(ROOT.glob("docs/**/*.md"))
    return _checked([p for p in found if p.exists()], 5, "docs",
                    "CLAUDE.md + docs/**/*.md")
