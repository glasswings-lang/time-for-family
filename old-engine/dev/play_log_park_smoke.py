"""A play log has to say WHICH park it was typed into.

Run: python dev/play_log_park_smoke.py

Without this, a log is a list of commands with no world attached. Replay one
against a park that has been rebuilt since and every line naming a room that no
longer exists comes back "There's no room called ..." -- a real sentence the
game really says, in reply to a command a person really typed. The output reads
as a tidy list of parser bugs and is not one. A whole session can go into
chasing rooms that were deleted months ago, and the instrument gives no hint,
because from the inside a missing room and a broken parser look identical.

So: an id on the park, stamped on every logged line, and a reader that says out
loud when the two disagree.

The rules pinned here:
  * the id appears on SAVE, not on read -- minting it on read would give an
    unsaved park a fresh id every turn, and a log full of ids for one park
    reads as many parks, which is worse than no id at all;
  * it does not move once minted;
  * two parks get two ids;
  * a line with no id means UNKNOWN and is never treated as a mismatch -- every
    line ever written before today looks like that;
  * a mismatch is REPORTED, never silently corrected, and never refused.
"""

import json
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
_sandbox.install()

import tff_engine
import tff_play
import tff_playlog
from replay_log import check_log_belongs_to_park

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


def rows_of(save):
    p = pathlib.Path(str(save) + ".play.jsonl")
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


tmp = pathlib.Path(_sandbox.save_path("x.json")).parent
A = str(tmp / "parkA.json")
B = str(tmp / "parkB.json")

# ── a park, played ────────────────────────────────────────────────────────
tff_play.command(A, "look", who="p")
tff_play.command(A, "rooms", who="p")
tff_play.command(A, "help", who="p")
ra = rows_of(A)
check(len(ra) >= 3, "the log recorded the turns")
ids_a = tff_playlog.parks_in(ra)
check(len(ids_a) == 1, "every line in one park carries ONE id")
check(bool(ids_a and ids_a[0]), "...and that id is not empty")

saved = json.loads(pathlib.Path(A).read_text(encoding="utf-8"))
check(saved.get("park_id") == (ids_a[0] if ids_a else None),
      "the id on the lines is the id in the save")

# ── it does not move ──────────────────────────────────────────────────────
tff_play.command(A, "look", who="p")
ids_again = tff_playlog.parks_in(rows_of(A))
check(ids_again == ids_a, "the id is the same on a later turn")

# ── a second park is a second id ──────────────────────────────────────────
tff_play.command(B, "look", who="p")
ids_b = tff_playlog.parks_in(rows_of(B))
check(bool(ids_b) and ids_b != ids_a, "a different park gets a different id")

# ── reading old lines: unknown, not mismatched ────────────────────────────
check(tff_playlog.park_of({"park": "abc123"}) == "abc123"
      and tff_playlog.park_of({"cmd": "look"}) == "",
      "a line with no id reads as unknown")
check(tff_playlog.park_of({"park": "abc123", "cmd": "look"}) == "abc123",
      "...and a line with one reads it back")   # paired: proves the reader works
check(tff_playlog.parks_in([{"cmd": "a"}, {"park": "z", "cmd": "b"}]) == ["z"],
      "unknown lines are skipped, not counted as a park")

# ── record() omits the key rather than writing a guess ────────────────────
C = str(tmp / "parkC.json")
tff_playlog.record(C, "look", "fine", stuck=False)                 # no park given
tff_playlog.record(C, "rooms", "fine", stuck=False, park="known1")
rc = rows_of(C)
check(len(rc) == 2 and rc[1].get("park") == "known1",
      "record writes the id it is given")                          # positive first
check(rc[0].get("cmd") == "look" and "park" not in rc[0],
      "...and omits the key entirely when it isn't given")

# ── the reader speaks up ──────────────────────────────────────────────────
matching = check_log_belongs_to_park(A, rows_of(A))
check(matching == [], "a log that matches its park warns about nothing")

crossed = check_log_belongs_to_park(B, rows_of(A))
check(any("WARNING" in w for w in crossed),
      "a log from another park WARNS")
check(any(ids_a[0] in w for w in crossed),
      "...and names the park the log actually came from")

old_style = [{"cmd": "look", "reply": "x", "stuck": False}]
note = check_log_belongs_to_park(A, old_style)
check(len(note) == 1 and "no park id" in note[0],
      "a log with no ids says so, rather than passing silently")
check("no park id" in note[0] and "WARNING" not in note[0],
      "...but is not called a mismatch, because it isn't one")

mixed = rows_of(A) + [{"park": "otherpark01", "cmd": "look", "reply": "x"}]
many = check_log_belongs_to_park(A, mixed)
check(any("different parks" in w for w in many),
      "a log covering two parks says how many")

print()
if _failures:
    print("FAILED (%d):" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("All play-log park checks passed.")
