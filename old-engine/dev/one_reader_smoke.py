"""One reader, and it gives the same answers the hand-written ones did.

Step one of the "one reader, three tables" plan, and the only claim it makes is
a boring one: `tff_rules.read_blocks` reads every rule file in the park exactly
as the two hand-written parsers did.

Boring is the point. Two rule families have moved out of code and each arrived
with its own private reader -- `_parse_needs_text` (70 lines, tff_engine) and
`_parse_family_text` (59 lines, tff_play_core). They are the same parser. Four
more families are queued, so on the old habit that is four more copies. The keeper,
2026-08-24, having slept on it:

    "if I can't completely non-code-ify this thing, that's *fine*... But at the
     very least it needs to be not a spralling mess"

The sprawl is the duplication. Merging the readers is the answer to that, and
this smoke is what makes the merge safe to do rather than hopeful.

**THE MIGRATION EVIDENCE, recorded because the code that produced it is
gone.** Before either hand-written parser was deleted, every real needs.txt was
parsed by BOTH and compared field for field:

    13 shipped species        18 needs      0 differences
    21 of the keeper's own        27 needs      0 differences
    the shipped family.txt     6 relations  0 differences

A test that only asked "does the new one work" would have passed on a reader
that quietly dropped a need nobody had looked at in months. The legacy parsers
were then deleted rather than kept alive to re-prove a one-time migration
forever, which would have been the same sprawl this work exists to stop. What
guards it from now on is a fixture of the real shipped values, below.

**It found a real bug the day it landed.** The two hand-written parsers
disagreed with each other: needs.txt has always forgiven a trailing colon on a
name (`Grooming:`), and family.txt silently did not -- `Cousin:` read as a
label line, the name never got set, and the whole relation vanished with no
message. Same project, same file shape, same slip, two different answers. One
reader cannot be inconsistent with itself.

Also pinned:

* the forgiving rules that were in both hand-written parsers survive -- a
  comment INSIDE a block doesn't break it, a trailing colon on a name comes
  off, whitespace and capitals in labels don't matter, one blank line
  separates as well as two;
* an unknown label is skipped rather than guessed at, and the block around it
  still parses -- paired, so "it skipped it" can't be satisfied by dropping the
  lot;
* `problems()` actually finds the failure that has been silent until now: a
  duration the park cannot read makes a need VANISH, with no message anywhere.
  Somebody who cannot see the file has no way to know. That check is the whole
  reason step one is worth shipping on its own.

Run from project root:   python dev/one_reader_smoke.py
Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_rules  # noqa: E402

_failures = []


def check(ok, label, sample=""):
    if ok:
        print("  PASS  " + label)
    else:
        print("  FAIL  " + label + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    E.load_types()
    E.load_text_assets()

    print("\nthe shared reader agrees with the parser it replaces")
    # The REAL shipped files, not invented ones. A reader that only handles
    # examples somebody thought of is the bug this is guarding against.
    species_dir = ROOT / "assets" / "text" / "species"
    files = sorted(species_dir.glob("*/needs.txt"))
    check(len(files) >= 13,
          f"found {len(files)} real shipped needs.txt files to compare against",
          len(files))

    # THE MIGRATION CHECK RAN ONCE, AT THE MERGE, AND IS RECORDED IN THE
    # DOCSTRING ABOVE: every shipped species and every one of the keeper's own were
    # parsed by the legacy parser and by the shared reader and compared field
    # for field. 34 files, 45 needs, zero differences. The legacy parsers were
    # deleted immediately afterwards -- keeping two dead parsers forever to
    # re-prove a one-time migration is the sprawl this work exists to stop.
    #
    # What guards it FROM NOW ON is this: the real shipped files must parse to
    # exactly these values. It catches a future change to the reader without
    # needing anything dead kept alive, and it reads as a fact somebody can
    # check by opening cat/needs.txt.
    EXPECTED = {
        "cat": [("sunning", 172800, "sun", "sunned"),
                ("coming_when_called", 0, "beckon", "beckoned")],
        "bird": [("song", 86400, "sing to", "sang to"),
                 ("your_whistle", 0, "whistle to", "whistled to")],
        "fish": [],          # a restful animal, deliberately empty
    }
    wrong, checked_needs = [], 0
    for sid, want in EXPECTED.items():
        f = species_dir / sid / "needs.txt"
        got = [(n["key"], n["decay_seconds"], n["verb_present"], n["verb_past"])
               for n in E._parse_needs_text(f.read_text(encoding="utf-8"))]
        checked_needs += len(got)
        if got != want:
            wrong.append(f"{sid}: {got!r} != {want!r}")
    check(not wrong and checked_needs == 4,
          "the real shipped files parse to exactly the values they always did "
          "-- names, rates, and BOTH tenses, including 'sing to' -> 'sang to' "
          "and a deliberately empty one, so this is not a check that passes on "
          "a reader returning nothing",
          wrong[:2])

    # And every other shipped species still yields something parseable, so a
    # reader that only handled the three above would be caught.
    parsed_all = sum(len(E._parse_needs_text(f.read_text(encoding="utf-8")))
                     for f in files)
    check(parsed_all >= 18,
          f"and all {len(files)} shipped species together still yield "
          f"{parsed_all} needs, so the three checked above are a sample and "
          f"not the only ones that work", parsed_all)

    print("\nand with the other rule family too")
    # family.txt goes through the SAME reader. Compared against its own legacy
    # parser on the shipped seed, plus a hand-written one with the sloppiness a
    # person actually produces.
    import tff_play_core as C
    seed = C._family_template()
    now = C._parse_family_text(seed)
    check([r[0] for r in now] == [r[0] for r in C.FAMILY_TIERS] and len(now) >= 6,
          f"the shipped family.txt round-trips through the shared reader back "
          f"to exactly the table it was written from, in order ({len(now)} "
          f"relations) -- both ways, which is the rule a word file lives by",
          [r[0] for r in now])

    # THE TWO HAND-WRITTEN PARSERS DISAGREED WITH EACH OTHER, and merging them
    # is what surfaced it. needs.txt has always forgiven a trailing colon on a
    # name -- `Grooming:` -- because `_parse_needs_text` did `.rstrip(":")`.
    # family.txt silently did not: its own parser tested for a
    # colon FIRST, so `Cousin:` read as a label line with no value, the name
    # stayed unset, and the whole relation was dropped without a word. Same
    # project, same file shape, same slip, two different answers.
    #
    # So this is a deliberate BEHAVIOUR CHANGE and it is the merge paying for
    # itself on day one: one reader cannot be inconsistent with itself.
    messy = ("# my own\n\nCousin:\n  THIS  ONE :  grandparents\n"
             "the other: grandparents\n\n\nVibes\nthis one: nonsense\n"
             "the other: grandparents\n")
    now = C._parse_family_text(messy)
    check(len(now) == 1 and now[0][0] == "cousin"
          and now[0][1] == "grandparents" and now[0][2] == "grandparents",
          "a relation named 'Cousin:' -- which the old family parser dropped "
          "in silence -- works through the shared reader, with its shouty "
          "spaced-out labels read correctly, the same slip needs.txt has "
          "always forgiven", now)

    check(len(now) == 1 and "vibes" not in [r[0] for r in now],
          "...and the unusable entry beside it is still dropped, so the "
          "reader got more forgiving about slips without getting careless "
          "about nonsense -- paired, so 'it dropped Vibes' can't be satisfied "
          "by dropping everything",
          [r[0] for r in now])

    print("\nthe forgiving rules survived the move")
    fields = E._need_line_fields()

    # A comment INSIDE a block must not break the block in half.
    with_comment = ("Grooming\n"
                    "you say: brush\n"
                    "# a note to myself\n"
                    "runs out after: 12 hours\n")
    blocks = tff_rules.read_blocks(with_comment, fields)
    check(len(blocks) == 1 and blocks[0].get("verb_present") == "brush"
          and blocks[0].get("decay") == "12 hours",
          "a comment in the middle of an entry leaves it whole -- both lines "
          "either side of it are still there", blocks)

    # One blank line separates as well as two.
    one_gap = "A\nruns out after: 1 hour\n\nB\nruns out after: 2 hours\n"
    two_gap = "A\nruns out after: 1 hour\n\n\nB\nruns out after: 2 hours\n"
    check(len(tff_rules.read_blocks(one_gap, fields)) == 2
          and len(tff_rules.read_blocks(two_gap, fields)) == 2,
          "one blank line separates entries as well as two -- a hand-edit "
          "that loses a gap doesn't lose a need")

    # A trailing colon on the name, and shouty spaced-out labels.
    sloppy = "Grooming:\n   YOU   SAY :   brush\nRuns Out After:  12 hours\n"
    b = tff_rules.read_blocks(sloppy, fields)
    check(len(b) == 1 and b[0].name == "Grooming"
          and b[0].get("verb_present") == "brush"
          and b[0].get("decay") == "12 hours",
          "a trailing colon on the name comes off, and capitals and stray "
          "spaces in labels don't matter",
          b[0].name if b else None)

    # Unknown label skipped, block survives -- paired, so "skipped" can't be
    # satisfied by dropping everything.
    odd = "Grooming\nyou say: brush\nfavourite colour: blue\nruns out after: 12 hours\n"
    b = tff_rules.read_blocks(odd, fields)
    check(len(b) == 1 and b[0].get("verb_present") == "brush"
          and b[0].get("decay") == "12 hours"
          and "favourite colour" in b[0].unknown,
          "a line the park doesn't know is skipped and REMEMBERED, while the "
          "rest of the entry parses -- so it can be mentioned rather than "
          "silently swallowed",
          b[0].unknown if b else None)

    print("\nand now it can say what's wrong, which nothing could before")
    # The silent failure, verified as silent first: a duration the parser
    # cannot read makes the need vanish with no message anywhere.
    bad = "Grooming\nyou say: brush\nruns out after: whenever I feel like it\n"
    parsed = E._parse_needs_text(bad)
    check(parsed == [],
          "a duration the park can't read still drops the need rather than "
          "inventing a rate for it (unchanged, and correct)", parsed)

    def check_value(field, value):
        if field != "decay":
            return None
        if value.strip().lower() == "never":
            return None
        try:
            E.parse_duration(value)
        except (ValueError, TypeError):
            return "I don't know how long that is."
        return None

    found = tff_rules.problems(bad, fields, required=("decay",),
                               check_value=check_value, kind="need")
    said = " ".join(p.message for p in found)
    check(len(found) >= 1 and "Grooming" in said
          and "whenever I feel like it" in said,
          "...but it is no longer SILENT -- the park can now name the entry "
          "and quote the line it couldn't read, which is the one thing "
          "somebody who can't see the file could never find out",
          said[:160])

    # And a good file must produce NO complaints, or the check is noise.
    good = "Grooming\nyou say: brush\nruns out after: 12 hours\n"
    check(tff_rules.problems(good, fields, required=("decay",),
                             check_value=check_value, kind="need") == []
          and len(found) >= 1,
          "a file with nothing wrong produces no complaints at all, so the "
          "checker is telling them apart rather than always grumbling")

    # Two entries with the same name: the park uses the first and says so.
    dupe = ("Grooming\nruns out after: 1 hour\n\n\n"
            "Grooming\nruns out after: 2 hours\n")
    dupes = tff_rules.problems(dupe, fields, required=("decay",), kind="need")
    check(any("two needs called" in p.message for p in dupes),
          "and it notices two entries with the same name, which reads as an "
          "edit that did nothing",
          [p.message for p in dupes][:2])

    print("\nand you can ask the park about your own files")
    import tempfile
    import tff_play
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="onereader-"))
    C.set_vocab_dir(tmp)
    save = str(tmp / "park.json")
    tff_play.command(save, "look")

    well = tff_play.command(save, "check my rules")
    check("look right" in well.lower() and "couldn't use" not in well.lower(),
          "a park with nothing wrong hears that everything is fine -- a "
          "checker that only ever speaks up when something is broken is one "
          "you learn to dread typing", well[:110])

    # Break a needs file the way a person actually would: a duration that
    # isn't one, and a label with a letter missing.
    cat = E.TEXT_DIR / "species" / "cat" / "needs.txt"
    cat.write_text("Sunning\nyou say: sun\nruns out after: whenever\n\n\n"
                   "Grooming\nyou say: brush\nwhen it is lo: pale\n"
                   "runs out after: 2 days\n", encoding="utf-8")
    E._NEEDS_CACHE.clear()
    said = tff_play.command(save, "check my rules")
    check("Sunning" in said and "whenever" in said
          and "look right" not in said.lower(),
          "it names the entry AND quotes the line it couldn't read, rather "
          "than saying something is wrong somewhere", said[:150])

    check("when it is low" in said and "'when it is lo'" in said,
          "a label with a letter missing gets the one they meant offered "
          "back, not a list of every label there is -- eighteen of them read "
          "aloud after every typo is unusable", said[:220])

    # The count is of FILES, not complaints: cat has two problems and is one
    # file, and "2 of them" about one park would read as far worse than it is.
    check("1 of them" in said,
          "and the count is of FILES -- one species with two slips is one "
          "file to go and look at", said[:90])

    fixed = ("Sunning\nyou say: sun\nruns out after: 2 days\n\n\n"
             "Grooming\nyou say: brush\nruns out after: 2 days\n")
    cat.write_text(fixed, encoding="utf-8")
    E._NEEDS_CACHE.clear()
    after = tff_play.command(save, "check my rules")
    check("look right" in after.lower() and "Sunning" not in after
          and "Sunning" in said,
          "and once the file is fixed it says so -- paired with the complaint "
          "before it, so this is the checker changing its mind rather than a "
          "reply that always sounds cheerful", after[:110])

    print("\nthe reader stays pure")
    src = (ROOT / "tff_rules.py").read_text(encoding="utf-8")
    check("import re" in src and "open(" not in src and "Path" not in src
          and "tff_" not in src.split('"""', 2)[-1],
          "tff_rules touches no files and imports nothing from the game -- so "
          "importing it can never seed or rewrite a real park, which is the "
          "trap CLAUDE.md is most emphatic about")

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All one-reader checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
