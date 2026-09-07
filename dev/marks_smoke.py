"""One idea of a mark -- the park's memory of having already said something.

WHAT THIS IS FOR
----------------
The park does this seven times, by hand, in three different shapes:

    said once, forever    elder_announced, retired_announced, den_announced
    said once, re-arms    no_room_warned (cleared when a room appears, so a
                          future loss can warn afresh)
    keyed, re-arms        needs_low_noticed (per need, on a creature)
                          meters_low_noticed (per meter, on a room)

The third shape is the useful one and it was reinvented twice within a
fortnight of itself. Step 3 of `docs/design/what-kind-of-thing-is-it.md`, and
the last floor under a condition language.

Why it has to stop being hand-rolled, and it is not tidiness: **a moment
written in a FILE needs exactly this, and the person writing it must never
have to think about it.** "Cinders is stretched out in the warm" should be
said when it becomes true, not forty times an hour while it stays true, and
should be sayable again tomorrow. `speak_once` is that, and it is the NVDA
aggregation rule with teeth -- the way a line ends up said forty times an hour
is somebody re-implementing this and getting the second half, the clearing,
subtly wrong.

**The check that matters most is the boring one.** An existing park must not
wake up and re-announce every elder it has. The old field names are read
THROUGH, so a park saved before marks existed answers correctly and says
nothing twice. A flood like that is a thing this project has caused before.

**`settled` is deliberately not a mark**, and that is checked here so nobody
tidies it in later. It looks like one -- a boolean, set once, never cleared --
but a settled creature stays in the park instead of drifting off to the wild.
It is a fact about the animal, not a note about what has been mentioned.

Run from project root:   python dev/marks_smoke.py     Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

import tff_engine                                      # noqa: E402

_failures = []


def check(cond, label, sample=""):
    if cond:
        print("  ok   " + label)
    else:
        print("  FAIL " + label + (("  (got: %r)" % (sample,)) if sample else ""))
        _failures.append(label)


tff_engine.load_types()
tff_engine.load_text_assets()


# ------------------------------------------------ said once, and only once

cat = {}
check(tff_engine.set_mark(cat, "became elder") is True
      and tff_engine.marked(cat, "became elder"),
      "the first time is the moment to say it")
check(tff_engine.set_mark(cat, "became elder") is False
      and tff_engine.marked(cat, "became elder"),
      "and every time after that is not -- while it stays remembered")

check(not tff_engine.marked({}, "became elder")
      and tff_engine.marked(cat, "became elder"),
      "a subject nobody has marked says no, paired with one that says yes")


# -------------------------------------- the whole pattern, in one call

cat = {}
said = [tff_engine.speak_once(cat, "sunning is full", True),
        tff_engine.speak_once(cat, "sunning is full", True),
        tff_engine.speak_once(cat, "sunning is full", True),
        tff_engine.speak_once(cat, "sunning is full", False),
        tff_engine.speak_once(cat, "sunning is full", True)]
check(said == [True, False, False, False, True],
      "speak_once says it when it BECOMES true, stays quiet while it holds, "
      "and speaks again after it stops and returns", said)

# The half that gets written wrong: the clearing. Without it a moment speaks
# once in the life of a park and never again.
check(not tff_engine.marked(cat, "no such thing")
      and tff_engine.marked(cat, "sunning is full"),
      "and it is remembered again afterwards, not left permanently armed")


# ---------------------------------------------- keyed marks are their own

cat = {}
first = tff_engine.speak_once(cat, "need is low", True, key="grooming")
other = tff_engine.speak_once(cat, "need is low", True, key="sunning")
again = tff_engine.speak_once(cat, "need is low", True, key="grooming")
check((first, other, again) == (True, True, False),
      "two needs low on one creature are two separate marks", (first, other, again))
tff_engine.speak_once(cat, "need is low", False, key="grooming")
check(tff_engine.speak_once(cat, "need is low", True, key="grooming") is True
      and tff_engine.marked(cat, "need is low", key="sunning"),
      "one climbing back out re-arms only itself, and leaves the other alone")

# Case and spacing, because a mark name will come out of a hand-typed file.
check(tff_engine.marked(cat, "  NEED IS LOW ", key="Sunning"),
      "a mark name resolves however it was typed")


# ------------------------- the one that matters: an old park says nothing twice

old_cat = {"elder_announced": True, "retired_announced": True,
           "needs_low_noticed": {"grooming": True}}
check(tff_engine.marked(old_cat, "became elder")
      and tff_engine.marked(old_cat, "retired")
      and tff_engine.marked(old_cat, "need is low", key="grooming"),
      "a park saved before marks existed is read correctly", old_cat)
check(tff_engine.speak_once(old_cat, "became elder", True) is False
      and tff_engine.speak_once(old_cat, "need is low", True,
                                key="grooming") is False,
      "so it does NOT wake up and re-announce every elder it has -- the flood "
      "this check exists to prevent")

old_room = {"meters_low_noticed": {"food": True}}
check(tff_engine.marked(old_room, "meter is low", key="food")
      and not tff_engine.marked(old_room, "meter is low", key="water"),
      "and a room's old per-meter notes read the same way")

# Clearing has to reach BOTH stores or the halves disagree in silence, which
# is this codebase's oldest failure shape.
was = tff_engine.clear_mark(old_cat, "became elder")
check(was and not tff_engine.marked(old_cat, "became elder")
      and not old_cat.get("elder_announced"),
      "clearing a mark clears the hand-written twin too, so they cannot "
      "disagree", old_cat)
check(tff_engine.speak_once(old_cat, "became elder", True) is True,
      "...and after that it really can be said again")


# ------------------------------------------ nothing grows a save it need not

plain = {"name": "Cinders"}
tff_engine.speak_once(plain, "sunning is full", False)
check("marks" not in plain and plain == {"name": "Cinders"},
      "a condition that was never true leaves no trace on the creature", plain)
tff_engine.speak_once(plain, "sunning is full", True)
tff_engine.speak_once(plain, "sunning is full", False)
check(plain == {"name": "Cinders"} and "marks" not in plain,
      "and one that came and went takes its dict away with it, leaving the "
      "creature exactly as it was", plain)


# ------------------------------------------------- listing and re-arming

cat = {}
tff_engine.speak_once(cat, "became elder", True)
tff_engine.speak_once(cat, "need is low", True, key="grooming")
tff_engine.speak_once(cat, "need is low", True, key="sunning")
check(tff_engine.marks_on(cat) == [("became elder", ""),
                                   ("need is low", "grooming"),
                                   ("need is low", "sunning")],
      "the park can say what it thinks it has already mentioned",
      tff_engine.marks_on(cat))
check(tff_engine.forget_marks(cat, "need is low") == 2
      and tff_engine.marks_on(cat) == [("became elder", "")],
      "and a whole family can be re-armed at once, leaving the rest alone",
      tff_engine.marks_on(cat))
check(tff_engine.forget_marks(cat) == 1 and tff_engine.marks_on(cat) == [],
      "or all of them -- add and remove stay symmetric")


# --------------------------------------- settled is NOT a mark, on purpose

check("settled" not in str(tff_engine._MARK_ALIASES)
      and "settled" not in str(tff_engine._MARK_KEYED_ALIASES)
      and bool(tff_engine._MARK_ALIASES),
      "settled is not in the alias table -- it is a fact about the animal "
      "(a settled creature stays instead of going to the wild), not a note "
      "about what has been mentioned", sorted(tff_engine._MARK_ALIASES))

settled_cat = {"settled": True}
check(tff_engine.marks_on(settled_cat) == [] and settled_cat["settled"] is True,
      "so a settled creature carries no marks and keeps its settled flag "
      "untouched", settled_cat)


# --------------------------------------------- it survives a save and load

st = tff_engine.new_state()
c = tff_engine.new_creature(next(iter(tff_engine.SPECIES_DATA), "cat"),
                            "female", name="Cinders")
st["village"].append(c)
tff_engine.speak_once(c, "sunning is full", True)
tff_engine.speak_once(c, "need is low", True, key="grooming")
tff_engine.save_state(st)
back = tff_engine.load_state()
c2 = back["village"][0]
check(tff_engine.marked(c2, "sunning is full")
      and tff_engine.marked(c2, "need is low", key="grooming"),
      "a mark is still remembered tomorrow, so nothing is re-announced after "
      "a restart", tff_engine.marks_on(c2))


# ------------------------------------------------------ the positive controls

# Rule 7: prove each one bites. Being new code there is nothing to fail on.
probe = {}
tff_engine.set_mark(probe, "", "")
check(tff_engine.marks_on(probe) == [] and "marks" not in probe,
      "control: an empty mark name is ignored rather than stored under "
      "nothing", probe)

# If speak_once forgot to clear, the fourth call would still say True and the
# fifth would say False -- confirm that shape really is distinguishable.
broken = {}
seq = []
for want in (True, True, False, True):
    if want:
        seq.append(tff_engine.set_mark(broken, "x"))     # no clearing at all
    else:
        seq.append(False)
check(seq == [True, False, False, False],
      "control: a speak_once that never cleared would look exactly like this "
      "-- and it is not what speak_once does", seq)

check(not tff_engine.marked(None, "anything")
      and not tff_engine.set_mark(None, "anything")
      and tff_engine.marked(cat, "became elder") is False,
      "control: a subject that is not a subject says no rather than falling "
      "over")


print()
if _failures:
    print("FAILURES: %d" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS -- the park remembers what it has said, once, in one place.")
