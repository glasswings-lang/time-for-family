"""Editing touches the one thing you name, and nothing else.

23 Dec 2026, the keeper: "Can you fix it so that you can only need to deal with
touch one need? or one...anything when editing them? that's so stupid!" Changing
a word meant giving a whole list back, and what you left out was gone. Pinned,
by playing, for EVERY list an animal or a kind of room has:

  * add, remove and change each touch one, and every other one is still there;
  * a plain answer never throws the rest away without asking;
  * one need: its word, its time or its name, alone, with what the animals have
    had of it, and what the need says about itself, kept;
  * and it's all small questions: no way of typing to know.

Run from the project root:   python dev/edit_one_smoke.py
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
        print("        ", str(detail)[:600])
        _failures.append(label)


save = _sandbox.save_path("one.json")
say = lambda line: P.command(save, line, who="Moss")


def play(*lines):
    return [say(line) for line in lines][-1]


for _ in range(9):
    say("dig 50")
say("build indoor")
say("adopt cat")
say("go to Indoor 1")
say("beckon")

cat = {"sid": "cat"}
P_ = "{name} "
for field, said, new, newer in (
        ("colors", "colours", "amber", "marmalade"),
        ("names", "names", "Zennor", "Quill"),
        ("descriptions", "description", "Hums, softly, at rain.", "Naps in hats, mostly."),
        ("pet_responses", "reactions", P_ + "sneezes, then purrs.", P_ + "winks, slowly."),
        ("disabilities", "disabilities", "One ear, folded over.", "Deaf, and very observant."),
        ("compatible_room_types", "where they live", "aviary", "glade")):
    had = P._edit_items(cat, field)
    fold = lambda items: [i.casefold() for i in items]
    say("edit cat")
    r = say(said)
    check("right now" in r if had else "don't have any yet" in r,
          "%s: it says what's there" % field, r)
    out = say("add " + new)
    now = P._edit_items(cat, field)
    check(fold(now)[:len(had)] == fold(had)[:len(now)] or set(fold(had)) < set(fold(now)),
          "%s: adding one keeps the rest" % field, (had, now, out))
    check(new.casefold() in fold(now) and "I added" in out, "%s: and adds it" % field, out)
    out = say("change %s to %s" % (new, newer))
    now = P._edit_items(cat, field)
    check(newer.casefold() in fold(now) and new.casefold() not in fold(now)
          and set(fold(had)) <= set(fold(now)),
          "%s: changing one keeps the rest" % field, (now, out))
    out = say("remove " + newer)
    now = P._edit_items(cat, field)
    check(sorted(fold(now)) == sorted(fold(had)) and "I took away" in out,
          "%s: removing one keeps the rest" % field, (had, now, out))
    out = say("remove zorp")
    check("couldn't find 'zorp'" in out and P._edit_items(cat, field) == now,
          "%s: one that isn't there changes nothing" % field, out)
    say("back")
    out = say(new)
    check((new.rstrip(".").replace("{name}", "the cat") in out
           and "Would you like me to add" in out
           and P._edit_items(cat, field) == now) or not now,
          "%s: something new is asked about first" % field, out)
    if now:
        out = say("yes")
    check(new.casefold() in fold(P._edit_items(cat, field)),
          "%s: and 'yes' adds it" % field, out)
    say("done")
check("Zennor" in E.SPECIES_DATA["cat"]["name_pool_f"]
      and "Zennor" in E.SPECIES_DATA["cat"]["name_pool_m"]
      and E.SPECIES_DATA["cat"]["name_pool_f"] != E.SPECIES_DATA["cat"]["name_pool_m"],
      "boy and girl names are still two lists")
say("edit cat reactions")
second = P._edit_items(cat, "pet_responses")[1]
out = say("remove 2")
check(second.replace("{name}", "the cat").rstrip(".") in out and second not in P._edit_items(cat, "pet_responses"),
      "a sentence goes by its number", out)
say("done")

needs = lambda: {n["label"]: n for n in E.declared_needs("cat")}
was = needs()
taught = lambda: P._load(save)["rooms"][0]["creatures"][0]["needs"]
had = dict(taught())
say("edit cat sunning")
say("what you do")
out = say("I bask them")
check(needs()["Sunning"]["verb_present"] == "bask" and "you bask them" in out
      and needs()["Coming when called"] == was["Coming when called"],
      "one need's word, and the other isn't touched", (needs(), out))
check(needs()["Sunning"].get("low_word") == was["Sunning"]["low_word"],
      "what it says about itself is kept", needs())
say("what they need")
out = say("sunning")
check("Would you like to change what you do" in out, "or pick it, and be asked", out)
say("how long it lasts")
out = say("3 days")
check(needs()["Sunning"]["decay_seconds"] == 3 * 86400
      and needs()["Sunning"]["verb_present"] == "bask",
      "a time changes only the time", needs())
say("what they need")
say("coming when called")
say("what it's called")
out = say("Recall")
check("Recall" in needs() and "Coming when called" not in needs()
      and taught().get("recall") == had["coming_when_called"],
      "a new name, and what they'd learned of it stays learned", (needs(), taught()))
out = play("add naps", "I doze by them", "it wears off", "4 hours")
check(sorted(needs()) == ["Naps", "Recall", "Sunning"], "adding one", (needs(), out))
say("what they need")
out = say("remove naps")
check(sorted(needs()) == ["Recall", "Sunning"] and "I took away naps" in out,
      "removing one", (needs(), out))
play("what they need", "add naps", "I doze by them", "it wears off", "4 hours")
say("what they need")
say("naps")
say("what you do")
out = say("I bask them")
check("already what you do for their sunning" in out, "one word, one job, still", out)
say("snooze by")
check(needs()["Naps"]["verb_present"] == "snooze by", "and only that word is asked for",
      needs())
say("done")

# The way somebody little would do it: one small answer at a time, and no way of
# typing to know. The keeper: "wtf is that jank sintax ... this is meant to be
# playable by littles!"


asked = []
for line in ("edit cat", "how you look after them", "what they need",
             "add a new one", "a lullaby", "I hum to them", "it wears off",
             "about a day", "yes", "what they need", "the lullaby",
             "what you do", "I sing softly to them!", "yes", "how they look",
             "colours", "add one", "purple", "colours", "take one away",
             "purple", "colours", "change one", "amber", "honey"):
    asked.append(say(line))
check(needs()["Lullaby"]["verb_present"] == "sing softly to"
      and needs()["Lullaby"]["decay_seconds"] == 86400,
      "a new need, made and then changed, by answering questions", asked)
check("honey" in P._edit_items(cat, "colors") and "purple" not in P._edit_items(cat, "colors")
      and "amber" not in P._edit_items(cat, "colors"), "and colours", asked)
odd = [a for a in asked if any(m in a for m in ("{", "}", ";", "' to '", "couldn't"))
       or len(a) > 420]
check(asked and not odd, "nothing it asked was long, or needed a way of typing", odd)
play("what they need", "lullaby")
out = say("take it away")
check("I took away lullaby" in out and "Lullaby" not in needs(), "or take it away", out)
out = play("reactions", "add one", "The cat boops your nose.")
check("{name} boops your nose." in P._edit_items(cat, "pet_responses")
      and "{" not in out, "'the cat' stands for its name", out)
out = play("colours", "back")
check("add one" in out, "'back' asks again from the start", out)
say("done")
fields = [f for _w, g in P.tff_vocab.EDIT_GROUPS for f in g]
check(sorted(fields) == sorted(P._critter_field_words()[1]),
      "everything you can change is somewhere in the menu",
      set(P._critter_field_words()[1]) ^ set(fields))

out = play("make a new critter", "puddleduck", "a duck that loves puddles",
           "yellow", "that's all", "splashy", "that's all", "Plop",
           "that's all", "you pick", "you pick", "you pick",
           "you pick", "you pick",
           "I sit with them", "a bath", "I splash them", "it wears off",
           "6 hours", "dancing", "I splash them")
check("already what you do for their bath" in out, "making one: a word that's taken",
      out)
out = play("I dance with them", "they learn it")
check("What else do they need" in out, "making one: a need at a time", out)
out = say("that's all")
made = P._load(save)["_unfinished"][0]["session"]["answers"]
check([(n["label"], n["verb_present"], n["decay_seconds"]) for n in made["needs"]]
      == [("Bath", "splash", 21600), ("Dancing", "dance with", 0)]
      and made["care_action_label"] == "Sit with" and "What" not in out[:4],
      "and on to the next question", (made, out))
play("cancel", "discard puddleduck", "make a new critter", "newt", "wet", "red",
     "that's all", "quick", "that's all", "Zip", "that's all", "you pick", "you pick", "you pick", "you pick", "you pick",
     "I pet them")
play("a song", "look")
out = say("carry on with newt")
check("What do you do for their song" in out, "left halfway through one, it carries on there",
      out)
play("I sing to them", "they learn it", "no", "cancel", "discard newt")

room = {"rid": "indoor"}
for field, said, new, newer in (
        ("meters", "what you look after", "Warmth", "Glow"),
        ("species", "which animals live here", "fish", "bird")):
    had = P._edit_items(room, field)
    say("edit type indoor")
    say(said)
    out = say("add " + new)
    check(set(had) < set(P._edit_items(room, field)), "a room's %s: add" % field, out)
    out = say("change %s to %s" % (new, newer))
    check(newer in P._edit_items(room, field) and set(had) < set(P._edit_items(room, field)),
          "a room's %s: change" % field, (out, P._edit_items(room, field)))
    out = say("remove " + newer)
    check(sorted(P._edit_items(room, field)) == sorted(had), "a room's %s: remove" % field,
          (out, had, P._edit_items(room, field)))
    say("done")
recipe = dict(E.ROOM_TYPES["indoor"]["build_recipe"])
first = next(iter(recipe))
say("edit type indoor what it takes to build")
out = say("change %s to 9" % first)
now = E.ROOM_TYPES["indoor"]["build_recipe"]
check(now[first] == 9 and {k: v for k, v in now.items() if k != first}
      == {k: v for k, v in recipe.items() if k != first},
      "one thing in what it takes to build", (recipe, now, out))
say("done")

print()
if _failures:
    print("FAILED (%d)" % len(_failures))
    sys.exit(1)
print("edit_one_smoke: all good.")
