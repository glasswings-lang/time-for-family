"""A creature's name must not be found inside an ordinary word.

Run: python dev/name_fragment_smoke.py

Three separate places matched names by plain substring, and in a park with
short names that is a trapdoor under everyday words:

    look meaters        -> a straight-faced description of an AI called Ter
    which specieses     -> a chinchilla called Ses
    list livingroom     -> a tribble called Roo   ("roo" inside "livingroom")
    refill meaters      -> PETS Ter, and reports success
    rename the server room to the data center
                        -> "did you mean ver, Roo, or Ser?"

None of those refuse. They answer a question nobody asked, in the park's own
warm voice, and the play log records them as turns that went fine. That is the
worst failure this game has: a wrong answer that looks like a right one.

The intent was never in doubt -- the docstring said "a creature name buried in
a longer PHRASE ('pet Juna please' -> Juna)". Among the WORDS. The code tested
characters, so it also matched inside a word, and nobody chose that part.

What must stay working, and is checked here, because narrowing this carelessly
would cost real things:
  * 'pet Juna please' still finds Juna -- the feature the fallback is FOR;
  * 'go door' still finds Indoor 1 -- matching mid-NAME earns its keep, and is
    a different question from matching mid-WORD;
  * a typo still reaches its creature ('mitns' -> Mittens).

And the other half: when a fragment matches more names than anyone could pick
between, say so and ask for more of the name. 'pet ther' offered seventeen.
A list of seventeen is not a question.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
_sandbox.install()

import tff_play as P
from tff_play_core import (_name_in_phrase, _partial_matches, _Ambiguous,
                           PARTIAL_MATCH_CAP)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


def creature(name):
    return {"id": name.lower(), "name": name, "species": "cat", "sex": "F"}


# A park with the short names that made this bite.
STATE = {
    "rooms": [{"id": "r1", "name": "the server room", "type": "indoor",
               "creatures": [creature("Roo"), creature("Ser"), creature("ver"),
                             creature("Ter"), creature("Juna"),
                             creature("Mittens"), creature("Wesley"),
                             creature("Owen"), creature("Gwen"),
                             creature("Marlowe")]}],
    "village": [], "den": [],
}

# ── the word test itself ──────────────────────────────────────────────────
check(_name_in_phrase("Juna", "pet Juna please"),
      "a name among the words is found -- the feature this exists for")
check(_name_in_phrase("Roo", "give Roo a treat")
      and not _name_in_phrase("Roo", "the server room"),
      "...but a name inside a WORD is not")
check(_name_in_phrase("Ter", "pet Ter now")
      and not _name_in_phrase("Ter", "look meaters"),
      "...'Ter' is not hiding in 'meaters'")
check(_name_in_phrase("Roo", "give Roo a treat"),
      "...while the same name as a real word still lands")
check(_name_in_phrase("Salt and Pepper", "pet Salt and Pepper now"),
      "a name of several words works too")

# ── the resolver, end to end on a state ───────────────────────────────────
cat, where = P._resolve_creature(STATE, "pet Juna please")
check(cat is not None and cat.get("name") == "Juna",
      "the resolver still digs a name out of a sentence")
cat2, _ = P._resolve_creature(STATE, "the server room")
check(cat is not None and cat2 is None, "...and finds nobody inside an ordinary room name")

# ── prefix beats mid-name ─────────────────────────────────────────────────
items = [(1, "Owen"), (2, "Gwen"), (3, "Marlowe"), (4, "Wesley")]
got = [n for _, n in _partial_matches(items, "we")]
check(got == ["Wesley"], "'we' finds Wesley, not the we inside Owen and Gwen")
rooms = [(1, "Indoor 1"), (2, "Indoor 2"), (3, "Outdoor 3")]
got_d = [n for _, n in _partial_matches(rooms, "door")]
check(len(got_d) == 3, "'door' still finds Indoor -- mid-name matching stays")
got_i = [n for _, n in _partial_matches(rooms, "indoor")]
check(got_i == ["Indoor 1", "Indoor 2"],
      "...and a prefix wins outright when there is one")

# ── too many to choose between ────────────────────────────────────────────
many = {"rooms": [{"id": "r", "name": "room", "type": "indoor",
                   "creatures": [creature("Ether%d" % i) for i in range(9)]}],
        "village": [], "den": []}
raised = None
try:
    P._resolve_creature(many, "ether")
except _Ambiguous as e:
    raised = e
check(raised is not None, "a fragment matching many creatures still asks")
check(raised is not None and raised.too_many == 9,
      "...and knows it was nine, not three")
check(raised is not None and len(raised.options) == PARTIAL_MATCH_CAP,
      "...and offers only three of them as examples")

few = {"rooms": [{"id": "r", "name": "room", "type": "indoor",
                  "creatures": [creature("Ether1"), creature("Ether2")]}],
       "village": [], "den": []}
raised2 = None
try:
    P._resolve_creature(few, "ether")
except _Ambiguous as e:
    raised2 = e
check(raised2 is not None and raised2.too_many == 0,
      "a short list is not marked as having more behind it")

# The shape itself: it ALWAYS asks. An earlier draft replaced the question
# with "give me a bit more of the name" once past three, which took a
# perfectly good four-name choice, made it vaguer, AND hid one of the four.
# Only the reading-out is bounded; the question is never withdrawn.
def reply_for(n):
    st = {"rooms": [{"id": "r", "name": "room", "type": "indoor",
                     "creatures": [creature("Ether%d" % i) for i in range(n)]}],
          "village": [], "den": []}
    try:
        P._resolve_creature(st, "ether")
    except _Ambiguous as e:
        return P._ambiguity_reply("pet", e)
    return ""

r4, r3, r17 = reply_for(4), reply_for(3), reply_for(17)
check("Which creature did you mean" in r4,
      "four matches still get asked which one")
check("Which creature did you mean" in r17,
      "...and so do seventeen -- the question is never withdrawn")
check(r4.count("Ether") <= PARTIAL_MATCH_CAP + 1,
      "...with at most three read out (plus the example)")
check("(4 match" in r4, "the count says how many there really were")
check("(17 match" in r17, "...for seventeen too")
check("Ether0" in r3 and "match '" not in r3,
      "a list of three needs no count -- you can see them all")
check("'ether'" in r4, "the count names the fragment that was too short")

# ── the typo guesser keeps its job, loses its bad habit ───────────────────
near = P._near_creatures(STATE, "mitns")
check("Mittens" in near, "a typo still reaches its creature")
near2 = P._near_creatures(STATE, "the server room")
check("Mittens" in near and not any(n in ("Roo", "Ser", "ver") for n in near2),
      "...but an ordinary phrase no longer collects the names inside it")

print()
if _failures:
    print("FAILED (%d):" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("All name-fragment checks passed.")
