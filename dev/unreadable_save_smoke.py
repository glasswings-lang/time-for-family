"""unreadable_save_smoke -- a park the game cannot READ is not a park to throw
away.

Found 2026-09-02, the hard way, on the keeper's own park. Twelve rooms and
about 145 animals became an empty park with nobody typing anything. The
mechanism is `tff_engine.load_state()`:

    except (OSError, json.JSONDecodeError):
        state = new_state()

A save that exists but cannot be parsed is silently treated as "no park yet",
and the very next save -- the hosted heartbeat's, five seconds later -- writes
that empty park over the original. No error. No warning. No copy.

`reset` is the one command that playing on cannot undo, and it takes a backup
first; its docstring says why, and the reasoning applies with more force here:
"a wipe with no copy breaks that promise in the place it would hurt most."
Reset at least asks. This path never even says it happened.

Exactly ONE place in the codebase wrote a backup before today, and it is
reset's. Restarting a park backs up nothing -- which matters because the
`.before-reset-*.bak` files sitting in user_data look exactly like restart
snapshots, so a keeper reasonably believes there is a net there.

WHAT THIS FILE GUARDS:

  1. A save that exists but cannot be parsed is COPIED somewhere before the
     game carries on. The bytes survive even though the park does not.
  2. The game still starts -- a corrupt file must not brick the park, only
     stop it being destroyed quietly.
  3. A MISSING file still means "new park", untouched: that is the ordinary
     first run and must not start hoarding backups of nothing.
  4. The state carries a note saying a copy was kept, so a caller can tell
     the player instead of leaving them to notice on their own.

Run from the project root:   python dev/unreadable_save_smoke.py
Sandboxed. Exit 0 = clean.
"""

import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def main():
    E.load_types()
    E.load_text_assets()

    tmp = pathlib.Path(tempfile.mkdtemp())
    save = tmp / "park.json"

    # A park worth losing: rooms and creatures, saved properly.
    E.STATE_FILE = save
    st = E.new_state()
    st["rooms"] = [{"id": "r1", "name": "the glimmer pond", "type": "aquatic",
                    "creatures": [E.new_creature("cat", "F"),
                                  E.new_creature("cat", "M")],
                    "slot_count": 8, "meters": {}}]
    E.save_state(st)
    original = save.read_text(encoding="utf-8")
    check(len(original) > 200 and '"rooms"' in original,
          "a real park is on disk to begin with", original[:60])

    # Now it is unreadable -- truncated, the shape a half-written file takes.
    save.write_text(original[:len(original) // 2], encoding="utf-8")

    loaded = E.load_state()

    # 2: still starts. An unreadable save must not brick the park.
    check(isinstance(loaded, dict) and "rooms" in loaded,
          "the game still starts on an unreadable save", type(loaded).__name__)

    # 1: and the bytes survive. THIS is the one that was missing.
    keeps = sorted(p for p in tmp.iterdir()
                   if p.name != "park.json" and p.suffix in (".bak", ".json"))
    kept_text = ""
    for p in keeps:
        try:
            kept_text = p.read_text(encoding="utf-8")
        except OSError:
            kept_text = ""
        if kept_text and kept_text in original:
            break
    check(bool(keeps) and kept_text and kept_text in original,
          "the unreadable park is copied aside before the game carries on",
          [p.name for p in tmp.iterdir()])

    # 4: and the state says so, so a caller can tell the player.
    check(bool(loaded.get("_unreadable_backup")),
          "the state carries the name of the copy, so it can be announced",
          sorted(loaded.keys())[:8])

    # 4b: and the park SAYS it, once, on the next turn. A copy kept quietly
    # is still a player finding an empty park with no explanation.
    import tff_play as P
    E.STATE_FILE = save
    r = P.command(str(save), "look", who="T")
    check("couldn't read your park" in r.lower() and "backups" in r.lower(),
          "the park says it kept the old file, and points at 'backups'",
          r[:200])
    r2 = P.command(str(save), "look", who="T")
    check("empty and waiting" in r2.lower()
          and "couldn't read your park" not in r2.lower(),
          "...once only -- the next turn still answers, and doesn't repeat it",
          r2[:160])

    # 3: a MISSING file is the ordinary first run -- no copy, no fuss.
    fresh_dir = pathlib.Path(tempfile.mkdtemp())
    E.STATE_FILE = fresh_dir / "new.json"
    first = E.load_state()
    check(isinstance(first, dict) and not list(fresh_dir.iterdir())
          and not first.get("_unreadable_backup"),
          "a missing save is still just a new park, with nothing kept aside",
          [p.name for p in fresh_dir.iterdir()])

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("unreadable_save_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
