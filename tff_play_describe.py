"""How the park describes a creature, in one line.

The bucket under both looking and caring. `_describe_creature` is the line you
see in a room list, in `look at <name>`, in a group listing, and in the needs
report -- four different places, in three different verb buckets. So by the
rule the rest of this refactor runs on, it belongs UNDERNEATH all of them
rather than inside whichever one happened to ask for it first.

Small on purpose. It is not "the looking bucket" -- looking is a much bigger
thing and is still to come. This is one sentence about one creature: their
name, their mood, how grown they are, how much they are fussed over, and how
long until they can pair. The three helpers with it are the pieces of that
sentence, and none of them is used anywhere else.

Reaches back into nothing.
"""

import tff_engine
# The content shelf, bound by NAME: the SAME dict every module holds, so a
# `reload` that refills it in place is visible here too. Binding a shelf is
# safe; REBINDING one with `=` is what this codebase forbids.
from tff_engine import SPECIES_DATA
from tff_play_core import (_an, _bondw, _mood_word, _say, _species_word,
                           _stage_word)

__all__ = ["_describe_creature", "_colours", "born_with", "_sex_word", "_breed_tag", "_fuss_phrase",
           "_meet_line"]


def _sex_word(cat, species_id):
    spec = (SPECIES_DATA.get(species_id) or {}).get("spec", {})
    if cat.get("sex") == "F":
        return spec.get("sex_label_female", "female")
    return spec.get("sex_label_male", "male")


def _breed_tag(cat):
    """A compact breeding-status suffix for a creature listing, so a room view
    tells you at a glance who can start a family and who can't -- yet or any
    more. The detailed `look at <one>` view carries the fuller status line; this
    is the one-liner version. Breeding-age adults get no tag (it's implied)."""
    if not tff_engine.ever_breeds(cat):
        return ""
    if not tff_engine.is_mature(cat):
        # Human-readable ("1 day 2 hours"), not "1560 minutes" -- no mental
        # division to know what it means.
        return _say("breed_tag_soon", ", can breed in {when}",
                    when=tff_engine.format_age_for_list(
                        tff_engine.time_until_mature(cat),
                        under_minute_label="under a minute"))
    if tff_engine.is_elder(cat):
        return _say("breed_tag_too_old", ", too old to breed")
    return ""


def _fuss_phrase(pct):
    """How the ebbing attention number is said out loud.

    It used to read "care 0%", and that is a sentence about the KEEPER. The keeper
    read it exactly as written -- "it says care is 0 percent for them, but
    that's not true, I care about them a lot, I pet them and stuff" -- and it
    is hard to think of a crueller thing for a park to say to someone who
    loves its animals and cannot have real pets.

    The number is how recently they've been fussed over. It ebbs by design, it
    is meant to be topped up, and it says nothing whatever about how much
    anyone cares. So it's worded as what it is. The thing that really does
    measure the keeper -- the bond -- never goes down at all (see
    tff_engine.raise_bond: monotonic on purpose), and being away can't touch
    it."""
    if pct <= 0:
        return _say("fuss_none", "due a cuddle")
    return _say("fuss_some", "cuddles {pct}%", pct=pct)


def _describe_creature(cat, tag=True, room=None):
    sid = cat.get("species", "cat")
    name = cat.get("name", "(unnamed)")
    # Their age in the hours the PLAYER lives in, not the scaled ones the
    # lifecycle thresholds are written in -- see cat_age_real_seconds. Every
    # other duration in this line's neighbourhood is wall-clock; this one used
    # to be the odd one out, silently divided by the park's pace.
    age = tff_engine.format_age_for_list(tff_engine.cat_age_real_seconds(cat))
    age_phrase = age if age == "newborn" else _say("creature_age_old",
                                                   "{age} old", age=age)
    # Show affection as a number, not just the mood word: it makes progress
    # legible (so a carer knows to keep going) and gives the lonely ones a
    # visible signal that pulls attention back to whoever's lowest.
    # This percentage is CARE -- shared upkeep that ebbs, like a water bowl.
    # It is deliberately no longer called affection: one number used to do both
    # jobs, and wearing the language of love while behaving like a chore is
    # what made a park left overnight read as a wall of neglect. The
    # RELATIONSHIP is the bond, per keeper, permanent, and shown as a word.
    pct = round(cat.get("affection", 0.5) * 100)
    # The most-printed line in the game, and until now the frame around it was
    # the one part you couldn't touch: every word inside came from a file, and
    # the shape holding them together was English in Python. {a} is worked out
    # from whatever the mood word turns out to be -- it used to be a flat 'a',
    # so a mood beginning with a vowel read "a anxious cat".
    mood, stage, kind = _mood_word(cat, room), _stage_word(cat), _species_word(sid)
    if stage.lower() == kind:       # a moth's last stage is 'moth'
        stage = ""
    return " ".join(_say(
        "creature_line",
        "{name} - {a} {mood} {stage} {sex} {kind} ({age}), {fuss}{tag}",
        name=name, a=_an(mood), mood=mood, stage=stage,
        sex=_sex_word(cat, sid), kind=kind, age=age_phrase,
        fuss=_fuss_phrase(pct), tag=(_breed_tag(cat) if tag else "")).split())


# ----- and one newborn, introduced ------------------------------------- #
# Wanted by breeding (a birth) and by the shared news feed, so it belongs
# under both. Same job as the line above it: one sentence about one
# creature -- and it already leans on _sex_word next door.

def _colours(cat):
    """'grey and white', 'black', or "" for an animal with no colours."""
    return " and ".join(dict.fromkeys(
        str(c) for c in cat.get("colors") or [] if c))


def born_with(cat):
    """', born with cloudy eyes', for telling a birth, or ""."""
    return (_say("meet_line_disability", ", born with {what}",
                 what=cat["disability"].rstrip("."))
            if cat.get("disability") else "")


def _meet_line(cat):
    """One newborn, introduced: name, colouring and sex, and the personality
    line the game already rolled for them.

    A birth used to report a COUNT and send you away to go looking ("3 new
    babies. Look at the park to meet them."), which is a strange way to be
    told someone has been born -- especially read aloud, where "go and look"
    means retyping a command and hunting a list. Everything here was already
    on the creature the moment it existed; none of it was ever shown.
    """
    sid = cat.get("species", "")
    name = cat.get("name", "someone")
    col = _colours(cat)
    try:
        sexw = _sex_word(cat, sid)
    except Exception:
        sexw = ""
    who = " ".join(w for w in (col, sexw) if w).strip()
    line = (_say("meet_line", "{name} - {a} {who}", name=name, a=_an(who),
                 who=who) if who else name) + born_with(cat)
    desc = (cat.get("description") or "").strip()
    if not desc:
        return line
    return _say("meet_line_with_personality", "{line}, {personality}",
                line=line, personality=desc[0].lower() + desc[1:])
