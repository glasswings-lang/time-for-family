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
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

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
        A.load_announcements(tmp)          # notice their edit, re-record notes
        A.DEFAULT_ANNOUNCEMENTS[KEY] = "Welcome back."
        refreshed = A.load_announcements(tmp)
        check(KEY not in (refreshed or []), "their line is not refreshed")
        check(line_in(tmp, KEY) == "hullo park!!",
              "their wording survives a later change to the shipped default")
        check(A.ANNOUNCEMENTS[KEY] == "hullo park!!",
              "and the park still speaks their words, not ours")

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

        # ---- a message with more than one line in it ----
        #
        # One entry has to occupy ONE line of the file: it is read back with a
        # per-line loop that needs 'key:' at the front, so a real newline inside
        # a value orphans everything after it, and an orphan has no colon so it
        # is skipped in silence. Two shipped messages did contain real newlines
        # and were losing their second half on the way through.
        #
        # It looked fine, which is why it survived: the refresh pass compared the
        # truncated value against a baseline truncated the very same way, decided
        # the line was untouched, and put the full default back. The rescue held
        # right up until somebody EDITED the line -- from then on it was
        # correctly treated as theirs and the missing half never returned. So the
        # check that matters is the edited one, not the pristine one.
        print("\nA message with two lines in it:")
        MK = "_smoke_two_line"
        A.DEFAULT_ANNOUNCEMENTS[MK] = "First half.\nSecond half."
        A.load_announcements(tmp)
        check("\\n" in (line_in(tmp, MK) or ""),
              r"the file keeps it on one line, with a literal \n")
        check(A.ANNOUNCEMENTS[MK] == "First half.\nSecond half.",
              "and it reads back as two real lines")

        print("\n...and the half the player didn't touch isn't dropped:")
        txt = (tmp / "announcements.txt").read_text(encoding="utf-8")
        txt = txt.replace(MK + r": First half.\nSecond half.",
                          MK + r": My own first half.\nSecond half.")
        (tmp / "announcements.txt").write_text(txt, encoding="utf-8")
        A.load_announcements(tmp)
        got = A.ANNOUNCEMENTS[MK]
        check("My own first half." in got, "their edit is kept")
        check("Second half." in got,
              "THE BUG: the second half survives their edit")

        print("\nand a player can write their own break:")
        plain = "_smoke_plain"
        A.DEFAULT_ANNOUNCEMENTS[plain] = "One line only."
        A.load_announcements(tmp)
        txt = (tmp / "announcements.txt").read_text(encoding="utf-8")
        txt = txt.replace(plain + ": One line only.",
                          plain + r": Mine.\nWith a break I chose.")
        (tmp / "announcements.txt").write_text(txt, encoding="utf-8")
        A.load_announcements(tmp)
        check(A.ANNOUNCEMENTS[plain] == "Mine.\nWith a break I chose.",
              r"a hand-written \n becomes a real line break")
        A.load_announcements(tmp)
        check(A.ANNOUNCEMENTS[plain] == "Mine.\nWith a break I chose.",
              "...and it is still theirs on the next launch")

        print("\na message the game stops having is retired -- unless it's "
              "theirs:")
        # Nothing could REMOVE a line until 2026-08-09: the top-up only ever
        # adds. So consolidating two messages into one always left the loser
        # behind in the player's file, dead, editable to no effect -- the
        # exact confusion this whole file exists to prevent, created by the
        # act of tidying. Retirement closes that, on the same proof as the
        # refresh: we may only take away a line we can show they never
        # touched. The second check is the one that matters.
        retire_dead, retire_kept = "_smoke_retire_dead", "_smoke_retire_kept"
        A.DEFAULT_ANNOUNCEMENTS[retire_dead] = "Soon to be retired."
        A.DEFAULT_ANNOUNCEMENTS[retire_kept] = "Also soon to be retired."
        try:
            A.load_announcements(tmp)          # ship them, and record a baseline
            check(line_in(tmp, retire_dead) == "Soon to be retired.",
                  "a new message arrives as usual")
            # they reword one of the two, and leave the other alone
            path = tmp / "announcements.txt"
            path.write_text(
                path.read_text(encoding="utf-8").replace(
                    retire_kept + ": Also soon to be retired.",
                    retire_kept + ": Words I chose myself."),
                encoding="utf-8")
            # the game stops having both
            A.DEFAULT_ANNOUNCEMENTS.pop(retire_dead, None)
            A.DEFAULT_ANNOUNCEMENTS.pop(retire_kept, None)
            A.load_announcements(tmp)
            check(line_in(tmp, retire_kept) is not None
                  and line_in(tmp, retire_dead) is None,
                  "an untouched line the game no longer has is retired -- "
                  "while the file still has its other lines"),
            check(line_in(tmp, retire_kept) == "Words I chose myself.",
                  "...but a line THEY reworded stays, game or no game")
            # and nothing else went with them
            still = [k for k in A.DEFAULT_ANNOUNCEMENTS
                     if line_in(tmp, k) is None]
            check(not still,
                  "no shipped message was retired by accident"
                  + (f" (missing: {still[:4]})" if still else ""))
        finally:
            A.DEFAULT_ANNOUNCEMENTS.pop(retire_dead, None)
            A.DEFAULT_ANNOUNCEMENTS.pop(retire_kept, None)

        print("\nevery shipped message survives a write-then-read round trip:")
        fresh = pathlib.Path(tempfile.mkdtemp())
        try:
            A.load_announcements(fresh)
            lost = [k for k, v in A.DEFAULT_ANNOUNCEMENTS.items()
                    if A.ANNOUNCEMENTS.get(k) != v]
            check(not lost,
                  "no key comes back different from what we shipped"
                  + (f" (lost: {lost[:4]})" if lost else ""))
        finally:
            shutil.rmtree(fresh, ignore_errors=True)
    finally:
        A.DEFAULT_ANNOUNCEMENTS[KEY] = shipped
        for k in ("_smoke_brand_new", "_smoke_two_line", "_smoke_plain"):
            A.DEFAULT_ANNOUNCEMENTS.pop(k, None)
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
