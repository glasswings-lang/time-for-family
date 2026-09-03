"""auto_backup_smoke -- the park keeps copies of itself on a clock, and prunes
only the ones it made.

The third of the three written on 2026-09-02, the day a park was lost. The
first two (backups_list, restore_park) let you READ the copies and put one
back. This one is why there will be a recent copy to put back at all: before
today the only thing in the whole game that ever made one was the `reset`
command, so the newest copy of the lost park was two weeks old.

WHAT THIS FILE GUARDS:

  1. A copy is taken when one is due, and NOT taken again straight after --
     otherwise every turn writes a file and the folder is unusable.
  2. Due-ness is read off the newest automatic copy's own date. There is no
     counter anywhere, on purpose: this runs on two clocks (a solo turn and
     the hosted heartbeat) and a counter kept in the save is a thing to drift,
     to migrate, and to lose along with the park it was protecting.
  3. Old automatic copies are pruned to `backup_keep`.
  4. **Copies made by reset, restore, or an unreadable save are NEVER
     pruned.** Those exist because something happened; they are evidence, and
     the clock has no business tidying them. This is the check most worth
     having: getting it wrong would quietly delete the very copy somebody
     is about to need.
  5. Switching it off (0) really stops it.
  6. The copies it makes are listed by `backups` like any other, so the
     scheduled ones and the event ones read as one list.

Run from the project root:   python dev/auto_backup_smoke.py
Sandboxed. Exit 0 = clean.
"""

import json
import os
import pathlib
import sys
import tempfile
import time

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


def dial(save, **kw):
    """Set a dial the way a player does -- ON THE SAVE, not just in memory.

    A turn re-reads the settings off the park, so a value poked straight into
    E.SETTINGS is gone the moment this smoke types a command. The first draft
    did that and reported two failures that were entirely its own.
    """
    p = pathlib.Path(save)
    st = json.loads(p.read_text(encoding="utf-8"))
    st.setdefault("settings", {}).update(kw)
    p.write_text(json.dumps(st), encoding="utf-8")
    E.SETTINGS.update(kw)


def autos(tmp):
    return sorted(p.name for p in tmp.iterdir() if ".auto-" in p.name)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)

    tmp = pathlib.Path(tempfile.mkdtemp())
    save = tmp / "park.json"
    st = E.new_state()
    st["rooms"] = [{"id": "r1", "name": "Room 1", "type": "indoor",
                    "slot_count": 4, "meters": {},
                    "creatures": [E.new_creature("cat", "F")]}]
    save.write_text(json.dumps(st), encoding="utf-8")
    sp = str(save)

    dial(sp, backup_every_seconds=3600, backup_keep=3)

    # --- 1: one is taken, and a second is not taken straight after ---------
    first = P.maybe_auto_backup(sp)
    check(bool(first) and len(autos(tmp)) == 1,
          "a copy is taken when one is due", autos(tmp))
    again = P.maybe_auto_backup(sp)
    check(again == "" and len(autos(tmp)) == 1,
          "and NOT taken again straight after -- one per interval",
          autos(tmp))

    # --- 2: due-ness comes off the file's own date, with no counter --------
    old_time = time.time() - 7200
    for name in autos(tmp):
        os.utime(tmp / name, (old_time, old_time))
    third = P.maybe_auto_backup(sp)
    check(bool(third) and len(autos(tmp)) == 2,
          "once the newest copy is older than the interval, another is taken",
          autos(tmp))

    # --- 4: the event copies, which must survive everything ----------------
    keepers = ["park.json.before-reset-20260819-125207.bak",
               "park.json.before-restore-20260902-140000.bak",
               "park.json.unreadable-20260902-030000.bak"]
    for k in keepers:
        (tmp / k).write_text(json.dumps(st), encoding="utf-8")
        old = time.time() - 999999
        os.utime(tmp / k, (old, old))          # older than anything pruned

    # --- 3: prune down to backup_keep --------------------------------------
    for i in range(6):
        for name in autos(tmp):
            t = time.time() - 7200
            os.utime(tmp / name, (t, t))
        P.maybe_auto_backup(sp)
    check(len(autos(tmp)) == 3,
          "automatic copies are pruned to the number you asked for",
          autos(tmp))
    survived = [k for k in keepers if (tmp / k).exists()]
    check(len(survived) == 3,
          "and the reset / restore / unreadable copies are ALL still there",
          survived)

    # --- 6: they show up in the list like any other ------------------------
    r = P.command(sp, "backups", who="T")
    check("copies of your park" in r.lower() and r.lower().count("  - ") >= 6,
          "the scheduled copies are listed alongside the event ones", r[:200])

    # --- 5: off means off ---------------------------------------------------
    dial(sp, backup_every_seconds=0)
    for name in autos(tmp):
        t = time.time() - 999999
        os.utime(tmp / name, (t, t))
    before = autos(tmp)
    check(P.maybe_auto_backup(sp) == "" and autos(tmp) == before,
          "switched off, it takes none even when long overdue", autos(tmp))

    # --- 7: a folder of your choosing --------------------------------------
    # The point of the feature: a copy on the same disk is not a backup of
    # the disk. And the check that matters is not that it WROTE there -- it
    # is that `backups` still sees the ones beside the park too, because a
    # list that quietly drops half of what exists is worse than no list.
    away = pathlib.Path(tempfile.mkdtemp()) / "on another drive"
    dial(sp, backup_every_seconds=3600, backup_keep=8,
         backup_folder=str(away))
    for name in autos(tmp):
        t = time.time() - 7200
        os.utime(tmp / name, (t, t))
    made = P.maybe_auto_backup(sp)
    check(bool(made) and away.is_dir()
          and any(p.suffix == ".bak" for p in away.iterdir()),
          "a copy goes to the folder you chose, made if it wasn't there",
          [p.name for p in away.iterdir()] if away.is_dir() else "no folder")
    r = P.command(sp, "backups", who="T")
    check("copies of your park" in r.lower() and r.lower().count("  - ") >= 7,
          "and `backups` still lists the ones beside the park as well",
          r[:160])

    # --- 8: an unusable folder falls back rather than refusing --------------
    # A backup that declines to happen because a drive is unplugged is the
    # worst of both worlds.
    dial(sp, backup_folder=str(tmp / "park.json"))   # a FILE, not a dir
    for name in autos(tmp):
        t = time.time() - 7200
        os.utime(tmp / name, (t, t))
    before = len(autos(tmp))
    P.maybe_auto_backup(sp)
    check(len(autos(tmp)) > before,
          "an unusable folder falls back to beside the park, still copying",
          autos(tmp))
    dial(sp, backup_folder="")

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("auto_backup_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
