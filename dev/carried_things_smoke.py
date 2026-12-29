"""A thing in your pocket is still a thing.

WHAT THIS IS FOR
----------------
Sage, 2026-09-07, correcting a question that had been put to them as a design
choice and was really a mistake:

    "you can turn lazer pointers on in your pockets, and play with them, and
     plus, some stuff can be carried and some can't, or some stuff can be
     carried a little and some can only be carried not at all so being in a
     place doesn't stop nothin. you can hide a lazer pointer in your pocket
     just fine and have it still be on."

The pockets were a bare count, so "a carried thing cannot have a state" got
mistaken for a fact about the world when it was a fact about a dict. The fix
is not a second storage shape for carried things. It is the rule a stack
always meant and nobody had written down: **things stack while they are
IDENTICAL.** Six pebbles are interchangeable and a count is exactly right for
them; the moment one is different -- it is on, it is brass -- it stands on its
own.

What this pins, in the order the mistakes would hurt:

1. **An existing park is untouched.** A slot with no individuals is the same
   dict it always was, so nobody's save changes shape for a feature they have
   not used.
2. **The count a person means is the count they get.** Turning your last
   pointer on must not make it vanish from `things`.
3. **It goes both ways.** Turn one on and it leaves the pile; clear the last
   state and it goes back, because a pointer you turned on and off again is an
   ordinary pointer. A permanent singleton would read as a different object
   forever.
4. **The silent ones.** A state has to survive the SAVE -- `_migrate_
   collectibles` rebuilds every slot from scratch on the way in, so anything
   it does not name is dropped without a word -- and it has to survive
   TRAVELLING: give someone a pointer that is on and they get a pointer that
   is on, not a fresh one that has forgotten. Both would be invisible until
   somebody noticed their pointer had quietly reset.

Run from project root:   python dev/carried_things_smoke.py   Exit 0 = clean.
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
POINTER = "laser pointer"


def fresh(count=3):
    st = tff_engine.new_state()
    st["inventory"]["objects"][POINTER] = {
        "count": count, "description": "A little red dot."}
    cat = tff_engine.new_creature(SPECIES, "female", name="Cinders")
    room = {"id": "r1", "type": next(iter(tff_engine.ROOM_TYPES), "indoor"),
            "name": "Test room", "creatures": [cat], "slot_count": 4,
            "meters": {}}
    tff_engine.reconcile_room_meters(room)
    st["rooms"].append(room)
    return st, room, cat


# ------------------------------- 1. a park that has never used this is untouched

st, room, cat = fresh()
slot = st["inventory"]["objects"][POINTER]
check(tff_engine.carried_total(st, POINTER) == 3
      and tff_engine.carried_things(st, POINTER) == []
      and "ones" not in slot,
      "a pile of alike things is the same plain stack it always was", slot)
check(tff_engine.giftable_items(st).get(POINTER, (0, ""))[0] == 3,
      "and it is counted exactly as before", tff_engine.giftable_items(st).get(POINTER))

# A bare-int slot is the oldest shape on disk and must still read.
st["inventory"]["objects"]["old shape"] = 2
check(tff_engine.carried_total(st, "old shape") == 2
      and tff_engine.giftable_items(st).get("old shape", (0, ""))[0] == 2,
      "a legacy bare-number slot still counts")


# --------------------------------------- 2. one of them becomes itself

st, room, cat = fresh()
one, err = tff_engine.individuate_carried(st, POINTER)
check(err is None and one is not None and one["item"] == POINTER,
      "one can be taken out of the pile to be itself", one)
tff_engine.set_thing_state(one, "on")
check(tff_engine.thing_is(one, "on")
      and tff_engine.carried_total(st, POINTER) == 3,
      "it can be ON in your pocket, and you still have three pointers",
      (tff_engine.thing_state(one), tff_engine.carried_total(st, POINTER)))
check(tff_engine.giftable_items(st).get(POINTER, (0, ""))[0] == 3,
      "'things' still says three -- turning one on does not lose it",
      tff_engine.giftable_items(st).get(POINTER))
check(st["inventory"]["objects"][POINTER]["count"] == 2
      and len(tff_engine.carried_things(st, POINTER)) == 1,
      "two alike in the pile, one standing on its own",
      st["inventory"]["objects"][POINTER])

# Asking twice must not turn one pointer into two.
again, err = tff_engine.individuate_carried(st, POINTER)
tff_engine.individuate_carried(st, POINTER)
check(tff_engine.carried_total(st, POINTER) == 3,
      "asking again does not conjure extra ones",
      tff_engine.carried_total(st, POINTER))

# The last one still standing alone can be handed back rather than duplicated.
st2, _r, _c = fresh(count=1)
a, _ = tff_engine.individuate_carried(st2, POINTER)
tff_engine.set_thing_state(a, "on")
b, err = tff_engine.individuate_carried(st2, POINTER)
check(err is None and b is a and tff_engine.carried_total(st2, POINTER) == 1,
      "with none left in the pile you get the one you already have, not a new "
      "one", (err, tff_engine.carried_total(st2, POINTER)))


# ------------------------------------ 3. and it goes back when it is alike again

st, room, cat = fresh()
one, _ = tff_engine.individuate_carried(st, POINTER)
tff_engine.set_thing_state(one, "on")
check(tff_engine.settle_carried(st) == 0 and tff_engine.thing_is(one, "on"),
      "a thing that is still different stays out of the pile")
tff_engine.clear_thing_state(one, "on")
check(tff_engine.settle_carried(st) == 1
      and st["inventory"]["objects"][POINTER]["count"] == 3
      and "ones" not in st["inventory"]["objects"][POINTER],
      "turned off, it goes back in the pile and leaves nothing behind",
      st["inventory"]["objects"][POINTER])

# settle_carried is the same rule applied everywhere at once.
st, room, cat = fresh()
x, _ = tff_engine.individuate_carried(st, POINTER)
y, _ = tff_engine.individuate_carried(st, POINTER)
tff_engine.set_thing_state(x, "on")
merged = tff_engine.settle_carried(st)
check(merged == 1 and tff_engine.carried_total(st, POINTER) == 3
      and len(tff_engine.carried_things(st, POINTER)) == 1
      and tff_engine.thing_is(tff_engine.carried_things(st, POINTER)[0], "on"),
      "settling puts back only the ones that stopped being different",
      (merged, st["inventory"]["objects"][POINTER]))


# ------------------------------------------- 4a. the silent one: the save

st, room, cat = fresh()
one, _ = tff_engine.individuate_carried(st, POINTER)
tff_engine.set_thing_state(one, "on")
tff_engine.set_thing_state(one, "type", "brass")
tff_engine.save_state(st)
back = tff_engine.load_state()
kept = tff_engine.carried_things(back, POINTER)
check(len(kept) == 1 and tff_engine.thing_is(kept[0], "on")
      and tff_engine.thing_value(kept[0], "type") == "brass",
      "a pointer that is on in your pocket is STILL on tomorrow", kept[:1])
check(tff_engine.carried_total(back, POINTER) == 3,
      "and you still have all three of them",
      tff_engine.carried_total(back, POINTER))


# ------------------------------------- 4b. the silent one: it travels

st, room, cat = fresh(count=1)
one, _ = tff_engine.individuate_carried(st, POINTER)
tff_engine.set_thing_state(one, "on")
gift, err = tff_engine.give_item(st, POINTER, cat, keeper="ana")
check(err is None and gift is not None and tff_engine.thing_is(gift, "on"),
      "give someone a pointer that is ON and they get one that is on", gift)
check(len(tff_engine.gifts_of(cat)) == 1
      and tff_engine.carried_total(st, POINTER) == 0,
      "and it has left your pockets -- paired with it having ARRIVED, so a "
      "give that dropped it on the floor cannot pass",
      (len(tff_engine.gifts_of(cat)), tff_engine.carried_total(st, POINTER)))

st, room, cat = fresh(count=1)
one, _ = tff_engine.individuate_carried(st, POINTER)
tff_engine.set_thing_state(one, "on")
thing, err = tff_engine.keep_item(st, POINTER, room, keeper="ana")
check(err is None and tff_engine.thing_is(thing, "on"),
      "put one down while it is on and it is still on, on the shelf", thing)
back, err = tff_engine.unkeep_item(st, POINTER, room)
carried = tff_engine.carried_things(st, POINTER)
check(err is None and len(carried) == 1 and tff_engine.thing_is(carried[0], "on")
      and tff_engine.carried_total(st, POINTER) == 1,
      "pick it up again and it is the pointer that was on, not a fresh one",
      carried)

# A plain one goes home to the pile, not into a singleton -- the same rule, so
# picking up an ordinary thing does not slowly fill your pockets with records.
st, room, cat = fresh(count=1)
thing, _ = tff_engine.keep_item(st, POINTER, room, keeper="ana")
tff_engine.unkeep_item(st, POINTER, room)
check(tff_engine.carried_total(st, POINTER) == 1
      and tff_engine.carried_things(st, POINTER) == []
      and "ones" not in st["inventory"]["objects"][POINTER],
      "an ordinary thing picked up goes back in the pile, as it always did",
      st["inventory"]["objects"][POINTER])


# --------------------------------------------- spending still works either way

st, room, cat = fresh(count=1)
one, _ = tff_engine.individuate_carried(st, POINTER)
tff_engine.set_thing_state(one, "on")
spent = tff_engine.consume_object(st, POINTER)
check(spent is not None and spent["name"] == POINTER
      and tff_engine.carried_total(st, POINTER) == 0,
      "your last one can still be spent when it has become itself", spent)


# ------------------------------------------------------ the positive controls

# Rule 7: prove the two silent ones can actually fail.
st, room, cat = fresh()
one, _ = tff_engine.individuate_carried(st, POINTER)
tff_engine.set_thing_state(one, "on")
tff_engine.save_state(st)
raw = tff_engine.load_state()
for _sec in ("objects",):
    raw["inventory"][_sec][POINTER].pop("ones", None)
_gone = tff_engine.carried_things(raw, POINTER)
check(tff_engine.carried_total(raw, POINTER) == 2 and _gone == [],
      "control: individuals dropped by the save WOULD be caught -- the count "
      "falls and the pointer is gone", tff_engine.carried_total(raw, POINTER))

_real = tff_engine.thing_state
tff_engine.thing_state = lambda thing: {}
try:
    st2, _r2, _c2 = fresh(count=1)
    o2, _ = tff_engine.individuate_carried(st2, POINTER)
    o2["state"] = {"on": True}
    g2, _ = tff_engine.give_item(st2, POINTER, _c2, keeper="ana")
    lost = not (g2 or {}).get("state")
finally:
    tff_engine.thing_state = _real
check(lost, "control: a state lost while travelling WOULD be caught")

check(tff_engine.individuate_carried(st, "moon on a stick")[1] == "no_such_item"
      and tff_engine.carried_total(st, "moon on a stick") == 0,
      "control: a thing you have not got says so, rather than inventing one")


print()
if _failures:
    print("FAILURES: %d" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS -- a pointer in your pocket can be on, and stays on.")
