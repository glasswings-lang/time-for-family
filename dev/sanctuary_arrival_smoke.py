"""sanctuary_arrival_smoke -- a disabled retiree's arrival at the village,
said every time it happens, not silently dropped.

Found 2026-09-02, playing the actual game rather than guessing: the keeper
remembered emigration used to work and asked for it to be checked against a
real save, not theorized about. Three real bugs, stacked:

  1. wild_emigration_pass's only call site always passed elapsed_seconds=0,
     which zeroes the WILD-emigration chance by design (the comment there
     explained why) -- but no other call site existed anywhere to run it
     with real time, so nobody ever emigrated to the wild at all, live or
     offline. Fixed by capping the chance's compounding at one check's
     worth inside the function itself (see its n_checks clamp), so the
     caller can safely use real elapsed time always.
  2. The disabled-retiree half (sanctuary_arrivals) WAS being computed and
     WAS reaching tff_play_news.py, then unpacked into a variable
     (`to_village`) that nothing ever read. Fixed with a durable record
     (tff_engine.sanctuary_entry, appended to state["sanctuary_log"]
     unconditionally, inside the pass itself -- not dependent on any
     announcer downstream ever existing) plus a real announcer
     (_sanctuary_note) wired into every command, mirroring how
     _departure_note already covers wild emigration through `remembered`.
  3. That announcer's first draft re-read the save file from disk to see
     what changed -- which missed a read-only command's own emigration,
     because a `look` defers its write until the command already
     finished (see tff_play_turn._save_later). Fixed by reading the
     live, already-ticked state through `_load` instead of the disk.

WHAT THIS FILE GUARDS:

  1. A disabled elder past retirement age gets moved to the village.
  2. It's written to state["sanctuary_log"] permanently -- not just
     handed to a caller that might drop it.
  3. The announcement fires on the SAME turn, through a plain `look` --
     the exact read-only case that silently ate it before.
  4. A second `look` right after says nothing new (it's not repeated).
  5. Every line is the player's -- registered, documented.

Run from the project root:   python dev/sanctuary_arrival_smoke.py
Sandboxed. Exit 0 = clean.
"""

import json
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
import tff_announcements as A  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def write(st):
    save = pathlib.Path(tempfile.mkdtemp()) / "p.json"
    save.write_text(json.dumps(st), encoding="utf-8")
    return str(save)


def load(save):
    return json.loads(pathlib.Path(save).read_text(encoding="utf-8"))


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)

    st = E.new_state()
    cat = E.new_creature("cat", "F")
    cat["age_seconds"] = 10 ** 9        # long past retirement
    cat["disability"] = "blind"         # a real, emigration-blocking one
    room = {"id": "r1", "name": "Room", "type": "indoor",
            "creatures": [cat], "slot_count": 4, "meters": {}}
    st["rooms"] = [room]
    st["last_tick"] = time.time() - 5
    save = write(st)

    r = P.command(save, "look", who="T")
    check("retired to" in r and "Village" in r,
          "the arrival is announced on a plain, read-only 'look'", r[:120])
    check(r.index("retired to") < r.index("Rooms"),
          "...and it leads the reply, before the room listing", r[:120])

    after = load(save)
    # Left the room AND turned up at the village, in one expression: an empty
    # room on its own is equally true of a creature that simply vanished.
    check(len(after["rooms"][0]["creatures"]) == 0
          and len(after.get("village", [])) == 1,
          "...and the creature actually left the room, for the village",
          after["rooms"][0]["creatures"])
    check(len(after.get("village", [])) == 1,
          "...and actually arrived at the village", after.get("village"))
    log = after.get("sanctuary_log", [])
    check(len(log) == 1 and log[0].get("name") == cat["name"],
          "...and it's written down permanently, not just announced", log)

    r2 = P.command(save, "look", who="T")
    check("Rooms" in r2 and "retired to" not in r2,
          "a second look still answers, and doesn't repeat the announcement",
          r2[:120])

    for key in ("sanctuary_arrival_one", "sanctuary_arrival_many"):
        check(key in A.DEFAULT_ANNOUNCEMENTS and key in A._ANNOUNCEMENT_DOCS,
              "'%s' is shipped and documented" % key)

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("sanctuary_arrival_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
