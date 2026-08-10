"""Smoke test: the park still knows its own refusals after you reword them.

Two things need to know whether a reply was a refusal:

  * the success sound -- a fumble must not chime as though something happened;
  * the play log's `stuck` flag -- the single best bug-finding signal this
    project has (`[r for r in rows if r['stuck']]` against a real park is a
    ready-made list of things that failed a person).

Both used to work it out by READING THE REPLY'S ENGLISH, looking for "I
couldn't find" / "did you mean". That English lives in announcements.txt,
which is exactly the file the player is invited to rewrite. Reword one of
those lines and the sound starts lying -- and, far worse, the stuck log
quietly stops recording that command. Nothing errors. The stuck list simply
gets shorter, which looks exactly like the game getting better: a silent
failure in the instrument used to find every other failure, firing precisely
when somebody has been doing the thing this project most wants them to do.

Written up as docs/design/refusals-by-name-not-by-wording.md and fixed the
same day: a message's KEY doesn't change when its sentence does, so `_say`
notes the key of every line it produces and both consumers ask what was SENT.

What this pins, in two halves:

  1. On the shipped wording, nothing changed -- the same turns are stuck.
  2. With every refusal reworded past recognition, they are STILL stuck, and
     still don't chime.

Half 2 is the one that fails on the old code. It also checks its own teeth
first: the rewording must actually defeat the plain wording match, or the
whole test would pass for the wrong reason.

Run from the project root:   python dev/reworded_refusals_smoke.py
Builds its own park in a temp file. Exit 0 = clean.
"""

import json
import pathlib
import re
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_announcements as A  # noqa: E402
import tff_playlog  # noqa: E402
import tff_play as t  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


# Commands that should always count as friction: a name that isn't there, a
# room that isn't there, a word the park doesn't know, a meter typo.
REFUSALS = [
    "move Zzz to the fnargle",
    "go to the fnargle",
    "flibbertigibbet",
    "refill meaters",
]

# Nothing happened, but the park was warm about it rather than stuck: an
# unknown name after `pet` is read as a species it hasn't been taught, and it
# offers to learn. No chime (nothing was petted), no stuck flag (that isn't a
# wall). Kept because it's the case where the two lists genuinely differ.
TEACHABLE = "pet Zzz"

# ...and turns that plainly worked, so the flag isn't just always on.
FINE = ["look", "help"]


def last_logged(save):
    """The last turn written to the play log, as it was actually recorded."""
    path = pathlib.Path(tff_playlog.log_path(save))
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return json.loads(lines[-1])


def reword_every_refusal():
    """Rewrite every shipped refusal into prose sharing no words with the
    stems, keeping its {placeholders} so it still formats.

    Mutates the live ANNOUNCEMENTS shelf in place -- never rebinds it -- which
    is the same thing an edited announcements.txt does once it is loaded.
    Returns how many lines were changed."""
    stems = tuple(s.lower() for s in
                  tff_playlog.STUCK_MARKERS + t._NONACTION_STEMS)
    changed = 0
    for key, text in list(A.DEFAULT_ANNOUNCEMENTS.items()):
        text = str(text)
        if not any(s in text.lower() for s in stems):
            continue
        holes = " ".join(sorted(set(re.findall(r"\{[^{}]*\}", text))))
        A.ANNOUNCEMENTS[key] = ("Hmm. " + holes + " -- try another way.").strip()
        changed += 1
    return changed


def main():
    tmp = tempfile.mkdtemp(prefix="tff_reworded_")
    save = str(pathlib.Path(tmp) / "park.json")
    # A park with a room and somebody living in it, so a missed name is a
    # missed CREATURE. On an empty park the same typo is read as a species the
    # game hasn't been taught yet, which is a different (friendly) reply.
    for _ in range(14):
        t.command(save, "dig 100")
    t.command(save, "build an indoor room")
    t.command(save, "adopt cat")

    print("\n-- 1. on the shipped wording, the same turns are stuck --")
    for cmd in REFUSALS:
        t.command(save, cmd)
        check(last_logged(save)["stuck"] is True, f"{cmd!r} logs as stuck")
    for cmd in FINE:
        t.command(save, cmd)
        check(last_logged(save)["stuck"] is False, f"{cmd!r} does not")

    print("\n-- 2. the rewording really does defeat the old detector --")
    changed = reword_every_refusal()
    check(changed > 20, f"{changed} refusal lines reworded")
    defeated = []
    for cmd in REFUSALS:
        reply = t.command(save, cmd)
        if not tff_playlog.looks_stuck(reply):
            defeated.append(cmd)
    check(len(defeated) == len(REFUSALS),
          "reading the reply's English no longer spots any of them "
          f"({len(defeated)}/{len(REFUSALS)})")

    print("\n-- 3. ...and the park knows them anyway --")
    for cmd in REFUSALS:
        t.command(save, cmd)
        check(last_logged(save)["stuck"] is True,
              f"{cmd!r} still logs as stuck once reworded")

    print("\n-- 4. a reworded refusal still doesn't chime --")
    for cmd in ("refill meaters", "move Zzz to the fnargle", TEACHABLE):
        reply = t.command(save, cmd)
        check(t.sound_cue_for(cmd, reply) is None,
              f"{cmd!r} plays no success sound")

    print("\n-- 5. and a real move still does --")
    A.ANNOUNCEMENTS.clear()
    A.ANNOUNCEMENTS.update(A.DEFAULT_ANNOUNCEMENTS)
    t.command(save, "adopt cat")
    reply = t.command(save, "pet everyone")
    check(t.sound_cue_for("pet everyone", reply) is not None,
          "'pet everyone' still sounds like something happened")
    check(last_logged(save)["stuck"] is False, "...and isn't logged as stuck")

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        for f in _failures:
            print("   - " + f)
        return 1
    print("ALL PASS -- refusals are recognised by name, not by their wording.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
