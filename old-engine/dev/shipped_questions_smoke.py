"""Smoke test: the game's own ways of asking are in the file too, not just yours.

park_words/questions.txt has always said "your whole phrase = a command", and
it worked -- for phrases a player ADDED. The forty-odd ways of asking the game
already knew ('what can i build', 'what animals can i adopt', 'room types')
were six patterns in code. So the file was half a file: you could add to it,
never see what was already there, and never change or remove any of it.

That is the wrong half to be missing. 'What can I build' is exactly the sort of
phrase somebody wants to reword, or translate, or turn off because it collides
with something they have named.

They are now seeded into questions.txt as real editable lines, and the code
patterns are GONE rather than kept as a fallback -- a fallback would quietly
overrule 'what can i build = off', leaving a file that appears to do nothing
with no way to find out why.

Pinned here:
  1. the shipped questions still answer (control -- and the whole point)
  2. they are visible in the file, as lines you could edit
  3. turning one off actually stops it being recognised
  4. ...without disturbing the others (control)
  5. a phrase you add is recognised
  6. the singular forms still work ('what critter can i get')

Check 6 is there because expanding six patterns into plain lines is exactly
where a narrowing hides: the old pattern accepted 'animal' and 'critter' as
well as their plurals, and a first draft of the list dropped them silently.

Run from the project root:   python dev/shipped_questions_smoke.py
Builds its own park and vocabulary in a temp dir. Exit 0 = clean.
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


def reload_questions():
    """Drop the cache so a just-written file is re-read.

    The cache keys on the file's modified time, and a test can rewrite a file
    twice inside one clock tick -- so without this a change would be read as
    "nothing has happened" and the test would pass on stale data.
    """
    tff_play._QUESTIONS_CACHE["mtime"] = None
    tff_play._QUESTIONS_CACHE["data"] = None


def recognised(phrase):
    return tff_play._load_question_map().get(phrase.strip().lower())


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="shippedq-"))
    tff_play_core.set_vocab_dir(tmp)
    save = str(tmp / "park.json")
    tff_play.command(save, "dig 10")
    qpath = tmp / "questions.txt"

    print("  the shipped questions answer:")
    for q in ("what can i build", "what animals can i adopt",
              "what meters are there", "room types"):
        reply = " ".join(tff_play.command(save, q).split())
        check(bool(reply) and not reply.lower().startswith(("i don", "i couldn")),
              "'%s' is answered" % q)

    check(qpath.exists(), "questions.txt exists")
    body = qpath.read_text(encoding="utf-8")
    check("what can i build = list room types" in body,
          "...and the shipped questions are visible in it, as editable lines")

    print("\n  the singular forms survived the move:")
    check(recognised("what critter can i get") == "list species",
          "'what critter can i get' still recognised")
    check(recognised("what animal can i have") == "list species",
          "'what animal can i have' still recognised")

    print("\n  turning one off really turns it off:")
    with open(qpath, "a", encoding="utf-8") as fh:
        fh.write("\nwhat can i build = off\n")
    reload_questions()
    check(recognised("what can i adopt") == "list species"
          and recognised("what can i build") is None,
          "the turned-off question is no longer recognised -- while the ones "
          "beside it still are"),
    check(recognised("what can i adopt") == "list species",
          "...and the others are untouched (control)")

    print("\n  and one you add is yours:")
    with open(qpath, "a", encoding="utf-8") as fh:
        fh.write("\nwhats about = list species\n")
    reload_questions()
    check(recognised("whats about") == "list species",
          "a phrase you add is recognised")

    tff_play_core.set_vocab_dir(None)

    print()
    if _failures:
        print("%d FAILED:" % len(_failures))
        for f in _failures:
            print("  " + f)
        return 1
    print("shipped-questions smoke: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
