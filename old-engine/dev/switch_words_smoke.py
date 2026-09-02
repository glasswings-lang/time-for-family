"""A verb can be more than one word, and 'turn off' is the one people type.

Two bugs that read as one from the outside.

FIRST: `command()` split the typed line on the first space and took word one as
the verb. Full stop. So a verb of more than one word could never fire -- not a
taught one, and not the ones the game already SHIPPED ("what i have", "what
i've got" have been sitting in the verb table unreachable). `teach` had no idea:
it accepted the word, wrote the line, and said "Got it". From the keeper's play log,
2026-08-18, the whole shape of it in four lines:

    > teach turn off = mute
      Got it -- 'turn off' now counts as 'mute'.
    > turn off ambient
      I couldn't find a critter, a room or a park setting called 'off ambient'.

Their read of it was exactly right: "everything else can be taught but not used."

SECOND: the noise switches could only be reached by one sentence. `mute ambient`
worked. `ambient off`, `turn ambient off`, `turn off ambient`, `disable ambient`
all dead-ended -- and so did `mute the ambient observations`, which is the park's
OWN name for the thing, printed in the very message that offers the choice:

      I can quiet the sounds, the ambient observations, or what other keepers
      do -- not 'ambient observations'.

That last one is the two-way-words rule: reading a menu back at the game is the
most ordinary thing a person can do, and every word it prints has to be a word
it takes.

What this pins:
  1. a taught TWO-WORD verb actually fires;
  2. a shipped multi-word verb ("what i have") is reachable at all;
  3. a one-word verb still wins, and a longer match beats a shorter one;
  4. 'turn off X' / 'X off' / 'turn X off' all quiet the right thing -- and the
     ON forms turn it back on rather than off (the direction is easy to get
     backwards, and it reads fine in the code either way);
  5. every printed name of a kind of noise is typeable back;
  6. an ordinary sentence ending in a switch word is NOT taken for a switch.

Thirteen checks fail on the code before 2026-08-18.

Runs against a throwaway user_data. From the project root:
    python dev/switch_words_smoke.py
Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))

import _sandbox

_sandbox.install()

import tff_engine
import tff_play
import tff_vocab

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


save = _sandbox.save_path("switches.json")


def say(text):
    return tff_play.command(save, text)


def ambient_seconds():
    tff_play._load(save)
    return float(tff_engine.SETTINGS.get("ambient_interval_seconds", 0) or 0)


print("\nThe switches, and the words that reach them\n")

# --- 1. A taught two-word verb fires. --------------------------------------
taught = say("teach shut it = mute")
check("shut it" in taught.lower(),
      "the park accepts a two-word word to teach", taught[:120])
say("unmute ambient")
was_on = ambient_seconds() > 0
reply = say("shut it ambient")
# Paired on purpose: "it is off now" is equally true of a park that fell over,
# never understood the line, or was already off. The control says it was ON a
# moment ago, and the reply is the same one `mute ambient` gives.
check(was_on and ambient_seconds() == 0 and reply.strip() == say(
          "mute ambient").strip(),
      "and saying it actually quiets the ambient observations", reply[:120])

# --- 2. A shipped multi-word verb is reachable. ----------------------------
mine = say("what i have")
check(mine.strip() == say("things").strip(),
      "'what i have' -- shipped in the verb table -- reaches the same place "
      "as 'things'", mine[:120])

# --- 3. One word still wins; the longer match beats the shorter. -----------
plain = tff_play._multiword_verb("look at the cats")
shipped = tff_play._multiword_verb("what i have")
two_word = tff_play._multiword_verb("turn off ambient")
# The "left alone" half is worthless on its own -- a function that returned
# None for everything would sail through it. `shipped` is its pair: proof the
# reader finds a multi-word verb when there is one to find.
check(plain is None and shipped == ("what i have", ""),
      "an ordinary 'look ...' is left alone, while a real multi-word verb "
      "is found", (plain, shipped))
check(two_word == ("turn off", "ambient"),
      "'turn off ambient' reads as the two-word verb, not 'turn'", two_word)

# --- 4. Every shape of the switch, both directions. ------------------------
for phrase, want_quiet in (
        ("turn off ambient", True),
        ("turn on ambient", False),
        ("turn ambient off", True),
        ("turn ambient on", False),
        ("ambient off", True),
        ("ambient on", False),
        ("disable ambient", True),
        ("switch off ambient", True),
):
    # Set the OPPOSITE state first, through the one sentence that has always
    # worked. Using the phrases under test to set up would let every ON check
    # pass on the old code: the failed setup leaves the dial at its default,
    # which is already on.
    say("unmute ambient") if want_quiet else say("mute ambient")
    assert (ambient_seconds() == 0) != want_quiet, "setup didn't take"
    reply = say(phrase)
    got_quiet = ambient_seconds() == 0
    check(got_quiet == want_quiet,
          f"'{phrase}' turns the ambient observations "
          f"{'OFF' if want_quiet else 'ON'}",
          reply[:110])

# --- 5. The names the park PRINTS are names the park TAKES. ----------------
offer = say("mute")
for name in tff_vocab.mutable_names():
    check(name.lower() in offer.lower(),
          f"the offer names {name!r} (control -- it's what a player reads)",
          offer[:160])
    reply = say("mute " + name)
    check("not '" not in reply.lower() and "i can quiet" not in reply.lower(),
          f"and 'mute {name}' is understood", reply[:140])

# --- 6. A switching word reaches switches that aren't noise. ---------------
# 'turn off' and 'disable' belong to mute, but a person reaching for one hasn't
# sorted the park's switches into "noise" and "not noise" first. From the log:
# `enable audobreed for sky`.
say("turn on autobreeding")
on_now = "on" in say("autobreed").lower()[:40]
off_reply = say("turn off autobreed")
off_now = "off" in say("autobreed").lower()[:40]
check(on_now and off_now,
      "'turn off autobreed' reaches the auto-breeding switch, not a refusal",
      off_reply[:110])

# --- 7. A word can be taught for a kind of NOISE, not just a verb. ---------
taught = say("teach hush now = ambient observations")
say("unmute ambient")
was_on = ambient_seconds() > 0
say("hush now off")
check(was_on and ambient_seconds() == 0,
      "a taught name for a kind of noise works as a switch", taught[:120])

# --- 8. EVERY multi-word verb in the table is reachable. -------------------
# Structural, not a list: the check is derived from the verb table itself, so a
# multi-word verb added tomorrow fails this until the reader can reach it. That
# is the shape of the original bug -- the table could say things the reader
# could not read, and nothing anywhere said so. It caught a second one on the
# day it was written: `what have i taught you` is FIVE words, and the first fix
# had a hand-written ceiling of three.
for phrase in sorted(w for w in tff_vocab.verb_word_map() if " " in w):
    reply = say(phrase)
    low = reply.lower()
    check("i don't know" not in low and "i didn't catch" not in low,
          f"the shipped multi-word verb {phrase!r} reaches its action",
          reply[:90])

# --- 9. A bare switch verb asks the way round it was typed. ----------------
asked_off = say("turn off").lower()
asked_on = say("turn on").lower()
check(asked_off != asked_on,
      "a bare 'turn on' doesn't ask which thing to QUIET",
      (asked_off[:60], asked_on[:60]))

# --- 10. Not everything that ends in a switch word is a switch. ------------
say("turn on ambient")
before = ambient_seconds()
reply = say("look at the cats off")
check(ambient_seconds() == before,
      "a sentence that merely ENDS in 'off' doesn't quiet anything",
      reply[:120])
not_a_switch = tff_play._onoff_target("rename the yard to no")
is_a_switch = tff_play._onoff_target("ambient off")
check(not_a_switch is None and is_a_switch == ("ambient", True),
      "a switch word with no switch NAME in front of it is not a switch -- "
      "while a real one still is", (not_a_switch, is_a_switch))

print()
if _failures:
    print(f"{len(_failures)} FAILURE(S)")
    sys.exit(1)
print("all clean")
