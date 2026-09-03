"""restore_park_smoke -- putting a copy back, without ever losing the one
that was there.

The companion to dev/backups_list_smoke.py, and written the same day for the
same reason: a park was lost on 2026-09-02 because something replaced a save
without keeping the old one. So the order inside `restore` is the whole
point -- the CURRENT park is copied aside BEFORE the chosen copy is written,
and if anything goes wrong nothing is touched at all. A rescue that can lose
a park is not a rescue.

WHAT THIS FILE GUARDS:

  1. `restore <date>` puts that copy back, and the park really is the old one
     afterwards -- checked by reading the save, not by trusting the reply.
  2. It keeps what was there first, as a copy you can name.
  3. A bare `restore` asks which, and lists them, rather than picking.
  4. A date matching more than one copy ASKS instead of guessing. Guessing
     wrong here overwrites a park.
  5. A date matching nothing says so, and still shows what there is.
  6. A copy that cannot be READ is refused outright and the park is left
     exactly as it was -- writing an unreadable file over a park is the
     original accident, and the rescue must not repeat it.

Run from the project root:   python dev/restore_park_smoke.py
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


def park(rooms, per_room, village=0):
    st = E.new_state()
    st["rooms"] = [
        {"id": "r%d" % i, "name": "Room %d" % i, "type": "indoor",
         "slot_count": 8, "meters": {},
         "creatures": [E.new_creature("cat", "F") for _ in range(per_room)]}
        for i in range(rooms)]
    st["village"] = [E.new_creature("cat", "M") for _ in range(village)]
    st["village_name"] = "the village"
    return st


def rooms_on_disk(save):
    return len(json.loads(pathlib.Path(save).read_text(encoding="utf-8"))
               .get("rooms", []))


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    # The scheduled copies are auto_backup_smoke's business. Off here, so
    # this file is testing the list and nothing else -- otherwise a copy
    # taken mid-run joins the list and the counts move under it.
    E.SETTINGS["backup_every_seconds"] = 0

    tmp = pathlib.Path(tempfile.mkdtemp())
    save = tmp / "park.json"
    save.write_text(json.dumps(park(2, 1)), encoding="utf-8")   # today: 2 rooms
    sp = str(save)

    # Dated for real: the list shows a file's own date, so a test that asks
    # for "19 August" must hand it a file actually stamped 19 August. The
    # first draft used "25 hours ago" and then typed a date, which is the
    # test not modelling the thing it is testing.
    import os, time as _t
    AUG19 = _t.mktime((2026, 8, 19, 12, 52, 7, 0, 0, -1))
    AUG19_LATE = _t.mktime((2026, 8, 19, 23, 59, 59, 0, 0, -1))
    old = tmp / "park.json.before-reset-20260819-125207.bak"
    old.write_text(json.dumps(park(12, 6, village=17)), encoding="utf-8")
    os.utime(old, (AUG19, AUG19))

    # --- 3: bare restore asks, and lists -----------------------------------
    r = P.command(sp, "bring back", who="T")
    check("which copy" in r.lower() and "12 rooms" in r.lower(),
          "a bare 'bring back' asks which, and shows what there is", r[:200])
    check(rooms_on_disk(sp) == 2,
          "...and has not touched the park", rooms_on_disk(sp))

    # --- 5: a date matching nothing ----------------------------------------
    r = P.command(sp, "bring back 3 January", who="T")
    check("couldn't find" in r.lower() and "12 rooms" in r.lower(),
          "a date matching nothing says so, and still lists them", r[:200])
    check(rooms_on_disk(sp) == 2,
          "...and still has not touched the park", rooms_on_disk(sp))

    # --- 1 + 2: the real thing ---------------------------------------------
    r = P.command(sp, "bring back 19 August", who="T")
    low = r.lower()
    check("12 rooms" in low and "72 animals" in low,
          "it says what came back", r[:200])
    check(rooms_on_disk(sp) == 12,
          "and the park on disk really IS the old one now", rooms_on_disk(sp))
    kept = sorted(p for p in tmp.iterdir() if "before-restore" in p.name)
    check(bool(kept) and rooms_on_disk(kept[0]) == 2,
          "what was there first was kept, and is the park that was replaced",
          [p.name for p in kept])
    check("kept what was here first" in low or "kept" in low,
          "...and the reply says so, so it isn't a silent swap", r[:200])

    # --- 4: two copies matching one phrase ---------------------------------
    twin = tmp / "park.json.before-reset-20260819-235959.bak"
    twin.write_text(json.dumps(park(3, 1)), encoding="utf-8")
    os.utime(twin, (AUG19_LATE, AUG19_LATE))
    before = rooms_on_disk(sp)
    r = P.command(sp, "bring back 19 August", who="T")
    check("more than one" in r.lower() and rooms_on_disk(sp) == before,
          "a date matching two copies asks, and changes nothing", r[:160])

    # --- 6: an unreadable copy is refused, park untouched -------------------
    bad = tmp / "park.json.unreadable-20260902-030000.bak"
    bad.write_text('{"rooms": [{"name": "half a ro', encoding="utf-8")
    os.utime(bad, (_t.time() - 100, _t.time() - 100))
    before = rooms_on_disk(sp)
    r = P.command(sp, "bring back 02 September", who="T")
    check("can't be read" in r.lower() and rooms_on_disk(sp) == before,
          "an unreadable copy is refused and the park is left alone",
          "%s | rooms=%s" % (r[:90], rooms_on_disk(sp)))

    for key in ("restore_which", "restore_no_match", "restore_several",
                "restore_done", "restore_unreadable", "restore_failed"):
        check(key in A.DEFAULT_ANNOUNCEMENTS and key in A._ANNOUNCEMENT_DOCS,
              "'%s' is shipped and documented" % key)

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("restore_park_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
