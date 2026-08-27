"""What a species needs looking after is a file you can read.

The first rule to stop being an if-chain in Python. Until now a species could
declare twenty-seven things about being born, named, sexed, grown up and bred,
and exactly one thing about being cared for: a LABEL for petting, the single
hard-coded action there was.

The shape is the keeper's, picked by looking at two mock-ups side by side. A
sentence per need would have been a quarter of the arrow-keying, and it turned
that down: reading English back means a sentence typed slightly differently
might silently not work. Duller and safer won.

    Grooming
    you say: brush
    runs out after: 12 hours


    Sitting
    you say: practise
    runs out after: never

Two blank lines between blocks, because NVDA runs single-spaced blocks
together -- its instruction, and the shipped files follow it. The READER takes
one or more, so a hand-edit with a single gap still works.

`never` is the whole of training: a track that only ever goes up. It says what
it means in a way `decay_seconds: 0` never could.

What's pinned, in two groups.

FORGIVING where a person is careless: one blank line or three, comments,
trailing colons on the name, odd spacing and capitals in the labels, and a
past tense worked out from the present so the common case never states it.

STRICT where being wrong would corrupt a park: a duration it cannot read drops
the need instead of storing junk that would decay at some surprising rate, and
an unrecognised label is skipped rather than guessed at. **A format whose
failure mode is silence is the thing this project keeps having to undo** -- so
every "it ignores X" check here is paired with proof the rest still parsed.

Run from project root:   python dev/species_needs_format_smoke.py
Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine as E

    def parse(text):
        return {n["key"]: n for n in E._parse_needs_text(text)}

    print("the shape the keeper chose")
    got = parse("Grooming\nyou say: brush\nruns out after: 12 hours\n\n\n"
                "Sitting\nyou say: practise\nruns out after: never\n")
    check(sorted(got) == ["grooming", "sitting"],
          "two blocks, two blank lines between -- both read", sorted(got))
    check(got.get("grooming", {}).get("decay_seconds") == 43200,
          "'12 hours' is twelve hours",
          got.get("grooming", {}).get("decay_seconds"))
    check(got.get("grooming", {}).get("label") == "Grooming"
          and got.get("grooming", {}).get("verb_present") == "brush",
          "the name and the action word both survive")

    print("\n'never' is training")
    check(got.get("sitting", {}).get("decay_seconds") == 0
          and got.get("sitting", {}).get("label") == "Sitting",
          "a need that never runs out is a track that only goes up",
          got.get("sitting", {}).get("decay_seconds"))

    print("\nthe past tense is worked out, and can be overridden")
    got = parse("Sweeping\nyou say: sweep\nruns out after: 1 hour\n\n\n"
                "Brushing\nyou say: brush\nruns out after: 1 hour\n\n\n"
                "Tidying\nyou say: tidy\nthey say: tidied\nruns out after: 1 hour\n")
    check(got["brushing"]["verb_past"] == "brushed",
          "the common case never has to say it", got["brushing"]["verb_past"])
    check(got["tidying"]["verb_past"] == "tidied",
          "and a stated one wins, for the ones -ed gets wrong",
          got["tidying"]["verb_past"])

    print("\nthe past tense against the REAL shipped action words")
    # The gate for this feature was "can petting be written in the new format".
    # These eleven are what the twenty-one shipped species actually put in
    # care_action_label today, so they are exactly what a needs.txt will carry.
    # The first draft's plain "+ed" got four wrong -- including 'Pet', which
    # nine species use, making it the commonest word in the game to mangle:
    # 'Peted', 'Feeded', 'chat withed', 'Leave giftsed'.
    real = {"chat with": "chatted with", "Visit": "Visited",
            "Leave gifts": "Left gifts", "Pet": "Petted", "Feed": "Fed",
            "Dust-bathe": "Dust-bathed", "Greet": "Greeted", "Mist": "Misted",
            "Watch": "Watched", "Cuddle": "Cuddled", "Tend": "Tended"}
    wrong = {v: E.past_tense(v) for v, want in real.items()
             if E.past_tense(v) != want}
    check(not wrong and len(real) == 11,
          "every action word the shipped species use says itself back "
          "correctly", str(wrong))
    check(E.past_tense("visit") == "visited",
          "and a longer verb is NOT doubled -- 'visited', not 'visitted'",
          E.past_tense("visit"))
    check(E.past_tense("greet") == "greeted",
          "nor one with two vowels together", E.past_tense("greet"))

    print("\nforgiving where a person is careless")
    messy = ("# what a cat needs\n"
             "Grooming:\n"
             "You Say:   brush  \n"
             "  runs out  after :  12 hours\n"
             "\n"
             "Napping\nyou say: settle\nruns out after: 2 hours\n")
    got = parse(messy)
    check(sorted(got) == ["grooming", "napping"],
          "comments, a trailing colon, odd spacing and capitals, and a SINGLE "
          "blank line -- all read", sorted(got))
    check(got["grooming"]["verb_present"] == "brush",
          "the value is trimmed, not stored with its spaces",
          repr(got["grooming"]["verb_present"]))

    print("\nstrict where being wrong would corrupt a park")
    got = parse("Grooming\nyou say: brush\nruns out after: soonish\n\n\n"
                "Napping\nyou say: settle\nruns out after: 2 hours\n")
    check("napping" in got and "grooming" not in got,
          "a duration it cannot read drops that need and keeps the rest -- "
          "never a junk rate", sorted(got))
    got = parse("Grooming\nyou say: brush\nfavourite colour: blue\n"
                "runs out after: 12 hours\n")
    check(got.get("grooming", {}).get("decay_seconds") == 43200
          and "favourite colour" not in str(got),
          "an unknown label is skipped and the need still parses",
          sorted(got))
    got = parse("Grooming\nyou say: brush\n")
    check(got == {},
          "a need with no timing at all is left out, not given a default",
          sorted(got))

    print("\nreading it off disk, and re-reading it when it changes")
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_needs_smoke_"))
    td = tmp / "text"
    shutil.copytree(ROOT / "assets" / "text", td)
    E.TEXT_DIR = td
    d = td / "species" / "cat"
    d.mkdir(parents=True, exist_ok=True)
    (d / "needs.txt").write_text(
        "Grooming\nyou say: brush\nruns out after: 12 hours\n", encoding="utf-8")
    first = E.declared_needs("cat")
    check(len(first) == 1 and first[0]["key"] == "grooming",
          "a species' needs.txt is found and read", first)
    check(E.declared_needs("nosuchbeast") == [],
          "a species with no needs.txt has no needs, and doesn't blow up")
    import os
    import time
    time.sleep(0.01)
    (d / "needs.txt").write_text(
        "Grooming\nyou say: brush\nruns out after: 12 hours\n\n\n"
        "Sitting\nyou say: practise\nruns out after: never\n", encoding="utf-8")
    os.utime(d / "needs.txt", (time.time() + 1, time.time() + 1))
    again = E.declared_needs("cat")
    check(len(again) == 2 and len(first) == 1,
          "editing the file is picked up next turn, no restart", len(again))

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All species-needs format checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
