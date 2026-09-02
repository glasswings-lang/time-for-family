"""species_profile_rooms_smoke -- looking an animal up says where it lives in
WORDS, not in the internal key.

Typing a species name prints its profile, ending with "They live in: ...".
That line printed `spec["compatible_room_types"]` raw -- the ids -- so a
chinchilla read out as "They live in: chinchilla_nook." and an ai as
"server_room". Every other place in the park that shows a room type has
always used its display name; this one line never did, on shipped species
as much as invented ones.

It matters more here than it looks. This is a line a screen reader says
aloud, and an underscore is either spoken or swallowed -- neither of which
is the room's name. It is the same raw-internal-id wart that had already
been reworded out of two announcements (the expecting-pair warning and the
resting-pair one), just in a place the announcement audit could not see,
because nothing here is an unused template: the line was live and wrong.

WHAT THIS FILE GUARDS:

  1. A room type whose id carries an underscore is named properly.
  2. The name comes from the room type's own `name`, so renaming the type
     renames it here too -- it is not a prettifier that strips underscores
     and title-cases, which would go on being wrong the moment a keeper
     renamed a room.

Run from the project root:   python dev/species_profile_rooms_smoke.py
Sandboxed. Exit 0 = clean.
"""

import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as P  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = pathlib.Path(tempfile.mkdtemp()) / "p.json"
    save.write_text(json.dumps(E.new_state()), encoding="utf-8")
    save = str(save)

    # Shipped data has no underscored room type (aquatic, aviary, glade,
    # indoor, outdoor), so the case is built here. Written to DISK, not just
    # into the live dicts: every turn re-reads the types, so an in-memory
    # injection is gone by the time the command runs.
    nook = pathlib.Path(E.ROOM_TYPES_DIR) / "cosy_nook.json"
    cat_path = pathlib.Path(E.SPECIES_DIR) / "cat.json"
    cat_before = cat_path.read_text(encoding="utf-8")
    spec = json.loads((pathlib.Path(E.ROOM_TYPES_DIR) / "indoor.json")
                      .read_text(encoding="utf-8"))
    spec["id"] = "cosy_nook"          # keyed by the id INSIDE the file
    spec["name"] = "Cosy Nook"
    nook.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    cat_spec = json.loads(cat_before)
    cat_spec["compatible_room_types"] = ["cosy_nook"]
    cat_path.write_text(json.dumps(cat_spec, indent=2), encoding="utf-8")
    E.load_types()
    try:
        # --- 1: the underscore id never reaches the player ---------------
        # Both halves in one expression: an empty or crashed reply has no
        # underscore in it either, and would pass an absence alone.
        r = P.command(save, "cat", who="T")
        check("Cosy Nook" in r and "cosy_nook" not in r,
              "a room type with an underscore is named in words, not by its "
              "id", r[-160:])

        # --- 2: it follows the room type's own name ----------------------
        # Not a prettifier. Rename the type and the profile must follow --
        # the whole reason the display name is a field a keeper can edit.
        spec["name"] = "The Snug"
        nook.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        E.load_types()
        r2 = P.command(save, "cat", who="T")
        check("The Snug" in r2 and "cosy_nook" not in r2,
              "renaming the room type renames it in the profile too", r2[-160:])
    finally:
        cat_path.write_text(cat_before, encoding="utf-8")
        nook.unlink(missing_ok=True)
        E.load_types()

    # --- 3: shipped data reads as words too ------------------------------
    # 'indoor' has no underscore to trip over, and was still the raw key --
    # the room's name is "Indoor". Proves the fix reads the name field
    # rather than only rescuing ids that look ugly.
    r3 = P.command(save, "cat", who="T")
    check("They live in: Indoor." in r3,
          "a shipped species names its home the way the park does elsewhere",
          r3[:200])

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("species_profile_rooms_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
