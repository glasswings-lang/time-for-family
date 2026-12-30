"""tff_play_authoring - making and changing content by being asked questions.

The four walkthroughs -- describe a critter, edit a critter, make a room type,
edit a room -- plus the "make a thing" front door that starts them and the
escape machinery that lets you walk out of one mid-question. Split out of
`tff_play` on 2026-08-22, when that file had grown to 14,160 lines: past the
12,422 that triggered its own first split on 2026-08-04, seventeen days after
that split had finished.

**Why it matters, and it is not tidiness.** On the day the size was measured,
a single name-matching fault turned out to exist in three separate places --
three copies of the same one-line test -- and fixing two of them looked
exactly like fixing none. A file nobody can hold in their head defeats the one
thing keeping this project honest, which is a person being able to see the
whole of a rule at once.

WHAT DID NOT MOVE, AND WHY
--------------------------
`_paginate`, `_normalize_input`, `mute`, `_load` / `_save` and the turn
machinery all stayed out of this module, even though several sit in the middle
of the region it was cut from. Selecting by SUBJECT rather than by line range
is what kept them out -- a line-range cut would have dragged them across
without anyone noticing.

**Corrected 2026-08-26.** This paragraph used to name `set_player_state` /
`get_player_state` as having "stayed in `tff_play`", quoting CLAUDE.md calling
`set_player_state` "the single thread that made every earlier attempt at this
cut come out tangled". The observation was right and the conclusion was half
of one: they belong to the TURN rather than to the walkthrough, and the turn
is now a place -- so they went DOWN, into `tff_play_where`, along with where
you're standing. Both are per-player state read at the start of a turn and
written at the end of it. Nothing here changed; they still arrive by injection.

`_session_key` went down with them, into `tff_play_core`. It was defined here,
which was always the wrong bucket -- "whose turn is this" is not a walkthrough
question -- and `tff_play` could only reach it because the injection at the
bottom of that file hands it back up.

HOW THIS MODULE GETS ITS NAMES  (read this before editing)
----------------------------------------------------------
It does not import `tff_play`. It cannot: `tff_play` imports it, and the
walkthroughs genuinely need to call back into the ordinary turn (`command`,
`_load`, `_save`, `look`). That is a real cycle, not an accident of layout --
answering a question can end a session and run a command.

So the names are INJECTED. At the very end of its module body, once everything
is defined, `tff_play` copies its globals into this module and copies this
module's names back into its own. That is the same shelf pattern the wx
modules use (see the Layout section of CLAUDE.md), and it has the property
that matters: **no call site changed, in either direction.** Every function
here refers to `_load` / `_say` / `command` exactly as it did when it lived
next door.

Three consequences, all load-bearing:

1. **Importing this module on its own gives you a module that cannot run.**
   Its functions reference names that only arrive by injection. `__bound__`
   below says whether that has happened. Import `tff_play`; never this alone.
2. **Never rebind a shared name with `=`; mutate it** -- the standing rule of
   this codebase, and injection is why. The copy is by value. A dict or list
   mutated in place is the SAME object on both sides; one reassigned with `=`
   silently forks, and the two halves drift with no error anywhere. Checked
   before the split: the only names `tff_play` rebinds at runtime are
   `_LOAD_DEPTH` and `_SESSION_DEFAULTS`, and neither crosses this line.
3. **`__all__` is deliberately absent, unlike `tff_play_core`.** That module
   is pulled in with `import *`, which skips the single-underscore names that
   are nearly all of it -- so it needs the list, and losing it once broke 39
   of 57 smokes. Nothing here is imported that way: the injection copies
   `vars()` explicitly, underscores and all. Adding an `__all__` here would
   do nothing, which is worse than useless -- it would look like it did.
"""

import copy
import json
import time

import tff_stages
from tff_play_core import _needs


# True once tff_play has injected its globals. Anything reading this module
# before that has imported it the wrong way round.
__bound__ = False


# Verbs / markers that mark "bring a NEW one into being" (vs care/adopt). 'build'
# is deliberately NOT a lead -- it's the plain build-a-room verb; a room type is
# only INVENTED when a 'new / kind of / type of' marker is present, so
# 'build aquatic' stays plain building while 'build a new room' opens the wizard.
# The words that BEGIN a make live in tff_vocab.CREATION_LEAD_WORDS and are
# seeded into park_words/create.txt as 'word = start' lines (that file already
# holds the NOUN of what you're making, so one file covers the whole idea).
# Everything reads them live through _creation_leads() below.
def _creation_leads():
    """The live set of words that BEGIN making something ('make', 'invent',
    "let's create"), built-ins merged with any 'word = start' lines the player
    added to park_words/create.txt. Read fresh so a hand-edit lands next turn."""
    out = set(tff_vocab.CREATION_LEAD_WORDS)
    for word, tgt in _load_create_words(include_starts=True).items():
        if tgt == "start":
            out.add(word)
    return out - _create_off_words()
def _creation_lead_alt(*extra):
    """The live creation leads as a regex alternation, longest first (so
    "let's make" is peeled before "make"). Used everywhere a lead is stripped
    off the front of a line, so a lead the player added is peeled too -- three
    places used to carry their own hard-coded copy of this list."""
    words = _creation_leads() | set(extra)
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
def _peel_creation_lead(text, *extra):
    """(did a make-word start this line?, what's left after it).

    The separator must be `\\s+|$` and never `\\s*`. 'invent' is a shipped make
    word and 'inventory' is a shipped catalog word, so a stripper that accepts
    ZERO characters as a separator peels 'invent' off the front of 'inventory'
    and leaves 'ory' -- and the game then offers to teach you what an 'ory' is,
    which is the reply a player actually got. Exactly the shape of the
    politeness stripper that quietly ate the end of 'Verity'. An optional
    separator is not a boundary.

    The `startswith` gates that decided "is this a make at all" had the same
    hole, so the check and the strip are one thing now: they can't disagree
    about where the word ends, because there's only one answer.
    """
    low = (text or "").strip().lower()
    m = re.match(r"^\s*(?:please\s+)?(?:" + _creation_lead_alt(*extra)
                 + r")(?:\s+|$)", low)
    if not m:
        return False, low
    return True, low[m.end():]
# _load_create_words moved down into tff_play_core on 2026-08-31: the teaching
# bucket wanted it too, and this module cannot be imported on its own, so it
# could not be the home of anything a real bucket depends on. It arrives here
# by injection, like every other shared name.
def _create_off_words():
    """Words a player has turned OFF in create.txt.

    Separate from _load_create_words because removals also have to apply to
    the SHIPPED words, which never appear in that map -- _creation_leads
    starts from tff_vocab.CREATION_LEAD_WORDS and merges the file on top, so
    without this a 'design = off' line could only remove a word the player had
    added themselves, which is not what anyone means by turning one off.
    """
    off = set()
    live = tff_vocab.off_words(_vocab_dir())
    for word, tgt in tff_vocab.word_pairs(_vocab_create_path()):
        word, tgt = word.lower(), tgt.lower()
        if word and tgt in live:
            off.add(word)
    return off
def _creation_words():
    words = dict(_DEFAULT_CREATION_WORDS)
    words.update(_load_create_words())
    for word in _create_off_words():
        words.pop(word, None)
    return words
def _creation_markers():
    """The live 'a KIND of thing' markers -- 'new', 'kind of', 'type of' --
    built-ins merged with any 'word = marker' lines in create.txt.

    Returned BARE. Callers pad with a space either side, which is the whole
    boundary rule: ' new ' matches 'a new cat' and cannot match the middle of
    a word. Storing the padding in the file would put the guarantee in
    invisible whitespace a hand-edit would lose.
    """
    out = set(_DEFAULT_KIND_MARKERS)
    for word, tgt in _load_create_words(include_starts=True).items():
        if tgt == "marker":
            out.add(word)
    return out - _create_off_words()
def _creation_intent(text):
    """Return ('animal'|'room', seed_name) when the player is asking to invent a
    new KIND of thing, else None. Needs a creation noun (critter / room / a
    taught word) plus either a make-verb lead or a 'new / kind of' marker -- so
    ordinary play ('care for the creatures', 'build aquatic') never trips it."""
    low = " " + re.sub(r"\s+", " ", text.strip().lower()) + " "
    # Somebody doing something else that happens to have those words in it:
    # 'go to the new room' started making a kind of room called Go.
    if (not any(low.lstrip().startswith(v) for v in _creation_leads())
            and _starts_with_a_move(text)
            and tff_vocab.verb_word_map().get(low.split()[0]) != "build"):
        return None
    words = _creation_words()
    target = None
    for noun in sorted(words, key=len, reverse=True):   # 'room type' before 'room'
        if re.search(r"\b" + re.escape(noun) + r"\b", low):
            target = words[noun]
            break
    has_lead = any(low.lstrip().startswith(v) or (" " + v + " ") in low
                   for v in _creation_leads())
    has_kind = any((" %s " % k) in low for k in _creation_markers())
    if not target:
        # 'invent/design an owl' -- a make-verb + a bare noun that isn't one of
        # our creation words still means a new ANIMAL (the historical shorthand).
        if re.match(r"\s*(invent|design)\s+(a|an|the)\s+\w+", low):
            return "animal", _extract_creation_seed(text)
        return None
    if not (has_lead or has_kind):
        return None
    return target, _extract_creation_seed(text)
def _is_bare_make(text):
    """True for 'make' / 'create' / 'make a new one' -- a creation lead with NO
    noun saying WHAT to make. We answer with a guiding question instead of the
    unknown-word dump. Guarded so 'make everyone happy' (lead + real content)
    isn't hijacked -- only fires when nothing but filler follows the lead."""
    # Peel whichever lead was actually used -- built from the live word list, so
    # a lead the player added ('dream up = start') is peeled too.
    found, rest = _peel_creation_lead(text)
    if not found:
        return False
    rest = re.sub(r"\b(?:a|an|the|some|new|another|one|something|me|kind of|"
                  r"type of|sort of)\b", " ", rest)
    return not rest.strip()
def _unknown_creation_noun(text):
    """The thing they asked to make, when it isn't a word the game knows yet.

    `make a pond` used to answer "I don't know the word 'make' yet ... teach
    make = ..." -- which is false twice over. `make` IS known; it's shipped in
    park_words/create.txt and reaches every park through the top-up. The word it
    didn't recognise was 'pond'. So the reply pointed at the wrong word AND
    invited the player to teach the game a word it already had, which would have
    written a pointless line into their own vocabulary file.

    Returns the unknown noun, or None when this isn't that situation: no
    creation lead at all, a bare 'make' (handled by _is_bare_make), or a noun
    the game does know.
    """
    low = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not low:
        return None
    found, rest = _peel_creation_lead(low)
    if not found:
        return None
    if _creation_intent(text) or _is_bare_make(text):
        return None
    rest = re.sub(r"\b(?:a|an|the|some|new|another|one|me|kind of|type of|"
                  r"sort of)\b", " ", rest)
    rest = re.sub(r"\s+", " ", rest).strip(" .,!?")
    if not rest:
        return None
    # Only a NAME-shaped leftover. 'make everyone happy' is a sentence, not a
    # thing to build, and answering it with "add `everyone happy = room` to
    # create.txt" is worse than the bug being fixed. So: at most two words, and
    # none of them a word the game already uses for something else.
    parts = rest.split(" ")
    if len(parts) > 2:
        return None
    # Verbs and everyone-words, NOT species: an earlier version rejected any
    # phrase containing a species name, which threw out 'make a glimmer pool' --
    # naming a new room after the animals who'll live in it is the most natural
    # thing in the world. What marks a sentence is a verb or a collective
    # pronoun ('make everyone happy'), never a creature's name.
    try:
        known = set(tff_vocab.verb_word_map())
        # The describing/collective half of the group vocabulary -- everything
        # _group_vocabulary() knows EXCEPT the species names, which is exactly
        # the distinction that matters here.
        for group in (_sexw(), _stagew(), _moodw(), _bondw()):
            known |= {w for w in group if w}
        known |= {"everyone", "everybody", "all", "every", "each"}
    except Exception:
        known = set()
    if any(p in known for p in parts):
        return None
    return rest
def _bare_make_help():
    return ("Make what — a new animal or a new room? Say 'make a new critter' "
            "to invent an animal, or 'make a new room' to invent a room for "
            "them to live in. I'll ask a few plain questions from there.")
def _extract_creation_seed(text):
    """Pull a bare name out of the trigger ('invent an owl' -> 'owl', 'make a
    glimmer room' -> 'glimmer'). Strips make-leads, articles, kind-markers, and
    every creation noun. Empty when the player only said 'make a new room'."""
    _, low = _peel_creation_lead(text, "build")
    low = re.sub(r"\b(a|an|the|some|new|another|me|kind of|type of|sort of)\b",
                 " ", low)
    # LONGEST FIRST, and that is the whole of this function's history.
    #
    # `room type = room` has been in the shipped creation words all along, and
    # `make a room type` still answered "'Type' it is" -- naming the new room
    # type "Type". Iterating a set, `room` came out first, which left " type"
    # behind and meant `room type` could no longer match the phrase it was
    # written for. The word file was right; the reader ate it.
    #
    # Same rule as park_words/area_phrasings.txt, sorted longest-first on load
    # so `belongs in` is tried before `is in` can match inside it. Any list of
    # phrases where one is a prefix of another needs this, and a keeper who
    # adds `sea creature = animal` to create.txt would have hit it next.
    for noun in sorted(_creation_words(), key=len, reverse=True):
        low = re.sub(r"\b" + re.escape(noun) + r"\b", " ", low)
    name = " ".join(low.split()).strip(" .,!?")
    return name if 0 < len(name) <= 30 else ""
def _extract_seed_name(text):
    """Pull a name out of the trigger line if the player named the animal up
    front ('invent an owl' -> 'owl'). Empty when they only said 'make a new
    species' -- then we just ask. Guards against obvious non-names."""
    _, low = _peel_creation_lead(text)
    low = re.sub(r"\b(a|an|the|some|new|another|kind of|type of)\b", " ", low)
    for noun in ("critters", "creatures", "species", "animals",
                 "critter", "creature", "animal"):
        low = low.replace(noun, " ")
    name = " ".join(low.split()).strip(" .,!?")
    return name if 0 < len(name) <= 30 else ""
# The questions, in order. Each is (field_key, announcement_key). The prompt
# TEXT lives in the announcements store (tff_announcements DEFAULT_ANNOUNCEMENTS,
# overridable in announcements.txt) so a player can reword every question in
# plain text -- same as any other line the game speaks. `_ask_prompt` fetches
# the current wording; field_key is what the answer maps to internally.
# Anything you can change about a critter, the walkthrough must ASK about --
# otherwise a text-only player (or a kin, which has no other way in at all) is
# handed a critter with a dozen settings it was never told exist. It asked 12
# of the 24; the other 12 could only be reached afterwards by someone who
# already knew to go looking, which is nobody.
#
# Straight through, every one, rather than a short path with an optional
# "finer details" half. That was the first shape proposed and the keeper rejected
# it for the reason that matters here: a kin hearing "that's everything I need"
# takes it literally and stops, and its critters keep the defaults forever.
# `skip` and 'you pick' work on every step, so a person can still move fast --
# the difference is that nothing ever implies there is nothing more to say.
#
# Grouped one idea at a time. Reordering is SAFE: `_heal_species_step` re-points
# an in-flight session by question NAME, not by its number.
_SPECIES_QUESTIONS = [
    # --- who they are ---
    ("name", "make_species_ask_name"),
    ("about", "make_species_ask_about"),
    ("colors", "make_species_ask_colors"),
    ("description", "make_species_ask_description"),
    ("names", "make_species_ask_names"),
    ("name_style", "make_species_ask_name_style"),
    ("sex_words", "make_species_ask_sex_words"),
    # --- growing up, before what they need: a need can be one stage's ---
    ("growth_pace", "make_species_ask_growth"),
    ("stages", "make_species_ask_stages"),
    # --- where they live, and what they need ---
    ("room_type", "make_species_ask_room"),
    ("care_action", "make_species_ask_care"),
    ("needs", "make_species_ask_needs"),
    ("meter_draw", "make_species_ask_meter_draw"),
    # --- babies ---
    ("litter", "make_species_ask_litter"),
    ("babies_word", "make_species_ask_babies_word"),
    ("gestation", "make_species_ask_gestation"),
    ("breed_cooldown", "make_species_ask_breed_cooldown"),
    ("twins", "make_species_ask_twins"),
    ("birth_most", "make_species_ask_birth_most"),
    ("affection_bonus", "make_species_ask_affection_bonus"),
    ("condition_bonus", "make_species_ask_condition_bonus"),
    # --- themselves ---
    ("reactions", "make_species_ask_reactions"),
    ("disabilities", "make_species_ask_disabilities"),
    ("disability_chance", "make_species_ask_disability_chance"),
    ("disability_family", "make_species_ask_disability_family"),
]
# The questions with as many answers as you like, whose answers are lines of
# their own, and the pool each one fills.
_ASKED_FOR_ANOTHER = {"colors": "colors", "description": "descriptions",
                      "reactions": "pet_responses",
                      "disabilities": "disabilities"}


def _no_more(answer):
    """Is this the end of a question that takes as many answers as you like?"""
    plain = answer.lower().strip(" .,!?")
    return not answer or _is_skip(answer) or plain in (
        _session_words("none") | _session_words("done") | _deny_words())


def _is_there_another(keep, save_path, session, who):
    """Keep what's been said so far, and ask if there's another.

    EVERY question that can have more than one answer ends here, in both
    walkthroughs. Enter sends what you type, so "a few, one per line" can't be
    answered: the park took the first, moved on, and wrote the rest down as
    answers to whatever it asked next. It was put right for what they're born
    with and nowhere else, and the keeper, who'd asked for all of them, found
    three hellos saved as things lumes are born with (29 Dec 2026)."""
    keep(save_path, session, who)
    return _say("make_species_more_disabilities",
                "Is there another one? Say it, or say that's all.")


# The twelve questions added on 2026-08-09, and the edit-field each one fills.
# They deliberately reuse `_edit_values_for` -- the parser the `edit <critter>
# <thing>` flow already uses -- rather than growing a second copy that reads
# the same answers slightly differently. Making a critter and changing one
# afterwards now understand the same words, which is the convergence this
# project keeps asking for, and it means these arrived already tested.
_SPECIES_FINE_DETAIL_FIELDS = {
    "stages": "stages",
    "name_style": "name_generation",
    "sex_words": "sex_words",
    "needs": "needs",
    "meter_draw": "meter_draw",
    "gestation": "gestation_seconds",
    "breed_cooldown": "breed_cooldown_seconds",
    "twins": "twin_chance",
    "birth_most": "most_at_birth",
    "affection_bonus": "affection_litter_bonus",
    "condition_bonus": "condition_litter_bonus",
    "disability_chance": "disability_chance",
    "disability_family": "disability_family_mult",
    # Skipped in silence when they couldn't be read, until 28 Dec 2026.
    "care_action": "care_action_label", "growth_pace": "growth_pace",
    "litter": "litter_size", "babies_word": "babies_word",
}
def _walk_field(session):
    """The same, inside the questions about a need or a stage. 'Out' leaves a
    room, and it's what you'd say an animal is when it isn't tucked away."""
    todo = (session.get("walk") or {}).get("todo")
    return "tucked" if todo and todo[0][1] == "tucked" else "need_word"
def _species_step_field(session):
    """Which question the walkthrough is on, as its field key -- so the
    breakout check knows whether a bare verb is an answer here."""
    try:
        if session.get("walk"):
            return _walk_field(session)
        return _SPECIES_QUESTIONS[int((session or {}).get("step", 0))][0]
    except Exception:
        return None
# When the player lists disabilities but never says how often, the list would
# sit dead: disability_chance defaults to 0.0 and nothing ever rolls it. Pick a
# gentle default so what they wrote actually shows up, and SAY so afterwards.
_DEFAULT_DISABILITY_CHANCE = 0.08
# Question key -> every answer it fills, so 'back' can clear them all. One each
# left half the old answer behind: the boys' names, the biggest litter.
_SPECIES_ANSWER_KEYS = {
    "name": "name name_plural", "about": "description",
    "colors": "colors", "description": "descriptions",
    "room_type": "room_type compatible_room_types", "care_action": "care_action_label",
    "growth_pace": "growth_pace", "names": "names_female names_male",
    "litter": "min_babies max_babies",
    "babies_word": "litter_label litter_label_plural",
    "reactions": "pet_responses", "disabilities": "disabilities disability_chance",
    "name_style": "name_generation", "sex_words": "sex_label_female sex_label_male",
    "needs": "needs",
    "meter_draw": "meter_draw", "stages": "stages",
    "gestation": "gestation_seconds", "breed_cooldown": "breed_cooldown_seconds",
    "twins": "twin_chance", "birth_most": "most_at_birth",
    "affection_bonus": "affection_litter_bonus",
    "condition_bonus": "condition_litter_bonus",
    "disability_chance": "disability_chance",
    "disability_family": "disability_family_mult",
}
def _room_type_menu():
    """Friendly list of the habitats that actually exist right now."""
    try:
        names = sorted((rt.get("name") or sid).lower()
                       for sid, rt in ROOM_TYPES.items())
    except Exception:
        names = []
    if not names:
        return "nowhere yet -- make a room type first"
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]
def _species_answers_so_far(answers):
    """Plain-words recap of what the walkthrough has captured. Without this
    there was no way to SEE a wrong answer -- you found out when the critter
    came out wrong."""
    if not answers:
        return _say("blurb_nothing_yet",
                    "Nothing yet -- we're just getting started.")
    show = [
        ("name", "Called"), ("description", "What they are"),
        ("colors", "Colours"),
        ("descriptions", "They're like"), ("room_type", "They live in"),
        ("care_action_label", "You"), ("growth_pace", "They grow"),
        ("names_female", "Girl names"), ("names_male", "Boy names"),
        ("needs", "They need"), ("min_babies", "Babies at once, at least"),
        ("max_babies", "Babies at once, at most"),
        ("litter_label", "Babies come in a"), ("pet_responses", "Reactions"),
        ("disabilities", "Some are born with"),
        # The later twelve, so the recap shows everything the walkthrough asked
        # rather than only the half it used to. A recap that quietly omits a
        # field is how a wrong answer survives to the finished critter.
        ("name_generation", "Names are"), ("sex_label_female", "Females are"),
        ("sex_label_male", "Males are"), ("meter_draw", "Care they use"),
        ("stages", "Their life goes"),
        ("gestation_seconds", "Expecting for"),
        ("breed_cooldown_seconds", "Rest between litters"),
        ("twin_chance", "Chance of twins"),
        ("most_at_birth", "The most in one birth"),
        ("affection_litter_bonus", "Extra babies from love"),
        ("condition_litter_bonus", "Extra babies from good care"),
        ("disability_chance", "How often that happens"),
        ("disability_family_mult", "Times as often within a family"),
    ]
    lines = []
    for key, label in show:
        v = answers.get(key)
        if not v:
            continue
        if key == "stages":
            v = _life_words(answers)
        elif isinstance(v, list):
            v = ", ".join(x["label"] if isinstance(x, dict) else str(x) for x in v)
        elif key.endswith("_seconds"):
            v = tff_engine.format_duration_human(v)
        elif key.endswith("_chance"):
            v = "%g%%" % round(v * 100, 2)
        # Whole, however long: it may be somebody else's writing you're
        # picking up, and this is the only place to read it.
        lines.append(f"  {label}: {v}")
    if not lines:
        return _say("blurb_nothing_yet",
                    "Nothing yet -- we're just getting started.")
    return _say("walkthrough_recap",
                "Here's what we have so far:\n{answers}\n(Say 'back' to redo "
                "the last one, or 'cancel' to leave it for later.)",
                answers="\n".join(lines))
def _split_gendered_names(answer):
    """('Luna, Athena ... for girls; Barnaby ... for boys') -> (female, male).

    Returns None when the answer isn't split by gender, so the caller keeps
    the ordinary shared-pool behaviour. Handles the phrasings people (and kin)
    actually use: 'for girls'/'for females'/'girls:' on either side.
    """
    if not answer:
        return None
    # Word boundaries are load-bearing: 'females' CONTAINS 'males', and 'she'
    # contains 'he'. Without \b every half matches both genders, nothing can
    # be tagged, and the split silently gives up.
    fem = r"\b(?:girls?|females?|hens?|does|she|her)\b"
    male = r"\b(?:boys?|males?|cocks?|bucks?|he|him)\b"
    # Split into two halves on ';' or ' and ' or a newline, then work out
    # which half is which by the gender word it carries.
    parts = [p for p in re.split(r"[;\n]|(?<=[a-z])\s+and\s+(?=[A-Z])", answer)
             if p and p.strip()]
    # On its own it has to say so: 'Buck' is a name, 'Buck for boys' is both.
    if len(parts) != 2 and not (len(parts) == 1 and re.search(
            r":|\bfor\b", answer)):
        return None
    tagged = {}
    for part in parts:
        low = part.lower()
        is_f = re.search(fem, low) is not None
        is_m = re.search(male, low) is not None
        if is_f and not is_m:
            tagged["f"] = part
        elif is_m and not is_f:
            tagged["m"] = part
    if len(tagged) != len(parts):
        return None

    def _names(chunk):
        # Drop the trailing/leading gender clause, then split on commas.
        chunk = re.sub(r"\b(?:for|are|:)\s*" + fem + r"\b.*$", "", chunk,
                       flags=re.I)
        chunk = re.sub(r"\b(?:for|are|:)\s*" + male + r"\b.*$", "", chunk,
                       flags=re.I)
        chunk = re.sub(r"^\s*" + fem + r"\s*[:,-]\s*", "", chunk, flags=re.I)
        chunk = re.sub(r"^\s*" + male + r"\s*[:,-]\s*", "", chunk, flags=re.I)
        out = []
        for n in re.split(r"[,\n/]| and ", chunk):
            n = n.strip(" .,!?;:")
            if n and not re.fullmatch(fem + r"|" + male, n, flags=re.I):
                out.append(n)
        return out

    f, m = (_names(tagged.get(which, "")) for which in "fm")
    return (f, m) if f or m else None


def _ask_prompt(ann_key):
    """The current wording for a walkthrough question, from the announcements
    store (so it's player-editable in announcements.txt). Falls back to the
    shipped default if the line was blanked out, so a prompt is never empty."""
    return format_announcement(ann_key) or DEFAULT_ANNOUNCEMENTS.get(ann_key, "")
def _care_word(answer):
    """(the word for giving it a fuss, None), or (None, what to say instead).

    'feed them' -> 'Feed'. A phrase is kept whole: asked this about the moths,
    a kin said 'sit by', the park kept 'sit' without a word about it, and
    everyone sat by them for nothing (22 Dec 2026)."""
    word = _spoken_word(answer)
    if not word:
        return None, _say("edit_hint_care_word",
                          "Something short that you'd type to do it, like "
                          "'feed', 'greet' or 'sit with'.")
    taken = _care_word_taken(word)
    if taken:
        return None, taken
    return word[:1].upper() + word[1:], None


def _need_word_clash(needs, need, care):
    """Why this need can't have its word, asked as a question, or "".

    One word, one job. The keeper, 22 Dec 2026, when I offered to let one word
    do two things for the same animal: that's an exception "for a clash we just
    deliberately built into impossibility"."""
    word = need["verb_present"].lower()
    jobs = {n["verb_present"].lower(): _say(
        "word_job_need", "what you do for their {need}", need=n["label"].lower())
        for n in needs if n is not need}
    jobs[(care or "pet").lower()] = _say("word_job_fuss",
                                         "how you give them a fuss")
    why = _word_taken(word, for_need=True) or (_say(
        "word_job_same", "It's already {job}.", job=jobs[word])
        if word in jobs else "")
    return _say("need_word_taken",
                "I can't use '{word}' for {need}. {why} What else could you call "
                "it?", word=word, need=need["label"].lower(), why=why) if why else ""


def _care_word_taken(word):
    """Why this can't be the word for giving an animal a fuss, or "". 'pet',
    'feed' and the park's other care words are what the question offers."""
    word = word.strip().lower()
    if word in tff_vocab.VERB_GROUPS["care"] or _means_a_fuss(word):
        return ""
    taken = _word_taken(word, for_need=True)
    return _say("care_word_taken", "I can't use that word. {why} What else "
                "could you call it? (Or 'you pick' for petting.)",
                why=taken) if taken else ""


# ----- half-made animals and rooms are KEPT ------------------------------ #
# 22 Dec 2026: six players spent forty minutes making a moth together, a line
# each, and it was gone because one of them typed 'look'. The keeper: "that
# should take a discard command to drop, there should be a list of animals that
# aren't finished."
#
# So the answers live in the PARK, under "_unfinished", saved as each one is
# given. A player only holds a pointer saying which one they're answering for.
# Every way out of the questions (cancel, look, any other move) lets go of the
# pointer and nothing else; `discard` is the one thing that throws one away.
# One player answers at a time, since every line they type is an answer.

def _draft_has_answers(session):
    return any(v for v in ((session or {}).get("answers") or {}).values())


def _draft_name(draft):
    said = ((draft.get("session") or {}).get("answers") or {}).get("name")
    return str(said) if said else _say(
        "draft_no_name", "{a_kind} with no name yet",
        a_kind=_draft_kind(draft))


def _draft_kind(draft):
    return (_say("draft_a_room", "a kind of room")
            if draft.get("kind") == "room"
            else _say("draft_an_animal", "an animal"))


def _open_draft(save_path, field, who=""):
    """The questions this player is in the middle of, as they stand now."""
    held = get_player_state(save_path, field, who)
    if isinstance(held, dict) and held.get("draft") and "answers" not in held:
        for draft in _load(save_path).get("_unfinished") or []:
            if draft.get("id") == held["draft"]:
                return copy.deepcopy(draft.get("session"))
        return None                 # somebody discarded it, or finished it
    return held


def _keep_draft(save_path, field, kind, session, who=""):
    """Save where these questions have got to. None: this player has left them,
    and whatever was answered stays."""
    state = _load(save_path)
    drafts = [d for d in state.get("_unfinished") or [] if isinstance(d, dict)]
    if session is None:
        held = get_player_state(save_path, field, who) or {}
        drafts = [d for d in drafts if d.get("id") != held.get("draft")
                  or _draft_has_answers(d.get("session"))]
    else:
        if not session.get("draft"):
            session["draft"] = "%x-%d" % (int(time.time() * 1000), len(drafts))
        draft = next((d for d in drafts if d.get("id") == session["draft"]), None)
        if draft is None:
            draft = {"id": session["draft"], "kind": kind, "by": []}
            drafts.append(draft)
        draft["session"] = copy.deepcopy(session)
        if who and who not in draft["by"]:
            draft["by"].append(who)
    if drafts:
        state["_unfinished"] = drafts
    else:
        state.pop("_unfinished", None)
    _save_later(state)
    set_player_state(save_path, field,
                     {"draft": session["draft"]} if session else None, who)


def _drop_draft(save_path, draft_id):
    """This one is finished, or thrown away: nobody holds it any more."""
    state = _load(save_path)
    left = [d for d in state.get("_unfinished") or [] if d.get("id") != draft_id]
    if left:
        state["_unfinished"] = left
    else:
        state.pop("_unfinished", None)
    for field in ("_pending_species", "_pending_room"):
        held = state.get(field)
        by = held.get("_by_player") if isinstance(held, dict) else None
        for player in [p for p, h in (by or {}).items()
                       if isinstance(h, dict) and h.get("draft") == draft_id]:
            by.pop(player)
    _save_later(state)


def _find_draft(save_path, phrase, exactly=False):
    """(the one meant, all of them). None when there isn't just one. `exactly`
    is for throwing away: only its whole name will do."""
    drafts = _load(save_path).get("_unfinished") or []
    want = _strip_lead(" ".join((phrase or "").lower().split()).strip(" .,!?"),
                       ("with", "making", "the", "a", "an", "my", "our"))
    if not want and exactly:
        return None, drafts
    if not want:
        return (drafts[0] if len(drafts) == 1 else None), drafts
    named = [(d, _strip_lead(_draft_name(d).lower(), ("the", "a", "an")))
             for d in drafts]
    hits = [d for d, n in named if want in (n, n + "s")]
    if not hits and not exactly:
        hits = [d for d, n in named if want in n or n in want]
    return (hits[0] if len(hits) == 1 else None), drafts


def _find_draft_named(save_path, name, session):
    """What to say when a new one is given a half-made one's name, or ""."""
    for d in _load(save_path).get("_unfinished") or []:
        if (d.get("id") != (session or {}).get("draft")
                and _draft_name(d).lower() == name.strip().lower()):
            return _say("draft_same_name",
                        "There's a half-made {name} already. Say 'cancel', "
                        "then 'carry on with {name}', to go on with that one. "
                        "Or give this one another name.", name=_draft_name(d))
    return ""


def _draft_question(draft):
    session = draft.get("session") or {}
    if draft.get("kind") == "room":
        step = min(int(session.get("step", 0) or 0), len(_ROOM_QUESTIONS) - 1)
        return _ask_prompt(_ROOM_QUESTIONS[step][1])
    session = _heal_species_step(copy.deepcopy(session))
    return _species_question(session, session["step"])


def unfinished(save_path):
    """'unfinished' -- every animal and kind of room somebody started."""
    drafts = _load(save_path).get("_unfinished") or []
    if not drafts:
        return _say("unfinished_none",
                    "Nothing's half-made just now. Say 'make a new critter' or "
                    "'make a new room' to start one.")
    rows = []
    for d in drafts:
        room = d.get("kind") == "room"
        total = len(_ROOM_QUESTIONS if room else _SPECIES_QUESTIONS)
        rows.append("  - " + _say(
            "unfinished_row", "{name} ({kind}): {done} of {total} questions "
            "answered{by}",
            name=_draft_name(d), kind=_draft_kind(d), total=total,
            done=int((d.get("session") or {}).get("step", 0) or 0),
            by=(_say("unfinished_by", ", by {who}",
                     who=_join_readable(d["by"])) if d.get("by") else "")))
    return _say("unfinished_list",
                "Not finished yet:\n{rows}\nSay 'carry on with {name}' to go "
                "on with one, or 'discard {name}' to throw it away. Anyone can.",
                rows="\n".join(rows), name=_draft_name(drafts[0]))


def _which_draft(drafts):
    if not drafts:
        return _say("unfinished_none",
                    "Nothing's half-made just now. Say 'make a new critter' or "
                    "'make a new room' to start one.")
    return _say("unfinished_which", "Which one? Not finished yet: {names}.",
                names=_join_readable([_draft_name(d) for d in drafts]))


def carry_on(save_path, phrase, who=""):
    """'carry on with moth' -- pick up the questions where they were left,
    whoever left them."""
    draft, drafts = _find_draft(save_path, phrase)
    if draft is None:
        return _which_draft(drafts)
    session = copy.deepcopy(draft["session"])
    field = "_pending_room" if draft["kind"] == "room" else "_pending_species"
    # One pen: whoever had it open has let go of it now.
    state = _load(save_path)
    by = ((state.get(field) or {}).get("_by_player")
          if isinstance(state.get(field), dict) else None) or {}
    had = [p for p, h in by.items() if isinstance(h, dict)
           and h.get("draft") == draft["id"] and p != _session_key(who)]
    for p in had:
        by.pop(p)
    # The names as they write them, not as the park files them.
    had = [next((w for w in draft.get("by") or [] if _session_key(w) == p), p)
           for p in had]
    _save_later(state)
    _keep_draft(save_path, field, draft["kind"], session, who)
    answers = session.get("answers") or {}
    if draft["kind"] == "room":
        so_far = _say("walkthrough_recap_room", "Here's what we have so far:\n"
                      "{answers}", answers="\n".join(
                          "  %s: %s" % (k.replace("_", " "), v)
                          for k, v in answers.items() if v))
    else:
        so_far = _species_answers_so_far(answers)
    lead = (_say("carry_on_took_over", "{who} was answering for the {name}; "
                 "it's yours now.", who=_join_readable(had),
                 name=_draft_name(draft)) + "\n") if had else ""
    return lead + so_far + "\n\n" + _draft_question(draft)


def discard(save_path, phrase, who=""):
    """'discard moth' -- the one way to throw a half-made thing away."""
    draft, drafts = _find_draft(save_path, phrase, exactly=True)
    if draft is None:
        return _which_draft(drafts)
    _drop_draft(save_path, draft["id"])
    return _say("draft_discarded",
                "Thrown away: {name}, with {n} answered. It can't be brought "
                "back.", name=_draft_name(draft),
                n=int((draft.get("session") or {}).get("step", 0) or 0))


def _discard_while_asked(save_path, session, text, who=""):
    """'discard', typed as an answer, means the one being asked about."""
    low = " ".join((text or "").lower().split()).strip(" .,!?")
    words = tff_vocab.VERB_GROUPS["discard"]
    head = next((w for w in words if low == w or low.startswith(w + " ")), None)
    if head is None:
        return None
    draft = next((d for d in _load(save_path).get("_unfinished") or []
                  if d.get("id") == session.get("draft")), None)
    rest = _strip_lead(low[len(head):].strip(), ("the", "this", "it", "new"))
    if rest and rest not in ("animal", "critter", "room") and (
            draft is None or rest != _draft_name(draft).lower()):
        return None                 # an answer that happens to open that way
    if draft is None or not _draft_has_answers(draft.get("session")):
        for field, setter in (("_pending_species", _set_species_session),
                              ("_pending_room", _set_room_session)):
            if get_player_state(save_path, field, who):
                setter(save_path, None, who)
        return _say("draft_nothing_to_discard",
                    "Stopped. There was nothing answered yet to throw away.")
    return discard(save_path, _draft_name(draft), who)


def _set_aside(save_path, session):
    """What to say when somebody leaves the questions. `session` is where they
    had got to."""
    if not _draft_has_answers(session):
        return _say("walkthrough_left",
                    "Okay -- I've left those questions. Nothing had been "
                    "answered yet.")
    name = (session.get("answers") or {}).get("name")
    return _say("walkthrough_kept",
                "Okay -- I've put {name} aside, with everything answered so "
                "far. Say 'carry on with {short}' to go on with it, or "
                "'discard {short}' to throw it away.",
                name=("the " + _strip_lead(name, ("a", "an", "the")))
                if name else "it", short=name or "it")


def _get_species_session(save_path, who=""):
    return _open_draft(save_path, "_pending_species", who)
def _set_species_session(save_path, session, who=""):
    _keep_draft(save_path, "_pending_species", "animal", session, who)
def _is_skip(answer):
    return answer.strip().lower().strip(" .,!?") in _session_words('skip')
def _unquote(answer):
    """Take the quote marks off a walkthrough answer someone put in quotes.

    Tamsin, helping a kin name a room: `> make a new room called "roost"`. It
    worked -- and the room was called '"roost"', quote marks and all, in every
    line the park would ever print about it. Quoting the thing you're naming
    is what a person does when they're being careful to mark where the name
    starts and stops; taking them at their word here means keeping punctuation
    nobody wanted.

    Only a MATCHED pair around the whole answer, so an apostrophe inside a
    name ("a kin's roost") is left alone."""
    a = (answer or "").strip()
    for q in ('"', "'", "“”", "‘’"):
        lo, hi = (q, q) if len(q) == 1 else (q[0], q[1])
        if len(a) >= 2 and a[0] == lo and a[-1] == hi:
            return a[1:-1].strip()
    return a
def _parse_litter(answer):
    """A number ('3'), a range ('1 to 4', '1-4'), or nothing. Returns
    (min_babies, max_babies) or None if unreadable."""
    nums = [int(n) for n in re.findall(r"\d+", _digits_for_words(answer))]
    if not nums:
        return None
    if len(nums) == 1:
        return max(1, nums[0]), max(1, nums[0])
    lo, hi = max(1, min(nums)), max(1, max(nums))
    return lo, hi
# A make-a-critter question key -> the edit field whose "right now" value
# answers it. Internal key-to-key plumbing, not words: every word either side
# already lives in park_words/critter_fields.txt. Keys that aren't here fall
# through to _edit_field_current's "not set yet", and the note is then left off
# entirely -- showing nothing is honest, showing "not set yet" about an animal
# that plainly has colours is not.
_SPECIES_QUESTION_CURRENT = {
    "description": "descriptions", "reactions": "pet_responses",
    "about": "description", "room_type": "compatible_room_types",
    "litter": "litter_size", "care_action": "care_action_label",
    "name_style": "name_generation", "twins": "twin_chance",
    "affection_bonus": "affection_litter_bonus",
}


def _species_question(session, step):
    """The step's question -- plus, when this is a new kind OF something, what
    that thing already is.

    The keeper's design, 2026-08-22: making a species that already exists should
    "tell you, then walk you through a flow that's the same SHAPE as, say,
    editing one, except this one doesn't edit. Why that particular shape?
    Because edit, for rooms at least, tells you what things already are."

    So this borrows edit's "(right now: ...)" half and nothing else. The
    session still writes a NEW species; the one it is based on is read for its
    values and never touched.
    """
    if (session or {}).get("walk"):
        return session["walk"]["asked"]
    q = _ask_prompt(_SPECIES_QUESTIONS[step][1])
    sid = (session or {}).get("based_on")
    if not sid or sid not in SPECIES_DATA:
        return q
    key = _SPECIES_QUESTIONS[step][0]
    if key == "name":
        return q          # the new one needs its OWN name; the old one's is no help
    try:
        current = _edit_field_current(sid, _SPECIES_FINE_DETAIL_FIELDS.get(
            key, _SPECIES_QUESTION_CURRENT.get(key, key)))
    except Exception:
        return q
    if not current or current in ("not set yet", "nowhere yet"):
        return q
    return q + " " + _say("make_species_based_current",
                          "(For {critter} right now, that's {current}.)",
                          critter=_species_word(sid), current=current)


def _species_already_here(text):
    """The species id, when a make-trigger names an animal the park already has.

    `make a new kind of cat` answered "I don't know what a 'cat' is yet", and
    offered to let you add `cat = room` to create.txt -- about an animal the
    game ships. create.txt's own header promised that phrasing invents a
    species, so the file a keeper reads described a feature that wasn't there.

    Same shape of leftover as _unknown_creation_noun, deliberately: this runs
    just before it and answers the case it was getting wrong.
    """
    low = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not low:
        return None
    found, rest = _peel_creation_lead(low)
    if not found or _creation_intent(text) or _is_bare_make(text):
        return None
    rest = re.sub(r"\b(?:a|an|the|some|new|another|one|me|kind of|type of|"
                  r"sort of)\b", " ", rest)
    rest = " ".join(rest.split()).strip(" .,!?")
    if not rest or len(rest.split()) > 2:
        return None
    for sid in SPECIES_DATA:
        if rest in (sid.lower(), _species_word(sid).lower(),
                    _species_word_plural(sid).lower()):
            return sid
    return None


def _start_species_variant(save_path, sid, who=""):
    """Begin a make-a-critter walkthrough based on a species you already have."""
    session = {"answers": {}, "step": 0,
               "keys": [k for k, _ in _SPECIES_QUESTIONS], "based_on": sid}
    _set_species_session(save_path, session, who)
    return (_say("make_species_already_have",
                 "You already have {plural} -- so this will be a new KIND of "
                 "animal, and I'll tell you what {critter} is at each step so "
                 "you only have to say what's different. Nothing about "
                 "{plural} changes. (If you just wanted more of them, say "
                 "'cancel' then 'adopt {critter}'.)",
                 critter=_species_word(sid),
                 plural=_species_word_plural(sid))
            + chr(10) * 2 + _species_question(session, 0))


def _start_species_session(save_path, trigger_text="", seed=None, who=""):
    """Begin the walkthrough. If the trigger already named the animal ('invent
    an owl'), record it and jump straight to the colours question. `seed` may be
    passed directly (the caller already parsed the name off the trigger, knowing
    the full creation-noun vocabulary); otherwise it's extracted from the text."""
    if seed is None:
        seed = _extract_seed_name(trigger_text)
    if seed:
        sid = _species_author_id(seed)
        if sid and sid in SPECIES_DATA:
            # Listening for the answer: this used to ask, and not be.
            _set_species_session(save_path, {
                "answers": {}, "step": 0,
                "keys": [k for k, _ in _SPECIES_QUESTIONS]}, who)
            return (f"There's already a {seed} in the game. Pick a different "
                    "name -- what should this new animal be called?")
        session = {"answers": {"name": seed, "name_plural": ""}, "step": 1,
                   "keys": [k for k, _ in _SPECIES_QUESTIONS]}
        _set_species_session(save_path, session, who)
        # _an, not a bare "A". `invent an owl` replied "A owl!" -- and it is
        # the game's own helper, sitting three modules away and unused here.
        # Also a _say key now rather than an f-string, so the sentence is
        # rewordable like every other thing the park says; it was one of the
        # whole sentences nobody could reach.
        return (_say("make_species_named_lead",
                     "{a} {name}! Making a new kind of animal.",
                     a=_an(seed).capitalize(), name=seed)
                + " " + _species_question(session, 1))
    _set_species_session(save_path, {"answers": {}, "step": 0,
                                 "keys": [k for k, _ in _SPECIES_QUESTIONS]}, who)
    return _ask_prompt(_SPECIES_QUESTIONS[0][1])
def _species_author_id(name):
    from tff_species_author import slugify_species_id
    return slugify_species_id(name)
# ----- "edit a critter": change something about an animal you already made --- #
#
# The counterpart to make-a-critter, for CHANGING one. Started by 'edit
# <critter>' and held on the save as _pending_edit {sid, field}. First you pick
# WHAT to change (a friendly menu), then give the new value; it goes through
# tff_species_author.update_species -- the SAME one writer the maker uses -- so
# an edited critter stays byte-identical in shape to a made one. Browser-style:
# stays open so you can change several things, until you say 'done'.
# The words for WHICH part you're editing -- both what you may type and what
# the game calls it back to you -- come from park_words/critter_fields.txt (and
# room_fields.txt). Read fresh each turn so a hand-edit lands next turn, exactly
# like every other word file. These used to be two hand-kept lists, 56 typed
# phrases in tff_species_author and 18 printed labels here, which had to agree
# with each other by luck.
def _critter_field_words():
    return tff_vocab.field_words(_vocab_dir(), "critter")
def _room_field_words():
    return tff_vocab.field_words(_vocab_dir(), "room")
def _room_edit_field_labels():
    return [(lbl, key) for key, lbl in _room_field_words()[1].items()]
# _session_key now lives in tff_play_core -- see the note at the end of that
# file. It arrives here by injection, like every other shared name.
# _get_edit_session / _set_edit_session moved down into tff_play_where on
# 2026-08-31: the settings bucket wanted them too, and a two-line wrapper
# over per-player state is exactly what that module already holds
# (_get_pending / _set_pending sit beside them). They arrive here by
# injection, like every other shared name.
def _edit_field_key(phrase):
    """Map a friendly phrase ('colours', 'their colour', 'babies word') to a
    field key, or None. Words come from park_words/critter_fields.txt."""
    typed, labels = _critter_field_words()
    raw = (phrase or "").strip().lower().strip(" .,!?")
    # Whatever the menu prints must be typeable verbatim -- match the display
    # labels first, before any lead-word stripping mangles them. Exact only:
    # see the note in tff_vocab.resolve_field.
    hit = tff_vocab.resolve_field(raw, typed, labels, exact_only=True)
    if hit:
        return hit
    p = _strip_lead(raw,
                    ("their", "the", "a", "an", "its", "her", "his", "our")).strip()
    return tff_vocab.resolve_field(p, typed, labels)
def _resolve_species_in_phrase(text):
    """Find the species named at the START of `text`; return (sid, remainder)."""
    words = (text or "").split()
    for i in range(len(words), 0, -1):
        sid = _resolve_species(" ".join(words[:i]))
        if sid:
            return sid, " ".join(words[i:]).strip()
    return None, (text or "").strip()
def _edit_field_current(sid, field_key):
    """A short 'right now: ...' string for the field being changed."""
    data = SPECIES_DATA.get(sid, {})
    spec = data.get("spec", {})
    items = _edit_items({"sid": sid}, field_key)
    if field_key == "stages":
        return _life_words(spec)
    if items:
        return (items[0].replace("{name}", "the " + _species_word(sid)).rstrip(".")
                if field_key in _EDIT_PROSE else ", ".join(items[:12]))
    if field_key == "babies_word":
        return spec.get("litter_label", "litter")
    if field_key == "care_action_label":
        return spec.get("care_action_label", "Pet")
    if field_key == "growth_pace":
        # Was literally "however you set it", which answers nothing. The pace
        # word is not stored -- it multiplies the stages once and is discarded
        # -- so the honest answer is the stages themselves.
        return _life_words(spec)
    if field_key in _LASTS_FIELDS:
        secs = spec.get(field_key)
        return (tff_engine.format_duration_human(int(secs)) if secs
                else "not set yet")
    if field_key == "name_generation":
        return "whole names" if spec.get("name_generation") == "pool" else "blended names"
    if field_key == "litter_size":
        return f"{spec.get('min_babies', 1)} to {spec.get('max_babies', 1)}"
    if field_key == "affection_litter_bonus":
        n = spec.get("affection_litter_bonus", 0)
        return f"+{n} bigger heaps the more they're loved (0 = off)"
    if field_key == "condition_litter_bonus":
        n = spec.get("condition_litter_bonus", 0)
        return f"+{n} bigger heaps in a well-kept home (0 = off)"
    if field_key == "meter_draw":
        raw = spec.get("meter_draw", 1.0)
        if isinstance(raw, dict):                 # hand-written, one per meter
            return ", ".join("%s %g" % (k, v) for k, v in sorted(raw.items()))
        try:
            n = float(raw)
        except (TypeError, ValueError):
            n = 1.0
        if n == 1:
            return "an ordinary appetite (1)"
        return ("%g -- %s than usual" % (n, "hungrier" if n > 1 else "easier"))
    if field_key == "twin_chance":
        return "%g%% chance of twins" % round(spec.get("twin_chance", 0.0) * 100, 2)
    if field_key == "most_at_birth":
        return "%d" % spec.get("most_at_birth", 2)
    if field_key == "disability_chance":
        return "%g%%" % round(spec.get("disability_chance", 0.0) * 100, 2)
    if field_key == "disability_family_mult":
        return _say("edit_now_family_mult", "{n} times as often", n="%g" % float(
            spec.get(field_key, tff_engine.SETTINGS.get(
                "inbreeding_disability_mult", 1.0))))
    if field_key == "sex_words":
        return (f"{spec.get('sex_label_female', 'female')} / "
                f"{spec.get('sex_label_male', 'male')}")
    if field_key == "name":
        return spec.get("name", sid)
    return spec.get(field_key) or "not set yet"
def _edit_menu(sid):
    return _say("edit_menu", "What would you like to change about {critter}? "
                "{options}? Say 'done' when you're finished.",
                critter=_species_word_plural(sid),
                options=_one_of([g[0][0] for g in tff_vocab.EDIT_GROUPS]))


def _one_of(choices):
    """'How they look, their babies, or how they live'."""
    said = ", ".join(choices[:-1]) + ", " + _say("word_or", "or") + " " + choices[-1]
    return said[:1].upper() + said[1:]


def _edit_group(low):
    """The question for one part of the menu ('how they look'), or ""."""
    labels = _critter_field_words()[1]
    for words, fields in tff_vocab.EDIT_GROUPS:
        if low in words:
            return _say("edit_menu_part", "Which bit? {options}?",
                        options=_one_of([labels[f] for f in fields]))
    return ""
_EDIT_PROSE = frozenset({"descriptions", "pet_responses", "disabilities"})
_LASTS_FIELDS = ("breed_cooldown_seconds", "gestation_seconds")
_edit_page = lambda field: 10 if field in _EDIT_PROSE else 40


def _edit_items(session, field):
    """The things in the list this edit is on, as they're read out; None when
    it isn't a list."""
    sid, rid = session.get("sid"), session.get("rid")
    if rid:
        spec = tff_engine.ROOM_TYPES.get(rid, {})
        return {
            "species": lambda: [_species_word(s) for s in
                                room_type_compatible_species(rid)],
            "meters": lambda: [m.get("label") or m["key"]
                               for m in spec.get("meters") or []],
            "build_recipe": lambda: ["%s %d" % kv for kv in
                                     (spec.get("build_recipe") or {}).items()],
        }.get(field, lambda: None)()
    data = SPECIES_DATA.get(sid) or {}
    if field == "names":
        return list(dict.fromkeys((data.get("name_pool_f") or [])
                                  + (data.get("name_pool_m") or [])))
    if field == "compatible_room_types":
        return [tff_engine.ROOM_TYPES.get(r, {}).get("name", r) for r in
                (data.get("spec") or {}).get("compatible_room_types") or []]
    if field == "needs":
        return [n["label"] for n in tff_engine.declared_needs(sid)]
    if field == "stages":
        return [s["name"] for s in tff_stages.stages_of(data["spec"])]
    if field == "colors" or field in _EDIT_PROSE:
        return list(data.get(field) or [])
    return None


def _need_as_said(need, stages=()):
    if need.get("stage"):
        return _need_as_said(dict(need, stage="")) + " " + _say(
            "edit_need_only", "Only in the {stage} stage.",
            stage=next((s["name"] for s in stages if s["key"] == need["stage"]),
                       need["stage"]))
    if need.get("decay_seconds"):
        return _say("edit_need_row", "For {need}, you {word} them. It lasts {time}.",
                    need=need["label"].lower(), word=need["verb_present"].lower(),
                    time=tff_engine.format_duration_human(
                        int(need["decay_seconds"])))
    return _say("edit_need_row_taught",
                "For {need}, you {word} them. Once they've learned it, they keep "
                "it.", need=need["label"].lower(),
                word=need["verb_present"].lower())


def _edit_list_ask(session, field, label, start=0):
    """What's there now, and one small question. The walkthrough from here is
    _walk_list, or _edit_one_need for needs: it asks for one thing at a time and
    nobody has to know a way of typing it. The keeper, 23 Dec 2026: "walkthrough
    style? ... this is meant to be playable by littles!\""""
    items = _edit_items(session, field)
    whose = (tff_engine.ROOM_TYPES.get(session["rid"], {}).get(
        "name", session["rid"]) if session.get("rid")
        else _species_word_plural(session["sid"]))
    session["walk"] = {}
    if field == "stages":
        return _say("edit_stages_ask", "{whose}. Their life goes: {life}. Which "
                    "stage would you like to change? Or you can add a new one, or take one away.",
                    whose=whose[:1].upper() + whose[1:],
                    life=_life_words(SPECIES_DATA[session["sid"]]["spec"]))
    if field == "needs" and items:
        return _say("edit_needs_ask", "{whose} need {needs}. Which one would you "
                    "like to change? Or you can add a new one, or take one away.",
                    whose=whose[:1].upper() + whose[1:], needs=_join_readable([i.lower() for i in items]))
    if field == "needs":
        return _edit_first_need(session)
    if not items and field == "species":
        session["walk"] = {"do": "add"}
        return _say("edit_room_for_anybody", "Anybody can live in a {room} just "
                    "now. Who is it for? Say one, and it's only for them.",
                    room=whose)
    if not items:
        session["walk"] = {"do": "add"}
        return _say("edit_list_first", "{whose} don't have any yet. What's the "
                    "first one?", whose=whose[:1].upper() + whose[1:])
    prose, size = field in _EDIT_PROSE, _edit_page(field)
    session["from"] = start
    shown = items[start:start + size]
    if field == "pet_responses":
        shown = [x.replace("{name}", _the_animal(session)) for x in shown]
    if prose:
        shown = "\n" + "\n".join("  %d. %s" % (start + i + 1, x)
                                 for i, x in enumerate(shown))
    else:
        shown = ", ".join(shown)
    more = len(items) - start - size
    return _say("edit_list_ask", "{whose}. {thing}, right now: {items}.{more}\n"
                "Would you like to add one, take one away, or change one?",
                whose=whose[:1].upper() + whose[1:],
                thing=label[:1].upper() + label[1:], items=shown.rstrip("."),
                more=_say("edit_list_more", "\nAnd {n} more. Say 'next' to hear "
                          "them.", n=more) if more > 0 else "")


def _the_animal(session):
    """How an animal's name is said and heard while changing what it does: 'the
    cat', not a word in brackets."""
    return "the " + _species_word(session["sid"])


def _with_the_animal(session, said):
    return (said.replace("{name}", _the_animal(session)) if session.get("sid")
            else said)


def _find_one(items, what):
    """Which one is meant: its number, all of it, or a part only one has."""
    want = re.sub(r"^(the|their|my|a|an|number)\s+", "",
                  what.strip(" .,!?\"'").casefold())
    same = [i for i, item in enumerate(items)
            if item.casefold().strip(".") == want]
    if not same and want.isdigit() and 0 < int(want) <= len(items):
        return int(want) - 1
    if not same and want:
        same = [i for i, item in enumerate(items) if want in item.casefold()]
    return same[0] if len(same) == 1 else None


def _walk_op(raw):
    """What they'd like to do, however it's said: ('add', '') for 'add one',
    ('add', 'purple') for 'add purple', (None, ...) when it isn't that."""
    low = raw.lower().strip(" .,!?")
    for op, words in tff_vocab.ONE_EDIT_WORDS.items():
        for word in sorted(words, key=len, reverse=True):
            if low == word or low.startswith(word + " "):
                rest = raw.strip()[len(word):].strip()  # a sentence keeps its stop
                return op, "" if re.fullmatch(
                    r"((a|one|another|new|of|them|it|something|please)\b\s*)*",
                    rest.lower().strip(" .,!?")) else rest
    return None, raw


def _walk_list(session, items, raw):
    """One answer in the add, take away or change walkthrough: ((what to do,
    which one, the new one), None), or (None, the next question; "" for the
    first one again)."""
    walk = session.setdefault("walk", {})
    low = raw.lower().strip(" .,!?")
    if walk.get("maybe"):
        new = walk.pop("maybe")
        if low in _affirm_words():
            return ("add", None, new), None
        if low in _deny_words():
            return None, ""
    if "at" in walk:
        return ("change", walk["at"], raw), None
    op, rest = _walk_op(raw)
    # Asked what to add, whatever they say is it -- 'new to everything', 'lose
    # their way easily' -- unless they start over with one of our own words.
    if walk.get("do") == "add" and low.split()[:1] and low.split()[0] not in (
            "add", "remove", "change", "take", "swap", "delete"):
        op, rest = None, raw
    doing = walk["do"] = op or walk.get("do")
    if doing == "add" and rest:
        return ("add", None, rest), None
    if not rest:
        return None, (_say("edit_walk_add", "What would you like to add?")
                      if doing == "add" else
                      _say("edit_walk_which", "Which one? If they have numbers, "
                           "the number will do."))
    at = _find_one(items, rest)
    old, _to, new = rest.partition(" to ")
    if (at is None and doing == "change" and new        # 'change white to snow'
            and _find_one(items, old) is not None):
        return ("change", _find_one(items, old), new), None
    if at is None and doing:
        return None, _say("edit_one_missing", "I couldn't find '{word}' in there. "
                          "Which one did you mean?", word=rest)
    if at is None:
        walk["maybe"] = raw
        return None, _say("edit_walk_maybe", "Would you like me to add '{new}'?",
                          new=_with_the_animal(session, raw))
    if doing == "remove":
        return ("remove", at, None), None
    walk["at"] = at
    return None, _say("edit_walk_instead", "What should it be, instead of {old}?",
                      old=_with_the_animal(session, items[at]).rstrip("."))


def _spoken_word(answer):
    """'I pour nectar for them!' -> 'pour nectar for'. "" if it's too long to
    be something you'd type."""
    word = _strip_lead(" ".join(answer.lower().split()).strip(" .,!?'\""),
                       ("a", "an", "the", "to", "you", "i", "we", "by")).strip()
    word = re.sub(r"\s+(them|it|us|him|her)\b.*$", "", word).strip(" .,!?")
    return word if len(word.split()) <= 5 else ""


def _lasts(answer):
    """Seconds, 0 for something they learn and keep, None when it's neither."""
    low = re.sub(r"^(it |lasts |every |for |about )+", "",
                 answer.lower().strip(" .,!?"))
    if re.search(r"\b(never|learn\w*|keep|once|forever)\b", low):
        return 0
    try:
        return int(tff_engine.parse_duration(
            re.sub(r"^(an?|one) ", "1 ", low))) or None
    except (ValueError, TypeError):
        return None


def _ask_need_word(need):
    return _say("need_ask_word", "What do you do for their {need}? Finish this: "
                "I ... them. Like 'I brush them', or 'I sing to them'.",
                need=need.lower())


def _ask_need_time():
    return _say("need_ask_time", "How long until they need it again? Like 6 hours, "
                "or 2 days.")


def _edit_first_need(session):
    session["walk"] = {"new": {}}
    return _say("need_ask_what", "What's something they need? Like a bath, or a "
                "song, or time in the sun.")


def _new_need(walk, raw, needs, care, stages=()):
    """One answer towards a new need: what it is, what you do for it, whether it
    runs out, how long it lasts. (the need, None), or (None, what to ask)."""
    new = walk["new"]
    if "label" not in new:
        what = _strip_lead(" ".join(raw.split()).strip(" .,!?"),
                           ("a", "an", "the", "some", "their", "they", "need",
                            "needs", "to")).strip()
        if not what or "," in what or len(what.split()) > 5:
            return None, _say("need_ask_what_short", "What would you call it, in "
                              "a word or two?")
        new.update(label=what[:1].upper() + what[1:], key=re.sub(
            r"[^a-z0-9_]+", "_", what.lower()).strip("_"))
        return None, _ask_need_word(what)
    if "verb_present" not in new:
        word = _spoken_word(raw)
        if not word:
            return None, _ask_need_word(new["label"])
        asked = dict(new, verb_present=word)
        clash = _need_word_clash(needs + [asked], asked, care)
        if clash:
            return None, clash
        new.update(verb_present=word, verb_past=tff_engine.past_tense(word))
        return None, _say("need_ask_runs_out", "Does it wear off, so you do it "
                          "again another day? Or do they learn it, and keep it?")
    if "decay_seconds" not in new:
        seconds = _lasts(raw)
        if seconds is None:
            return None, _ask_need_time()
        new["decay_seconds"] = seconds
        # Only asked of an animal whose stages somebody has thought about.
        if stages and len(stages) > 1:
            return None, _ask_need_stage(stages)
    elif not _set_need_stage(new, stages, raw):
        return None, _ask_need_stage(stages)
    return walk.pop("new"), None


def _ask_need_stage(stages):
    return _say("need_ask_stage", "Do they all need it, or only at one stage: "
                "{names}?", names=_one_of([s["name"] for s in stages]).lower())


def _set_need_stage(need, stages, raw):
    """'all of them', or the one stage that needs it. False if it's neither."""
    low = raw.lower().strip(" .,!?")
    one = _stage_in(stages, low)
    need["stage"] = one["key"] if one else ""
    return bool(one or low in _affirm_words()
                or set(low.split()) & (_load_everyone_words() | {"all"}))


def _change_need(save_path, needs, need, part, raw, care, sid):
    """Change one part of one need. "" when it's done, or what to ask."""
    if part == "stage":
        stages = tff_stages.stages_of(SPECIES_DATA[sid]["spec"])
        return "" if _set_need_stage(need, stages, raw) else _ask_need_stage(
            stages)
    if part == "time":
        seconds = _lasts(raw)
        if seconds is None:
            return _ask_need_time()
        need["decay_seconds"] = seconds
    elif part == "name":
        label = " ".join(raw.split()).strip(" .!?'\"")
        if any(n is not need and n["label"].lower() == label.lower() for n in needs):
            return _say("need_name_taken", "They already have one called that. "
                        "What else could you call it?")
        was, need["label"] = need["key"], label[:1].upper() + label[1:]
        need["key"] = re.sub(r"[^a-z0-9_]+", "_", label.lower()).strip("_")
        state = _load(save_path)            # what they've had of it stays theirs
        for c in all_creatures(state):
            if was in (c.get("needs") or {}):
                c["needs"][need["key"]] = c["needs"].pop(was)
        _save(state)
    else:
        need["verb_present"] = _spoken_word(raw) or need["verb_present"]
        need["verb_past"] = tff_engine.past_tense(need["verb_present"])
        return _need_word_clash(needs, need, care)
    return ""


# ----- the stages of their life, one small question at a time ------------- #
#
# docs/design/life-stages.md. The same few questions whether you're making an
# animal or changing one: `walk` holds the list so far and what's still to ask,
# as [which stage, which question].

def _life_words(spec):
    """An animal's whole life in one breath: 'caterpillar for 2 days, then moth,
    when they can have babies, then they leave for the wild'."""
    stages, parts = tff_stages.stages_of(spec), []
    for s in stages:
        part = s["name"] if not s["seconds"] else _say(
            "stage_for", "{name} for {time}", name=s["name"],
            time=tff_engine.format_duration_human(int(s["seconds"])))
        parts.append(part + (_say("stage_babies", " (when they can have babies)")
                             if s.get("babies") else _say(
                                 "stage_tucked", " (tucked away)")
                             if s.get("tucked") else ""))
    last, back = stages[-1], tff_stages.next_index(stages, len(stages) - 1)
    parts.append(
        _say("stage_end_wild", "they may leave for the wild")
        if last.get("then") == "wild" else
        _say("stage_end_stay", "they stay like that") if back is None else
        _say("stage_end_same", "round to {name} again", name=stages[back]["name"])
        if last.get("same", True) else
        _say("stage_end_new", "somebody new, starting as {name}",
             name=stages[back]["name"]))
    pace = tff_engine.lifecycle_pace()
    return _say("word_then", ", then ").join(parts) + (
        "" if pace == 1 else
        _say("critter_life_pace_note",
             " (and the park's own pace makes all of it {pace}x "
             "{direction})", pace=("%g" % (pace if pace > 1 else 1 / pace)),
             direction="slower" if pace > 1 else "faster"))


def _ask_stage(walk):
    """The next question."""
    key, part = walk["todo"][0]
    stages = walk["list"]
    at = tff_stages.index_of(stages, key)
    name = stages[at]["name"] if at is not None else ""
    return {
        "first": lambda: _ask_prompt("make_species_ask_stages"),
        "name": lambda: _say("stage_ask_name", "What would you like to call it?"),
        "where": lambda: _say(
            "stage_ask_where", "Which one does it come after? There's {names}. "
            "Or say it's first.", names=_join_readable([s["name"] for s in stages])),
        "time": lambda: _say(
            "stage_ask_time", "How long does the {name} stage last? Like 2 "
            "hours, or 3 days. Or say it's for the rest of their life.", name=name),
        "tucked": lambda: _say(
            "stage_ask_tucked", "In the {name} stage, are they out in the world, "
            "or tucked away, like an egg or a cocoon or a seed?", name=name),
        "babies": lambda: _say(
            "stage_ask_babies", "Can they have babies in the {name} stage? Yes "
            "or no.", name=name),
        "mother": lambda: _say(
            "stage_ask_mother", "Do they still need their mother in the {name} "
            "stage? Yes, no, or for how long.", name=name),
        "next": lambda: _say(
            "stage_ask_next", "What comes after the {name} stage? Tell me what the next "
            "stage is called. Or say one they've already been, to go round "
            "again. Or say they stay like that, or that they leave for the "
            "wild.", name=name),
        "same": lambda: _say(
            "stage_ask_same", "When it goes round again, is it the same one, or "
            "is it somebody new?"),
    }[part]()


def _stage_in(stages, low):
    """The stage somebody named, anywhere in what they said: the longest name
    that fits, so 'big kitten' isn't 'kitten'."""
    return max((s for s in stages if re.search(r"\b(%s|%s)\b" % tuple(
        re.escape(n) for n in (s["name"].lower(), tff_engine.pluralize(
            s["name"].lower(), 2))), low)), key=lambda s: len(s["name"]),
        default=None)


def _put_stage(walk, name, at):
    """A new stage in the list, and what there is to ask about it."""
    stages = walk["list"]
    key = tff_stages.new_key(stages, name, walk.get("gone") or ())
    waiting = [t for t in walk["todo"][1:] if t[0]]
    before = stages[at - 1] if at else None
    stages.insert(at, {"key": key, "name": name, "seconds": 0, "babies": False})
    walk["todo"] = [[key, "time"], [key, "tucked"], [key, "babies"]] + (
        [[key, "mother"]] if not before or before.get("mother")
        or all(s.get("tucked") for s in stages[:at]) else []) + (
        [[key, "next"]] if at == len(stages) - 1 else [])
    # The one that used to be last may never have had a length: it needs one,
    # now there's something to go on to.
    if before and at == len(stages) - 1 and not before["seconds"]:
        waiting.append([before["key"], "time"])
    walk["todo"] += waiting


def _stage_name(walk, raw, but=None):
    """(a name for a stage, ""), or (None, why it can't be that)."""
    name = _strip_lead(" ".join(raw.lower().split()).strip(" .,!?'\""),
                       ("a", "an", "the", "they", "it", "is", "are", "then",
                        "become", "becomes", "called")).strip()
    if not re.fullmatch(r"[\w' -]+", name) or len(name.split()) > 3:
        return None, _say("stage_name_short", "What would you call that stage, in "
                          "a word or two?")
    if any(s["name"].lower() == name for s in walk["list"] if s["key"] != but):
        return None, _say("stage_name_taken", "They already have a stage called "
                          "{name}. What else could you call it?", name=name)
    if _is_skip(raw) or set(re.split(r"[ -]", name)) <= _colour_words() or any(
            name in words for words in (
                _sexw(), _moodw(), _bondw(), _load_everyone_words(),
                _number_words(), _load_grouping_words()[1], ("disabled",))
            ) or _as_room_type(name) is not None:
        return None, _say("stage_name_a_word", "{name} already means something "
                          "when you're choosing animals. What else could you "
                          "call it?", name=name)
    return name, ""


def _answer_stage(walk, raw):
    """One answer about somebody's stages. "" when there's no more to ask, or
    what to say next."""
    walk["was"] = json.loads(json.dumps(walk))
    (key, part), stages = walk["todo"][0], walk["list"]
    if _is_skip(raw):               # 'you pick', at any of them
        raw = {"time": "1 day", "babies": "no", "tucked": "no", "mother": "no", "next": "stay",
               "same": "same", "where": "first"}.get(part, raw)
    low = raw.lower().strip(" .,!?")
    at = tff_stages.index_of(stages, key)
    here = stages[at] if at is not None else {}
    is_last = at == len(stages) - 1
    means = next((what for what, words in tff_vocab.STAGE_ANSWER_WORDS.items()
                  if re.search(r"\b(%s)\b" % "|".join(words), low)), "")
    yes, no = low in _affirm_words(), low in _deny_words()
    again = set(low.split()) & tff_vocab.STAGE_BACK_WORDS
    one = _stage_in(stages, low)
    if part == "next" and one and not again and low not in (
            one["name"].lower(), tff_engine.pluralize(one["name"].lower(), 2)):
        one = None                  # 'big kitten', after 'kitten', is a new one
    seconds = _lasts(raw)
    if part in ("first", "name"):
        called, *spot = re.split(r"\s+(?=(?:after|before) )", raw, maxsplit=1)
        name, said = _stage_name(walk, called, key)
        if said:
            return said
        if at is not None:
            here["name"] = name
        elif not stages:
            _put_stage(walk, name, 0)
            return _ask_stage(walk)
        else:
            walk["new"], walk["todo"] = name, [["", "where"]]
            return _answer_stage(walk, spot[0]) if spot else _ask_stage(walk)
    elif part == "where":
        if one is None and means != "start":
            return _ask_stage(walk)
        _put_stage(walk, walk.pop("new"), tff_stages.index_of(
            stages, one["key"]) + (means != "start") if one else 0)
        return _ask_stage(walk)
    elif part == "time":
        if (means == "stay" or seconds == 0) and is_last:
            here.update(then="stay", seconds=0)
            walk["todo"] = [t for t in walk["todo"] if t != [key, "next"]]
        elif not seconds:
            return _say("need_ask_time_plain", "How long, would you say? Like 6 "
                        "hours, or 2 days.")
        else:
            here["seconds"] = seconds
            if is_last and here.get("then") == "stay":
                walk["todo"].append([key, "next"])
    elif part == "tucked":
        away = low not in tff_vocab.STAGE_OUT_WORDS and (
            yes or re.search(r"\b(%s)\b" % "|".join(tff_vocab.STAGE_TUCKED_WORDS), low))
        if not (away or no or low in tff_vocab.STAGE_OUT_WORDS):
            return _ask_stage(walk)
        here.pop("tucked", None)
        if away:                    # and then the next two don't arise
            here.update(tucked=True, babies=False, mother=False)
            walk["todo"] = [t for t in walk["todo"] if t[0] != key or t[1] not in (
                "babies", "mother")]
    elif part == "babies":
        if not (yes or no):
            return _ask_stage(walk)
        here["babies"] = yes
    elif part == "mother":
        if not (yes or no or seconds):
            return _ask_stage(walk)
        here["mother"] = seconds or yes
    elif part == "same":
        if means not in ("new", "same"):
            return _ask_stage(walk)
        here["same"] = means == "same"
        if here["same"] and here["then"] == key:    # round to itself: it stays
            here["then"] = "stay"
    elif one is not None:
        here["then"] = one["key"]
        here.pop("same", None)
        walk["todo"].append([key, "same"])
        if not here["seconds"]:
            walk["todo"].append([key, "time"])
    elif means in ("stay", "wild"):
        here["then"] = means
    elif again:
        return _say("stage_ask_back", "Back to which one? There's {names}.",
                    names=_join_readable([s["name"] for s in stages]))
    else:
        name, said = _stage_name(walk, raw)
        if said:
            return said
        _put_stage(walk, name, at + 1)
        return _ask_stage(walk)
    walk["todo"].pop(0)
    return _ask_stage(walk) if walk["todo"] else ""


def _stages_said(spec):
    """How it all goes now, and a word about babies if there can't be any."""
    return _say("stages_now", "So their life goes: {life}.", life=_life_words(spec)) + (
        "" if any(s.get("babies") for s in spec["stages"]) else " " + _say(
            "stages_no_babies", "None of those can have babies, so there won't "
            "ever be any."))


def _edit_stages(session, raw):
    """One answer about changing an animal's stages: (the values to save, None),
    or (None, the next question)."""
    spec = SPECIES_DATA[session["sid"]]["spec"]
    walk = session.setdefault("walk", {})
    if "list" not in walk:
        walk.update(list=tff_stages.tidy(tff_stages.stages_of(spec)), todo=[],
                    gone=dict(spec.get("stages_gone") or {}))
    stages, gone = walk["list"], walk["gone"]
    if not walk["todo"]:
        op, rest = _walk_op(raw)
        op = walk["do"] = op or walk.get("do")
        at = _find_one([s["name"] for s in stages], rest)
        at = walk.get("at") if at is None else at
        if op == "add":
            walk["todo"] = [["", "name"]]
            if not rest:
                return None, _ask_stage(walk)
        elif at is None:
            return None, (_edit_list_ask(session, "stages", "") if not op else
                          _say("edit_walk_which", "Which one? If they have "
                               "numbers, the number will do."))
        elif op == "remove":
            if len(stages) == 1:
                session["walk"] = {}
                return None, _say("edit_one_last", "That's the only one they "
                                  "have, so I'll keep it. You could add another "
                                  "first, or change it.")
            end = {k: v for k, v in stages[-1].items() if k in ("then", "same")}
            old = stages.pop(at)
            to = (stages[at:] or stages)[-1 if at == len(stages) else 0]
            if end["then"] == old["key"]:
                end["then"] = to["key"]
            stages[-1].update(end)
            gone[old["key"]] = to["key"]
            spec_now = {"stages": tff_stages.tidy(stages)}
            needs = tff_engine.declared_needs(session["sid"])
            theirs = [n["label"].lower() for n in needs
                      if n.get("stage") == old["key"]]
            session["did"] = _say(
                "stage_removed", "I took away {old}. Anybody in that stage is "
                "in the {new} stage now. ", old=old["name"], new=to["name"]
                ) + _stages_said(spec_now) + (_say(
                    "stage_needs_gone", " Only that stage needed {needs}, so "
                    "that's gone too.", needs=_join_readable(theirs))
                    if theirs else "")
            return dict(spec_now, stages_gone=gone, needs=[
                n for n in needs if n.get("stage") != old["key"]]), None
        else:
            said = set(re.findall(r"[a-z]+", raw.lower())) if "at" in walk else ()
            walk["at"], key = at, stages[at]["key"]
            part = next((p for p, words in tff_vocab.STAGE_PART_WORDS.items()
                         if set(said) & set(words)), None)
            if part == "next" and at < len(stages) - 1:
                return None, _say(
                    "stage_next_is", "{next} comes after {name}. You can add "
                    "another one after {name}, or take {next} away.",
                    next=stages[at + 1]["name"], name=stages[at]["name"])
            if part is None:
                return None, _say(
                    "stage_which_part", "For {name}, would you like to change what "
                    "it's called, how long it lasts, whether they're tucked "
                    "away, whether they have babies then, whether they need "
                    "their mother, or what comes next? Or take it away?",
                    name=stages[at]["name"])
            walk["todo"] = [[key, part]]
            return None, _ask_stage(walk)
        raw = rest
    said = _answer_stage(walk, raw)
    if said:
        return None, said
    spec_now = {"stages": tff_stages.tidy(stages)}
    session["did"] = _stages_said(spec_now)
    return dict(spec_now, stages_gone=gone), None


def _edit_one_need(save_path, session, raw):
    """One answer about an animal's needs. (the needs to save, None), or (None,
    the next question)."""
    care = _care_now(session["sid"])
    stages = tff_stages.stages_of(SPECIES_DATA[session["sid"]]["spec"])
    needs = [dict(n) for n in tff_engine.declared_needs(session["sid"])]
    labels = [n["label"] for n in needs]
    walk = session.setdefault("walk", {})
    op, rest = _walk_op(raw)
    if "new" in walk or (op == "add" and rest):
        walk.setdefault("new", {})
        need, said = _new_need(walk, raw if op != "add" else rest, needs, care,
                               () if any("quiet" in s for s in stages) else stages)
        session["did"] = "" if said else _need_as_said(need, stages)
        return (None, said) if said else (needs + [need], None)
    if op == "add":
        return None, _edit_first_need(session)
    at, part = walk.get("at"), walk.get("part")
    if part is None:
        at = at if at is not None and op else _find_one(labels, rest) \
            if at is None else at
        if op == "remove" or walk.get("do") == "remove":
            if at is None:
                walk["do"] = "remove"
                return None, _say("edit_walk_which", "Which one? If they have "
                                  "numbers, the number will do.")
            session["did"] = _say("edit_removed", "I took away {what}.",
                                  what=labels[at].lower())
            return needs[:at] + needs[at + 1:], None
        if at is None:
            return None, _edit_list_ask(session, "needs", "")
        said = set(re.findall(r"[a-z]+", raw.lower())) if "at" in walk else ()
        walk["at"] = at
        part = walk["part"] = next((p for p, words in
                                    tff_vocab.NEED_PART_WORDS.items()
                                    if set(said) & set(words)), None)
        if part is None:
            walk.pop("part")
        return None, {
            "word": lambda: _ask_need_word(labels[at]),
            "time": lambda: _ask_need_time() + " " + _say(
                "need_ask_or_learn", "Or say they learn it, and keep it."),
            "name": lambda: _say("need_ask_name", "What would you like to call "
                                 "it?"),
            "stage": lambda: _ask_need_stage(stages),
        }.get(part, lambda: _need_as_said(needs[at], stages) + " " + _say(
            "edit_need_which", "Would you like to change what you do, how long "
            "it lasts, who needs it, or what it's called? Or take it away?"))()
    said = _change_need(save_path, needs, needs[at], part, raw, care,
                        session["sid"])
    session["did"] = _need_as_said(needs[at], stages)
    return (None, said) if said else (needs, None)


def _care_now(sid):
    return ((SPECIES_DATA.get(sid) or {}).get("spec") or {}).get(
        "care_action_label")


def _edit_one_of(save_path, session, field, label, raw):
    """One answer about a list. (values to save, None), or (None, the next
    question). Nothing goes that wasn't named."""
    if field == "needs":
        needs, said = _edit_one_need(save_path, session, raw)
        return (None, said) if said else ({"needs": needs}, None)
    if field == "stages":
        return _edit_stages(session, raw)
    items = _edit_items(session, field)
    if _paging_intent(raw) == "next":
        start = session.get("from", 0) + _edit_page(field)
        return None, _edit_list_ask(session, field, label,
                                    start if start < len(items) else 0)
    if field == "pet_responses":
        raw = re.sub(r"\b%s\b" % re.escape(_the_animal(session)), "{name}", raw,
                     flags=re.I)
    did, said = _walk_list(session, items, raw)
    if not did:
        return None, said or _edit_list_ask(session, field, label)
    op, at, value = did
    if value and field not in _EDIT_PROSE:
        value = value.strip(" .,!?")
    old = items[at] if at is not None else ""
    session["did"] = {
        "add": lambda: _say("edit_added", "I added {what}.",
                            what=value.rstrip(".")),
        "remove": lambda: _say("edit_removed", "I took away {what}.",
                               what=old.rstrip(".")),
        "change": lambda: _say("edit_changed", "It's {new} now, instead of {old}.",
                               new=value.rstrip("."), old=old.rstrip(".")),
    }[op]()
    from tff_species_author import _as_lines, resolve_room_type
    given = _as_lines(_rooms_to_types(value) if field == "compatible_room_types"
                      else value, prose=field in _EDIT_PROSE)
    if op != "remove" and not given:
        return None, _edit_list_ask(session, field, label)

    def done_to(some, given=given):
        """`some` of the list, with this one thing done to it."""
        out = [y for x in some for y in (
            [x] if x != old or op == "add" else given if op == "change" else [])]
        return out + [g for g in given if op == "add" and g not in out]

    if field == "names":
        data = SPECIES_DATA.get(session["sid"]) or {}
        girls, boys = (op == "add" and _split_gendered_names(value)) or (
            given, given)
        both = [(data.get(p) or [], names) for p, names in (
            ("name_pool_f", girls), ("name_pool_m", boys))]
        new = [done_to(had, names) for had, names in both]
        if all(new) or op != "remove":
            return {"names_female": new[0], "names_male": new[1]}, None
        items = [old]                   # the last girl's name, or the last boy's
    if field == "build_recipe" and op != "remove":
        if op == "change" and value.strip().isdigit():
            value = "%s %s" % (old.rsplit(" ", 1)[0], value)
        given, bad = _parse_build_recipe(value)
        keep = [x for x in items if x != old]
        return (None, bad) if bad else ({field: dict(
            _parse_build_recipe(", ".join(keep))[0] or {}, **given)}, None)
    new = done_to(items) if field != "names" else []
    if not new and field != "disabilities":     # none at all is fine for those
        session["walk"] = {}
        return None, _say("edit_one_last", "That's the only one they have, so I'll "
                          "keep it. You could add another first, or change it.")
    if field == "meters":
        from tff_room_author import _build_meters
        had = dict(zip(items, tff_engine.ROOM_TYPES[session["rid"]]["meters"]))
        if op == "change":              # the same thing, called something else
            had = {given[0] if k == old else k: dict(m, label=given[0])
                   if k == old else m for k, m in had.items()}
        return {field: [had.get(x) or _build_meters({field: x})[0]
                        for x in new]}, None
    if field == "build_recipe":
        return _room_edit_values_for(field, ", ".join(new))
    if field == "species":
        from tff_room_author import resolve_house_species
        for x in given:
            if not resolve_house_species({field: x}):
                return None, _say("edit_no_critter", "I couldn't find a critter "
                                  "called '{token}' to change. Your critters are: "
                                  "{options}.", token=x,
                                  options=_loaded_species_list())
        return {field: ", ".join(new)}, None
    if field == "compatible_room_types":
        by_name = {s.get("name", t): t for t, s in tff_engine.ROOM_TYPES.items()}
        new = [by_name.get(x, x) for x in new]
        # One it doesn't know goes by itself: the writer says which there are.
        new = [x for x in new if x not in tff_engine.ROOM_TYPES
               and not resolve_room_type(x)] or new
    return {field: new}, None


def _edit_straight_to(session, rest, field_of):
    """'edit cat colours', 'edit moth nectar': straight to that part."""
    session["field"] = field_of(rest) if rest else None
    if rest and not session["field"] and session.get("sid"):
        at = _find_one(_edit_items(session, "needs"), rest)
        if at is not None:
            session["field"], session["walk"] = "needs", {}
            return _edit_one_need("", session, rest)[1]
    return ""


def _edit_ask_again(session, field):
    """The question for this field, from its start; the session is ready for
    the answer."""
    room = session.get("rid")
    label = (_room_field_words() if room else _critter_field_words())[1].get(
        field, field)
    if _edit_items(session, field) is None:
        return (_room_edit_ask_value(room, field) if room
                else _edit_ask_value(session["sid"], field))
    return _edit_list_ask(session, field, label)


def _edit_ask_value(sid, field_key):
    label = _critter_field_words()[1].get(field_key, field_key)
    return _say("edit_ask", "For {critters}, {thing}. Right now it's {current}. "
                            "What would you like it to be?",
                critters=_species_word_plural(sid), thing=label,
                current=_edit_field_current(sid, field_key))
def _room_list_of(save_path):
    """The player's actual rooms, for a message that has to tell them apart
    from room TYPES."""
    try:
        rooms = [r.get("name", "?") for r in _load(save_path).get("rooms", [])]
    except Exception:
        rooms = []
    return ", ".join(rooms) if rooms else "none yet"
def _start_edit_session(save_path, rest, who=""):
    text = (rest or "").strip()
    if not text:
        return _say("edit_which", "What shall we change? An animal, like 'edit "
                    "chinchilla', a kind of room, like 'edit the grain bin', or "
                    "one of the park's settings, like 'change how fast life goes'.")
    low = text.lower()
    # "edit room", "edit room type", "edit the lamp room type": they've said it's a
    # room. This comes before the dials, or a bare 'edit room' is asked whether
    # they mean how many friendships are checked, or how well kept a room is.
    said = re.fullmatch(r"(?:kinds? of )?rooms?(?: (?:types?|kinds?))?(?: (.+))?", low)
    if said:
        return _begin_room_edit(save_path, text[said.start(1):]
                                if said[1] else "", who)
    # A park dial, if the phrase names one. Tried first because the names are
    # distinctive sentences ('how fast life goes'), so it cannot shadow a
    # critter or a room -- and returns None when it isn't one, falling straight
    # through to everything below.
    _dial = _begin_setting_edit(save_path, text, who)
    if _dial is not None:
        return _dial
    # Explicit kind wins, so 'edit critter X' never has to guess.
    if low.startswith(("critter ", "animal ", "creature ")):
        return _begin_critter_edit(save_path, text.split(None, 1)[1], who)
    # A ROOM YOU OWN is not the same thing as the room TYPE it was built from.
    # `edit Indoor 1` used to resolve straight to the indoor TYPE and announce
    # "Editing the Indoor room" -- wording that reads like the room you just
    # named. A player renaming their room that way writes the room's name into
    # the template, and every room built from it afterwards comes out
    # "Indoor 1 1", "Indoor 1 2". That is exactly how this park's indoor type
    # ended up called "Indoor 1". So: if the phrase names a real room, say so,
    # and offer both roads instead of picking one silently.
    state_for_rooms = _load(save_path)
    # An animal, by its own name, before any room it only reminds you of: 'bird'
    # is a word for an aviary too, and 'edit bird' talked about Aviary 7.
    sid, _sr = _resolve_species_in_phrase(text)
    if sid and not any(
            _name_in_phrase(r.get("name", ""), _name_key(text)) for r in [
                *state_for_rooms.get("rooms", []), *ROOM_TYPES.values()]):
        return _begin_critter_edit(save_path, text, who)
    room_hit = _resolve_room(state_for_rooms, text)
    if room_hit is not None:
        return _say(
            "edit_room_or_type",
            "'{token}' is your room. Renaming just that one: 'rename {token} "
            "to <new name>' -- or 'remember {token} as <name>' for a name only "
            "you use. If you meant the {kind} room TYPE (the template -- it "
            "changes every {kind} room you build from now on), say 'edit type "
            "{kind}'.",
            token=room_hit["name"],
            kind=tff_engine.ROOM_TYPES.get(
                room_hit.get("type", ""), {}).get(
                    "name", room_hit.get("type", "room")))
    if low.startswith("type "):
        return _begin_room_edit(save_path, text[5:].strip(), who)
    rid, _rr = _resolve_room_type_in_phrase(text)
    if sid and rid:
        # The same name is BOTH a critter and a room -- ask, exactly like bare
        # 'make' asks "a critter or a room?". No guessing.
        _set_edit_session(save_path, {"disambig": text, "sid": sid, "rid": rid}, who)
        return _say("edit_which_kind", "Did you mean the {name} room, or the "
                    "{name} critter? Just say 'room' or 'critter'.", name=text)
    if sid:
        return _begin_critter_edit(save_path, text, who)
    if rid:
        # `edit aquatic` -- a bare TYPE name -- is the documented way to edit a
        # template, and stays. But a room INSTANCE is named after its type plus
        # a number ("Indoor 1"), so that phrase reads as "edit my room" and used
        # to fall through to the template the moment no room by that name
        # existed (say, because it had been renamed). That is how this park's
        # indoor type ended up called "Indoor 1": a room's name written into the
        # thing every future room is built from.
        #
        # The tell is the leftover: nothing after the type name (edit aquatic),
        # or a field name (edit aquatic name), means the template was meant. Any
        # OTHER leftover -- a number, a word -- means they were naming a room.
        leftover = (_rr or "").strip()
        if leftover and _edit_room_field_key(leftover) is None:
            kind = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
            return _say(
                "edit_type_confirm",
                "There's no room called '{token}' in your park. There IS a "
                "{kind} room TYPE -- the template every {kind} room is built "
                "from, so changing it affects every one you build from now on. "
                "If that's what you meant, say 'edit type {kind}'. Your rooms "
                "right now: {rooms}.",
                token=text, kind=kind, rooms=_room_list_of(save_path))
        return _begin_room_edit(save_path, text, who)
    # 'turn ambient off' -- the switch named, with the direction on the END.
    # `turn` belongs to the settings verb, so the whole tail arrived here as
    # one token, 'ambient off', and matched nothing: no critter, no room, no
    # dial by that name. The play log has this refusal five separate times over
    # four days, each followed by giving up and typing 'mute ambient'.
    _swap = _onoff_target(text)
    if _swap:
        return mute(save_path, _swap[0], who, quiet=_swap[1])
    return _say("edit_no_target", "I couldn't find a critter, a room or a "
                                  "park setting called '{token}'. Your "
                                  "critters: {crit}. Your rooms: {rooms}. "
                                  "Say 'settings' to hear the park's dials.",
                token=text, crit=_loaded_species_list(), rooms=_loaded_room_list())
def _edit_values_for(field_key, value):
    """Turn a field + a plain answer into the values dict update_species wants.
    Returns (values, None) or (None, hint) when the answer can't be read."""
    v = (value or "").strip()
    if field_key == "description":
        # The species-level write-up. Prose, taken verbatim -- the only edit
        # field that is one piece of writing rather than a pool to split.
        if not v:
            return None, _say(
                "edit_hint_description",
                "Tell me what they are, in as many words as you like -- the "
                "shape of them, how they move.")
        return {"description": v}, None
    if field_key == "care_action_label" and _is_skip(v):
        return {field_key: "Pet"}, None
    if field_key == "care_action_label":
        word, hint = _care_word(v)
        if hint:
            return None, hint
        return {"care_action_label": word}, None
    if field_key == "babies_word":
        parts = [p.strip() for p in re.split(r"[,/]| or ", v) if p.strip()]
        parts = [_strip_lead(p.lower(), ("a", "an", "the")).strip() for p in parts]
        if not parts:
            return None, _say("edit_hint_litter_word", "Try a word like 'litter', 'clutch', or 'brood'.")
        sing = parts[0]
        plur = parts[1] if len(parts) > 1 else _pluralize_word(sing)
        return {"litter_label": sing, "litter_label_plural": plur}, None
    if field_key in _LASTS_FIELDS:
        try:
            return {field_key: int(tff_engine.parse_duration(v))}, None
        except (ValueError, TypeError):
            return None, _say(
                "critter_bad_duration",
                "Try a length of time, like '2 hours' or '3 days'.")
    if field_key == "growth_pace":
        low = v.lower()
        pace = ("fast" if any(w in low for w in ("fast", "quick", "speedy", "rapid"))
                else "slow" if "slow" in low
                else "normal" if any(w in low for w in ("normal", "medium", "average", "middl"))
                else None)
        if pace is None:
            return None, _say("edit_hint_pace", "Say 'fast', 'normal', or 'slow'.")
        return {"growth_pace": pace}, None
    if field_key == "name_generation":
        low = v.lower()
        if any(w in low for w in ("whole", "real", "pool", "gave", "kept", "keep", "plain")):
            return {"name_generation": "pool"}, None
        if any(w in low for w in ("blend", "mash", "mix", "made", "make up", "made-up", "markov", "new", "random")):
            return {"name_generation": "markov"}, None
        return None, _say("edit_hint_name_style", "Say 'whole names' or 'blended names'.")
    if field_key == "litter_size":
        got = _parse_litter(v)
        if not got:
            return None, _say("edit_hint_litter_size", "Try a number like '3', or a range like '1 to 4'.")
        lo, hi = got
        return {"min_babies": lo, "max_babies": hi}, None
    if field_key in ("affection_litter_bonus", "condition_litter_bonus"):
        m = re.search(r"-?\d+", v)
        if not m:
            return None, _say(
                "edit_hint_litter_bonus",
                "Try a number -- '0' turns it off, or '6' means up to 6 extra "
                "babies.")
        return {field_key: max(0, int(m.group()))}, None
    if field_key == "meter_draw":
        m = re.search(r"\d+(\.\d+)?", v)
        if not m:
            return None, _say(
                "edit_hint_meter_draw",
                "Try a number. 1 is an ordinary appetite, 0.5 is half as "
                "much, 3 is three times as much.")
        return {"meter_draw": max(0.0, float(m.group()))}, None
    if field_key == "most_at_birth":
        words = dict(_number_words(), twin=2, twins=2, triplets=3, quadruplets=4)
        n = next((int(w) if w.isdigit() else words[w] for w in re.findall(
            r"[a-z0-9]+", v.lower()) if w.isdigit() or w in words), 0)
        return ({field_key: n}, None) if n else (None, _say(
            "edit_hint_birth_most", "Try a number, like 2 for twins or 3 for "
            "triplets."))
    if field_key == "disability_family_mult":
        m = re.search(r"\d+(\.\d+)?", v)
        if not m:
            return None, _say("edit_hint_family_mult", "Try a number, like '3' "
                              "for three times as often, or '1' for no "
                              "difference.")
        return {field_key: max(0.0, float(m.group()))}, None
    if field_key in ("twin_chance", "disability_chance"):
        m = re.search(r"\d+(\.\d+)?", v)
        if not m:
            return None, _say("edit_hint_chance", "Try a percent like '10', or a chance like '0.1' (0 = never).")
        num = float(m.group())
        # A percent, like 10 -> 0.10, unless it's written as a part of one:
        # '1%' used to mean every single time.
        if num > 1 or "." not in m.group() or re.search(r"%|per ?cent", v):
            num = num / 100.0
        return {field_key: max(0.0, min(1.0, num))}, None
    if field_key == "disabilities":
        return {"disabilities": v}, None
    if field_key == "sex_words":
        parts = [p.strip() for p in re.split(r"[,/]| and | & ", v) if p.strip()]
        if len(parts) < 2:
            return None, _say("edit_hint_sex_words", "Give two words -- female first, like 'hen, rooster'.")
        return {"sex_label_female": parts[0], "sex_label_male": parts[1]}, None
    if field_key == "name":
        nm, _, plural = (p.strip(" .,!?") for p in v.partition("/"))
        if not nm:
            return None, _say("edit_hint_name", "Give them a name, like 'chinchilla'.")
        return {"name": nm, "name_plural": plural or _pluralize_word(nm)}, None
    return None, _say("edit_hint_unknown_field", "I'm not sure how to change that.")
def _says_cancel(low):
    """'cancel', or a slip of the fingers near it. 'cansel' was taken as the
    word for giving a moth nectar, twice (23 and 25 Dec 2026). Backing out loses
    nothing, so a slip is safe to read as one; 'candle' is not near enough."""
    return low in _session_words('cancel') or (
        " " not in low and low.startswith("ca")     # not 'chance'
        and difflib.SequenceMatcher(None, low, "cancel").ratio() >= 0.8)
def _same_list_again(session, raw, field_named):
    """The list they were just changing, when the next thing they say is 'add
    frost' or 'remove black'. That used to be lost: 'remove black' left the
    questions altogether and went looking for a ROOM called black."""
    op, rest = _walk_op(raw)
    last = session.get("last")
    return last if (op and last and _edit_items(session, last) is not None
                    and field_named(rest) is None
                    and not (session.get("sid") and _edit_group(rest.lower()))
                    ) else None
def _advance_edit_session(save_path, session, text, who=""):
    # Waiting to be told room-or-critter (an ambiguous 'edit <name>')?
    if session.get("disambig"):
        return _resolve_edit_disambig(save_path, session, text, who)
    # A settings session likewise.
    if session.get("setting"):
        return _advance_setting_session(save_path, session, text, who)
    # A room-edit session runs its own parallel handler.
    if session.get("rid"):
        return _advance_room_edit_session(save_path, session, text, who)
    sid = session.get("sid")
    raw = (text or "").strip()
    low = raw.lower().strip(" .,!?")
    # 'no' is how you say you're done, unless it's the answer to a question.
    asked = session.get("walk") or {}
    if (low in _session_words('done') and not asked.get("maybe") and not (
            asked.get("todo") and low in _deny_words())) or _says_cancel(low):
        _set_edit_session(save_path, None, who)
        return _say("edit_done", "All done editing {critter}. They're all set.",
                    critter=_species_word_plural(sid))
    field = session["field"] = session.get("field") or _same_list_again(
        session, raw, _edit_field_key)
    if not field:
        if low in _affirm_words():
            return _edit_menu(sid)
        part = _edit_group(low) or _edit_group(_walk_op(raw)[1].lower())
        if part:
            return part
        fk = _edit_field_key(raw)
        if fk is None:
            # Not a field -- but plainly a command? Then they've moved on, and
            # holding them here is the "locked in" experience. Checked AFTER
            # the field lookup, so a real answer ('care word') always wins.
            if _walkthrough_escape(raw):
                _set_edit_session(save_path, None, who)
                return _left_walkthrough(save_path, raw, who)
            return _say("edit_unknown_field", "I'm not sure which bit that is.") \
                + " " + _edit_menu(sid)
        session["field"] = fk
        said = _edit_ask_again(session, fk)
        _set_edit_session(save_path, session, who)
        return said
    label = _critter_field_words()[1].get(field, field)
    if low in _session_words('back'):
        said = _edit_ask_again(session, field)
        _set_edit_session(save_path, session, who)
        return said
    if _edit_items(session, field) is not None:
        values, said = _edit_one_of(save_path, session, field, label, raw)
        if said:
            session.pop("did", None)
            _set_edit_session(save_path, session, who)
            return said
    else:
        values, hint = _edit_values_for(field, raw)
        if values and "care_action_label" in values:
            word = values["care_action_label"].lower()
            for n in tff_engine.declared_needs(sid):
                if (n.get("verb_present") or "").strip().lower() == word:
                    values, hint = None, _say(
                        "care_word_taken", "I can't use that word. {why} What "
                        "else could you call it? (Or 'you pick' for petting.)",
                        why=_say("word_job_same", "It's already {job}.",
                                 job=_say("word_job_need",
                                          "what you do for their {need}",
                                          need=n["label"].lower())))
                    break
    if values and field == "name" and _resolve_species(
            values["name"].lower()) not in (None, sid):
        values, hint = None, _say("edit_name_taken", "There's already one called "
                                  "that.")
    if values is None:
        return _say("edit_bad_value", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=hint)
    from tff_species_author import update_species
    ok, err = update_species(sid, values)
    if err:
        return _say("edit_bad_value", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=err)
    session["last"], session["field"], session["walk"] = field, None, {}
    did = session.pop("did", "").replace("{name}", _the_animal(session))
    _set_edit_session(save_path, session, who)
    if did:
        return _say("edit_did", "{what} Anything else you'd like to change?", what=did)
    return _say("edit_saved", "I changed {thing} for {critters}. Anything else "
                              "you'd like to change?",
                critters=_species_word_plural(sid), thing=label)
@_needs("animals")
def _begin_critter_edit(save_path, phrase, who=""):
    sid, remainder = _resolve_species_in_phrase(phrase)
    if sid is None:
        return _say("edit_no_critter", "I couldn't find a critter called "
                    "'{token}' to change. Your critters are: {options}.",
                    token=phrase, options=_loaded_species_list())
    session = {"sid": sid}
    said = _edit_straight_to(session, remainder, _edit_field_key)
    field = session["field"]
    said = said or (_edit_ask_again(session, field) if field else _edit_menu(sid))
    _set_edit_session(save_path, session, who)
    return said
@_needs("animals")
def _begin_room_edit(save_path, phrase, who=""):
    rid, remainder = _resolve_room_type_in_phrase(phrase)
    if not phrase:
        return _say("edit_which_room", "Which one? Say 'edit' and its name. Your "
                    "rooms are: {options}.", options=_loaded_room_list())
    if rid is None:
        return _say("edit_no_room", "I couldn't find a room called '{token}' to "
                    "change. Your rooms are: {options}.",
                    token=phrase, options=_loaded_room_list())
    session = {"rid": rid}
    _edit_straight_to(session, remainder, _edit_room_field_key)
    field = session["field"]
    said = _edit_ask_again(session, field) if field else _room_edit_menu(rid)
    _set_edit_session(save_path, session, who)
    return said
def _resolve_edit_disambig(save_path, session, text, who=""):
    low = (text or "").strip().lower().strip(" .,!?")
    if low in _session_words('done'):
        _set_edit_session(save_path, None, who)
        return _say("edit_no_changes", "Okay -- no changes made.")
    if "room" in low:
        return _begin_room_edit(save_path, session.get("disambig", ""), who)
    if any(w in low for w in ("critter", "animal", "creature", "beast")):
        return _begin_critter_edit(save_path, session.get("disambig", ""), who)
    name = session.get("disambig", "that")
    return _say("edit_which_kind", "Did you mean the {name} room, or the {name} "
                "critter? Just say 'room' or 'critter'.", name=name)
def _loaded_room_list():
    names = [d.get("name", rid) for rid, d in tff_engine.ROOM_TYPES.items()]
    return ", ".join(names) if names else "none yet"
def _edit_room_field_key(phrase):
    """Words come from park_words/room_fields.txt."""
    typed, labels = _room_field_words()
    raw = (phrase or "").strip().lower().strip(" .,!?")
    hit = tff_vocab.resolve_field(raw, typed, labels, exact_only=True)
    if hit:
        return hit
    p = _strip_lead(raw, ("their", "the", "a", "an", "its", "our")).strip()
    return tff_vocab.resolve_field(p, typed, labels)
def _room_edit_field_current(rid, key):
    spec = tff_engine.ROOM_TYPES.get(rid, {})
    if key == "name":
        return spec.get("name", rid)
    if key == "description":
        return spec.get("description", "not set yet")
    if key == "default_slots":
        return str(spec.get("default_slots", 4))
    if key == "treasure_cost":
        return str(spec.get("treasure_cost", 0))
    if key == "species":
        # Only asked when there are none, and that means anybody: an empty
        # allowed_species is OPEN, not a gap.
        return "anybody at all"
    return "not set yet"
def _room_edit_menu(rid):
    opts = ", ".join(lbl for lbl, _ in _room_edit_field_labels())
    name = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
    # Some type names already end in "room" ("server room"), and the template
    # said "Editing the server room room".
    label = name if name.strip().lower().endswith("room") else name + " room"
    return _say("room_edit_menu", "Editing the {room} template. You can change "
                "its: {options}. Say one -- like 'name' -- or 'done'.",
                room=label, options=opts)
def _room_edit_ask_value(rid, key):
    label = _room_field_words()[1].get(key, key)
    name = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
    return _say("room_edit_ask", "Okay -- the {room}'s {thing}. What should it be "
                "now? (right now: {current})", room=name, thing=label,
                current=_room_edit_field_current(rid, key))
def _room_edit_values_for(field_key, value):
    v = (value or "").strip()
    if field_key == "name":
        nm = v.strip(" .,!?")
        return ({"name": nm}, None) if nm else (None, "Give the room a name.")
    if field_key == "description":
        return {"description": v}, None
    if field_key == "meters":
        return {"meters": v}, None
    if field_key == "species":
        return ({"species": v}, None) if v else (
            None, "Name at least one animal, like 'glimmer' or 'fish, snail'.")
    if field_key == "build_recipe":
        # Wrapped under the field name: the updater looks for
        # values["build_recipe"], so handing back the bare recipe made it find
        # nothing, change nothing, and still say "changed".
        parsed, err = _parse_build_recipe(v)
        return (None, err) if err else ({"build_recipe": parsed}, None)
    if field_key in ("default_slots", "treasure_cost"):
        m = re.search(r"\d+", v)
        if not m:
            return None, "Try a number, like '6'."
        return {field_key: int(m.group())}, None
    return None, "I'm not sure how to change that."
def _advance_room_edit_session(save_path, session, text, who=""):
    rid = session.get("rid")
    raw = (text or "").strip()
    low = raw.lower().strip(" .,!?")
    name = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
    if low in _session_words('done') and not (session.get("walk") or {}).get("maybe"):
        _set_edit_session(save_path, None, who)
        return _say("room_edit_done", "All done with the {room} room. Set.",
                    room=name)
    field = session["field"] = session.get("field") or _same_list_again(
        session, raw, _edit_room_field_key)
    if not field:
        fk = _edit_room_field_key(raw)
        if fk is None:
            if _walkthrough_escape(raw):
                _set_edit_session(save_path, None, who)
                return _left_walkthrough(save_path, raw, who)
            opts = ", ".join(lbl for lbl, _ in _room_edit_field_labels())
            return _say("room_edit_unknown", "I can change the room's: {options}. "
                        "Which one? (Or say 'done'.)", options=opts)
        session["field"] = fk
        said = _edit_ask_again(session, fk)
        _set_edit_session(save_path, session, who)
        return said
    label = _room_field_words()[1].get(field, field)
    if low in _session_words("back"):
        said = _edit_ask_again(session, field)
        _set_edit_session(save_path, session, who)
        return said
    if _edit_items(session, field) is not None:
        values, said = _edit_one_of(save_path, session, field, label, raw)
        if said:
            session.pop("did", None)
            _set_edit_session(save_path, session, who)
            return said
    else:
        values, hint = _room_edit_values_for(field, raw)
        if values and field == "name" and _resolve_room_type(
                values["name"], synonyms=False) not in (None, rid):
            values, hint = None, _say("edit_name_taken", "There's already one "
                                      "called that.")
    if values is None:
        return _say("room_edit_bad", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=hint)
    from tff_room_author import update_room_type
    ok, err = update_room_type(rid, values)
    if err:
        return _say("room_edit_bad", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=err)
    session["last"], session["field"], session["walk"] = field, None, {}
    did = session.pop("did", "")
    _set_edit_session(save_path, session, who)
    # room name may have changed; re-read for the reply.
    name = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
    # What happened to the ROOMS goes first and the prompt goes last: the
    # last thing a screen reader says is the thing you have to answer, and
    # "Anything else?" landing in the middle of the news reads like a stumble.
    # "Snails stayed on the list" and "I took away snail" can't both be true.
    kept = _species_kept_home(rid, values)
    return _rooms_caught_up(save_path, rid) + kept + (
        _say("edit_did", "{what} Anything else you'd like to change?",
             what="" if kept else did).lstrip() if did else _say("room_edit_saved", "I changed the {room}'s {thing}. "
                                "Anything else you'd like to change?",
                                room=name, thing=label))
def _species_kept_home(rid, values):
    """Say which animals STAYED on this room type's guest list because it is
    the only home they have, or ''. Appended to the confirmation of the edit.

    Nothing here is new behaviour. `remove_room_type_from_species` has always
    refused to strand a species -- its own docstring says the False comes back
    "so the caller can say so" -- and no caller ever did. So taking cats off
    the Indoor list answered "Lovely -- changed", kept them anyway, and the
    next Indoor room built still housed cats with nothing anywhere to explain
    it. That is the same silence _rooms_caught_up exists to end, one field
    along: the edit was honest about the template and mute about the animals.
    """
    if not values or values.get("species") in (None, ""):
        return ""
    try:
        from tff_room_author import resolve_house_species
        asked = set(resolve_house_species(values) or ())
        if not asked:
            return ""                       # 'you pick' -- nothing was dropped
        kept = sorted(_species_word_plural(sid)
                      for sid in room_type_compatible_species(rid)
                      if sid not in asked)
    except Exception:                       # pragma: no cover
        return ""                           # a reply that can't be embellished
    if not kept:
        return ""
    name = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
    return _say("room_edit_species_kept",
                "{names} stayed on the list - the {room} is the only home "
                "they have.",
                names=_join_readable(kept), room=name) + NEWS_SEP
def _rooms_caught_up(save_path, rid):
    """Say what the rooms ALREADY BUILT from this type just gained or lost, or
    ''. Appended to the confirmation of a room-type edit.

    The rooms have caught up by themselves since 2026-08-19 -- a room carries
    its own copy of its meters, and reconcile_room_meters brings them back in
    line every load. What was still missing was SAYING so. The keeper edited the
    Sunbeam Nook, was told "Lovely -- changed", and spent a morning on a room
    that appeared to be ignoring it; that half is fixed, and answering only
    about the invisible template is the same silence with a smaller radius.
    Nothing here is new behaviour -- reconcile_room_meters has always handed
    back exactly this, and nobody was reading it.

    Reconciled HERE rather than left to the next load, because the sentence has
    to be true when it is said. update_room_type has already re-read the types
    off disk, so ROOM_TYPES is current by the time we get here.
    """
    try:
        state = _load(save_path)
        gained, lost = {}, {}
        for room in state.get("rooms", []):
            if room.get("type") != rid:
                continue
            added, removed = tff_engine.reconcile_room_meters(room)
            for key in added:
                gained.setdefault(key, []).append(room.get("name", "a room"))
            for key in removed:
                lost.setdefault(key, []).append(room.get("name", "a room"))
        if not gained and not lost:
            return ""
        _save(state)
    except Exception:                       # pragma: no cover
        return ""                           # a reply that can't be embellished

    def _named(bag, key):
        # Rooms grouped by WHAT changed, so a park where every room gained the
        # same meter says it once. _cap_and_tally keeps a big park from
        # rebuilding the wall the roll-call caps exist to prevent.
        return _cap_and_tally(sorted(bag[key]), "room"), _meter_label(rid, key)

    # Each wording sits at its own _say call rather than being handed to a
    # helper as an argument. dev/hardcoded_sentences_smoke.py only exempts a
    # string it can SEE going into _say, and a default passed through a
    # parameter reads to it -- correctly -- as a sentence nobody can reword.
    lines = []
    for key in gained:
        rooms, things = _named(gained, key)
        if len(gained[key]) == 1:
            lines.append(_say("room_edit_rooms_gained_one",
                              "{rooms} now looks after {things} too, "
                              "starting full.", rooms=rooms, things=things))
        else:
            lines.append(_say("room_edit_rooms_gained_many",
                              "{rooms} now look after {things} too, "
                              "starting full.", rooms=rooms, things=things))
    for key in lost:
        rooms, things = _named(lost, key)
        if len(lost[key]) == 1:
            lines.append(_say("room_edit_rooms_lost_one",
                              "{rooms} no longer looks after {things}.",
                              rooms=rooms, things=things))
        else:
            lines.append(_say("room_edit_rooms_lost_many",
                              "{rooms} no longer look after {things}.",
                              rooms=rooms, things=things))
    # One per line: NVDA reads a run-on of near-identical sentences as one
    # blur, and these are exactly the kind that differ by a word.
    lines = [ln for ln in lines if ln]
    return (NEWS_SEP.join(lines) + NEWS_SEP) if lines else ""
# ----- "make a room": invent a new ROOM TYPE by answering questions --------- #
#
# The room-type counterpart to the species walkthrough above. Same shape: a few
# plain questions, one at a time, held on the save between turns; on the last
# answer tff_room_author.build_and_write_room_type lays the room type down --
# identical to a GUI-made one -- and, for each animal named, adds this room to
# that species' compatible_room_types so they can actually live there. This is
# what lets a custom species (a glimmer) get a home of its own instead of
# sharing the generic aquatic room.
# (field_key, announcement_key) -- prompt text lives in the announcements store,
# player-editable, exactly like the species questions above.
_ROOM_QUESTIONS = [
    ("name", "make_room_ask_name"),
    ("species", "make_room_ask_species"),
    ("meters", "make_room_ask_meters"),
    # Appended, never inserted: the step is an INDEX, so a question added in
    # the middle re-points every session already in flight -- the exact silent
    # mis-filing _heal_species_step exists to undo next door.
    ("build_recipe", "make_room_ask_recipe"),
]
_ROOM_QUESTION_BY_KEY = {key: ann for key, ann in _ROOM_QUESTIONS}
def _known_build_items():
    """Every item a recipe may name, lowercased -> the pool's own spelling.
    Both dig pools, because a recipe may ask for either."""
    out = {}
    for pool in (getattr(tff_engine, "ITEMS_COMMON", []) or [],
                 getattr(tff_engine, "ITEMS_UNCOMMON", []) or []):
        for item in pool:
            name = str(item).strip()
            if name:
                out.setdefault(name.lower(), name)
    return out
def _parse_build_recipe(text):
    """'moss 5, dewdrop 4, pinecone 2' -> ({'moss': 5, ...}, None).

    Returns (None, plain-English reason) if it can't. Deliberately forgiving in
    the ways someone actually types: the number may come first ('5 moss'), a
    part with no number means one of it, and the items are matched against the
    real dig pools so a typo is caught HERE, with a suggestion, rather than
    written into a room type nobody can ever build.

    Multi-word items are the reason this isn't a one-line split: 'fabric scrap'
    and 'mushroom cap' are both real, so the count is peeled off each part and
    whatever is left is the item's name.
    """
    known = _known_build_items()
    recipe, misses = {}, []
    for part in re.split(r"[,;]+|\band\b", str(text or "")):
        part = part.strip().strip(".!?")
        if not part:
            continue
        count = 1
        m = re.match(r"^(\d+)\s+(.*)$", part) or re.match(r"^(.*?)\s+(\d+)$", part)
        if m:
            a, b = m.group(1), m.group(2)
            count = int(a) if a.isdigit() else int(b)
            part = (b if a.isdigit() else a).strip()
        part = _strip_lead(part.lower(), ("a", "an", "the", "some")).strip()
        if not part:
            continue
        name = known.get(part) or known.get(part.rstrip("s"))
        if not name:
            # difflib rather than _partial_matches: a typo ('dewdrp') is a
            # near-MISS, not a partial of anything, so prefix matching finds
            # nothing. Items are short and the pool is small, so this is cheap.
            close = difflib.get_close_matches(part, list(known), n=1, cutoff=0.7)
            misses.append((part, known[close[0]] if close else ""))
            continue
        recipe[name] = max(1, min(99, count))
    if misses:
        first, near = misses[0]
        if near:
            return None, _say(
                "make_room_recipe_unknown_near",
                "I don't know of '{item}' to build with. Did you mean "
                "'{near}'? You can dig for it in the park.",
                item=first, near=near)
        return None, _say(
            "make_room_recipe_unknown",
            "I don't know of '{item}' to build with. Say 'items' to see what "
            "there is to dig up.", item=first)
    if not recipe:
        return None, _say(
            "make_room_recipe_empty",
            "Tell me what it takes, like 'moss 5, dewdrop 4' -- or say 'skip' "
            "to use the usual sticks and leaves.")
    return recipe, None
def _room_author_id(name):
    from tff_room_author import slugify_room_type_id
    return slugify_room_type_id(name)
def _get_room_session(save_path, who=""):
    return _open_draft(save_path, "_pending_room", who)
def _set_room_session(save_path, session, who=""):
    _keep_draft(save_path, "_pending_room", "room", session, who)
def _get_room_offer(save_path, who=""):
    return get_player_state(save_path, "_pending_room_offer", who)
def _set_room_offer(save_path, offer, who=""):
    set_player_state(save_path, "_pending_room_offer", offer, who)
def _start_room_session(save_path, trigger_text="", preset_species=None, who=""):
    """Begin the make-a-room walkthrough. A leftover word in the trigger is used
    the natural way: if it NAMES A KNOWN ANIMAL ('make a glimmer room') it presets
    who lives there; otherwise it's taken as the ROOM'S NAME ('make room shadow'
    -> a room called Shadow). Either way that question is then skipped, so the
    word the player already typed isn't asked for again."""
    answers = {}
    house = list(preset_species or [])
    seed = (trigger_text or "").strip()
    seed = re.sub(r"^(?:called|named)\s+", "", seed, flags=re.I).strip()
    seed = _unquote(seed)          # 'make a new room called "roost"' -- see _unquote
    lead = ""
    if not house and seed:
        sid = _resolve_species(seed)  # a known animal word in the trigger?
        if sid:
            house = [sid]
    if house:
        answers["species"] = house
        # NOT `who` -- that's the PLAYER now (sessions are per-player).
        dwellers = _join_readable(
            [_species_word_plural(s) for s in house])
        lead = f"A home just for {dwellers}. "
    elif seed:
        # Not an animal -> it's the room's name. Only preset it if it makes a
        # valid, not-already-taken room type; otherwise fall back to asking.
        rid = _room_author_id(seed)
        if rid and rid not in ROOM_TYPES:
            answers["name"] = seed[:1].upper() + seed[1:]
            lead = f"'{answers['name']}' it is. "
    # Ask the first question that ISN'T already answered by the trigger.
    step = 0
    while step < len(_ROOM_QUESTIONS) and _ROOM_QUESTIONS[step][0] in answers:
        step += 1
    step = min(step, len(_ROOM_QUESTIONS) - 1)
    _set_room_session(save_path, {"answers": answers, "step": step}, who)
    return lead + _ask_prompt(_ROOM_QUESTIONS[step][1])
def _advance_room_session(save_path, session, text, who=""):
    """Handle one answer inside an in-progress 'make a room' walkthrough: store
    it, ask the next question (skipping any preset answer), or build the room
    type. 'cancel' anywhere abandons it."""
    answer = (text or "").strip()
    if _says_cancel(answer.lower().strip(" .,!?")):
        _set_room_session(save_path, None, who)
        return _set_aside(save_path, session)

    answers = session.get("answers", {})
    step = session.get("step", 0)
    key = _ROOM_QUESTIONS[step][0]

    answer = _unquote(answer)
    _plain = answer.lower().strip(" .,!?")
    if _plain in _session_words("review"):
        return ("\n".join("  %s: %s" % (k.replace("_", " "), v if isinstance(v, str)
                                        else ", ".join(
                                            "%s %s" % x for x in v.items())
                                        if isinstance(v, dict) else
                                        ", ".join(v)) for k, v in answers.items()
                          if v) or _say("blurb_nothing_yet", "Nothing yet -- we're "
                                        "just getting started.")
                ) + "\n\n" + _ask_prompt(_ROOM_QUESTIONS[step][1])
    if _plain in _session_words("back"):
        # Partway through a list, it's that list they want again.
        if _ROOM_QUESTIONS[step][0] not in answers:
            step = max(0, step - 1)
        answers.pop(_ROOM_QUESTIONS[step][0], None)
        session["answers"], session["step"] = answers, step
        _set_room_session(save_path, session, who)
        return _ask_prompt(_ROOM_QUESTIONS[step][1])
    if key == "name":
        if not answer or _is_skip(answer):
            return _say("make_room_need_name",
                        "I do need a name for the room. What should this kind "
                        "of room be called? (Or say 'cancel'.)")
        rid = _room_author_id(answer)
        if not rid:
            return _say("make_room_bad_name",
                        "I couldn't make a name out of that -- try letters, "
                        "like 'grotto' or 'sky nest'.")
        if rid in ROOM_TYPES:
            return _say("make_room_name_taken",
                        "There's already a room called '{name}'. Pick a "
                        "different name.", name=answer)
        _same = _find_draft_named(save_path, answer, session)
        if _same:
            return _same
        answers["name"] = answer
    elif not _no_more(answer) and _plain in _affirm_words():
        return _is_there_another(_set_room_session, save_path, session, who)
    elif key == "species":
        if not _no_more(answer):
            from tff_room_author import resolve_house_species
            unknown = [p for p in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", answer)
                       if p and not resolve_house_species({"species": p})]
            everyone = _plain in _load_everyone_words() | {"anyone", "anybody"}
            if unknown and not everyone:
                return _say("make_room_unknown_animal", "I don't know any {who}. "
                            "Your animals are: {options}. Who should live there? "
                            "(Or 'you pick', for anybody.)",
                            who=_join_or(unknown), options=_loaded_species_list())
            # resolved to real ids at build time
            answers["species"] = answer if everyone else ", ".join(
                filter(None, (answers.get("species"), answer)))
            if not everyone:
                return _is_there_another(_set_room_session, save_path, session, who)
    elif key == "meters":
        if not _no_more(answer):
            answers["meters"] = ", ".join(
                filter(None, (answers.get("meters"), answer)))
            return _is_there_another(_set_room_session, save_path, session, who)
    elif key == "build_recipe":
        if _no_more(answer):
            answers.setdefault("build_recipe", {})  # {} -> the usual default
        else:
            parsed, err = _parse_build_recipe(answer)
            if err:
                return err                    # ask again, same step
            answers["build_recipe"] = dict(answers.get("build_recipe") or {},
                                           **parsed)
            return _is_there_another(_set_room_session, save_path, session, who)

    # Advance, skipping any question already answered (e.g. a preset species).
    step += 1
    while step < len(_ROOM_QUESTIONS) and _ROOM_QUESTIONS[step][0] in answers:
        step += 1
    if step < len(_ROOM_QUESTIONS):
        session["answers"], session["step"] = answers, step
        _set_room_session(save_path, session, who)
        return _ask_prompt(_ROOM_QUESTION_BY_KEY[_ROOM_QUESTIONS[step][0]])

    # All questions answered -- build it.
    from tff_room_author import build_and_write_room_type
    rid, err = build_and_write_room_type(answers)
    if err:
        _set_room_session(save_path, None, who)         # kept, to try again
        return _say("make_room_failed",
                    "Hmm, I couldn't finish making it: {why} You can try "
                    "again.", why=err)
    _drop_draft(save_path, session.get("draft"))
    name = ROOM_TYPES.get(rid, {}).get("name", rid)
    house = room_type_compatible_species(rid)
    # NOT `who` -- that's the PLAYER now (sessions are per-player).
    dwellers = (_join_readable([_species_word_plural(s) for s in house])
                if house else "any animal you'd like to add later")
    return _say("room_type_added",
                "Done -- the {kind} is a room you can build now, a home "
                "for {species}. Say 'build {kind_lower}' to raise one "
                "(dig for materials first if you're short).",
                kind=name, species=dwellers, kind_lower=name.lower())
def _heal_species_step(session):
    """Re-point a walkthrough that was saved under a DIFFERENT question list.

    The step is an INDEX, so inserting a question renumbers every one after
    it: a session paused at the last question came back pointing at the
    second-to-last, and the player's next answer was filed under the wrong
    field with the whole tail shifted behind it. Nothing warned anyone --
    the answers just landed in the wrong places, which is the same class of
    silent mis-filing that made a re-sent line become the growth pace.

    Sessions now carry the question KEYS they were started with, so a stale
    one is re-pointed by NAME. For a session saved before that (no keys),
    fall back to the first question whose answer is missing. Returns the
    healed session; writes the current keys in so this only ever runs once.
    """
    keys = [k for k, _ in _SPECIES_QUESTIONS]
    saved = session.get("keys")
    if saved == keys:
        return session
    step = int(session.get("step", 0) or 0)
    answers = session.get("answers") or {}
    new_step = None
    if saved and 0 <= step < len(saved):
        want = saved[step]
        if want in keys:
            new_step = keys.index(want)
    if new_step is None:
        for i, k in enumerate(keys):
            if not answers.get(_SPECIES_ANSWER_KEYS.get(k, k).split()[0]):
                new_step = i
                break
    session["step"] = min(len(keys) - 1,
                          new_step if new_step is not None else step)
    session["keys"] = keys
    return session
def _advance_species_session(save_path, session, text, who=""):
    """Handle one answer inside an in-progress 'make a critter' walkthrough:
    store it, then either ask the next question or build the species. Returns
    the reply for this turn. 'cancel' anywhere abandons it."""
    answer = (text or "").strip()
    # A kin marks its commands with '> ', and that marker rode into the
    # answers. The care question keeps only the FIRST WORD of what you say, so
    # "> pet" produced a species whose care word is literally ">", and whose
    # babies are called ">" and ">s" -- see the owl made on 2026-07-23.
    # tff_engine.tidy_pool_line has stripped this from pool files for exactly
    # the same reason; the walkthrough's own answers never did.
    while answer[:1] == ">":
        answer = answer[1:].lstrip()
    # Same story one step along: a name given in quote marks kept them.
    answer = _unquote(answer)
    if _says_cancel(answer.lower().strip(" .,!?")):
        _set_species_session(save_path, None, who)
        return _set_aside(save_path, session)

    session = _heal_species_step(session)
    answers = session.get("answers", {})
    step = session.get("step", 0)
    key = _SPECIES_QUESTIONS[step][0]

    # --- Ways OUT of a walkthrough that has gone wrong -------------------
    # Every one of these used to be swallowed as an answer to the current
    # question. Observed live: a player who'd lost track re-sent 'invent an
    # owl' to start over, and the walkthrough stored "invent an owl" as how
    # fast owls grow up and moved on. A flow you can't back out of turns one
    # slip into a ruined critter, and a shaky connection makes slips normal.
    _plain = answer.lower().strip(" .,!?")

    if _plain in _session_words('review'):
        return (_species_answers_so_far(answers) + "\n\n"
                + _species_question(session, step))

    # Looking around is not an answer. A walkthrough captures every line raw,
    # so a kin that sent a bare 'look' to orient itself had that word stored
    # as its species' write-up and the question marked answered -- the work
    # was gone and nothing said so. These are the only commands allowed
    # through mid-walkthrough: they change nothing, and no one has ever meant
    # a bare 'look' as a description. Everything else is still taken raw, so
    # prose answers are untouched.
    if _breaks_out_of_walkthrough(_plain, _species_step_field(session)):
        try:
            aside = look(save_path) if _plain != "help" else _help_text("making", save_path, who)
        except Exception:
            aside = ""
        nl = chr(10)
        again = _species_question(session, step)
        lead = "(Still making your %s -- that question again:)" % (
            answers.get("name") or "animal")
        return ((aside + nl + nl if aside else "") + lead + nl + again)

    from tff_species_author import _as_lines
    if key == "needs":
        # One at a time: what it is, what you do, how long. Then another?
        more = bool(answers.get("needs"))
        walk = session.pop("walk", None) or {"new": {}}
        if not walk["new"] and (_is_skip(answer) or _plain in (
                _session_words("none") | _session_words("done") | _deny_words())):
            if not _is_skip(answer):    # 'nothing', even when based on a cat
                answers.setdefault("needs", [])
            return _next_species_question(save_path, session, answers, step, who)
        if not (_plain in _session_words('back') and not walk["new"]):
            if _plain in _session_words('back'):
                said = _species_question(session, step)
            elif more and not walk["new"] and _plain in _affirm_words():
                said = walk["asked"] = _edit_first_need(session)
                session["walk"] = walk
            else:
                need, said = _new_need(walk, answer, answers.get("needs") or [],
                                       answers.get("care_action_label"),
                                       answers.get("stages"))
                if need:
                    answers["needs"] = (answers.get("needs") or []) + [need]
                    said = _need_as_said(need, answers.get("stages") or ()) + " " + _say(
                        "need_ask_more", "What else do they need? Or say that's "
                        "all.")
                    walk = {"new": {}}
                walk["asked"] = said
                session["walk"] = walk
            session["answers"] = answers
            _set_species_session(save_path, session, who)
            return said

    if key == "stages" and not (_is_skip(answer) and not session.get(
            "walk", {}).get("list")) and (
            "was" in session.get("walk", {}) or _plain not in _session_words('back')):
        walk = session.setdefault("walk", {"list": [], "todo": [["", "first"]]})
        if _plain in _session_words('back'):
            walk = session["walk"] = walk["was"]
            said = _ask_stage(walk)
        else:
            said = _answer_stage(walk, answer)
        if not said:
            answers["stages"] = tff_stages.tidy(session.pop("walk")["list"])
            return _stages_said(answers) + "\n\n" + _next_species_question(
                save_path, session, answers, step, who)
        walk["asked"] = said
        _set_species_session(save_path, session, who)
        return said

    if _plain in _session_words('back'):
        session.pop("walk", None)
        if step <= 0:
            return ("We're at the very first question, so there's nothing to go "
                    "back to.\n\n" + _species_question(session, 0))
        # Partway through a list, it's that list they want again.
        step -= not (key != "needs" and any(
            f in answers for f in _SPECIES_ANSWER_KEYS[key].split()))
        step -= _doesnt_arise(session, answers, step)
        for filled in _SPECIES_ANSWER_KEYS[_SPECIES_QUESTIONS[step][0]].split():
            answers.pop(filled, None)
        session["answers"], session["step"] = answers, step
        _set_species_session(save_path, session, who)
        return (_say("walkthrough_step_back",
                     "Alright, one step back -- forget what you said there.")
                + "\n\n" + _species_question(session, step))

    # Re-issuing the make command mid-walkthrough means "let me start over",
    # -- when it starts with making something: 'a kind of creature that glows'
    # is a description, and used to throw the animal aside --
    # never "that's my answer".
    if step > 0 and _peel_creation_lead(answer.lower())[0] and _creation_intent(answer):
        seed = (_creation_intent(answer) or (None, None))[1]
        _set_species_session(save_path, None, who)      # this one is kept
        again = _start_species_session(save_path, seed="", who=who)
        if seed:
            reply = _advance_species_session(
                save_path, _get_species_session(save_path, who), seed, who)
            return (_say("make_animal_restart",
                         "Starting a new animal from the top. The one you were "
                         "making is kept: say 'unfinished' to see it.")
                    + "\n\n" + reply)
        return (_say("make_animal_restart_hint",
                     "Starting a new animal from the top. The one you were "
                     "making is kept: say 'unfinished' to see it. (Say "
                     "'cancel' if you'd rather stop altogether.)")
                + "\n\n" + again)

    if key == "name":
        if not answer or _is_skip(answer):
            return _say("make_animal_need_name",
                        "I do need a name to get started. What should this "
                        "animal be called? (Or say 'cancel'.)")
        singular, plural = answer, ""
        for sep in ("/", " or ", ","):
            if sep in answer:
                a, b = answer.split(sep, 1)
                singular, plural = a.strip(), b.strip()
                break
        sid = _species_author_id(singular)
        if not sid:
            return _say("make_animal_bad_name",
                        "I couldn't make a name out of that -- try letters, "
                        "like 'owl' or 'sea dragon'.")
        if sid in SPECIES_DATA:
            return _say("make_animal_name_taken",
                        "There's already a {name} in the game. Pick a "
                        "different name.", name=singular)
        _same = _find_draft_named(save_path, singular, session)
        if _same:
            return _same
        answers["name"] = singular
        answers["name_plural"] = plural
        # Somebody already living here answers to this name. Not a refusal --
        # you may well want both, and the park keeps them apart: the bare name
        # is the animal, the plural and 'the ...' forms are the kind. But it
        # should never be a surprise, and the reverse is already refused
        # outright ("that's a kind of animal, pick something else"), so the
        # silence on this side was just an asymmetry nobody had noticed.
        _sharing = sorted({c.get("name") for c in all_creatures(_load(save_path))
                           if (c.get("name") or "").strip().lower()
                           == singular.strip().lower()})
        if _sharing:
            answers["_name_shared_with"] = _sharing[0]
    elif key == "about":
        if not _is_skip(answer) and answer:
            # MUD-style prose: what this KIND of creature is. Kept verbatim,
            # never split -- unlike every other pool answer, this is one piece
            # of writing and its commas and sentences are the author's.
            answers["description"] = answer.strip()
    elif key in ("room_type", "names", *_ASKED_FOR_ANOTHER):
        if not _no_more(answer):
            more = {}
            if _plain in _affirm_words():
                pass                    # yes, there's another: go on, then
            elif key == "room_type":
                # Check it actually names somewhere to live before storing it.
                # Unvalidated, this quietly accepted a re-sent list of COLOURS as
                # the habitat, and the critter ended up living wherever the
                # fallback put it. Re-asking costs one turn; a wrong home is
                # baked in until someone notices.
                from tff_species_author import resolve_room_type
                good = [resolve_room_type(p.strip()) for p in
                        re.split(r"[,\n]| and ", answer) if p.strip()]
                if not all(good):
                    return ("I don't know anywhere called that -- I've got "
                            + _room_type_menu() + ". Where should they live? "
                            "(Or 'you pick', or 'back'.)")
                more = {"compatible_room_types": good, "room_type": [answer]}
            elif key == "names":
                # A player who wants boy names and girl names WILL answer in one
                # breath -- "Luna, Athena ... for girls; Barnaby, Hoot ... for
                # boys" -- or a line for each. Otherwise it's one shared pool.
                both = [n.strip() for n in re.split(r"[,;\n/]| and ", answer)
                        if n.strip()]
                more = dict(zip(("names_female", "names_male"),
                                _split_gendered_names(answer) or (both, both)))
            else:
                # Never cut at a comma, but for colours: "wings that never fold,
                # so they rest open" had become two things to be born with.
                more = {_ASKED_FOR_ANOTHER[key]: _as_lines(re.sub(
                    r"(?<=[.!*])\s*/\s*", "\n", answer), prose=key != "colors")}
            for pool, lines in more.items():
                answers[pool] = list(dict.fromkeys(
                    (answers.get(pool) or []) + lines))
            # A list nobody ever rolls for is just a text file, so it gets a
            # real (small) chance until the next question sets one.
            if key == "disabilities":
                answers.setdefault("disability_chance",
                                   _DEFAULT_DISABILITY_CHANCE)
            session["answers"] = answers
            return _is_there_another(_set_species_session, save_path, session, who)
    elif key in _SPECIES_FINE_DETAIL_FIELDS:
        # The twelve later questions, all read by the same parser the `edit`
        # flow uses. An unreadable answer RE-ASKS with that parser's own hint
        # rather than being stored as junk -- the same choice the room question
        # above makes, and for the same reason: re-asking costs one turn, a
        # wrong value is baked in until somebody notices.
        if not _is_skip(answer) and answer:
            vals, hint = _edit_values_for(_SPECIES_FINE_DETAIL_FIELDS[key], answer)
            if vals is None:
                return _say("make_species_retry",
                            "{hint} (Or 'you pick' to leave it be, or 'back'.)",
                            hint=hint or "I couldn't read that one.")
            answers.update(vals)
    return _next_species_question(save_path, session, answers, step, who)


def _all_about(sid):
    """Everything a kind you already have is, as answers: 'you only have to say
    what's different' was said, and then nothing was kept."""
    data = SPECIES_DATA.get(sid)
    if not data:
        return {}
    spec = {k: v for k, v in (data.get("spec") or {}).items()
            if k not in ("id", "name", "name_plural", "text_directory")}
    return dict(spec, colors=data.get("colors"), descriptions=data.get("descriptions"),
                pet_responses=data.get("pet_responses"),
                disabilities=data.get("disabilities"),
                names_female=data.get("name_pool_f"),
                names_male=data.get("name_pool_m"),
                needs=[dict(n) for n in tff_engine.declared_needs(sid)])


def _doesnt_arise(session, answers, step):
    """How many can share a birth isn't worth asking of an animal that never
    has twins."""
    return step < len(_SPECIES_QUESTIONS) and _SPECIES_QUESTIONS[step][
        0] == "birth_most" and not dict(_all_about(session.get(
            "based_on")), **answers).get("twin_chance")


def _next_species_question(save_path, session, answers, step, who=""):
    """This question is answered: ask the next, or make the animal."""
    step += 1
    step += _doesnt_arise(session, answers, step)
    if step < len(_SPECIES_QUESTIONS):
        # Popped, not left in `answers` -- it is a note to the player, not a
        # field of the critter, and the builder should never see it.
        _shared = answers.pop("_name_shared_with", None)
        session["answers"], session["step"] = answers, step
        _set_species_session(save_path, session, who)
        _next = _species_question(session, step)
        if _shared:
            return (_say("make_species_name_shared",
                         "Just so you know: there's already someone here "
                         "called {name}, and they keep their name. Saying "
                         "'{name}' still means them; '{plural}' and 'the "
                         "{plural}' mean the new kind.",
                         name=_shared, plural=(answers.get("name_plural")
                                               or _pluralize_word(answers["name"])))
                    + chr(10) * 2 + _next)
        return _next

    # All questions answered -- build it.
    from tff_species_author import build_and_write_species
    session.pop("walk", None)
    values = dict(_all_about(session.get("based_on")), **answers)
    # A need that came from another animal, for a stage this one hasn't got, is
    # for all of them.
    keys = {s["key"] for s in values.get("stages") or ()}
    if values.get("needs"):
        values["needs"] = [n if n.get("stage") in keys else dict(n, stage="")
                           for n in values["needs"]]
    sid, err = build_and_write_species(values)
    if err:
        _set_species_session(save_path, None, who)      # kept, to try again
        return _say("make_animal_failed",
                    "Hmm, I couldn't finish making it: {why} You can try "
                    "again.", why=err)
    _drop_draft(save_path, session.get("draft"))
    word = _species_word(sid)
    plural = (SPECIES_DATA.get(sid, {}).get("spec", {}).get("name_plural")
              or _pluralize_word(word))
    # Auto-pair: offer to invent a HOME for them in the same breath, so a new
    # animal doesn't have to share a generic room. A 'yes' next turn opens the
    # make-a-room wizard pre-set to this species (see _run_command).
    _set_room_offer(save_path, {"species": sid}, who)
    return _say("make_animal_done",
                "Done -- {kinds} live in your park now! Want to give them a "
                "room of their own, so they're not sharing with other "
                "animals? (yes / no) — or just 'adopt {kind}' if a room "
                "already suits them.",
                kinds=plural.lower(), kind=word)
# Walkthrough questions whose answer is A WORD THE PLAYER CHOOSES, where a verb
# is a perfectly good answer and must not be read as a command.
#
# The care question asks "do you PET them, feed them, greet them, tend them?
# One word." -- it names four answers and every one of them is a verb. Answer
# 'pet', the first word the game itself suggested, and the bare-verb escape
# fired: "Nothing was saved or changed", ten minutes of description gone. It
# happened to a kin twice, and it read as the park eating its own owls.
#
# The explicit ways out -- cancel, stop, the words in session_words.txt -- keep
# working at these questions. Only the "any bare verb" rule stands down.
_ANSWER_MAY_BE_A_VERB = frozenset({"care_action", "babies_word", "name",
                                   "need_word", "needs", "meters", "tucked"})


def _is_a_name_after_all(save_path, text):
    """'water dragon' and 'show pony' start like something to do, but there's no
    dragon here to water. 'dig 10' and 'pet Otis' really are."""
    _first, _, rest = text.strip().partition(" ")
    if any(ch.isdigit() for ch in rest) or rest.lower().split()[0] in _little_words():
        return False
    try:
        return not (_resolve_species(rest) or _as_room_type(rest.lower())
                    or _is_group_vocab_token(rest.lower())
                    or _resolve_creature(_load(save_path), rest)[0]
                    or _resolve_room(_load(save_path), rest))
    except (_Ambiguous, _DidYouMean):
        return False




def _edit_step_field(session):
    """_species_step_field for an edit: 'greet' answers 'what's the care word
    now?' too."""
    return _walk_field(session) if (session or {}).get("field") else None
# The word groups a walkthrough prompt advertises. `leave` is deliberately NOT
# here -- that one IS the way out.
_WALKTHROUGH_CONTROL_GROUPS = ("cancel", "back", "skip", "review", "none", "done")
def _is_walkthrough_control_word(low):
    """True when `low` is one of the walkthrough's own offered words, whatever
    else the game might read it as."""
    return any(low in (_session_words(group) or ())
               for group in _WALKTHROUGH_CONTROL_GROUPS)
def _breaks_out_of_walkthrough(text, field=None):
    """True if `text` is a bare navigation/orient command a player would type to
    get OUT of a walkthrough, rather than an answer to its current question.

    `field` is the question being answered. At a question that asks for a word
    of the player's own choosing (see _ANSWER_MAY_BE_A_VERB) a bare verb is an
    ANSWER -- the explicit leave-words still work.

    Read from session_words.txt so it sits with its siblings (cancel / back /
    review) instead of being the one walkthrough word list trapped in code."""
    low = re.sub(r"\s+", " ", (text or "").strip().lower()).strip(" .,!?")
    if field == "tucked" and low in tff_vocab.STAGE_OUT_WORDS:
        return False
    if low in (_session_words("leave") or _DEFAULT_WALKTHROUGH_BREAKOUT):
        return True

    # A word the walkthrough ITSELF offers you is an answer to the walkthrough,
    # never a command. 'back' is also a way to move around the park, so the
    # bare-verb rule below caught it and threw the player out of the questions
    # -- while the recap was still saying "Say 'back' to redo the last one".
    # Following the game's own instruction dropped the half-made critter and
    # then answered as though you'd asked to walk somewhere. Its proper handler
    # was there the whole time, three checks further in, unreachable.
    #
    # Deliberately whole groups rather than just 'back': every one of these is
    # printed in a prompt as a thing you may say, and the next one to collide
    # with a verb would fail exactly the same way, silently.
    if _is_walkthrough_control_word(low):
        return False

    # ...and ANY word that is already a verb. The list above is eight words, so
    # 'look' escaped and 'breed' became the room's name -- typed while the
    # questions were open, it was read as the answer to "what's it called?".
    # That is how a park ends up with a room type called 'breed', or 'make a
    # new room'.
    #
    # Listing every verb in session_words.txt would work and is the wrong shape:
    # the player would have to name pet, adopt, move, care, refill, make, and
    # remember to add each new one forever. The words are already in
    # actions.txt; what belongs in code is the RULE -- a word the game accepts
    # as a command is a command, not an answer. So the file keeps doing what it
    # is good at (the extra non-verb escapes: home, park, where am i) and verbs
    # get out on their own.
    #
    # A BARE verb only -- the whole line, one word. Not "starts with a verb":
    # these questions also collect free text (a species description, a room's
    # care meters, a name), and a description beginning "Look for them at
    # dusk..." is an answer, not a command. play_smoke pins that exact
    # distinction for 'look' -- "a bare 'look' leaves; a description starting
    # 'look' does not" -- and widening it to first-word broke eight of its
    # checks at once. So the same rule the file already used for its eight
    # words, applied to every verb the game knows.
    if " " in low or not low:
        return False
    if field in _ANSWER_MAY_BE_A_VERB or field in ("about", "description"):
        return False    # a verb IS the answer here; writing can be 'quiet'
    # A verb they taught counts exactly the same.
    means = tff_vocab.verb_word_map().get(low) or _effective_aliases().get(
        "verbs", {}).get(low)
    return bool(means)
def _walkthrough_escape(text):
    """True when this line is plainly a COMMAND, not an answer to a question.

    A bare one-word verb already leaves a walkthrough. A verb with something
    after it did not -- so 'go to the house', typed mid-edit, was read as the
    name of a field to change, and answered with a wall of twenty field names
    that never mentioned you were in a walkthrough or how to leave. The keeper, at
    two in the morning: "I'm locked out of the house."

    Only consulted once the line has already FAILED to be an answer, so a real
    answer always wins. That ordering is what makes this safe: 'care word' is a
    field, and the field lookup gets it before this is ever asked."""
    words = (text or "").strip().lower().strip(" .,!?").split()
    if len(words) < 2:
        return False               # bare verbs are handled the old way
    try:
        head = (tff_vocab.verb_word_map().get(words[0])
                or _effective_aliases().get("verbs", {}).get(words[0]))
    except Exception:
        head = None
    return bool(head)
def _walkthrough_peek_verb(text):
    """The bare read-only verb this line is, or None."""
    low = (text or "").strip().lower().strip(" .,!?")
    if not low or " " in low:
        return None
    try:
        group = (tff_vocab.verb_word_map().get(low)
                 or _effective_aliases().get("verbs", {}).get(low))
    except Exception:
        group = None
    return group if group and tff_grammar.reads_only(group) else None
def _peek_and_reask(save_path, text, question, who="", setter=None,
                    session=None):
    """Answer a read-only verb mid-walkthrough, then ask the question again.

    The session is put back exactly as it was -- this is a glance sideways,
    not a step. The question is repeated because by the time a list of
    diggable items has been read out, nobody remembers the wording of what
    they were being asked.

    The session has to come DOWN for the duration of the peek: leave it up and
    the command runs straight back into the walkthrough branch that sent it
    here, and recurses until the stack gives out."""
    setter(save_path, None, who)
    try:
        out = command(save_path, text, who=who)
    finally:
        setter(save_path, session, who)
    return out + "\n\n" + question
def _left_walkthrough(save_path, text, who="", session=None):
    """Leave whatever walkthrough was open (already let go of by the caller) and
    run `text` as an ordinary command, saying what became of the answers."""
    note = (_set_aside(save_path, session) if session is not None else
            _say("edit_left", "Okay -- I've left those questions."))
    return note + "\n\n" + command(save_path, text, who=who)
