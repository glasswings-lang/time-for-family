"""A recorded session -- the park plays a whole game, and says the same things.

WHY THIS EXISTS, AND WHY IT IS DIFFERENT FROM EVERY OTHER SMOKE
---------------------------------------------------------------
The keeper, 2026-08-26, on the 119 smokes that existed before this one:

    "It feels like a bunch of tests held together on isolated conditions that
     never seem to connect up to each other... you hold up a bunch of those
     scopes and you think, well, this looks okay from all these different
     angles. It's like taking an X-ray."

They are right, and this file is the answer to it. Every other smoke asks ONE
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

THE TRANSCRIPT IS A FILE THE KEEPER CAN READ
-------------------------------------------
`dev/recorded_session.txt` is plain English: a command, then exactly what the
park replied. It is the ONLY test artifact in this project that is not Python.
They can open it and say "no, it shouldn't say that" -- and be right, because
they are their words and it is their game. When a change is deliberate, re-record
and the git diff shows what changed **in the park's own voice**, which is a
review they can actually do.

NOTHING IS BLURRED. THE PARK IS HANDED A CLOCK INSTEAD.
-------------------------------------------------------
The first version of this file let the park read the real clock and then
fuzzed the two readings that wobbled -- a sub-hour age, a countdown's minutes
-- so the comparison would settle. The keeper put their finger straight through it:

    "those things seem like they might cause problems, say, if we tweak time
     later and it's like 'It's fine!' when it isn't"

They are right, and it was the worst possible thing to fuzz. This park's whole
design is "all time is real time, no game-days"; a countdown quietly losing
twenty minutes is exactly the sort of change nobody would spot by eye, and the
fuzz would have waved it through green. So the clock is CONTROLLED instead of
the answers being squinted at: a fixed starting moment, one second per turn,
identical on every machine in every year. Every number is now compared exactly,
and a one-minute change anywhere in the game shows up.

WHAT IT CANNOT DO -- say this out loud rather than let it be discovered
-----------------------------------------------------------------------
It cannot tell RIGHT from WRONG. It only says CHANGED. For a refactor, where
nothing is supposed to change, that is exactly the right instrument and it is
strictly better than the narrow smokes. For a new feature it will go red on
purpose, and the job is then to read the diff and decide the change is the one
you wanted -- not to re-record until it goes quiet.

And when it does go red it prints the WHOLE reply, both versions, never a
matched fragment. The keeper again, on why:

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


# The clock the park sees while this session runs.
#
# WHY, and it matters more than it looks. The first version of this file let
# the park read the REAL clock, and then blurred the two readings that wobbled
# (a sub-hour age, a countdown's minutes) so the comparison would settle. That
# worked, and the keeper put their finger straight through it:
#
#     "those things seem like they might cause problems, say, if we tweak time
#      later and it's like 'It's fine!' when it isn't"
#
# Exactly right. Blurring a number means never noticing when that number
# changes. A countdown shortening by twenty minutes, or a re-worded short age,
# would have sailed through green -- and TIME IS THE THING this park is built
# on ("all time is real time, no game-days"). Blurring it is the last thing
# that should be blurred.
#
# So: hand the park a clock instead of squinting at the answers. It starts at a
# fixed moment and moves one second per turn, the same on every machine, in
# every year. Nothing is blurred any more. Every number is compared exactly,
# and a change of one minute anywhere in the game now shows up.
#
# Every module reads the clock through `time.time()` -- 29 call sites, no
# single helper to swap -- so the module's own function is replaced for the
# length of the run and put back afterwards. Contained to this process; the
# sandbox already keeps it away from any real park.
CLOCK_START = 1750000000.0        # a fixed moment, chosen once, meaning nothing
CLOCK_STEP = 1.0                  # one second per turn


def play():
    """Run the whole session against a brand-new park; yield (command, reply)."""
    import time
    real_time = time.time
    real_localtime = time.localtime
    clock = {"now": CLOCK_START}
    time.time = lambda: clock["now"]
    # ...and the LOCAL clock too, from 2026-09-07, when the park learned what
    # part of the day it is. `time_of_day` turns the fixed moment above into an
    # hour through `time.localtime`, so without this the transcript would say
    # "afternoon" in one timezone and "evening" in another -- the one way a
    # session pinned to a fixed instant could still differ between machines,
    # and it would arrive silently the first time a re-record happened to pick
    # the ambient line with [time] in it. gmtime pins it: CLOCK_START is
    # afternoon, everywhere, always. Same reasoning as the clock itself -- hand
    # the park a fixed answer rather than squint at a wobbly one.
    real_gmtime = time.gmtime
    time.localtime = lambda *a: real_gmtime(*(a or (clock["now"],)))
    try:
        yield from _play_on(clock)
    finally:
        time.time = real_time
        time.localtime = real_localtime


def _play_on(clock):
    import tff_play
    save = _sandbox.save_path("recorded_session.json")
    for index, cmd in enumerate(SESSION):
        random.seed(SEED + index)
        clock["now"] = CLOCK_START + index * CLOCK_STEP
        try:
            reply = tff_play.command(save, cmd, who="tester")
        except Exception as exc:                        # noqa: BLE001
            # A raise is a RESULT here, recorded like any other. `command()` is
            # supposed never to raise (dev/fumble_smoke.py holds that line), so
            # if one ever appears in the transcript the diff will show it in
            # full rather than the run dying at the first bad turn.
            reply = "!! RAISED %s: %s" % (type(exc).__name__, exc)
        yield cmd, reply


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
        if old.strip() != new.strip():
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
