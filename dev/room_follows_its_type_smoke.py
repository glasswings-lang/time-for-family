"""A room's meters follow the type it was built from.

The keeper, the morning of 2026-08-19. It edited the Sunbeam Nook room type from a
meter called "Glimmers" (which a wrong answer to an earlier question had put
there) to Light / Warmth / Reflectivity. The game said:

    Lovely -- changed the Sunbeam Nook's what you look after.

The type on disk was rewritten correctly, at 10:45:50, exactly as asked. And
`glimmer depths` -- six glimmers living in it -- went on saying:

    Care: Glimmers full.

for the rest of the morning. `reload` did not help, because nothing was stale:
a room carries its OWN copy of its meters and nothing ever reconciled them
against the type. The edit worked, the reply was true, and the game looked
broken. Its words: "so I don't know if the fix took".

A room's `allowed_species` has been re-derived from its type on every load for
a long time. Meters never were. This is that same rule for the other half of a
room type.

What's pinned:

- a room whose type gained a meter has it, next load
- **it arrives FULL.** An existing park that woke up to three empty meters and
  animals that can't breed would be a worse bug than the one being fixed --
  same reasoning as the meter_draw scale, no existing park may get harsher
- a meter the type no longer declares is dropped, and takes its refill
  timestamp with it
- **a value the player already had is NOT reset.** Reconciling must not double
  as a refill; that would make every reload a free top-up
- a type with no meters at all leaves the room untouched, so a park whose
  types failed to load is not blanked
- the whole thing survives a real save/load through the engine, which is where
  it has to work

Run from project root:   python dev/room_follows_its_type_smoke.py
Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import json
    import tff_engine

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_room_type_smoke_"))
    ud = tmp / "user_data"
    td, ty = ud / "text", ud / "types"
    shutil.copytree(ROOT / "assets" / "types", ty)
    shutil.copytree(ROOT / "assets" / "text", td)
    tff_engine.USER_DATA_DIR = ud
    tff_engine.TEXT_DIR = td
    tff_engine.TYPES_DIR = ty
    tff_engine.SPECIES_DIR = ty / "species"
    tff_engine.ROOM_TYPES_DIR = ty / "room_types"
    tff_engine.STATE_FILE = tmp / "park.json"
    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_engine.load_announcements(td)

    def retype_indoor(meters):
        """Rewrite the indoor type's meters on disk and reload the types --
        exactly what `edit type` does, minus the walkthrough."""
        p = ty / "room_types" / "indoor.json"
        spec = json.loads(p.read_text(encoding="utf-8"))
        spec["meters"] = [
            {"key": k, "label": k.title(), "verb_present": "Refill",
             "verb_past": "Refilled", "low_word": "low in",
             "empty_word": "empty", "full_word": "full",
             "decay_seconds": 86400}
            for k in meters]
        p.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        tff_engine.load_types()

    def fresh_park():
        st = tff_engine.new_state()
        # Seed the meters the way build_new_room does -- straight off the
        # type spec -- so this runs identically on code that has never heard
        # of reconcile_room_meters.
        keys = [m["key"] for m in
                tff_engine.ROOM_TYPES.get("indoor", {}).get("meters", [])]
        st["rooms"] = [{"id": "room_1", "name": "the parlour", "type": "indoor",
                        "slots": 4, "creatures": [],
                        "meters": {k: 1.0 for k in keys},
                        "meter_last_refilled": {}}]
        tff_engine.save_state(st)
        return st

    # --- a room built under the old type ---------------------------------
    retype_indoor(["food", "water", "litter"])
    fresh_park()
    st = tff_engine.load_state()
    room = st["rooms"][0]
    check(sorted(room["meters"]) == ["food", "litter", "water"],
          "a new room starts with its type's meters",
          sorted(room["meters"]))

    # Let one run down, so the next check can tell reconcile from a refill.
    room["meters"]["water"] = 0.25
    tff_engine.save_state(st)

    # --- the type is edited underneath it --------------------------------
    print("\nthe type is edited while the room is standing")
    retype_indoor(["food", "water", "sunlight"])
    st = tff_engine.load_state()
    room = st["rooms"][0]
    check("sunlight" in room["meters"] and "litter" not in room["meters"],
          "the new meter arrived and the dropped one is gone",
          sorted(room["meters"]))
    check(room["meters"].get("sunlight") == 1.0,
          "and it arrived FULL -- nobody wakes up to a wall of neglect",
          room["meters"].get("sunlight"))
    check(abs(room["meters"].get("water", 1.0) - 0.25) < 0.01,
          "a meter the player had already run down keeps its value -- "
          "reconciling is not a free refill",
          room["meters"].get("water"))

    # --- the refill timestamp goes with the dropped meter ----------------
    print("\nhousekeeping")
    st = tff_engine.load_state()
    room = st["rooms"][0]
    room["meter_last_refilled"]["litter"] = 12345.0
    tff_engine.save_state(st)
    retype_indoor(["food", "water"])
    st = tff_engine.load_state()
    tff_engine.save_state(st)        # reconcile happens on load; persist it
    room = st["rooms"][0]
    check("food" in room["meters"] and "litter" not in room.get("meter_last_refilled", {}),
          "a dropped meter takes its refill timestamp with it",
          sorted(room.get("meter_last_refilled", {})))

    # --- a type with no meters must not blank the room -------------------
    print("\nthe careful branch")
    st = tff_engine.load_state()
    tff_engine.save_state(st)        # ditto -- compare like with like
    before = dict(st["rooms"][0]["meters"])
    retype_indoor([])
    room = tff_engine.load_state()["rooms"][0]
    check(room["meters"] == before and len(before) > 0,
          "a type declaring NO meters leaves the room alone -- a park whose "
          "types failed to load must not be blanked",
          f"{room['meters']} vs {before}")

    # --- and it reports what it did, for the reply to use ----------------
    print("\nit can say what it did")
    retype_indoor(["food", "water", "nest"])
    st = tff_engine.load_state()
    room = st["rooms"][0]
    room["meters"].pop("nest", None)          # pretend it hasn't reconciled yet
    fn = getattr(tff_engine, "reconcile_room_meters", None)
    added, removed = fn(room) if fn else (None, None)
    check(added == ["nest"] and removed == [],
          "it returns what changed, so a reply can name it instead of "
          "reporting only on the invisible template",
          f"added={added} removed={removed}")

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All room-follows-its-type checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
