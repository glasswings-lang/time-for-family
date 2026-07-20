"""Smoke test: our wording fixes reach you; your wording is never touched.

announcements.txt used to only TOP UP -- it added lines the game had newly
shipped, but never revisited one already in the file. So a reworded line
stayed stale in an existing park forever. Two real cases:

  - dym_meter told players to "say it again" (retyping the typo, which
    loops) long after the default was fixed
  - the village-birth lines still said "born in {village_name}" a month
    after the den redesign made the village stop breeding

Both were wording the player had never chosen -- they just inherited our
mistakes with no way to know.

The rule now, and what this pins:

  a line still exactly as the game wrote it  -> follows the game
  a line the player changed at all           -> theirs, forever
  no baseline notes to compare against       -> touch nothing

That last one matters most: without proof a line is untouched, staying out
of the way beats being helpful.

Run from the project root:   python dev/announcement_drift_smoke.py
Works in a temp dir. Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import tff_announcements as A  # noqa: E402

_failures = []
KEY = "welcome_home"


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def line_in(text_dir, key):
    path = text_dir / "announcements.txt"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(key + ":"):
            return line.split(":", 1)[1].strip()
    return None


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    shipped = A.DEFAULT_ANNOUNCEMENTS[KEY]
    try:
        A.load_announcements(tmp)
        check((tmp / "announcements.txt").exists(),
              "first run seeds announcements.txt")
        check((tmp / "announcements_baseline.txt").exists(),
              "first run also records what the game shipped")

        print("\nA line you never touched follows the game:")
        A.DEFAULT_ANNOUNCEMENTS[KEY] = "Welcome home, love."
        refreshed = A.load_announcements(tmp)
        check(KEY in (refreshed or []), "the reworded line is reported as refreshed")
        check(line_in(tmp, KEY) == "Welcome home, love.",
              "and the file on disk now has the new wording")
        check(A.ANNOUNCEMENTS[KEY] == "Welcome home, love.",
              "and the live park speaks the new wording")

        print("\nA line you made your own is left alone:")
        path = tmp / "announcements.txt"
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                f"{KEY}: Welcome home, love.", f"{KEY}: hullo park!!"),
            encoding="utf-8")
        A.load_announcements(tmp)          # notice her edit, re-record notes
        A.DEFAULT_ANNOUNCEMENTS[KEY] = "Welcome back."
        refreshed = A.load_announcements(tmp)
        check(KEY not in (refreshed or []), "her line is not refreshed")
        check(line_in(tmp, KEY) == "hullo park!!",
              "her wording survives a later change to the shipped default")
        check(A.ANNOUNCEMENTS[KEY] == "hullo park!!",
              "and the park still speaks her words, not ours")

        print("\nWith no notes to compare against, nothing is touched:")
        (tmp / "announcements_baseline.txt").unlink()
        A.DEFAULT_ANNOUNCEMENTS[KEY] = "Different again."
        refreshed = A.load_announcements(tmp)
        check(not refreshed, "nothing is refreshed without proof it's untouched")
        check(line_in(tmp, KEY) == "hullo park!!",
              "the file is left exactly as it was")

        print("\nNew lines are still added (top-up still works):")
        A.DEFAULT_ANNOUNCEMENTS["_smoke_brand_new"] = "A brand new line."
        A.load_announcements(tmp)
        check(line_in(tmp, "_smoke_brand_new") == "A brand new line.",
              "a newly shipped line appears in the file, editable")
    finally:
        A.DEFAULT_ANNOUNCEMENTS[KEY] = shipped
        A.DEFAULT_ANNOUNCEMENTS.pop("_smoke_brand_new", None)
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 56)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s):")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- our fixes reach you, your words stay yours.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
