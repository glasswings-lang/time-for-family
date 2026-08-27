"""away_report_smoke - you get told what happened while you were gone.

    "So that's where the new updates went! I wondered why I didn't get updates
     when I launched the game"

They were right, and the cause is the same shape as the treasure dialog: the work
was never lost, only the way out. apply_elapsed_time has always run every offline
catch-up pass and stashed each result on the state -- its own comment says
"caller can read state['_offline_production'] to surface what happened", and
another says "the announcer pops the key". The announcer was the wxPython GUI's.
It went with the GUI, in July 2026.

So from that day, every launch computed a full account of the player's absence
and threw it away, while a hundred-odd "While you were away..." messages sat
registered, documented and unreachable in announcements.txt. Nothing failed.
Nothing was logged. The park simply stopped telling their things, and the only
symptom was a person wondering why it had gone quiet.

WHAT THIS FILE GUARDS, in order of how much it matters:

  1. The report appears at all, off REAL elapsed time -- not planted keys. That
     distinction cost a while: _load re-runs the passes, so a hand-planted
     _offline_* key is overwritten with a fresh empty one before anything reads
     it. A test that plants keys passes against code that does nothing.
  2. It appears ONCE. Each key is popped, so the news is not re-read on every
     command for the rest of the session.
  3. It stays BOUNDED. This park holds 2,151 in the village; naming every
     creature would be the wall the roll-call cap exists to prevent, arriving as
     the first thing spoken on opening the game.
  4. A silent absence says nothing. No "nothing happened" line -- opening the
     game after five minutes away should look exactly as it always did.

Run from the project root:   python dev/away_report_smoke.py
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
import tff_play as t  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def build_park(days_away, pairs=1):
    """A park with `pairs` mature couples and a real gap since last seen."""
    save = pathlib.Path(tempfile.mkdtemp(prefix="tff_away_")) / "p.json"
    t.command(str(save), "look")
    for _ in range(40):
        t.command(str(save), "dig 400")
    t.command(str(save), "build an indoor room called the nook")
    for _ in range(pairs):
        t.command(str(save), "adopt cat into the nook")
    raw = json.loads(save.read_text(encoding="utf-8"))
    now = time.time()
    for room in raw.get("rooms", []):
        if room.get("name") == "the nook":
            for i, c in enumerate(room.get("creatures") or []):
                c["mature_at"] = now - 10000
                c["born_at"] = now - 60 * 60 * 24 * 20
                c["pair_id"] = None
                c["sex"] = "M" if i % 2 == 0 else "F"
                # Nobody part-way through bonding, so what this park does over
                # the absence is decided by the absence, not by a head start.
                c.pop("bonding_seconds", None)
    raw["last_tick"] = now - 60 * 60 * 24 * days_away
    save.write_text(json.dumps(raw), encoding="utf-8")
    return str(save)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)

    print("three days away, from real elapsed time")
    save = build_park(days_away=3)
    first = t.command(save, "look")
    check("While you were away" in first,
          "the report is there on the first command back", first[:90])
    check("became a pair" in first,
          "and says what actually happened", first[:140])
    check("Rooms (" in first,
          "the command you typed is still answered underneath", first[:140])

    print("\nit is news, so it comes before the answer")
    check(first.index("While you were away") < first.index("Rooms ("),
          "the report is above the reply, not buried under it")

    print("\nand it is delivered exactly once")
    second = t.command(save, "look")
    check(bool(second.strip()) and "While you were away" not in second,
          "the next command doesn't repeat it", second[:90])
    third = t.command(save, "look")
    check(bool(third.strip()) and "While you were away" not in third,
          "nor the one after that", third[:90])

    print("\na quiet absence says nothing at all")
    quiet = build_park(days_away=0)
    r = t.command(quiet, "look")
    check(bool(r.strip()) and "While you were away" not in r,
          "no 'nothing happened' line when nothing did", r[:90])

    print("\nit stays bounded -- 2,151 in the village would be a wall")
    big = build_park(days_away=3, pairs=10)
    r = t.command(big, "look")
    if "While you were away" in r:
        block = r.split("Rooms (")[0]
        check(len(block) < 600,
              "the report block stays short even with ten couples",
              f"len={len(block)}")
        check(block.count("\n") < 12,
              "and stays a handful of lines, not one per creature",
              f"{block.count(chr(10))} lines")
    else:
        check(False, "test setup: ten couples produced no report")

    print("\na broken report must never cost you your turn")
    save2 = build_park(days_away=3)
    raw = json.loads(pathlib.Path(save2).read_text(encoding="utf-8"))
    raw["_offline_life_stages"] = "not a list at all"
    pathlib.Path(save2).write_text(json.dumps(raw), encoding="utf-8")
    r = t.command(save2, "look")
    check("Rooms (" in r,
          "a malformed key still leaves the command answered", r[:90])

    # ---- litters born while you were away, with auto-breeding ON --------
    #
    # `_offline_births` is a FINAL sweep, and its own comment says that with
    # auto-breeding on it "usually finds nothing" -- the catch-up loop already
    # settled those records, and its results went to `_offline_breeding`, which
    # the report popped and discarded as plumbing. So the one configuration
    # where the park grows by itself is the one where it never said so: you
    # came back to more animals than you left and not a word about it.
    #
    # Driven through `_away_report` with the key the engine really stashes,
    # rather than through a planted `away_births` line, because what broke was
    # WHICH key gets read.
    st = {"rooms": [], "village": [], "den": [], "expecting": [],
          "_offline_elapsed": 60 * 60 * 24,
          "_offline_births": [],
          "_offline_breeding": [
              [{"babies": [{"id": "n1", "name": "Bramble"},
                           {"id": "n2", "name": "Nook"}]}],
              [],
          ]}
    rep = t._away_report(st)
    check("Bramble" in rep and "Nook" in rep,
          "litters born while away are reported, by name, with auto-breeding on",
          rep[:120])
    # Paired in the same condition: "the key is gone" is equally true of a
    # report that never ran (rule 4), so it travels with the report existing.
    check(bool(rep) and "_offline_breeding" not in st,
          "...and the key is consumed, so it can't repeat next command",
          rep[:80])

    # Deduped: a record reachable by both passes is one birth, not two.
    _rec = {"babies": [{"id": "n1", "name": "Bramble"}]}
    st = {"rooms": [], "village": [], "den": [], "expecting": [],
          "_offline_elapsed": 60 * 60 * 24,
          "_offline_births": [_rec], "_offline_breeding": [[_rec], []]}
    rep = t._away_report(st)
    check("Bramble" in rep and rep.count("Bramble") == 1,
          "a birth both passes saw is reported once, not twice", rep[:120])

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        return 1
    print("ALL PASS -- the park tells you what it got up to without you.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
