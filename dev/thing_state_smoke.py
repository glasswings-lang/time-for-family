"""A thing can BE something, not just be somewhere.

WHAT THIS IS FOR
----------------
Sage, on the shape the whole `files all the way down` idea rests on:

    "Play with cinders with laser pointer (and friends) when the pointer's not
     on gets, 'Looks like you haven't turned it on.' The turning it on
     condition isn't in code. It's in its file."

`docs/design/what-kind-of-thing-is-it.md` found why that could not be built:
the park had four ways for an item to exist and **not one of them could hold a
state**, so a pointer that is on had nowhere to be on. The proof-of-concept's
five words (has, set, clear, is, change) had no floor to stand on.

Two things landed together on 2026-09-06 and this checks both.

1. **One record.** A gift on a creature and a thing kept in a room were two
   near-identical records written out twice, and their two functions each
   carried their own copy of "find it in the pockets and take one". They share
   `_take_one_from_inventory` and `_placed_record` now. That is a refactor, so
   the bar is that NOTHING changed: every existing behaviour is pinned here,
   including the ones that are easy to drop when merging two functions -- a
   gift raises a bond and a kept thing does not, a kept thing remembers which
   section it came from and a gift does not, and both still refuse in the same
   two ways.

2. **A state.** One dict on a placed record. A bare flag is a name set to True;
   a named value is the same dict with something else in it, which is what
   `upgrade it to <arbitrary type>` needs and is the same shape rather than a
   second mechanism.

**A state means nothing on its own, and that is checked.** Nothing in the
engine reads one; no state adds a slot, meets a need or moves a number.
Whether an object should change anything is the keeper's open question, and
building the floor must not quietly answer it.

The one that would be silent if it broke: **a state has to survive being
saved and loaded.** A flag that works all session and is gone tomorrow is
worse than no flag, and nothing else in the suite would notice.

Run from project root:   python dev/thing_state_smoke.py    Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

import tff_engine                                      # noqa: E402

_failures = []


def check(cond, label, sample=""):
    if cond:
        print("  ok   " + label)
    else:
        print("  FAIL " + label + (("  (got: %r)" % (sample,)) if sample else ""))
        _failures.append(label)


tff_engine.load_types()
tff_engine.load_text_assets()

SPECIES = next(iter(tff_engine.SPECIES_DATA), "cat")


def fresh():
    """A park with one room, one creature, and two of one object in the
    pockets, so 'give one' and 'still one left' are both askable."""
    st = tff_engine.new_state()
    st["inventory"]["objects"]["laser pointer"] = {
        "count": 2, "description": "A little red dot."}
    st["inventory"]["treasures"]["shell"] = {"count": 1, "description": "Pink."}
    cat = tff_engine.new_creature(SPECIES, "female", name="Cinders")
    room = {"id": "r1", "type": next(iter(tff_engine.ROOM_TYPES), "indoor"),
            "name": "Test room", "creatures": [cat], "slot_count": 4,
            "meters": {}}
    tff_engine.reconcile_room_meters(room)
    st["rooms"].append(room)
    return st, room, cat


# ------------------------------------------ 1. the merge changed nothing

st, room, cat = fresh()
before = tff_engine.bond_with(cat, "ana")
gift, err = tff_engine.give_item(st, "laser pointer", cat, keeper="ana")
check(err is None and gift is not None and gift["item"] == "laser pointer"
      and gift["from"] == "ana" and gift["description"] == "A little red dot.",
      "giving still records the item, who gave it and its description", gift)
check(st["inventory"]["objects"]["laser pointer"]["count"] == 1,
      "giving still takes exactly one out of the pockets",
      st["inventory"]["objects"]["laser pointer"])
check(tff_engine.bond_with(cat, "ana") > before,
      "giving still raises the bond -- the thing easiest to drop in a merge",
      (before, tff_engine.bond_with(cat, "ana")))
check(gift["item"] == "laser pointer" and "section" not in gift,
      "a gift still records no section -- paired with the record being real, "
      "so a give that quietly did nothing cannot pass", gift)

st, room, cat = fresh()
before = tff_engine.bond_with(cat, "ana")
thing, err = tff_engine.keep_item(st, "shell", room, keeper="ana")
check(err is None and thing is not None and thing["section"] == "treasures",
      "keeping still remembers which section it came from, so it can go back",
      thing)
check(tff_engine.bond_with(cat, "ana") == before,
      "keeping a thing in a room still raises NO bond")
back, err = tff_engine.unkeep_item(st, "shell", room)
check(err is None and st["inventory"]["treasures"]["shell"]["count"] == 1
      and not tff_engine.things_in(room),
      "a kept thing still comes back out to where it came from",
      st["inventory"]["treasures"])

st, room, cat = fresh()
thing, err = tff_engine.keep_item(st, "laser pointer", room, keeper="ana",
                                  relation="on", holder="basket",
                                  as_typed="just on the basket")
check(err is None and thing["relation"] == "on" and thing["holder"] == "basket"
      and thing["as_typed"] == "just on the basket",
      "keeping still records where it sits, in the words that were typed",
      thing)

# Both refusals, both ways round, on both doors -- a merge that lost one would
# turn a clean 'you haven't got one' into a crash or a silent success.
st, room, cat = fresh()
refusals = [
    tff_engine.give_item(st, "moon on a stick", cat)[1],
    tff_engine.keep_item(st, "moon on a stick", room)[1],
]
st["inventory"]["objects"]["laser pointer"]["count"] = 0
refusals += [
    tff_engine.give_item(st, "laser pointer", cat)[1],
    tff_engine.keep_item(st, "laser pointer", room)[1],
]
# Pinned as it ACTUALLY behaves, which is not as it reads. `giftable_items`
# drops a stack once its count hits zero, so a thing you have used up comes
# back as 'no_such_item' and the `none_left` branch below it cannot be reached
# -- which means `give_none_left` ("You've no {thing} left to give.") is a
# registered, wired, warm message that has never once been said. Found by this
# smoke on 2026-09-06, pre-existing on both doors, and fixed in the commit
# after the merge so that the merge itself stays provably behaviour-free.
check(refusals == ["no_such_item"] * 4,
      "both doors still refuse the same way, and say which", refusals)


# ------------------------------------------------- 2. a thing can BE something

st, room, cat = fresh()
thing, _ = tff_engine.keep_item(st, "laser pointer", room, keeper="ana")

check(thing["item"] == "laser pointer"
      and tff_engine.thing_state(thing) == {} and "state" not in thing,
      "a real thing starts with no state at all, and no empty scaffolding in "
      "the save", thing)
check(thing["item"] == "laser pointer" and not tff_engine.thing_is(thing, "on"),
      "and asking a real thing whether it is on says no, rather than falling "
      "over", thing)

tff_engine.set_thing_state(thing, "on")
check(tff_engine.thing_is(thing, "on")
      and tff_engine.thing_value(thing, "on") is True,
      "set on -- a bare flag is the name set to True",
      tff_engine.thing_state(thing))

tff_engine.set_thing_state(thing, "type", "brass")
check(tff_engine.thing_value(thing, "type") == "brass"
      and tff_engine.thing_is(thing, "type")
      and tff_engine.thing_is(thing, "on"),
      "change type to brass -- a named value is the same dict, not a second "
      "mechanism, and it does not disturb the flag beside it",
      tff_engine.thing_state(thing))

check(tff_engine.thing_value(thing, "colour", "unsaid") == "unsaid"
      and not tff_engine.thing_is(thing, "colour"),
      "a state nobody set reads as unset, and gives back the default asked for")

# Case and spacing, because these names come out of a hand-typed file.
check(tff_engine.thing_is(thing, "  ON  ") and tff_engine.thing_is(thing, "On"),
      "a state name resolves however it was typed")

tff_engine.clear_thing_state(thing, "on")
check(not tff_engine.thing_is(thing, "on")
      and tff_engine.thing_value(thing, "type") == "brass",
      "clear on -- and only that one", tff_engine.thing_state(thing))

tff_engine.clear_thing_state(thing, "type")
check(thing["item"] == "laser pointer" and thing["from"] == "ana"
      and tff_engine.thing_state(thing) == {} and "state" not in thing,
      "with the last one cleared the record is back to exactly what it was -- "
      "the rest of it still intact, so this is a tidy-up and not a wipe",
      thing)

# Reading must not be a way to write. thing_state hands back a copy.
tff_engine.set_thing_state(thing, "on")
stolen = tff_engine.thing_state(thing)
stolen["on"] = False
stolen["sneaked"] = True
check(tff_engine.thing_is(thing, "on")
      and not tff_engine.thing_is(thing, "sneaked"),
      "reading a state cannot quietly rewrite it", tff_engine.thing_state(thing))

# Two of the same object in a room are two records, and each is its own thing.
second, _ = tff_engine.keep_item(st, "laser pointer", room, keeper="ana")
check(second is not thing and not tff_engine.thing_is(second, "on")
      and tff_engine.thing_is(thing, "on"),
      "two of the same object are two things, and one being on leaves the "
      "other off")


# -------------------------------------- a state does nothing, and that is the point

st2, room2, cat2 = fresh()
thing2, _ = tff_engine.keep_item(st2, "laser pointer", room2, keeper="ana")
slots_before = room2["slot_count"]
meters_before = dict(room2["meters"])
needs_before = tff_engine.creature_need_value(
    cat2, tff_engine.species_needs(SPECIES)[0])
tff_engine.set_thing_state(thing2, "on")
tff_engine.set_thing_state(thing2, "power", 99)
check(room2["slot_count"] == slots_before
      and room2["meters"] == meters_before
      and tff_engine.creature_need_value(
          cat2, tff_engine.species_needs(SPECIES)[0]) == needs_before,
      "a state adds no slot, moves no meter and meets no need -- what a state "
      "DOES is for the files to say, and it is the keeper's open question")


# ------------------------------------------- one call reads either subject

st3, room3, cat3 = fresh()
tff_engine.give_item(st3, "laser pointer", cat3, keeper="ana")
tff_engine.keep_item(st3, "shell", room3, keeper="ana")
check([t["item"] for t in tff_engine.placed_things(cat3)] == ["laser pointer"]
      and [t["item"] for t in tff_engine.placed_things(room3)] == ["shell"],
      "one call reads the things on a creature and the things in a room",
      [tff_engine.placed_things(cat3), tff_engine.placed_things(room3)])
check(len(tff_engine.placed_things(room3)) == 1
      and tff_engine.placed_things(None) == []
      and tff_engine.placed_things("a string") == [],
      "and it says nothing rather than guessing when handed something else -- "
      "paired with a subject that does answer, so an empty engine cannot pass")


# ------------------------------- the one that would be silent: saving and loading

st4, room4, cat4 = fresh()
kept, _ = tff_engine.keep_item(st4, "laser pointer", room4, keeper="ana")
given, _ = tff_engine.give_item(st4, "shell", cat4, keeper="ana")
tff_engine.set_thing_state(kept, "on")
tff_engine.set_thing_state(kept, "type", "brass")
tff_engine.set_thing_state(given, "worn", True)

# The real save/load door, not a json round trip -- load_state carries the
# migrations, and a state quietly normalised away there is exactly the failure
# this check exists for.
tff_engine.save_state(st4)
reloaded = tff_engine.load_state()

back_room = reloaded["rooms"][0]
back_cat = back_room["creatures"][0]
back_kept = tff_engine.placed_things(back_room)
back_given = tff_engine.placed_things(back_cat)
check(len(back_kept) == 1 and len(back_given) == 1,
      "the things are still there after a save and a load",
      (len(back_kept), len(back_given)))
check(back_kept and tff_engine.thing_is(back_kept[0], "on")
      and tff_engine.thing_value(back_kept[0], "type") == "brass",
      "a kept thing is STILL on tomorrow -- the one that would be silent",
      back_kept[:1])
check(back_given and tff_engine.thing_is(back_given[0], "worn"),
      "and so is a gift's own state", back_given[:1])


# ------------------------------------------------------ the positive controls

# Rule 7: prove the checks bite. There is no old code for the state half, so
# the controls stand in for it -- each plants the mistake the check exists for.
probe = {"item": "x"}
tff_engine.set_thing_state(probe, "on")
tff_engine.set_thing_state(probe, "", "ignored")
check(tff_engine.thing_state(probe) == {"on": True},
      "control: an empty state name is ignored, not stored under nothing",
      tff_engine.thing_state(probe))

tff_engine.clear_thing_state(probe, "never set")
check(tff_engine.thing_state(probe) == {"on": True},
      "control: clearing something that was never set leaves the rest alone",
      tff_engine.thing_state(probe))

# And the save/load check has to be able to fail: strip the state on the way
# out and confirm the same expression reports it.
stripped = tff_engine.load_state()
for t in tff_engine.placed_things(stripped["rooms"][0]):
    t.pop("state", None)
_left = tff_engine.placed_things(stripped["rooms"][0])
check(len(_left) == 1 and _left[0]["item"] == "laser pointer"
      and not tff_engine.thing_is(_left[0], "on"),
      "control: a state lost in the save would have been caught -- the thing "
      "is still there, it has just stopped being on", _left)


print()
if _failures:
    print("FAILURES: %d" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS -- a thing can be somewhere AND be something, and it still is "
      "tomorrow.")
