"""elder_production_smoke -- an elder making something is announced, not
just added to a number nobody's watching.

Found 2026-09-02, after the keeper pushed back hard on an earlier
throwaway "it's fine, it's shown by the inventory" answer -- correctly:
that comment didn't hold up. elder_production_pass computes exactly what
was made, its own docstring says it exists "so the caller can build a
single aggregated announcement," and there's a summarize_production
helper already written for exactly that -- and then every caller threw
the result away. Confirmed broken on BOTH clocks: the solo/offline path
(_park_news and _away_report both popped "_offline_production" and
discarded it) AND the hosted server's heartbeat (tick_world called
elder_production_pass and never even assigned the return value, while
the very next lines carefully captured den_res for its own announcer).

WHAT THIS FILE GUARDS:

  1. Production due while you were away is announced on return
     ("elders_produced_offline"), summarized, not a raw count.
  2. Production during ordinary continuous play is announced too
     ("elders_produced") -- not just on the away-report's own threshold.
  3. It's one-shot: a second turn with nothing new produced says nothing.
  4. Both announcement keys are shipped and documented.

Run from the project root:   python dev/elder_production_smoke.py
Sandboxed. Exit 0 = clean.
"""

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
    save.write_text(__import__("json").dumps(st), encoding="utf-8")
    return str(save)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    interval = E.SETTINGS.get("elder_production_seconds", 10800)

    def park(gap_cycles):
        cat = E.new_creature("cat", "F")
        cat["age_seconds"] = 10 ** 9
        cat["last_produced_at"] = time.time() - interval * gap_cycles
        room = {"id": "r1", "name": "Room", "type": "indoor",
                "creatures": [cat], "slot_count": 4, "meters": {}}
        st = E.new_state()
        st["rooms"] = [room]
        st["last_tick"] = time.time() - interval * gap_cycles
        return st

    # ---- 1. a genuine absence announces it, summarized ---------------------
    save = write(park(2))
    r = P.command(save, "look", who="T")
    check("elders produced" in r.lower(), "a real absence announces production",
          r[:150])
    check("acorn" in r.lower() or "leaf" in r.lower() or "leaves" in r.lower()
          or "stick" in r.lower(),
          "...naming what was actually made, not a bare count", r[:150])

    # ---- 2. it doesn't repeat -----------------------------------------------
    r2 = P.command(save, "look", who="T")
    check("Rooms" in r2 and "elders produced" not in r2.lower(),
          "a second look still answers, and says nothing new", r2[:80])

    # ---- 3. ordinary continuous play (not a long absence) also announces --
    # A short gap stays under the away-report threshold and falls through to
    # _park_news instead -- this is the path that was ALSO broken.
    st3 = park(2)
    st3["last_tick"] = time.time() - 5      # ordinary few-second gap
    st3["rooms"][0]["creatures"][0]["last_produced_at"] = (
        time.time() - interval * 2)          # but production is still due
    save3 = write(st3)
    r3 = P.command(save3, "look", who="T")
    check("elders produced" in r3.lower(),
          "production due during ORDINARY play is announced too "
          "(not just after a long absence)", r3[:150])

    # ---- 4. every line is the player's --------------------------------------
    for key in ("elders_produced", "elders_produced_offline"):
        check(key in A.DEFAULT_ANNOUNCEMENTS and key in A._ANNOUNCEMENT_DOCS,
              "'%s' is shipped and documented" % key)

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("elder_production_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
