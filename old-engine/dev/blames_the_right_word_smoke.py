"""The park must not say it doesn't know a word it demonstrably knows.

Run: python dev/blames_the_right_word_smoke.py

    > purr
      *purr* — the park is warmer for it.
    > purr at Piper
      I don't know the word 'purr' yet ... teach purr = <a word I know>.

One line apart. The word was never the problem -- the emote check asks whether
the WHOLE remainder is an emote, so anything after it drops the line into the
learn-a-word path, which blames the first word it sees.

Naming a word the park has is worse than saying nothing. It sends the reader
to fix the wrong half of the sentence, and then offers to teach them a word
that already works.

The second case is sharper than untidy. `the night sky` answered "I don't know
the word 'the' yet ... teach the = <a word I know>" -- and a real park once had
`the` learned as a verb, sitting dormant until its target became a verb token,
at which point every command starting with "the" would have fired it. `teach()`
refuses joining words, so that offer was one the game would decline: it held
the door open to a known incident and then shut it in your face.

Pinned:
  * an emote with something after it says the park KNOWS the word, and points
    at the teach that actually works (`teach purr at = pet`, which is what the
    keeper reached for unprompted and which does exactly what was wanted);
  * a joining word is never offered as something to teach;
  * the ordinary unknown word is untouched -- this must not swallow the normal
    "I don't know that yet, here's help" path, which is the one that works.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
_sandbox.install()

import tff_play as P

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


SAVE = _sandbox.save_path("blame.json")


def say(line):
    return " ".join(P.command(SAVE, line, who="tester").split())


P.command(SAVE, "look", who="tester")

# ── an emote alone still just purrs ───────────────────────────────────────
bare = say("purr")
check("*purr*" in bare, "a bare emote still gets its warm reply")

# ── an emote with more does NOT deny knowing it ───────────────────────────
more = say("smile at the owls")
check("I know 'smile'" in more,
      "an emote with something after it says the park knows the word")
check("teach smile at = pet" in more,
      "...and points at the teach that actually works")
check("I know 'smile'" in more and "I don't know the word 'smile'" not in more,
      "...and never claims not to know it")     # paired with the two above

# ── a joining word is never offered as teachable ──────────────────────────
little = say("the night sky")
check("joining words" in little,
      "a line starting with a joining word says why it can't be a command")
check("joining words" in little and "teach the =" not in little,
      "...and does NOT offer to teach it")      # the door stays shut
check("I didn't understand" in little,
      "...while still saying the line wasn't understood")

# ── the ordinary case is untouched ────────────────────────────────────────
unknown = say("flumberize the cats")
check("flumberize" in unknown,
      "a genuinely unknown word is still named")
check("teach flumberize" in unknown,
      "...and still offered as something you can teach")

print()
if _failures:
    print("FAILED (%d):" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("All blames-the-right-word checks passed.")
