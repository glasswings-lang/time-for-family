"""expecting_no_room_smoke -- warning a keeper their expecting pair's baby
has nowhere to go, in time to do something about it.

Found 2026-09-02, worse than the other two silent-news bugs found the same
night (elder production, sanctuary arrivals): those were computed and
thrown away downstream. check_expecting_room_space had ZERO callers
anywhere in the codebase -- fully built, its own docstring saying exactly
what it was for ("so the caller can build a single aggregated
announcement"), never invoked at all, on either clock.

Also reworded on the way in: the pre-written template said "Pair {pair_id}
is expecting" -- a bare internal id like "p1103" read aloud, which this
project's own cogacc rule forbids. Now named the same way the live
`expecting` list already names pairs (parent names via find_parents_of),
falling back to "a <species> pair" when names aren't available.

WHAT THIS FILE GUARDS:

  1. An expecting pair whose room has just lost its baby-sized space gets
     warned, live, the same turn.
  2. It's one-shot: a second turn with nothing newly blocked says nothing.
  3. The wording is grammatical -- no "a cat pair ... are expecting"
     subject/verb mismatch, no "arrives, arriving in" duplication.
  4. Both keys are shipped and documented.

Run from the project root:   python dev/expecting_no_room_smoke.py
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


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)

    st = E.new_state()
    room = {"id": "r1", "name": "Small Room", "type": "indoor",
            "creatures": [E.new_creature("cat", "F"),
                          E.new_creature("cat", "M"),
                          E.new_creature("cat", "F"),
                          E.new_creature("cat", "M")],
            "slot_count": 2, "meters": {}}
    baby = E.new_creature("cat", "F")
    st["rooms"] = [room]
    st["expecting"] = [{"room_id": "r1", "species": "cat", "babies": [baby],
                        "from_pair": "p1", "due_at": time.time() + 999999,
                        "no_room_warned": False}]
    st["last_tick"] = time.time() - 5
    save = write(st)

    r = P.command(save, "look", who="T")
    check("no room has space" in r.lower(),
          "an expecting pair with no room is warned, live", r[:150])
    # Each wording check carries the warning itself as its positive half: a
    # reply that never warned at all has no subject/verb mismatch either, and
    # would sail through an absence on its own.
    check("no room has space" in r.lower() and " are expecting" not in r,
          "no subject/verb mismatch (the old template's bug)", r[:150])
    check("no room has space" in r.lower() and "arrives, arriving" not in r,
          "no duplicated 'arrives, arriving in'", r[:150])

    r2 = P.command(save, "look", who="T")
    check("Small Room" in r2 and "no room has space" not in r2.lower(),
          "a second look still answers, and doesn't repeat the warning",
          r2[:80])

    for key in ("expecting_no_room_one", "expecting_no_room_many"):
        check(key in A.DEFAULT_ANNOUNCEMENTS and key in A._ANNOUNCEMENT_DOCS,
              "'%s' is shipped and documented" % key)

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("expecting_no_room_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
