"""dig_finds_smoke - a treasure should not read like an acorn.

The five GUI-era dig messages (dig_item / dig_object / dig_treasure /
dig_nothing / dig_no_left) sat registered and unreachable in the orphan pile.
Triaging them turned up something better than "wire them up" or "delete them":
they were a SECOND set of messages for an event the text game already speaks,
two of them near-namesakes of the live ones. Wiring them up would have doubled
the wording, not restored anything.

But they were saying one thing the live ones had stopped saying. The batch
rewrite of `dig` counted every outcome into a single haul --

    Dug 3 times and found: 2 acorn, 1 lantern.

-- while `do_dig` was still handing back which kind each find was, and a
description for objects and treasures. The engine knew; the words threw it
away. Finding a treasure read exactly like finding an acorn.

This pins the recovery: the rare finds say what they are, the haul list comes
out of the words file and pluralises, and the five dead keys stay gone.

The dig outcome is scripted rather than rolled, so this is a test about words
and not about luck.

Run from the project root:   python dev/dig_finds_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_announcements as A  # noqa: E402
import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def scripted(events):
    """Replace the dice with a fixed run of outcomes, then hand back the real
    one. Each call pops the next event; when they run out, it digs up nothing."""
    def fake(state):
        return events.pop(0) if events else {"kind": "nothing"}
    return fake


def dig_saying(save, events, times):
    """Run `dig` with a scripted haul instead of a random one.

    The swap is on **tff_engine**, not on tff_play. It used to be
    `t.do_dig = ...`, which worked only because tff_play had bound its own copy
    of the engine function with `from tff_engine import do_dig`. When `dig`
    moved into tff_play_verbs on 2026-08-31 the call became
    `tff_engine.do_dig(...)` -- the form CLAUDE.md asks for, precisely so that
    everyone looks through the same door -- and patching tff_play stopped
    reaching it. Eight checks here went red and none of them was about digging.

    Swapping the module attribute is the durable form: it works from whichever
    bucket the caller happens to live in this month.
    """
    real = E.do_dig
    E.do_dig = scripted(list(events))
    try:
        return t.command(save, f"dig {times}")
    finally:
        E.do_dig = real


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_digs_")) / "p.json")
    t.command(save, "look")

    print("a treasure says it is a treasure, and says what it is")
    reply = dig_saying(save, [
        {"kind": "item", "tier": "common", "name": "acorn"},
        {"kind": "item", "tier": "common", "name": "acorn"},
        {"kind": "treasure", "name": "sea glass marble",
         "description": "Frosted green, worn smooth."},
        {"kind": "object", "name": "toy mouse",
         "description": "Nibbled at one ear."},
    ], 4)
    check("sea glass marble" in reply and "Frosted green" in reply,
          "the treasure is named, with what it is", reply)
    check("treasure" in reply.lower(),
          "and it is called a treasure, not just listed", reply)
    # Objects went quiet 2026-08-19. They are in the tally above and that is
    # all -- a line each made the report a second pass over the same haul, and
    # in a real 100-dig it was the same six openers every time -- reported by
    # The keeper as repetitive, on a report from its own park.
    check("toy mouse" in reply and "Nibbled" not in reply,
          "an object is counted in the haul and nothing more -- no second "
          "pass describing it underneath", reply)
    check("treasure" in reply.lower() and "an object:" not in reply.lower(),
          "a treasure is still announced as one; an object is not announced "
          "at all", reply)

    print("\nthe haul list still comes, and it counts properly")
    check("2 acorns" in reply,
          "two acorns are acorns -- the list was '2 acorn' before", reply)

    print("\na name that is ALREADY plural is left alone")
    # Pluralising the haul list is what surfaced this: "bundle of letters"
    # ends in an s, so the s/sh/ch rule made it "bundle of letterses". A single
    # word must still take its "es" -- "glass" -> "glasses" -- so it is only
    # the several-word case that was ever wrong.
    check(E.pluralize("bundle of letters", 2) == "bundle of letters",
          "a phrase ending in a plural word stays as it is",
          E.pluralize("bundle of letters", 2))
    check(E.pluralize("glass", 2) == "glasses",
          "control: a single word ending in s still gains 'es'",
          E.pluralize("glass", 2))
    check(E.pluralize("acorn", 2) == "acorns",
          "control: an ordinary name still gains its s",
          E.pluralize("acorn", 2))

    print("\nthe positive control: the old wording would fail the checks above")
    old_style = "Dug 4 times and found: 2 acorn, 1 sea glass marble, 1 toy mouse."
    check("Frosted green" not in old_style and "2 acorns" not in old_style,
          "a flat haul carries no description and no plural -- so the "
          "checks above are measuring something real")

    print("\nnothing found still says so")
    reply = dig_saying(save, [{"kind": "nothing"}], 1)
    check("nothing this time" in reply.lower(),
          "a fruitless dig is still a sentence", reply)

    print("\na big haul names the rare ones, then stops")
    many = []
    for i in range(9):
        many.append({"kind": "treasure", "name": f"odd stone {i}",
                     "description": f"Number {i}."})
    reply = dig_saying(save, many, 9)
    # Count the DESCRIPTIONS, not the names: every distinct find also appears
    # in the haul list ("1 odd stone 3, ..."), which is a compact tally and is
    # meant to be complete. It is the described lines underneath that are
    # capped, and a description only ever comes from one of those.
    described = sum(1 for i in range(9) if f"Number {i}." in reply)
    check(described <= t._ROLL_CALL_MAX,
          "it describes at most a roll-call's worth -- a 100-dig haul must "
          "not be a wall", f"described {described}")
    check("more worth a look" in reply,
          "and it says how many it left out", reply[-90:])

    print("\nthe rarest find leads, so the cap can't hide it")
    # The half that mattered more than the filter. `shown` was sorted
    # ALPHABETICALLY and then cut at _ROLL_CALL_MAX -- so in a big dig the same
    # six openers were described every single time and a one-off find sat in
    # the "...and N more" bucket by construction. The cap wasn't hiding the
    # boring ones. It was hiding the interesting one.
    #
    # Named so alphabetical order puts the rare one LAST: on the old code
    # 'zz rare stone' is the seventh of seven and never described.
    events = [{"kind": "treasure", "name": "zz rare stone",
               "description": "The rare one."}]
    for letter in "abcdef":
        for _ in range(3):
            events.append({"kind": "treasure", "name": f"{letter}{letter} stone",
                           "description": f"Common {letter}."})
    reply = dig_saying(save, events, len(events))
    check("The rare one." in reply and "Common f." not in reply,
          "the once-found treasure is described and a thrice-found one is "
          "dropped instead -- rarest first, not A to Z", reply[-200:])

    print("\nthe retired keys are gone from the words file")
    for key in ("dig_item", "dig_object", "dig_treasure",
                "dig_nothing", "dig_no_left", "dig_found_object"):
        # The control rides INSIDE the condition rather than sitting beside it:
        # `key not in ...` is equally true of a dict that came back empty, and
        # a scanner reading one check at a time can't see a neighbour vouching
        # for it (which is what lonely_absence_smoke counts).
        check(key not in A.DEFAULT_ANNOUNCEMENTS
              and "dig_report_one" in A.DEFAULT_ANNOUNCEMENTS,
              f"{key} is retired, not sitting there unreachable -- and the "
              "same lookup still finds a key that IS shipped, so this is a "
              "real absence and not an empty shelf")

    print()
    if _failures:
        print(f"FAIL -- {len(_failures)} check(s) failed:")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- a treasure reads like a treasure again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
