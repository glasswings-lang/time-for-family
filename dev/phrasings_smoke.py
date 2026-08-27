"""What you can SAY is a line in a file you can open.

The keeper, 2026-08-18:

    "There are infinite ways of saying things. There are a finite number of
     things the game can do. [...] just telling the game consult this file to
     see if this phrasing works is a hell of a better alternative."

park_words/phrasings.txt is that file. Each line is a shape you may type and
the command it means:

    put <creature> in <room> = move <creature> to <room>
    turn off <switch> = mute <switch>

The point of the angle brackets is the point of the whole design: the things
the game tracks are FINITE -- creature, group, room, kind of room, kind of
animal, place, meter, thing, number, switch -- and that list doesn't grow when
you name a cat or invent a room. So a slot is CHECKED against the game's own
resolver before its rule may fire.

That check is the difference between a feature and a foot-gun. Without it a
broad rule like `<switch> off` swallows `look at the cats off`, and the damage
looks exactly like the parser being mad again -- which is the failure this
whole file exists to stop happening.

WHAT THIS PINS
  1. a shipped line fires;
  2. a line YOU add fires, with no code changed and no restart;
  3. a line you turn off stops firing, and the old behaviour comes back
     unharmed -- proving the rewrite sits in FRONT of the parser rather than
     replacing any of it;
  4. a rule whose slot doesn't check out does NOT fire, and the sentence gets
     the answer it always got;
  5. a rule that names a slot the game doesn't track never fires (it can't
     half-fire and put a literal '<wibble>' into a command);
  6. a rule using a slot on the right that isn't on the left is dropped whole;
  7. every SHIPPED rule names only real kinds -- structural, so a rule added
     tomorrow with a typo'd slot fails this instead of silently never working.

Runs against a throwaway user_data. From the project root:
    python dev/phrasings_smoke.py
Exit 0 = clean.
"""

import pathlib
import re
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))

import _sandbox

UD = _sandbox.install()

import tff_phrases
import tff_play

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


save = _sandbox.save_path("phrasings.json")
say = lambda t: tff_play.command(save, t)
PHRASES = UD / "text" / "park_words" / "phrasings.txt"


def add(*lines):
    PHRASES.write_text(PHRASES.read_text(encoding="utf-8")
                       + "\n" + "\n".join(lines) + "\n", encoding="utf-8")


print("\nWhat you can say, as lines in a file\n")

for c in ("dig 300", "dig 300", "dig 300", "build indoor", "adopt cat",
          "build outdoor"):
    say(c)
cat = re.search(r"- (\w+) - a", say("list indoor 1")).group(1)

check(PHRASES.exists(), "the file seeds itself on first use")

# --- 1. A shipped line fires. ---------------------------------------------
listed = say("who lives in indoor 1")
check(cat in listed, "a shipped line ('who lives in <room>') fires", listed[:100])

# --- 1b. A shipped line that captures NOTHING fires. ----------------------
# The area lines are the first shipped rules with no slot at all: a whole
# phrase rewritten to one word. They exist because areas were reachable ONLY
# by typing a compass direction -- in a park whose own directions.txt says it
# has no compass -- while the phrase anybody would type answered "I don't know
# the word 'where'", one line after a bare `where` had worked fine.
say("indoor 1 is in the woodland")
say("outdoor 2 is in the woodland")
say("go to indoor 1")
nearby = say("where can i go")
check("woodland" in nearby,
      "a slot-free shipped line ('where can i go') fires", nearby[:100])
check("woodland" in nearby and "don't know the word" not in nearby,
      "...instead of blaming the first word in it")
# ...and the short form it rewrites TO still means what it meant.
check("woodland" in say("north"),
      "the command it rewrites to is untouched")
# ...and the bare word is NOT swallowed: 'where' alone is a different question.
bare = say("where")
check("Indoor 1" in bare and "woodland" not in bare,
      "a bare 'where' still answers where you are, not what's nearby")

# --- 2. A line YOU add fires. ---------------------------------------------
# The control first. 'boop' has to be a word the game does NOT already know,
# or steps 2 and 3 prove nothing -- the first word tried here was 'cuddle',
# which the game understands all on its own, so the rule was a no-op and
# turning it off looked like a failure to turn off.
before = say(f"boop {cat}")
check("don't know the word 'boop'" in before.lower(),
      "control: 'boop' is a word the game does not know", before[:90])

add("boop <creature> = pet <creature>")
petted = say(f"boop {cat}")
check(cat in petted and "don't know" not in petted.lower(),
      "a line you add yourself fires, with no code changed", petted[:110])

# --- 3. Turn it off and the old behaviour returns, unharmed. --------------
add("boop <creature> = off")
after_off = say(f"boop {cat}")
check("don't know the word 'boop'" in after_off.lower(),
      "turning your line off stops it -- and the ordinary path is untouched",
      after_off[:110])
still = say("who lives in indoor 1")
check(cat in still, "the other lines are unaffected by that", still[:80])

# --- 4. A slot that doesn't check out means the rule doesn't fire. --------
# `<switch> off` is a shipped rule. 'look at the cats' is not a switch, so the
# sentence has to come out exactly where it did before the file existed.
eaten = say("look at the cats off")
check("i can quiet" not in eaten.lower() and "couldn't find" in eaten.lower(),
      "a broad rule does NOT swallow a sentence whose slot isn't that kind",
      eaten[:110])
# ...and the pair that proves the rule works at all, so the check above can
# tell 'correctly declined' from 'the file never loaded'.
switched = say("ambient off")
check("ambient" in switched.lower() and "couldn't find" not in switched.lower(),
      "while the same rule DOES fire on a real switch", switched[:110])

# --- 5. A slot the game doesn't track never fires. ------------------------
add("frobnicate <wibble> = pet <wibble>")
frob = say(f"frobnicate {cat}")
check("don't know the word 'frobnicate'" in frob.lower(),
      "a rule naming a kind the game doesn't track never fires", frob[:110])

# --- 6. A right-hand slot with no left-hand twin drops the whole rule. ----
add("grumble at <creature> = move <creature> to <room>")
grum = say(f"grumble at {cat}")
check("<room>" not in grum and "don't know the word 'grumble'" in grum.lower(),
      "a rule that could only half-fill is dropped, not half-run", grum[:110])

# --- 7. Every shipped rule names real kinds. ------------------------------
# Structural: derived from the shipped table, so one added tomorrow with a
# typo'd slot fails here rather than silently never working.
bad = []
for left, right in tff_phrases.SHIPPED_RULES:
    for side in (left, right):
        for slot in re.findall(r"<([a-z_]+)>", side):
            if slot not in tff_phrases.SLOT_KINDS:
                bad.append((left, slot))
check(not bad, "every shipped rule names only kinds the game tracks", bad)

missing = [(l, r) for l, r in tff_phrases.SHIPPED_RULES
           if set(re.findall(r"<([a-z_]+)>", r))
           - set(re.findall(r"<([a-z_]+)>", l))]
check(not missing,
      "and no shipped rule asks for a slot it never captured", missing)

print()
if _failures:
    print(f"{len(_failures)} FAILURE(S)")
    sys.exit(1)
print("all clean")
