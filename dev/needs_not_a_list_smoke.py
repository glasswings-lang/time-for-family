"""A needs.txt is a structure, not a list, and the top-up must leave it alone.

Every other file under a species is a pool: one entry per line, order doesn't
matter, and the top-up's job is to append whatever the game has started
shipping since your copy was written. `_shipped_text_targets` finds those by
globbing `*.txt` in the shipped species folder — so the moment a `needs.txt`
appears in `assets/`, it is swept up with the name pools and merged line by
line.

A need is three labelled lines that only mean anything together. Merging one
line-wise fails in two ways, and both are the silent kind:

1. **A newly shipped need that shares a line with one already there arrives
   with that line missing.** Ship *Sitting / you say: practise / runs out
   after: never* into a file that already says `runs out after: never` and the
   rate is deduped away as already-present. The half-need that lands has no
   readable duration, so `_parse_needs_text` drops it — the player can SEE
   "Sitting" sitting in their own file and the game does not have it.
2. **A shipped RATE change appends a bare `runs out after: 3 days`** on its
   own: an orphan line naming nothing, doing nothing.

Both were run before the fix, on real files, and are what this pins.

What it costs: a needs.txt added to a shipped species later reaches new parks
only, exactly as species JSON already does. That is a known gap somebody can
be told about. A file that quietly loses a need is not.

What's pinned:

- `needs.txt` is not among the files the top-up will touch, while the name
  pools beside it still are (paired — an empty target list would satisfy the
  first half on its own)
- the two corruptions are demonstrated against `top_up_text_file` directly, so
  this file records what would happen rather than asserting it can't
- and the ordinary pools still top up, so the exclusion is a scalpel

Run from project root:   python dev/needs_not_a_list_smoke.py
Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


V1 = ("Sunning\nyou say: sun\nruns out after: 2 days\n\n\n"
      "Coming when called\nyou say: beckon\nruns out after: never\n")
V2 = V1 + "\n\nSitting\nyou say: practise\nruns out after: never\n"


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine as E

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_needs_notlist_"))
    ud = tmp / "user_data"
    td, ty = ud / "text", ud / "types"
    shutil.copytree(ROOT / "assets" / "types", ty)
    shutil.copytree(ROOT / "assets" / "text", td)
    E.USER_DATA_DIR = ud
    E.TEXT_DIR = td
    E.TYPES_DIR = ty
    E.SPECIES_DIR = ty / "species"
    E.ROOM_TYPES_DIR = ty / "room_types"
    # A COPY of the shipped tree, with a needs.txt planted in it. Pointing at
    # the real assets/ would make this check depend on whether any species
    # happens to ship needs today -- it would have passed on the code that had
    # the bug, for no better reason than that the file wasn't there yet.
    fake_assets = tmp / "assets_text"
    shutil.copytree(ROOT / "assets" / "text", fake_assets)
    (fake_assets / "species" / "cat" / "needs.txt").write_text(
        V1, encoding="utf-8")
    E.ASSETS_TEXT_DIR = fake_assets

    print("the top-up leaves a needs.txt alone, and only a needs.txt")
    check((fake_assets / "species" / "cat" / "needs.txt").exists(),
          "there IS a shipped needs.txt for it to find (without this the "
          "check below passes on an empty folder)")
    targets = E._shipped_text_targets()
    needs_targets = [t for t in targets if t.endswith("needs.txt")]
    pool_targets = [t for t in targets if t.endswith("names_female.txt")]
    check(not needs_targets,
          "no species' needs.txt is a top-up target", needs_targets[:3])
    # Paired: an empty or broken target list would satisfy the check above all
    # by itself, and say nothing about whether the exclusion is a scalpel.
    check(len(pool_targets) >= 5,
          "while the name pools beside them still are (%d of them) -- so this "
          "is an exclusion, not an empty list" % len(pool_targets))

    print("\nwhat it is being protected from, run rather than asserted")
    live = tmp / "needs.txt"
    live.write_text(V1, encoding="utf-8")
    E.top_up_text_file(live, V1)                 # first run: record a baseline
    added = E.top_up_text_file(live, V2)         # the game ships a third need
    got = E._parse_needs_text(live.read_text(encoding="utf-8"))
    check("Sitting" in (added or []) and "runs out after: never" not in (added or []),
          "a shared line is deduped away, so the new need arrives incomplete",
          added)
    check([n["label"] for n in got] == ["Sunning", "Coming when called"],
          "...and the game then drops it in silence -- the player can see it "
          "in their file and the park does not have it",
          [n["label"] for n in got])

    live2 = tmp / "n2.txt"
    live2.write_text(V1, encoding="utf-8")
    E.top_up_text_file(live2, V1)
    added2 = E.top_up_text_file(live2, V1.replace("2 days", "3 days"))
    check(added2 == ["runs out after: 3 days"],
          "and a shipped rate change appends a bare orphan line that names "
          "nothing", added2)

    print("\nan ordinary pool still tops up, exactly as before")
    pool = tmp / "names_female.txt"
    pool.write_text("Mittens\nLuna\n", encoding="utf-8")
    E.top_up_text_file(pool, "Mittens\nLuna\n")
    added3 = E.top_up_text_file(pool, "Mittens\nLuna\nHazel\n")
    check(added3 == ["Hazel"],
          "a newly shipped name reaches a park that already exists", added3)

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All needs-are-not-a-list checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
