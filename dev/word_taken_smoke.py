"""A word that already has a job can't quietly be given another.

22 Dec 2026, the keeper: "if you teach chat as something, or if there's a
needs-meeting word that conflicts with something else cuz you've tried to teach
it as something else it should be like, yo, we can't". Pinned, by playing:

  * teaching a command's word, or the word for an animal's need, is refused and
    says what that word already does; nothing is written;
  * making or editing an animal, a need can't take a command's word or a taught
    one, and says so; the answers so far are kept;
  * two animals may share a word; an ordinary new word is still learned;
  * 'check my rules' finds ones that were already in the files.

Run from the project root:   python dev/word_taken_smoke.py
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

_failures = []


def check(ok, label, detail=""):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        print("        ", str(detail)[:500])
        _failures.append(label)


save = _sandbox.save_path("words.json")
say = lambda line: P.command(save, line, who="Moss")
taught = lambda: P._player_added_words()["verbs"]
say("look")
need = next(n for n in E.declared_needs("cat") if n["verb_present"] == "sun")

check(say("taught").startswith("You haven't") and not taught(), "a new park hasn't been taught anything", taught())
for word, why in (("look", "help look"), ("discard", "help discard"),
                  ("make", "already does something"),
                  ("sun", "look after cats")):
    said = say("teach %s = care" % word)
    check("can't teach that one" in said and why in said and word not in taught(),
          "'teach %s' is refused, saying why" % word, said)
said = say("teach sit nicely = care")
check("Got it" in said and taught().get("sit nicely") == "care",
      "an ordinary word is still learned", said)
longer = next(w for w in E.data_declared_verbs() if " " in w)
said = say("teach %s = look" % longer.split()[0])
check("Got it" in said and "'%s" % longer in said and "still does" in said,
      "the start of a longer one can be, and it says the longer one still works",
      said)
say("forget " + longer.split()[0])
said = say("teach sit nicely = pet")
check("Got it" in said, "and can be taught again", said)

say("make a new critter")
for line in ("newtling / newtlings", "a small wet one", "green", "that's all", "quick; shy", "that's all",
             "Pip, Dot", "that's all", *["you pick"] * 5):
    said = say(line)
check("How do you give them a fuss" in said, "making one, up to the care word", said)
said = say("dig")
check("can't use that word" in said and "help dig" in said,
      "the care word can't be a command", said)
said = say("greet")
check("Do they need anything else" in said, "a word another animal uses is fine", said)
say("mud")
said = say("build")
check("can't use 'build' for mud" in said and "help build" in said,
      "a need can't be met with a command's word", said)
for word, why in (("give mud", "help give"), ("sit nicely", "a fuss"),
                  ("greet", "a fuss")):
    said = say(word)
    check("can't use '%s'" % word in said and why in said
          and "for mud" in said,
          "nor '%s'; and only the word is asked for" % word, said)
say("home")
said = say("carry on")
check("What else could you call it" in said, "left there, it carries on there", said)
answers = lambda: P._load(save)["_unfinished"][0]["session"]["answers"]
say("wallow in")
say("3 hours")
say("splashing")
said = say("wallow in")
check("already what you do for their mud" in said, "one word can't do two needs", said)
say("splash")
say("never")
check([n["verb_present"] for n in answers()["needs"]] == ["wallow in", "splash"],
      "each one is kept as it's given", answers())
say("cancel")

# The otter, as it was promised.
say("discard newtling")
say("make a new critter")
for line in ("otter / otters", "a sleek one that floats on its back", "brown", "that's all",
             "playful; damp", "that's all", "Pebble, Kelp", "that's all", *["you pick"] * 5):
    said = say(line)
said = say("splash with")
check(answers()["care_action_label"] == "Splash with",
      "a two-word fuss word is kept whole", answers())
for line in ("swimming", "swim", "6 hours", "juggling"):
    say(line)
said = say("splash with")
check("can't use 'splash with' for juggling" in said
      and "already how you give them a fuss" in said,
      "one word can't do two jobs for one animal", said)
say("toss pebbles to")
said = say("never")
check("What else do they need" in said, "the new word is taken, and on it goes",
      said)
say("that's all")
for _ in range(20):
    said = say("you pick")
    if "Done --" in said:
        break
say("no")
said = say("needs otter")
check(all("  %s: " % w in said for w in ("splash with", "swim", "toss pebbles to")),
      "'needs otter' says all three", said)
for _ in range(9):
    say("dig 50")
home = E.SPECIES_DATA["otter"]["spec"]["compatible_room_types"][0]
say("build " + home)
said = say("adopt otter")
st = P._load(save)
room = next(r for r in st["rooms"] if r["creatures"])
name = room["creatures"][0]["name"]
say("go to " + room["name"])
for line, back in (("splash with", room["name"]), ("swim", "Swam "),
                   ("toss pebbles to " + name, "Tossed pebbles to " + name)):
    said = say(line)
    check(back in said, "'%s' does it" % line, said)
before = E.bond_with(P._load(save)["rooms"][0]["creatures"][0], "Moss")
say("splash with " + name)
after = E.bond_with(P._load(save)["rooms"][0]["creatures"][0], "Moss")
check(after > before, "a fuss by its own word lets it get to know you",
      (before, after))

say("edit cat")
said = say("what they need")
check("sunning" in said and "coming when called" in said,
      "changing one, it says what they are now", said)
say("sunning")
say("what you do")
said = say("dig")
check("can't use 'dig' for sunning" in said, "the same when changing one", said)
said = say("bask")
check("you bask them" in said and [n["verb_present"] for n in
      E.declared_needs("cat")] == ["bask", "beckon"], "with just the word", said)
check(E.declared_needs("cat")[0].get("full_word") == "stretched out and warm",
      "and what it says about itself is kept", E.declared_needs("cat")[0])
say("care word")
said = say("bask")
check("already what you do for their sunning" in said,
      "and its fuss word can't be one of its needs' words", said)
said = say("greet")
check("I changed the word for a fuss" in said, "a word like 'greet' is an answer there", said)
say("done")

# A fuss word is a fuss for everybody, and what was taught stays taught. The
# moths were made with 'sit by', which the keeper had taught as 'pet', and in
# every other room it stopped working. The keeper: "We've been teaching x = y
# for all the other fuss words. I don't want that to go away."
say("teach scoot up to = pet")
for _ in range(9):
    say("leave")
    say("dig 50")
said = say("build indoor")
say("adopt dog")
kennel = next(r for r in P._load(save)["rooms"]
              if any(c["species"] == "dog" for c in r["creatures"]))["name"]
def fussed(word, where):
    st = P._load(save)
    r = next(r for r in st["rooms"] if r["name"] == where)
    for c in r["creatures"]:
        c["affection"] = 0.2
    P._save(st)
    say("go to " + where)
    said = say(word)
    r = next(r for r in P._load(save)["rooms"] if r["name"] == where)
    return min(c["affection"] for c in r["creatures"]) > 0.2, said
for word in ("scoot up to", "splash with", "sit by", "sit with", "cuddle", "greet"):
    for where in (kennel, room["name"]):
        ok, said = fussed(word, where)
        check(ok, "'%s' is a fuss in %s" % (word, where), said)
say("make a new critter")
for line in ("scooter / scooters", "small", "red", "that's all", "quick", "that's all", "Zip", "that's all",
             *["you pick"] * 5):
    say(line)
said = say("scoot up to")
check("need anything else" in said, "an animal can be made with a taught fuss word",
      said)
say("racing")
said = say("scoot up to")
check("can't use 'scoot up to' for racing" in said, "but not for a need", said)
for line in ("race", "3 hours", "that's all"):
    said = say(line)
for _ in range(20):
    said = say("you pick")
    if "Done --" in said:
        break
say("no")
check("scooter" in E.SPECIES_DATA and taught().get("scoot up to") == "pet",
      "it's made, and the word is still taught", said)
for where in (kennel, room["name"]):
    ok, said = fussed("scoot up to", where)
    check(ok, "and still a fuss for everybody, in " + where, said)
said = say("teach scoot up to = pet")
check("already" in said, "teaching it again says it already does", said)
said = say("check my rules")
check("read" in said and "scoot up to" not in said, "and that's not a clash", said)

path = E.TEXT_DIR / "species" / "dog" / "needs.txt"
path.write_text("Runs\nyou say: race\nruns out after: 1 day\n\n\n"
                "Tricks\nyou say: race\nruns out after: never\n", encoding="utf-8")
said = say("check my rules")
check("dog: 'race' is the word for runs and tricks" in said,
      "'check my rules' finds an older animal with one word doing two jobs", said)
path.unlink()
others = say("check my rules")
check("dog:" not in others and "read" in others, "and not once it's put right", others)
with open(P._vocab_actions_path(), "a", encoding="utf-8") as f:
    f.write("\nbask = look\n")
said = say("check my rules")
check("'bask' means 'look', but it can't" in said and "forget bask" in said,
      "'check my rules' finds one already in the files", said)
said = say("forget bask")
said = say("check my rules")
check("read" in said and "'bask'" not in said, "and saying what it says clears it",
      said)

print()
if _failures:
    print("FAILED (%d)" % len(_failures))
    sys.exit(1)
print("word_taken_smoke: all good.")
