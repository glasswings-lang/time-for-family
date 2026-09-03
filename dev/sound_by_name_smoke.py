"""sound_by_name_smoke -- the sound that goes with a reply survives you
rewording the reply.

`refusals-by-name-not-by-wording.md` says plainly that nobody had ever swept
for other places where the code reads its own shipped English. This is one,
found 2026-09-02 by doing that sweep.

Half of tff_play_sound was already right: `_reply_is_nonaction` asks which
MESSAGES were sent this turn before it falls back to reading words, and its
docstring explains why. The other half -- every positive cue in
`sound_cue_for` -- read the reply and nothing else. So rewording "Welcomed
{names}..." changed which sound played, or stopped one playing, and nothing
anywhere said why. On a screen reader the cue arrives BEFORE the sentence, so
a wrong one is not cosmetic.

WHAT THIS FILE GUARDS:

  1. Reword an announcement and its cue still fires -- matched by the message
     key, which is decided once from the wording in the code and then travels
     with the key.
  2. The wording fallback still works, for feed text arriving from another
     player (where no message was "said" in this turn at all).
  3. **"No pairs are expecting right now" does NOT play the babies-are-coming
     chime.** It did: the old test was the bare word "expecting", which that
     sentence contains. A cue that contradicts the words is what this module's
     own docstring calls worse than silence.

Run from the project root:   python dev/sound_by_name_smoke.py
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
import tff_play as P  # noqa: E402
import tff_play_sound as S  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    E.SETTINGS["backup_every_seconds"] = 0

    tmp = pathlib.Path(tempfile.mkdtemp())
    save = tmp / "park.json"
    st = E.new_state()
    st["rooms"] = [{"id": "r1", "name": "Cosy Room", "type": "indoor",
                    "slot_count": 8, "meters": {}, "creatures": []}]
    save.write_text(json.dumps(st), encoding="utf-8")
    sp = str(save)

    # --- 3: the empty list must not sound like good news -------------------
    r = P.command(sp, "list expecting", who="T")
    check("no pairs are expecting" in r.lower(),
          "an empty park really does say 'no pairs are expecting'", r[:60])
    # Asked of the WORDS on their own, and under a command that is NOT
    # read-only. Two earlier drafts of this check passed on the broken code
    # and proved nothing: `list` is read-only and returns no cue at all, so
    # the wording test it was aiming at never ran. This is the path that was
    # actually wrong -- a breed whose reply happens to carry the word.
    cue = S.sound_cue_for("breed", "No pairs are expecting right now.")
    check(cue != "expecting_summary",
          "'no pairs are expecting' does NOT play the babies chime",
          "read from the words -> %s" % cue)

    # --- 1: reword the line, and the cue still fires -----------------------
    # Adoption, through the real command, with the shipped wording replaced by
    # something sharing no words with it at all.
    path = pathlib.Path(E.TEXT_DIR) / "announcements.txt"
    r = P.command(sp, "adopt cat", who="T")
    before = S.sound_cue_for("adopt cat", r)
    check(before == "welcome" and "welcomed" in r.lower(),
          "a plain adoption plays the welcome cue to begin with",
          "%s -> %s" % (r[:60], before))

    with open(path, "a", encoding="utf-8") as f:
        f.write("\nadopt_welcomed: Two {word_pl} have moved into {room_name}. "
                "{names} are settling in.\n")
    E.load_announcements(E.TEXT_DIR)
    r2 = P.command(sp, "adopt cat", who="T")
    cue2 = S.sound_cue_for("adopt cat", r2)
    check("have moved into" in r2 and "welcomed" not in r2.lower(),
          "the reworded line really is what the park now says", r2[:80])
    check(cue2 == "welcome",
          "...and the welcome cue still fires, by key not by wording",
          "%s -> %s" % (r2[:60], cue2))

    # --- 2: the wording fallback, for text from somebody else's turn -------
    # Feed text: no message was said in THIS turn, so only the words are left.
    feed = "> adopt cat\nWelcomed Rosey and Kip - a pair of cats - into Nook."
    check(S.sound_cue_for("", feed) == "welcome",
          "another player's move still sounds right, read from the words",
          S.sound_cue_for("", feed))

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("sound_by_name_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
