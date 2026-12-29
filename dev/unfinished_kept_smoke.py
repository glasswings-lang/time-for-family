"""A half-made animal is kept until somebody discards it.

22 Dec 2026: six players made a moth together over forty minutes, and it was
gone because one of them typed 'look'. Pinned, by playing:

  * no way out of the questions loses an answer: look, cancel, another move,
    starting another one, the park closing;
  * 'unfinished' lists them, 'carry on with' picks one up exactly where it was,
    for anyone, and only one player answers at a time;
  * 'discard' throws one away, and is the only thing that does;
  * finishing one takes it off the list; the same for a kind of room.

Run from the project root:   python dev/unfinished_kept_smoke.py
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
import tff_play_turn  # noqa: E402

_failures = []


def check(ok, label, detail=""):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        print("        ", str(detail)[:700])
        _failures.append(label)


save = _sandbox.save_path("moth.json")


def say(who, line):
    return P.command(save, line, who=who)


def drafts():
    return P._load(save).get("_unfinished") or []


ABOUT = ("A small, quiet kind that arrives when you stop. Not called, waited "
         "for. It is the kind you keep, and never quite say why.")
say("Moss", "look")
check("Nothing's half-made" in say("Moss", "unfinished"), "nothing to begin with")

say("Moss", "make a new critter")
said = say("Moss", "dig 10")
check("colours" not in said and not drafts() and "What" not in said[:20]
      and "Dug" in said, "'dig 10' at the first question is a move, not a name",
      said)

say("Moss", "make a new critter")
say("Moss", "moth / moths")
say("Moss", ABOUT)
say("Moss", "dawn grey, letter-brown, candle-yellow")
say("Moss", "that's all")
said = say("Moss", "arrives when you stop; fits through narrow places")
said = say("Moss", "that's all")
check("names they might have" in said, "four answers in", said)

said = say("Moss", "look")
check("put the moth aside" in said and "carry on with moth" in said,
      "'look' leaves the questions and says the moth is kept", said)
tff_play_turn.forget_kept()
said = say("Ada", "unfinished")
check("moth (an animal): 4 of 24 questions answered, by Moss" in said,
      "it's on the list, for anyone, after the park is opened again", said)
said = say("Ada", "carry on with moth")
check("names they might have" in said and "letter-brown" in said
      and "narrow places" in said,
      "another player carries on: the answers so far, then the next question",
      said)
kept = drafts()[0]["session"]["answers"]
check(kept["description"] == ABOUT and kept["descriptions"] == [
    "arrives when you stop", "fits through narrow places"],
    "word for word", kept)

check("Dug" in say("Moss", "dig 5"), "Moss's moves are moves meanwhile")
say("Ada", "Hesper, Dust, Wick")
say("Ada", "that's all")
said = say("Moss", "carry on with the moth")
check("Ada was answering" in said and "yours now" in said,
      "taking it over says who had it", said)
check("Dug" in say("Ada", "dig 5"), "and Ada's moves are moves again")
for way in ("cancel", "home", "rooms", "adopt"):
    n = drafts()[0]["session"]["step"]
    say("Moss", way)
    check(len(drafts()) == 1 and drafts()[0]["session"]["step"] == n,
          "'%s' loses nothing" % way, drafts())
    say("Moss", "carry on with moth")

say("Moss", "make a new critter")
check(len(drafts()) >= 1 and any(P._draft_name(d) == "moth" for d in drafts()),
      "starting another one keeps the first", drafts())
said = say("Moss", "moth")
check("half-made moth already" in said, "two can't share a name", said)
say("Moss", "glowworm / glowworms")
said = say("Rowan", "unfinished")
check("moth" in said and "glowworm" in said, "both are listed", said)
check("Which one?" in say("Rowan", "discard"), "'discard' alone asks which")
said = say("Rowan", "discard glowworm")
check("Thrown away: glowworm" in said and len(drafts()) == 1,
      "'discard glowworm' throws that one away, and only that one", said)
check("Dug" in say("Moss", "dig 5"),
      "and whoever was answering for it isn't left in its questions")

for line in ("discard", "discard the moth wing"):
    say("Rowan", line)
    check(len(drafts()) == 1, "'%s' isn't enough to throw it away" % line)
for line in ("carry on", "carry on moth", "continue", "keep going"):
    said = say("Rowan", line)
    check("whole names" in said, "'%s' picks it up too" % line, said)
    say("Rowan", "cancel")
said = say("Rowan", "cary on")
check("did you mean 'carry on'" in said, "a slip in it is asked about", said)
said = say("Rowan", "yes")
check("whole names" in said, "...and 'yes' carries on", said)
say("Rowan", "cancel")
say("Rowan", "teach onward = carry on")
for who, line in (("Rowan", "onward"), ("Ada", "onward moth")):
    said = say(who, line)
    check("whole names" in said, "a taught word works: " + line, said)
    say(who, "cancel")
said = say("Moss", "pick up cat")
check("don't know the word 'pick'" in said,
      "'pick up cat' isn't about half-made animals", said)

say("Clover", "carry on with moth")
for _ in range(40):
    said = say("Clover", "you pick")
    if "Done --" in said:
        break
check("moth" in E.SPECIES_DATA and "Done --" in said, "it can be finished", said)
check(not drafts() and "Nothing's half-made" in say("Moss", "unfinished"),
      "and then it's off the list")
say("Clover", "no")
check(E.SPECIES_DATA["moth"]["descriptions"]
      and "narrow" in " ".join(E.SPECIES_DATA["moth"]["descriptions"]),
      "with everybody's words in it", E.SPECIES_DATA["moth"].get("descriptions"))

say("Moss", "make a new room")
say("Moss", "moonwell")
said = say("Moss", "look")
check("put the moonwell aside" in said, "a kind of room is kept too", said)
said = say("Ada", "carry on with moonwell")
check("moonwell" in said, "and carried on with", said)
said = say("Ada", "discard")
check("Thrown away: moonwell" in said and not drafts(),
      "'discard' inside the questions means the one being asked about", said)
say("Ada", "make a new critter")
said = say("Ada", "discard")
check("nothing answered" in said and not drafts()
      and "Dug" in say("Ada", "dig 1"), "with nothing answered, it just stops",
      said)

print()
if _failures:
    print("FAILED (%d): %s" % (len(_failures), "; ".join(_failures)))
    sys.exit(1)
print("unfinished_kept_smoke: all good.")
