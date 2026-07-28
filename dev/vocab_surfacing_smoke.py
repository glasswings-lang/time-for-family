"""vocab_surfacing_smoke - the guard that stops player words getting trapped in code.

The rule (Rozaya's, non-negotiable): every word a player TYPES lives in an
editable park_words/*.txt file, not a frozenset in the source -- because the
person adapting the game (for a dyslexic five-year-old, say) is a non-coder and
must be able to reword any command without opening a .py file.

This test enumerates every player-input word-set in tff_play.py and pins its
status. It exists because the rule kept getting dropped session after session:
hardcoding a frozenset is the path of least resistance, and nothing stopped it.
Now something does.

It fails when:
  * a NEW player-vocab set appears that isn't registered here (surface it, or
    declare it), OR
  * the hardcoded-backlog count GOES UP (the ratchet -- you may shrink the debt
    by surfacing a set, never grow it), OR
  * the registry lists a set that no longer exists (keep it honest).

As a set gets surfaced into park_words, move it from TODO_SURFACE to SURFACED
and drop MAX_TODO by one. The backlog can only go down.

Run from project root:   python dev/vocab_surfacing_smoke.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "tff_play.py").read_text(encoding="utf-8")

# Any assignment whose name ends in one of these suffixes is treated as a
# player-input vocabulary set and MUST be accounted for below.
_SUFFIXES = ("WORDS", "VERBS", "MARKERS", "PHRASES", "QUERIES", "LEADS",
             "QUALIFIERS", "STEMS", "FRONT", "MID", "DETERMINERS", "FORMS",
             "REWRITES", "TOKENS", "TARGETS")
_PAT = re.compile(
    r"^(_[A-Z0-9_]+(?:" + "|".join(_SUFFIXES) + r")) *= *(?:frozenset\(|\()",
    re.MULTILINE)

# --- the registry: every player-input set, and where its words live -----------
# SURFACED   = seeded into a park_words/*.txt file, file wins (a non-coder can
#              edit it). These are the good ones.
# TODO_SURFACE = still a hardcoded frozenset. Player words trapped in code.
#              THIS IS THE DEBT. Shrink it; never grow it.
# INTERNAL   = not a player-typed word list (a derived aggregate or a fixed
#              grammar frame around a surfaced set). Exempt, with a reason.

SURFACED = {
    # the core action verbs -- derived from tff_vocab.VERB_GROUPS, seeded into
    # park_words/actions.txt as real editable lines (add / 'word = off' /
    # translate). Surfaced 2026-07-25.
    "_LOOK_VERBS", "_MOVE_VERBS", "_GO_VERBS", "_LEAVE_VERBS",
    "_CARE_VERBS", "_AFFECTION_CARE_VERBS", "_METER_CARE_VERBS",
    "_ADOPT_VERBS", "_DIG_VERBS", "_BUILD_VERBS", "_BREED_VERBS",
    "_RENAME_VERBS", "_EXPAND_VERBS", "_LIST_VERBS", "_CONVERT_VERBS",
    "_EDIT_VERBS", "_CHANGE_VERBS", "_AUTOBREED_VERBS", "_TIDY_VERBS",
    "_HELP_VERBS",
    # looking / going / creation leads -- surfaced 2026-07-26 into
    # park_words/looking.txt, going.txt, and create.txt ('word = start').
    "_PARK_VIEW_WORDS", "_HERE_VIEW_WORDS", "_WHERE_QUERIES",
    "_MOVE_IN_PHRASES", "_MOVE_OUT_PHRASES",
    "_DEFAULT_EVERYONE_WORDS", "_DEFAULT_NEWCOMER_WORDS",
    "_DEFAULT_EVERYWHERE_WORDS", "_DEFAULT_LIVING_WORDS",
    # compass words -- seeded into park_words/directions.txt, file wins. Born
    # surfaced, never a hardcoded set. Surfaced 2026-07-28.
    "_DEFAULT_DIRECTION_WORDS",
    "_DEFAULT_PHRASING_REWRITES", "_DEFAULT_COLLECTIVE_DETERMINERS",
    "_DEFAULT_GROUP_FILLER_WORDS", "_DEFAULT_CARE_SYNONYM_FORMS",
    "_DEFAULT_ADOPT_SYNONYM_FORMS", "_DEFAULT_TIDY_SYNONYM_FORMS",
    "_DEFAULT_POLITE_LEADS", "_DEFAULT_SPECIES_SKIP_WORDS",
    "_DEFAULT_SPECIES_ABORT_WORDS", "_DEFAULT_SPECIES_BACK_WORDS",
    "_DEFAULT_SPECIES_REVIEW_WORDS", "_DEFAULT_SPECIES_NONE_WORDS",
}

TODO_SURFACE = {
    # looking / going / creation-lead words -- SURFACED 2026-07-26 into
    # park_words/looking.txt, going.txt, and 'word = start' lines in create.txt.
    # (_PARK_VIEW_WORDS, _HERE_VIEW_WORDS, _WHERE_QUERIES, _MOVE_IN_PHRASES,
    #  _MOVE_OUT_PHRASES are now derived from tff_vocab; the creation leads
    #  live there outright.)
    # places (village/den/park) -- SURFACED 2026-07-25 into park_words/places.txt
    # via _load_place_words; the frozensets are gone. The bug that started this.
    # the core action verbs -- SURFACED 2026-07-25. The words live in
    # tff_vocab.VERB_GROUPS and are seeded into park_words/actions.txt as real
    # editable lines ('examine = look'), where they can be added to, turned off
    # ('x = off') or translated. The frozensets below are now derived from that
    # single source, so they hold no words of their own. "The scandal" is over.
    # grammar frames -- the SHAPE around a surfaced word list, not words a
    # player picks. Judgement call before moving these; some belong to the
    # parser (tff_vocab.LEADING_NOISE) rather than a park_words file.
    "_KIND_MARKERS",        # ' new ', ' kind of ', ' type of '
    "_ROOM_QUALIFIERS",     # leading 'the indoor room ' peeled off a room name
    "_LIVING_FRONT",        # 'let/allow/permit' frame around living.txt
    "_LIVING_MID",          # 'live/belong/stay' frame around living.txt
}

INTERNAL = {
    # aggregate of the verb sets, built in code, never typed as a unit
    "_KNOWN_VERB_TOKENS",
    # derived from the surfaced view vocabulary
    "_VALID_VIEW_TARGETS",
    # NOT player words at all: these match the game's OWN replies ("I don't
    # know", "did you mean") so it can tell a refusal from something that
    # actually happened. Nobody types them, so surfacing them would be
    # meaningless. (They ARE coupled to the shipped wording -- reword those
    # lines heavily in announcements.txt and the detection could stop matching.
    # A real fragility, but a different problem from words trapped in code.)
    "_NONACTION_STEMS",
}

# The ratchet -- a hardcoded LITERAL, not len(TODO_SURFACE) (that would let the
# backlog grow freely). This is the current count of trapped sets. Lower it by
# one each time you surface a set; a change that RAISES it fails on purpose, so
# a new hardcoded frozenset can't slip in registered-as-todo without a reviewer
# seeing this number go up. Started at 34; places surfaced -> 31; the 20 core
# action-verb sets surfaced (tff_vocab.VERB_GROUPS + editable actions.txt) -> 11;
# looking/going/creation-lead words surfaced and _NONACTION_STEMS reclassified as
# INTERNAL (it matches the game's own replies, not player input) -> 4.
# What's left is grammar FRAMES, not word choices -- moving those is a design
# judgement, not a straight surfacing.
MAX_TODO = 4

_fail = []


def check(cond, msg):
    print(("  PASS  " if cond else "  FAIL  ") + msg)
    if not cond:
        _fail.append(msg)


def main():
    found = set(_PAT.findall(SRC))
    registered = SURFACED | TODO_SURFACE | INTERNAL

    unregistered = found - registered
    check(not unregistered,
          "every player-vocab set is registered "
          + (f"-- UNREGISTERED: {sorted(unregistered)} "
             "(surface it into park_words, or add it to the registry in "
             "dev/vocab_surfacing_smoke.py)" if unregistered else ""))

    stale = registered - found
    check(not stale,
          "registry has no ghosts "
          + (f"-- these are registered but gone from the source: {sorted(stale)}"
             if stale else ""))

    todo_now = len(TODO_SURFACE & found)
    check(todo_now <= MAX_TODO,
          f"hardcoded backlog did not grow ({todo_now} <= {MAX_TODO})")

    print()
    print(f"  surfaced (editable in park_words): {len(SURFACED & found)}")
    print(f"  INTERNAL (exempt, derived/frame):  {len(INTERNAL & found)}")
    print(f"  TODO -- trapped in code:           {todo_now}")
    print("  the backlog, worst-first (the verbs a kid types are top):")
    for name in sorted(TODO_SURFACE & found):
        print(f"      {name}")

    print()
    if _fail:
        print(f"FAILED: {len(_fail)} check(s)")
        sys.exit(1)
    print("ALL PASS -- no player word is trapped in code without a paper trail.")


if __name__ == "__main__":
    main()
