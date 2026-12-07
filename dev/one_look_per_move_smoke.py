"""Each word file is asked about once per move -- and an edit still lands on
the very next move (7 Dec 2026).

The word files were asked "have you changed?" once per CREATURE: 9,700 asks
for one look at a 13,564-creature park, 11,000 for the news on every move. On
Windows that ask costs about what reading the file does, and it was the whole
cost of a turn: a look at that park took 7.6 s, of which the park itself took
0.24. Now each file is asked once per move (tff_engine.one_move).

Pinned, through the real front door on a sandboxed park:
  * within one move, a word file is asked about once, however many creatures;
  * an edit to describing.txt between two moves shows on the second;
  * outside a move (a check calling the park directly) every ask still goes to
    the disk, so an edit is never missed there either.
"""

import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play  # noqa: E402
import tff_play_core as C  # noqa: E402

fails = []


def check(label, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        if detail:
            print("        " + str(detail))
        fails.append(label)


save = str(_sandbox.save_path("one_look_park.json"))
for cmd in ("dig 50",) * 8 + ("build indoor", "expand indoor 1 by 6",
                             "adopt cat", "adopt cat", "adopt cat",
                             "adopt cat", "adopt cat"):
    tff_play.command(save, cmd, who="Tester")

# Count how often the disk is asked about describing.txt during ONE move.
desc = str(C._vocab_describing_path())
asks = []
_real_stat = os.stat


def _counting_stat(p, *a, **k):
    if str(p) == desc:
        asks.append(1)
    return _real_stat(p, *a, **k)


os.stat = _counting_stat
try:
    tff_play.command(save, "go to indoor 1", who="Tester")
    asks.clear()
    shown = tff_play.command(save, "list Indoor 1", who="Tester")
finally:
    os.stat = _real_stat
n_cats = sum(1 for line in shown.splitlines() if " cat" in line)
check("test setup: several cats in the room, so 'once' means something",
      n_cats >= 4, n_cats)
check("within one move, describing.txt is asked about at most once",
      len(asks) <= 1, "asked %d times" % len(asks))

# An edit between moves shows on the next one.
text = open(desc, encoding="utf-8").read()
before = tff_play.command(save, "list Indoor 1", who="Tester")
time.sleep(0.05)
with open(desc, "a", encoding="utf-8") as f:
    f.write("\ncall a baby = wee one\n")
# Make sure the date really moves, even on a coarse clock.
st = os.stat(desc)
os.utime(desc, (st.st_atime, st.st_mtime + 2))
after = tff_play.command(save, "list Indoor 1", who="Tester")
check("an edit to describing.txt shows on the very next move",
      "wee one" in after and "wee one" not in before, after[:300])

# Outside a move, every ask goes to the disk.
with open(desc, "w", encoding="utf-8") as f:
    f.write(text)
st = os.stat(desc)
os.utime(desc, (st.st_atime, st.st_mtime + 4))
check("outside a move, the edit is seen straight away",
      C.describing_labels()[("stage", "baby")] != "wee one")
check("...and nothing is remembered outside a move", E.move_key() is None)

print()
if fails:
    print("FAILED: %d check(s)" % len(fails))
    sys.exit(1)
print("All one-look-per-move checks passed.")
