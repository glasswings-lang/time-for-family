"""The park's sentences live in the game; the file holds only the keeper's own.

Until 22 Dec 2026 every sentence was also copied into announcements.txt, with a
second copy to compare it with, and both were rewritten on every start. Pinned:

  * a new park's file has no sentence in it, and is never written to after;
  * a line the keeper writes there is what the park says, until they delete it;
  * emptied, the line is silent;
  * an old, full copy doesn't hold back a sentence the game has since fixed,
    and a line they changed in it is still theirs;
  * trimming an old folder keeps their lines and nothing else.

Run from the project root:   python dev/own_sentences_smoke.py
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()
import tff_announcements as A  # noqa: E402

_failures = []


def check(ok, label, detail=""):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        print("        ", str(detail)[:400])
        _failures.append(label)


def full_copy(folder, lines, record=None):
    """The two files as the game used to write them."""
    for name, said in (("announcements.txt", lines),
                       ("announcements_baseline.txt", record)):
        if said is not None:
            (folder / name).write_text("# old header\n" + "".join(
                "%s: %s\n" % (k, v.replace("\n", "\\n"))
                for k, v in said.items()), encoding="utf-8")


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    shipped = dict(A.DEFAULT_ANNOUNCEMENTS)
    try:
        new = tmp / "new"
        A.load_announcements(new)
        f = new / "announcements.txt"
        first = f.read_text(encoding="utf-8")
        check(all(ln.startswith("#") or not ln for ln in first.splitlines())
              and A.ANNOUNCEMENTS == shipped,
              "a new park's file holds no sentence, and it says them all", first)
        check(not (new / "announcements_baseline.txt").exists(),
              "and there is no second copy")

        f.write_text(first + "\nwelcome_home: Hullo park!\\nHullo you.\n"
                     "time_resumed:\n", encoding="utf-8")
        mine = f.read_text(encoding="utf-8")
        A.load_announcements(new)
        check(A.format_announcement("welcome_home") == "Hullo park!\nHullo you.",
              "a line of the keeper's own is what the park says")
        check(A.is_silenced("time_resumed"), "an emptied line is silent")
        check(f.read_text(encoding="utf-8") == mine, "their file isn't touched")
        f.write_text(first, encoding="utf-8")
        A.load_announcements(new)
        check(A.ANNOUNCEMENTS == shipped,
              "with their lines deleted, the game's come back")

        old = tmp / "text"
        old.mkdir()
        then = dict(shipped, welcome_home="Welcom hoem.")
        full_copy(old, dict(then, sounds_muted="Hush now."), then)
        A.load_announcements(old)
        check(A.ANNOUNCEMENTS["welcome_home"] == shipped["welcome_home"],
              "an old copy doesn't hold back a sentence that was fixed since")
        check(A.ANNOUNCEMENTS["sounds_muted"] == "Hush now.",
              "and the line they changed in it is still theirs")
        check({k for k in shipped if A.ANNOUNCEMENTS[k] != shipped[k]}
              == {"sounds_muted"}, "nothing else in it counts as theirs",
              [k for k in shipped if A.ANNOUNCEMENTS[k] != shipped[k]][:9])

        (old / "park_words").mkdir()
        r = subprocess.run([sys.executable, str(ROOT / "dev" /
                                                "trim_word_files.py"),
                            str(old / "park_words")], capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        left = [ln for ln in (old / "announcements.txt").read_text(
            encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
        kept = list(old.glob("park_words.before-trim-*/announcements*.txt"))
        check(r.returncode == 0 and left == ["sounds_muted: Hush now."],
              "trimming keeps their line and nothing else", r.stderr or left[:5])
        check(len(kept) == 2 and not (old / "announcements_baseline.txt")
              .exists(), "with both old files kept in the copy it makes", kept)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), "; ".join(_failures)))
        return 1
    print("own_sentences_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
