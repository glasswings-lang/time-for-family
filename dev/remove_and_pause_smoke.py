"""remove_and_pause_smoke -- two real gaps closed 2026-09-02.

Found the same night, the honest way: playing the actual live game against
a real server, not guessing at phrasing. Both were confirmed completely
unreachable (checked against the real 207-word vocabulary, not a hunch)
before being built:

  1. `remove <room>` -- taking a room apart, refunding what it cost to
     build (read fresh from the room type) plus anything spent expanding
     it (via the same `slot_spend` history `shrink` already refunds from).
     Never evicts -- refuses if anyone still lives there.
  2. `pause` / `resume` -- stopping the park's clock. Both apply_elapsed_time
     and the server's tick_world check the same `state["time_paused"]` flag
     and skip decay identically -- see the comments on both, and
     dev/meter_draw_smoke.py for why two clocks must never be allowed to
     quietly disagree.

WHAT THIS FILE GUARDS:

  1. `remove` refunds the build recipe, correctly pluralized.
  2. `remove` refuses an occupied room, kindly, and evicts nobody.
  3. `pause` genuinely stops decay (measured via a real elapsed window
     applied through `apply_elapsed_time`, not a real sleep).
  4. `resume` picks decay back up, and does NOT dump the paused window as a
     lump catch-up -- last_tick moved forward the whole time it was paused.
  5. Every line here is the player's -- registered, documented.

Run from the project root:   python dev/remove_and_pause_smoke.py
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

    # ---- 1 & 2. remove refunds, and refuses when occupied ----------------
    st = E.new_state()
    st["inventory"] = {"common": {"stick": 20, "leaf": 20, "acorn": 20},
                        "uncommon": {}, "objects": {}, "treasures": {}}
    save = write(st)
    P.command(save, "build indoor", who="T")
    room_name = load(save)["rooms"][0]["name"]
    before_sticks = load(save)["inventory"]["common"].get("stick", 0)

    st1 = load(save)
    st1["rooms"][0]["creatures"] = [
        {"id": "c1", "name": "Mochi", "species": "cat", "sex": "F",
         "pair_id": None, "age_seconds": 1000.0, "affection": 0.5,
         "mature_at": time.time() - 100}]
    pathlib.Path(save).write_text(json.dumps(st1), encoding="utf-8")
    r = P.command(save, "remove %s" % room_name, who="T")
    check("living in it" in r.lower(),
          "remove refuses a room with a creature in it", r[:100])
    check(len(load(save)["rooms"]) == 1,
          "...and the room is still there", len(load(save)["rooms"]))

    st2 = load(save)
    st2["rooms"][0]["creatures"] = []
    pathlib.Path(save).write_text(json.dumps(st2), encoding="utf-8")
    P.command(save, "go %s" % room_name, who="T")
    r = P.command(save, "remove here", who="T")
    check("for good?" in r and len(load(save)["rooms"]) == 1,
          "it asks first, and nothing has happened yet", r[:100])
    r = P.command(save, "no", who="T")
    check("never mind" in r.lower() and len(load(save)["rooms"]) == 1,
          "no: the room stays", r[:100])
    P.command(save, "remove %s" % room_name, who="T")
    r = P.command(save, "yes", who="T")
    check("is gone" in r.lower(), "an empty room removes cleanly", r[:100])
    check(len(load(save)["rooms"]) == 0 and "is gone" in r.lower(),
          "...and it's actually out of the park, not just said to be",
          len(load(save)["rooms"]))
    after_sticks = load(save)["inventory"]["common"].get("stick", 0)
    check(after_sticks == 20 and before_sticks == 16,
          "every stick spent on the build (20 -> 16) came back (-> 20)",
          "before_build_spend=%d after_remove=%d"
          % (before_sticks, after_sticks))
    check("leaves" in r.lower() and "leafs" not in r.lower(),
          "...pluralized properly (leaves, not leafs)", r)

    # ---- 3. pause genuinely stops decay -----------------------------------
    st3 = E.new_state()
    room = {"id": "r1", "name": "the fish tank", "type": "aquatic",
            "creatures": [{"id": "f1", "name": "Fin", "species": "fish",
                            "sex": "F", "pair_id": None, "age_seconds": 10.0,
                            "affection": 0.5,
                            "mature_at": time.time() - 100}],
            "slot_count": 4, "meters": {"food": 1.0}}
    st3["rooms"] = [room]
    save3 = write(st3)
    P.command(save3, "pause", who="T")
    st3 = load(save3)
    st3["last_tick"] = time.time() - 3600 * 24   # a day, backdated
    pathlib.Path(save3).write_text(json.dumps(st3), encoding="utf-8")
    before = load(save3)["rooms"][0]["meters"]["food"]
    P.command(save3, "look", who="T")             # any command re-applies time
    after = load(save3)["rooms"][0]["meters"]["food"]
    check(after == before,
          "paused: a full day of backdated time changes nothing",
          "before=%.4f after=%.4f" % (before, after))

    # ---- 4. resume picks decay back up, doesn't dump the paused window ---
    r = P.command(save3, "resume", who="T")
    check("moving again" in r.lower(), "resume says so", r[:80])
    st3 = load(save3)
    check(st3.get("time_paused") is False, "...and the flag is actually off",
          st3.get("time_paused"))
    before2 = st3["rooms"][0]["meters"]["food"]
    # If the paused day had been dumped as a catch-up window, this next
    # command (a normal few-millisecond gap) would ALSO drain a full day.
    P.command(save3, "look", who="T")
    after2 = load(save3)["rooms"][0]["meters"]["food"]
    check(abs(before2 - after2) < 0.01,
          "resume doesn't replay the paused stretch as a lump catch-up",
          "before=%.4f after=%.4f" % (before2, after2))
    check(after2 < before, "...but decay IS moving again now",
          "was %.4f, now %.4f" % (before, after2))

    # ---- 5. every line is the player's ------------------------------------
    for key in ("remove_which_room", "remove_occupied", "remove_done",
                "time_paused", "time_resumed", "time_already_paused",
                "time_already_running"):
        check(key in A.DEFAULT_ANNOUNCEMENTS and key in A._ANNOUNCEMENT_DOCS,
              "'%s' is shipped and documented" % key)

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("remove_and_pause_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
