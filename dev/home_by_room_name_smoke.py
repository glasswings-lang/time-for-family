"""A room you BUILT counts as the kind of room it is.

'where they live' on a species stores room TYPES -- `sky`, `aviary`. What a
person has in front of them is a ROOM, and it is called whatever they named it.
Until 2026-08-19 typing the room's name here was refused, by a message that
then suggested doing the thing that had just failed:

    > edit owl where they live
      Okay -- owl's where they live. What should it be now?
    > the night sky
      I couldn't tell which room that is. Try a room type like 'indoor',
      or the name of one you made.

One kin, pointing owls at a room called 'the night sky', read that and concluded
that sky was not a room type at all -- and started designing around the
limitation, proposing either to invent a `sky` type or to rewrite the owls'
description to stop mentioning the sky. Both unnecessary: `sky` was already a
room type, with a room standing in it, and stars already living there.

That is the cost of this bug and why it is worth a test. It didn't just refuse
a sentence. It taught a false fact about the world, confidently, and the next
thing that happens is somebody changes their creative work to fit it.

The type id is the game's bookkeeping. The room's name is the player's. So a
part that names a real room becomes that room's kind, and everything else --
a type word, a typo, a word nobody has ever seen -- passes through untouched,
so the ordinary answer and the ordinary did-you-mean are unchanged.

WHAT THIS PINS
  1. a room's NAME is accepted, and stored as that room's kind;
  2. mixed with a plain type word in one answer ('aviary, the night sky');
  3. a type word on its own still works exactly as before (the control -- if
     this broke, check 1 would pass for the wrong reason);
  4. a word that is neither still fails, and the refusal now NAMES the kinds
     you have instead of re-offering what was just refused.

All four fail on the code before 2026-08-19.

Runs against a throwaway user_data. From the project root:
    python dev/home_by_room_name_smoke.py
Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))

import _sandbox

_sandbox.install()

import tff_engine
import tff_play
import tff_room_author
import tff_species_author

_sandbox.rebind_authors()

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


save = _sandbox.save_path("homes.json")
say = lambda t: tff_play.command(save, t)


def homes(sid="cat"):
    tff_engine.load_types()
    return ((tff_engine.SPECIES_DATA.get(sid) or {}).get("spec") or {}) \
        .get("compatible_room_types", [])


print("\nA room you built counts as the kind of room it is\n")

# A room type nobody has heard of, with a room in it under a different name --
# exactly the shape of the night sky.
rid, err = tff_room_author.build_and_write_room_type({
    "name": "sky", "description": "A sky.", "meters": ["Clarity"]})
check(err is None and rid == "sky", "a 'sky' room type exists", err)
tff_engine.load_types()

for c in ("dig 300", "dig 300", "dig 300", "build sky"):
    say(c)
renamed = say("rename sky 1 to the night sky")
check("night sky" in renamed.lower(),
      "and a room of that kind is standing, named 'the night sky'",
      renamed[:90])

# --- 3. Control FIRST: a plain type word still works. ---------------------
say("edit cat")
plain = _sandbox.swap_list(say, "where they live", ["indoor"], ["outdoor"])
plain = _sandbox.swap_list(say, "where they live", ["outdoor"], ["indoor"])
check("I took away outdoor" in plain.replace("Outdoor", "outdoor"),
      "control: a plain type word is still accepted", plain[:100])
say("done")
check(homes() == ["indoor"], "and stored as the type", homes())

# --- 1 + 2. The room's NAME, alone and mixed with a type word. ------------
say("edit cat")
byname = _sandbox.swap_list(say, "where they live", ["indoor"], ["aviary", "the night sky"])
say("done")
check("I took away" in byname,
      "naming a room you built is accepted", byname[:110])
check(homes() == ["aviary", "sky"],
      "and it is stored as that room's KIND, alongside the plain type word",
      homes())

# --- 4. A word that is neither still fails, and says what IS accepted. ----
say("edit cat where they live")
nope = say("add the moon")
check("couldn't tell which room" in nope.lower(),
      "a word that names nothing still fails", nope[:110])
check("sky" in nope.lower() and "aviary" in nope.lower(),
      "and the refusal NAMES the kinds you have", nope[:200])
# Paired inside the one condition: "the old wording is gone" is equally true
# of an empty reply, so the same sentence has to also still be OFFERING
# something real.
check("name of one you made" not in nope.lower()
      and "room you built" in nope.lower(),
      "instead of re-offering the thing that was just refused -- while still "
      "saying that a room you built will do", nope[:200])
say("cancel")

print()
if _failures:
    print(f"{len(_failures)} FAILURE(S)")
    sys.exit(1)
print("all clean")
