"""backups_list_smoke -- you can see what copies of your park exist, and what
is in each one, without opening a single file.

Written 2026-09-02, the day a park was lost. Every copy that could have
helped was sitting in the same folder the whole time, under names like
`server_park.json.before-reset-20260819-125207.bak` -- and the only person
who needed to read them could not:

    "I wish it organized him better. It's a fucking mess in there. I mean, I
     can't even figure out what's what."

The fix is not a tidier naming scheme. It is the park SAYING what is in each
one, because a date and a count of rooms and animals is what actually tells
you which copy is the one you want back.

WHAT THIS FILE GUARDS:

  1. `backups` lists the copies, newest first, with how many rooms and
     animals are in each -- so two copies can be told apart.
  2. A park with no copies says so kindly, rather than showing an empty list.
  3. A file in the same folder that is NOT a park (the aliases store keeps
     its own .bak) is not listed as one. Counting somebody else's backup as
     a park is a lie in a list whose whole job is telling them apart.
  4. A copy that cannot be read is still LISTED, as unreadable. Staying
     quiet about a file it could not parse is exactly what cost the park.
  5. Every line comes from announcements.txt, so the keeper can reword it.

Run from the project root:   python dev/backups_list_smoke.py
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
import tff_announcements as A  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def park(rooms, animals_per_room, village=0):
    st = E.new_state()
    st["rooms"] = [
        {"id": "r%d" % i, "name": "Room %d" % i, "type": "indoor",
         "slot_count": 8, "meters": {},
         "creatures": [E.new_creature("cat", "F") for _ in range(animals_per_room)]}
        for i in range(rooms)]
    st["village"] = [E.new_creature("cat", "M") for _ in range(village)]
    st["village_name"] = "the village"
    return st


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    # The scheduled copies are auto_backup_smoke's business. Off here, so
    # this file is testing the list and nothing else -- otherwise a copy
    # taken mid-run joins the list and the counts move under it.
    # (In the park: opening it reads its own settings.)
    off = {"backup_every_seconds": 0}

    tmp = pathlib.Path(tempfile.mkdtemp())
    save = tmp / "park.json"
    save.write_text(json.dumps(dict(park(1, 1), settings=off)), encoding="utf-8")
    sp = str(save)

    # --- 2: nothing kept yet, and it says so ------------------------------
    r = P.command(sp, "backups", who="T")
    check("no copies" in r.lower() and "reset" in r.lower(),
          "a park with no copies says so, and says when one gets kept", r[:140])

    # --- 1: two copies, told apart by what is IN them ---------------------
    (tmp / "park.json.before-reset-20260819-125207.bak").write_text(
        json.dumps(park(12, 6, village=17)), encoding="utf-8")
    (tmp / "park.json.before-reset-20260820-103220.bak").write_text(
        json.dumps(park(1, 11)), encoding="utf-8")
    # 3: somebody else's backup, in the same folder, parses but is not a park
    (tmp / "park.json.aliases.json.before-clear.bak").write_text(
        json.dumps({"T": {"the cottage": "Room 1"}}), encoding="utf-8")
    # 4: and one that cannot be read at all
    (tmp / "park.json.unreadable-20260902-030000.bak").write_text(
        '{"rooms": [{"name": "half a ro', encoding="utf-8")

    r = P.command(sp, "backups", who="T")
    low = r.lower()
    check("72 animals" in low and "12 rooms" in low,
          "a copy says how many rooms and animals are in it", r[:400])
    check("12 rooms" in low and "11 animals" in low,
          "...and two copies can be told apart by that", r[:400])
    check("17 in the village" in low and "12 rooms" in low,
          "the village count is carried too, when there is one", r[:400])
    check("1 room," in low and "1 rooms," not in low,
          "one room reads as 'room', not 'rooms'", r[:400])
    check("12 rooms" in low and "cottage" not in low,
          "a .bak that is not a park is not listed as one", r[:400])
    check("can't be read" in low and "12 rooms" in low,
          "a copy it cannot read is still listed, as unreadable", r[:400])

    # --- 5: the keeper's words, not ours ----------------------------------
    path = pathlib.Path(E.TEXT_DIR) / "announcements.txt"
    with open(path, "a", encoding="utf-8") as f:
        f.write("\nbackups_header: MY OWN WORDING ({count}):\n")
    E.load_announcements(E.TEXT_DIR)
    r2 = P.command(sp, "backups", who="T")
    check("MY OWN WORDING" in r2 and "12 rooms" in r2.lower(),
          "the heading comes from announcements.txt, so it can be reworded",
          r2[:200])

    for key in ("backups_none", "backups_header", "backups_row",
                "backups_village", "backups_unreadable_row",
                "backups_and_more"):
        check(key in A.DEFAULT_ANNOUNCEMENTS and key in A._ANNOUNCEMENT_DOCS,
              "'%s' is shipped and documented" % key)

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("backups_list_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
