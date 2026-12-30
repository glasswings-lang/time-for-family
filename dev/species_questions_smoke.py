"""Smoke test: making a critter asks about everything you can change.

There are 24 things a critter has that a player may set. The walkthrough asked
12 of them. The other twelve -- how its names are made, what it calls its two
sexes, how much care it uses, four life-stage lengths, twins, the two litter
bonuses, how often a disability comes up -- could only be reached afterwards,
by typing `edit <critter> <thing>`, which means only by somebody who already
knew to go looking. Nobody knew. A made critter silently kept the defaults.

This matters most for a KIN, which has no other way in at all. The first fix
proposed was a short walkthrough with an optional "finer details" half, and
The keeper rejected it in one line: a kin that hears "that's everything I need"
takes it literally and stops. So all 24 are asked straight through, and the
check below is the structural one --

    every field the `edit` flow can change must be a question the
    walkthrough asks.

That is a ratchet: add a new critter field and this fails until the
walkthrough asks about it. It is the only kind of check that would have caught
the original gap, because nothing was broken -- there was simply nothing there.

Also pinned, because they are what makes 24 questions bearable:

  * a wrong answer RE-ASKS with a hint, rather than storing junk;
  * `back` really does go back one -- it used to abandon the whole
    walkthrough, because 'back' is also a way to walk around the park and the
    bare-verb escape caught it three checks before its own handler. Following
    the game's own printed instruction ("Say 'back' to redo the last one")
    threw away the half-made critter;
  * a bare `look` still LEAVES, which is the behaviour the back fix must not
    break.

Run from the project root:   python dev/species_questions_smoke.py
Builds its own park in a temp dir. Exit 0 = clean.
"""

import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402
import tff_vocab  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


# The twelve questions the walkthrough always had, and the editable field each
# one fills. The other twelve declare their own mapping in the source, so this
# only has to know about the originals.
ORIGINAL = {
    "name": "name", "about": "description", "colors": "colors",
    "description": "descriptions", "names": "names",
    "room_type": "compatible_room_types", "care_action": "care_action_label",
    "growth_pace": "growth_pace", "litter": "litter_size",
    "babies_word": "babies_word", "reactions": "pet_responses",
    "disabilities": "disabilities",
}

# One full pass, in question order. Everything here should end up on disk.
ANSWERS = [
    ("name", "glimmerfox"),
    ("about", "a small bright fox that hums"),
    ("colors", "amber, dusk"), ("colors", "that's all"),
    ("description", "quick and curious; soft-footed"),
    ("description", "sleeps in hats, mostly"), ("description", "that's all"),
    ("names", "Ember, Vesper for girls; Rook, Tamsin for boys"), ("names", "that's all"),
    ("name_style", "blended names"),
    ("sex_words", "vixen, tod"),
    ("growth_pace", "slow"),
    ("stages", "cub"), ("stages", "3 hours"), ("stages", "out"),
    ("stages", "no"),
    ("stages", "90 minutes"), ("stages", "lamplighter"), ("stages", "6 days"),
    ("stages", "out"),
    ("stages", "yes"), ("stages", "no"), ("stages", "they leave for the wild"),
    ("room_type", "glade"), ("room_type", "that's all"),
    ("care_action", "greet"),
    # One draining need and one training one, so the run-through proves both
    # shapes reach disk -- 'never' is the whole of training and is the half a
    # scripted answer would otherwise never exercise.
    ("needs", "grooming"), ("needs", "I brush them"), ("needs", "12 hours"),
    ("needs", "all of them"),
    ("needs", "sitting"), ("needs", "practise"), ("needs", "they learn it"),
    ("needs", "just the cubs"),
    ("needs", "that's all"),
    ("meter_draw", "0.5"),
    ("litter", "1 to 3"),
    ("babies_word", "a shimmer"),
    ("gestation", "40 minutes"),
    ("breed_cooldown", "5 hours"),
    ("twins", "12"), ("birth_most", "up to five"),
    ("affection_bonus", "2"),
    ("condition_bonus", "1"),
    # One hello each time you press Enter, as a kin did it (29 Dec 2026): the
    # second was saved as something they're born with.
    ("reactions", "*hums a low bright note*; *leans into your palm*"),
    ("reactions", "*blinks, slowly*"), ("reactions", "that's all"),
    ("disabilities", "cloudy eyes"), ("disabilities", "a shorter leg"),
    ("disabilities", "that's all"),
    ("disability_chance", "8"),
    ("disability_family", "4"),
]

# What each of those should look like in the finished species file.
EXPECTED = {
    "name_generation": "markov",
    "sex_label_female": "vixen", "sex_label_male": "tod",
    "meter_draw": 0.5,
    "gestation_seconds": 40 * 60,
    "breed_cooldown_seconds": 5 * 3600,
    "twin_chance": 0.12, "most_at_birth": 5,
    "affection_litter_bonus": 2,
    "condition_litter_bonus": 1,
    "disability_chance": 0.08,
    "disability_family_mult": 4.0,
    "min_babies": 1, "max_babies": 3,
    "litter_label": "shimmer",
    "compatible_room_types": ["glade"],
}


def fresh_park():
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_species_q_")) / "park.json")
    t.command(save, "look")
    return save


def main():
    print("\n-- 1. nothing you can change goes unasked --")
    # getattr, not a plain attribute: on code where the later twelve don't
    # exist yet this must FAIL a check, not die on an import error partway
    # through and leave the rest of the file unrun.
    later = getattr(t, "_SPECIES_FINE_DETAIL_FIELDS", {})
    asked = set(ORIGINAL.values()) | set(later.values())
    editable = set(tff_vocab.CRITTER_FIELD_WORDS)
    unasked = sorted(editable - asked)
    check(not unasked,
          f"all {len(editable)} editable fields are asked about"
          + ("" if not unasked else f" -- never asked: {', '.join(unasked)}"))
    # ...and the question list really does cover both halves, in case the
    # mapping above drifts from the questions themselves.
    keys = [k for k, _ in t._SPECIES_QUESTIONS]
    check(set(ORIGINAL) | set(later) == set(keys),
          f"the {len(keys)} questions are exactly the fields this test knows")

    print("\n-- 2. a whole run-through lands on disk --")
    save = fresh_park()
    t.command(save, "make a new critter")
    for _, answer in ANSWERS:
        t.command(save, answer)
    spec_path = E.SPECIES_DIR / "glimmerfox.json"
    check(spec_path.exists(), "the critter was written")
    if spec_path.exists():
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        wrong = {k: (spec.get(k), v) for k, v in EXPECTED.items()
                 if spec.get(k) != v}
        check([(s["name"], s["seconds"], s["babies"], s.get("mother"))
               for s in spec["stages"]]
              == [("cub", 3 * 3600, False, 90 * 60),
                  ("lamplighter", 6 * 86400, True, False)]
              and spec["stages"][-1]["then"] == "wild",
              "the stages of their life did: %r" % spec["stages"])
        check(not wrong,
              f"all {len(EXPECTED)} answers landed"
              + ("" if not wrong else f" -- wrong: {wrong}"))

    def lines(name):
        path = E.TEXT_DIR / "species" / "glimmerfox" / name
        return [l for l in path.read_text(encoding="utf-8").splitlines()
                if l.strip() and not l.startswith("#")]
    check(lines("pet_responses.txt") == [
        "*hums a low bright note*", "*leans into your palm*", "*blinks, slowly*"],
        "every hello is a hello: %r" % lines("pet_responses.txt"))
    check(lines("disabilities.txt") == ["cloudy eyes", "a shorter leg"],
          "and none is something to be born with: %r" % lines("disabilities.txt"))
    check(lines("descriptions.txt") == [
        "quick and curious", "soft-footed", "sleeps in hats, mostly"],
        "each thing about them is its own: %r" % lines("descriptions.txt"))

    # Needs don't live in the JSON -- they go to the species' own needs.txt,
    # in the block format the keeper chose. So the check goes to the file, and
    # goes through the PARSER rather than reading the text: what matters is
    # that the game can read back what the walkthrough just wrote.
    needs_path = E.TEXT_DIR / "species" / "glimmerfox" / "needs.txt"
    check(needs_path.exists(), "needs.txt was written too")
    if needs_path.exists():
        got = {n["key"]: n for n in E._parse_needs_text(
            needs_path.read_text(encoding="utf-8"))}
        check(sorted(got) == ["grooming", "sitting"],
              f"both needs round-trip back out (got {sorted(got)})")
        check(got.get("grooming", {}).get("decay_seconds") == 43200
              and got.get("sitting", {}).get("decay_seconds") == 0,
              "the draining one kept its 12 hours and the taught one is "
              "'never' -- the half a one-shape answer would never exercise")
        check(not got["grooming"].get("stage")
              and got["sitting"].get("stage") == "cub",
              "one is for all of them, and one only for the cubs")
        check(got.get("grooming", {}).get("verb_past") == "brushed",
              "and the park can say the action word back, worked out for you")
        blanks = needs_path.read_text(encoding="utf-8")
        check("12 hours\n\n\nSitting" in blanks,
              "TWO blank lines between needs -- single spacing is what NVDA "
              "runs together, which is why it asked for two")

    print("\n-- 3. a wrong answer is re-asked, not swallowed --")
    save = fresh_park()
    t.command(save, "make a new critter")
    # A different name: species live in the shared content dir, not the save,
    # so re-using 'glimmerfox' here would collide with the one just made.
    # Walk to just before the first question that wants a NUMBER, which is
    # what this section is testing. Indexed by field name rather than a bare
    # count: inserting a question used to silently shift this and leave the
    # test feeding a number answer to whatever happened to land there.
    _upto = [f for f, _ in ANSWERS].index("meter_draw")
    for field, answer in ANSWERS[:_upto]:
        t.command(save, "mothcat" if field == "name" else answer)
    bad = t.command(save, "loads and loads")       # meter_draw wants a number
    check("number" in bad.lower(), "an unreadable number is explained")
    good = t.command(save, "2")
    check("how many babies" in good.lower(),
          "...and a good answer then moves on to the next question")

    print("\n-- 4. 'back' goes back one, and doesn't drop the critter --")
    reply = t.command(save, "back")
    check("one step back" in reply.lower(),
          "'back' steps back rather than abandoning the questions")
    check("care" in reply.lower() and "saved or changed" not in reply.lower(),
          "...and re-asks the question before it")
    recap = t.command(save, "review")
    check("mothcat" in recap, "the half-made critter is still there")
    check("Females are: vixen" in recap,
          "and the recap shows the later answers too")

    print("\n-- 5. ...but a bare 'look' still leaves --")
    left = t.command(save, "look")
    check("put the mothcat aside" in left,
          "'look' still walks out of the walkthrough")

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        for f in _failures:
            print("   - " + f)
        return 1
    print("ALL PASS -- the walkthrough asks about everything a critter has.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
