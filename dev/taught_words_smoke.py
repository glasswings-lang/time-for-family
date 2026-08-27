"""taught_words_smoke - words you teach land in YOUR files, and 'make' tells
the truth about which word it didn't know.

Three things the keeper found in one conversation, all about the game keeping words
away from them.

1. TEACHING WROTE TO JSON.  "Shouldn't teaching the game write words to the
   file already?"  It should, and it didn't -- every word taught in play went
   into user_data/aliases.json. A word in there is one they cannot see in
   park_words/, cannot reword, and -- the part that matters -- cannot turn off,
   because `word = off` only works in the text files. Six words they had taught
   (pett, tity, convirt, audobreed, browny, trible) were words they could not
   un-teach without someone editing JSON for them, which is the exact situation
   park_words exists to prevent.

2. VERBS GOT EATEN BY THE WALKTHROUGH.  The escape list in session_words.txt is
   eight words, so `look` got out of the make-a-room questions and `breed`
   became the room's NAME. Listing every verb in the file would work and is the
   wrong shape -- they'd have to name pet, adopt, move, care, refill, make, and
   remember every new one forever. The words are already in actions.txt; what
   belongs in code is the RULE: a word the game accepts as a command is a
   command, not an answer.

3. 'make a pond' BLAMED THE WRONG WORD.  It answered "I don't know the word
   'make' yet ... teach make = ...". `make` is shipped, in their create.txt, and
   reached their park through the top-up. The word it didn't know was 'pond'. So
   it pointed at the wrong word and invited them to teach the game a word it
   already had -- writing a pointless line into their own vocabulary file.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
UD = _sandbox.install()

import tff_play

import tff_play_core  # noqa: E402

WHO = "tester"
WORDS = UD / "text" / "park_words"


def _lines(path):
    try:
        return [l.strip() for l in path.read_text(encoding="utf-8").splitlines()
                if l.strip() and not l.startswith("#")]
    except OSError:
        return []


def main():
    fails = []
    save = _sandbox.save_path("taught.json")
    tff_play.command(save, "look", who=WHO)

    # --- 1a. a word already in aliases.json is migrated into the files ---
    (UD / "aliases.json").write_text(json.dumps(
        {"verbs": {"zzpet": "pet"}, "species": {"zzcat": "cat"}}),
        encoding="utf-8")
    tff_play_core._MIGRATED_LEARNED = False        # allow the one-shot to run again
    tff_play._effective_aliases()
    if "zzpet = pet" not in _lines(WORDS / "actions.txt"):
        fails.append("a verb from aliases.json never reached actions.txt -- it "
                     "stays invisible and can't be turned off")
    if "zzcat" not in _lines(WORDS / "creatures" / "cat.txt"):
        fails.append("a species nickname from aliases.json never reached "
                     "creatures/cat.txt")

    # --- 1b. teaching a NEW word writes to the file, not the JSON ---
    before = json.loads((UD / "aliases.json").read_text(encoding="utf-8"))
    tff_play._learn_alias("verbs", "zzlook", "look")
    if "zzlook = look" not in _lines(WORDS / "actions.txt"):
        fails.append("a newly taught verb didn't land in actions.txt")
    after = json.loads((UD / "aliases.json").read_text(encoding="utf-8"))
    if "zzlook" in (after.get("verbs") or {}) and after != before:
        fails.append("a newly taught verb went into aliases.json as well -- "
                     "the file is meant to be where it lives now")

    # ...and it still WORKS, read back out of the file.
    reply = tff_play.command(save, "zzlook", who=WHO)
    if not reply.strip() or "don't know the word" in reply.lower():
        fails.append(f"a taught word stopped working once it lived in the "
                     f"file: {reply[:110]!r}")

    # --- 1c. teaching the same word twice doesn't stack up ---
    tff_play._learn_alias("verbs", "zzlook", "look")
    if _lines(WORDS / "actions.txt").count("zzlook = look") != 1:
        fails.append("teaching the same word twice wrote it twice")

    # --- 1d. structural words are still refused ---
    tff_play._learn_alias("verbs", "the", "look")
    if "the = look" in _lines(WORDS / "actions.txt"):
        fails.append("'the' was teachable as a verb -- a structural word in "
                     "the verb table is a landmine (see _unteachable)")

    # --- 2. a verb escapes the walkthrough; a real answer doesn't ---
    tff_play.command(save, "cancel", who=WHO)
    tff_play.command(save, "make a room", who=WHO)
    reply = tff_play.command(save, "breed", who=WHO)
    if "what's it called" in reply.lower() or "which animals" in reply.lower():
        fails.append(f"'breed' was swallowed as an answer to the make-a-room "
                     f"questions -- that's how a room ends up called 'breed': "
                     f"{reply[:110]!r}")
    tff_play.command(save, "cancel", who=WHO)

    tff_play.command(save, "make a room", who=WHO)
    reply = tff_play.command(save, "Glimmer Pool", who=WHO)
    if "which animals" not in reply.lower():
        fails.append(f"a real answer stopped being taken as an answer: "
                     f"{reply[:110]!r}")
    tff_play.command(save, "cancel", who=WHO)

    # --- 3. 'make a pond' names the word it actually missed ---
    reply = tff_play.command(save, "make a pond", who=WHO)
    low = reply.lower()
    if "don't know the word 'make'" in low:
        fails.append("'make a pond' still blames 'make' -- a word that ships "
                     "in create.txt and that the game knows perfectly well")
    elif "pond" not in low or "create.txt" not in low:
        fails.append(f"'make a pond' didn't name 'pond' or point at the file: "
                     f"{reply[:130]!r}")
    tff_play.command(save, "cancel", who=WHO)

    # ...but a sentence isn't a thing to build.
    reply = tff_play.command(save, "make everyone happy", who=WHO)
    if "create.txt" in reply.lower():
        fails.append(f"'make everyone happy' was offered a create.txt line -- "
                     f"that's a sentence, not a room: {reply[:110]!r}")
    tff_play.command(save, "cancel", who=WHO)

    # ...and a two-word name with a species in it still is one.
    reply = tff_play.command(save, "make a glimmer pool", who=WHO)
    if "create.txt" not in reply.lower():
        fails.append(f"'make a glimmer pool' was refused -- naming a room after "
                     f"its animals is ordinary: {reply[:110]!r}")

    # --- 4. the 'teach' command the game keeps advertising must EXIST ---
    #
    # Every unknown-word reply ends with "or say 'teach <word> = <the word I
    # know>'". tff_play.teach() was written and complete, and no word ever
    # reached it -- so following that instruction answered "I don't know the
    # word 'teach' yet ... or say 'teach teach = ...'", which loops forever.
    # From the live play log the night it was found, a kin trying to name what
    # it wanted to do: 22:16 "teach fuss = pet", 23:20 "teach fuss = care",
    # both walled. The keeper: "the game directs you to use that".
    tff_play.command(save, "cancel", who=WHO)
    reply = tff_play.command(save, "teach zzfuss = pet", who=WHO)
    if "don't know the word" in reply.lower():
        fails.append(f"'teach' -- the command the game's own error message "
                     f"tells you to use -- isn't a word the game knows: "
                     f"{reply[:110]!r}")
    elif "zzfuss = pet" not in _lines(WORDS / "actions.txt"):
        fails.append(f"'teach zzfuss = pet' didn't put the word in actions.txt: "
                     f"{reply[:110]!r}")
    else:
        after = tff_play.command(save, "zzfuss", who=WHO)
        if "don't know the word" in after.lower():
            fails.append(f"a word taught with 'teach' doesn't work: "
                         f"{after[:110]!r}")

    # ...and a structural word is refused OUT LOUD. _learn_alias always refused
    # 'the' (see _unteachable, and the park that had it learned as a verb), but
    # teach() ignored the refusal and said "Got it -- 'the' now counts as 'pet'".
    # A confirmation for something that didn't happen is worse than a refusal.
    reply = tff_play.command(save, "teach the = pet", who=WHO)
    if "got it" in reply.lower():
        fails.append(f"'teach the = pet' was confirmed, but 'the' can never be "
                     f"a verb -- the reply promised something that didn't "
                     f"happen: {reply[:110]!r}")
    if "the = pet" in [l.lower() for l in _lines(WORDS / "actions.txt")]:
        fails.append("'the' was written into actions.txt as a verb -- that is "
                     "the landmine _unteachable exists to prevent")

    if fails:
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print("OK - taught words live in park_words where they can be seen and "
          "turned off, verbs get out of the questions, and 'make' names the "
          "word it actually didn't know.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
