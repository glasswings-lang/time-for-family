"""Trim a park_words folder down to the keeper's own words (7 Dec 2026).

The word files were meant for PLAYER-MADE words, one file per kind. From the
first day they were also filled with copies of the game's own words, and once
the game's words live in the code (branch words-back-in-code) those copies are
duplicates. This leaves each file holding only the keeper's lines: words it
taught in play, its areas, nicknames, anything it added by hand.

    python dev/trim_word_files.py <park_words folder> [--dry-run]

What it does, in order:
  1. Copies the whole folder to <folder>.before-trim-<date-time> beside it,
     untouched, unless --dry-run.
  2. Asks the game for its own words for each file (by running one 'look' on
     a scratch park, which is when every word file's template is known).
  3. For each file, keeps every line that isn't blank, a comment, or one of
     the game's own lines. The "Words you taught the game while playing"
     heading is kept if anything sits under it.
  4. Prints, per file, how many lines were kept and the first few, so the
     keeper can be told in plain words what stayed.

A file with nothing of the keeper's in it is left empty, not deleted, so
nothing that expects it to exist is surprised. Files the game has no template
for (a creature's nickname file it has never seen, for instance) are left
exactly as they are.
"""

import datetime
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


# Read when first needed, so the park may not have made them on one look.
_STILL_READ = {"rooms.txt", "relations.txt", "leaving.txt", "settings.txt",
               "answers.txt", "beside_the_park.txt", "mute_targets.txt"}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    folder = Path(argv[1]).resolve()
    dry = "--dry-run" in argv
    # --shipped <folder>: where the game's record of what it shipped into
    # these files lives, when the folder being trimmed is a copy somewhere
    # else (the real one is found beside the folder by itself).
    shipped_baseline_dir = None
    if "--shipped" in argv:
        shipped_baseline_dir = Path(argv[argv.index("--shipped") + 1])
    if not folder.is_dir():
        print("Not a folder: %s" % folder)
        return 2

    import tff_play
    import tff_play_core
    import tff_vocab

    # Learn every file's template by running one move against THIS folder,
    # on a scratch park (never the keeper's save).
    scratch = Path(tempfile.mkdtemp(prefix="trim_words_")) / "p.json"
    tff_play.set_vocab_dir(folder)
    try:
        tff_play.command(str(scratch), "look", who="trim")
        tff_play_core._ensure_content()
    finally:
        pass

    if not dry:
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = folder.with_name(folder.name + ".before-trim-" + stamp)
        shutil.copytree(folder, backup)
        print("Backed up to %s" % backup)

    # The sentences file beside the folder: only the keeper's own wording
    # stays. The game's record of what it once wrote there goes with the copy.
    import tff_announcements as A
    said = folder.parent / "announcements.txt"
    record = folder.parent / "announcements_baseline.txt"
    if said.exists():
        mine = {k: v for k, v in A.own_announcements(folder.parent).items()
                if k in A.DEFAULT_ANNOUNCEMENTS}
        print("%-28s keeps %3d line(s)" % (said.name, len(mine)))
        if not dry:
            shutil.copy2(said, backup / said.name)
            said.write_text(A._OWN_LINES_HEADER + "".join(
                "\n%s: %s\n" % (k, v.replace("\n", "\\n"))
                for k, v in mine.items()), encoding="utf-8")
            if record.exists():
                shutil.move(str(record), str(backup / record.name))

    # Word files the park doesn't read any more: into the copy, out of the way.
    for f in sorted(folder.glob("*.txt")):
        if str(f) in tff_vocab._TEMPLATES or f.name in _STILL_READ:
            continue
        print("%-28s put away: the park doesn't read it" % f.name)
        if not dry:
            f.unlink()        # it's in the copy made above

    header = tff_play_core._LEARNED_HEADER
    for f in sorted(folder.rglob("*.txt")):
        key = str(f)
        raw = f.read_text(encoding="utf-8")
        taught_part = raw.split(header, 1)[1] if header in raw else ""
        taught = {tff_vocab._norm_line(l) for l in taught_part.splitlines()}
        # What earlier versions of the game shipped into this file (kept by
        # the game in user_data/text/_shipped): also the game's, not the
        # keeper's. Looked for beside the real folder's text directory.
        baseline = ""
        shipped_dir = folder.parent / "_shipped" / folder.name
        b = shipped_dir / f.relative_to(folder)
        if b.exists():
            baseline = b.read_text(encoding="utf-8")
        elif shipped_baseline_dir is not None:
            b = shipped_baseline_dir / f.relative_to(folder)
            if b.exists():
                baseline = b.read_text(encoding="utf-8")
        template = tff_vocab._TEMPLATES.get(key)
        if template is None and not baseline:
            print("%-28s left as it is (no game words known for it)"
                  % f.relative_to(folder))
            continue
        # On the safe side: a line is only treated as the game's if it is in
        # today's template or the game's own record of what it shipped. Git
        # history was tried and dropped (7 Dec 2026): earlier sessions wrote
        # the keeper's taught words into code COMMENTS ('browny', 'trible',
        # 'onwards = next'), so "in the history" didn't mean "the game's".
        mine = tff_vocab.own_lines(f, template=template or "",
                                   also_known=baseline)
        before = [l for l in mine if tff_vocab._norm_line(l) not in taught]
        after = [l for l in mine if tff_vocab._norm_line(l) in taught]
        out = before[:]
        if after:
            out += ["", header] + after
        text = ("\n".join(out) + "\n") if out else ""
        print("%-28s keeps %3d line(s)%s" % (
            f.relative_to(folder), len(mine),
            (": " + "; ".join(mine[:3])) if mine else ""))
        if not dry:
            f.write_text(text, encoding="utf-8")
    tff_play.set_vocab_dir(None)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
