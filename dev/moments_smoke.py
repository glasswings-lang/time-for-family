"""A rule the keeper can write: when this, say that.

WHAT THIS IS FOR
----------------
This is the thing the three floors were built for -- measures, thing-state and
marks -- and the answer to the fear that started the whole arc: every mechanic
that lives only in Python stops being extendable the day nobody with Python
access is around.

A moment is a block in `moments.txt`:

    Sunbathing
    when: sunning is full
    say: [name] is stretched out in the warm, entirely done with the day.

Two `when` lines mean both must hold, and **there is no "and" in the file.**
Sage's rule, and the one that unstuck this arc: *"'And' is too a connecting,
specifying word. It lives in Python."* A person writes the second line; the
joining is the engine's job.

What this pins, worst mistake first:

1. **It says it ONCE.** On the tick the whole `when` becomes true, and not
   again while it stays true -- but again later if it stops and returns. A
   moments file has no rate limit in it and no number to keep in step with a
   need's decay, because that is the park's job and not the author's.
2. **Several animals at once is ONE line.** CLAUDE.md requires it and NVDA's
   queue is the reason: per-creature announcements at scale freeze the screen
   reader.
3. **A mistake is SAYABLE.** A moment that cannot be read never fires, which
   looks exactly like one whose condition is not true yet -- the worst failure
   shape this project has: you write the rule you meant, nothing happens, and
   the reasonable conclusion is that the whole system is broken. So `check my
   rules` names the moment and says what the level could have been.
4. **A rule about a thing you have not dug up yet is NOT a mistake.** A moment
   about a cozy basket gets written before the basket is found. Reporting that
   would call every new rule an error.
5. **Nobody's park changes because it updated.** Every example in the shipped
   file is commented out.

Run from project root:   python dev/moments_smoke.py     Exit 0 = clean.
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
tff_engine.ensure_text_assets()
tff_engine.load_text_assets()

SPECIES = next(iter(tff_engine.SPECIES_DATA), "cat")
NEED = tff_engine.species_needs(SPECIES)[1]
NEED_WORD = NEED["label"].lower()
OBJECT = tff_engine.OBJECTS[0]["name"]


def write(text):
    tff_engine._moments_path().write_text(text, encoding="utf-8")
    tff_engine._MOMENTS_CACHE.clear()


def park(names=("Cinders",)):
    st = tff_engine.new_state()
    cats = [tff_engine.new_creature(SPECIES, "female", name=n) for n in names]
    room = {"id": "r1", "type": next(iter(tff_engine.ROOM_TYPES), "indoor"),
            "name": "Nook", "creatures": cats, "slot_count": 8, "meters": {}}
    tff_engine.reconcile_room_meters(room)
    st["rooms"].append(room)
    return st, room, cats


def fill(cats, at=1.0):
    for c in cats:
        c.setdefault("needs", {})[NEED["key"]] = at


# ------------------------------------------- the shipped file changes nothing

check(tff_engine._moments_path().exists(),
      "a fresh park gets a moments.txt to write in")
check(tff_engine.moments() == []
      and "when:" in tff_engine._moments_path().read_text(encoding="utf-8"),
      "and every example in it is switched off, so no park starts saying new "
      "things because it updated -- while still SHOWING the shape",
      tff_engine.moments())


# ------------------------------------------------------ it says it, once

write("Sunbathing\nwhen: %s is full\n"
      "say: [name] is stretched out in the warm.\n" % NEED_WORD)
st, room, cats = park()
fill(cats, 0.0)
check(tff_engine.moments_pass(st) == [],
      "a moment whose when is not true says nothing")
fill(cats, 1.0)
said = tff_engine.moments_pass(st)
check(said == ["Cinders is stretched out in the warm."],
      "it speaks when the when BECOMES true, in the keeper's own words", said)
check(tff_engine.moments_pass(st) == [] and tff_engine.moments_pass(st) == [],
      "and then stays quiet, however often the park is asked")
fill(cats, 0.0)
tff_engine.moments_pass(st)
fill(cats, 1.0)
check(tff_engine.moments_pass(st) == ["Cinders is stretched out in the warm."],
      "but it can be said again after it stops being true and returns")


# ------------------------------------------ two whens mean both, with no "and"

write("Both\nwhen: %s is full\nwhen: age is elder\nsay: [name] dozes.\n"
      % NEED_WORD)
st, room, cats = park()
fill(cats, 1.0)
check(tff_engine.moments_pass(st) == [],
      "with one of two conditions true it stays quiet")
elder_at = tff_engine.species_old_age_seconds(
    tff_engine.SPECIES_DATA.get(SPECIES, {}).get("spec", {}))
check(elder_at > 0, "the test species really does become an elder", elder_at)
for c in cats:
    c.pop("mature_at", None)
    c["age_seconds"] = elder_at + 1.0
check(tff_engine.moments_pass(st) == ["Cinders dozes."],
      "and speaks once BOTH are, with no joining word anywhere in the file")


# ------------------------------------- several at once is one line, not five

write("Sunbathing\nwhen: %s is full\nsay: [name] is in the warm.\n"
      "say many: [names] are all in the warm.\n" % NEED_WORD)
st, room, cats = park(("Cinders", "Juniper", "Pip"))
fill(cats, 1.0)
said = tff_engine.moments_pass(st)
check(said == ["Cinders, Juniper and Pip are all in the warm."],
      "three animals doing the same thing is ONE line -- the NVDA rule, and "
      "the whole reason say many exists", said)

# Without a `say many` it still must not say it three times.
write("Sunbathing\nwhen: %s is full\nsay: [name] is in the warm.\n" % NEED_WORD)
st, room, cats = park(("Cinders", "Juniper", "Pip"))
fill(cats, 1.0)
said = tff_engine.moments_pass(st)
check(len(said) == 1 and "Cinders" in said[0] and "Pip" in said[0],
      "and with no say many line it is still one line, names joined in", said)


# ---------------------------------------------- a thing, wherever it is

write("Chasing\nwhen: the %s is on\nsay: [name] tears after it.\n" % OBJECT)
st, room, cats = park()
st["inventory"]["objects"][OBJECT] = {"count": 1, "description": "x"}
check(tff_engine.moments_pass(st) == [],
      "a thing that is not on says nothing")
one, err = tff_engine.individuate_carried(st, OBJECT)
tff_engine.set_thing_state(one, "on")
check(err is None
      and tff_engine.moments_pass(st) == ["Cinders tears after it."],
      "a thing in your POCKET being on is enough -- being somewhere does not "
      "stop anything", err)


# ---------------------------------------------- a mistake can be said out loud

write("Typo\nwhen: %s is sparkly\nsay: never.\n\n"
      "Unknown\nwhen: wibble is full\nsay: never.\n\n"
      "Fine\nwhen: the %s is on\nsay: fine.\n" % (NEED_WORD, OBJECT))
st, room, cats = park()
problems = tff_engine.moment_problems(st)
joined = " | ".join(problems)
check(any("sparkly" in p and NEED_WORD in p for p in problems),
      "a level that does not exist is reported, by moment and by word", joined)
check(any("'full'" in p for p in problems),
      "...and the reply says which levels that thing DOES have", joined)
check(any("wibble" in p for p in problems),
      "a name the park has never heard of is reported too", joined)
check(len(problems) == 2 and not any(OBJECT in p for p in problems),
      "but a rule about a thing you have not dug up yet is NOT a mistake -- "
      "every moment about an object is written before the object is found",
      joined)


# ------------------------------------------------------ a park with no file

write("")
st, room, cats = park()
fill(cats, 1.0)
check(tff_engine.moments_pass(st) == [] and tff_engine.moment_problems(st) == [],
      "an empty moments file is silent, not an error")

# A block with no `say` cannot speak, so it is not a moment.
write("Nameless\nwhen: %s is full\n" % NEED_WORD)
check(tff_engine.moments() == [],
      "a block with no say line is dropped -- a moment that cannot speak is "
      "not a moment", tff_engine.moments())

# A block with no `when` is always true, which is a reasonable thing to want.
write("Always\nsay: The park is quietly itself.\n")
st, room, cats = park()
check(tff_engine.moments_pass(st) == ["The park is quietly itself."],
      "a moment with no when at all says its line once")


# ------------------------------------------------- it survives a save and load

write("Sunbathing\nwhen: %s is full\nsay: [name] is in the warm.\n" % NEED_WORD)
st, room, cats = park()
fill(cats, 1.0)
tff_engine.moments_pass(st)
tff_engine.save_state(st)
back = tff_engine.load_state()
check(tff_engine.moments_pass(back) == [],
      "a moment already said is not said again after a restart",
      tff_engine.moments_pass(back))


# ------------------------------------------------------ the positive controls

# Rule 7: prove each shape can fail. Being new code there is nothing to fail
# on, so each control plants the mistake its check exists for.

# If two `when` lines collapsed into one -- the read_blocks overwrite that had
# to be fixed for this -- the moment would fire on the LAST condition alone.
parsed = tff_engine.read_moments(
    "Both\nwhen: a is full\nwhen: b is low\nsay: x.\n")
check(parsed and parsed[0]["when"] == ["a is full", "b is low"],
      "control: both when lines survive being read -- one overwriting the "
      "other is the silent failure this needed a reader change for",
      parsed[0]["when"] if parsed else None)

# If speak_once were skipped, a true condition would say its line every tick.
write("Sunbathing\nwhen: %s is full\nsay: [name] is in the warm.\n" % NEED_WORD)
st, room, cats = park()
fill(cats, 1.0)
first = tff_engine.moments_pass(st)
tff_engine.forget_marks(cats[0])
second = tff_engine.moments_pass(st)
check(first and second and first == second,
      "control: re-arming by hand makes it speak again -- so the silence "
      "above was the mark doing its job, not the moment failing to match",
      (first, second))

check(tff_engine.condition_holds("nonsense", None, cats[0], room)[1] != "",
      "control: a when line that is not a sentence at all is reported")


print()
if _failures:
    print("FAILURES: %d" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS -- the keeper can write a rule, and the park keeps it.")
