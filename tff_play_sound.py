"""Sound -- picking the cue that goes with a reply.

WHAT KIND OF MARBLE THIS IS
---------------------------
One question: given what the park just said, which sound (if any) belongs with
it? `_reply_is_nonaction` is the half that matters -- a refusal, a question or
a did-you-mean must NOT get the cheerful cue for the thing you were trying to
do. A sound that says "done!" over the words "I couldn't find that" is worse
than silence, and on a screen reader it is worse again: the cue arrives before
the sentence does.

The smallest module in the project after switches, and it is its own module
rather than folded into the dispatcher for the ordinary reason: it is a
complete idea, it answers one question, and nothing else needs to know how it
decides.

It reached up for the verb-group frozensets, which is the only thing that kept
it in `tff_play` -- and those moved onto the floor rather than being split, see
the note at the end of `tff_play_core`. Zero reaches now.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

from tff_play_core import *          # noqa: F401,F403
import tff_play_core

__all__ = ["sound_cue_for", "_reply_is_nonaction", "_outcome"]


# --- the outcome cues, by NAME as well as by wording -----------------------
#
# `_reply_is_nonaction` below has always asked which MESSAGES were sent this
# turn before falling back to reading English. The cues in `sound_cue_for` did
# not: they read the reply and nothing else. So rewording "Welcomed {names}..."
# or "going to have babies" in announcements.txt silently changed which sound
# played -- or stopped one playing at all -- and nothing anywhere said why.
# That is the same hazard `refusals-by-name-not-by-wording.md` was written
# about, in the half of this file nobody swept.
#
# Same shape as _NONACTION_STEMS: the stems are read ONCE, from the wording in
# the code, to work out which keys mean which outcome. After that the answer
# travels with the key and survives any amount of rewriting. The wording match
# stays as a second pass, for a park whose messages predate the keys and for
# feed text arriving from another player.
_WELCOME_STEMS = ("welcomed", "home from the moment")
_ARRIVAL_STEMS = ("waiting at", "waiting for a room")
# NOT the bare word "expecting": `no_pairs_expecting` is "No pairs are
# expecting right now", and matching it fired the babies-are-coming chime over
# an empty list. A cue that contradicts the sentence is exactly what this
# module's own docstring calls worse than silence, and worse again on a screen
# reader, where the cue lands before the words do.
_EXPECTING_STEMS = ("going to have babies", "expecting babies",
                    "due any moment")
_BREED_FAIL_STEMS = ("didn't conceive", "resting after", "still bonding",
                     "still growing", "too young", "past breeding age",
                     "too old", "no breeding pair", "too low to breed",
                     "needs caring for")
_PET_STEMS = ("settles under your hand",)
_CARE_STEMS = ("cared for", "topped up", "refilled all care meters",
               "refilled all the care meters")

_WELCOME_KEYS = keys_saying(_WELCOME_STEMS)
_ARRIVAL_KEYS = keys_saying(_ARRIVAL_STEMS)
_EXPECTING_KEYS = keys_saying(_EXPECTING_STEMS)
_BREED_FAIL_KEYS = keys_saying(_BREED_FAIL_STEMS)
_PET_KEYS = keys_saying(_PET_STEMS)
_CARE_KEYS = keys_saying(_CARE_STEMS)


def _outcome(rl, keys, stems):
    """Did this turn produce this outcome? By key first, wording second."""
    return turn_said_any(keys) or any(stem in rl for stem in stems)


def _reply_is_nonaction(reply_lower):
    """True when the reply is a fumble / prompt / refusal -- i.e. nothing in the
    park actually changed. Used to keep a success sound from playing over a
    'I couldn't find that' when the command VERB alone would have triggered one.

    Asks which messages were SENT this turn first; the wording match stays as a
    second pass, because a handful of refusals are still plain strings in the
    code rather than lines in the words file -- and a string in the code can't
    be reworded, so reading it is safe."""
    if turn_said_any(_NONACTION_KEYS):
        return True
    rl = (reply_lower or "").lstrip()
    return any(stem in rl for stem in _NONACTION_STEMS)


def sound_cue_for(command, reply):
    """Name the sound a command's OUTCOME should play (matching a file in
    assets/sounds/), or None for a quiet action. The play layer is headless --
    it never plays sound itself; it just NAMES the cue, so a front-end with
    audio (the console, an audio port) plays the right one. Used both for a
    player's own move and for another player's / an AI's move arriving in the
    feed (pass command="" and the feed text as reply -- it reads the '> line').

    Outcome-driven (reads the reply) so a breed that failed sounds different
    from one that made a litter, with the command verb as a tie-breaker."""
    reply = reply or ""
    rl = reply.lower()
    src = (command or "").strip()
    if not src:                       # feed text -> pull the '> command' line
        for line in reply.splitlines():
            if line.strip().startswith(">"):
                src = line.strip().lstrip("> ").strip()
                break
    verb = src.split(None, 1)[0].lower().strip(".,!?") if src else ""

    # Looking / listing is passive -- no sound (the desktop doesn't chime on a
    # look either). Feed entries are never pure looks (the server filters them).
    if verb in _LOOK_VERBS or verb in _LIST_VERBS:
        return None

    # NOTHING HAPPENED -> no success cue, before any keyword match. A fumble
    # reply QUOTES THE PLAYER'S WORD back ("I don't know 'expecting' yet"), so
    # every keyword test below would otherwise match on the player's own input:
    # `pet expecting` played the pending-litter chime over an error message.
    # The verb-driven cues at the bottom already guarded on this; the keyword
    # ones above them did not, which is the whole bug.
    if _reply_is_nonaction(rl):
        return None

    # A new litter / conception is the big happy beat.
    if any(k in rl for k in ("litter arrived", "a litter of", "new litters in",
                             "conceived", "babies are on the way",
                             "new baby", "new babies")):
        return "breed_success"
    # A breed that couldn't happen (resting, too young/old, low care, no pair).
    if verb in _BREED_VERBS or "breed" in rl:
        if _outcome(rl, _BREED_FAIL_KEYS, _BREED_FAIL_STEMS):
            return "breed_fail"
    # Overflow young waiting at the den — a gentle arrival.
    if _outcome(rl, _ARRIVAL_KEYS, _ARRIVAL_STEMS):
        return "arrival"
    # Adoption / welcome.
    if _outcome(rl, _WELCOME_KEYS, _WELCOME_STEMS):
        return "welcome"
    # The expecting view / a pending-litter summary.
    if _outcome(rl, _EXPECTING_KEYS, _EXPECTING_STEMS):
        return "expecting_summary"
    # Affection vs meters, by the verb the player used -- BUT the verb alone is
    # not proof anything happened. 'refill all meaters' (a typo) comes back
    # "I couldn't find a meter called 'meaters'", yet the verb is 'refill', so
    # the care chime used to fire over a pure miss. Only let the VERB trigger a
    # success cue when the reply isn't a fumble; a positive outcome PHRASE
    # ("settles under your hand", "topped up") still speaks for itself.
    # (breed_fail above is a deliberate "it didn't work" sound and is handled
    # by its own phrases before we get here -- this guard is success cues only.)
    positive_pet = _outcome(rl, _PET_KEYS, _PET_STEMS)
    positive_care = _outcome(rl, _CARE_KEYS, _CARE_STEMS)
    acted = not _reply_is_nonaction(rl)
    if positive_pet or (verb in _AFFECTION_CARE_VERBS and acted):
        return "pet"
    if positive_care or (verb in _CARE_VERBS and acted):
        return "care"
    return None
