"""A room type nobody claims yet is OPEN, not a cat room.

Guards the fix for the bug that ate the kin-authored Threshold (see
docs/kin-authored-threshold-room.md). A kin invented a room type without naming
which animals live there -- which you must be able to do, because that is how
adoption works: build the home, then adopt into it. The engine's reconcile step
had no way to say "open", so it fell back to `["cat"]`, silently turning their
room into a cat room. They had designed it for the dogs.

Worse, the two enforcement paths disagreed: `move` consulted the room's
`allowed_species` (the ["cat"] the fallback had written) while `let X live in`
consulted `room_type_compatible_species` (empty), so the same room admitted cats
through one door and refused every species at the other.

What this pins down:
  - an unclaimed room type computes to NO compatible species (unchanged);
  - a room of that type resolves to an OPEN allowed_species -- [] not ["cat"];
  - a park saved under the old fallback self-heals on load;
  - room_allows_species() says yes to any species for an open room;
  - a CLAIMED type still restricts properly (open must not mean "no rules").

Runs against a throwaway user_data, so it never touches the real park.
Run from project root:  python dev/open_room_smoke.py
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
import tff_room_author

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


print("\nA room type nobody claims yet\n")

# --- Author a room type with NO species named, exactly as that kin did. ---
rid, err = tff_room_author.build_and_write_room_type({
    "name": "threshold",
    "description": "A threshold - a home you made yourself.",
    "meters": ["Recognition", "Safety", "Names"],
})
check(err is None and rid,
      "a room type can be created without naming its animals, and gets an id",
      err or rid)

tff_engine.load_types()

compat = tff_engine.room_type_compatible_species(rid)
check(compat == [], "no species claims it (that part is unchanged)", compat)

# --- A park saved under the OLD ["cat"] fallback must self-heal on load. ---
state = tff_engine.new_state()
state["rooms"] = [{
    "id": "r-threshold",
    "name": "threshold 5",
    "type": rid,
    "creatures": [],
    "slot_count": 14,
    "allowed_species": ["cat"],       # what the old fallback wrote
}]
with open(tff_engine.STATE_FILE, "w", encoding="utf-8") as f:
    json.dump(state, f)

loaded = tff_engine.load_state()
room = next(r for r in loaded["rooms"] if r["id"] == "r-threshold")
check(room.get("allowed_species") == [],
      "a park saved as a cat room reopens as OPEN, not ['cat']",
      room.get("allowed_species"))

# --- Open means open: any species may live there. ---
for sid in ("dog", "cat", "bird"):
    if sid in tff_engine.SPECIES_DATA:
        check(tff_engine.room_allows_species(room, sid),
              f"an open room accepts {sid}")
check(tff_engine.room_allows_species(room, "dog"),
      "the dogs that kin designed it for can get in")

# --- A room with allowed_species absent entirely resolves the same way. ---
state2 = tff_engine.new_state()
state2["rooms"] = [{
    "id": "r-none",
    "name": "threshold 6",
    "type": rid,
    "creatures": [],
    "slot_count": 4,
}]
with open(tff_engine.STATE_FILE, "w", encoding="utf-8") as f:
    json.dump(state2, f)
loaded2 = tff_engine.load_state()
room2 = next(r for r in loaded2["rooms"] if r["id"] == "r-none")
check(room2.get("allowed_species") == [],
      "a room with no allowed_species at all is open too",
      room2.get("allowed_species"))

# --- Open must NOT mean "no rules anywhere": a claimed type still restricts. ---
indoor_compat = tff_engine.room_type_compatible_species("indoor")
check(indoor_compat != [], "indoor is claimed by somebody", indoor_compat)
indoor_room = {"type": "indoor", "allowed_species": list(indoor_compat)}
stranger = next((s for s in tff_engine.SPECIES_DATA
                 if s not in indoor_compat), None)
if stranger:
    check(not tff_engine.room_allows_species(indoor_room, stranger),
          f"a claimed room type still refuses {stranger}")
check(tff_engine.room_allows_species(indoor_room, indoor_compat[0]),
      f"and still accepts {indoor_compat[0]}")

print()
if _failures:
    print(f"{len(_failures)} FAILURE(S)")
    sys.exit(1)
print("all clean")
