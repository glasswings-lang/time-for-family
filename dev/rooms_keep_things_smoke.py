"""rooms_keep_things_smoke - a room can hold something, and give it back.

WHAT THIS IS THE FIRST BRICK OF
-------------------------------
The keeper, on what they actually wanted rooms to become:

    "My hope was to not tack on room descriptions, tbh. It was to build them
     from the ability to keep things, to use them to decorate things, to,
     eventually, build objects. Right now, rooms are concepts. There's huge
     levels of abstraction between this is a room and this is a *space*."

`docs/design/rooms-that-are-places.md` locates the gap exactly: materials
already go INTO a room -- a build recipe, an expand -- and dissolve into a slot
count. The park had digging, materials, recipes and spending, and **no memory
of what you made**. The order recorded there is keep, then decorate, then build
objects, and nothing can reach the second without the first.

So this is `keep` and `take`, and nothing more. A kept thing has no mechanical
effect on purpose: it adds no slots, meets no need, changes no number. Whether
an object should DO something is an open question in that note and it is the
keeper's to answer -- implementing it quietly would BE the answer.

WHAT IT PINS
------------
1. A thing put in a room is remembered, and the room says so when you look.
2. It leaves your pockets when it goes in, and comes back when you take it out
   -- the count is checked both ways, so "it worked" cannot mean "it was
   copied".
3. `take` is possible at all. **Symmetric add/remove is a CLAUDE.md rule**: a
   room you can put things into and never take them out of is a trap, not a
   place.
4. `put <thing> in <room>` and `put <creature> in <room>` BOTH work, in the
   same park, on the same word. This is the one that could not have worked
   before 2026-09-01, and the reason is worth keeping:

     * `<thing>` never fired at all -- `_phrase_check` called the gift resolver
       with its arguments reversed and swallowed the error (dev/thing_slot_smoke.py);
     * `<creature>` fired on EVERYTHING -- `_resolve_creature` answers with a
       PAIR and says "not found" as `(None, None)`, and the gate tested
       `is not None` on the tuple, which is never None. So a beeswax candle
       stub passed as a creature.

   Two gates, one saying no to everything and one saying yes to everything, in
   the same function. **A gate that cannot say no is not a gate**, and neither
   fault could fail a test, because both produced a plausible sentence.

5. A room with several things says them on ONE line. A line per object is a
   wall of text and a flooded screen-reader queue -- see CLAUDE.md,
   "Aggregated NVDA announcements".

Check 4 is deliberately a PAIR in one park. Either half alone passes for the
wrong reason: creature-put worked fine while thing-put was impossible.

Verified failing on the pre-feature code.

Run from project root:   python dev/rooms_keep_things_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import re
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


def _count(save, name):
    """How many of `name` are in the pockets right now."""
    return E.giftable_items(t._load(save)).get(name, (0, ""))[0]


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_keep_")) / "p.json")
    t.command(save, "look")

    # Digging is rate-limited, so build through a retrying helper rather than a
    # loop that quietly gives up -- the same setup dev/empty_rooms_smoke.py uses.
    for name in ("the nook", "the attic"):
        for _ in range(20):
            if "built" in t.command(save, f"build an indoor room called {name}").lower():
                break
            t.command(save, "dig 400")
    t.command(save, "adopt cat into the nook")
    t.command(save, "dig 400")

    state = t._load(save)
    items = sorted(E.giftable_items(state))
    roll = t.command(save, "list the nook")
    names = re.findall(r"^\s*-\s*([A-Za-z][A-Za-z'\- ]*?)\s+-\s", roll, re.M)
    check(len(items) >= 2 and bool(names),
          "test setup: two rooms, a creature, and things in your pockets",
          (items[:2], names[:1]))
    if not (len(items) >= 2 and names):
        return 1
    item, who = items[0], names[0]

    before = _count(save, item)
    kept = t.command(save, f"keep {item} in the nook")
    check(item in kept and "nook" in kept and "Say:" not in kept,
          "a thing can be put in a room", kept[:120])
    check(_count(save, item) == before - 1,
          "...and it LEFT your pockets (not copied)",
          f"{before} -> {_count(save, item)}")

    look = t.command(save, "look at the nook")
    check(item in look and "In here" in look,
          "the room says what is in it when you look", look[-160:])

    got = t.command(save, f"take {item} from the nook")
    check(item in got and "Say:" not in got,
          "and you can take it back out again (symmetric add/remove)", got[:120])
    check(_count(save, item) == before,
          "...and it is back in your pockets, exactly one of it",
          f"{_count(save, item)} vs {before}")
    # Paired inside ONE reply. The first version read the room, then read the
    # pockets, and asserted an absence in the first against a presence in the
    # second -- which dev/lonely_absence_smoke.py correctly flagged: an absence
    # taken from a different reply than its positive is still a lonely absence,
    # because a crash in the first call satisfies it. So: the room's own reply
    # must still describe the room AND no longer mention the thing.
    after = t.command(save, "look at the nook")
    check("nook" in after and "In here" not in after,
          "the room still answers, and no longer lists the thing", after[-140:])

    # The pair that could not both work before. Same park, same word.
    a = t.command(save, f"put {item} in the attic")
    b = t.command(save, f"put {who} in the attic")
    check(item in a and "In here" in t.command(save, "look at the attic"),
          "'put <thing> in <room>' keeps it -- the <thing> gate says yes", a[:120])
    check(who in b and "moved" in b.lower(),
          "'put <creature> in <room>' still MOVES them -- the <creature> gate "
          "says no to a thing", b[:120])

    # Several things, one line. Never one line per object.
    for extra in items[1:4]:
        t.command(save, f"keep {extra} in the attic")
    view = t.command(save, "look at the attic")
    here = [ln for ln in view.split("\n") if "In here" in ln]
    check(len(here) == 1 and sum(1 for i in items[:3] if i in view) >= 2,
          "several things are named on ONE line, not a line each",
          here[:1])

    # ----- placements: where a thing sits, in the words you used -----------
    print()
    mat, mouse = "sun-warmed mat", "toy mouse"
    for _ in range(8):
        st = t._load(save)
        have = E.giftable_items(st)
        if mat in have and mouse in have:
            break
        t.command(save, "dig 400")
    have = E.giftable_items(t._load(save))
    check(mat in have and mouse in have,
          "test setup: a thing that affords a spot, and a thing to put on it",
          sorted(have)[:4])
    if not (mat in have and mouse in have):
        return 1

    check(E.affordances_of(mat) == {"on": 1},
          "the shipped mat says one thing fits ON it (third field in objects.txt)",
          E.affordances_of(mat))
    check(E.affordances_of(mouse) == {},
          "...and a plain two-field line still affords nothing, unchanged")

    t.command(save, f"put the {mat} in the nook")
    placed = t.command(save, f"put the {mouse} on the {mat}")
    check(mouse in placed and mat in placed and "on" in placed,
          "a thing can be placed ON another thing", placed[:130])

    view = t.command(save, "look at the nook")
    check(mouse in view and mat in view and "on the " + mat in view,
          "and the room says WHERE it is, not just that it is there",
          view[-160:])

    # An item whose OWN NAME contains a relation word -- "bell on a string" has
    # an "on" in it. Chosen from what the dig actually turned up, not named
    # here: hardcoding it made this smoke fail on a run that dug no such item,
    # and then compare two later checks against the wrong reply. That is the
    # THIRD time a check in this file has assumed a shape of the random haul
    # instead of looking for one.
    rels = ("on", "in", "under", "behind", "above", "below", "beside")
    def with_relation_word(state):
        for name in sorted(E.giftable_items(state)):
            words = name.lower().split()
            if any(r in words for r in rels) and len(words) > 2:
                return name
        return None
    tricky = with_relation_word(t._load(save))
    for _ in range(10):
        if tricky:
            break
        t.command(save, "dig 400")
        tricky = with_relation_word(t._load(save))
    check(bool(tricky),
          "test setup: an item whose own name contains a relation word",
          sorted(E.giftable_items(t._load(save)))[:5])
    if not tricky:
        return 1

    # The lamps rule. An offer, never a refusal -- beside is always free.
    taken = t.command(save, f"put the {tricky} on the {mat}")
    check("already got" in taken and "beside" in taken and mat in taken,
          "a full spot is an OFFER of somewhere else, not a refusal",
          taken[:150])

    # Your word, kept and said back. This is the both-ways rule for the new file.
    beside = t.command(save, f"put the {tricky} next to the {mat}")
    check("next to" in beside,
          "the relation comes back in the words you TYPED ('next to', not 'beside')",
          beside[:130])

    # An item name that contains a relation word must not be split in half.
    check(tricky in beside,
          "an item whose own name contains 'on' is not cut in two",
          beside[:130])

    # ----- a relation is whatever the FILE says, not an enum in code -------
    # The keeper, 2026-09-01: "What if slightly behind is different from
    # behind? The only thing the code'd have to track is, 1, is something in
    # this relation to this other thing already, and 2, what other relations
    # are free. The directionality here is locked in code which isn't great."
    #
    # So this invents a relation the code has never heard of, mid-test, and
    # requires it to work. If any list of valid relations ever creeps back into
    # Python, this is the check that fails.
    print()
    relfile = pathlib.Path(_UD) / "text" / "park_words" / "relations.txt"
    import tff_play_core as _core
    _core.relation_words()                      # seed it
    relfile.write_text(
        relfile.read_text(encoding="utf-8") + "\nwedged under = wedged under\n",
        encoding="utf-8")

    t.command(save, f"take {mouse} from the nook")
    t.command(save, f"put the {mouse} behind the {mat}")
    slight = t.command(save, f"put the rope tassel slightly behind the {mat}")
    check("slightly behind" in slight and "already got" not in slight,
          "'slightly behind' is its OWN spot, not a synonym for 'behind'",
          slight[:140])

    invented = t.command(save, f"put the ceramic bowl wedged under the {mat}")
    check("wedged under" in invented and "already got" not in invented,
          "a relation invented in the file, that no code has heard of, works",
          invented[:140])

    both = t.command(save, "look at the nook")
    check("behind the " + mat in both and "slightly behind the " + mat in both,
          "and both spots are occupied at once, described separately",
          both[-200:])

    # When a spot IS full, what is offered comes from the file too.
    dup = t.command(save, f"put the padded cushion behind the {mat}")
    check("already got" in dup and ("beside" in dup or "above" in dup),
          "a taken spot offers other spots FROM THE FILE, not from a code list",
          dup[:160])

    print()
    if _failures:
        print("FAILED: " + "; ".join(_failures))
        return 1
    print("A room can keep a thing, say so, and hand it back.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
