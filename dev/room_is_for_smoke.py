"""A room you built for somebody has to be able to SAY who it's for.

The other half of `open_room_smoke`. That one pins that a room type nobody has
claimed is OPEN rather than secretly a cat room -- which is right, and which
turned out to have a second edge nobody had looked at: an open room matches
every species, so the first one in the list quietly won every adoption in the
park.

From the keeper's play log, 2026-08-17/18, in one sitting:

    > build sunbeam nook
      Built Sunbeam Nook 9 ... It can house: no species yet.
    > adopt glimmer      -> into Sunbeam Nook 9        (fine, they meant that)
    > build aquatic      -> Aquatic 10, "can house: fish, glimmer, snail"
    > adopt fish         -> into glimmer depths        (the nook again)
    > build server room  -> "It can house: ai"
    > adopt AI           -> into glimmer depths        (the nook AGAIN)

Two rooms built for exactly those animals, both empty, both further down the
list. The nook announced "no species yet" in the same breath as taking them.

And they could not fix it from inside the game, which is the part that makes it
a trap rather than a nuisance. Three doors, all shut:

  - `edit type sunbeam nook` offered six fields and not one of them was who
    lives here. The nearest-sounding one is "what you look after" -- so that
    got answered "glimmers", and the room's CARE METERS became a meter called
    glimmers.
  - `let glimmers live in the sunbeam nook` said "Done -- glimmers can live in
    Sunbeam Nook 9 now" and changed nothing at all: the guest list is
    intersected with the type's compatible species, an empty set intersects to
    empty, and the room came out exactly as open as it went in.
  - so the only remaining route was the species' own "where they live", which
    you have to already know to look for.

What this pins:
  1. a room that NAMES a species beats an open one for adoption;
  2. an open room is still used when nothing else will have them (the whole
     point of being able to build a home before you have animals);
  3. `let X live in <open room>` really claims it -- and it STICKS across a
     save/load, which is where a room-only fix would have quietly come undone;
  4. the room-type editor offers who-lives-here and applies it;
  5. a guest-list edit can't strand a species whose only home this is.

Checks 1, 3 and 4 fail on the code before 2026-08-18.

Runs against a throwaway user_data. From the project root:
    python dev/room_is_for_smoke.py
Exit 0 = clean.
"""

import json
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

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


print("\nA room has to be able to say who it's for\n")

rid, err = tff_room_author.build_and_write_room_type({
    "name": "sunbeam nook",
    "description": "A warm bright corner.",
    "meters": ["Sun", "Water"],
})
check(err is None and rid, "an unclaimed room type is still creatable", err)
tff_engine.load_types()
check(tff_engine.room_type_compatible_species(rid) == [],
      "nobody claims it yet -- so it is open (unchanged)")


def _park(nook_first=True):
    """A park with an open nook and an indoor room that names cats."""
    state = tff_engine.new_state()
    def _meters(type_id):
        return {m["key"]: 1.0
                for m in (tff_engine.ROOM_TYPES.get(type_id) or {})
                .get("meters", [])}

    nook = {"id": "r-nook", "name": "Sunbeam nook 1", "type": rid,
            "creatures": [], "slot_count": 8, "allowed_species": [],
            "meters": _meters(rid), "meter_last_refilled": {}}
    indoor = {"id": "r-in", "name": "Indoor 2", "type": "indoor",
              "creatures": [], "slot_count": 8,
              "meters": _meters("indoor"), "meter_last_refilled": {},
              "allowed_species": list(
                  tff_engine.room_type_compatible_species("indoor"))}
    state["rooms"] = [nook, indoor] if nook_first else [indoor, nook]
    return state


# --- 1. A room that names them wins, wherever it sits in the list. ----------
for first in (True, False):
    state = _park(nook_first=first)
    room = tff_engine.find_room_for_pair(state, "cat")
    where = "the nook is listed first" if first else "the nook is listed last"
    check(room is not None and room["id"] == "r-in",
          f"a cat goes to the room that says 'cat', even when {where}",
          room and room["name"])

# --- 2. ...but an open room is still a home when nothing else will do. ------
state = _park()
state["rooms"] = [r for r in state["rooms"] if r["id"] == "r-nook"]
room = tff_engine.find_room_for_pair(state, "cat")
check(room is not None and room["id"] == "r-nook",
      "with only the open room built, the cat still gets in "
      "(build the home first, adopt into it after)",
      room and room["name"])

# --- 3. 'let X live in the nook' claims the type, and it STICKS. ------------
state = _park()
with open(tff_engine.STATE_FILE, "w", encoding="utf-8") as f:
    json.dump(state, f)
save = str(tff_engine.STATE_FILE)

reply = tff_play.command(save, "let fish live in Sunbeam nook 1")
check("fish" in reply.lower() and "sunbeam nook 1" in reply.lower(),
      "the park says the fish can live there", reply[:120])
check(rid in ((tff_engine.SPECIES_DATA.get("fish") or {}).get("spec") or {})
      .get("compatible_room_types", []),
      "and the FISH now claim the nook -- the source of truth, not the room")

# The claim has to survive a reload: allowed_species is re-derived on every
# load by intersecting with the type's compatible species, so writing it on
# the room alone would have been erased on the very next command.
reloaded = tff_engine.load_state()
nook = next(r for r in reloaded["rooms"] if r["id"] == "r-nook")
check(nook.get("allowed_species") == ["fish"],
      "and it survives a save/load instead of falling back to open",
      nook.get("allowed_species"))
check(not tff_engine.room_allows_species(nook, "cat"),
      "so the nook stops swallowing everyone who walks past")
check(tff_engine.room_allows_species(nook, "fish"),
      "while the fish it was claimed for are still welcome")

# --- 4. The room-type editor offers who-lives-here, and applies it. ---------
menu = tff_play.command(save, "edit type sunbeam nook")
check("live" in menu.lower() or "animals" in menu.lower(),
      "the room-type menu offers who lives here", menu[:200])
asked = tff_play.command(save, "which animals live here")
check("fish" in asked.lower(),
      "and asking shows who lives there right now", asked[:160])
done = tff_play.command(save, "add snail")
done = tff_play.command(save, "remove fish")
tff_play.command(save, "done")
check("I took away fish" in done, "the answer is accepted", done[:160])
tff_engine.load_types()
check(tff_engine.room_type_compatible_species(rid) == ["snail"],
      "the guest list is now exactly what was named",
      tff_engine.room_type_compatible_species(rid))
check(rid not in ((tff_engine.SPECIES_DATA.get("fish") or {}).get("spec") or {})
      .get("compatible_room_types", []),
      "and the species dropped from the list let go of the room")

# --- 5. ...but it can't strand a species whose ONLY home this is. ----------
# Make the nook the snails' one and only home, on disk, the way a park that
# had grown around a custom room would look.
snail_path = tff_engine.SPECIES_DIR / "snail.json"
snail_spec = json.loads(snail_path.read_text(encoding="utf-8"))
snail_spec["compatible_room_types"] = [rid]
snail_path.write_text(json.dumps(snail_spec, indent=2), encoding="utf-8")
tff_engine.load_types()
check(tff_engine.room_type_compatible_species(rid) == ["snail"],
      "the snails' only home is now the nook (set up for the next check)",
      tff_engine.room_type_compatible_species(rid))

tff_play.command(save, "edit type sunbeam nook")
tff_play.command(save, "which animals live here")
tff_play.command(save, "add fish")
said = tff_play.command(save, "remove snail")
check("stayed on the list" in said and "took away" not in said,
      "it says the snails stayed, and doesn't also say it took them away", said)
tff_play.command(save, "done")
tff_engine.load_types()
still = ((tff_engine.SPECIES_DATA.get("snail") or {}).get("spec") or {})     .get("compatible_room_types", [])
check(rid in still,
      "dropping a species from the list does NOT leave it homeless",
      still)
check("fish" in tff_engine.room_type_compatible_species(rid),
      "and the species that WAS named still got added",
      tff_engine.room_type_compatible_species(rid))

print()
if _failures:
    print(f"{len(_failures)} FAILURE(S)")
    sys.exit(1)
print("all clean")
