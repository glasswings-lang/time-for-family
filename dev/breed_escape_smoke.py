"""Smoke for two fixes (2026-07-24):

  1. `breed all` AGGREGATES instead of naming every room. (Superseded on
     2026-08-03: breeding now needs you in the room, so the park-wide route
     redirects instead. The length checks survive -- see the note in the body.)
     The old code
     appended one clause per room and joined them ("Elsewhere - A: resting;
     B: no pair; ...") -- unbounded in room count, a ~600-char single line at
     ~27 rooms that lagged NVDA. The reply must now stay bounded: name the
     news, tally the quiet.

  2. A navigation command (look / where / help / rooms / park) BREAKS OUT of an
     in-progress walkthrough instead of being swallowed as an answer. The old
     code took 'look' typed inside make-a-room as the room's NAME and marched on
     to the next question -- no way out but the one magic word 'cancel'.

Both assertions are written to FAIL on the pre-fix code (verified by stashing
the fix and re-running). Run from project root: python dev/breed_escape_smoke.py
"""

import atexit
import json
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


def _sandbox():
    sys.path.insert(0, str(ROOT))
    # Never touch the real player's user_data -- see dev/_sandbox.py.
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_play
    import tff_play_core, tff_engine, tff_room_author, tff_species_author
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_be_smoke_"))
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    ud = tmp / "user_data"
    td, ty = ud / "text", ud / "types"
    shutil.copytree(ROOT / "assets" / "types", ty)
    shutil.copytree(ROOT / "assets" / "text", td)
    tff_engine.USER_DATA_DIR = ud
    tff_engine.TEXT_DIR = td
    tff_engine.TYPES_DIR = ty
    tff_engine.SPECIES_DIR = ty / "species"
    tff_engine.ROOM_TYPES_DIR = ty / "room_types"
    tff_room_author.ROOM_TYPES_DIR = ty / "room_types"
    tff_room_author.SPECIES_DIR = ty / "species"
    tff_species_author.SPECIES_DIR = ty / "species"
    tff_species_author.TEXT_DIR = td
    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_engine.load_announcements(td)
    tff_play_core._content_loaded = True
    return tff_play, tff_engine, tmp


def main():
    tff_play, tff_engine, tmp = _sandbox()

    # ---- 1. breed all stays bounded with many rooms -----------------------
    # Each room holds a bonded pair that is still too YOUNG to breed
    # (mature_at far in the future) -- a deterministic "quiet" outcome
    # (all_young) that still puts the room in the breed-all group, so the
    # aggregation path actually runs. Pre-fix this enumerated one clause per
    # room; post-fix it tallies them into one line.
    import time
    future = time.time() + 1_000_000_000
    state = tff_engine.new_state()
    N = 15
    for i in range(N):
        pid = f"p{i}"
        common = {"species": "cat", "mature_at": future, "pair_id": pid,
                  "affection": 0.9, "age_seconds": 100.0}
        pair = [dict(common, id=f"c{i}m", sex="M", name=f"Boy{i}"),
                dict(common, id=f"c{i}f", sex="F", name=f"Girl{i}")]
        state.setdefault("rooms", []).append({
            "id": f"room_{i}",
            "name": f"Test Room {i}",
            "type": "indoor",
            "slot_count": 4,
            "creatures": pair,
            "allowed_species": ["cat"],
            "meters": {"food": 1.0, "water": 1.0, "litter": 1.0},
        })
    save = str(tmp / "breed_park.json")
    with open(save, "w", encoding="utf-8") as f:
        json.dump(state, f)

    # WHAT CHANGED, 2026-08-03. 'breed all' from out in the park no longer
    # breeds every room -- breeding needs you in the room, the same rule as
    # cuddling ("in life you cannot pet a baby in another room"). So the
    # aggregated reply this section was written to bound is no longer reachable
    # by this route, and the checks below assert what the park does instead.
    #
    # The ORIGINAL worry has not gone away and is why the length check stayed:
    # one line per room was ~600 characters at 27 rooms and lagged NVDA. A
    # redirect must not become a wall either, so it is still measured.
    reply = tff_play.command(save, "breed all")
    check(bool(reply.strip()) and "Elsewhere -" not in reply,
          "the reply never enumerates room-by-room ('Elsewhere -')",
          reply[:120])
    check(bool(reply.strip()) and "Test Room 14" not in reply,
          "and never names a room individually",
          reply[:120])
    check("go to" in reply.lower() or "step into" in reply.lower(),
          "from the park it points you into a room instead of breeding them all",
          reply[:120])
    # Every phrasing, not just the one that got fixed. 'breed all' was checked
    # once and the rest assumed; they were all landing on a message about
    # tending the whole park, borrowed from the care path.
    for phrase in ("breed all", "breed everyone", "breed all rooms",
                   "breed the cats"):
        alt = tff_play.command(save, phrase)
        check("no need to tend the whole park" not in alt.lower(),
              f"{phrase!r} doesn't get the borrowed tending message", alt[:90])
        check("go to" in alt.lower() or "nowhere to breed" in alt.lower()
              or "which room" in alt.lower(),
              f"{phrase!r} says something actionable instead", alt[:90])
    # 400, not 200: the reply now NAMES the rooms to go to, which is the point
    # of it -- "go to somewhere" would be useless. Bounded by the roll-call cap
    # (six names then a tally), so it cannot grow with the park; the original
    # ~600-char wall was one line per room with no cap at all.
    check(len(reply) < 400,
          "and stays bounded -- 27 rooms once made this ~600 chars",
          f"len={len(reply)}")

    # The bounded tally still exists and is still worth guarding -- it is what
    # 'breed' inside a room with several pairs produces. Reached by standing in
    # one, now that standing there is the requirement.
    tff_play.command(save, "go to Test Room 1")
    inside = tff_play.command(save, "breed")
    check(bool(inside.strip()) and "Elsewhere -" not in inside,
          "breeding a room you're in doesn't enumerate either", inside[:120])
    check(len(inside) < 400,
          "and is bounded too", f"len={len(inside)}")

    # ---- 2. 'look' breaks OUT of the make-a-room walkthrough --------------
    save2 = str(tmp / "escape_park.json")
    with open(save2, "w", encoding="utf-8") as f:
        json.dump(tff_engine.new_state(), f)

    started = tff_play.command(save2, "make a new room")
    check("?" in started,
          "make-a-room walkthrough started (asks a question)", started[:100])
    in_flow = tff_play._get_room_session(save2)
    check(in_flow is not None, "a room walkthrough session is open")

    out = tff_play.command(save2, "look")
    check("which animals" not in out.lower() and "who lives" not in out.lower(),
          "'look' is NOT swallowed as the room name (no next question)",
          out[:120])
    check(bool(out.strip()) and tff_play._get_room_session(save2) is None,
          "'look' cleared the walkthrough session -- and it answered, so the "
          "session went because the look ran, not because nothing did")
    check(("room" in out.lower() or "park" in out.lower()
           or "nobody" in out.lower() or "no rooms" in out.lower()),
          "'look' actually ran (park/room view came back)", out[:120])

    # A following ordinary command must behave normally, not as an answer.
    after = tff_play.command(save2, "look")
    check(bool(after.strip()) and "which animals" not in after.lower(),
          "a later command is not treated as a walkthrough answer", after[:120])

    # ---- 3. the existing abort word still works (regression guard) --------
    tff_play.command(save2, "make a new room")
    dropped = tff_play.command(save2, "cancel")
    check(tff_play._get_room_session(save2) is None
          and "left those questions" in dropped,
          "'cancel' still leaves the walkthrough with a message", dropped[:120])

    print()
    if _failures:
        print(f"FAILED ({len(_failures)}): " + ", ".join(_failures))
        return 1
    print("all breed/escape smoke checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
