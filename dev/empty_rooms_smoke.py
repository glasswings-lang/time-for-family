"""empty_rooms_smoke - an empty room is not an equally good answer.

The largest single cause of getting stuck in a real play log was "which room
did you mean?" -- 29 of 97 stuck turns. The reason was arithmetic: that park
had 27 rooms and 19 of them were empty, so naming a KIND of room offered
eleven candidates when one had animals in it, and six when none did. The
parser was behaving exactly as designed and the answer was still useless.

The keeper's own words: "I can't get at rooms with creatures in them because
they're buried behind other empty ones."

Two rules, both display-and-precedence only -- nothing is hidden, nothing is
deleted, and naming an empty room directly still works:

  1. when several rooms tie, prefer the ones with someone living in them;
  2. list occupied rooms as rows, empties as one line at the end.

Verified to FAIL on the pre-change code.

Run from project root:   python dev/empty_rooms_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_empty_")) / "p.json")
    t.command(save, "look")

    # Digging has a daily limit, so a build can fail for want of materials
    # rather than anything under test. Build through a helper that reports
    # honestly instead of a loop that quietly gives up -- an earlier draft did
    # the latter and reported a real check as failing when the setup was what
    # had run out.
    def build(kind, name):
        for _ in range(20):
            b = t.command(save, f"build an {kind} room called {name}")
            if name.lower() in b.lower() and "built" in b.lower():
                return True
            t.command(save, "dig 400")
        return False

    # All-empty outdoor pair FIRST, while materials are plentiful.
    outdoor_ok = build("outdoor", "Yard A") and build("outdoor", "Yard B")
    # Then one occupied indoor room and several empty ones -- the shape that
    # made 'edit indoor' offer eleven choices with one real answer.
    made = sum(build("indoor", n) for n in
               ("the busy nook", "Spare 1", "Spare 2", "Spare 3"))
    check(made == 4, f"test setup: built {made} of 4 indoor rooms")
    check(outdoor_ok, "test setup: built both outdoor rooms")
    t.command(save, "adopt cat into the busy nook")

    print("\nnaming a KIND of room")
    for cmd in ("go to indoor", "care for indoor", "look indoor"):
        r = t.command(save, cmd)
        check("which room" not in r.lower(),
              f"{cmd!r} doesn't ask -- one room has animals", r[:70])
        check("busy nook" in r.lower(), f"{cmd!r} picks the occupied one", r[:70])

    print("\nan empty room you name directly still works")
    r = t.command(save, "look at Spare 2")
    check("which room" not in r.lower() and "spare 2" in r.lower(),
          "'look at Spare 2' still reaches it", r[:70])

    print("\nwhen they're ALL empty it still offers them")
    # nothing occupied of this type -> must not become unreachable
    r = t.command(save, "go to outdoor")
    check("yard" in r.lower(), "all-empty is still answered, not swallowed",
          r[:80])

    print("\nthe room list")
    r = t.command(save, "rooms")
    first = r.split("\n")[1] if "\n" in r else r
    check("busy nook" in first.lower(),
          "the occupied room is listed first", first[:70])
    check("empty" in r.lower(), "empties are summarised in one line", r[:90])
    body = r.split("empty")[0]
    check(body.count("Spare") <= 1,
          "and are not one row each", body[-90:])
    check("Spare 2" in r, "but are still named, so they stay reachable")

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        sys.exit(1)
    print("ALL PASS -- rooms with animals in them come first.")


if __name__ == "__main__":
    main()
