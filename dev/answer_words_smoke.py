"""answer_words_smoke - yes and no belong to the player too.

`answers.txt` existed and the words a player ADDED worked, but the loader did
`built_ins | your_file` -- a plain union -- so `yes = off` silently did nothing.
It was the last word file in the game that couldn't be edited, only extended,
which meant it was also the only one that couldn't be translated: translating is
turning the English word off and adding your own, and you can't turn anything
off through a union.

THE TRAP THIS FILE GUARDS (see tff_vocab.ANSWER_OFF_TARGETS): 'no' is a real
right-hand side here -- `nuh uh = no` teaches a no-word -- and 'no' is also one
of the general OFF_TARGETS. Read this file with the generic off-list and every
single no-word line reads as "delete this word", wiping the whole no-list. So
'no' is excluded from the off-words for this file only, while `no = off` still
turns off the word "no" itself.

Verified to FAIL on the pre-change code: `yes = off` was ignored, and the
generic-off-list version wipes the no-list.

Run from project root:   python dev/answer_words_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine  # noqa: E402
import tff_play as t  # noqa: E402
import tff_play_core

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_engine.load_announcements(tff_engine.TEXT_DIR)
    tff_play_core._content_loaded = True
    t._load_answer_words()                      # force the seed

    path = pathlib.Path(t.vocab_path()) / "answers.txt"

    def add(line):
        path.write_text(path.read_text(encoding="utf-8") + "\n" + line + "\n",
                        encoding="utf-8")

    # -- 1. the shipped words are real lines, and they work -------------------
    print("\nthe shipped yes/no words")
    raw = path.read_text(encoding="utf-8")
    check("yes = yes" in raw and "nope = no" in raw,
          "shipped words are real editable lines")
    check("yes" in t._affirm_words() and "aye" in t._affirm_words(),
          "yes-words resolve")
    check("no" in t._deny_words() and "nuh uh" in t._deny_words(),
          "no-words resolve")

    # -- 2. THE TRAP: a no-word line must not read as a deletion --------------
    # If this breaks, every 'x = no' line silently deletes instead of teaching,
    # and the whole no-list evaporates. That failure is invisible from outside:
    # 'no' simply stops being understood.
    print("\nthe 'no' trap")
    before = set(t._deny_words())
    add("not a chance = no")
    after = t._deny_words()
    check("not a chance" in after, "'not a chance = no' TEACHES a no-word",
          sorted(after)[:4])
    check(before <= after,
          "and teaching one deletes nothing else",
          sorted(before - after))

    # -- 3. a word you turn OFF actually goes off ----------------------------
    print("\nturning a word off")
    add("aye = off")
    check("yes" in t._affirm_words() and "aye" not in t._affirm_words(),
          "'aye = off' removes it", "aye" in t._affirm_words())
    check("yes" in t._affirm_words(), "and leaves the others alone")
    add("nada = off")
    check(t._deny_words() and "nada" not in t._deny_words(),
          "'nada = off' removes a no-word too")

    # -- 4. turning off the word 'no' itself ---------------------------------
    # The one that reads like a contradiction: the WORD is 'no', the TARGET is
    # 'off'. Must remove it, not be mistaken for teaching.
    print("\nturning off the word 'no' itself")
    add("no = off")
    check("nope" in t._deny_words() and "no" not in t._deny_words(),
          "'no = off' turns off the word 'no'")
    check("nope" in t._deny_words(), "the other no-words survive")

    # -- 5. a full translation ------------------------------------------------
    print("\ntranslation (turn the English words off, add your own)")
    for w in ("yes", "yep", "yeah", "yup", "y", "correct", "right", "sure",
              "ok", "okay", "exactly"):
        add(f"{w} = off")
    add("oui = yes")
    aff = t._affirm_words()
    check("oui" in aff, "'oui = yes' works", sorted(aff)[:5])
    check("yes" not in aff and "okay" not in aff,
          "and the English yes-words are genuinely gone", sorted(aff))

    # -- 6. a word can move sides --------------------------------------------
    print("\nrepointing a word")
    add("nope = yes")
    check("nope" in t._affirm_words() and "nope" not in t._deny_words(),
          "'nope = yes' moves it from no to yes")

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        sys.exit(1)
    print("ALL PASS -- yes and no belong to the player.")


if __name__ == "__main__":
    main()
