"""expecting_when_smoke - the expecting list says WHEN the babies arrive.

The list told you the species, the room, and how many were coming, and never
the one thing you open it to find out. `due_at` has been on every expecting
record since the feature existed; nothing printed it.

There was a line that carried it -- `breed_conceived`, "a litter of cats
arrives in 40 minutes" -- but that was a whole sentence PER PAIR pushed at you
after a breed, and over a big park that built a wall of text spoken in one
breath. It was retired for exactly that and has now been removed. This is the
same information ASKED FOR rather than pushed, and as a fragment of the
existing row rather than a sentence of its own, so the row stays one line and
the words stay separately rewordable.

Every absence check here travels with a positive one from the SAME reply (rule
4): "no time shown" is equally true when the row rendered correctly without
one, when the row is empty, and when the whole view fell over.

Run from the project root:   python dev/expecting_when_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as P  # noqa: E402
import tff_announcements as A  # noqa: E402

_failures = []


def check(cond, label, detail=""):
    if cond:
        print("  ok    %s" % label)
    else:
        print("  FAIL  %s %s" % (label, detail))
        _failures.append(label)


def _state(due_offset, babies=2):
    """A park with one pair expecting, due `due_offset` seconds from now."""
    room = {"id": "r1", "name": "living room", "creatures": [], "slots": 10,
            "meters": {"food": 1.0}, "type": "indoor"}
    rec = {"id": "e1", "from_pair": "p1", "room_id": "r1", "species": "cat",
           "babies": [{"id": "b%d" % i} for i in range(babies)],
           "due_at": E.time.time() + due_offset}
    return {"rooms": [room], "village": [], "den": [], "expecting": [rec]}


print("the expecting list says when")

# ---- the whole point --------------------------------------------------
view = P._expecting_view(_state(3600))
check("living room" in view,
      "positive control: the row renders at all, naming the room",
      "(got %r)" % (view,))
check("arriving in" in view, "...and says when they arrive",
      "(got %r)" % (view,))
check("2 on the way" in view, "...without losing the count it already had",
      "(got %r)" % (view,))
check(len([l for l in view.splitlines() if l.strip().startswith("-")]) == 1,
      "...still ONE line per pair, not a sentence of its own",
      "(got %r)" % (view,))

# ---- overdue: say nothing rather than "in 0 seconds" -------------------
# Paired with a positive from the same reply, or "no time" would also be
# satisfied by an empty view or a crash.
view = P._expecting_view(_state(-30))
check("living room" in view and "arriving in" not in view,
      "an overdue pair still renders its row, without claiming a time for "
      "something already due", "(got %r)" % (view,))

# ---- no due time at all ------------------------------------------------
st = _state(3600)
del st["expecting"][0]["due_at"]
view = P._expecting_view(st)
check("living room" in view and "arriving in" not in view,
      "a record with no due time still renders its row, and doesn't invent "
      "a time", "(got %r)" % (view,))

# ---- the words are the player's ---------------------------------------
# The fragment has to be a real registered line, or rewording it in
# announcements.txt does nothing -- the failure this whole area exists to stop.
check("expecting_when" in A.DEFAULT_ANNOUNCEMENTS,
      "the fragment is shipped, so it reaches announcements.txt")
check("expecting_when" in A._ANNOUNCEMENT_DOCS,
      "...and documented, so its placeholder is explained")
check("{when}" in A.DEFAULT_ANNOUNCEMENTS["expecting_row"],
      "...and the row has a place to put it")

# Blanking a fragment turns it off, the same as the two beside it.
_real = dict(A.ANNOUNCEMENTS)
try:
    A.ANNOUNCEMENTS["expecting_when"] = ""
    view = P._expecting_view(_state(3600))
    check("living room" in view and "arriving in" not in view,
          "blanking the fragment turns the time off and leaves the rest of "
          "the row intact", "(got %r)" % (view,))
finally:
    A.ANNOUNCEMENTS.clear()
    A.ANNOUNCEMENTS.update(_real)

print()
if _failures:
    print("%d FAILURE(S): %s" % (len(_failures), ", ".join(_failures)))
    sys.exit(1)
print("OK - the expecting list answers 'when', in words the player owns.")
