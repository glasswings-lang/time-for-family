"""A play log has to say WHO typed each line.

Run: python dev/play_log_who_smoke.py

A park can hold several people and kin at once, and one real park has held
seven -- the keeper and six kin. All of them wrote
into one play log, and the log recorded no name, though `command()` is handed
one on every turn.

That is not a small omission, because this log is the main bug-finding
instrument. Roughly 8% of the turns in that file are not the keeper's, and a
kin's tool call that leaked into the park -- `read_file memory/sonic_braille.md`
arriving as a park command -- reads exactly like a person fighting the parser.
A session read the whole pile as one person's frustration and asked "what did
you do just before and just after" about turns that were somebody else's.

Pinned here:
  * a name given is written down, and a name not given is OMITTED, never
    guessed at and never filled in with the keeper;
  * "" means UNKNOWN -- every line written before 2026-08-21 looks like that,
    and so does every solo turn;
  * the readers can say who is in a log and pull out one player's lines,
    case-insensitively, because nobody types their own name the same way twice.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
_sandbox.install()

import tff_play
import tff_playlog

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
SAVE = str(tmp / "shared.json")

tff_play.command(SAVE, "look", who="the keeper")
tff_play.command(SAVE, "rooms", who="Kestrel")
tff_play.command(SAVE, "help", who="the keeper")
tff_play.command(SAVE, "dig 5")                 # solo turn, no name offered

rows = rows_of(SAVE)
check(len(rows) == 4, "the log recorded every turn")

# ── written down when given ───────────────────────────────────────────────
check(tff_playlog.who_of(rows[0]) == "the keeper",
      "the name given is the name written down")
check(tff_playlog.who_of(rows[1]) == "Kestrel",
      "...and a second player is not confused with the first")

# ── omitted when not given -- paired, so silence can't satisfy it ─────────
check(tff_playlog.who_of(rows[0]) == "the keeper"
      and tff_playlog.who_of(rows[3]) == "",
      "a turn with no name reads as unknown")
check(rows[3].get("cmd") == "dig 5" and "who" not in rows[3],
      "...because the key is omitted, not written empty")
check(rows[3].get("cmd") == "dig 5",
      "...and that row is otherwise a complete, real turn")

# ── the readers ───────────────────────────────────────────────────────────
check(tff_playlog.players_in(rows) == ["the keeper", "Kestrel"],
      "players_in names everyone, in the order they first appear")
mine = [r["cmd"] for r in tff_playlog.rows_by(rows, "the keeper")]
check(mine == ["look", "help"], "rows_by pulls out one player's turns")
check([r["cmd"] for r in tff_playlog.rows_by(rows, "THE KEEPER")] == mine,
      "...and does not care how the name was capitalised")
check([r["cmd"] for r in tff_playlog.rows_by(rows, "")] == ["dig 5"],
      "...and \"\" asks a real question: which lines don't say?")

# ── an old log is readable, not rejected ─────────────────────────────────
old_style = [{"t": "2026-07-17T16:40:00", "cmd": "look", "reply": "x",
              "stuck": False}]
check(tff_playlog.players_in(old_style) == [],
      "a log from before names names nobody")
check(len(tff_playlog.rows_by(old_style, "")) == 1,
      "...and all of its lines answer to 'unattributed'")

# ── park and who are independent ─────────────────────────────────────────
check(tff_playlog.park_of(rows[0]) and tff_playlog.who_of(rows[0]),
      "a row carries both which park and which player")

print()
if _failures:
    print("FAILED (%d):" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("All play-log who checks passed.")
