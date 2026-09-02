"""Smoke test: the words meaning "show me the whole park" are in views.txt.

'list rooms', 'list park', 'list overview' all give the compact one-line-per-
room scan. Those words were an inline tuple in tff_play -- a duplicate of the
'rooms' view, which already routed to the same function.

They sat on the backlog with the note "belongs in views.txt, but 'park'
collides with looking.txt", because 'park' is a looking word too and moving it
looked like it might break 'look at the park'.

It was not a collision. The park IS its rooms: 'look park' and 'list park'
produced the same scan before either word was in a file, so one word meaning
the same thing to two verbs is the right answer, not a problem. Confirmed by
running both and comparing, and by the repo owner, whose game it is.

Pinned here:
  1. every phrasing still gives the room scan
  2. bare 'list' still does (it is the one case that stayed in code)
  3. 'look park' still works -- the other verb, the supposed collision
  4. 'list the park' now works too, which it never did before the move
  5. turning a word off in views.txt really stops it, proving these are
     file-driven now rather than still hardcoded somewhere

Check 5 is the one that would catch a fake move -- words copied into a file
while the code still answers from its own list would pass 1 to 4 happily.

Run from the project root:   python dev/list_park_words_smoke.py
Builds its own park in a temp dir. Exit 0 = clean.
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
import tff_play_core as C  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="listpark-"))
    C.set_vocab_dir(tmp)
    save = str(tmp / "park.json")

    # Dig until the build actually succeeds -- materials come up at random and
    # 'dig' caps at 100, so assuming one dig is enough makes this fail for
    # reasons that have nothing to do with the words being tested.
    built = False
    for _ in range(30):
        tff_play.command(save, "dig 100")
        if "can't build" not in tff_play.command(save, "build indoor").lower():
            built = True
            break
    check(built, "a room was built (control)")
    tff_play.command(save, "adopt cat")

    def scan(cmd):
        return " ".join(tff_play.command(save, cmd).split())

    print("\n  every way of asking gives the room scan:")
    for cmd in ("list", "list rooms", "list room", "list park",
                "list overview", "list creature park"):
        check(scan(cmd).lower().startswith("rooms"), "'%s'" % cmd)

    print("\n  the other verb is untouched (the supposed collision):")
    check(scan("look park").lower().startswith("rooms"),
          "'look park' still gives the park")

    print("\n  and one that never worked before:")
    check(scan("list the park").lower().startswith("rooms"),
          "'list the park' works now that the words are matched after 'the'")

    print("\n  they really come from the file:")
    # Proved with 'overview', NOT with 'park'. The park is also a PLACE, so
    # 'list park' keeps working through the place resolver even with the view
    # word switched off -- which is correct, and makes 'park' useless for
    # showing where the words come from. An earlier version of this check used
    # it and failed while nothing was wrong.
    views = tmp / "views.txt"
    with open(views, "a", encoding="utf-8") as fh:
        fh.write("\noverview = off\n")
    check(bool(scan("list overview").strip())
          and not scan("list overview").lower().startswith("rooms"),
          "'overview = off' in views.txt really stops it -- so this is "
          "file-driven, not still hardcoded")
    check(scan("list rooms").lower().startswith("rooms"),
          "...and the others are untouched (control)")
    check(scan("list park").lower().startswith("rooms"),
          "...and 'park' still works, because it is a place as well as a word")

    C.set_vocab_dir(None)

    print()
    if _failures:
        print("%d FAILED:" % len(_failures))
        for f in _failures:
            print("  " + f)
        return 1
    print("list-park-words smoke: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
