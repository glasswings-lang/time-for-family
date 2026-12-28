"""room_guest_list_kept_smoke -- saying so when a guest-list edit KEEPS an
animal because the room it just lost is the only home it has.

Found 2026-09-02 by hand-playing the room-type editor rather than reading it.
Typing 'edit type Indoor' -> 'which animals live here' -> 'dogs, hamsters,
mice' answered "Lovely -- changed the Indoor's which animals live here", and
then the very next Indoor room built still housed cats. Nothing anywhere said
why.

The KEEPING is right and stays: remove_room_type_from_species refuses to leave
a species homeless, deliberately, so a guest list typed in a hurry can't strand
every cat in the park in the village. What was missing is the sentence. That
function's own docstring has always said the False comes back "so the caller
can say so" -- and no caller ever did. Same shape as _rooms_caught_up, one
field along: honest about the template, mute about the animals.

WHAT THIS FILE GUARDS:

  1. Dropping an only-home species from a room type's guest list SAYS which
     animals stayed behind, in the same reply as the confirmation.
  2. It names only the ones actually kept -- a species with somewhere else to
     live really is removed, and must not be named as staying.
  3. It stays quiet when nothing was kept, so the line can't become noise on
     every guest-list edit.
  4. The wording is a registered key, not a hard-coded sentence, and it is
     shipped and documented like every other line.

Shipped data this leans on (assets/types/species): cat and hamster claim
`indoor` and nothing else; brownie also has glade, mouse also has outdoor.

Run from the project root:   python dev/room_guest_list_kept_smoke.py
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
import tff_announcements as A  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def write_state():
    save = pathlib.Path(tempfile.mkdtemp()) / "p.json"
    save.write_text(json.dumps(E.new_state()), encoding="utf-8")
    return str(save)


def edit_guest_list(save, drop, add=()):
    """Drive the real typed walkthrough and hand back the LAST reply -- the
    one carrying the confirmation. Driven through P.command, not by calling
    the updater, because the thing under test is what a player is told."""
    P.command(save, "edit type indoor", who="T")
    reply = _sandbox.swap_list(lambda line: P.command(save, line, who="T"),
                               "which animals live here", drop, add)
    P.command(save, "done", who="T")
    return reply


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = write_state()

    # --- 1 + 2: the kept ones are named, the removed ones are not ---------
    # 'dogs' alone drops four: cat and hamster have nowhere else and are kept;
    # brownie (glade) and mouse (outdoor) do, and really go. Both halves are
    # read off the SAME reply -- an absence check on its own would be equally
    # true of a crash or an empty string.
    r = edit_guest_list(save, ["brownie", "mouse", "hamster", "cat"])
    low = r.lower()
    check("stayed on the list" in low and "cats" in low,
          "an only-home species is named as having stayed", r[:220])
    check("stayed on the list" in low
          and "brownies" not in low and "mice" not in low,
          "a species with another home is not named as staying", r[:220])
    check("only home" in low,
          "the reply says WHY they stayed, not just that they did", r[:220])

    # The confirmation itself still arrives -- the new line is an addition to
    # the reply, not a replacement for it.
    check("anything else" in low and "took away" not in low,
          "the question still lands, and nothing claims the cat went", r[:220])

    # --- 3: silent when nothing was kept ----------------------------------
    # Indoor now houses exactly cat, hamster and dog; asking for all three
    # drops nobody, so there is nothing to report.
    r2 = edit_guest_list(save, [], ["mouse"])
    check("i added mouse" in r2.lower() and "stayed on the list" not in r2.lower(),
          "nothing kept -> the line stays quiet (paired with a real reply)",
          r2[:220])

    # --- 4: a line the keeper can reword ----------------------------------
    key = "room_edit_species_kept"
    check(key in A.DEFAULT_ANNOUNCEMENTS and key in A._ANNOUNCEMENT_DOCS,
          "'%s' is shipped and documented" % key)
    # Reworded through the FILE, not the live dict: a turn re-reads
    # announcements.txt, so an in-memory override proves nothing about the
    # thing the keeper actually edits. Appended, because the loader takes the
    # last line for a key.
    path = pathlib.Path(E.TEXT_DIR) / "announcements.txt"
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n%s: REWORDED {names} / {room}.\n" % key)
    E.load_announcements(E.TEXT_DIR)
    r3 = edit_guest_list(save, ["cat"])
    check("REWORDED" in r3 and "cats" in r3,
          "the keeper's own announcements.txt line reaches the screen",
          r3[:220])

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("room_guest_list_kept_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
