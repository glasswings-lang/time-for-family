"""A recorded session -- the park plays a whole game, and says the same things.

WHY THIS EXISTS, AND WHY IT IS DIFFERENT FROM EVERY OTHER SMOKE
---------------------------------------------------------------
Moss, 2026-08-26, on the 119 smokes that existed before this one:

    "It feels like a bunch of tests held together on isolated conditions that
     never seem to connect up to each other... you hold up a bunch of those
     scopes and you think, well, this looks okay from all these different
     angles. It's like taking an X-ray."

She is right, and this file is the answer to it. Every other smoke asks ONE
narrow question that somebody had to think of in advance -- and the failure
mode of that is written all over this repo's own notes: a smoke that passed on
both the bug and the fix; a 50% threshold that let a screen-reader freeze
through; a classifier that scored a confident description of the WRONG ANIMAL
as working, because it was only looking for refusal words.

This one predicts nothing. It plays a whole game and compares **every word the
park said** against what it said last time. Anything that changes what the park
says shows up, whether or not anybody thought to look for it. It is not another
X-ray. It is watching the patient walk across the room.

IT CARRIES ITS OWN PARK
-----------------------
It starts from nothing and digs, builds, adopts and breeds its way to a full
park. It never opens a save that already exists. That is deliberate: the play
logs in `user_data/*.play.jsonl` are close to useless for exactly this reason
-- they record commands against parks that are long gone, and no amount of
park-ID work brings the park back. A test that makes its own world can still
be run in five years.

THE TRANSCRIPT IS A FILE MOSS CAN READ
----------------------------------------
`dev/recorded_session.txt` is plain English: a command, then exactly what the
park replied. It is the ONLY test artifact in this project that is not Python.
She can open it and say "no, it shouldn't say that" -- and be right, because
they are her words and it is her game. When a change is deliberate, re-record
and the git diff shows what changed **in the park's own voice**, which is a
review she can actually do.

WHAT IT CANNOT DO -- say this out loud rather than let it be discovered
-----------------------------------------------------------------------
It cannot tell RIGHT from WRONG. It only says CHANGED. For a refactor, where
nothing is supposed to change, that is exactly the right instrument and it is
strictly better than the narrow smokes. For a new feature it will go red on
purpose, and the job is then to read the diff and decide the change is the one
you wanted -- not to re-record until it goes quiet.

And when it does go red it prints the WHOLE reply, both versions, never a
matched fragment. Moss again, on why:

    "I wouldn't look for keywords, because if I look for keywords I'm only
     gonna see the line around them for context, and you miss what you're
     getting at."

Usage:
    python dev/recorded_session_smoke.py              # check
    python dev/recorded_session_smoke.py --record     # re-record, then READ the diff

Exit 0 = the park said exactly what it said last time.
"""

import pathlib
import random
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

TRANSCRIPT = ROOT / "dev" / "recorded_session.txt"

# Re-seeded PER TURN, from a fixed number plus the turn's index.
#
# Not derived from the command TEXT: Python salts string hashing per process,
# so `hash(cmd)` is a different seed every run. A session built that way
# reported 41 of 72 replies changed during the turn extraction on 2026-08-24 --
# and the old code differed from itself by exactly the same 41. Pure dice,
# reported as a finding.
#
# But not seeded ONCE at the top either, which is what this file did first.
# One seed for the whole session means every turn draws from a single long
# sequence -- so if any turn ever takes one extra random number (a
# time-dependent branch, a needs check crossing a threshold on a slow machine),
# every reply after it shifts too. One wobble becomes a cascade, and the report
# says "14 replies changed" when one thing happened.
#
# Measured: seeded-once flaked once in 66 runs and then never showed itself
# again across 60 more. That is the worst kind of number -- too rare to catch,
# too real to ignore. Per-turn seeding does not fix the underlying wobble; it
# CONTAINS it, so a turn can only ever disturb itself. That is the difference
# between a report you can read and one you can't.
SEED = 20260826

# A whole game, start to finish. Ordinary play, deliberate misses, and the two
# things that are easy to forget: a `yes` answering a did-you-mean (the only
# thing in normal play that runs a command INSIDE another command), and the
# group phrasings that reach across rooms.
SESSION = [
    # --- arriving with nothing ------------------------------------------
    "look", "where am i", "help", "what can i do",
    # --- gathering and building -----------------------------------------
    "dig 200", "dig 200",
    "build an indoor room", "build an outdoor room called the front yard",
    "rooms", "look at Indoor 1",
    # --- bringing animals home ------------------------------------------
    "species", "adopt a cat", "adopt a rabbit", "adopt a chicken",
    "what do i have", "adopt a dog",
    # --- moving about ----------------------------------------------------
    "go to indoor 1", "where am i", "look", "where can i go",
    "leave", "where am i", "go to the front yard", "look",
    "go to the village", "where am i", "look", "leave",
    "go to the den", "leave",
    "visit the front yrd",              # typo -> should offer the real room
    "go nowhere in particular",
    # --- looking at things ------------------------------------------------
    "look at the cats", "look at cats", "look at Rosey",
    "who is expecting", "meters", "check my rules",
    "look meaters",                     # the bug that once scored as WORKING
    "look at the hamsters",             # a species not in the park
    # --- caring -----------------------------------------------------------
    "go to indoor 1", "pet", "pet the cats", "care", "refill",
    "how is everyone doing", "what does everyone need",
    "top up the water", "fill the food", "clean everything",
    "feed everyone", "pet Rosey", "pet Rosey",
    "leave",
    "pet all the cats",                 # from outside: should say go there
    "care for everyone in the front yard",
    "refill the water everywhere",
    "pet the rabbits", "pet the dgos",  # typo -> did you mean
    "care for everyone in indor 1",     # typo in a group phrasing
    # --- the nested turn: yes, answering a question -----------------------
    "pet Peppr",
    "yes",
    # --- naming, growing, breeding ----------------------------------------
    "go to indoor 1",
    "rename Rosey to Pepper", "look at Pepper", "pet Pepper",
    "expand indoor 1 by 2", "breed", "tidy names",
    "leave",
    # --- settings and vocabulary ------------------------------------------
    "settings", "my words", "taught",
    "teach fuss = pet", "fuss the cats", "forget fuss",
    "remember Indoor 1 as the cat cottage", "go to the cat cottage",
    "where am i", "leave",
    # --- nonsense, which must never crash or go silent --------------------
    "flurble the wibbet", "", "go", "pet the", "care for", "   ",
    "look at look at look at",
]


def play():
    """Run the whole session against a brand-new park; yield (command, reply)."""
    import tff_play
    save = _sandbox.save_path("recorded_session.json")
    for index, cmd in enumerate(SESSION):
        random.seed(SEED + index)
        try:
            reply = tff_play.command(save, cmd, who="tester")
        except Exception as exc:                        # noqa: BLE001
            # A raise is a RESULT here, recorded like any other. `command()` is
            # supposed never to raise (dev/fumble_smoke.py holds that line), so
            # if one ever appears in the transcript the diff will show it in
            # full rather than the run dying at the first bad turn.
            reply = "!! RAISED %s: %s" % (type(exc).__name__, exc)
        yield cmd, reply


# The clock, and the only two things in 87 turns that a re-run can legitimately
# change. MEASURED, not assumed: the session was recorded and replayed five
# times against unchanged code, and 1-2 replies differed each time. Every one
# of them was the same shape.
#
#   "Age: 3 seconds"  ->  "Age: 2 seconds"
#       How long the TEST took, printed as a creature's age. Pure machine speed.
#
#   "in 23 hours 59 minutes"
#       A countdown, stamped at adopt time. Stable in all five runs, but it sits
#       one second away from a minute boundary and will eventually tick on a
#       loaded machine. Blurred pre-emptively rather than left as a flake that
#       fires in six months and looks exactly like a real change.
#
# WHAT THIS COSTS, EXACTLY -- so it isn't discovered later:
#   * a sub-minute age changing by a few seconds is invisible. That is the
#     quantity that isn't stable in the first place;
#   * the MINUTES of a countdown are invisible; the HOURS are not. A species'
#     breeding age going 24h -> 12h still shows. A change of under an hour
#     doesn't.
# Everything else -- every word, every name, every number that isn't one of
# these two -- is compared exactly. The raw text stays in the transcript, so
# what Moss READS is what the park really said; only the COMPARISON blurs.
#
# If a very slow run ever flags the HOURS, the answer is to run it again, not
# to re-record. Re-recording a flake bakes the flake in.
_BLUR = (
    # Any age under an hour, in every form the duration formatter can produce
    # ("40 seconds", "1 minute 5 seconds", "2 minutes"). The first version of
    # this matched only seconds, which would have sailed straight past a run
    # slow enough to cross a minute -- a flake that surfaces months later and
    # looks exactly like a real change. An "age" in this session is never a
    # game quantity; it is only ever how long the test took. An age in HOURS or
    # DAYS is a real quantity and is still compared exactly.
    (re.compile(r"\bAge: (?:\d+ minutes? )?\d+ seconds?|\bAge: \d+ minutes?"),
     "Age: <under an hour>"),
    (re.compile(r"\b(\d+ hours) \d+ minutes\b"), r"\1 <and minutes>"),
)


def settle(text):
    """Blur only the two clock readings above; leave every other word alone."""
    for pattern, repl in _BLUR:
        text = pattern.sub(repl, text)
    return text


def render(pairs):
    """The transcript, as a person reads it: a command, then what the park said."""
    out = ["# A recorded session -- what the park says, playing a whole game.",
           "#",
           "# This is the only test file in this project that isn't Python.",
           "# Every '>' line is something typed; everything under it is exactly",
           "# what the park replied. If a reply here is wrong -- clumsy wording,",
           "# a word that isn't yours, something the park shouldn't say -- then",
           "# that is a real bug, whether or not any other test minds.",
           "#",
           "# Regenerate with:  python dev/recorded_session_smoke.py --record",
           "# ...then READ the diff. It is written in the park's own voice.",
           ""]
    for cmd, reply in pairs:
        out.append("> " + cmd)
        out.append(reply.rstrip("\n") if reply else "(the park said nothing)")
        out.append("")
    return "\n".join(out) + "\n"


def parse(text):
    """Read a transcript back into [(command, reply)]."""
    pairs, cmd, buf = [], None, []
    for line in text.splitlines():
        if line.startswith("#") and cmd is None:
            continue
        if line.startswith("> "):
            if cmd is not None:
                pairs.append((cmd, "\n".join(buf).strip("\n")))
            cmd, buf = line[2:], []
        elif cmd is not None:
            buf.append(line)
    if cmd is not None:
        pairs.append((cmd, "\n".join(buf).strip("\n")))
    return [(c, r) for c, r in pairs]


def main():
    recording = "--record" in sys.argv
    pairs = list(play())

    if recording:
        TRANSCRIPT.write_text(render(pairs), encoding="utf-8")
        print("Recorded %d turns to %s" % (len(pairs), TRANSCRIPT.name))
        print("Now READ the diff -- it is the park's own words, not code.")
        return 0

    if not TRANSCRIPT.exists():
        print("No transcript yet. Run with --record first.")
        return 1

    want = parse(TRANSCRIPT.read_text(encoding="utf-8"))
    got = [(c, (r or "(the park said nothing)").rstrip("\n")) for c, r in pairs]

    if [c for c, _ in want] != [c for c, _ in got]:
        print("The recorded session and SESSION no longer agree on the commands.")
        print("Re-record, and read the diff.")
        return 1

    changed = []
    for (cmd, old), (_c, new) in zip(want, got):
        if settle(old.strip()) != settle(new.strip()):
            changed.append((cmd, old, new))

    print("Recorded session -- %d turns replayed against a brand-new park.\n"
          % len(got))
    if not changed:
        print("  PASS  every one of the %d replies is word for word what it was."
              % len(got))
        print("\nThe park played a whole game and said exactly what it said "
              "last time.")
        return 0

    # WHOLE replies, both versions, never a fragment. The point of this file.
    print("  %d of %d replies changed.\n" % (len(changed), len(got)))
    for cmd, old, new in changed:
        print("=" * 70)
        print("> " + cmd)
        print("\n  -- it used to say --")
        for line in old.splitlines() or [""]:
            print("  | " + line)
        print("\n  -- it now says --")
        for line in new.splitlines() or [""]:
            print("  | " + line)
        print()
    print("=" * 70)
    print("Read those. If every change is one you MEANT, re-record:")
    print("    python dev/recorded_session_smoke.py --record")
    print("If any of them is a surprise, that is the bug.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
