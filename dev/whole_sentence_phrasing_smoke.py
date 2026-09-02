"""whole_sentence_phrasing_smoke - a short rule must not eat a long sentence.

park_words/phrasings.txt has TWO readers, and that is the whole reason this
file exists:

    tff_phrases.load / rewrite        matches the WHOLE line, understands
                                      <creature>, and checks the slot
    tff_play._load_phrasing_rewrites  matches the FRONT of a line, has its own
                                      [a|b] marker syntax, and cannot see slots

The prefix one runs FIRST, inside `_normalize_input`. So before 2026-08-31, a
short rule silently bit the head off a longer sentence: with

    how is everyone = look

in the file, typing `how is everyone doing` was rewritten to `look doing`, and
the park answered

    "I couldn't tell what 'doing' means. Did you mean dog?"

-- which is a WORSE reply than the plain refusal it replaced, and exactly the
failure shape this project fears most: the keeper edits a word file, the park
does something baffling, and the reasonable conclusion is that word files are
broken. Verified against the pre-fix code: it produced the 'dog' line.

The fix is not a third parser. `_whole_line_phrasings()` is a list of lines the
prefix pass keeps its hands off, so the whole-line reader gets them intact.

WHAT THIS PINS, and why each half is here:

  1. A hand-added SHORT rule still works on its own.       (the feature)
  2. A LONGER sentence starting with those same words is   (the bug)
     answered, not mangled.
  3. A rule that SHOULD rewrite a head still does -- one   (the thing the fix
     word in front of a longer command.                     could have broken)

Check 2 is deliberately not "the word 'dog' is absent". An absence is equally
true of a crash or an empty reply. It asserts what the park SAYS instead, in
the same expression.

Run from project root:   python dev/whole_sentence_phrasing_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_UD = _sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def _fresh_park(tag):
    """A brand-new park, and a park_words dir seeded by opening it.

    A park per turn on purpose: running several turns against one park is how
    an earlier session convinced itself three of four rules fired when the
    session was carrying state between them.
    """
    d = pathlib.Path(tempfile.mkdtemp(prefix="tff_wsp_%s_" % tag))
    save = str(d / "p.json")
    t.command(save, "look")
    return save


def _phrasings_path():
    return pathlib.Path(_UD) / "text" / "park_words" / "phrasings.txt"


def _add_rule(line):
    """Add a line to phrasings.txt the way a keeper would -- by hand."""
    p = _phrasings_path()
    text = p.read_text(encoding="utf-8")
    if line not in text:
        p.write_text(text + "\n" + line + "\n", encoding="utf-8")


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)

    # Seed the word files, then add the rule that used to be a foot-gun.
    _fresh_park("seed")
    _add_rule("how is everyone = look")

    save = _fresh_park("short")
    short = t.command(save, "how is everyone")
    check("Rooms" in short or "room" in short.lower(),
          "the short rule the keeper added still works", short[:120])

    save = _fresh_park("long")
    long_ = t.command(save, "how is everyone doing")
    # Positive assertion AND the absence, in ONE expression -- an absence on
    # its own is satisfied by a crash.
    check(("Rooms" in long_ or "room" in long_.lower())
          and "did you mean" not in long_.lower(),
          "a longer sentence starting the same way is answered, not mangled",
          long_[:160])

    # The prefix rewrite is a FEATURE for one-word rules and must survive: a
    # rule's whole point is to rewrite the head of a longer command.
    save = _fresh_park("head")
    _add_rule("check = look")
    head = t.command(save, "check the park")
    check("room" in head.lower() or "Rooms" in head,
          "a one-word rule still rewrites the head of a longer command",
          head[:120])

    print()
    if _failures:
        print("FAILED: " + "; ".join(_failures))
        return 1
    print("A short rule no longer eats a long sentence, and heads still rewrite.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
