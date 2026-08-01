"""Guard: a room name INSIDE a phrase is a place, not the thing you asked about.

`_resolve_room` matches a room name buried anywhere in a phrase, on purpose --
'care for Juna and Otiscuit in Indoor 1' needs exactly that. But `look` and
`list` carry a FILTER, and both of them resolved the whole phrase to the room
and threw the filter away without a word:

    look cats here        -> the whole room
    look brownies here    -> the whole room, character for character identical
    list cats in Indoor 1 -> the whole room

Identical output for two different questions is the worst shape a wrong answer
can take: nothing tells you that you weren't answered, so you read the reply as
the truth about your cats.

What made it genuinely confusing from outside is that the same words worked
when you TENDED them -- `care for the cats here` has always said "Cared for all
the cats in Indoor 1" -- because care asks the group engine and look didn't.
The group engine was right the whole time: `_resolve_collective('cats in
Indoor 1')` returns 'all the cats in Indoor 1' with exactly the two cats in it.
Nobody ever asked it.

So the room branch now fires only when the phrase NAMES the room and nothing
else, and falls back to the room if the rest turns out not to be a group --
every phrasing that used to reach a room still reaches it.

Run from the project root:   python dev/room_filter_scope_smoke.py
Builds its own park in a temp file. Exit 0 = clean.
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

import tff_play as t  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def main():
    save = str(pathlib.Path(tempfile.mkdtemp()) / "park.json")

    def r(cmd):
        return " ".join(str(t.command(save, cmd, who="Tester") or "").split())

    for _ in range(30):
        r("dig 100")
    r("build indoor")
    for _ in range(6):
        r("expand Indoor 1")
    r("adopt cat")
    r("adopt brownie")           # a MIXED room -- the filter has to matter
    r("go Indoor 1")

    # ── the filter is honoured, and standing in the room counts ──────────
    cats = r("look cats here")
    brownies = r("look brownies here")
    check(cats != brownies,
          "'look cats here' and 'look brownies here' differ at all")
    check("cats" in cats.lower() and "2" in cats,
          "'look cats here' answers about the cats")
    check("brownies" in brownies.lower(),
          "'look brownies here' answers about the brownies")

    # ── and by the spelled-out phrasing, which had the same bug ──────────
    named = r("list cats in Indoor 1")
    check(named != r("list brownies in Indoor 1"),
          "'list cats in Indoor 1' is not the same as 'list brownies in ...'")
    check("cats" in named.lower(),
          "the spelled-out form filters too")

    # ── nothing that used to reach a room stops reaching it ──────────────
    whole = r("look at Indoor 1")
    check("4 of 10" in whole or "slots filled" in whole,
          "'look at Indoor 1' still describes the whole room")
    check("slots filled" in r("look here"),
          "'look here' still describes the room you're in")
    check("slots filled" in r("look"),
          "a bare 'look' still describes the room you're in")
    check("4 of" in r("list Indoor 1"),
          "'list Indoor 1' still lists every resident")
    check("4 of" in r("list all in Indoor 1"),
          "'list all in Indoor 1' still means everyone")
    check("4 of" in r("list here"),
          "'list here' still means everyone in this room")

    # A room whose name is several words, reached without the article -- the
    # narrowing compares through _name_key, so this must still count as
    # naming the room rather than being read as a filter on it.
    r("rename Indoor 1 to the cat house")
    check("slots filled" in r("look at cat house"),
          "an article-less multi-word room name still names the room")
    check("slots filled" in r("look the cat house"),
          "...and so does the full name")
    check("cats" in r("look cats in the cat house").lower(),
          "a filter still scopes to a multi-word room")

    # A phrase that is neither a group nor only a room falls back to the room
    # rather than refusing.
    check(bool(r("look at the cat house please")),
          "a phrase with filler still answers")

    print()
    if _failures:
        print(f"FAILED: {len(_failures)}: {_failures}")
        return 1
    print("ALL CHECKS PASSED -- a room in a phrase is a place, not the subject.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
