"""A species' needs actually run down -- and both clocks agree about it.

Second slice of docs/design/needs-actions-and-lookup-tables.md. The format and
its reader landed first; this is the part that makes a needs.txt do something.

Two things are being pinned, and the second matters more than it looks.

**Training doesn't drain.** `runs out after: never` is the whole of it. A need
with no decay is skipped entirely, forever, however long you leave the park.

**Both copies of the world's clock agree.** The park's time advances in two
places -- `apply_elapsed_time` when a command loads the save, and the server's
`tick_world` heartbeat every five seconds. They are two hand-written copies of
the same loop, and `dev/meter_draw_smoke.py` exists because a previous pair of
them drifted. So needs decay through ONE shared function called from both, and
this checks that routing the same elapsed window through either lands in the
same place. A shared call enforces the rule the room-meter loop above it can
only ask for in a comment.

Also pinned, and it is the cozy rule again: **a need nobody has ever touched
reads as FULL if it drains, and EMPTY if it is training.** Inventing "grooming"
for cats must not retroactively neglect every cat alive -- same reasoning as a
new room meter arriving full, and as the meter_draw scale. But you genuinely
have not taught anyone to sit yet, so that one starts at nothing. Same absent
value, two right answers.

Run from project root:   python dev/needs_decay_smoke.py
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
    import tff_engine as E
    import tff_server as S

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_needs_decay_"))
    ud = tmp / "user_data"
    td, ty = ud / "text", ud / "types"
    shutil.copytree(ROOT / "assets" / "types", ty)
    shutil.copytree(ROOT / "assets" / "text", td)
    E.USER_DATA_DIR = ud
    E.TEXT_DIR = td
    E.TYPES_DIR = ty
    E.SPECIES_DIR = ty / "species"
    E.ROOM_TYPES_DIR = ty / "room_types"
    E.STATE_FILE = tmp / "park.json"
    E.load_types()
    E.load_text_assets()
    E.load_announcements(td)

    d = td / "species" / "cat"
    d.mkdir(parents=True, exist_ok=True)
    (d / "needs.txt").write_text(
        "Grooming\nyou say: brush\nruns out after: 10 hours\n\n\n"
        "Sitting\nyou say: practise\nruns out after: never\n", encoding="utf-8")
    needs = {n["key"]: n for n in E.declared_needs("cat")}
    check(sorted(needs) == ["grooming", "sitting"],
          "the test species declares one draining need and one training one",
          sorted(needs))

    def park():
        return {"rooms": [{"id": "r1", "name": "the parlour", "type": "indoor",
                           "slots": 4, "meters": {}, "meter_last_refilled": {},
                           "creatures": [{"id": "c1", "name": "Tess",
                                          "species": "cat", "sex": "F",
                                          "affection": 0.5}]}],
                "village": [], "den": []}

    print("\nwhere a need stands before anyone has touched it")
    cat = park()["rooms"][0]["creatures"][0]
    check(E.creature_need_value(cat, needs["grooming"]) == 1.0,
          "a need that DRAINS starts full -- inventing it must not "
          "retroactively neglect every animal alive",
          E.creature_need_value(cat, needs["grooming"]))
    check(E.creature_need_value(cat, needs["sitting"]) == 0.0
          and E.creature_need_value(cat, needs["grooming"]) == 1.0,
          "a need that never drains starts at nothing -- you haven't taught "
          "them yet -- while a draining one on the SAME untouched creature "
          "reads full, so that 0.0 is a real answer and not a failed lookup",
          E.creature_need_value(cat, needs["sitting"]))

    print("\nit runs down, at the rate the file says")
    st = park()
    E.decay_creature_needs(st, 5 * 3600)          # half of ten hours
    got = st["rooms"][0]["creatures"][0]["needs"]
    check(abs(got["grooming"] - 0.5) < 0.001,
          "five hours of a ten-hour need is half gone", got.get("grooming"))
    check("sitting" not in got or got["sitting"] == 0.0,
          "and the training track did not move", got.get("sitting"))

    print("\n'never' really means never")
    st = park()
    st["rooms"][0]["creatures"][0]["needs"] = {"sitting": 0.8, "grooming": 1.0}
    E.decay_creature_needs(st, 400 * 24 * 3600)   # a bit over a year
    got = st["rooms"][0]["creatures"][0]["needs"]
    check(got["sitting"] == 0.8 and got["grooming"] == 0.0,
          "a year away empties the draining need and leaves training exactly "
          "where it was", f"sitting={got['sitting']} grooming={got['grooming']}")

    print("\nthe sanctuary is left alone")
    st = park()
    st["village"] = [{"id": "v1", "name": "Nan", "species": "cat",
                      "affection": 0.5}]
    E.decay_creature_needs(st, 50 * 3600)
    check(not st["village"][0].get("needs")
          and st["rooms"][0]["creatures"][0].get("needs"),
          "a village creature's needs don't drain while a room creature's do "
          "-- you can't reach them to do anything about it",
          st["village"][0].get("needs"))

    print("\nthe two clocks agree")
    # The check that matters. Same elapsed window, once through the engine's
    # catch-up and once through the server's heartbeat, must land identically.
    import time
    window = 3 * 3600
    now = time.time()

    a = park()
    a["last_tick"] = now - window
    E.apply_elapsed_time(a)
    via_engine = a["rooms"][0]["creatures"][0].get("needs", {}).get("grooming")

    b = park()
    b["last_tick"] = now - window
    S.tick_world(b, now)
    via_heartbeat = b["rooms"][0]["creatures"][0].get("needs", {}).get("grooming")

    check(via_engine is not None and via_heartbeat is not None
          and abs(via_engine - via_heartbeat) < 0.01,
          "three hours through the engine's catch-up and three through the "
          "server's heartbeat leave the need in the same place",
          f"engine={via_engine} heartbeat={via_heartbeat}")
    check(via_engine is not None and abs(via_engine - 0.7) < 0.02,
          "and both landed on the right number, not merely the same wrong one",
          via_engine)

    print("\na species with no needs.txt is untouched")
    # Make sure it really has no file, rather than trusting that it doesn't.
    # This check just said "dog", which was true right up until dogs shipped a
    # needs.txt -- at which point it began failing for a reason that had
    # nothing to do with what it is testing.
    _dogs = td / "species" / "dog" / "needs.txt"
    if _dogs.exists():
        _dogs.unlink()
    E._NEEDS_CACHE.pop("dog", None)
    check(not E.declared_needs("dog"),
          "the species used as the control genuinely has no needs file")
    st = park()
    st["rooms"][0]["creatures"][0]["species"] = "dog"     # no needs.txt
    E.decay_creature_needs(st, 50 * 3600)
    control = park()                                      # a cat, which has one
    E.decay_creature_needs(control, 50 * 3600)
    check(not st["rooms"][0]["creatures"][0].get("needs")
          and control["rooms"][0]["creatures"][0].get("needs"),
          "no file, no needs, no crash -- and the identical call on a species "
          "that HAS a file does give it needs, so that absence is real and "
          "not the function quietly doing nothing at all",
          f"dog={st['rooms'][0]['creatures'][0].get('needs')} "
          f"cat={control['rooms'][0]['creatures'][0].get('needs')}")

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All needs-decay checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
