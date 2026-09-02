"""play_episodes - read the play log in EPISODES, not single commands.

The keeper, asked whether we were reading around the rough turns or just grabbing
bits: "are you looking at the bits after and before the stuck and hard parts to
see what I was actually trying to do, or just kinda... grabbing at bits out of
context". We were grabbing bits. This is the fix.

A single stuck command tells you the park said no. It does not tell you what the
player WANTED, and the want is the thing worth building for. That lives in the
turns either side: the phrasings tried before it, and -- the useful half -- the
command that finally worked, which is the player showing us the shape of the
thing they were reaching for all along.

So the unit here is an EPISODE: a run of commands close together in time that
contains at least one rough turn. It prints the whole run, marks the rough ones,
and marks what landed afterwards.

    python dev/play_episodes.py                 # every episode
    python dev/play_episodes.py --verb look     # only episodes reaching for look
"""

import argparse
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))

import replay_log  # noqa: E402
import tff_playlog  # noqa: E402

GAP = 180.0        # seconds; a longer pause means a different sitting


def _dt(row):
    try:
        return datetime.datetime.fromisoformat(row.get("t") or "")
    except ValueError:
        return None


def episodes(rows, pad=6):
    """Runs of commands around each rough turn, merged when they overlap.

    `pad` is deliberately generous. The keeper: "You'll see where I try like 3 or
    sometimes even 5 different things too." A two-command window cuts the middle
    out of a five-try run, which is exactly the part that shows what they were
    reaching for. Time is the real boundary, not a count -- the walk stops at a
    pause longer than GAP, so a genuine sitting stays whole however long it ran.
    """
    marks = [i for i, r in enumerate(rows) if r.get("stuck")]
    spans = []
    for i in marks:
        lo, hi = i, i
        while lo > 0 and i - lo < pad:
            a, b = _dt(rows[lo - 1]), _dt(rows[lo])
            if a and b and (b - a).total_seconds() > GAP:
                break
            lo -= 1
        while hi < len(rows) - 1 and hi - i < pad:
            a, b = _dt(rows[hi]), _dt(rows[hi + 1])
            if a and b and (b - a).total_seconds() > GAP:
                break
            hi += 1
        spans.append((lo, hi))
    merged = []
    for lo, hi in spans:
        if merged and lo <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return merged


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--park", default=str(replay_log.DEFAULT_PARK))
    ap.add_argument("--verb", default=None,
                    help="only episodes whose rough turn starts with this word")
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--reply", type=int, default=95, help="reply chars to show")
    ap.add_argument("--unfixed", action="store_true",
                    help="only episodes whose rough turn is STILL rough today")
    args = ap.parse_args()

    rows = replay_log.load_log(args.park)

    # The log is HISTORY -- the keeper: "that log's out of date, some of the bugs
    # were already fixed". Reading it alone would send us hunting things that
    # are already mended (58 commands that fought them in July answer fine now).
    # So each turn is annotated with what TODAY's code says: 'ok now' means the
    # rough turn is already healed and we should not spend a day on it.
    now = {}
    base = ROOT / "dev" / "baselines" / "before.json"
    if base.exists():
        try:
            for r in json.loads(base.read_text(encoding="utf-8"))["results"]:
                now[r["i"]] = tff_playlog.looks_stuck(r["reply"])
        except (ValueError, KeyError):
            now = {}

    shown = 0
    for lo, hi in episodes(rows):
        rough = [r for r in rows[lo:hi + 1] if r.get("stuck")]
        if args.verb:
            if not any((r["cmd"].strip().lower().split() or [""])[0] == args.verb
                       for r in rough):
                continue
        idx = range(lo, hi + 1)
        if args.unfixed and not any(r.get("stuck") and now.get(i, True)
                                    for i, r in zip(idx, rows[lo:hi + 1])):
            continue
        shown += 1
        if shown > args.limit:
            break
        t = _dt(rows[lo])
        print(f"\n--- episode {shown}  ({t.strftime('%b %d %H:%M') if t else '?'}) ---")
        for i, r in zip(idx, rows[lo:hi + 1]):
            if not r.get("stuck"):
                mark = "  "
            elif now.get(i, True):
                mark = "XX"          # still rough on today's code
            else:
                mark = "ok"          # was rough then, already fixed since
            print(f" {mark} > {r['cmd']}")
            print(f"      {(r['reply'] or '')[:args.reply]}")
    print(f"\n({shown - 1 if shown > args.limit else shown} episodes shown)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
