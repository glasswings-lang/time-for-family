"""Smoke test: the play log records every turn, and flags the rough ones.

The play log (tff_playlog, written from tff_play.command) is the thing that lets
us SEE a player's friction instead of relying on memory -- so this pins that it
actually captures commands + replies to <save>.play.jsonl, and that its `stuck`
flag lights up on a refusal and stays dark on a clean move.

Run from the project root:   python dev/playlog_smoke.py
Never touches a real save OR real vocabulary -- both run in temp folders.
Exit 0 = clean.
"""

import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play as t          # noqa: E402
import tff_playlog           # noqa: E402

_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


def main():
    vocab = pathlib.Path(tempfile.mkdtemp(prefix="tff_playlog_vocab_"))
    t.set_vocab_dir(str(vocab))
    save = pathlib.Path(tempfile.gettempdir()) / "tff_playlog_smoke.json"
    log = pathlib.Path(tff_playlog.log_path(str(save)))
    for f in (save, log):
        if f.exists():
            f.unlink()

    try:
        p = str(save)
        for _ in range(20):
            t.command(p, "dig 50")
        t.command(p, "build indoor")          # clean move
        t.command(p, "adopt cat")             # clean move
        t.command(p, "floogle the widget")    # nonsense -> friction

        check(log.exists(), "play log file was created next to the save")
        rows = [json.loads(l) for l in log.read_text("utf-8").splitlines() if l.strip()]
        check(len(rows) >= 23, f"every typed turn logged ({len(rows)} rows)")

        by_cmd = {}
        for r in rows:                         # keep the LAST reply per command
            by_cmd[r["cmd"]] = r

        # `park` joined the row on 2026-08-21 -- which world the line was
        # typed into, so a replay can tell a deleted room from a broken
        # parser. It is omitted when unknown (every line written before ids
        # existed), so it is optional here rather than required.
        check(all({"t", "cmd", "reply", "stuck"} <= set(r) for r in rows),
              "each row has t / cmd / reply / stuck")
        check(all(set(r) <= {"t", "cmd", "reply", "stuck", "park", "who"}
                  for r in rows),
              "...and nothing unexpected besides park and who")
        check("dig 50" in by_cmd and by_cmd["dig 50"]["reply"],
              "a command's full reply is stored, not just the command")

        clean = by_cmd.get("adopt cat", {})
        check(clean and clean["stuck"] is False,
              "a clean move ('adopt cat') is NOT flagged stuck")
        rough = by_cmd.get("floogle the widget", {})
        check(rough and rough["stuck"] is True,
              "a refusal ('floogle...') IS flagged stuck (greppable)")

        # An empty command (the console's automatic opening 'look') is skipped --
        # the log is for what a player actually typed.
        before = len(log.read_text("utf-8").splitlines())
        t.command(p, "")
        after = len(log.read_text("utf-8").splitlines())
        check(after == before, "an empty command is not logged (auto-look skipped)")

        print("\n" + "=" * 50)
        if _failures:
            print(f"FAILED: {len(_failures)} check(s):")
            for f in _failures:
                print("  - " + f)
            return 1
        print("ALL CHECKS PASSED -- play friction now records itself.")
        return 0
    finally:
        t.set_vocab_dir(None)
        import shutil
        shutil.rmtree(vocab, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
