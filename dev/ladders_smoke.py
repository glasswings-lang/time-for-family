"""Where a word starts is a number in a file -- and moving it moves nothing else.

Step two of the "one reader, three tables" plan. Four ladders that were four
hand-written if-chains now read `park_words/how_much.txt`:

    room meters        full / fine / low / empty
    bonds              beloved / connected / warming / met / stranger
    needs that run out full / low / empty
    needs you teach    learned / coming along / untaught
    affection          beloved / happy / content / lonely

The keeper asked for this the plain way: *"Anything to safely reduce this goddamn
sprawl."* SAFELY is the operative word, and it is why the first check below is
a sweep rather than a handful of samples.

**THE SHAPES WERE NOT AS SIMPLE AS THEY LOOKED, and they called it before a
line was written:** *"I have a weird feeling the shapes may or may not be as
simple as they looked at first glance."* Reading all eight so-called ladders
found three different shapes and two things that are not ladders at all:

* meters, bonds and affection compare with `>=`; both need ladders are mostly
  `>`. A single rule for all of them moves every need's boundary at exactly
  0.66, in silence, for animals somebody is already looking after;
* **and one ladder disagrees with itself.** `needs you teach` was written
  `at < 0.66 else learned`, so 0.66 IS learned (`>=`), while `coming along`
  starts strictly above 0.01. Strictness had to become PER RUNG. That was
  found by comparing every ladder against its old code at 500 points --
  3,090 comparisons, one mismatch, at exactly 0.66. A few sample values would
  have sailed past it;
* mood returns a WORD and its bottom rung is conditional (someone sitting with
  their family is not lonely because you went to sleep), so only its FLOORS
  moved and the condition stayed in code;
* life stages are not a value ladder at all -- two different clocks
  (wall-clock `mature_at`, aged `cat_age_seconds`), per-species thresholds,
  0 meaning "never", and missing meaning "mature". They are a separate job and
  are deliberately not in this step.

**And the number 0.9 was written out three times** -- `SETTLED_AFFECTION`,
`is_beloved`'s default, and the top of `_mood_word_for` -- with nothing
checking they agreed. One rung now, named once.

Run from project root:   python dev/ladders_smoke.py
Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play  # noqa: E402
import tff_play_core as C  # noqa: E402
import tff_engine as E  # noqa: E402

_failures = []


def check(ok, label, sample=""):
    if ok:
        print("  PASS  " + label)
    else:
        print("  FAIL  " + label + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


# The four if-chains exactly as they were, so the sweep compares against the
# real old behaviour rather than against somebody's memory of it.
def old_meter(v):
    if v >= 0.95:
        return "call a full one"
    if v >= 0.5:
        return "call a fine one"
    if v >= 0.2:
        return "call a low one"
    return "call an empty one"


def old_bond(v):
    for floor, key in ((0.90, "beloved"), (0.55, "connected"),
                       (0.20, "warming"), (0.02, "met")):
        if v >= floor:
            return key
    return "stranger"


def old_need(drains, at):
    if drains:
        if at > 0.66:
            return "call a full one"
        return "call a low one" if at > 0.25 else "call an empty one"
    if at <= 0.01:
        return "call an untaught one"
    return "call one coming along" if at < 0.66 else "call a learned one"


def old_mood(a):
    if a >= 0.9:
        return "beloved"
    if a >= 0.6:
        return "happy"
    if a >= 0.3:
        return "content"
    return "lonely"


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ladders-"))
    C.set_vocab_dir(tmp)
    save = str(tmp / "park.json")
    tff_play.command(save, "look")
    # On code where the ladders do not exist yet, SAY the whole shape of
    # what's missing rather than dying on the first attribute. A smoke you
    # are watching fail on purpose is worth more when it reports than when
    # it stops.
    if not hasattr(E, "_ladders_path") or not hasattr(E, "ladder_rung"):
        for lbl in ("the five ladders answer as the if-chains did",
                    "strictness is per rung",
                    "the three copies of 0.9 are one rung",
                    "moving a line in how_much.txt moves the word",
                    "a number it can't read leaves that rung alone"):
            check(False, lbl + " -- there is no ladder table; these are still "
                               "if-chains in five places")
        print()
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    fam = E._ladders_path()

    print("\nthe shipped file says exactly what the code used to")
    # Every boundary, either side of every boundary, and 500 points besides.
    pts = sorted(set(
        [0, 0.01, 0.0099, 0.011, 0.02, 0.019, 0.2, 0.199, 0.25, 0.249, 0.251,
         0.3, 0.299, 0.5, 0.499, 0.55, 0.549, 0.6, 0.599, 0.66, 0.659, 0.661,
         0.9, 0.899, 0.95, 0.949, 1.0] + [i / 500 for i in range(501)]))
    bad = []
    for v in pts:
        if old_meter(v) != E.ladder_rung("room meters", v):
            bad.append(("meters", v))
        if old_bond(v) != E.ladder_rung("bonds", v):
            bad.append(("bonds", v))
        if old_need(True, v) != E.ladder_rung("needs that run out", v):
            bad.append(("needs that run out", v))
        if old_need(False, v) != E.ladder_rung("needs you teach", v):
            bad.append(("needs you teach", v))
        if old_mood(v) != E.ladder_rung("affection", v):
            bad.append(("affection", v))
    check(not bad and len(pts) > 400,
          f"all five ladders answer identically to the if-chains they replaced, "
          f"at {len(pts)} values including every boundary and either side of it "
          f"({len(pts) * 5} comparisons) -- so no park's words moved",
          bad[:4])

    print("\nstrictness is per RUNG, which is the bit that nearly went wrong")
    # The mixed ladder: 0.66 IS learned (>=), and 0.66 is NOT full (>).
    check(E.ladder_rung("needs you teach", 0.66) == "call a learned one"
          and E.ladder_rung("needs that run out", 0.66) != "call a full one",
          "exactly 0.66 is LEARNED on the ladder you teach and NOT full on the "
          "one that runs out -- the same number, two answers, because one rung "
          "uses 'or equal' and the other doesn't",
          (E.ladder_rung("needs you teach", 0.66),
           E.ladder_rung("needs that run out", 0.66)))
    check(E.ladder_rung("needs you teach", 0.01) == "call an untaught one"
          and E.ladder_rung("needs you teach", 0.011) == "call one coming along",
          "...and the SAME ladder is strict at its bottom rung: 0.01 is still "
          "untaught, a hair above it is coming along. One flag for the whole "
          "ladder cannot say that")

    print("\nthe three copies of 0.9 are one rung now")
    beloved = E.ladder_floor("affection", "beloved")
    check(E.SETTLED_AFFECTION == beloved
          and E.is_beloved({"affection": beloved})
          and not E.is_beloved({"affection": beloved - 0.001}),
          "settled, beloved and the top of the mood ladder all read one named "
          "rung -- and the boundary still behaves, so this is one number "
          "rather than three that happen to match today", beloved)

    print("\nand moving a line moves the word, next turn, no restart")
    check(E.ladder_rung("room meters", 0.35) == "call a low one",
          "a meter at 35 reads as low to start with (control)")
    fam.write_text(fam.read_text(encoding="utf-8").replace("low: 20", "low: 40"),
                   encoding="utf-8")
    check(E.ladder_rung("room meters", 0.35) == "call an empty one"
          and E.ladder_rung("room meters", 0.45) == "call a low one"
          and E.ladder_rung("room meters", 0.96) == "call a full one",
          "changing one line from 20 to 40 makes the park worry sooner -- 35 "
          "is empty now and 45 is low -- while 'full' at 95 is untouched, so "
          "one number moved and not the whole ladder",
          E.ladder_rung("room meters", 0.35))

    # Every other ladder must be unmoved by that edit.
    check(E.ladder_rung("bonds", 0.25) == old_bond(0.25)
          and E.ladder_rung("affection", 0.35) == old_mood(0.35),
          "...and the other ladders did not move with it")

    print("\na number it can't read leaves that rung where it was")
    fam.write_text(fam.read_text(encoding="utf-8")
                   .replace("beloved: 90", "beloved: quite a lot"),
                   encoding="utf-8")
    check(E.ladder_floor("affection", "beloved") == 0.9
          and E.ladder_floor("affection", "happy") == 0.6
          and E.ladder_rung("room meters", 0.35) == "call an empty one",
          "nonsense in one rung leaves that rung at its shipped amount rather "
          "than somewhere surprising, the rung below it is untouched, and the "
          "GOOD edit made earlier still holds -- so a bad line costs you that "
          "line and nothing else",
          E.ladder_floor("affection", "beloved"))

    print("\nthe mood condition stayed in code, on purpose")
    lonely = {"affection": 0.1}
    check(C._mood_word_for(0.1, company=False)
          != C._mood_word_for(0.1, company=True),
          "somebody sitting with their family is not lonely just because you "
          "went to sleep -- that rule is not a threshold and did not move into "
          "the file",
          (C._mood_word_for(0.1, False), C._mood_word_for(0.1, True)))
    check(C._mood_word_for(0.95, company=False)
          == C._mood_word_for(0.95, company=True),
          "...and company only ever touches the bottom rung, so it isn't "
          "quietly rewriting the rest of the ladder")

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All ladder checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
