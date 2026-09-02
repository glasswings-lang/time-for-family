"""Smoke test: the words that mean "take this one away" are yours too.

Every word file in park_words/ lets you remove something the game ships with:

    yard = off

The words allowed on the right of that -- off, none, remove, delete, x, -, no
-- were a frozenset in tff_vocab. So the one piece of vocabulary that makes
every OTHER piece editable was itself not editable, and a player working in
another language had to reach for an English word to say "remove this".

It was left on the backlog with a note rather than done, because it has an
obvious trap: turn off "off" and there may be no way to turn anything off
again, from inside the game, ever. The rule that resolves it is the repo
owner's: you can remove any of them AS LONG AS ONE IS LEFT.

Pinned here:
  1. the shipped words are there and work (control)
  2. a word you add works as a removal everywhere else
  3. you can turn off "off" itself -- using another one to do it
  4. removing ALL of them keeps the shipped set instead, so the door cannot
     be locked from the inside
  5. the bootstrap: a line in THIS file is read using the shipped words, so
     'off = none' is understood even while 'off' is being taken away

Check 4 is the whole reason this one waited. Check 5 is why it can work at
all: without it, the file's own removals would depend on a set the file is
currently changing.

Run from the project root:   python dev/turning_off_smoke.py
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

import tff_vocab as V  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def add(path, line):
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n" + line + "\n")


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="turningoff-"))
    path = tmp / "turning_off.txt"

    words = V.off_words(tmp)
    check(path.exists(), "the file is created on first use")
    check({"off", "none", "remove"} <= set(words),
          "the shipped words are there (control)")

    print("\n  a word you add is a removal word:")
    add(path, "weg")
    check("weg" in V.off_words(tmp), "'weg' now counts as 'take this away'")
    # and it really works in another file, which is the point of it existing
    emotes = tmp / "emotes.txt"
    V.emote_words(tmp)
    add(emotes, "yawn = weg")
    check(V.emote_words(tmp) and "yawn" not in V.emote_words(tmp),
          "...and 'yawn = weg' removes a shipped emote")

    print("\n  you can turn off 'off' itself:")
    add(path, "off = none")
    words = V.off_words(tmp)
    check("none" in words and "off" not in words, "'off' is gone")
    check("none" in words and "remove" in words,
          "...and the others are still there to work with (control)")

    print("\n  but you cannot lock yourself out:")
    for w in sorted(set(words)):
        add(path, "%s = none" % w)
    words = V.off_words(tmp)
    check(bool(words), "removing every last one leaves something behind")
    check("off" in words,
          "...specifically the words the game ships with, so there is a way back")

    print("\n  the bootstrap holds:")
    tmp2 = pathlib.Path(tempfile.mkdtemp(prefix="turningoff2-"))
    V.off_words(tmp2)
    add(tmp2 / "turning_off.txt", "off = none")
    check("none" in V.off_words(tmp2) and "off" not in V.off_words(tmp2),
          "a line here is read using the shipped words, so 'off = none' "
          "is understood while 'off' is being removed")

    print()
    if _failures:
        print("%d FAILED:" % len(_failures))
        for f in _failures:
            print("  " + f)
        return 1
    print("turning-off smoke: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
