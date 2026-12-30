"""Every question that can have several answers asks if there's another one.

The keeper asked for this of ALL of them when a moth's disabilities got cut up.
Only that one question was changed. On 29 Dec 2026 a kin answered the hello
question one line at a time, and three hellos were saved as things lumes are
born with. So this walks both walkthroughs the way a person types: one thing,
Enter, one thing, Enter. If a new question can take several, it goes in here.

Run from project root:   python dev/ask_for_another_smoke.py    Exit 0 = clean.
"""

import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

import tff_engine as E                                 # noqa: E402
import tff_play as P                                   # noqa: E402
import tff_play_authoring as A                         # noqa: E402

SAVE = str(pathlib.Path(tempfile.mkdtemp()) / "park.json")
_failures = []


def check(cond, label, got=""):
    print(("  ok   " if cond else "  FAIL ") + label
          + ("" if cond else "\n       got: %r" % (got,)))
    if not cond:
        _failures.append(label)


def say(line):
    return P.command(SAVE, line, who="Quill")


def lines(name):
    path = E.TEXT_DIR / "species" / "wisp" / name
    return [l for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")]


# What's typed at each question that takes several. The rest are 'you pick'.
SEVERAL = {
    "colors": ["dawn grey", "yes", "amber, dusk"],
    "description": ["quick, and never early", "sleeps in hats"],
    "names": ["Luna, Willow for girls", "Hoot for boys", "Pip"],
    "room_type": ["indoors", "nowhere at all", "the water"],
    "reactions": ["*warms, slowly*", "*hums one note*"],
    "disabilities": ["cloudy eyes", "a wing that rests open, always"],
}
ROOM_SEVERAL = {"species": ["wisp", "a dragon", "cat, fish"],
                "meters": ["wick oil", "sill warmth"],
                "build_recipe": ["twine 2", "candle stub 3", "moss 5"]}
REFUSED = {"nowhere at all": "anywhere called that", "a dragon": "don't know any",
           "candle stub 3": "don't know of"}


def walk(questions, several, session, start):
    said = say(start)
    for key, _ in questions:
        if key == "birth_most":         # not asked of one that never has twins
            continue
        now = session(SAVE, "Quill")
        check(now and questions[now["step"]][0] == key, "it's at '%s'" % key, said)
        if key in several:
            for line in several[key]:
                said = say(line)
                check(REFUSED.get(line, "another one") in said,
                      "%s: %r, and is there another?" % (key, line), said)
            said = say("that's all")
        else:
            said = say({"name": NAME, "about": "a small one"}.get(key, "you pick"))
    return said


NAME = "wisp / wisps"
said = walk(P._SPECIES_QUESTIONS, SEVERAL, A._get_species_session,
            "make a new critter")
check("Done" in said, "the animal is made", said)
check(lines("colors.txt") == ["dawn grey", "amber", "dusk"], "its colours",
      lines("colors.txt"))
check(lines("descriptions.txt") == SEVERAL["description"], "what they're like",
      lines("descriptions.txt"))
check(lines("names_female.txt") == ["Luna", "Willow", "Pip"], "girls' names",
      lines("names_female.txt"))
check(lines("names_male.txt") == ["Hoot", "Pip"], "boys' names",
      lines("names_male.txt"))
check(lines("pet_responses.txt") == SEVERAL["reactions"], "its hellos",
      lines("pet_responses.txt"))
check(lines("disabilities.txt") == SEVERAL["disabilities"],
      "what they're born with, and nothing else", lines("disabilities.txt"))
spec = E.SPECIES_DATA["wisp"]["spec"]
check(sorted(spec["compatible_room_types"]) == ["aquatic", "indoor"],
      "both places they live", spec["compatible_room_types"])

NAME = "wispery"
say("no")
said = walk(P._ROOM_QUESTIONS, ROOM_SEVERAL, A._get_room_session,
            "make a new kind of room")
check("Done" in said, "the room is made", said)
room = E.ROOM_TYPES.get("wispery") or {}
check([m["label"] for m in room.get("meters", [])] == ["Wick oil", "Sill warmth"],
      "what's looked after in it", room)
check(room.get("build_recipe") == {"twine": 2, "moss": 5}, "what it's built from",
      room.get("build_recipe"))
check(sorted(E.room_type_compatible_species("wispery")) == ["cat", "fish", "wisp"],
      "who lives there", E.room_type_compatible_species("wispery"))

# 'back' partway through a list is that list again; then the question before.
for line in ("make a new critter", "zephyr", "you pick", "red", "blue"):
    say(line)
said = say("back")
check("colours" in said, "'back' partway through asks that one again", said)
say("green")
said = say("review")
check("Colours: green\n" in said, "and what was said is gone", said)
say("cancel")

print()
print("%d FAILED" % len(_failures) if _failures else "ALL PASS")
sys.exit(1 if _failures else 0)
