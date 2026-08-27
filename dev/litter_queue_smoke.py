"""litter_queue_smoke - a huge `breed` answers now and delivers after.

    "It's not just breeding, I'm noticing lag when I even pet them as well."

Breeding their data center -- 828 ready pairs -- was 152 seconds of the park
answering nobody. Making it linear got that to about 7, which is twenty times
better and still a wait you sit through.

So the command settles a batch and the rest go on nesting. The world brings
them in a batch at a time, from the server's heartbeat and from the catch-up a
command runs on load, while the player carries on. NOT a cap: every litter that
was going to happen still happens.

WHAT THIS FILE GUARDS:

  1. A big room answers in one batch's worth of work, not the whole room's,
     and says how many are still coming. The count has to be RIGHT -- "some
     are nesting" with the wrong number is worse than silence.
  2. Every queued pair is eventually settled, and each exactly once. This is
     the one that matters: a queue that drops litters is a park where breeding
     silently does less than it says.
  3. A SOLO park drains too. There's no heartbeat there, so a queue that only
     the server drained would sit forever for a player not hosting.
  4. A small room never queues at all, and its reply is unchanged.
  5. A queued pair whose room was deleted, or who lost their partner, doesn't
     wedge the queue or raise -- it just leaves it.
  6. The nesting sentence is editable, like every other player-visible line.

Run from the project root:   python dev/litter_queue_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402

_failures = []
BATCH = 25
BIG = 120


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def build(pairs):
    now = time.time()
    creatures = []
    for i in range(pairs):
        for sex in ("M", "F"):
            creatures.append({
                "id": "c%d%s" % (i, sex), "name": "Cat %d%s" % (i, sex),
                "species": "cat", "sex": sex, "pair_id": "p%d" % i,
                "age_seconds": 100.0, "affection": 1.0,
                "mature_at": now - 10000, "parent_pair_id": None})
    room = {"id": "r1", "name": "Big Room", "type": "indoor",
            "creatures": creatures, "slot_count": pairs * 8,
            "meters": {"food": 1.0, "water": 1.0}}
    return {"rooms": [room], "village": [], "den": [], "expecting": [],
            "remembered": [], "last_breed_per_pair": {}, "next_pair_num": 1}


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    E.SETTINGS["breed_min_care"] = 0.0
    E.SETTINGS["breed_success_chance"] = 1.0
    E.SETTINGS["breed_batch_size"] = BATCH

    # ---- 1. the command settles a batch and says what's left -----------
    state = build(BIG)
    results, blocking, nesting = E.attempt_breed_all(state, "r1", limit=BATCH)
    check(bool(results) and blocking is None,
          "nothing blocked the room", str(blocking))
    check(len(results) == BATCH,
          "one command settles a batch, not the whole room",
          "%d of %d pairs" % (len(results), BIG))
    check(nesting == BIG - BATCH,
          "and reports exactly how many are still nesting",
          "said %d, actually %d" % (nesting, BIG - BATCH))
    check(E.nesting_count(state) == BIG - BATCH,
          "the queue holds them", "%d" % E.nesting_count(state))

    # ---- 2. every one is eventually settled, exactly once ---------------
    settled = len([r for r in results if r[0] in ("conceived", "fail")])
    rounds = 0
    while E.nesting_count(state) and rounds < 50:
        batch = E.deliver_nesting(state)
        check(len(batch) <= BATCH, "a delivery round stays within one batch",
              "%d" % len(batch)) if rounds == 0 else None
        settled += len(batch)
        rounds += 1
    check(rounds > 0 and E.nesting_count(state) == 0,
          "the queue drains completely -- and it took real rounds to do it, "
          "so there was a queue",
          "%d left after %d rounds" % (E.nesting_count(state), rounds))
    check(settled == BIG, "every pair was settled, none dropped, none twice",
          "%d of %d" % (settled, BIG))

    # ...and the litters are real, one per pair.
    litters = len(state.get("expecting", []))
    check(litters == BIG, "every pair actually conceived a litter",
          "%d of %d" % (litters, BIG))

    # ---- 3. a solo park (no heartbeat) drains on its own ----------------
    # apply_elapsed_time is what a plain command runs on load. It must move the
    # queue, or a player not hosting would wait forever for babies.
    state = build(BIG)
    E.attempt_breed_all(state, "r1", limit=BATCH)
    before = E.nesting_count(state)
    state["last_tick"] = time.time() - 30
    E.apply_elapsed_time(state)
    check(E.nesting_count(state) < before,
          "a solo park delivers a batch on an ordinary turn",
          "%d -> %d" % (before, E.nesting_count(state)))

    # ---- 3b. ...and it STICKS, through the real front door --------------
    # The check above calls the engine directly, and would have passed while
    # the thing was broken. Going through command() is what catches it: a
    # `look` changes nothing itself, so its write is allowed to wait -- and
    # the batch of litters the catch-up had just settled went into memory and
    # was dropped on the next load. The queue sat at 1,082 turn after turn.
    # What matters is that the drain survives to DISK, so only the front door
    # can prove it.
    import json
    import tempfile
    import tff_play as P
    save = pathlib.Path(tempfile.mkdtemp()) / "q.json"
    save.write_text(json.dumps(build(BIG)), encoding="utf-8")
    P.command(str(save), "go to Big Room", who="Tester")   # you breed where you are
    P.command(str(save), "breed", who="Tester")
    queued = len(json.loads(save.read_text(encoding="utf-8")).get("nesting") or [])
    check(queued > 0, "a big room queues through the real command", "%d" % queued)
    seen = [queued]
    for _ in range(3):
        P.command(str(save), "look", who="Tester")
        seen.append(len(json.loads(save.read_text(encoding="utf-8"))
                       .get("nesting") or []))
    check(seen[-1] < seen[0],
          "and ordinary turns actually shrink it ON DISK",
          " -> ".join(str(n) for n in seen))
    check(all(b <= a for a, b in zip(seen, seen[1:])),
          "never growing back between turns",
          " -> ".join(str(n) for n in seen))

    # ---- 4. a small room is untouched ----------------------------------
    small = build(3)
    results, blocking, nesting = E.attempt_breed_all(small, "r1", limit=BATCH)
    check(nesting == 0 and not small.get("nesting"),
          "a small room never queues anything", "%d" % nesting)
    check(len(results) == 3, "and breeds all of it at once", "%d" % len(results))

    # ---- 5. a queued pair that stopped making sense doesn't wedge it ----
    state = build(BIG)
    E.attempt_breed_all(state, "r1", limit=BATCH)
    state["nesting"].insert(0, {"room": "no-such-room", "pair": "p0"})
    state["nesting"].insert(1, {"room": "r1", "pair": "no-such-pair"})
    state["nesting"].insert(2, {"not": "even the right shape"})
    try:
        E.deliver_nesting(state)
        ok = True
    except Exception as exc:                       # pragma: no cover
        ok = False
        print("      raised: %r" % (exc,))
    check(ok, "a stale queue entry never raises")
    rounds = 0
    while E.nesting_count(state) and rounds < 50:
        E.deliver_nesting(state)
        rounds += 1
    check(rounds > 0 and E.nesting_count(state) == 0,
          "and the rest of the queue still drains past it",
          "%d left" % E.nesting_count(state))

    # ---- 6. the sentence is the player's ------------------------------
    import tff_announcements as A
    check("breed_room_nesting" in A.DEFAULT_ANNOUNCEMENTS,
          "the nesting line is registered, so it reaches announcements.txt")
    check("breed_room_nesting" in A._ANNOUNCEMENT_DOCS,
          "...and documented, so the placeholders are explained")
    said = A.format_announcement("breed_room_nesting", count=7, room="Big Room")
    check("7" in said and "Big Room" in said,
          "and it fills in both the count and the room", said)

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("litter_queue_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
