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
    try:
        import tff_vocab
        raw = tff_vocab.word_text(_vocab_create_path())
    except OSError:
        return off
    live = tff_vocab.off_words(_vocab_dir())
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, tgt = (x.strip().lower() for x in line.split("=", 1))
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
    # --- where they live, and what they need ---
    ("room_type", "make_species_ask_room"),
    ("care_action", "make_species_ask_care"),
    ("needs", "make_species_ask_needs"),
    ("meter_draw", "make_species_ask_meter_draw"),
    # --- growing up ---
    ("growth_pace", "make_species_ask_growth"),
    ("breeding_age", "make_species_ask_breeding_age"),
    ("elder_age", "make_species_ask_elder_age"),
    ("mother_dependency", "make_species_ask_mother_dependency"),
    # --- babies ---
    ("litter", "make_species_ask_litter"),
    ("babies_word", "make_species_ask_babies_word"),
    ("gestation", "make_species_ask_gestation"),
    ("breed_cooldown", "make_species_ask_breed_cooldown"),
    ("twins", "make_species_ask_twins"),
    ("affection_bonus", "make_species_ask_affection_bonus"),
    ("condition_bonus", "make_species_ask_condition_bonus"),
    # --- themselves ---
    ("reactions", "make_species_ask_reactions"),
    ("disabilities", "make_species_ask_disabilities"),
    ("disability_chance", "make_species_ask_disability_chance"),
]
# The twelve questions added on 2026-08-09, and the edit-field each one fills.
# They deliberately reuse `_edit_values_for` -- the parser the `edit <critter>
# <thing>` flow already uses -- rather than growing a second copy that reads
# the same answers slightly differently. Making a critter and changing one
# afterwards now understand the same words, which is the convergence this
# project keeps asking for, and it means these arrived already tested.
_SPECIES_FINE_DETAIL_FIELDS = {
    "name_style": "name_generation",
    "sex_words": "sex_words",
    "needs": "needs",
    "meter_draw": "meter_draw",
    "breeding_age": "breeding_age_seconds",
    "elder_age": "elder_age_seconds",
    "mother_dependency": "mother_dependency_seconds",
    "gestation": "gestation_seconds",
    "breed_cooldown": "breed_cooldown_seconds",
    "twins": "twin_chance",
    "affection_bonus": "affection_litter_bonus",
    "condition_bonus": "condition_litter_bonus",
    "disability_chance": "disability_chance",
}
def _species_step_field(session):
    """Which question the walkthrough is on, as its field key -- so the
    breakout check knows whether a bare verb is an answer here."""
    try:
        return _SPECIES_QUESTIONS[int((session or {}).get("step", 0))][0]
    except Exception:
        return None
# When the player lists disabilities but never says how often, the list would
# sit dead: disability_chance defaults to 0.0 and nothing ever rolls it. Pick a
# gentle default so what they wrote actually shows up, and SAY so afterwards.
_DEFAULT_DISABILITY_CHANCE = 0.08
# Question key -> the answer key(s) it fills, so 'back' can clear the right one.
_SPECIES_ANSWER_KEYS = {
    "name": "name", "about": "description", "about": "description",
    "colors": "colors", "description": "descriptions",
    "room_type": "room_type", "care_action": "care_action_label",
    "growth_pace": "growth_pace", "names": "names_female",
    "litter": "min_babies", "babies_word": "litter_label",
    "reactions": "pet_responses", "disabilities": "disabilities",
    # The twelve added later. `sex_words` fills two keys; naming the female one
    # is enough for 'back' to see that the question was answered.
    "name_style": "name_generation", "sex_words": "sex_label_female",
    "needs": "needs",
    "meter_draw": "meter_draw", "breeding_age": "breeding_age_seconds",
    "elder_age": "elder_age_seconds",
    "mother_dependency": "mother_dependency_seconds",
    "gestation": "gestation_seconds", "breed_cooldown": "breed_cooldown_seconds",
    "twins": "twin_chance", "affection_bonus": "affection_litter_bonus",
    "condition_bonus": "condition_litter_bonus",
    "disability_chance": "disability_chance",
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
        ("litter_label", "Babies come in a"), ("pet_responses", "Reactions"),
        ("disabilities", "Some are born with"),
        # The later twelve, so the recap shows everything the walkthrough asked
        # rather than only the half it used to. A recap that quietly omits a
        # field is how a wrong answer survives to the finished critter.
        ("name_generation", "Names are"), ("sex_label_female", "Females are"),
        ("sex_label_male", "Males are"), ("meter_draw", "Care they use"),
        ("breeding_age_seconds", "Grown up at"),
        ("elder_age_seconds", "An elder at"),
        ("mother_dependency_seconds", "Babies stay with mum for"),
        ("gestation_seconds", "Expecting for"),
        ("breed_cooldown_seconds", "Rest between litters"),
        ("twin_chance", "Chance of twins"),
        ("affection_litter_bonus", "Extra babies from love"),
        ("condition_litter_bonus", "Extra babies from good care"),
        ("disability_chance", "How often that happens"),
    ]
    lines = []
    for key, label in show:
        v = answers.get(key)
        if not v:
            continue
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        v = str(v)
        if len(v) > 90:
            v = v[:90] + "..."
        lines.append(f"  {label}: {v}")
    if not lines:
        return _say("blurb_nothing_yet",
                    "Nothing yet -- we're just getting started.")
    return _say("walkthrough_recap",
                "Here's what we have so far:\n{answers}\n(Say 'back' to redo "
                "the last one, or 'cancel' to drop it.)",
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
    if len(parts) != 2:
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
    if "f" not in tagged or "m" not in tagged:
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

    f, m = _names(tagged["f"]), _names(tagged["m"])
    if not f or not m:
        return None
    return f, m
_SPECIES_QUESTION_BY_KEY = {key: ann for key, ann in _SPECIES_QUESTIONS}
def _ask_prompt(ann_key):
    """The current wording for a walkthrough question, from the announcements
    store (so it's player-editable in announcements.txt). Falls back to the
    shipped default if the line was blanked out, so a prompt is never empty."""
    return format_announcement(ann_key) or DEFAULT_ANNOUNCEMENTS.get(ann_key, "")
def _get_species_session(save_path, who=""):
    return get_player_state(save_path, "_pending_species", who)
def _set_species_session(save_path, session, who=""):
    set_player_state(save_path, "_pending_species", session, who)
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
    nums = [int(n) for n in re.findall(r"\d+", answer)]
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
    q = _ask_prompt(_SPECIES_QUESTIONS[step][1])
    sid = (session or {}).get("based_on")
    if not sid or sid not in SPECIES_DATA:
        return q
    key = _SPECIES_QUESTIONS[step][0]
    if key == "name":
        return q          # the new one needs its OWN name; the old one's is no help
    try:
        current = _edit_field_current(sid, _SPECIES_QUESTION_CURRENT.get(key, key))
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
            return (f"There's already a {seed} in the game. Pick a different "
                    "name -- what should this new animal be called?")
        session = {"answers": {"name": seed, "name_plural": ""}, "step": 1}
        _set_species_session(save_path, session, who)
        plural = seed + "s"
        colors_q = _ask_prompt(_SPECIES_QUESTION_BY_KEY["colors"])
        # _an, not a bare "A". `invent an owl` replied "A owl!" -- and it is
        # the game's own helper, sitting three modules away and unused here.
        # Also a _say key now rather than an f-string, so the sentence is
        # rewordable like every other thing the park says; it was one of the
        # whole sentences nobody could reach.
        return (_say("make_species_named_lead",
                     "{a} {name}! Making a new kind of animal.",
                     a=_an(seed).capitalize(), name=seed)
                + " " + colors_q.replace("they come", plural + " come"))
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
def _edit_field_labels():
    """[(printed label, field key)] -- the menu of things you can change."""
    _, labels = _critter_field_words()
    return [(lbl, key) for key, lbl in labels.items()]
def _room_edit_field_labels():
    _, labels = _room_field_words()
    return [(lbl, key) for key, lbl in labels.items()]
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
    if field_key == "colors":
        return ", ".join(data.get("colors") or []) or "not set yet"
    if field_key == "descriptions":
        return (data.get("descriptions") or ["not set yet"])[0]
    if field_key == "names":
        return ", ".join((data.get("name_pool_f") or [])[:6]) or "not set yet"
    if field_key == "pet_responses":
        return (data.get("pet_responses") or ["not set yet"])[0]
    if field_key == "babies_word":
        return spec.get("litter_label", "litter")
    if field_key == "care_action_label":
        return spec.get("care_action_label", "Pet")
    if field_key == "growth_pace":
        # Was literally "however you set it", which answers nothing. The pace
        # word is not stored -- it multiplies the stages once and is discarded
        # -- so the honest answer is the stages themselves.
        return _life_stage_words(spec)
    if field_key in _LIFE_STAGE_KEYS:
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
    if field_key == "compatible_room_types":
        rooms = spec.get("compatible_room_types") or []
        names = [tff_engine.ROOM_TYPES.get(r, {}).get("name", r) for r in rooms]
        return ", ".join(names) or "nowhere yet"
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
        return f"{int(round(spec.get('twin_chance', 0.0) * 100))}% chance of twins"
    if field_key == "disability_chance":
        return f"{int(round(spec.get('disability_chance', 0.0) * 100))}%"
    if field_key == "disabilities":
        n = len(data.get("disabilities") or [])
        return f"{n} written" if n else "none written yet"
    if field_key == "sex_words":
        return (f"{spec.get('sex_label_female', 'female')} / "
                f"{spec.get('sex_label_male', 'male')}")
    if field_key == "name":
        return spec.get("name", sid)
    return "not set yet"
def _edit_menu(sid):
    opts = ", ".join(lbl for lbl, _ in _edit_field_labels())
    return _say("edit_menu", "Editing {critter}. What would you like to change? "
                "You can change their: {options}. Say one -- like 'colours' -- "
                "or 'done' when you're finished.",
                critter=_species_word_plural(sid), options=opts)
def _edit_ask_value(sid, field_key):
    label = _critter_field_words()[1].get(field_key, field_key)
    return _say("edit_ask", "Okay -- {critter}'s {thing}. What should it be now? "
                "(right now: {current})", critter=_species_word(sid), thing=label,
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
        return _say("edit_which", "What shall we change -- a critter or a room? "
                    "Say it like 'edit chinchilla' or 'edit the grain bin'.")
    low = text.lower()
    # A park dial, if the phrase names one. Tried first because the names are
    # distinctive sentences ('how fast life goes'), so it cannot shadow a
    # critter or a room -- and returns None when it isn't one, falling straight
    # through to everything below.
    _dial = _begin_setting_edit(save_path, text, who)
    if _dial is not None:
        return _dial
    # Explicit kind wins, so 'edit room X' / 'edit critter X' never has to guess.
    if low.startswith("room "):
        return _begin_room_edit(save_path, text[5:].strip(), who)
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
    sid, _sr = _resolve_species_in_phrase(text)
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
    if field_key == "needs":
        # What this species needs looking after, beyond petting. One per line:
        #     grooming, brush, 12 hours
        #     sitting, practise, never
        # Shared with the make-a-critter walkthrough on purpose, so making one
        # and changing one afterwards understand the same words.
        # "nothing" is a real answer here and the one most people will give.
        # The words come from park_words/answers.txt like every other yes/no
        # in the game -- a hard-coded triple here was caught by
        # vocab_surfacing_smoke, correctly: these are words a player types.
        try:
            import tff_vocab
            _no = tff_vocab.answer_words(tff_engine.TEXT_DIR / "park_words")["no"]
        except Exception:                       # pragma: no cover
            import tff_vocab
            _no = set(tff_vocab.DENY_WORDS)
        if not v or v.strip().lower().strip(" .,!?") in _no or _is_skip(v):
            return {"needs": []}, None
        needs, bad = tff_engine.parse_needs_answer(v)
        if bad is not None:
            return None, _say(
                "edit_hint_needs",
                "I couldn't read \"{line}\". Each one is three things, comma "
                "separated -- what it is, what you call doing it, and how long "
                "until it empties. Like 'grooming, brush, 12 hours' -- or "
                "'sitting, practise, never' for something you teach them.",
                line=bad)
        return {"needs": needs}, None
    if field_key == "colors":
        return {"colors": v}, None
    if field_key == "descriptions":
        return {"descriptions": v}, None
    if field_key == "names":
        return {"names": v}, None
    if field_key == "pet_responses":
        return {"pet_responses": v}, None
    if field_key == "care_action_label":
        word = v.split()[0].strip(" .,!?") if v.split() else ""
        if not word:
            return None, _say("edit_hint_care_word", "Try a word like 'feed', 'pet', or 'greet'.")
        return {"care_action_label": word.capitalize()}, None
    if field_key == "babies_word":
        parts = [p.strip() for p in re.split(r"[,/]| or ", v) if p.strip()]
        parts = [_strip_lead(p.lower(), ("a", "an", "the")).strip() for p in parts]
        if not parts:
            return None, _say("edit_hint_litter_word", "Try a word like 'litter', 'clutch', or 'brood'.")
        sing = parts[0]
        plur = parts[1] if len(parts) > 1 else _pluralize_word(sing)
        return {"litter_label": sing, "litter_label_plural": plur}, None
    if field_key in _LIFE_STAGE_KEYS:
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
    if field_key == "compatible_room_types":
        if not v:
            return None, _say("edit_hint_room", "Say a room, like 'indoor' or the name of one you made.")
        # A room you BUILT counts as the kind of room it is. This field stores
        # room TYPES, and until 2026-08-19 it would only take a type word -- so
        # naming an actual room of yours was refused, by a message that then
        # suggested "or the name of one you made". Which is what had just been
        # typed. A kin, pointing owls at a room called 'the night sky':
        #
        #   > the night sky
        #     I couldn't tell which room that is. Try a room type like
        #     'indoor', or the name of one you made.
        #
        # and concluded, reasonably, that the sky was not a room type at all --
        # when it is one, and had a room standing in it. The park calls that
        # place 'the night sky'; that is the word a person will reach for, and
        # the type id underneath is the game's bookkeeping, not theirs.
        return {"compatible_room_types": _rooms_to_types(v)}, None
    if field_key == "meter_draw":
        m = re.search(r"\d+(\.\d+)?", v)
        if not m:
            return None, _say(
                "edit_hint_meter_draw",
                "Try a number. 1 is an ordinary appetite, 0.5 is half as "
                "much, 3 is three times as much.")
        return {"meter_draw": max(0.0, float(m.group()))}, None
    if field_key in ("twin_chance", "disability_chance"):
        m = re.search(r"\d+(\.\d+)?", v)
        if not m:
            return None, _say("edit_hint_chance", "Try a percent like '10', or a chance like '0.1' (0 = never).")
        num = float(m.group())
        if num > 1:                       # a percent like 10 -> 0.10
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
        nm = v.strip(" .,!?")
        if not nm:
            return None, _say("edit_hint_name", "Give them a name, like 'chinchilla'.")
        return {"name": nm}, None
    return None, _say("edit_hint_unknown_field", "I'm not sure how to change that.")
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
    if low in _session_words('done'):
        _set_edit_session(save_path, None, who)
        return _say("edit_done", "All done editing {critter}. They're all set.",
                    critter=_species_word_plural(sid))
    field = session.get("field")
    if not field:
        fk = _edit_field_key(raw)
        if fk is None:
            # Not a field -- but plainly a command? Then they've moved on, and
            # holding them here is the "locked in" experience. Checked AFTER
            # the field lookup, so a real answer ('care word') always wins.
            if _walkthrough_escape(raw):
                _set_edit_session(save_path, None, who)
                return _left_walkthrough(save_path, raw, who)
            opts = ", ".join(lbl for lbl, _ in _edit_field_labels())
            return _say("edit_unknown_field", "I can change their: {options}. "
                        "Which one? (Or say 'done'.)", options=opts)
        session["field"] = fk
        _set_edit_session(save_path, session, who)
        return _edit_ask_value(sid, fk)
    values, hint = _edit_values_for(field, raw)
    label = _critter_field_words()[1].get(field, field)
    if values is None:
        return _say("edit_bad_value", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=hint)
    from tff_species_author import update_species
    ok, err = update_species(sid, values)
    if err:
        return _say("edit_bad_value", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=err)
    session["field"] = None
    _set_edit_session(save_path, session, who)
    return _say("edit_saved", "Lovely -- changed {critter}'s {thing}. Anything "
                "else? (Say another, or 'done'.)",
                critter=_species_word(sid), thing=label)
def _begin_critter_edit(save_path, phrase, who=""):
    sid, remainder = _resolve_species_in_phrase(phrase)
    if sid is None:
        return _say("edit_no_critter", "I couldn't find a critter called "
                    "'{token}' to change. Your critters are: {options}.",
                    token=phrase, options=_loaded_species_list())
    field = _edit_field_key(remainder) if remainder else None
    _set_edit_session(save_path, {"sid": sid, "field": field}, who)
    return _edit_ask_value(sid, field) if field else _edit_menu(sid)
def _begin_room_edit(save_path, phrase, who=""):
    rid, remainder = _resolve_room_type_in_phrase(phrase)
    if rid is None:
        return _say("edit_no_room", "I couldn't find a room called '{token}' to "
                    "change. Your rooms are: {options}.",
                    token=phrase, options=_loaded_room_list())
    field = _edit_room_field_key(remainder) if remainder else None
    _set_edit_session(save_path, {"rid": rid, "field": field}, who)
    return _room_edit_ask_value(rid, field) if field else _room_edit_menu(rid)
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
    if key == "meters":
        return (", ".join(m.get("label", m.get("key", "?"))
                          for m in spec.get("meters", [])) or "nothing yet")
    if key == "default_slots":
        return str(spec.get("default_slots", 4))
    if key == "treasure_cost":
        return str(spec.get("treasure_cost", 0))
    if key == "build_recipe":
        return _recipe_words(spec.get("build_recipe"))
    if key == "species":
        living = [_species_word_plural(s)
                  for s in room_type_compatible_species(rid)]
        # "anybody" is the truth for an unclaimed type, not a gap: an empty
        # allowed_species means OPEN. Saying "not set yet" invited the reading
        # that nothing could live there, when in fact everything could.
        return _join_readable(sorted(living)) if living else "anybody at all"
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
    if low in _session_words('done'):
        _set_edit_session(save_path, None, who)
        return _say("room_edit_done", "All done with the {room} room. Set.",
                    room=name)
    field = session.get("field")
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
        _set_edit_session(save_path, session, who)
        return _room_edit_ask_value(rid, fk)
    values, hint = _room_edit_values_for(field, raw)
    label = _room_field_words()[1].get(field, field)
    if values is None:
        return _say("room_edit_bad", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=hint)
    from tff_room_author import update_room_type
    ok, err = update_room_type(rid, values)
    if err:
        return _say("room_edit_bad", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=err)
    session["field"] = None
    _set_edit_session(save_path, session, who)
    # room name may have changed; re-read for the reply.
    name = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
    # What happened to the ROOMS goes first and the prompt goes last: the
    # last thing a screen reader says is the thing you have to answer, and
    # "Anything else?" landing in the middle of the news reads like a stumble.
    return (_rooms_caught_up(save_path, rid)
            + _species_kept_home(rid, values)
            + _say("room_edit_saved", "Lovely -- changed the {room}'s {thing}. "
                   "Anything else? (Say another, or 'done'.)",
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
def _recipe_words(recipe):
    """A recipe as the game says it back: 'moss 5, dewdrop 4'."""
    if not isinstance(recipe, dict) or not recipe:
        return "nothing yet"
    return _join_readable(["%s %d" % (k, v) for k, v in recipe.items()])
def _room_author_id(name):
    from tff_room_author import slugify_room_type_id
    return slugify_room_type_id(name)
def _get_room_session(save_path, who=""):
    return get_player_state(save_path, "_pending_room", who)
def _set_room_session(save_path, session, who=""):
    set_player_state(save_path, "_pending_room", session, who)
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
    if answer.lower().strip(" .,!?") in _session_words('cancel'):
        _set_room_session(save_path, None, who)
        return _say("make_room_dropped",
                    "No worries -- I've dropped the new room. Nothing was "
                    "saved.")

    answers = session.get("answers", {})
    step = session.get("step", 0)
    key = _ROOM_QUESTIONS[step][0]

    answer = _unquote(answer)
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
        answers["name"] = answer
    elif key == "species":
        if not _is_skip(answer) and answer:
            answers["species"] = answer  # resolved to real ids at build time
    elif key == "meters":
        if not _is_skip(answer) and answer:
            answers["meters"] = answer
    elif key == "build_recipe":
        # Same skip test the other three use -- one way to say "you pick".
        if not answer or _is_skip(answer):
            answers["build_recipe"] = {}      # {} -> the author's usual default
        else:
            parsed, err = _parse_build_recipe(answer)
            if err:
                return err                    # ask again, same step
            answers["build_recipe"] = parsed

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
    _set_room_session(save_path, None, who)
    if err:
        return _say("make_room_failed",
                    "Hmm, I couldn't finish making it: {why} You can try "
                    "again.", why=err)
    spec = ROOM_TYPES.get(rid, {})
    name = spec.get("name", rid)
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
            if not answers.get(_SPECIES_ANSWER_KEYS.get(k, k)):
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
    if answer.lower().strip(" .,!?") in _session_words('cancel'):
        _set_species_session(save_path, None, who)
        return _say("make_animal_dropped",
                    "No worries -- I've dropped the new animal. Nothing "
                    "was saved.")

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
    if _breaks_out_of_walkthrough(_plain, key):
        try:
            aside = look(save_path) if _plain != "help" else _help_text()
        except Exception:
            aside = ""
        nl = chr(10)
        again = _species_question(session, step)
        lead = "(Still making your %s -- that question again:)" % (
            answers.get("name") or "animal")
        return ((aside + nl + nl if aside else "") + lead + nl + again)

    if _plain in _session_words('back'):
        if step <= 0:
            return ("We're at the very first question, so there's nothing to go "
                    "back to.\n\n" + _species_question(session, 0))
        step -= 1
        answers.pop(_SPECIES_ANSWER_KEYS.get(_SPECIES_QUESTIONS[step][0], ""), None)
        session["answers"], session["step"] = answers, step
        _set_species_session(save_path, session, who)
        return (_say("walkthrough_step_back",
                     "Alright, one step back -- forget what you said there.")
                + "\n\n" + _species_question(session, step))

    # Re-issuing the make command mid-walkthrough means "let me start over",
    # never "that's my answer".
    if step > 0 and _creation_intent(answer):
        seed = (_creation_intent(answer) or (None, None))[1]
        _set_species_session(save_path, {"answers": {}, "step": 0,
                                 "keys": [k for k, _ in _SPECIES_QUESTIONS]}, who)
        again = _species_question(session, 0)
        if seed:
            fresh = {"answers": {}, "step": 0}
            reply = _advance_species_session(save_path, fresh, seed, who)
            return (_say("make_animal_restart",
                         "Starting the new animal over from the top.")
                    + "\n\n" + reply)
        return (_say("make_animal_restart_hint",
                     "Starting the new animal over from the top. (Say "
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
    elif key == "colors":
        if not _is_skip(answer) and answer:
            answers["colors"] = answer
    elif key == "description":
        if not _is_skip(answer) and answer:
            # SEVERAL lines, not one. The shipped critters carry 20-odd
            # profile lines and the pool is drawn from at random, but this
            # captured exactly one -- so every text-made critter described
            # itself identically forever, and a player who'd written a real
            # description had nowhere to put it. Split on newlines and
            # semicolons ONLY, never commas: 'soft and quick, with big dark
            # eyes' is one description, not two halves.
            lines = [ln.strip() for ln in re.split(r"[\n;]", answer)
                     if ln.strip()]
            if lines:
                answers["descriptions"] = lines
    elif key == "room_type":
        if not _is_skip(answer) and answer:
            # Check it actually names somewhere to live before storing it.
            # Unvalidated, this quietly accepted a re-sent list of COLOURS as
            # the habitat, and the critter ended up living wherever the
            # fallback put it. Re-asking costs one turn; a wrong home is
            # baked in until someone notices.
            from tff_species_author import resolve_room_type
            picks = [p.strip() for p in re.split(r"[,\n]| and ", answer)
                     if p.strip()]
            good = [r for r in (resolve_room_type(p) for p in picks) if r]
            if good:
                answers["room_type"] = answer
                answers["compatible_room_types"] = sorted(set(good))
            else:
                return ("I don't know anywhere called that -- I've got "
                        + _room_type_menu() + ". Where should they live? "
                        "(Or 'you pick', or 'back'.)")
    elif key == "care_action":
        if not _is_skip(answer) and answer:
            # 'feed them' / 'a gentle greeting' -> the one care VERB, Title-cased
            # ('Feed'). Strip a leading article and a trailing 'them/it/us'.
            verb = _strip_lead(answer.strip().lower(),
                               ("a", "an", "the", "to", "you")).strip()
            verb = re.sub(r"\s+(them|it|us|him|her)\b.*$", "", verb).strip()
            verb = verb.split()[0] if verb.split() else ""
            if verb:
                answers["care_action_label"] = verb[:1].upper() + verb[1:]
    elif key == "growth_pace":
        if not _is_skip(answer) and answer:
            answers["growth_pace"] = answer
    elif key == "names":
        if not _is_skip(answer) and answer:
            # A player who wants boy names and girl names WILL answer in one
            # breath -- "Luna, Athena ... for girls; Barnaby, Hoot ... for
            # boys". Splitting on commas alone turned that into one pool with
            # "Mistral for females; Barnaby" sitting in it as a single name.
            split = _split_gendered_names(answer)
            if split:
                answers["names_female"], answers["names_male"] = split
            else:
                names = [n.strip() for n in re.split(r"[,\n/]| and ", answer)
                         if n.strip()]
                if names:
                    # Otherwise: one shared, unisex pool (whimsical critters).
                    answers["names_female"] = names
                    answers["names_male"] = names
    elif key == "litter":
        if not _is_skip(answer) and answer:
            litter = _parse_litter(answer)
            if litter:
                answers["min_babies"], answers["max_babies"] = litter
    elif key == "babies_word":
        if not _is_skip(answer) and answer:
            # 'a clutch' -> litter_label 'clutch' + plural 'clutches'. Take the
            # first real word; the engine's pluralize handles clutch/brood/etc.
            word = _strip_lead(answer.strip().lower(),
                               ("a", "an", "the")).strip()
            word = word.split()[0].strip(" .,!?") if word.split() else ""
            if word:
                answers["litter_label"] = word
                answers["litter_label_plural"] = pluralize(word, 2)
    elif key == "reactions":
        if not _is_skip(answer) and answer:
            lines = [ln.strip() for ln in re.split(r"[\n;]|(?<=[.!*])\s*/\s*",
                                                   answer) if ln.strip()]
            if lines:
                answers["pet_responses"] = lines
    elif key == "disabilities":
        if not _is_skip(answer) and answer:
            low = answer.lower().strip(" .,!?")
            if low not in _session_words('none'):
                lines = [ln.strip() for ln in re.split(r"[,\n;]", answer)
                         if ln.strip()]
                if lines:
                    answers["disabilities"] = lines
                    # A list nobody ever rolls for is just a text file. Give it
                    # a real (small) chance unless the player already set one.
                    if not answers.get("disability_chance"):
                        answers["disability_chance"] = _DEFAULT_DISABILITY_CHANCE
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

    step += 1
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
                                               or answers.get("name", "") + "s"))
                    + chr(10) * 2 + _next)
        return _next

    # All questions answered -- build it.
    from tff_species_author import build_and_write_species
    sid, err = build_and_write_species(answers)
    _set_species_session(save_path, None, who)
    if err:
        return _say("make_animal_failed",
                    "Hmm, I couldn't finish making it: {why} You can try "
                    "again.", why=err)
    word = _species_word(sid)
    plural = (SPECIES_DATA.get(sid, {}).get("spec", {}).get("name_plural")
              or (word + "s"))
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
_ANSWER_MAY_BE_A_VERB = frozenset({"care_action", "babies_word", "name"})
# The word groups a walkthrough prompt advertises. `leave` is deliberately NOT
# here -- that one IS the way out.
_WALKTHROUGH_CONTROL_GROUPS = ("cancel", "back", "skip", "review", "none", "done")
def _is_walkthrough_control_word(low):
    """True when `low` is one of the walkthrough's own offered words, whatever
    else the game might read it as."""
    for group in _WALKTHROUGH_CONTROL_GROUPS:
        try:
            if low in (_session_words(group) or ()):
                return True
        except Exception:
            continue
    return False
def _breaks_out_of_walkthrough(text, field=None):
    """True if `text` is a bare navigation/orient command a player would type to
    get OUT of a walkthrough, rather than an answer to its current question.

    `field` is the question being answered. At a question that asks for a word
    of the player's own choosing (see _ANSWER_MAY_BE_A_VERB) a bare verb is an
    ANSWER -- the explicit leave-words still work.

    Read from session_words.txt so it sits with its siblings (cancel / back /
    review) instead of being the one walkthrough word list trapped in code."""
    low = re.sub(r"\s+", " ", (text or "").strip().lower()).strip(" .,!?")
    try:
        words = _session_words("leave")
    except Exception:
        words = _DEFAULT_WALKTHROUGH_BREAKOUT
    if low in (words or _DEFAULT_WALKTHROUGH_BREAKOUT):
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
    if field in _ANSWER_MAY_BE_A_VERB:
        return False                  # a verb IS the answer here
    try:
        if tff_vocab.verb_word_map().get(low):
            return True
        if _effective_aliases().get("verbs", {}).get(low):
            return True   # a verb they taught counts exactly the same
    except Exception:
        pass
    return False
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
def _left_walkthrough(save_path, text, who=""):
    """Abandon whatever walkthrough was open (already cleared by the caller) and
    run `text` as an ordinary command, with a gentle note so the player knows
    the half-built thing was dropped and nothing was saved."""
    note = _say("walkthrough_left",
                "Okay -- I've left those questions. Nothing was saved or "
                "changed.")
    return note + "\n\n" + command(save_path, text, who=who)
