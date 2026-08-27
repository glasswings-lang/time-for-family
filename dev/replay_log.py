"""replay_log - run a real play log back through the game, on a frozen copy.

NOT a smoke test. A measuring instrument. It exists because the keeper cannot read
the code, so the only honest way to show that a refactor changed nothing it
shouldn't is to replay every command they have ever typed and diff the ENGLISH.

    python dev/replay_log.py --out before.json
    ...change the code...
    python dev/replay_log.py --out after.json
    python dev/replay_log.py --diff before.json after.json

WHAT IT NEVER TOUCHES
---------------------
The live park. `--park` is opened read-only and copied, once, into a throwaway
temp directory along with the whole of user_data/ (species, room types, word
files, announcements). Every load, save, and play-log append during the replay
lands in that copy. The server can stay up; we never take its file.

We deliberately do NOT use dev/_sandbox.install(), which points at factory
assets/. This park runs on the keeper's OWN species -- glimmers, tribbles,
chinchillas, ai -- so replaying against shipped content would fail thousands of
commands for a reason that has nothing to do with the thing under test.

WHY THE LOGGED REPLIES ARE NOT THE BASELINE
-------------------------------------------
Each logged reply came from the park as it stood that day. The park has grown
since, so today's answer to command #1 legitimately differs. Comparing against
the log would drown a real regression in months of honest drift. So the baseline
is a RUN, not the log: same frozen park, same command order, old code vs new
code. Every difference between two runs is caused by us.

The logged replies still matter -- as the bug list. `stuck` marks the turns that
sounded like friction. It does NOT mark the turns that cheerfully did the wrong
thing (see --stuck-is-blind in the docstring of tff_playlog), which is the whole
class this refactor is about, so a shrinking `stuck` count is evidence but never
proof.
"""

import argparse
import json
import pathlib
import random
import shutil
import sys
import tempfile
import time
import traceback

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEFAULT_PARK = ROOT / "user_data" / "server_park.json"


def snapshot(park_path, snap_dir):
    """Take ONE durable copy of the park + content, or reuse the existing one.

    This is the difference between an instrument and a guess. The live park is
    written by a running server every five seconds (its heartbeat ticks the
    world and saves). Copying it fresh for each run therefore measures two
    DIFFERENT worlds: creatures had aged, meters had decayed, litters had been
    born in between. Measured -- after both the dice and the clock were pinned,
    replaying identical code twice still changed 11 of 150 replies purely
    because the park had moved underneath the second run.

    So the snapshot is taken once and kept. Every run copies out of it, never
    out of user_data/. Delete the directory to take a fresh one deliberately.
    """
    snap_dir = pathlib.Path(snap_dir)
    if snap_dir.exists():
        saves = [p for p in snap_dir.glob("user_data/*.json")
                 if p.name == pathlib.Path(park_path).name]
        if saves:
            return snap_dir
        shutil.rmtree(snap_dir, ignore_errors=True)
    snap_dir.parent.mkdir(parents=True, exist_ok=True)
    _copy_content(pathlib.Path(park_path), snap_dir / "user_data")
    return snap_dir


def freeze(park_path, snap_dir=None):
    """Return (save, userdata) inside a throwaway working copy.

    With `snap_dir`, the working copy is made from the durable snapshot (taking
    it first if needed) rather than from the live park -- so repeated runs see
    an identical starting world. Without it, the live park is copied directly,
    which is fine for a one-off look but NOT for a before/after diff.

    Either way nothing real is written to: the run's saves, its play log and any
    content top-up all land in the throwaway copy.
    """
    park_path = pathlib.Path(park_path)
    if snap_dir is not None:
        snap = snapshot(park_path, snap_dir)
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_replay_"))
        ud = tmp / "user_data"
        shutil.copytree(snap / "user_data", ud)
        return ud / park_path.name, ud
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_replay_"))
    return _copy_content(park_path, tmp / "user_data"), tmp / "user_data"


def _copy_content(park_path, ud):
    """Copy user_data content + the one park we care about into `ud`."""
    src_ud = park_path.parent
    # Copy the content and the ONE park asked for; leave other players' saves
    # and the bulky logs behind.
    #
    # KEEP THE ALIAS FILES. An earlier version of this rule was "skip every
    # other .json in user_data", which quietly took `aliases.json` with it --
    # the words the player has TAUGHT the park (tity->tidy, pett->pet,
    # convirt->convert, browny->brownie). Replaying with those stripped made the
    # park answer "I don't know the word 'tity' yet" and the replay reported it
    # as a bug in the game. It was a bug in the measurement: we had deleted their
    # vocabulary and then complained the park couldn't understand them.
    # `<park>.aliases.json` (personal room nicknames -- "the cat house") matters
    # the same way, or half the room references in the log stop resolving.
    keep = {park_path.name, "aliases.json", park_path.name + ".aliases.json"}

    def _skip(dirname, names):
        if pathlib.Path(dirname) != src_ud:
            return []
        return [n for n in names
                if n.endswith((".play.jsonl", ".feed.jsonl"))
                or (n.endswith(".json") and n not in keep)]
    shutil.copytree(src_ud, ud, ignore=_skip)
    save = ud / park_path.name
    if not save.exists():                      # park lived elsewhere
        shutil.copy2(park_path, save)
    # The server may have been mid-write when we copied. A half-written save is
    # not an error we should discover 400 commands into a replay, so re-copy
    # until it parses (the write window is milliseconds; this settles at once).
    for _ in range(5):
        try:
            json.loads(save.read_text(encoding="utf-8"))
            break
        except ValueError:
            shutil.copy2(park_path, save)
    return save


def point_engine_at(ud):
    """Redirect every content path onto the frozen copy, before any load."""
    import tff_engine
    td, ty = ud / "text", ud / "types"
    tff_engine.USER_DATA_DIR = ud
    tff_engine.TEXT_DIR = td
    tff_engine.TYPES_DIR = ty
    tff_engine.SPECIES_DIR = ty / "species"
    tff_engine.ROOM_TYPES_DIR = ty / "room_types"
    for mod, vals in (
        ("tff_room_author", {"ROOM_TYPES_DIR": ty / "room_types",
                             "SPECIES_DIR": ty / "species"}),
        ("tff_species_author", {"SPECIES_DIR": ty / "species", "TEXT_DIR": td}),
    ):
        m = sys.modules.get(mod)
        if m is not None:
            for k, v in vals.items():
                setattr(m, k, v)
    return tff_engine


class VirtualClock:
    """A clock the replay controls, so two runs see identical times.

    Needed because TFF is real-time by design ("All time is real time, no
    game-days" -- CLAUDE.md), so every creature's age is computed from
    time.time(). Two runs minutes apart therefore print different ages, and the
    diff fills up with "7 hours 34 minutes 16 seconds" vs "...25 seconds".
    Measured: after the dice were pinned, this alone was ALL 16 remaining false
    differences in a 150-command check.

    It advances by the gaps between the logged timestamps, so the park still
    ages, still breeds, still decays -- and does it on the same cadence the
    player actually played at, including sitting still overnight. Gaps are
    capped: a real 10-hour pause would otherwise age the park by half a day in
    one step, and the catch-up work makes the replay crawl. Capping shifts the
    replay away from history, but identically in both runs, which is the only
    property a measuring stick needs.
    """

    MAX_STEP = 300.0        # seconds of world time any single gap may advance

    def __init__(self, start):
        self.now = float(start)
        self._real = time.time      # keep the true clock for our own timing

    def advance(self, seconds):
        self.now += max(0.0, min(float(seconds), self.MAX_STEP))

    def install(self):
        time.time = lambda: self.now

    def uninstall(self):
        time.time = self._real


def _stamps(rows):
    """Seconds-between-commands from the logged timestamps (0 where unknown)."""
    import datetime
    out, prev = [], None
    for r in rows:
        try:
            dt = datetime.datetime.fromisoformat(r.get("t") or "")
        except ValueError:
            dt = None
        out.append(0.0 if (dt is None or prev is None)
                   else (dt - prev).total_seconds())
        if dt is not None:
            prev = dt
    return out


def load_log(park_path):
    p = pathlib.Path(str(park_path) + ".play.jsonl")
    rows = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line:
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    return rows


def check_log_belongs_to_park(park_path, rows):
    """Say out loud when a log was typed into a DIFFERENT park than this one.

    Replaying a log against the wrong park does not fail loudly. It fails
    beautifully: every command naming a room that no longer exists comes back
    "There's no room called ...", which is a real sentence the game really
    says, and the output reads as a tidy list of parser bugs. A whole session
    can be spent chasing rooms that were simply deleted months ago.

    Nothing is refused here -- replaying an old log against a new park is a
    legitimate thing to want. The one requirement is that it can never happen
    by accident and unremarked. Returns a list of warning lines (empty when
    everything agrees), so a caller can print them or a test can read them.
    """
    warnings = []
    try:
        park = json.loads(pathlib.Path(park_path).read_text(encoding="utf-8"))
    except Exception:
        return warnings                     # unreadable park is someone else's error
    here = str(park.get("park_id") or "")
    logged = []
    for r in rows or ():
        pid = str((r or {}).get("park") or "") if isinstance(r, dict) else ""
        if pid and pid not in logged:
            logged.append(pid)
    if not logged:
        # Every line predates park ids. Common and fine -- say so once, so the
        # absence of a warning never gets mistaken for a positive match.
        warnings.append(
            "note: this log carries no park id (written before ids existed), "
            "so it cannot be checked against %s. Commands naming rooms that no "
            "longer exist will fail for that reason, not because the parser "
            "is broken." % pathlib.Path(park_path).name)
        return warnings
    if len(logged) > 1:
        warnings.append(
            "WARNING: this log covers %d different parks (%s). Lines from the "
            "others will fail against this one for reasons that are not bugs."
            % (len(logged), ", ".join(logged)))
    if here and here not in logged:
        warnings.append(
            "WARNING: this log was typed into park %s, but %s is park %s. "
            "Expect failures that are missing rooms, not parser faults."
            % (logged[0], pathlib.Path(park_path).name, here))
    if not here:
        warnings.append(
            "note: %s has no park id yet (it gets one on its next save), so "
            "it cannot be matched against this log."
            % pathlib.Path(park_path).name)
    return warnings


def run(park_path, who, limit=None, quiet=False, replay_from=None,
        clock_start=None, snap_dir=None, typed_by=None):
    """Replay the log against a frozen park copy.

    `replay_from` takes the command list out of an EARLIER run's --out file
    instead of re-reading the live log, and that matters more than it looks.
    The log is written by a running server: it grew from 2055 to 2062 commands
    during the very first baseline run, because the park was being played. Two
    runs that read the live log therefore replay different inputs, and a diff
    between them silently compares command #1900 against command #1907. Always
    pass --replay-from when producing the "after" run.
    """
    if replay_from:
        prev = json.loads(pathlib.Path(replay_from).read_text(encoding="utf-8"))
        rows = [{"cmd": r["cmd"], "reply": r.get("logged", ""),
                 "t": r.get("t", ""),
                 "stuck": r.get("logged_stuck", False)} for r in prev["results"]]
        if clock_start is None:
            clock_start = prev.get("clock_start")
    else:
        rows = load_log(park_path)
        # Before a single command runs: does this log even belong to this park?
        # A mismatch produces a page of real refusals about rooms that were
        # deleted long ago, and that reads exactly like a bug list.
        for line in check_log_belongs_to_park(park_path, rows):
            if not quiet:
                print(line)
        # Lazily, like everything else here: the engine is not pointed at the
        # frozen copy until freeze() runs, and importing early binds paths.
        import tff_playlog
        # And WHOSE turns are these? A shared park writes everybody into one
        # file. A kin's leaked tool call reads exactly like a person
        # struggling with the parser, and a fix aimed at the wrong one of
        # those helps nobody -- so say who is in here before drawing anything
        # from it.
        players = tff_playlog.players_in(rows)
        unattributed = len(tff_playlog.rows_by(rows, ""))
        if not quiet and (players or unattributed):
            if players:
                counts = ", ".join(
                    "%s (%d)" % (w, len(tff_playlog.rows_by(rows, w)))
                    for w in players)
                print("this log holds turns by: %s" % counts)
            if unattributed:
                print("  ...and %d line(s) that do not say who typed them "
                      "(written before names were recorded, or played solo)"
                      % unattributed)
        if typed_by is not None:
            before = len(rows)
            rows = tff_playlog.rows_by(rows, typed_by)
            if not quiet:
                print("replaying only %s: %d of %d lines"
                      % (typed_by or "(unattributed)", len(rows), before))
    if limit:
        rows = rows[:limit]
    save, ud = freeze(park_path, snap_dir=snap_dir)
    point_engine_at(ud)

    # Start the virtual clock where the frozen park last was, so nothing is
    # asked to age backwards, then step it by the player's own gaps.
    #
    # The ORIGIN must be carried between runs, not recomputed. It was first
    # taken from the park's own `last_tick` -- which the live server rewrites
    # every five seconds on its heartbeat, so a copy frozen at 19:20 and one
    # frozen at 19:21 started a minute apart and every creature's age differed
    # between the two runs. That was the entire remaining 16/150 of false
    # differences after the dice were pinned: the instrument was drifting with
    # the very park it was measuring.
    steps = _stamps(rows)
    real_now = time.time()
    if clock_start is None:
        try:
            clock_start = float(json.loads(pathlib.Path(save).read_text(
                encoding="utf-8")).get("last_tick") or real_now)
        except Exception:
            clock_start = real_now
        clock_start = min(clock_start, real_now)
    clock = VirtualClock(clock_start)
    clock.install()

    import tff_play

    out = []
    t0 = clock._real()
    for i, row in enumerate(rows):
        cmd = row.get("cmd", "")
        clock.advance(steps[i] if i < len(steps) else 0.0)
        # PIN THE DICE, PER COMMAND. Measured before this existed: replaying the
        # same 150 commands on UNCHANGED code changed 72 of the 150 replies --
        # 48% pure noise -- because the park picks flavour lines, pet responses
        # and whether a mating takes at random (all plain module-level random.*
        # calls in tff_play/tff_engine; no private generators, so one seed does
        # pin them). A diff that is half noise cannot show anyone anything.
        #
        # Reseeding per COMMAND rather than once per run is the load-bearing
        # part. Seeding once would keep a single draw sequence for the whole
        # replay, so a change that consumes one extra random number in command
        # 40 shifts every draw after it and repaints 2000 replies as "changed".
        # Per-command seeding contains the blast radius: a reply differs only
        # where that command's own behaviour differs (or where earlier commands
        # genuinely left the park in a different state, which is a real finding,
        # not noise).
        random.seed(1000 + i)
        try:
            reply = tff_play.command(str(save), cmd, who=who)
            err = None
        except Exception:
            # A raise IS a finding -- command() is supposed to never raise.
            reply = ""
            err = traceback.format_exc(limit=4)
        out.append({"i": i, "cmd": cmd, "reply": reply,
                    "logged": row.get("reply", ""),
                    "t": row.get("t", ""),
                    "logged_stuck": bool(row.get("stuck")),
                    "error": err})
        if not quiet and (i + 1) % 100 == 0:
            # clock._real, not time.time -- time.time is the virtual one now.
            rate = (i + 1) / max(0.001, clock._real() - t0)
            print(f"  {i+1}/{len(rows)}  ({rate:.0f}/s)", file=sys.stderr)
    elapsed = clock._real() - t0
    clock.uninstall()
    return out, elapsed, clock_start


def summarise(out):
    import tff_playlog
    n = len(out)
    errs = [r for r in out if r["error"]]
    empty = [r for r in out if not r["error"] and not (r["reply"] or "").strip()]
    stuck_now = [r for r in out if tff_playlog.looks_stuck(r["reply"])]
    stuck_then = [r for r in out if r["logged_stuck"]]
    return {
        "commands": n,
        "raised": len(errs),
        "empty_reply": len(empty),
        "stuck_now": len(stuck_now),
        "stuck_when_logged": len(stuck_then),
    }


def diff(before_path, after_path, show=40):
    a = json.loads(pathlib.Path(before_path).read_text(encoding="utf-8"))
    b = json.loads(pathlib.Path(after_path).read_text(encoding="utf-8"))
    ra, rb = a["results"], b["results"]
    if len(ra) != len(rb):
        print(f"!! different lengths: {len(ra)} vs {len(rb)}")
    # Guard the comparison itself: if the two runs did not replay the SAME
    # commands in the same order, every "changed reply" below is nonsense.
    mismatched = [i for i, (x, y) in enumerate(zip(ra, rb))
                  if x["cmd"] != y["cmd"]]
    if mismatched:
        print(f"!! ABORT: the two runs replayed different commands "
              f"({len(mismatched)} positions differ, first at #{mismatched[0]}: "
              f"{ra[mismatched[0]]['cmd']!r} vs {rb[mismatched[0]]['cmd']!r}). "
              f"Re-run the 'after' with --replay-from <before.json>.")
        return
    changed = [(x, y) for x, y in zip(ra, rb)
               if (x["reply"] or "").strip() != (y["reply"] or "").strip()]
    print(f"commands replayed : {min(len(ra), len(rb))}")
    print(f"replies CHANGED   : {len(changed)}")
    print(f"replies identical : {min(len(ra), len(rb)) - len(changed)}")
    print(f"\nbefore: {json.dumps(a['summary'])}")
    print(f"after : {json.dumps(b['summary'])}")
    if not changed:
        print("\nNothing changed. (For a pure refactor step, that is the win.)")
        return
    print(f"\n--- first {min(show, len(changed))} changed replies ---")
    for x, y in changed[:show]:
        print(f"\n[{x['i']}] you typed: {x['cmd']}")
        print(f"    BEFORE: {(x['reply'] or '(nothing)')[:300]}")
        print(f"    AFTER : {(y['reply'] or '(nothing)')[:300]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--park", default=str(DEFAULT_PARK))
    ap.add_argument("--who", default="keeper")
    ap.add_argument("--typed-by", default=None, metavar="NAME",
                    help="replay only the lines this player typed. A shared "
                         "park writes every tenant into one log; pass an "
                         "empty string for the lines that do not say.")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--diff", nargs=2, metavar=("BEFORE", "AFTER"))
    ap.add_argument("--show", type=int, default=40)
    ap.add_argument("--replay-from", default=None,
                    help="take the command list from an earlier --out file "
                         "instead of the live log (the log grows as the park "
                         "is played; use this for every 'after' run)")
    ap.add_argument("--snapshot", default=str(ROOT / "dev" / "baselines" / "snapshot"),
                    help="durable copy of the park every run starts from. "
                         "Taken once; delete the directory to refresh it.")
    args = ap.parse_args()

    if args.diff:
        diff(args.diff[0], args.diff[1], show=args.show)
        return 0

    out, secs, clock_start = run(args.park, args.who, typed_by=args.typed_by,
                                 limit=args.limit,
                                 replay_from=args.replay_from,
                                 snap_dir=args.snapshot)
    summary = summarise(out)
    print(json.dumps(summary, indent=2))
    print(f"({secs:.1f}s)")
    if args.out:
        pathlib.Path(args.out).write_text(
            json.dumps({"summary": summary, "who": args.who,
                        "park": str(args.park), "clock_start": clock_start,
                        "results": out},
                       ensure_ascii=False, indent=1),
            encoding="utf-8")
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
