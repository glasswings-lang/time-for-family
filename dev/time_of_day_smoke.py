"""What part of the day it is -- which the park had never known at all.

WHAT THIS IS FOR
----------------
Sage, 2026-09-07, noticing what was not there:

    "The lack of day/night/afternoon is concerning, so is the total lack of
     sleep"

Both true. Nothing in the park knew whether it was morning, and it had a live
consequence sitting in everybody's `ambient.txt`: the shipped line **"A quiet
afternoon."** was said at three in the morning, because it is a string in a
pool and nothing ever checked -- there was nothing to check it against. An
earlier list of what a moment's `when` could ask about promised
`it is evening`, and that could not have worked.

There is no clock to build. **All time in this park is real time** -- no
game-days, by long-standing rule -- so morning means morning where the keeper
is, and the park reads the same clock they do.

What this pins:

1. **Every hour of the day lands somewhere**, and night WRAPS -- 22:00 through
   to 05:00 is one stretch, however the numbers look. An off-by-one at the
   wrap would mean the park had no name for the small hours.
2. **The word is the keeper's, the stretch is a rule.** Same bargain as
   `how_close.txt`, and the same compare-the-key-print-the-word split that
   stopped the server's low-meter notice firing for anyone who reworded it.
3. **A moment can ask.** `when: it is evening` -- and it works against the
   keeper's OWN word, so a park that renamed evening to teatime writes
   `when: it is teatime`.
4. **The ambient line stopped lying.** `[time]` is the one substitution an
   ambient line gets; creature and room names still are not, which the file's
   own header has always said and which stays true.
5. **The duration words are a different thing entirely.** `tff_vocab` already
   had a `time_words` -- how long an hour IS -- and the first draft of this
   collided with it silently, so `time_of_day_word()` returned a table of
   seconds. Both are checked here, together, because the collision was
   invisible until something asked for a word and got a number.

Run from project root:   python dev/time_of_day_smoke.py    Exit 0 = clean.
"""

import pathlib
import sys
import time as _time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

import tff_engine                                      # noqa: E402
import tff_vocab                                       # noqa: E402

_failures = []


def check(cond, label, sample=""):
    if cond:
        print("  ok   " + label)
    else:
        print("  FAIL " + label + (("  (got: %r)" % (sample,)) if sample else ""))
        _failures.append(label)


tff_engine.load_types()
tff_engine.ensure_text_assets()
tff_engine.load_text_assets()


def at(hour):
    return _time.mktime((2026, 9, 7, hour, 0, 0, 0, 0, -1))


# ------------------------------------------- every hour lands somewhere

got = {h: tff_engine.time_of_day(at(h)) for h in range(24)}
check(all(got[h] for h in range(24))
      and set(got.values()) == {"morning", "afternoon", "evening", "night"},
      "every hour of the day has a name, and all four are used",
      sorted(set(got.values())))
check(got[5] == "morning" and got[4] == "night"
      and got[12] == "afternoon" and got[11] == "morning"
      and got[18] == "evening" and got[17] == "afternoon"
      and got[22] == "night" and got[21] == "evening",
      "each stretch begins exactly where it says it does",
      {h: got[h] for h in (4, 5, 11, 12, 17, 18, 21, 22)})
check(got[23] == "night" and got[0] == "night" and got[3] == "night",
      "and night WRAPS past midnight -- one stretch, not two",
      {h: got[h] for h in (23, 0, 3)})


# --------------------------------- the word is theirs, the stretch is a rule

words = tff_engine.time_of_day_words()
check(words.get("morning") == "morning" and len(words) == 4,
      "the shipped words are the plain English ones", words)
check(tff_engine.time_of_day_word(at(14)) == "afternoon"
      and tff_engine.time_of_day(at(14)) == "afternoon",
      "the word and the key agree before anybody reworded anything")

path = tff_engine.TEXT_DIR / "park_words" / "times_of_day.txt"
check(path.exists() and "= evening" in path.read_text(encoding="utf-8"),
      "a park gets a file to reword them in", path.exists())

path.write_text("evening = teatime\nnight = nuit\n", encoding="utf-8")
tff_vocab._TIME_CACHE.update({"mtime": None, "data": None})
check(tff_engine.time_of_day_word(at(19)) == "teatime"
      and tff_engine.time_of_day(at(19)) == "evening",
      "renaming it changes the WORD and not the stretch -- compare the key, "
      "print the word",
      (tff_engine.time_of_day_word(at(19)), tff_engine.time_of_day(at(19))))
check(tff_engine.time_of_day_word(at(14)) == "afternoon",
      "and renaming one leaves the others alone")


# ------------------------------------------------------ a moment can ask

st = tff_engine.new_state()
cat = tff_engine.new_creature(next(iter(tff_engine.SPECIES_DATA), "cat"),
                              "female", name="Cinders")
room = {"id": "r1", "type": next(iter(tff_engine.ROOM_TYPES), "indoor"),
        "name": "Nook", "creatures": [cat], "slot_count": 4, "meters": {}}
tff_engine.reconcile_room_meters(room)
st["rooms"].append(room)

now_key = tff_engine.time_of_day()
now_word = tff_engine.time_of_day_word()
held, problem = tff_engine.condition_holds("it is " + now_key, st, cat, room)
check(held and not problem,
      "'it is <now>' holds, by the stable key", (now_key, held, problem))
held_word, problem_word = tff_engine.condition_holds(
    "it is " + now_word, st, cat, room)
check(held_word and not problem_word,
      "...and by the keeper's OWN word for it, so a renamed park writes "
      "'when: it is teatime'", (now_word, held_word, problem_word))

other = "morning" if now_key != "morning" else "night"
held_other, problem_other = tff_engine.condition_holds(
    "it is " + other, st, cat, room)
check(not held_other and not problem_other,
      "a different part of the day is simply FALSE, not an error -- that is "
      "the normal case and the whole point", (other, problem_other))

_bad, problem_bad = tff_engine.condition_holds("it is fishy", st, cat, room)
# The words it offers are the park's OWN -- 'nuit' and 'teatime' here, because
# this park has renamed them. Listing the shipped English at somebody who has
# translated their file is the same mistake as comparing a printed word, one
# step further out.
check("fishy" in problem_bad and "nuit" in problem_bad
      and "teatime" in problem_bad,
      "and a word that is not a time is reported, listing the real ones IN "
      "THE KEEPER'S OWN WORDS", problem_bad)

# Restore the shipped words for the rest of the run.
path.write_text("".join("%s = %s\n" % (k, k)
                        for k in ("morning", "afternoon", "evening", "night")),
                encoding="utf-8")
tff_vocab._TIME_CACHE.update({"mtime": None, "data": None})


# ------------------------------------------- the ambient line stopped lying

check("A quiet [time]." in tff_engine.DEFAULT_AMBIENT
      and not any("afternoon" in line for line in tff_engine.DEFAULT_AMBIENT),
      "the shipped pool no longer states a time of day flat -- it asks",
      [l for l in tff_engine.DEFAULT_AMBIENT if "[" in l or "afternoon" in l])

import tff_play_looking                                # noqa: E402
rendered = tff_play_looking._say(
    "ambient_moment", "{moment}",
    moment="A quiet [time].".replace("[time]", tff_engine.time_of_day_word()))
check(tff_engine.time_of_day_word() in rendered
      and "[time]" not in rendered,
      "and a line with [time] in it comes out saying the real time", rendered)


# ----------------------------- the collision that was invisible

check(tff_engine.parse_duration("2 hours") == 7200,
      "how long an hour IS still parses -- a different question with a "
      "confusingly similar name", tff_engine.parse_duration("2 hours"))
units = tff_vocab.time_words(tff_engine.TEXT_DIR / "park_words")
day_words = tff_vocab.time_of_day_words(tff_engine.TEXT_DIR / "park_words")
check(units.get("hour") == 3600 and day_words.get("morning") == "morning"
      and set(units) != set(day_words),
      "the duration words and the day words are two separate tables -- the "
      "first draft collided and time_of_day_word() returned SECONDS",
      (units.get("hour"), day_words.get("morning")))


# ------------------------------------------------------ the positive controls

_real = tff_engine.time_of_day
tff_engine.time_of_day = lambda now=None: "afternoon"
try:
    held_planted, _p = tff_engine.condition_holds("it is night", st, cat, room)
finally:
    tff_engine.time_of_day = _real
check(not held_planted,
      "control: a wrong time of day would have been caught")

check(tff_engine.time_of_day(at(0)) == "night"
      and tff_engine.time_of_day(at(12)) == "afternoon",
      "control: the two hours most likely to be off by one are right")


print()
if _failures:
    print("FAILURES: %d" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS -- the park knows what part of the day it is.")
