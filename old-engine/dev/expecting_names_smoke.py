"""The expecting list says WHO is expecting.

The keeper, reading its own park, asked why the expecting pairs were not being
named. The list answered:

    Expecting babies soon:
      - a cat pair in the living room (3 on the way), arriving in 29 minutes

Every expecting record carries its babies, and every baby carries `parent_ids`.
The engine has had `find_parents_of` the whole time. The row never asked. This
is the identical miss to `due_at` -- a field present on every record since the
feature existed, that nothing printed -- in the SAME function, one commit
earlier. That's why this smoke exists rather than a one-line fix: the shape
repeats, so it needs something that fails when it repeats again.

What's pinned:

- both parents named, in the wording the keeper chose
- the fallback when a parent can't be found is the OLD row, unchanged -- so a
  park that reworded `expecting_row` keeps its words
- one findable parent counts as neither. "Rosey is expecting" when Felix is
  simply in another room reads as though he's gone, which is a sadder sentence
  than the game means
- both new lines are registered, or they never reach announcements.txt and are
  uneditable forever (the registry rule, which is at 0 and stays there)

Run from project root:   python dev/expecting_names_smoke.py
Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile
import time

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
    import tff_play
    import tff_play_core
    import tff_engine
    import tff_announcements

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_expecting_smoke_"))
    ud = tmp / "user_data"
    td, ty = ud / "text", ud / "types"
    shutil.copytree(ROOT / "assets" / "types", ty)
    shutil.copytree(ROOT / "assets" / "text", td)
    tff_engine.USER_DATA_DIR = ud
    tff_engine.TEXT_DIR = td
    tff_engine.TYPES_DIR = ty
    tff_engine.SPECIES_DIR = ty / "species"
    tff_engine.ROOM_TYPES_DIR = ty / "room_types"
    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_engine.load_announcements(td)
    tff_play_core._content_loaded = True

    save = tmp / "expecting.json"
    save_s = str(save)
    tff_play_core._ALIASES_PATH_OVERRIDE = tmp / "aliases.json"

    def do(cmd):
        return tff_play.command(save_s, cmd)

    # --- a park with a room, two cats, and a litter on the way -----------
    do("look")
    tff_engine.STATE_FILE = save
    st = tff_engine.load_state()
    inv = st.setdefault(
        "inventory",
        {"common": {}, "uncommon": {}, "objects": {}, "treasures": {}})
    for nm in tff_engine.ITEMS_COMMON:
        inv["common"][nm] = 999
    for nm in tff_engine.ITEMS_UNCOMMON:
        inv["uncommon"][nm] = 999
    tff_engine.save_state(st)
    do("build an indoor room called the living room")
    do("adopt cat")

    def make_expecting(parent_ids):
        """Put one litter on the way, fathered by whoever is named."""
        st = tff_engine.load_state()
        room = st["rooms"][0]
        st["expecting"] = [{
            "id": "exp1",
            "from_pair": "p1",
            "room_id": room["id"],
            "species": "cat",
            "due_at": time.time() + 1800,
            "babies": [{"id": "b%d" % i, "name": n, "species": "cat",
                        "sex": "F", "parent_ids": list(parent_ids)}
                       for i, n in enumerate(("Theo", "Maple", "Coco"))],
        }]
        tff_engine.save_state(st)
        return [c["name"] for c in room["creatures"]]

    st = tff_engine.load_state()
    cats = st["rooms"][0]["creatures"]
    both = [c["id"] for c in cats[:2]]
    name_a, name_b = cats[0]["name"], cats[1]["name"]

    # --- both parents there ----------------------------------------------
    make_expecting(both)
    r = do("look expecting")
    check(name_a in r and name_b in r,
          "both parents are named in the row", r[:200])
    check("cats)" in r and "pair" not in r,
          "the shorter shape the keeper chose: the kind in brackets, no 'a cat pair'", r[:200])
    check("3 on the way" in r and "(3 on the way)" not in r,
          "the count loses its brackets so the line has only one pair",
          r[:200])
    check("living room" in r and "arriving in" in r,
          "where and when survived the rewrite", r[:200])

    # --- a parent who can't be found -------------------------------------
    # The old row, word for word, so a reworded announcements.txt still holds.
    make_expecting(["gone1", "gone2"])
    r = do("look expecting")
    check("cat pair" in r and name_a not in r,
          "no parents findable -> the original unnamed row", r[:200])

    # --- exactly one findable parent -------------------------------------
    make_expecting([both[0], "gone2"])
    r = do("look expecting")
    check("cat pair" in r and name_a not in r,
          "one parent findable still counts as neither -- naming one alone "
          "reads as though the other is gone", r[:200])

    # --- the words are editable, or they aren't words --------------------
    for key in ("expecting_row_named", "expecting_how_many_plain"):
        check(key in tff_announcements.DEFAULT_ANNOUNCEMENTS
              and key in tff_announcements._ANNOUNCEMENT_DOCS
              and "expecting_row" in tff_announcements.DEFAULT_ANNOUNCEMENTS,
              f"{key} is shipped AND documented, so it reaches "
              f"announcements.txt (control: a key that was always there is "
              f"found by the same lookup)")

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All expecting-names checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
