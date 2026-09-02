"""Smoke test: the extra words you can put in front of a room's name are yours.

A room called 'Indoor 1' is found by all of these:

    move Pebble to Indoor 1
    move Pebble to the indoor room Indoor 1
    move Pebble to the room Indoor 1

because a short list of qualifiers is stepped over when the plain name doesn't
match. It exists mostly because the AI keeper over-explains which room it
means, but a person types this way too -- and until now the list was English
words in the source, so in another language that whole tolerance simply did
not exist.

Pinned here:
  1. the shipped qualifiers are stepped over
  2. LONGEST FIRST -- 'the indoor room' must be tried before 'the', or the
     longer phrase never matches and what's left is still not a room
  3. a phrase you add works the same
  4. a shipped one you turn off stops being stepped over
  5. a room whose REAL name starts with one of these words is still found as
     itself, in the actual game, not just in the helper

Check 5 is the one that matters most and the one a unit-level test would miss:
the stripping is only reached AFTER an exact name match fails, so a room
genuinely called 'The Room Upstairs' must resolve to itself. Testing the
helper alone would show it stripping happily and prove nothing.

Run from the project root:   python dev/room_wordiness_smoke.py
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


def add(path, line):
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n" + line + "\n")
    C._ROOM_WORDINESS_CACHE["mtime"] = None


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="wordiness-"))
    C.set_vocab_dir(tmp)
    path = tmp / "room_wordiness.txt"

    C._load_room_qualifiers()
    check(path.exists(), "room_wordiness.txt is created on first use")

    print("\n  the shipped qualifiers are stepped over:")
    check(C._strip_room_qualifier("the indoor room indoor 1") == "indoor 1",
          "'the indoor room Indoor 1' -> 'indoor 1'")
    check(C._strip_room_qualifier("the room indoor 1") == "indoor 1",
          "'the room Indoor 1' -> 'indoor 1'")

    print("\n  longest first, which is the whole ordering rule:")
    quals = C._load_room_qualifiers()
    check(list(quals) == sorted(quals, key=len, reverse=True),
          "the list really is ordered longest-first")

    print("\n  a phrase you add works the same:")
    add(path, "das zimmer")
    check(C._strip_room_qualifier("das zimmer indoor 1") == "indoor 1",
          "'das zimmer Indoor 1' -> 'indoor 1'")

    print("\n  and one you turn off stops being stepped over:")
    add(path, "outdoor = off")
    check("the room" in C._load_room_qualifiers()
          and "outdoor" not in C._load_room_qualifiers(),
          "'outdoor' has left the list")
    check("the room" in C._load_room_qualifiers(),
          "...and the others are untouched (control)")

    print("\n  a room whose real name starts with one of these is still found:")
    save = str(tmp / "park.json")
    # 'dig' caps at 100 per command and the materials come up at random, so
    # one big dig is not enough to guarantee a room. Repeat until the build
    # actually succeeds rather than assuming -- an unbuilt room would make the
    # real check below fail for a reason that has nothing to do with wordiness.
    for _ in range(30):
        tff_play.command(save, "dig 100")
        if "can't build" not in tff_play.command(save, "build indoor").lower():
            break
    r = tff_play.command(save, "rename Indoor 1 to The Room Upstairs")
    check("upstairs" in r.lower(), "the room was renamed (control)")
    r = " ".join(tff_play.command(save, "look The Room Upstairs").split())
    check("upstairs" in r.lower()
          and not r.lower().startswith(("i don", "i couldn")),
          "'look The Room Upstairs' finds the room, not nothing")

    C.set_vocab_dir(None)

    print()
    if _failures:
        print("%d FAILED:" % len(_failures))
        for f in _failures:
            print("  " + f)
        return 1
    print("room-wordiness smoke: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
