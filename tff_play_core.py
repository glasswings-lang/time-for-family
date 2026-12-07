"""
Time for Family -- the plumbing the play layer stands on.

Split out of tff_play.py, which had grown to 12,422 lines and 390 functions.
Half the game in one file is how things get missed: ambient observations sat
loaded and unspoken for months, and 112 written messages are still registered
and unreachable, because nobody -- person or model -- can hold that much at
once.

This is a MOVE, not a rewrite. Every definition here is byte-identical to the
one it replaced, in the same order. tff_play imports them all back, so not one
call site changed.

What lives here: saying things to the player (`_say`), the editable word files,
shaping words and lists, matching what someone typed to a real room, animal or
species, paging, and the two "did you mean" signals. 149 pieces that 186 of the
370 remaining ones lean on.

What deliberately does NOT live here: loading and saving, the turn machinery,
and the front door. Those three share a mutable counter (`_LOAD_DEPTH`) and
cannot be separated from each other without changing behaviour rather than
moving code. That is the next cut, and it is a different KIND of change.

Depends only on tff_engine and the vocabulary modules. Nothing here reaches
back into tff_play -- verified by following every dependency to the bottom, and
that acyclic direction is what makes the import safe.
"""

import difflib
import json
import random
import re
import shutil
import time
from pathlib import Path

import tff_engine
import tff_rules
from tff_engine import (
    SPECIES_DATA, ROOM_TYPES, SETTINGS,
    new_state, load_state, save_state, apply_elapsed_time,
    state_is_fresh, all_creatures, find_room, find_creature_by_id,
    cat_age_seconds, cat_age_real_seconds, is_mature, is_elder,
    format_age_for_list,
    seed_village_pair, seed_room_pair, find_room_for_pair,
    has_compatible_room, build_new_room, attempt_breed, attempt_breed_all,
    process_expecting,
    move_creature_to_room, move_creature_to_village,
    refill_meter, pet_cat, pet_village_cat, pet_den_cat,
    room_type_compatible_species,
    get_room_recipe, recipe_shortfall, format_recipe, format_shortfall,
    get_treasure_cost, do_dig, pluralize,
    consume_treasure, consume_object, total_collectible_count,
    format_announcement, load_announcements, DEFAULT_ANNOUNCEMENTS,
    is_silenced as announcement_is_silenced,
    rename_creature, expand_room_slots, deduct_recipe, set_auto_breeding,
    plan_room_retype, apply_room_retype,
    taken_names, random_creature_name,
)
import tff_parse
import tff_grammar
import tff_playlog
import tff_vocab

# Everything here is exported by name, underscores included. `import *`
# skips leading-underscore names unless __all__ says otherwise, and almost
# every name in this file starts with one -- without this list the import
# back into tff_play silently brings across nothing. That failed loudly on
# 39 of the 57 smokes, which is the good version of this mistake.
__all__ = [
    "_name_in_phrase",
    "PARTIAL_MATCH_CAP",
    "_ACTIONS_TEMPLATE", "_ALIASES_PATH_OVERRIDE", "_AREAS_TEMPLATE",
    "_AREA_PHRASINGS_TEMPLATE", "_Ambiguous", "_CREATE_TEMPLATE",
    "_DEFAULT_ADOPT_SYNONYM_FORMS", "_DEFAULT_ANSWER_PADDING",
    "_DEFAULT_BOND_WORDS", "_DEFAULT_CARE_SYNONYM_FORMS",
    "_DEFAULT_COLLECTIVE_DETERMINERS", "_DEFAULT_CREATION_WORDS",
    "_DEFAULT_CREATURE_NICKNAMES", "_DEFAULT_DIRECTION_WORDS",
    "_DEFAULT_EDIT_DONE_WORDS", "_DEFAULT_EVERYONE_WORDS",
    "_DEFAULT_EVERYWHERE_WORDS", "_DEFAULT_GROUP_FILLER_WORDS",
    "_DEFAULT_LIVING_WORDS", "_DEFAULT_MOOD_WORDS",
    "_DEFAULT_NEWCOMER_WORDS", "_DEFAULT_PHRASING_REWRITES",
    "_DEFAULT_POLITE_LEADS", "_DEFAULT_ROOM_OFFER_YES",
    "_DEFAULT_SEX_WORDS", "_DEFAULT_SPECIES_ABORT_WORDS",
    "_DEFAULT_SPECIES_BACK_WORDS", "_DEFAULT_SPECIES_NONE_WORDS",
    "_DEFAULT_SPECIES_REVIEW_WORDS", "_DEFAULT_SPECIES_SKIP_WORDS",
    "_DEFAULT_SPELLING_FIXES", "_DEFAULT_STAGE_WORDS",
    "_DEFAULT_TIDY_SYNONYM_FORMS", "_DEFAULT_VIEW_WORDS",
    "_DEFAULT_WALKTHROUGH_BREAKOUT", "_DESCRIBING_CACHE",
    "_DESCRIBING_KIND", "_DIRECTIONS_TEMPLATE", "_DidYouMean",
    "_RELATIONS_TEMPLATE", "_vocab_relations_path",
    "relation_words", "relation_label", "relations_known",
    "_EVERYONE_TEMPLATE", "_EVERYWHERE_TEMPLATE", "_GROUPING_TEMPLATE",
    "_KNOWN_VERB_TOKENS", "_LEARNED_HEADER", "_LIVING_TEMPLATE",
    "_MIGRATED_LEARNED", "_NEWCOMERS_TEMPLATE", "_PAGE_SIZE",
    "_PAGING_TEMPLATE", "_PAYING_TEMPLATE", "_PLACES_TEMPLATE",
    "_DEFAULT_PAGING_WORDS", "_load_paging_words",
    "_paging_footer_words",
    "_POLITENESS_TEMPLATE", "_questions_template",
    "DEFAULT_CATALOG_QUESTIONS", "_ROLL_CALL_MAX",
    "_ROOMS_TEMPLATE", "_ROOM_QUALIFIERS", "_SEX_CANON", "_TOPPED_UP",
    "_VOCAB_DIRNAME", "_VOCAB_DIR_OVERRIDE", "_actions_builtin_reference",
    "_aliases_path", "_append_learned_line", "_bondw", "_cap",
    "_cap_and_tally", "_session_key",
    # The shared word readers, come down from the verbs 2026-08-26 --
    # each one wanted by more than one bucket, so none could own it.
    "_load_grouping_words", "_load_view_words", "_number_words",
    "_little_words", "_joining_words", "_load_everywhere_words",
    "_is_everyone_word", "_meter_label",
    "_an",
    "_AFFECTION_CARE_VERBS", "_METER_CARE_VERBS",
    "_VALID_VIEW_TARGETS", "_GROUPING_CACHE",
    "_content_loaded", "_creature_file_content", "_den_name",
    "_describing_template", "_disambiguate", "_effective_aliases",
    "_ensure_content", "_first_int", "_groups_template", "_join_or",
    "_join_readable", "_kind_words", "_known_species_names", "_letter_arg",
    "_load_aliases", "_load_describing_words", "_load_everyone_words",
    "_load_room_aliases", "_load_vocab_actions", "_load_vocab_creatures",
    "_meter_word", "_meters_template", "_migrate_learned_to_files",
    "_mood_word", "_mood_word_for", "_moodw", "_name_key",
    "_partial_matches", "_placeholder_words",
    "normalize_placeholders", "_vocab_placeholders_path", "_phrasings_template", "_prefer_occupied",
    "_prefer_occupied_pairs", "_read_word_map", "_render_page",
    "_resolve_action_meaning", "_resolve_room", "_resolve_species",
    "_room_types_template", "_say", "_seed_all_word_files",
    "describing_labels",
    # The relation SET, its walker, and its keys. Without these three in
    # __all__ the star-import brings across nothing and _relation_tier
    # raises NameError -- the failure that hit 39 of 57 smokes when this
    # module was first split out.
    "FAMILY_TIERS", "relation_tier", "family_tier_keys",
    "FAMILY_HANDLES", "handle_ids", "family_tiers", "_vocab_family_path",
    "_family_field_words",
    "_family_template", "_parse_family_text",
    "label_line_keys", "meter_level_labels", "_meter_level_key",
    "begin_turn_messages", "turn_message_keys", "turn_said_any", "keys_saying",
    "_load_amount_words", "_load_paying_words",
    "_relation_tier", "_disabled_verbs", "_view_lead_noise",
    "_known_verb_tokens_now", "_load_create_words",
    "_FEED_NAME_CAP",
    "_LOOK_VERBS", "_MOVE_VERBS", "_CARE_VERBS", "_BREED_VERBS",
    "_LIST_VERBS", "_NONACTION_STEMS", "_NONACTION_KEYS",
    "_load_answer_words", "_affirm_words", "_deny_words", "_picking_words",
    "_load_living_frame", "_load_living_words", "_living_token_set",
    "_has_living_trigger", "_living_lead_words",
    "_session_words", "_top_up_session_file",
    "_seed_creatures", "_seed_file", "_session_template", "_sexw",
    "_species_id_only", "_species_word", "_species_word_plural",
    "_spellings_template", "_stage_word", "_stagew", "_strip_lead",
    "_strip_room_qualifier", "_synonyms_for", "_unteachable",
    "_views_template", "_village_name", "_vocab_actions_path",
    "_vocab_area_phrasings_path", "_vocab_areas_path", "_vocab_create_path",
    "_vocab_creature_path", "_vocab_creatures_dir",
    "_vocab_describing_path", "_vocab_dir", "_vocab_directions_path",
    "_vocab_what_each_does_path",
    "_vocab_everyone_path", "_vocab_everywhere_path",
    "_vocab_grouping_path", "_vocab_groups_path", "_vocab_living_path",
    "_vocab_living_frame_path", "_LIVING_FRAME_TEMPLATE",
    "_vocab_room_wordiness_path", "_ROOM_WORDINESS_TEMPLATE",
    "_DEFAULT_KIND_MARKERS",
    "_load_room_qualifiers",
    "_DEFAULT_LIVING_FRONT", "_DEFAULT_LIVING_MID",
    "_vocab_meters_path", "_vocab_newcomers_path", "_vocab_paging_path",
    "_vocab_amounts_path", "_AMOUNTS_TEMPLATE",
    "_vocab_paying_path", "_vocab_phrasings_path", "_vocab_places_path",
    "_vocab_politeness_path", "_vocab_questions_path",
    "_vocab_room_types_path", "_vocab_rooms_path", "_vocab_session_path",
    "_vocab_spellings_path", "_vocab_views_path", "reload_content",
    "set_vocab_dir",
]


_content_loaded = False

def _ensure_content():
    global _content_loaded
    if not _content_loaded:
        tff_engine.ensure_user_data_dir()
        tff_engine.load_types()
        tff_engine.load_text_assets()
        # The text layer speaks some of its own lines (the make-a-critter /
        # make-a-room questions) through the announcements store, so a player
        # can reword them in announcements.txt like any other game line.
        load_announcements(tff_engine.TEXT_DIR)
        _content_loaded = True
        # Every word file gets looked at once here, not the first time some
        # command happens to read it. Otherwise a file nobody touched this run
        # records its baseline LATER -- after we'd already shipped an addition
        # -- and that addition is recorded as "always been there" and never
        # offered. The snapshot has to be taken for all of them at once.
        try:
            _seed_all_word_files()
        except Exception:
            pass                  # word files must never stop the park loading

def reload_content():
    """Force a re-read of the species / room-type / text definitions from
    disk. The game caches these in memory for the life of the process, so a
    file edited outside the game (or by hand) isn't seen until this runs.
    Saves are unaffected (they're re-read on every command anyway)."""
    global _content_loaded
    _TOPPED_UP.clear()      # `reload` re-offers shipped additions, no restart
    tff_vocab.forget_top_ups()
    tff_engine.ensure_user_data_dir()
    tff_engine.load_types()
    tff_engine.load_text_assets()
    load_announcements(tff_engine.TEXT_DIR)
    _content_loaded = True
    species = ", ".join(sorted(_species_word(s) for s in SPECIES_DATA))
    types = ", ".join(sorted(ROOM_TYPES.keys()))
    return (f"Reloaded the game's definitions from disk. Species now loaded: "
            f"{species or '(none)'}. Room types: {types or '(none)'}.")

def _species_word(species_id):
    spec = (SPECIES_DATA.get(species_id) or {}).get("spec", {})
    return (spec.get("name") or species_id or "creature").lower()

def _species_word_plural(species_id):
    """The species' plural display word ('glimmers'), from its name_plural if
    set, else the singular + 's'. For 'a home for glimmers'-style phrasing."""
    spec = (SPECIES_DATA.get(species_id) or {}).get("spec", {})
    plural = spec.get("name_plural")
    return (plural or (_species_word(species_id) + "s")).lower()

def _stage_word(cat):
    """What this creature's life stage is CALLED -- yours, via describing.txt.
    Which stage they are in is a rule; the word for it is not."""
    labels = describing_labels()
    if not is_mature(cat):
        return labels[("stage", "baby")]
    if is_elder(cat):
        return labels[("stage", "elder")]
    return labels[("stage", "adult")]

def _mood_word_for(a, company=False):
    """The mood tier for a raw affection value. Shared so the pet reply can
    compare the mood BEFORE a pet against the mood after.

    `company` is whether someone they know is here with them -- a partner, a
    friend, a parent, a child, a sibling. It only affects the BOTTOM tier, and
    that is the whole point: 'lonely' used to mean nothing but "the player
    hasn't petted this one recently", so a dog lying beside its lifelong
    partner in a yard full of its own family was reported as lonely because you
    went to sleep. Loneliness is about being alone. A creature with someone
    here is 'content' at worst -- your affection is what lifts them ABOVE
    content, not what rescues them from despair."""
    labels = describing_labels()
    # The FLOORS come from park_words/how_much.txt; the company rule stays
    # here, because it is not a threshold. It is the whole point of this
    # function -- somebody sitting with their family is not lonely just
    # because you went to sleep -- and a ladder cannot say that.
    rung = tff_engine.ladder_rung("affection", a)
    if rung == "lonely" and company:
        rung = "content"
    return labels[("mood", rung)]

def _mood_word(cat, room=None, index=None):
    """The mood word for a creature. Pass `room` (the room dict they're in) so
    company can be taken into account; without it this falls back to the
    affection-only reading, which is right for the village and the den.

    `index` is that room's company index (tff_engine.room_company_index). Pass
    it whenever you're asking about MANY creatures in the same room -- the park
    overview counts the lonely ones in every room, and without an index that
    walked the room once per resident. On a park with 2,273 creatures it was
    most of the cost of a plain 'look'."""
    if room is None:
        company = False
    else:
        company = tff_engine.has_company(cat, room, index)
    return _mood_word_for(cat.get("affection", 0.5), company=company)

def _join_readable(items):
    """'A' / 'A and B' / 'A, B, and C' — scales to any number of creatures
    so caring for a full room reads as a sentence, not a wall of text."""
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f", and {items[-1]}"

# How many creatures a bulk reply names one-by-one before it summarises. A
# warm sentence tops out around here; past it, naming everyone turns the reply
# (and the shared feed / NVDA) into a wall of text -- the "logs get fucked"
# problem. Small groups keep their personality; big ones get a warm summary.
_ROLL_CALL_MAX = 6

# The same both-ways treatment describing.txt got: meters.txt named the
# meters but not how FULL they are, so 'Food full, Water getting low' was
# fixed English in a file whose whole job is naming things.
_METER_LEVEL_KEYS = {
    "call a full one": "full",
    "call a fine one": "fine",
    "call a low one": "getting low",
    "call an empty one": "needs attention",
}
_DEFAULT_METER_LEVELS = dict(_METER_LEVEL_KEYS)


def meter_level_labels():
    """{line key: the word to print} for how full a meter is, from meters.txt
    over the shipped words. Where each level begins is a rule; the word is not."""
    labels = dict(_DEFAULT_METER_LEVELS)
    for word, value in (_read_word_map(_vocab_meters_path()) or []):
        if word in labels and value:
            labels[word] = value
    return labels


def _meter_level_key(value):
    """Which band a meter sits in, as a stable key. Never a word.

    Split out from _meter_word because the server was asking "is this meter
    low?" by comparing the PRINTED word against the English it shipped with
    ("getting low", "needs attention") -- and that word comes out of
    meters.txt, the file the player is invited to rewrite. Rename it and the
    low-meter notice stops firing, in silence, for the one person who made the
    words their own. Compare the key, print the word: the bond_tier /
    bond_word rule, and the same one need_level_key follows.
    """
    return tff_engine.ladder_rung("room meters", value)


def _meter_word(value):
    return meter_level_labels()[_meter_level_key(value)]

def _resolve_species(name):
    """Match a species by id or display name (case-insensitive). Returns the
    species id, or None."""
    if not name:
        return None
    key = name.strip().lower()
    for sid, data in SPECIES_DATA.items():
        spec = data.get("spec") or {}
        if sid.lower() == key:
            return sid
        if (spec.get("name", "")).lower() == key:
            return sid
        # The species' OWN declared plural ('mice' -> mouse). The naive
        # singularise pass below only unwinds regular '+s'/'+ies' plurals, so
        # an irregular plural a species declares (name_plural) would otherwise
        # never resolve -- 'adopt mice' / 'look at the mice' hit a wall while
        # every regular-plural species worked. Data-driven, so any modder's
        # irregular plural is covered too.
        if (spec.get("name_plural", "") or "").lower() == key:
            return sid
    # Creature-nicknames ('bunny' -> rabbit) from the editable per-species file,
    # plus anything chat-taught.
    alias = _effective_aliases()["species"].get(key)
    if alias:
        for sid, data in SPECIES_DATA.items():
            if (sid.lower() == alias
                    or ((data.get("spec") or {}).get("name", "")).lower() == alias):
                return sid
        if alias in SPECIES_DATA:
            return alias
    # Plural of the species' own name ('cats' -> cat, 'chickens' -> chicken,
    # 'bunnies' -> bunny alias). Small models pluralise the base species word,
    # and the seeded nicknames only cover a few species, so a light singularise
    # pass here means 'care for all cats' resolves without a per-species alias.
    singular = None
    if key.endswith("ies") and len(key) > 3:
        singular = key[:-3] + "y"
    elif key.endswith("s") and len(key) > 1:
        singular = key[:-1]
    if singular and singular != key:
        return _resolve_species(singular)
    return None

_ROOM_QUALIFIERS = (
    "the indoor room", "the outdoor room", "indoor room", "outdoor room",
    "the room", "indoor", "outdoor", "room", "the",
)

_ROOM_WORDINESS_TEMPLATE = (
    "# Extra words people put in FRONT of a room's name.\n"
    "#\n"
    "# A room called 'Indoor 1' is found by all of these:\n"
    "#\n"
    "#   move Pebble to Indoor 1\n"
    "#   move Pebble to the indoor room Indoor 1\n"
    "#   move Pebble to the room Indoor 1\n"
    "#\n"
    "# because the words in this file are stepped over when the name alone\n"
    "# doesn't match anything. Add your own, or turn one off:\n"
    "#\n"
    "#   das zimmer          (add your own -- one per line, spaces are fine)\n"
    "#   outdoor = off       (turn a shipped one off)\n"
    "#\n"
    "# The room's REAL name is always tried first, so a room you actually\n"
    "# called 'The Room Upstairs' is found as itself and nothing here can\n"
    "# eat it. These only ever get a second try after the plain name failed.\n"
    "#\n"
    "# Lines starting with # are ignored. Works next turn -- no restart.\n"
    "#\n"
    "# --- The ones the game ships with ---\n"
    + "".join("%s\n" % w for w in _ROOM_QUALIFIERS)
)

_ROOM_WORDINESS_CACHE = {"mtime": None, "data": None}


def _vocab_room_wordiness_path():
    return _vocab_dir() / "room_wordiness.txt"


def _load_room_qualifiers():
    """The extra words allowed in front of a room name, longest first.

    Longest first is load-bearing: 'the indoor room' has to be tried before
    'the', or the longer phrase never matches and 'indoor room Indoor 1'
    becomes 'indoor room Indoor 1' minus 'the' -- still not a room.
    """
    path = _vocab_room_wordiness_path()
    _seed_file(path, _ROOM_WORDINESS_TEMPLATE)
    try:
        mt = path.stat().st_mtime
    except OSError:
        mt = None
    if _ROOM_WORDINESS_CACHE["data"] is not None and _ROOM_WORDINESS_CACHE["mtime"] == mt:
        return _ROOM_WORDINESS_CACHE["data"]
    import tff_vocab
    words = set(_ROOM_QUALIFIERS)
    off = tff_vocab.off_words(_vocab_dir())
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        raw = ""
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            w, t = (x.strip().lower() for x in line.split("=", 1))
            if w and t in off:
                words.discard(w)
            elif w:
                words.add(w)
        else:
            words.add(line.lower())
    data = tuple(sorted(words, key=len, reverse=True))
    _ROOM_WORDINESS_CACHE["mtime"], _ROOM_WORDINESS_CACHE["data"] = mt, data
    return data


def _strip_room_qualifier(key):
    """Drop a leading room-type qualifier so 'indoor room Indoor 1' resolves
    to the room actually named 'Indoor 1'. Returns the stripped key, or the
    original if nothing matched.

    Only ever reached AFTER an exact name match has failed, so a room really
    called 'The Room Upstairs' is found as itself and nothing here can eat it.
    """
    for q in _load_room_qualifiers():
        if key.startswith(q + " "):
            return key[len(q) + 1:].strip()
    return key

class _Ambiguous(Exception):
    """Raised by the name resolvers when a name matches two or more distinct
    creatures or rooms. Instead of bailing (the old behaviour), the parser
    asks which one -- MUD-style: 'get blade' -> 'which blade?'. Carries the
    kind ('creature' or 'room') and the candidate names; command() catches it
    and turns it into a plain-English question the kin (or human) answers."""

    def __init__(self, kind, options, too_many=0, word=""):
        self.kind = kind
        self.options = [o for o in options if o]
        # How many it ACTUALLY matched, when that is more than the handful we
        # will read out. The question stays a question either way -- a name is
        # always askable, and swapping "which of these?" for "be more precise"
        # took a perfectly good four-name choice and made it vaguer while
        # hiding one of the four. All this does is add "(17 match 'ther'.)"
        # so the size of the pile is stated instead of being poured out.
        # 0 means the options ARE the whole set, which is the ordinary case.
        self.too_many = int(too_many or 0)
        self.word = word or ""
        super().__init__("ambiguous %s: %s" % (kind, self.options))

class _DidYouMean(Exception):
    """Raised when a name MISSES but there are close guesses (a typo'd creature
    or room name). Unlike _Ambiguous (two exact matches), here nothing matched
    -- so we offer the near ones and, crucially, remember the original command
    so the player can just TYPE one of the guesses to answer. `message` is the
    'Did you mean ...?' line; `miss` is the word that missed (spliced out of the
    original command on the answer); `options` are the pickable near names."""

    def __init__(self, message, miss, options):
        super().__init__(message)
        self.message = message
        self.miss = miss
        self.options = [o for o in options if o]

def _join_or(names):
    """'a', 'a or b', 'a, b, or c' -- for the 'which did you mean?' prompt."""
    names = [n for n in names if n]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return "%s or %s" % (names[0], names[1])
    return "%s, or %s" % (", ".join(names[:-1]), names[-1])

def _say(ann_key, default, **kw):
    """A player-visible line that lives in the words file (announcements.txt),
    so it can be reworded in plain text -- the same treatment the walkthrough
    questions get via `_ask_prompt`. `default` is the code-side backup used if
    the words file hasn't loaded yet, so a message is never accidentally empty.
    Both the file template and the backup take the same {placeholders}.

    Emptying a line in the file means silence, and that is checked FIRST.
    The backup used to cover that case too, so clearing a message you did not
    want to hear made the game say the shipped wording instead -- indistinguish-
    able from your edit being ignored. "Never empty" was a sensible rule about
    accidents that had quietly grown to override a decision. An empty line is
    not an accident; it is the only way to turn a message off, and every other
    word file in the park already honours the same kind of opt-out.

    Every line said this turn also has its KEY noted (see `turn_said_any`), so
    the game can tell what it just replied by name instead of re-reading its
    own English -- which the player is invited to rewrite.
    """
    if announcement_is_silenced(ann_key):
        return ""
    _TURN_KEYS.append(ann_key)
    # Trim in batches, not on every line. Trimming the moment the cap is passed
    # means a slice-delete per call from then on, which is the whole list each
    # time: 'tidy names' in a room of 900 says thousands of lines in one turn
    # and went quadratic on the bookkeeping alone (caught by play_smoke's
    # eight-second budget for that command). Letting it grow to twice the cap
    # and then halving it costs the same work spread over as many calls.
    if len(_TURN_KEYS) > _TURN_KEYS_CAP * 2:
        del _TURN_KEYS[:-_TURN_KEYS_CAP]
    msg = format_announcement(ann_key, **kw)
    if msg:
        return msg
    try:
        return default.format(**kw)
    except (KeyError, IndexError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Which message the park just sent -- by NAME, not by its wording.
#
# Two things need to know whether a reply was a refusal: the success sound
# (a fumble must not chime) and the play log's `stuck` flag (the single best
# bug-finding signal this project has). Both used to work it out by reading
# the reply's English for "I couldn't find" / "did you mean".
#
# That English lives in announcements.txt, which is exactly the file the
# player is encouraged to rewrite. Reword one of those lines and the sound
# starts lying; worse, the stuck log quietly stops recording that command --
# a silent failure in the instrument used to find every other failure, firing
# precisely when somebody has been making the words their own.
#
# A message's KEY (`dym_creature`, `miss_creature_generic`) doesn't change
# when its sentence does. So `_say` notes the key of every line it produces,
# and the two consumers ask what was SENT rather than what it said.
_TURN_KEYS = []

# The ledger is emptied at the start of each turn, but a few lines are said
# OUTSIDE one: the server's heartbeat drops an ambient moment every few
# seconds whether or not anybody is typing. On a park nobody has touched all
# day that would pile up unread, so the ledger keeps only the most recent --
# far more than any single turn says, and nothing that matters is ever the
# oldest entry.
_TURN_KEYS_CAP = 500


def begin_turn_messages():
    """Start a fresh turn. Called once per command, at the outermost level
    (a did-you-mean answer re-runs the original line, and the inner run must
    not throw away what the outer one has already said)."""
    _TURN_KEYS.clear()


def turn_message_keys():
    """The keys of every line said so far this turn, in order."""
    return tuple(_TURN_KEYS)


def turn_said_any(keys):
    """True when any line said this turn was one of `keys`."""
    return any(k in keys for k in _TURN_KEYS)


def keys_saying(stems):
    """The names of every shipped message whose OWN DEFAULT wording contains
    one of `stems`, lower-cased.

    Deliberately read from DEFAULT_ANNOUNCEMENTS -- the wording in the code --
    and not from the live shelf a player edits. The defaults are how we decide
    ONCE, at import, which messages are refusals; after that the classification
    travels with the key and survives any amount of rewriting. Reading the live
    shelf here would put us straight back where we started."""
    lowered = tuple(s.lower() for s in stems)
    return frozenset(
        key for key, text in DEFAULT_ANNOUNCEMENTS.items()
        if any(stem in str(text).lower() for stem in lowered)
    )


def _disambiguate(cands):
    """Given substring matches as (item, name) pairs, decide whether they point
    at one thing or several. A name that is contained inside a longer matched
    name is 'shadowed' and dropped -- so 'Indoor 1' doesn't fight 'Indoor 10'
    and 'Mit' doesn't fight 'Mittens'. Genuinely independent names (Juna and
    Otiscuit) both survive. Returns the survivors as (item, name), first-seen
    order, one per distinct name."""
    lowered = [(item, name, name.lower()) for item, name in cands if name]
    survivors, seen = [], set()
    for item, name, low in lowered:
        if low in seen:
            continue
        if any(low != other and low in other for _, _, other in lowered):
            continue  # shadowed by a longer matched name
        seen.add(low)
        survivors.append((item, name))
    return survivors

def _name_in_phrase(name, phrase):
    """True when `name` sits in `phrase` as a whole word, or whole words.

    The point of the substring fallback it guards is a name buried in a longer
    PHRASE -- 'pet Juna please' finding Juna. Written as a plain `in` test it
    also finds a name buried in a longer WORD, which is a different thing
    entirely and nobody asked for it.

    In a real park that meant a creature called Roo made the word 'room'
    ambiguous, Ser and ver between them ate 'server', and 'look meaters' -- a
    typo for meters -- came back with a straight-faced description of an AI
    called Ter. No refusal, no did-you-mean: the park simply answered a
    question that had not been asked, and it reads exactly like success.
    """
    n = (name or "").strip().lower()
    if not n:
        return False
    hay = (phrase or "").lower()
    # Plain string scanning, deliberately, not a regex. This runs once per
    # creature per lookup -- a park of 1,800 names, several times a turn -- and
    # the first version built and compiled a fresh pattern each time. It was
    # correct and it slowed the fuzzer from a couple of minutes to not
    # finishing. `str.find` is C-speed and misses immediately for almost every
    # name, which is the case that actually happens.
    start = 0
    while True:
        i = hay.find(n, start)
        if i < 0:
            return False
        before = hay[i - 1] if i else " "
        j = i + len(n)
        after = hay[j] if j < len(hay) else " "
        if not (before.isalnum() or before == "_") and            not (after.isalnum() or after == "_"):
            return True
        start = i + 1


def _partial_matches(items, key):
    """The other direction from _disambiguate: the typed word is a PARTIAL of
    one or more full names. 'indoor' -> Indoor 1 / Indoor 2 / Indoor 10; 'wis'
    -> Wisker / Wisp. items are (obj, name); returns distinct-by-name matches
    in list order, one per name. No shadow logic here -- these are siblings
    under a common partial, so all of them are equally-valid candidates. A
    1-char key is ignored (too noisy to be a real reference).

    Matches at the START of a name WIN outright when there are any. Typing
    'we' should find Wesley, not the 'we' hiding inside Owen, Gwen and
    Marlowe -- from a real park, 'where are we' came back offering twelve
    creatures, none of which anyone had named. Matching mid-name still earns
    its keep, though ('door' finds Indoor 1), so it stays as the fallback for
    when nothing starts with what was typed."""
    if len(key) < 2:
        return []
    starts, inside, seen = [], [], set()
    for obj, name in items:
        low = name.lower()
        if not low or low in seen or key not in low:
            continue
        seen.add(low)
        (starts if low.startswith(key) else inside).append((obj, name))
    return starts or inside

# How many candidates a "which one did you mean?" may offer. Three, matching
# the cap the room and creature guessers have used all along -- past that a
# list stops being a choice and becomes something to read out.
PARTIAL_MATCH_CAP = 3

# Every verb token command() understands (built-ins + standalone tokens). A
# learned alias is only accepted if it points at one of these.
_KNOWN_VERB_TOKENS = frozenset(tff_vocab.all_verb_tokens())

# Default creature-nicknames, by species. These are NOT hard-coded meanings --
# they seed the editable per-species creatures file (see the vocabulary section
# below), so an operator owns them: *pets the kitties* works out of the box, and
# the words are theirs to change, delete, or extend.
_DEFAULT_CREATURE_NICKNAMES = {
    "cat": ("kitty", "kitties", "kitten", "kittens"),
    "rabbit": ("bunny", "bunnies", "bun", "buns"),
    "dog": ("puppy", "puppies", "pup", "pups", "doggo"),
    "chicken": ("chick", "chicks", "chickie", "birdie", "birdies"),
}

# Default "everyone" words -- a care action aimed at one of these tends EVERY
# creature in every room at once. Also seeds an editable file (below).
_DEFAULT_EVERYONE_WORDS = (
    "everyone", "everybody", "all", "creature", "creatures", "animal",
    "animals", "critter", "critters",
)

# Objectless "add someone" phrases that name no species -- 'welcome someone new'
# (park mode hands the kin this exact wording), 'adopt a newcomer'. Adopt treats
# these as a bare adopt and asks WHICH animal, instead of trying to learn the
# placeholder as a creature name. Ships as an editable list (newcomers.txt) so
# the operator can add their own ('a little one', 'a fresh face').
_DEFAULT_NEWCOMER_WORDS = (
    "someone", "someone new", "somebody", "somebody new", "someone else",
    "a newcomer", "newcomer", "a new one", "a new friend", "new friends",
    "a new family", "a pair", "a new pair",
)

# Words that widen a job from ONE room to EVERY room: 'fill water everywhere',
# 'fill all water', 'top up water in all rooms'. These SEED
# park_words/everywhere.txt and the file wins thereafter -- adding a phrasing is
# a line of plain text, never a code edit.
_DEFAULT_EVERYWHERE_WORDS = (
    "everywhere", "all rooms", "every room", "all the rooms", "each room",
    "all of them", "the whole park", "park wide", "all",
)

# Compass words. This IS a text adventure, so of course somebody types 'e' --
# and every one of these used to dead-end, with 'east' offered as a WORD TO
# TEACH AS A VERB, which is the trap that already bit this park once.
#
# The park has no compass. It's named places, and pretending otherwise would
# mean inventing a map that doesn't exist. So a direction isn't a move: it's
# taken as "I want to go somewhere", and answered with where you can actually
# go from here -- which is the same thing an exits list is for. These SEED
# park_words/directions.txt and the file wins thereafter, so a park that DOES
# want to call its rooms north and south can just delete these lines.
_DEFAULT_DIRECTION_WORDS = (
    "n", "s", "e", "w", "ne", "nw", "se", "sw", "u", "d",
    "north", "south", "east", "west",
    "northeast", "northwest", "southeast", "southwest",
    "up", "down", "in", "inside", "forward", "back", "left", "right",
)

# Trigger words for the "let mice live in the mouse house" command -- widening a
# room's GUEST LIST so a species is welcome there (it PLACES no animals; that's
# adopt). Structure, not a magic phrase: a line that names a species and a room
# and carries one of these words widens the guest list. These SEED
# park_words/living.txt and the file wins thereafter, so a little one can add
# their own wording ('make welcome', 'can stay') in plain text -- and a
# translator can swap the whole set -- without a code edit. The distinguishing
# word is 'live' (vs adopt, which brings animals home). 'make room for' is left
# out on purpose: 'make' starts the make-a-room walkthrough, and we don't want
# to fight it. _LIVING_FRONT / _LIVING_MID below are the structural bits (lead
# words + little joining words) the parser peels to find the species and room.
_DEFAULT_LIVING_WORDS = (
    "let", "allow", "admit", "permit",
    "live", "lives", "belong", "belongs",
    "live in", "lives in", "belong in", "belongs in",
    "can live", "can live in", "can stay",
)

_DEFAULT_VIEW_WORDS = {
    # Settings -- the park's own dials. Every one of these could be turned in
    # the retired window; nothing replaced it, so they became unreachable AND
    # unreadable at the same time.
    "settings": "settings",
    "setting": "settings",
    "options": "settings",
    "dials": "settings",
    "preferences": "settings",
    # Expecting -- the pairs going to have babies soon.
    "expecting": "expecting",
    "pregnant": "expecting",
    "expectant": "expecting",
    "due": "expecting",
    # Memorial -- creatures who've grown up and gone to the wild.
    "memorial": "memorial",
    "remembered": "memorial",
    "memory": "memorial",
    "departed": "memorial",
    "in memory": "memorial",
    "gone": "memorial",
    # Village -- the sanctuary; a permanent home for retirees + disabled.
    "village": "village",
    "sanctuary": "village",
    # Den -- the overflow nursery where litters go if a room is full.
    "den": "den",
    "nursery": "den",
    # Species catalog -- what KINDS of animal the game knows.
    "species": "species",
    "animals": "species",
    "critters": "species",
    "kinds": "species",
    "species list": "species",
    "animal": "species",
    # Rooms overview -- the compact one-line-per-room list.
    #
    # 'park' is here AND in looking.txt, and that is not a clash. The park IS
    # its rooms: 'look park' and 'list park' already produced the same scan
    # before either word was in a file, so the word meaning the same thing to
    # two verbs is the correct answer rather than a problem to resolve.
    "rooms": "rooms",
    "overview": "rooms",
    "room": "rooms",
    "park": "rooms",
    "creature park": "rooms",
    # Room types catalog -- what KINDS of room exist.
    "room types": "room_types",
    "room type": "room_types",
    "roomtypes": "room_types",
    "kinds of room": "room_types",
    "types of room": "room_types",
    "builds": "room_types",
    "buildable": "room_types",
    # Meters overview -- who needs a top-up, room by room.
    "meters": "meters",
    "meter": "meters",
    "care meters": "meters",
    # 'care' as an OBJECT of look ('look care') meaning the meters view.
    # It's also a verb; that's a different code path (the verb dispatcher
    # runs before the object gets here), so no collision.
    "care": "meters",
}

# Natural-phrasing rewrites -- English shapes a player naturally reaches for
# ('where is Pebble', 'go to the nook', 'how many cats') translated to a real
# verb before parsing. These SEED park_words/phrasings.txt (file wins
# thereafter), so an operator can add their own translations ('hows about =
# care for', 'find = look') without touching code. Each entry is
# (phrase_prefix, real_verb) -- the loader compiles a word-boundaried
# start-of-line regex around the phrase so it only matches at the head of the
# command and can never eat part of a real word. Complex whole-line rewrites
# ("what animals are there in <room>") stay in _QUESTION_LEAD below, since
# they take capture groups a plain-text file can't reasonably express.
def _question_lead_lines():
    """'what animals are there IN the nook' and friends, as readable lines.

    These were two regexes in tff_play covering roughly 1,280 phrasings
    between them. Enumerating those as plain lines would have made a file
    nobody could read, so phrasings.txt learned two markers instead --
    [optional] and this|or|that -- and the whole family fits on eight lines a
    player can see, reword and translate.

    One line per opening word rather than [what|whats|who]: an optional
    opener would also match a bare 'in the barn', which is not a question and
    should not silently become a look.
    """
    animals = "[animals|animal|species|critters|critter|creatures|creature|pets|pet]"
    out = []
    for lead in ("what", "whats", "what's", "who", "whos", "who's"):
        out.append(("%s %s [are|is|s|'s] [there] [live|living|lives] in"
                    % (lead, animals), "look"))
    takes = "[animals|animal|species|critters|critter|creatures|creature]"
    for lead in ("what", "who"):
        out.append(("%s %s can|could|may [i] "
                    "adopt|put|keep|have|welcome|go|live|stay in|into|inside"
                    % (lead, takes), "accepts"))
    return tuple(out)


_DEFAULT_PHRASING_REWRITES = (
    ("where is", "look"),
    ("where are", "look"),
    ("where's", "look"),
    ("where're", "look"),
    ("who is", "look"),
    ("who are", "look"),
    ("who's", "look"),
    ("who're", "look"),
    ("how many", "list"),
    # 'which species can I adopt', 'which rooms do I have' -- a natural way to
    # ask, and the only one of the question words that fell through to "I
    # don't know the word 'which'". Worse than a dead end: that prompt then
    # offered to LEARN 'which' as a verb, so an ordinary question could poison
    # the vocabulary with a word that starts a great many other questions.
    ("which", "list"),
    # Movement -- these USED to alias to 'look' (a peek); now they carry you
    # INTO the room ('you are here'). Looking at the room is what stepping in
    # shows you, so the feel is unchanged -- plus you're now standing there.
    ("go to", "go"),
    ("goto", "go"),
    ("go into", "go"),
    ("go in", "go"),
    ("enter", "go"),
    ("visit", "go"),
    ("head to", "go"),
    ("head into", "go"),
    ("walk to", "go"),
    ("step into", "go"),
    ("go out", "leave"),
    ("step out", "leave"),
    ("head out", "leave"),
    ("back to the park", "leave"),
    ("top up", "care for"),
    ("top off", "care for"),
    ("top-up", "care for"),
    ("top-off", "care for"),
)

# Determiners that turn a category into a group: 'all the cats', 'every rabbit',
# 'each dog'. Combined with a category (species / room / room-type) they scope a
# bulk action; combined with nothing they mean the whole park (handled as an
# 'everyone' word). This is what lets 'care for all cats' and 'move all in
# Indoor 1 to village' work instead of being read as one creature's name.
_DEFAULT_COLLECTIVE_DETERMINERS = frozenset((
    "all", "every", "each", "both", "whole", "entire",
))

# Attribute words a group phrase can filter on, so 'care for all the baby cats'
# / 'move all the males to Indoor 2' / 'care for the lonely ones' work. These
# combine with each other, with a species, and with an 'in <room>' clause -- so
# 'all the young female rabbits in Indoor 1' is one group. Values map to what
# the creature actually reports (_stage_word / sex / _mood_word).
_DEFAULT_SEX_WORDS = {
    "male": "M", "males": "M", "boy": "M", "boys": "M", "man": "M", "men": "M",
    "gent": "M", "gents": "M", "gentleman": "M", "gentlemen": "M",
    "female": "F", "females": "F", "girl": "F", "girls": "F", "woman": "F",
    "women": "F", "lady": "F", "ladies": "F", "dame": "F", "dames": "F",
}

_DEFAULT_STAGE_WORDS = {
    "baby": "baby", "babies": "baby", "newborn": "baby", "newborns": "baby",
    "young": "baby", "youngster": "baby", "youngsters": "baby", "kit": "baby",
    "kits": "baby", "pup": "baby", "pups": "baby", "infant": "baby",
    "infants": "baby", "juvenile": "baby", "juveniles": "baby",
    "cub": "baby", "cubs": "baby",
    "adult": "adult", "adults": "adult", "grown": "adult", "grownup": "adult",
    "grownups": "adult", "mature": "adult", "grown-up": "adult",
    "grown-ups": "adult",
    "elder": "elder", "elders": "elder", "old": "elder", "older": "elder",
    "senior": "elder", "seniors": "elder", "elderly": "elder", "aged": "elder",
    "oldest": "elder",
}

_DEFAULT_MOOD_WORDS = {
    "lonely": "lonely", "sad": "lonely", "neglected": "lonely",
    "unhappy": "lonely", "lonesome": "lonely", "needy": "lonely",
    "content": "content",
    "happy": "happy", "cheerful": "happy",
    "beloved": "beloved", "adored": "beloved", "loved": "beloved",
    "cherished": "beloved", "favorite": "beloved", "favourite": "beloved",
}

# Words that carry no filter meaning inside a group phrase -- 'the lonely ONES',
# 'all the male CREATURES', 'the LITTLE bunnies'. Stripped before matching.
_DEFAULT_GROUP_FILLER_WORDS = frozenset((
    "the", "of", "a", "an", "and", "ones", "one", "guys", "gals", "kids",
    "little", "creature", "creatures", "critter", "critters", "animal",
    "animals", "pet", "pets", "room", "rooms",
))

# Relationship filter -- 'the bonded pairs', 'care for the couples', 'the
# single ones'. 'paired' = has a living partner (pair_id set, which death
# clears); 'single' = doesn't. Lets a kin act on exactly the creatures it
# keeps being asked about and deferring on ("look at the bonded pairs...").
_DEFAULT_BOND_WORDS = {
    "paired": "paired", "bonded": "paired", "partnered": "paired",
    "mated": "paired", "coupled": "paired", "pair": "paired",
    "pairs": "paired", "couple": "paired", "couples": "paired",
    "single": "single", "unpaired": "single", "solo": "single",
    "unattached": "single",
}

# Tests / embedders can point the learned-vocabulary file elsewhere (so a test
# run never touches a real player's vocabulary). None = the default shared file.
_ALIASES_PATH_OVERRIDE = None

def _aliases_path():
    return _ALIASES_PATH_OVERRIDE or (tff_engine.USER_DATA_DIR / "aliases.json")

def _load_aliases():
    try:
        with open(_aliases_path(), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("verbs", {})
    data.setdefault("species", {})
    return data

def _unteachable(token):
    """True for a word that must NEVER be learned as a verb or species, however
    a player answers a 'tell me which one you mean' prompt.

    Structural words -- articles and joining words ('the', 'to', 'a') -- are the
    scaffolding every other command is built from. A real park had 'the' taught
    as a verb (from a loop where the game asked what the unknown word 'the'
    meant), which lay dormant only because the action it pointed at wasn't a verb
    yet; the day it became one, EVERY command starting with 'the' would have run
    it. Cheap to refuse, very expensive to debug. Applied on read as well as on
    write, so an already-poisoned alias file is neutralised without an edit."""
    t = (token or "").strip().lower()
    return (not t) or t in tff_vocab.LEADING_NOISE

_LEARNED_HEADER = ("# Words you taught the game while playing. "
                   "Yours to keep, reword, or delete.")

def _append_learned_line(path, line, header=_LEARNED_HEADER):
    """Add one taught word to a park_words file, under a marked section.

    Skips a line that's already there, so teaching the same slip twice can't
    stack up. Best-effort: a file that can't be written must never break the
    turn -- the caller has already told the player it learned the word.
    """
    try:
        raw = path.read_text(encoding="utf-8") if path.exists() else ""
    except OSError:
        return False
    if any(existing.strip().lower() == line.strip().lower()
           for existing in raw.splitlines()):
        return True
    try:
        with open(path, "a", encoding="utf-8") as fh:
            if header not in raw:
                fh.write(("\n" if raw and not raw.endswith("\n") else "")
                         + "\n" + header + "\n")
            elif raw and not raw.endswith("\n"):
                fh.write("\n")
            fh.write(line + "\n")
    except OSError:
        return False
    return True

# Three plain-text files under a per-user folder (park_words/): actions.txt
# (verb synonyms), creatures.txt (nicknames, grouped per species), everyone.txt
# (collective words -> care for all). Nothing here is hard-coded meaning: every
# file is seeded from a template on first access, then the operator owns it.
# Read fresh each turn, so a hand-edit lands on the very next emote (no restart).
_VOCAB_DIRNAME = "park_words"

_VOCAB_DIR_OVERRIDE = None  # a host / tests point this at a real folder

# The natural touch/affection words that ship ready-to-use, as editable lines.
_DEFAULT_CARE_SYNONYM_FORMS = (
    "cuddle", "cuddles", "cuddling", "snuggle", "snuggles", "snuggling",
    "nuzzle", "nuzzles", "nuzzling", "comfort", "comforts", "comforting",
    "soothe", "soothes", "soothing", "love", "loves", "loving",
    "stroke", "strokes", "stroking", "caress", "caresses", "caressing",
    "cradle", "cradles", "cradling", "scoop", "scoops", "scooping",
    "gather", "gathers", "gathering", "hug", "hugs", "hugging",
    "embrace", "embraces", "embracing", "kiss", "kisses", "kissing",
    "rub", "rubs", "rubbing", "scratch", "scratches", "scratching",
    "brush", "brushes", "brushing", "groom", "grooms", "grooming",
    "carry", "carries", "carrying", "lift", "lifts", "lifting",
    "pat", "pats", "patting", "tickle", "tickles", "tickling",
    "reach", "reaches", "reaching",
)

# Words that ship meaning 'adopt' (welcome a new pair in). park mode's framing
# tells a keeper to "welcome someone new", so 'welcome' has to land -- but it's
# a WORD, not a hard rule, so it lives here as an editable seed the operator can
# extend ('rehome', 'take-in', 'foster').
_DEFAULT_ADOPT_SYNONYM_FORMS = (
    "welcome", "welcomes", "welcoming",
)

# Words that ship meaning 'tidy' (give everyone sharing a name their own name
# back). The built-in verbs live in _TIDY_VERBS; these are the editable
# synonyms an operator can add or remove, same shape as pet / adopt synonyms.
_DEFAULT_TIDY_SYNONYM_FORMS = (
    "neaten", "neatens", "neatening",
    "sort", "sorts", "sorting",
    "straighten", "straightens", "straightening",
    "declutter", "declutters", "decluttering",
)

def _actions_builtin_reference():
    """The built-in verb words written into actions.txt as REAL, editable lines
    (one 'word = action' per line), the same treatment room_types.txt gives kind
    words. So every word the game answers to is visible and changeable in plain
    text: add your own, turn one off ('x = off'), or translate one (turn the
    English word off and add yours). Grouped by action, with the action's own
    name first so the file reads as a list of what the park can do."""
    lines = [
        "#",
        "# =====================================================================",
        "# THE VERBS THE GAME SHIPS WITH -- real lines, yours to change.",
        "#   Turn one off:      x = off",
        "#   Translate one:     examine = off   then   regarder = look",
        "#   Add your own:      boops = pet",
        "# (Turning one off never breaks the action -- the other words still",
        "#  reach it, and you can always give it a new word of your own.)",
        "#",
    ]
    for group, words in tff_vocab.VERB_GROUPS.items():
        lines.append(f"# -- {group} --")
        for w in words:
            lines.append(f"{w} = {group}")
    lines += [
        "#",
        "# --- Asking what there is, and housekeeping ---",
        "# The same deal: change them, turn them off, or translate them.",
        "#   rooms   -- a quick scan of every room",
        "#   species -- the animals you could bring home",
        "#   accepts -- which animals a given room takes",
        "#   meters  -- the kinds of looking-after there are",
        "#   things  -- what you're carrying",
        "#   words   -- where your own word files live",
        "#   reload  -- re-read the word and critter files after an edit",
        "#   reset   -- start the park over (asks first)",
        "#",
    ]
    for group, words in tff_vocab.CATALOG_VERB_GROUPS.items():
        lines.append(f"# -- {group} --")
        for w in words:
            lines.append(f"{w} = {group}")
    return "\n".join(lines) + "\n"

_ACTIONS_TEMPLATE = (
    "# Park actions -- your word list for THINGS A KIN DOES. Hand-edit freely.\n"
    "#\n"
    "# Each line is:   yourword = an action the park already does\n"
    "#   Right side is one of: pet  feed  hold  care  dig  look  adopt\n"
    "#                         build  move  breed  tidy\n"
    "# Lines starting with # are ignored. One pair per line. Works next turn.\n"
    "# Editing here only changes words; the core actions always work.\n"
    "#\n"
    "# --- Affection & touch words (a starting set -- change/delete/add) ---\n"
    "# They all mean 'pet' (give the creature affection) out of the box.\n"
    + "".join(f"{w} = pet\n" for w in _DEFAULT_CARE_SYNONYM_FORMS)
    + "#\n"
    "# --- Welcoming words (they mean 'adopt' -- bring a new pair in) ---\n"
    + "".join(f"{w} = adopt\n" for w in _DEFAULT_ADOPT_SYNONYM_FORMS)
    + "#\n"
    "# --- Tidy words (they mean 'tidy' -- give shared names their own again) ---\n"
    "# 'tidy names' finds every creature sharing a name with another and gives\n"
    "# the extras a fresh name from their species' pool. These are just other\n"
    "# ways to ask for it.\n"
    + "".join(f"{w} = tidy\n" for w in _DEFAULT_TIDY_SYNONYM_FORMS)
    + _actions_builtin_reference()
    + "#\n"
    "# --- Your own action words go below ---\n"
    "#   e.g.   boops = pet\n"
)

def _creature_file_content(sid, nicks=()):
    """The seeded body of one species' nickname file: a header + a bare list,
    one nickname per line. Self-contained -- the FILENAME is the species, so
    there's no section formatting to get wrong."""
    return (
        f"# Nicknames for '{sid}' -- YOUR words for this animal.\n"
        "# One per line. Lines starting with # are ignored.\n"
        "# Delete any you don't want, or add your own. Works next turn.\n"
        "#\n"
        "# Anything you put here works wherever the species name does --\n"
        f"# 'pet the <your word>', 'all the elder <your word>'.\n"
        + "".join(f"{n}\n" for n in nicks)
    )

_EVERYONE_TEMPLATE = (
    "# 'Everyone' words -- caring with one of these tends EVERY creature in\n"
    "# every room at once (e.g. 'care for the critters', 'pets everyone').\n"
    "#\n"
    "# One word (or short phrase) per line. Lines starting with # are ignored.\n"
    "# Delete any you don't want, or add your own ('the gang', 'my loves').\n"
    "#\n"
    + "".join(f"{w}\n" for w in _DEFAULT_EVERYONE_WORDS)
)

_EVERYWHERE_TEMPLATE = (
    "# 'Everywhere' words -- these widen a job from ONE room to EVERY room.\n"
    "# 'fill water everywhere', 'fill all water', 'top up water in all rooms'.\n"
    "#\n"
    "# One word (or short phrase) per line. Lines starting with # are ignored.\n"
    "# Delete any you don't want, or add your own ('the lot', 'all over').\n"
    "# Works next turn -- no restart.\n"
    "#\n"
    + "".join(f"{w}\n" for w in _DEFAULT_EVERYWHERE_WORDS)
)

# Where a thing sits in relation to another thing. NOT a compass: see
# docs/design/placing-things.md -- a compass is navigation and the park
# deliberately hasn't got one, while "on the mat" is a relation and needs no
# map, no measuring and no coordinates at all.
#
# The canonical set is small and closed on purpose, because it is the only part
# the game reasons about. Everything else a player types -- "slightly behind",
# "just under", "tucked in" -- is kept as they wrote it and said back as they
# wrote it, and is never interpreted. That is what makes this limitless in a
# file instead of degrees in code.
# NO LIST OF VALID RELATIONS LIVES HERE, on purpose. Whatever appears on the
# right of a line in relations.txt IS a relation. So `slightly behind = slightly
# behind` makes a spot that is genuinely not the same spot as `behind`, and
# nothing in the code has to be taught what either means -- see the note at
# parse_affordances in tff_engine, and docs/design/placing-things.md.
#
# The only thing the code ever asks is whether a given spot on a given thing is
# taken, and which ones are still free. Both answers come from the file.

# Typed word -> which relation it means. Many to one: this is the direction
# that lets a person say it however they like.
_DEFAULT_RELATION_WORDS = (
    ("on", "on"), ("on top of", "on"), ("atop", "on"),
    ("in", "in"), ("inside", "in"), ("into", "in"), ("within", "in"),
    ("under", "under"), ("underneath", "under"), ("beneath", "under"),
    ("above", "above"), ("over", "above"),
    ("below", "below"),
    ("behind", "behind"),
    ("in front of", "in front of"), ("before", "in front of"),
    ("beside", "beside"), ("next to", "beside"), ("by", "beside"),
    ("near", "beside"), ("alongside", "beside"),
    ("between", "between"),
    # A worked example of the thing that makes this open-ended: "slightly
    # behind" is not a synonym for "behind", it is its OWN spot. Both can hold
    # something at the same time, and the code never learns what either means.
    ("slightly behind", "slightly behind"),
    ("just in front of", "just in front of"),
)

# Relation -> the word the park SAYS for it. One to one, and the other half of
# the file: a word file that takes your word in and answers in its own is the
# worst shape in this project. Same pattern as 'call a baby = wee one' in
# describing.txt.
_DEFAULT_RELATION_LABELS = (
    ("on", "on"), ("in", "in"), ("under", "under"), ("above", "above"),
    ("below", "below"), ("behind", "behind"),
    ("in front of", "in front of"), ("beside", "beside"),
    ("between", "between"),
    ("slightly behind", "slightly behind"),
    ("just in front of", "just in front of"),
)

_RELATIONS_TEMPLATE = (
    "# Where a thing sits -- on the mat, in the basket, behind the post.\n#\n# This is NOT a compass. The park has no map and never will; these say\n# where a thing is in relation to ANOTHER THING, which needs no map.\n#\n# The file works BOTH ways.\n#\n# --- what you can TYPE ---\n# Each line is:   your word = a relation the game knows\n# Add as many of your own as you like -- 'atop = on', 'tucked in = in'.\n#\n"
    + "".join(f"{w} = {r}\n" for w, r in _DEFAULT_RELATION_WORDS)
    + '#\n# --- what the park SAYS BACK ---\n# Each line is:   say <relation> = your word for it\n# Change the right-hand side and the park describes rooms in your words.\n#\n'
    + "".join(f"say {r} = {w}\n" for r, w in _DEFAULT_RELATION_LABELS)
    + '#\n# --- your own words go below ---\n#   e.g.   wedged under = under\n'
)


_DIRECTIONS_TEMPLATE = (
    "# Compass words -- 'e', 'north', 'up', 'in'.\n"
    "#\n"
    "# The park isn't laid out on a compass. It's places with names, so a\n"
    "# direction can't walk you anywhere. Typing one gets you the list of\n"
    "# where you CAN go from where you're standing, instead of a dead end.\n"
    "#\n"
    "# One word per line. Lines starting with # are ignored. Delete any you'd\n"
    "# rather use for something else -- if you name a room 'north', take the\n"
    "# word out of here and the room wins.\n"
    "# Works next turn -- no restart.\n"
    "#\n"
    + "".join(f"{w}\n" for w in _DEFAULT_DIRECTION_WORDS)
)

_LIVING_TEMPLATE = (
    "# 'Let live' words -- one of these, plus a species and a room, WIDENS that\n"
    "# room's guest list so the species is welcome there. It brings NO animals\n"
    "# home (that's 'adopt'); it just opens the door. E.g. 'let mice live in the\n"
    "# mouse house', 'allow rabbits in the hutch', 'mice can live in Indoor 1'.\n"
    "#\n"
    "# One word (or short phrase) per line. Lines starting with # are ignored.\n"
    "# Delete any you don't want, or add your own ('make welcome', 'can stay').\n"
    "# The key word is 'live' -- it's how the game tells this from 'adopt'.\n"
    "# Works next turn -- no restart.\n"
    "#\n"
    + "".join(f"{w}\n" for w in _DEFAULT_LIVING_WORDS)
)

_NEWCOMERS_TEMPLATE = (
    "# 'Newcomer' words -- an ADOPT with one of these as its object names no\n"
    "# species, so the park asks WHICH animal instead of taking the words for a\n"
    "# creature's name (e.g. 'welcome someone new', 'adopt a newcomer').\n"
    "#\n"
    "# One word (or short phrase) per line. Lines starting with # are ignored.\n"
    "# Delete any you don't want, or add your own ('a fresh face', 'a wee one').\n"
    "#\n"
    + "".join(f"{w}\n" for w in _DEFAULT_NEWCOMER_WORDS)
)

def _vocab_dir():
    return _VOCAB_DIR_OVERRIDE or (tff_engine.TEXT_DIR / _VOCAB_DIRNAME)

def _vocab_actions_path():
    return _vocab_dir() / "actions.txt"

def _vocab_rooms_path():
    return _vocab_dir() / "rooms.txt"

_ROOMS_TEMPLATE = (
    "# Room nicknames -- YOUR own names for rooms. Hand-edit freely, no JSON.\n"
    "#\n"
    "# Each line is:   yourname = a room (its real name, OR just its number)\n"
    "#   the cottage = Indoor 1\n"
    "#   the glade   = 4\n"
    "#   nursery     = Indoor 2\n"
    "#\n"
    "# Lines starting with # are ignored. One pair per line. Works next turn.\n"
    "# Then 'care for the cottage', 'expand the glade', 'list nursery' all work.\n"
    "# (You can also teach one in-game: remember Indoor 1 as the cottage)\n"
)

def _load_room_aliases():
    """Read park_words/rooms.txt: 'nickname = room' per line -> {nickname_lower:
    room_ref}. The right side is a real room name or a bare number, resolved
    against the live rooms at use time. Read fresh each call; bad lines skipped."""
    path = _vocab_rooms_path()
    _seed_file(path, _ROOMS_TEMPLATE)
    out = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        nick, target = line.split("=", 1)
        # Store article-stripped ('the cottage' -> 'cottage') so it matches
        # whether or not a command already peeled a leading 'the'.
        nick = _strip_lead(nick.strip().lower(), ("the", "a", "an")).strip()
        target = target.strip()
        if nick and target:
            out[nick] = target
    return out

def _vocab_areas_path():
    return _vocab_dir() / "areas.txt"

_AREAS_TEMPLATE = (
    "# Areas -- which parts of the park are near each other. Optional.\n"
    "#\n"
    "# Each line is:   a room = an area name\n"
    "#   the glimmer pond = waterside\n"
    "#   the owl roost    = the aviaries\n"
    "#   the bird house   = the aviaries\n"
    "#\n"
    "# Rooms sharing an area are 'nearby' each other when you look around.\n"
    "# Area names are just words -- writing a new one on the right creates it.\n"
    "# One area per room; naming a different one moves the room.\n"
    "#\n"
    "# Nothing here ever blocks you: every area can be reached from every\n"
    "# other, 'go to <room>' still works from anywhere, and a room you never\n"
    "# list is still reachable -- it just shows up under 'elsewhere in the\n"
    "# park' instead of beside something.\n"
    "#\n"
    "# Leave this file empty and the park behaves exactly as it did before.\n"
    "# Lines starting with # are ignored. One pair per line. Works next turn.\n"
)

def _vocab_groups_path():
    return _vocab_dir() / "groups.txt"

def _synonyms_for(word_dict, canonical, extra=()):
    """Every word in `word_dict` that maps to `canonical`, plus any `extra`
    phrase forms, as a readable comma list -- for the reference block."""
    seen = []
    for w, v in word_dict.items():
        if v == canonical and w not in seen:
            seen.append(w)
    for w in extra:
        if w not in seen:
            seen.append(w)
    return ", ".join(seen)

def _groups_template():
    """The seed content for groups.txt: instructions, then a REFERENCE of every
    word the game already knows (generated live from the vocab tables, so it
    can't drift), then room for the player's own words."""
    room_types = sorted({(spec.get("name") or tid)
                         for tid, spec in ROOM_TYPES.items()})
    everyone = sorted(_load_everyone_words())
    L = [
        "# Group words -- YOUR own names for KINDS of creatures. Hand-edit freely.",
        "#",
        "# Each line is:   your word = a group the game knows",
        "#   the oldies = elders",
        "#   lads       = males",
        "#",
        "# =====================================================================",
        "# WORDS THE GAME ALREADY KNOWS -- these just work; here for reference.",
        "# (Left = a group you can point YOUR words at. Right = what already works.)",
        "#",
        "# AGE:",
        "#   babies  <- " + _synonyms_for(_stagew(), "baby",
                                          ("little ones", "wee ones")),
        "#   adults  <- " + _synonyms_for(_stagew(), "adult", ("grown ups",)),
        "#   elders  <- " + _synonyms_for(_stagew(), "elder", ("old timers",)),
        "#",
        "# BOY / GIRL:",
        "#   males   <- " + _synonyms_for(_sexw(), "M"),
        "#   females <- " + _synonyms_for(_sexw(), "F"),
        "#",
        "# MOOD:",
        "#   lonely  <- " + _synonyms_for(_moodw(), "lonely"),
        "#   content <- " + _synonyms_for(_moodw(), "content"),
        "#   happy   <- " + _synonyms_for(_moodw(), "happy"),
        "#   beloved <- " + _synonyms_for(_moodw(), "beloved"),
        "#",
        "# COUPLES:",
        "#   paired  <- " + _synonyms_for(_bondw(), "paired"),
        "#   single  <- " + _synonyms_for(_bondw(), "single"),
        "#",
        "# The game ALSO filters by these (already known -- no need to add):",
        "#   species : " + ", ".join(_known_species_names()),
        "#   rooms   : by name or number, or by room type -- " + ", ".join(room_types),
        "#   everyone: " + ", ".join(everyone) + "   (edit these in everyone.txt)",
        "#   counts  : a number or a word -- 'two cats', 'a couple of hens', '3 dogs'",
        "#",
        "# And you can STACK them: 'the lonely adult male cats',",
        "# 'baby chickens in Outdoor 3', 'the single elder rabbits'.",
        "# =====================================================================",
        "#",
        "# YOUR OWN WORDS -- add below. Right side must be one of:",
        "#   babies  adults  elders  males  females  lonely  content  happy",
        "#   beloved  paired  single",
        "# (For words that mean EVERYONE, use everyone.txt instead.)",
        "#",
        "# wee bairns  = babies",
        "# the oldies  = elders",
        "# sweethearts = beloved",
        "",
    ]
    return "\n".join(L) + "\n"

def _vocab_creatures_dir():
    return _vocab_dir() / "creatures"

def _vocab_creature_path(sid):
    return _vocab_creatures_dir() / f"{sid}.txt"

def _vocab_placeholders_path():
    return _vocab_dir() / "placeholders.txt"

def _vocab_everyone_path():
    return _vocab_dir() / "everyone.txt"

def _vocab_newcomers_path():
    return _vocab_dir() / "newcomers.txt"

def _vocab_everywhere_path():
    return _vocab_dir() / "everywhere.txt"

def _vocab_relations_path():
    return _vocab_dir() / "relations.txt"


def relation_words(vocab_dir=None):
    """{what you type: which relation it means}. Longest phrase first when the
    caller matches, because 'in front of' has to beat 'in'."""
    path = (_vocab_dir() if vocab_dir is None else Path(vocab_dir)) / "relations.txt"
    _seed_file(path, _RELATIONS_TEMPLATE)
    out = dict(_DEFAULT_RELATION_WORDS)
    for word, target in (_read_word_map(path) or []):
        w, t = (word or "").strip().lower(), (target or "").strip().lower()
        if not w or w.startswith("say "):
            continue
        if t in tff_vocab.OFF_TARGETS:
            out.pop(w, None)
        elif t:
            out[w] = t
    return out


def relations_known(vocab_dir=None):
    """Every relation the file defines, in the order it defines them.

    The right-hand column of relations.txt IS the set. Used to offer somewhere
    else when a spot is taken, so what the park suggests is the keeper's own
    vocabulary rather than a list somebody wrote in Python.
    """
    seen, out = set(), []
    for _typed, rel in sorted(relation_words(vocab_dir).items()):
        if rel not in seen:
            seen.add(rel)
            out.append(rel)
    return out


def relation_label(relation, vocab_dir=None):
    """The word the park SAYS for a relation -- the keeper's, if they set one."""
    path = (_vocab_dir() if vocab_dir is None else Path(vocab_dir)) / "relations.txt"
    _seed_file(path, _RELATIONS_TEMPLATE)
    labels = dict(_DEFAULT_RELATION_LABELS)
    for word, target in (_read_word_map(path) or []):
        w = (word or "").strip().lower()
        if w.startswith("say ") and w[4:].strip():
            labels[w[4:].strip()] = (target or "").strip()
    return labels.get((relation or "").strip().lower(), relation)


def _vocab_directions_path():
    return _vocab_dir() / "directions.txt"

def _vocab_living_path():
    return _vocab_dir() / "living.txt"

def _vocab_describing_path():
    return _vocab_dir() / "describing.txt"

def _vocab_what_each_does_path():
    return _vocab_dir() / "what_each_does.txt"

def _vocab_grouping_path():
    return _vocab_dir() / "grouping.txt"

# What a describing word is allowed to mean, and which bucket it lands in.
# The right-hand side of a describing.txt line must be one of these.
_DESCRIBING_KIND = {
    "baby": "stage", "adult": "stage", "elder": "stage",
    "male": "sex", "female": "sex",
    "lonely": "mood", "content": "mood", "happy": "mood", "beloved": "mood",
    "paired": "bond", "single": "bond",
}

# The OTHER half of describing.txt: not what you may type, but what the park
# says back. Until 2026-08-10 this file only ran one way. You could teach the
# park that 'wee' means baby, and every reply still said "baby" at you -- and
# the same for moods, in the line under every creature in every room. A file
# that half-works is worse than one that isn't there yet: you make the change,
# nothing happens, and the reasonable conclusion is that the file is broken.
#
# Shape borrowed from how_close.txt, which is the one place that already had
# this right: a fixed set of stages on the left, your word on the right. You
# can't add a stage or move where one begins -- that's a rule -- but what it's
# CALLED is yours.
#
# Deliberately NOT "the first word listed for a tier wins", the way
# critter_fields.txt does it. That would be neater, and it would silently
# change what every existing park says: describing.txt ships alphabetically,
# so first-past-the-post makes 'babies' and 'aged' the printed words the
# moment this lands. An explicit line can't do that, and it tops up into an
# existing park cleanly because "call a baby" is a key that file has never
# seen.
FAMILY_HANDLES = ("couple", "parents", "grandparents", "friends",
                  "themselves", "anyone")
"""The handful of ids you can take off a creature, by name.

This is the whole vocabulary of relatedness. Everything the park can say about
who two animals are to each other is one of these on one animal matched
against one of these on the other -- so `family.txt` never mentions a field
name, and a park can invent a relation nobody shipped.

An earlier draft had eight fixed SENTENCES here instead ("the other one is in
the couple that had them"). They read beautifully and they were a menu: you
could name a relation and could not invent a way of being related, because the
eight were mine. The keeper, 2026-08-24: *"the brauder thinggy was, get as much out
of code as possible so the engin does minimul shit."* The eight turned out to
be combinations of three, which is why this list is short and the rule below is
one line.
"""


def handle_ids(cat, handle):
    """The ids `handle` names on this creature, as a set.

    Everything is a SET, including the ones that can only ever hold one id.
    That is what makes the matching rule a single line and what lets
    `grandparents` -- of which there are two, one behind each parent -- work
    without a case of its own.
    """
    if handle == "couple":
        return {cat.get("pair_id")} - {None, ""}
    if handle == "parents":
        return {cat.get("parent_pair_id")} - {None, ""}
    if handle == "grandparents":
        return set(cat.get("grandparent_pair_ids") or ()) - {None, ""}
    if handle == "friends":
        return set(cat.get("friends") or ())
    if handle == "themselves":
        return {cat.get("id")} - {None, ""}
    return set()


FAMILY_TIERS = (
    # key          this one        the other       one                      more than one
    ("partner",      "couple",       "couple",
     "call a partner", "call two or more partners"),
    ("friend",       "friends",      "themselves",
     "call a friend", "call two or more friends"),
    ("parent",       "parents",      "couple",
     "call a parent", "call two or more parents"),
    ("child",        "couple",       "parents",
     "call a child", "call two or more children"),
    ("sibling",      "parents",      "parents",
     "call a sibling", "call two or more siblings"),
    ("close to",     "anyone",       "anyone",
     "call anyone else close", "call two or more others close"),
)
"""Who someone can BE to someone else -- the set, and the order.

The seed for `park_words/family.txt`; the file is written out of this and read
back by `family_tiers()`, so the two cannot disagree.

Read in order, and the order IS the rule: your partner is your partner even if
they are also somehow family. `close to` uses `anyone`, which matches
everybody, so it must stay last.

**Every row is a set overlap between the two creatures already in hand.** That
is a constraint, not a style. A room in the real park holds **8,210
creatures** and `_company_summary` asks who each companion is, so a relation
that had to go LOOKING -- climbing a family tree to find a grandparent --
would be quadratic in that room. That is the bonding-clock mistake exactly: a
timer per couple in a room of 837 gave 171,976 of them and a 10.3 MB save. The
sets here hold at most two ids, off the two animals being compared.

Grandparents and cousins need no code: births stamp `grandparent_pair_ids`, so
`grandparents ↔ couple` and `grandparents ↔ grandparents` are rows somebody can
write in the file tonight.
"""


def family_tier_keys():
    """Just the keys, in order."""
    return tuple(row[0] for row in family_tiers())


def _vocab_family_path():
    return _vocab_dir() / "family.txt"


_FAMILY_EXAMPLE = """\
# A worked example, because this is the whole idea:
#
#     Parent
#     this one: parents
#     the other: couple
#
# Read it as a question the park asks about two animals stood together:
#
#     "Is the couple that had THIS ONE the same couple THE OTHER is in?"
#
# If yes, the other one is this one's parent. That is all a parent is.
#
# Now change one word:
#
#     Sibling
#     this one: parents
#     the other: parents
#
#     "Were they both had by the same couple?" -- that is a sibling.
#
# And one the park does not ship, which you can add today:
#
#     Cousin
#     this one: grandparents
#     the other: grandparents
#
#     "Do they share a grandparent couple?" -- that is a cousin.
#     Put it AFTER Sibling, or brothers and sisters would match it first.
"""


def _family_template():
    """Seed body for family.txt, written OUT of FAMILY_TIERS.

    Generated rather than typed, for the same reason describing.txt is: a
    relation added to the table shows up in a new park's file by itself, and a
    relation added to the FILE is read back by `family_tiers()`. Both
    directions, which is the rule a word file lives or dies by.
    """
    out = [
        "# Who someone can be to someone else.",
        "#",
        "# When the park says who is in a room with an animal, it works out",
        "# what each of them is TO that animal -- their partner, their",
        "# sibling, someone they are simply close to. This file is that list.",
        "#",
        "# Two animals are involved, so the lines have to tell them apart:",
        "#",
        "#     this one    the animal being described",
        "#     the other   whoever is stood there with them",
        "#",
    ]
    out += _FAMILY_EXAMPLE.rstrip("\n").splitlines()
    out += [
        "#",
        "# The words you can put on either line:",
        "#",
        "#     couple         the pair they are in now",
        "#     parents        the couple that had them",
        "#     grandparents   the couples that had their parents (two of them)",
        "#     friends        everyone on their friends list",
        "#     themselves     just them",
        "#     anyone         matches anybody -- only useful as the catch-all",
        "#",
        "# The park reads these top to bottom and STOPS at the first that",
        "# fits, so the order matters. Keep the catch-all last.",
        "#",
        "# Each one is a name, then its two lines. TWO blank lines between",
        "# them. Delete any you do not want. Rewrite any you do.",
        "#",
        "# The names here are the park's own; the WORDS it prints for them",
        "# are in describing.txt.",
        "",
    ]
    for key, mine, theirs, _one, _many in FAMILY_TIERS:
        out.append("")
        out.append(key[:1].upper() + key[1:])
        out.append("this one: " + mine)
        out.append("the other: " + theirs)
        out.append("")
    return "\n".join(out).strip() + "\n"


def _family_field_words():
    """{the words down the left of family.txt: which side they mean}.

    The same generic helper needs.txt uses -- `field_words(dir, "family")` over
    park_words/family_fields.txt -- rather than a table of its own. Reuse
    matters here beyond tidiness: a fourth bespoke reader is the thing this
    whole area is being redesigned to stop.
    """
    try:
        import tff_vocab
        typed, _labels = tff_vocab.field_words(_vocab_dir(), "family")
        return typed
    except Exception:                       # pragma: no cover
        import tff_vocab
        return {w: k
                for k, ws in tff_vocab.FAMILY_FIELD_WORDS.items() for w in ws}


def _parse_family_text(text):
    """Read family.txt back into rows shaped like FAMILY_TIERS.

    The SHAPE is read by `tff_rules.read_blocks` -- the same reader needs.txt
    goes through. What is left here is the part that is genuinely about
    relations: that both sides must name a handle the park can actually take
    off a creature.

    Still strict where being wrong would quietly rewrite whose family is
    whose: a handle the park does not know DROPS that entry rather than
    guessing, because a relation that silently matched the wrong thing would
    rename people's families with nothing to say why. Returns [] if nothing
    usable came out, and the caller keeps the shipped table -- an unreadable
    file must never leave a park with no way to say who anyone is.
    """
    rows = []
    for block in tff_rules.read_blocks(text, _family_field_words()):
        mine = (block.get("mine") or "").strip().lower()
        theirs = (block.get("theirs") or "").strip().lower()
        if mine not in FAMILY_HANDLES or theirs not in FAMILY_HANDLES:
            continue
        low = block.name.strip().lower()
        if not low:
            continue
        rows.append((low, mine, theirs,
                     "call a " + low, "call two or more " + low + "s"))
    # A shipped row keeps its hand-written line keys, so a park that already
    # reworded 'call two or more children' in describing.txt is not silently
    # moved onto 'call two or more childs'.
    shipped = {r[0]: r for r in FAMILY_TIERS}
    return [(r[0], r[1], r[2]) + shipped[r[0]][3:]
            if r[0] in shipped else r for r in rows]


_FAMILY_CACHE = {}


def family_tiers():
    """The relation table -- from family.txt when it is readable, else the
    shipped FAMILY_TIERS.

    mtime-cached like every other word file, so an edit takes effect next turn
    with no restart. The cache matters more here than most: 8,210 creatures in
    one room, and this is asked once per companion.
    """
    path = _vocab_family_path()
    stamp = tff_engine.file_stamp(path)
    if stamp is None:
        return FAMILY_TIERS
    hit = _FAMILY_CACHE.get(str(path))
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        rows = _parse_family_text(path.read_text(encoding="utf-8"))
    except OSError:
        rows = []
    out = tuple(rows) if rows else FAMILY_TIERS
    _FAMILY_CACHE[str(path)] = (stamp, out)
    return out


def relation_tier(cat, other, friend_ids=None):
    """WHICH relation `other` is to `cat` -- the internal tier, never the word.

    Deliberately separate from the word for it: the caller used to group
    companions by the WORD and look each group up by the English name of the
    tier, so renaming 'partner' in describing.txt made every partner silently
    vanish from the 'Here with them:' line -- a rename that deletes people from
    a sentence with nothing to say why.

    **One rule, for every relation there is or ever will be:** take the ids
    each side names and see whether they overlap. `anyone` overlaps nothing,
    so it is handled as the catch-all it is.
    """
    for key, mine, theirs, _one, _many in family_tiers():
        if mine == "anyone" or theirs == "anyone":
            return key
        if handle_ids(cat, mine) & handle_ids(other, theirs):
            return key
    rows = family_tiers()
    return rows[-1][0] if rows else "close to"


_LABEL_LINE_KEYS = {
    "call a baby": ("stage", "baby"),
    "call an adult": ("stage", "adult"),
    "call an elder": ("stage", "elder"),
    "call a lonely one": ("mood", "lonely"),
    "call a content one": ("mood", "content"),
    "call a happy one": ("mood", "happy"),
    "call a beloved one": ("mood", "beloved"),
    # Who someone is to someone else, and which sex they are. Same story:
    # describing.txt took your words for these going in and answered in its
    # own coming out.
    # The kin lines are GENERATED from FAMILY_TIERS below --
    # see the update() after this dict.
    "call a male": ("sex", "male"),
    "call a female": ("sex", "female"),
    # And the same six for MORE than one of them. The 'Here with them:' line
    # needs a plural, and until now it carried its own copy of all six words
    # in code -- so renaming a partner in this file moved what one creature
    # was CALLED and left the line listing them saying 'partner' anyway.
    # The words a GROUP is called by when the park says a group back to you:
    # 'all the lonely adult cats', 'all the bonded ones'. The singulars above
    # were already yours; these were the plural and the catch-all nouns, in
    # code, in the phrase echoed back on nearly every bulk command.
    "call two or more males": ("sex_many", "male"),
    "call two or more females": ("sex_many", "female"),
    "call a paired one": ("bond", "paired"),
    "call an unpaired one": ("bond", "single"),
    "call a bunch of them": ("group", "ones"),
    "call any creature at all": ("group", "creatures"),
}


def label_line_keys():
    """{the describing.txt line: the slot it fills}, kin rows included.

    Derived ON EVERY CALL rather than stamped into `_LABEL_LINE_KEYS` at
    import. The kin half comes from FAMILY_TIERS, and generating it once at
    import would mean a change to that table needed a RESTART to be seen --
    which is the wrong shape for this project twice over. Every other word file
    here is mtime-cached and takes effect next turn, and FAMILY_TIERS is headed
    for a file of its own; wiring it up at import would quietly make that
    impossible later, in a way whose only symptom is an edit that does nothing.

    Caught by dev/family_is_a_table_smoke.py, which swaps the table and asks
    for the line keys without restarting anything.
    """
    keys = dict(_LABEL_LINE_KEYS)
    for row in family_tiers():
        # A row is (key, this-one handle, the-other handle, one, more-than-one)
        # -- unpacked by name rather than indexed, because indexing is what
        # went wrong when the handles were added and the two line keys shifted
        # along by one. The symptom was 'call a grandparent' filling the PLURAL
        # slot, which reads like a wiring bug and is really an off-by-one.
        _key, _mine, _theirs, _one, _many = row
        keys[_one] = ("kin", _key)
        keys[_many] = ("kin_many", _key)
    return keys

_DEFAULT_LABELS = {
    ("stage", "baby"): "baby", ("stage", "adult"): "adult",
    ("stage", "elder"): "elder",
    ("mood", "lonely"): "lonely", ("mood", "content"): "content",
    ("mood", "happy"): "happy", ("mood", "beloved"): "beloved",
    ("kin", "partner"): "partner", ("kin", "friend"): "friend",
    ("kin", "parent"): "parent", ("kin", "child"): "child",
    ("kin", "sibling"): "sibling", ("kin", "close to"): "close to",
    ("sex", "male"): "male", ("sex", "female"): "female",
    ("kin_many", "partner"): "partners", ("kin_many", "friend"): "friends",
    ("kin_many", "parent"): "parents", ("kin_many", "child"): "little ones",
    ("kin_many", "sibling"): "siblings",
    ("kin_many", "close to"): "companions",
    ("sex_many", "male"): "males", ("sex_many", "female"): "females",
    ("bond", "paired"): "bonded", ("bond", "single"): "single",
    ("group", "ones"): "ones", ("group", "creatures"): "creatures",
}


_LABELS_THIS_MOVE = {"turn": None, "labels": None}


def describing_labels():
    """{(kind, tier): the word to print}, from describing.txt over the
    shipped defaults. Never empty -- an absent or blanked line keeps ours.

    Worked out once per move and shared (7 Dec 2026): it was built afresh for
    every creature, 9,700 times in one look at a big park. An edit to
    describing.txt or family.txt still shows on the very next move. Callers
    only read it; nothing may change the dict it hands back."""
    turn = tff_engine.move_key()
    if turn and _LABELS_THIS_MOVE["turn"] == turn:
        return _LABELS_THIS_MOVE["labels"]
    labels = _describing_labels_fresh()
    if turn:
        _LABELS_THIS_MOVE["turn"], _LABELS_THIS_MOVE["labels"] = turn, labels
    return labels


def _describing_labels_fresh():
    labels = dict(_DEFAULT_LABELS)
    # A relation added to FAMILY_TIERS without a shipped word here still has to
    # PRINT as something. Falling back to the tier's own key means a new row is
    # usable the moment it exists -- it reads 'grandparent' until somebody
    # gives it a nicer word in describing.txt, rather than raising KeyError on
    # the line that lists who is in the room with you.
    for key, _mine, _theirs, _one, _many in family_tiers():
        labels.setdefault(("kin", key), key)
        labels.setdefault(("kin_many", key), key + "s")
    _keys = label_line_keys()
    for word, value in (_read_word_map_cached(_vocab_describing_path()) or []):
        slot = _keys.get(word)
        if slot and value:
            labels[slot] = value
    return labels

# The game stores sex as M/F internally; the file speaks plain words.
_SEX_CANON = {"male": "M", "female": "F"}

def _describing_template():
    """Seed body for describing.txt -- every shipped age / sex / mood / bond
    word as an editable 'word = meaning' line, grouped with headings so it
    reads like a list rather than a config file."""
    def block(title, pairs):
        out = ["#", "# --- %s ---" % title]
        out += ["%s = %s" % (w, v) for w, v in pairs]
        return out
    lines = [
        "# Describing words -- YOUR words for describing creatures, so",
        "# 'care for the wee ones', 'pet the oldies', 'move the lads' all work.",
        "#",
        "# Each line is:   yourword = a description the game knows",
        "#   age:   baby   adult   elder",
        "#   sex:   male   female",
        "#   mood:  lonely   content   happy   beloved",
        "#   bond:  paired   single",
        "#",
        "# Lines starting with # are ignored. Delete any you don't want, add",
        "# your own. Works next turn -- no restart.",
    ]
    inv = {v: k for k, v in _SEX_CANON.items()}
    lines += block("age", sorted(_DEFAULT_STAGE_WORDS.items()))
    lines += block("sex", [(w, inv.get(v, v))
                           for w, v in sorted(_DEFAULT_SEX_WORDS.items())])
    lines += block("mood", sorted(_DEFAULT_MOOD_WORDS.items()))
    lines += block("bond", sorted(_DEFAULT_BOND_WORDS.items()))
    # The other direction. Everything above decides what you may TYPE; these
    # seven decide what the park SAYS -- the words in the line under every
    # creature, in every room, every time you look. Without them the file only
    # ran one way: teach it 'wee = baby' and it still answered "baby".
    lines += [
        "#",
        "# --- and what the park CALLS them back ---",
        "# The lines above are words YOU may type. The ones below are the words",
        "# the park says to you -- change the right-hand side to anything.",
        "# You can't add a stage or move where one begins; that's a rule. What",
        "# it's CALLED is yours.",
        "#   e.g.   call a baby = wee one",
    ]
    lines += ["%s = %s" % (line_key, _DEFAULT_LABELS[slot])
              for line_key, slot in label_line_keys().items()]
    lines += ["#", "# --- your own words go below ---",
              "#   e.g.   wee ones = baby", ""]
    return "\n".join(lines)

# The structural words of the 'let mice live in the barn' sentence: what it may
# BEGIN with, and the word in the MIDDLE that separates the animal from the
# room. Moved here from tff_play so the file template can be built beside every
# other one.
#
# Articles sit in the START half only, deliberately. They are not stripped from
# the middle, so a room actually named 'the mouse house' survives.
_DEFAULT_LIVING_FRONT = ("let", "allow", "admit", "permit", "please",
                         "the", "a", "an", "some")
_DEFAULT_LIVING_MID = ("live", "lives", "living", "belong", "belongs",
                       "belonging", "can", "could", "now", "stay",
                       "in", "into", "to", "for", "and")

_LIVING_FRAME_TEMPLATE = (
    "# The shape of 'let mice live in the barn'.\n"
    "#\n"
    "# The game finds the animal and the room by stepping over the words\n"
    "# around them. This file is those words.\n"
    "#\n"
    "# Each line is:   yourword = start    a word the sentence may BEGIN with\n"
    "#                                     ('LET mice live in the barn')\n"
    "#            or:  yourword = middle   the word BETWEEN animal and room\n"
    "#                                     ('let mice LIVE IN the barn')\n"
    "#\n"
    "# Add your own, or turn one off:   some = off\n"
    "#\n"
    "# Worth knowing: a word here is stepped over, so if you name a room or a\n"
    "# creature one of these words, that sentence will not find it. Turning\n"
    "# the word off here is how you get the name back.\n"
    "#\n"
    "# Articles ('the', 'a') are START words only. They are deliberately NOT\n"
    "# stepped over in the middle, so a room actually called 'the mouse\n"
    "# house' still resolves.\n"
    "#\n"
    "# Lines starting with # are ignored. Works next turn -- no restart.\n"
    "#\n"
    "# --- words the sentence may begin with ---\n"
    + "".join("%s = start\n" % w for w in sorted(_DEFAULT_LIVING_FRONT))
    + "#\n# --- words that sit between the animal and the room ---\n"
    + "".join("%s = middle\n" % w for w in sorted(_DEFAULT_LIVING_MID))
)


def _vocab_living_frame_path():
    return _vocab_dir() / "living_frame.txt"


_GROUPING_TEMPLATE = (
    "# Grouping words -- the little words that shape a group phrase.\n"
    "#\n"
    "# Each line is:   yourword = all       makes a category into a group\n"
    "#                                      ('ALL cats', 'EVERY rabbit')\n"
    "#            or:  yourword = ignore    a word with no meaning inside a\n"
    "#                                      group phrase, skipped when matching\n"
    "#                                      ('the lonely ONES', 'little bunnies')\n"
    "#\n"
    "# Lines starting with # are ignored. Works next turn -- no restart.\n"
    "#\n"
    "# --- words that mean 'the whole lot of them' ---\n"
    + "".join("%s = all\n" % w for w in sorted(_DEFAULT_COLLECTIVE_DETERMINERS))
    + "#\n# --- words to skip over ---\n"
    + "".join("%s = ignore\n" % w for w in sorted(_DEFAULT_GROUP_FILLER_WORDS))
)

# Parsed-file caches keyed on the file's modification time: an edit lands on the
# very next command (the mtime changes), but a busy turn doesn't re-read and
# re-parse the file for every single token it checks.
_DESCRIBING_CACHE = {"mtime": None, "data": None}

_WORD_MAP_CACHE = {}


def _read_word_map_cached(path):
    """_read_word_map, read again only when the file has changed. Callers get
    the same list back, so they must not change it."""
    stamp = tff_engine.file_stamp(path)
    key = str(path)
    hit = _WORD_MAP_CACHE.get(key)
    if hit is not None and hit[0] == stamp and stamp is not None:
        return hit[1]
    data = _read_word_map(path)
    _WORD_MAP_CACHE[key] = (stamp, data)
    return data


def _read_word_map(path):
    """Read a 'word = meaning' file into a list of (word, meaning) pairs, or
    None when it can't be read. Blank lines and #-comments skipped."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    out = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        w, v = line.split("=", 1)
        w, v = w.strip().lower(), v.strip().lower()
        if w and v:
            out.append((w, v))
    return out

def _load_describing_words():
    """Read describing.txt (seed on first access) -> (sex, stage, mood, bond)
    dicts of word -> canonical value. Falls back to the code defaults if the
    file is missing or empty, so the feature never silently dies."""
    path = _vocab_describing_path()
    _seed_file(path, _describing_template())
    mt = tff_engine.file_stamp(path)
    if _DESCRIBING_CACHE["data"] is not None and _DESCRIBING_CACHE["mtime"] == mt:
        return _DESCRIBING_CACHE["data"]
    pairs = _read_word_map(path)
    sex, stage, mood, bond = {}, {}, {}, {}
    for w, v in (pairs or []):
        kind = _DESCRIBING_KIND.get(v)
        if kind == "sex":
            sex[w] = _SEX_CANON.get(v, v)
        elif kind == "stage":
            stage[w] = v
        elif kind == "mood":
            mood[w] = v
        elif kind == "bond":
            bond[w] = v
    if not (sex or stage or mood or bond):
        sex, stage, mood, bond = (dict(_DEFAULT_SEX_WORDS),
                                  dict(_DEFAULT_STAGE_WORDS),
                                  dict(_DEFAULT_MOOD_WORDS),
                                  dict(_DEFAULT_BOND_WORDS))
    data = (sex, stage, mood, bond)
    _DESCRIBING_CACHE["mtime"], _DESCRIBING_CACHE["data"] = mt, data
    return data

def _vocab_politeness_path():
    return _vocab_dir() / "politeness.txt"

def _vocab_session_path():
    return _vocab_dir() / "session_words.txt"

def _vocab_questions_path():
    return _vocab_dir() / "questions.txt"

def _catalog_questions_seed_pairs():
    """The whole-line questions the game ships, as plain (phrase, command).

    Built from parts rather than typed out, because the shapes are regular and
    a hand-written list of forty lines drifts. These used to be six patterns
    in tff_play, which meant a player could ADD a way of asking but could
    never see or change the ones already there -- and "what can i build" is
    exactly the sort of phrase somebody wants to reword or translate.
    """
    pairs = []
    kinds = ("", "kind of", "kinds of")
    for k in kinds:
        for r in ("room", "rooms"):
            lead = (" ".join(x for x in ("what", k, r) if x))
            pairs.append((lead + " can i build", "list room types"))
    pairs.append(("what can i build", "list room types"))
    for k in kinds:
        for r in ("room", "rooms"):
            phrase = " ".join(x for x in (k, r) if x)
            pairs.append((phrase + " type", "list room types"))
            pairs.append((phrase + " types", "list room types"))

    # Singular AND plural: the patterns these replace accepted 'what animal
    # can i adopt' as well as 'what animals', and dropping the singular would
    # have been a silent narrowing that no test would have caught.
    for noun in ("animal", "animals", "species", "critter", "critters"):
        for verb in ("have", "adopt", "get", "welcome"):
            pairs.append(("what %s can i %s" % (noun, verb), "list species"))
        for tail in ("are there", "are available"):
            pairs.append(("what %s %s" % (noun, tail), "list species"))
    pairs.append(("what can i adopt", "list species"))

    for m in ("meter", "meters"):
        for tail in ("are there", "exist"):
            pairs.append(("what %s %s" % (m, tail), "list meters"))

    seen, out = set(), []
    for phrase, cmd in pairs:
        if phrase not in seen:
            seen.add(phrase)
            out.append((phrase, cmd))
    return tuple(out)


DEFAULT_CATALOG_QUESTIONS = _catalog_questions_seed_pairs()


def shipped_phrasings():
    """Every phrasing the game ships: the generated question families first,
    then the hand-written list.

    Kept separate from _DEFAULT_PHRASING_REWRITES on purpose. That name holds
    a literal tuple, which is what dev/vocab_surfacing_smoke.py takes its
    census from -- folding a function call into it made the words invisible to
    the guard, and the guard's no-ghosts check said so.
    """
    return _question_lead_lines() + _DEFAULT_PHRASING_REWRITES


def _questions_template():
    """Seed for questions.txt: the shipped questions as real editable lines,
    then room for the player's own."""
    L = [
        "# Ways of ASKING -- a whole phrase turned into a command.",
        "#",
        "# Each line is:   your whole phrase = a command the game knows",
        "#   what critters can i get = list species",
        "#   show me the babies      = list babies",
        "#   who needs feeding       = look meters",
        "#",
        "# Matches the WHOLE line you typed (punctuation and case don't",
        "# matter), so a phrase here can never eat part of a real command.",
        "#",
        "# Turn one off with:   what can i build = off",
        "#",
        "# Lines starting with # are ignored. Works next turn -- no restart.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    L += ["%s = %s" % (phrase, cmd)
          for phrase, cmd in DEFAULT_CATALOG_QUESTIONS]
    L += ["#", "# --- Your own ways of asking go below ---",
          "#   e.g.   whats in the barn = look the barn", ""]
    return "\n".join(L)

# The polite preambles that ship, as plain phrases (the code default used to be
# one big regex; the file speaks phrases and the regex is rebuilt from it).
_DEFAULT_POLITE_LEADS = (
    "please", "pls", "plz", "kindly", "now",
    "can you", "could you", "would you", "will you", "can u",
    "i want to", "i wanna", "i would like to", "i'd like to",
    "i'd like you to", "i need to", "i need you to",
    "let's", "lets", "go ahead and", "why don't you", "would you mind",
    "how about you", "maybe you can", "you should", "you could",
)

# Filler ignored when you ANSWER a question -- replying "i meant Indoor 2"
# to "which room?" just means "Indoor 2". Seeds the "= answer" half of
# politeness.txt; the file wins thereafter.
_DEFAULT_ANSWER_PADDING = {"i", "meant", "mean", "means", "it's", "its",
                          "the", "a", "an", "did", "you"}

_POLITENESS_TEMPLATE = (
    "# Padding words -- the filler the game politely ignores.\n"
    "#\n"
    "# Each line is:   yourword = command | answer\n"
    "#   command -> peeled off the FRONT of a command, so\n"
    "#              'please can you breed the cats' is just 'breed the cats'\n"
    "#   answer  -> ignored when you ANSWER a question, so replying\n"
    "#              'i meant Indoor 2' to 'which room?' just means 'Indoor 2'\n"
    "#\n"
    "# Apostrophes are optional when matching (i'd and id both work).\n"
    "# Lines starting with # are ignored. Works next turn -- no restart.\n"
    "#\n"
    "# --- peeled off a command ---\n"
    + "".join("%s = command\n" % w for w in _DEFAULT_POLITE_LEADS)
    + "#\n# --- ignored in an answer ---\n"
    + "".join("%s = answer\n" % w for w in sorted(_DEFAULT_ANSWER_PADDING))
    + "#\n# --- your own padding goes below ---\n"
    "#   e.g.   be a dear and = command\n"
)

def _session_template():
    """Seed body for session_words.txt -- the words that steer a walkthrough."""
    lines = [
        "# Walkthrough words -- what you say while the game is asking you",
        "# questions (making a new animal, making a room, editing one).",
        "#",
        "# Each line is:   yourword = skip | cancel | done | back | review | none",
        "#   skip    -> 'you pick for me' on this question",
        "#   cancel  -> back out of the whole walkthrough",
        "#   done    -> finished editing, that's all",
        "#   back    -> undo my last answer, ask me that one again",
        "#   review  -> show me everything you've got so far",
        "#   none    -> 'they don't have any' (e.g. no disabilities)",
        "#   leave   -> not an answer at all -- drop the questions and run",
        "#              this as an ordinary command instead",
        "#   yes     -> 'go on then' to an offer ('shall I make them a room?')",
        "#",
        "# Lines starting with # are ignored. Works next turn -- no restart.",
        "#",
        "# --- skip ---",
    ]
    lines += ["%s = skip" % w for w in sorted(_DEFAULT_SPECIES_SKIP_WORDS)]
    lines += ["#", "# --- cancel ---"]
    lines += ["%s = cancel" % w for w in sorted(_DEFAULT_SPECIES_ABORT_WORDS)]
    lines += ["#", "# --- done ---"]
    lines += ["%s = done" % w for w in sorted(_DEFAULT_EDIT_DONE_WORDS)]
    lines += ["#", "# --- back ---"]
    lines += ["%s = back" % w for w in sorted(_DEFAULT_SPECIES_BACK_WORDS)]
    lines += ["#", "# --- review ---"]
    lines += ["%s = review" % w for w in sorted(_DEFAULT_SPECIES_REVIEW_WORDS)]
    lines += ["#", "# --- none ---"]
    lines += ["%s = none" % w for w in sorted(_DEFAULT_SPECIES_NONE_WORDS)]
    lines += ["#", "# --- leave ---",
              "#   Matched only when the WHOLE line is one of these. A",
              "#   description can start with 'look', so a first-word match",
              "#   would eat it; a bare 'look' can't be mistaken for an answer.",
              "#   Don't add a word someone might genuinely answer WITH."]
    lines += ["%s = leave" % w for w in sorted(_DEFAULT_WALKTHROUGH_BREAKOUT)]
    lines += ["#", "# --- yes ---",
              "#   Ways of saying 'go on then' to an offer -- the game asking",
              "#   'shall I make them a room?'. Your ordinary yes-words from",
              "#   answers.txt work here too; these are the extra phrases that",
              "#   only make sense as an answer to that offer."]
    lines += ["%s = yes" % w for w in sorted(_DEFAULT_ROOM_OFFER_YES)]
    lines += ["#", "# --- your own words go below ---", ""]
    return "\n".join(lines)

def _sexw():
    return _load_describing_words()[0]

def _stagew():
    return _load_describing_words()[1]

def _moodw():
    return _load_describing_words()[2]

def _bondw():
    return _load_describing_words()[3]

def set_vocab_dir(path):
    """Point the hand-editable vocabulary FOLDER at `path` (or None to reset to
    the in-game default). A host (e.g. Hearthkin) calls this to keep the files in
    a stable, findable, per-user spot that survives the game folder being
    updated. Standalone play leaves it unset and uses the game's own folder."""
    global _VOCAB_DIR_OVERRIDE
    _VOCAB_DIR_OVERRIDE = Path(path) if path else None

# Word files already checked for shipped additions this run. These files are
# read on nearly every turn, so the check must happen once per run and not once
# per read -- reading actions.txt from disk per candidate name is exactly the
# kind of thing that made 'tidy names' take two minutes. Cleared by
# reload_content, so `reload` re-checks without a restart.
_TOPPED_UP = set()

def _seed_file(path, content):
    """Write `content` to `path` if it doesn't exist yet, and -- once per run --
    offer an existing file any word the game has started shipping since that
    file was written.

    Seeding alone meant a park made a year ago never heard about a new verb, a
    new group word or a new spelling: the file existed, so it was left alone
    forever. tff_engine.top_up_text_file only ever APPENDS, keeps a word the
    player reworded, and never brings back one they deleted or switched off
    with 'word = off'.

    Best-effort throughout: a seed or top-up failure never breaks a turn (the
    loaders fall back to the code defaults)."""
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    except OSError:
        return
    key = str(path)
    if key in _TOPPED_UP:
        return
    _TOPPED_UP.add(key)
    try:
        # A file we just wrote has no baseline, so this records one and adds
        # nothing -- which is what we want: it already IS what we ship.
        tff_engine.top_up_text_file(path, content)
    except Exception:
        pass

def _species_id_only(name):
    """Resolve a name to a real species id WITHOUT consulting the nickname file
    (so the file loaders can't recurse). Real species id / display name, or a
    chat-taught species alias. Returns the sid, or None."""
    key = (name or "").strip().lower()
    if not key:
        return None
    _ensure_content()  # species may not be loaded yet if called before a command
    for sid, data in SPECIES_DATA.items():
        if sid.lower() == key or ((data.get("spec") or {}).get("name", "")).lower() == key:
            return sid
    j = _load_aliases().get("species", {}).get(key)
    if j:
        for sid in SPECIES_DATA:
            if sid.lower() == str(j).lower():
                return sid
    return None

def _resolve_action_meaning(meaning):
    """Resolve an actions-file right-hand-side ('pet') to ('verbs', token) or
    ('species', sid). Uses built-ins + chat-taught JSON only, never the vocab
    files -- so the loaders can't recurse. None for an unknown meaning."""
    m = (meaning or "").strip().lower()
    if not m:
        return None
    if m in _KNOWN_VERB_TOKENS:
        return ("verbs", m)
    jverbs = _load_aliases().get("verbs", {})
    if jverbs.get(m) in _KNOWN_VERB_TOKENS:
        return ("verbs", jverbs[m])
    sid = _species_id_only(m)
    if sid:
        return ("species", sid)
    return None

def _load_vocab_actions():
    """Read actions.txt (seed on first access). Each 'word = action' line adds a
    verb (or species) alias. Returns {'verbs': {word: token}, 'species': {word:
    sid}}. Read fresh; unparseable lines skipped."""
    path = _vocab_actions_path()
    _seed_file(path, _ACTIONS_TEMPLATE)
    out = {"verbs": {}, "species": {}}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, meaning = line.split("=", 1)
        word = word.strip().lower()
        if not word:
            continue
        resolved = _resolve_action_meaning(meaning)
        if resolved:
            out[resolved[0]][word] = resolved[1]
    return out

def _seed_creatures(cdir):
    """Seed one nickname file per species (creatures/<species>.txt) if it isn't
    there -- so each species is self-contained, no headers.

    EVERY loaded species, not just the four that ship with nicknames of their
    own. Only four files existed, so the other fourteen had nowhere to put a
    nickname: a keeper calling their AIs 'data' had no file to write it in, and
    the word simply had no meaning. An empty file with a header is the whole
    fix -- it's the invitation, and the place to put the answer."""
    seen = set()
    for sid, nicks in _DEFAULT_CREATURE_NICKNAMES.items():
        seen.add(sid)
        _seed_file(cdir / f"{sid}.txt", _creature_file_content(sid, nicks))
    try:
        species = list(tff_engine.SPECIES_DATA)
    except Exception:
        species = []
    for sid in species:
        if sid and sid not in seen:
            _seed_file(cdir / f"{sid}.txt", _creature_file_content(sid))

def _load_vocab_creatures():
    """Read every creatures/<species>.txt file (seeding the defaults on first
    access). The FILENAME names the species; each line is one bare nickname.
    Returns {nickname: sid}. Read fresh; a file whose name isn't a real species
    is skipped."""
    cdir = _vocab_creatures_dir()
    _seed_creatures(cdir)
    out = {}
    try:
        files = sorted(cdir.glob("*.txt"))
    except OSError:
        return out
    for f in files:
        sid = _species_id_only(f.stem)
        if not sid:
            continue
        try:
            raw = f.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in raw.splitlines():
            line = line.strip().lower()
            if line and not line.startswith("#"):
                out[line] = sid
    return out

def _placeholder_words():
    """This park's fill-in words. tff_vocab owns them because tff_engine fills
    lines in too, and the engine sits below this module."""
    try:
        return tff_vocab.placeholder_words(_vocab_dir())
    except Exception:
        return {w: w for w in tff_vocab.PLACEHOLDER_WORDS}


def normalize_placeholders(text, words=None):
    """Accept whichever brackets someone wrote round a fill-in word."""
    return tff_vocab.normalize_placeholders(
        text, words if words is not None else _placeholder_words())


def _load_everyone_words():
    """Read everyone.txt (seed on first access) -> a set of collective words
    that mean 'every creature in every room'. Falls back to the code defaults if
    the file can't be read, so the feature never silently dies."""
    path = _vocab_everyone_path()
    _seed_file(path, _EVERYONE_TEMPLATE)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return set(_DEFAULT_EVERYONE_WORDS)
    out = set()
    for line in raw.splitlines():
        line = line.strip().lower()
        if line and not line.startswith("#"):
            out.add(line)
    return out

_MIGRATED_LEARNED = False

def _migrate_learned_to_files():
    """Copy anything already in aliases.json into the word files, once.

    Without this, the words a park learned BEFORE teaching started writing to
    files stay invisible forever -- on the keeper's park that's `pett`, `tity`,
    `convirt`, `audobreed`, `browny` and `trible`, six words they taught and
    could not see or turn off. Copy, don't move: the JSON stays exactly as it
    was, so nothing stops working if this is ever rolled back, and
    _append_learned_line skips a line that's already present so running it
    again is harmless.
    """
    global _MIGRATED_LEARNED
    if _MIGRATED_LEARNED:
        return
    _MIGRATED_LEARNED = True
    try:
        data = _load_aliases()
        for word, target in (data.get("verbs") or {}).items():
            if word and target and not _unteachable(word):
                _append_learned_line(_vocab_actions_path(), f"{word} = {target}")
        for word, target in (data.get("species") or {}).items():
            sid = _species_id_only(target) or target
            path = _vocab_creature_path(sid) if sid else None
            if word and path is not None:
                _append_learned_line(path, word)
    except Exception:
        pass                          # a migration must never break a turn

def _effective_aliases():
    """The alias maps used for RESOLVING words at read time: chat-taught
    (aliases.json) overlaid on the editable actions + creatures files, JSON
    winning a conflict. NOT used by the write path -- `_learn_alias`/`forget`/
    `taught` stay pure-JSON, so a file word never gets written into aliases.json."""
    _migrate_learned_to_files()
    base = _load_aliases()
    va = _load_vocab_actions()
    vc = _load_vocab_creatures()
    # Drop any structural word that was taught as a verb in an older session
    # (see _unteachable) -- filtering on READ means a poisoned aliases.json can
    # never fire, without rewriting the player's file behind their back.
    _verbs = {**va.get("verbs", {}), **base.get("verbs", {})}
    _verbs = {w: t for w, t in _verbs.items() if not _unteachable(w)}
    return {
        "verbs": _verbs,
        "species": {**vc, **va.get("species", {}), **base.get("species", {})},
    }

def _seed_all_word_files():
    """Create any word file that isn't there yet, and offer every one of them
    the words the game has started shipping since it was written.

    Called once as content loads (see _ensure_content), rather than leaving
    each file to be seeded whenever some command first reads it -- a file only
    read on the rare turn would otherwise take its baseline snapshot far too
    late, and quietly miss everything shipped in between."""
    # placeholders.txt is seeded here with the rest rather than lazily, for the
    # reason in the docstring: it is read only when a pool line actually has
    # brackets in it, which may be many turns in.
    _seed_file(_vocab_placeholders_path(), tff_vocab._placeholder_seed())
    _seed_file(_vocab_actions_path(), _ACTIONS_TEMPLATE)
    _seed_file(_vocab_everyone_path(), _EVERYONE_TEMPLATE)
    _seed_file(_vocab_newcomers_path(), _NEWCOMERS_TEMPLATE)
    _seed_file(_vocab_everywhere_path(), _EVERYWHERE_TEMPLATE)
    _seed_file(_vocab_living_path(), _LIVING_TEMPLATE)
    _seed_file(_vocab_directions_path(), _DIRECTIONS_TEMPLATE)
    _seed_file(_vocab_describing_path(), _describing_template())
    _seed_file(_vocab_family_path(), _family_template())
    # how_much.txt lives at the ENGINE's park_words path, because the
    # ladders are read from tff_engine (bonds, needs) as well as from here
    # (meters, moods). Seeded eagerly with the rest for the reason
    # text_top_up_smoke caught last time: a file that takes its baseline
    # snapshot on the rare turn something reads it records a later shipment
    # as 'always been there' and swallows it in silence.
    _seed_file(tff_engine._ladders_path(), tff_engine.ladder_template())
    _seed_file(_vocab_dir() / "turning_on.txt", tff_vocab._on_words_seed())
    _seed_file(_vocab_dir() / "mute_targets.txt", tff_vocab._mute_targets_seed())
    # Seeded here with the rest, not lazily: 'help' may not be typed for many
    # turns, and a file that appears only once someone asks for help takes its
    # baseline snapshot far too late -- the settings.txt lesson.
    _seed_file(_vocab_what_each_does_path(),
               tff_vocab._verb_notes_seed(tff_grammar.default_verb_notes()))
    _seed_file(_vocab_grouping_path(), _GROUPING_TEMPLATE)
    _seed_file(_vocab_living_frame_path(), _LIVING_FRAME_TEMPLATE)
    _seed_file(_vocab_room_wordiness_path(), _ROOM_WORDINESS_TEMPLATE)
    _seed_file(_vocab_politeness_path(), _POLITENESS_TEMPLATE)
    _seed_file(_vocab_session_path(), _session_template())
    _seed_file(_vocab_questions_path(), _questions_template())
    _seed_file(_vocab_groups_path(), _groups_template())
    _seed_file(_vocab_rooms_path(), _ROOMS_TEMPLATE)
    _seed_file(_vocab_areas_path(), _AREAS_TEMPLATE)
    _seed_file(_vocab_area_phrasings_path(),
                _AREA_PHRASINGS_TEMPLATE)
    _seed_file(_vocab_paying_path(), _PAYING_TEMPLATE)
    _seed_file(_vocab_amounts_path(), _AMOUNTS_TEMPLATE)
    _seed_file(_vocab_places_path(), _PLACES_TEMPLATE)
    _seed_file(_vocab_room_types_path(), _room_types_template())
    _seed_file(_vocab_meters_path(), _meters_template())
    _seed_file(_vocab_create_path(), _CREATE_TEMPLATE)
    _seed_file(_vocab_spellings_path(), _spellings_template())
    _seed_file(_vocab_views_path(), _views_template())
    _seed_file(_vocab_phrasings_path(), _phrasings_template())
    _seed_file(_vocab_paging_path(), _PAGING_TEMPLATE)
    _seed_creatures(_vocab_creatures_dir())
    # The starter pools a brand-new critter / room type begins from --
    # seeded here with everything else so they're visible before you need
    # them, not on the rare turn something reads one.
    try:
        import tff_species_author
        tff_species_author.seed_new_critter_pools()
        import tff_room_author
        tff_room_author.default_meter_labels()
    except Exception:
        pass
    # tff_vocab owns the WORDS (kinds, numbers, emotes, looking, going) and
    # seeds its own files. Give those the same top-up rather than leaving a
    # second class of word file that never hears about anything. Reading each
    # one is what seeds it, so this touches them all deliberately.
    tff_vocab.TOP_UP = tff_engine.top_up_text_file
    _vd = _vocab_dir()
    for _reader in (tff_vocab.kind_words, tff_vocab.emote_words,
                    tff_vocab.little_words, tff_vocab.joining_words,
                    tff_vocab.off_words,
                    tff_vocab.looking_words, tff_vocab.going_phrases,
                    tff_vocab.number_words, tff_vocab.answer_words,
                    tff_vocab.plural_words, tff_vocab.closeness_words,
                    # needs_words.txt: what the park calls how a need is
                    # doing. Seeded here with the rest rather than lazily --
                    # it is only READ on a single animal's page, which may be
                    # many turns in, and a file that snapshots that late
                    # records a later shipment as "always been there".
                    tff_vocab.need_words,
                    tff_vocab.pace_words, tff_vocab.leaving_words,
                    tff_vocab.picking_words, tff_vocab.time_words,
                    # settings.txt used to appear only once you first said
                    # 'change something' -- so the file naming the park's own
                    # dials didn't exist for anyone who hadn't already found
                    # the verb, and took its top-up snapshot that late too.
                    tff_vocab.setting_words,
                    lambda d: tff_vocab.field_words(d, "critter"),
                    lambda d: tff_vocab.field_words(d, "room"),
                    # family_fields.txt, for the same reason settings.txt is
                    # here. It is only read when something parses family.txt,
                    # which may be many turns in -- and a file that takes its
                    # top-up snapshot that late records a LATER shipment as
                    # "always been there" and swallows it in silence. Caught by
                    # dev/text_top_up_smoke.py the first time this shipped
                    # lazily, which is exactly what that smoke is for.
                    lambda d: tff_vocab.field_words(d, "family")):
        try:
            _reader(_vd)
        except Exception:
            pass

def _known_species_names():
    return sorted(_species_word(s) for s in SPECIES_DATA)

def _prefer_occupied(rooms):
    """Narrow a set of candidate rooms to the ones with someone living in them.

    An empty room is not an equally good answer to "take me to the aviary".
    A park accumulates rooms -- built ahead, or emptied as animals grow up and
    move on -- and they were competing on equal terms with the rooms actually
    meant. In a real park, 19 of 27 rooms were empty, so 'edit indoor' offered
    eleven rooms of which one had animals in it. The parser was behaving
    exactly as designed and the answer was still useless. "Which room did you
    mean?" was the single biggest cause of getting stuck in the play log --
    29 of 97 -- and this is why.

    Returns the occupied ones when there are any, otherwise everything:
    all-empty is a real answer too, and this must never make a room
    unreachable. A room's own NAME still wins outright, upstream of here --
    this only ranks candidates that had already tied.
    """
    occupied = [r for r in rooms if r.get("creatures")]
    return occupied if occupied else list(rooms)

def _prefer_occupied_pairs(pairs):
    """_prefer_occupied for the (room, name) pairs the name-matching branches
    carry."""
    occupied = [p for p in pairs if p[0].get("creatures")]
    return occupied if occupied else list(pairs)

def _resolve_room(state, name):
    """Find a room by name or id. Forgiving on purpose: small local models
    tend to prepend the room TYPE ('indoor room Indoor 1') or bury the room
    name inside a longer phrase ('care for Juna and Otiscuit in Indoor 1').
    Match exact first, then a type-qualifier strip, then a longest substring
    match -- but never guess when two rooms are equally plausible."""
    if not name:
        return None
    rooms = state.get("rooms", [])
    key = name.strip().lower()
    # 0. a hand-taught room nickname (park_words/rooms.txt: 'the cottage =
    #    Indoor 1'). Resolve the mapped target ONE level -- a real name or a
    #    number -- so nicknames can't chain into a loop.
    alias_target = _load_room_aliases().get(
        _strip_lead(key, ("the", "a", "an")).strip())
    if alias_target:
        tkey = alias_target.strip().lower()
        for room in rooms:
            if room.get("name", "").lower() == tkey:
                return room
        if tkey.isdigit():
            for room in rooms:
                m = re.search(r"(\d+)\s*$", room.get("name", ""))
                if m and m.group(1) == tkey:
                    return room
    # 1. the NAME (or id), via the scoped parser's one resolver -- article-
    #    agnostic, so a room really called 'the front yard' also answers to
    #    'front yard'. tff_parse.resolve_reference owns the precedence rule (a
    #    real name always beats a type word buried inside it), so the dispatcher
    #    and the parser can't drift on what a phrase means. Two rooms sharing a
    #    name-key come back as 'ambiguous' -> ask which, never guess.
    _scope = {"rooms": rooms, "creatures": [], "places": {},
              "kind_words": _kind_words(True)}
    _kind, _val = tff_parse.resolve_reference({"head": name}, _scope)
    if _kind == "room":
        return _val
    if _kind == "ambiguous":
        raise _Ambiguous("room", _val)
    # 1b. a bare number means the room with that number: '4' -> Glade 4,
    #     'care for 2' -> Indoor 2. Rooms are numbered, so typing the number
    #     is the obvious shortcut.
    if key.isdigit():
        for room in rooms:
            m = re.search(r"(\d+)\s*$", room.get("name", ""))
            if m and m.group(1) == key:
                return room
    # 1c. 'room 6' / 'the room 6' / 'room number 6' -> the room numbered 6.
    #     Bare '6' already works; this adds the natural 'room' word people
    #     reach for (and 'breed room 6' failed before this).
    m = re.match(r"^(?:the\s+)?room\s*(?:number\s*|no\.?\s*|#\s*)?(\d+)$", key)
    if m:
        num = m.group(1)
        for room in rooms:
            mm = re.search(r"(\d+)\s*$", room.get("name", ""))
            if mm and mm.group(1) == num:
                return room
    # 2. strip a leading room-type qualifier and retry exact.
    stripped = _strip_room_qualifier(key)
    if stripped and stripped != key:
        for room in rooms:
            if room.get("name", "").lower() == stripped:
                return room
    # 2b. Kind matching: the WHOLE typed phrase IS a room type ('aquatic' when
    #     only one aquatic room exists, 'aviary' when only one aviary exists). If
    #     a single room of that type exists, resolve to it; if several, ask
    #     which. Symmetric with how the game announces a room's type back to the
    #     player -- the word the game emits should be a word they can type back.
    #     whole_only: a bare 'yard'/'outdoor' means the kind, but 'the front
    #     yard' (already matched as a real name at step 1) never lands here.
    type_id = tff_vocab.resolve_kind(key, _kind_words(True), whole_only=True)
    if type_id:
        of_type = _prefer_occupied([r for r in rooms if r.get("type") == type_id])
        if len(of_type) == 1:
            return of_type[0]
        if len(of_type) >= 2:
            raise _Ambiguous("room", [r.get("name", "") for r in of_type])
    # 3. a room name appearing somewhere inside what they typed
    #    ('care for Juna and Otiscuit in Indoor 1' -> Indoor 1). If two
    #    independent room names appear, ask which one.
    contained = [(r, r.get("name", "")) for r in rooms
                 if r.get("name", "").lower() and r.get("name", "").lower() in key]
    if contained:
        survivors = _prefer_occupied_pairs(_disambiguate(contained))
        if len(survivors) == 1:
            return survivors[0][0]
        raise _Ambiguous("room", [n for _, n in survivors])
    # 4. the typed word is a PARTIAL of one or more room names
    #    ('indoor' -> Indoor 1 / Indoor 2). One match resolves; two or more
    #    ask which one (the common 'care for indoor' case).
    partial = _prefer_occupied_pairs(
        _partial_matches([(r, r.get("name", "")) for r in rooms], key))
    if len(partial) == 1:
        return partial[0][0]
    if len(partial) >= 2:
        raise _Ambiguous("room", [n for _, n in partial])
    return None

def _vocab_room_types_path():
    return _vocab_dir() / "room_types.txt"

def _vocab_views_path():
    return _vocab_dir() / "views.txt"

def _views_template():
    """Seed for views.txt: instructions, then the shipped mappings grouped by
    target view. Editable like every other park_words file -- add 'the fallen =
    memorial', 'up-the-duff = expecting', 'critter kinds = species', etc."""
    by_target = {}
    for word, target in _DEFAULT_VIEW_WORDS.items():
        by_target.setdefault(target, []).append(word)
    L = [
        "# Named views -- YOUR words for the things the game names.",
        "#",
        "# Each line is:   your word = a view the game already names",
        "#   Right side is one of:  expecting  memorial  species  rooms",
        "#                          room_types  meters  village  den",
        "#",
        "# Lines starting with # are ignored. One pair per line. Works next turn.",
        "# The game refers to these views in its own text ('X pairs are expecting',",
        "# 'In memory ...'); this is how you teach it the words YOU use for them.",
        "# Editing here only changes words; the views themselves always work.",
        "#",
        "# --- Expecting words (the pairs going to have babies soon) ---",
    ]
    L += [f"{w} = expecting" for w in by_target.get("expecting", [])]
    L += ["#",
          "# --- Memorial words (ones who've grown up and gone to the wild) ---"]
    L += [f"{w} = memorial" for w in by_target.get("memorial", [])]
    L += ["#",
          "# --- Species catalog words (what KINDS of animal exist) ---"]
    L += [f"{w} = species" for w in by_target.get("species", [])]
    L += ["#", "# --- Rooms overview words ---"]
    L += [f"{w} = rooms" for w in by_target.get("rooms", [])]
    L += ["#", "# --- Room types catalog words ---"]
    L += [f"{w} = room_types" for w in by_target.get("room_types", [])]
    L += ["#", "# --- Meters overview words ---"]
    L += [f"{w} = meters" for w in by_target.get("meters", [])]
    L += ["#",
          "# --- Village / sanctuary words (the permanent-home place) ---"]
    L += [f"{w} = village" for w in by_target.get("village", [])]
    L += ["#",
          "# --- Den / nursery words (the overflow nursery place) ---"]
    L += [f"{w} = den" for w in by_target.get("den", [])]
    L += ["#",
          "# --- Your own view words go below ---",
          "#   e.g.   the fallen = memorial",
          "#          the meadow = village",
          ""]
    return "\n".join(L)

def _vocab_phrasings_path():
    return _vocab_dir() / "phrasings.txt"

def _phrasings_template():
    """Seed for phrasings.txt: instructions, then the shipped rewrites grouped
    by target verb. Same shape as actions.txt -- editable text, one pair per
    line, phrase on the left, real verb on the right. The loader compiles a
    start-of-line word-boundaried regex around each phrase so it only matches
    at the head of a command."""
    by_verb = {}
    for phrase, verb in shipped_phrasings():
        by_verb.setdefault(verb, []).append(phrase)
    L = [
        "# Natural-phrasing rewrites -- YOUR ways of asking, translated to a",
        "# real verb before parsing. So 'where is Pebble' becomes 'look Pebble',",
        "# 'how many cats' becomes 'list cats', 'top up water' becomes 'care for",
        "# water'. Hand-edit freely.",
        "#",
        "# Each line is:   your phrase = a real verb",
        "#   Right side is one of: look  list  care for  adopt  pet",
        "#                         (or any built-in verb)",
        "#",
        "# Lines starting with # are ignored. One pair per line. Works next turn.",
        "# The phrase is matched as a WHOLE-WORD prefix at the start of the",
        "# command, so 'go to' rewrites 'go to Indoor 1' but never touches a",
        "# creature named Goto.",
        "#",
        "# Two markers let one line cover a whole family of questions:",
        "#",
        "#   the word        must be there",
        "#   [the word]      may be there",
        "#   this|or|that    must be there, any one of them",
        "#   [this|or|that]  may be there, any one of them",
        "#",
        "# So this one line:",
        "#",
        "#   what [animals|species] [are] [there] in = look",
        "#",
        "# covers 'what animals are there in the nook', 'what species are in",
        "# the nook', 'what in the nook' and everything between. A phrase with",
        "# no markers behaves exactly as it always did.",
        "#",
    ]
    for verb in sorted(by_verb):
        L.append(f"# --- Ways of saying '{verb}' ---")
        L += [f"{p} = {verb}" for p in by_verb[verb]]
        L.append("#")
    L += ["# --- Your own phrasings go below ---",
          "#   e.g.   find = look",
          "#          take me to = look",
          ""]
    return "\n".join(L)

def _kind_words(include_builtin=True):
    """The room-type ('kind') word map for THIS park, each word mapped to a room
    type that actually exists. `include_builtin=True` merges the shipped words
    (tff_vocab.KIND_WORDS) with the player's editable park_words/room_types.txt
    (which may add, override, or turn a word OFF) -- the everyday case for build /
    convert / finding a room by its kind. `include_builtin=False` returns ONLY
    the player's own taught words, so group scoping can honour 'the burrows'
    (taught) without a shipped word like 'wild' hijacking a creature's name.
    Seeded + read fresh via tff_vocab so a hand-edit takes on the next turn."""
    name_to_id = {}
    for rid, spec in ROOM_TYPES.items():
        name_to_id[rid.lower()] = rid
        nm = (spec.get("name", "") or "").lower()
        if nm:
            name_to_id[nm] = rid
    if include_builtin:
        raw = tff_vocab.kind_words(_vocab_dir())
    else:
        # Player-taught ONLY: the file's own additions, minus the shipped words
        # (which are written into the file as editable lines but must NOT let a
        # synonym like 'wild'/'cozy' reinterpret a creature name or a room named
        # 'Cozy Room' as a room-TYPE filter during group scoping).
        overrides, _removed = tff_vocab.parse_map_file(_vocab_room_types_path())
        raw = {w: t for w, t in overrides.items() if w not in tff_vocab.KIND_WORDS}
    return {word: name_to_id[t] for word, t in raw.items() if t in name_to_id}

def _room_types_template():
    """Seed body for park_words/room_types.txt -- the built-in kind words as real
    EDITABLE lines (see tff_vocab.room_types_seed). A thin wrapper so the
    seed-all pass and the loader share one source."""
    return tff_vocab.room_types_seed()

_PLACES_TEMPLATE = (
    "# Place names -- YOUR words for the village, the den, and the park.\n"
    "# Hand-edit freely, no code. Each line is:   yourword = a place\n"
    "# where a place is one of:  village, den, park\n"
    "#   the safe place = village\n"
    "#   home           = village\n"
    "#   nursery        = den\n"
    "#   outside        = park\n"
    "#\n"
    "# Lines starting with # are ignored. One pair per line. Works next turn.\n"
    "# Then 'go to the safe place', 'pet home', 'care for outside' all work.\n"
    "# You can also rename a place in-game: 'rename the village to <name>'.\n"
    "village = village\n"
    "sanctuary = village\n"
    "den = den\n"
    "nursery = den\n"
    "park = park\n"
    "grounds = park\n"
    "outside = park\n"
)

def _vocab_places_path():
    return _vocab_dir() / "places.txt"

def _village_name(state):
    """The village's display name -- the player's if they renamed it, else 'the
    village'. ('Village' is the vestigial old default that was never actually
    shown, so it maps back to 'the village' too.)"""
    n = (state.get("village_name") or "").strip()
    return n if n and n != "Village" else "the village"

def _den_name(state):
    """The den's display name -- the player's if they renamed it, else 'the den'."""
    return (state.get("den_name") or "").strip() or "the den"

def _vocab_meters_path():
    return _vocab_dir() / "meters.txt"

def _meters_template():
    """Seed for meters.txt: instructions, then a live reference of every meter
    word the game already prints (across all room types, so it can't drift),
    then room for the player's own words ('grub = food')."""
    seen, refs = set(), []
    for tid in sorted(ROOM_TYPES):
        for m in ROOM_TYPES[tid].get("meters", []):
            key, label = m.get("key", ""), m.get("label", "")
            if key and key not in seen:
                seen.add(key)
                refs.append(f"#   {label:<14} <- {key}")
    L = [
        "# Meter words -- YOUR names for a room's care meters. Hand-edit freely.",
        "#",
        "# Each line is:   your word = a meter the game knows (its key or label)",
        "#   grub  = food",
        "#   pond  = water quality",
        "#",
        "# Lines starting with # are ignored. One pair per line. Works next turn.",
        "# Then 'refill the grub in Cozy Room' works. (A meter only exists in a",
        "#  room whose type has it -- teaching a word never invents a meter.)",
        "#",
        "# --- Meters the game already knows (label <- key; here for reference) ---",
    ] + refs + [
        "#",
        "# --- and what the park CALLS how full one is ---",
        "# The lines above are words YOU may type. These four are the words",
        "# the park says back, in 'Food full, Water getting low'. Change the",
        "# right-hand side to anything. Where each level begins is a rule; the",
        "# word for it is yours.",
    ] + ["%s = %s" % (k, v) for k, v in _METER_LEVEL_KEYS.items()] + [
        "#", "# --- Your own meter words go below ---",
        "#   e.g.   chow = food", ""]
    return "\n".join(L)

def _cap_and_tally(names, noun):
    """Name up to _ROLL_CALL_MAX entries, then summarise the rest as a count so
    a bulk reply never grows without bound. `noun` labels the overflow
    ('room' -> '3 more rooms')."""
    if len(names) <= _ROLL_CALL_MAX:
        return _join_readable(names)
    # Plain commas for the named few: _join_readable would put an 'and' before
    # the last one, and the tally adds its own -- 'Bonny, and Milo, and 56 more'
    # reads like a stumble out loud.
    shown = ", ".join(names[:_ROLL_CALL_MAX])
    extra = len(names) - _ROLL_CALL_MAX
    # No noun means just a count. Several callers have nothing better to call
    # a creature than "one", and "and 5 more ones" is how that came out --
    # spotted in a real park's while-you-were-away report, where a whole line
    # of cats retiring ended on a stumble. In a list of names "and 5 more" is
    # what a person says.
    if not noun or noun == "one":
        return f"{shown}, and {extra} more"
    plural = noun if extra == 1 else noun + "s"
    return f"{shown}, and {extra} more {plural}"

def _name_key(name):
    """The form a name is MATCHED by, not the form it's stored as.

    Room lookups are deliberately article-agnostic -- 'care for cat house'
    finds 'the cat house'. A collision check comparing raw text is therefore
    LOOSER than the resolver it exists to protect: 'the glimmer pond' was
    refused, but 'glimmer pond' sailed through and then answered to exactly
    the same words as the room. Compare what the parser will really match on,
    or the guard is stricter than the bug it's guarding against.
    """
    return _strip_lead((name or "").strip().lower(), ("the", "a", "an")).strip()

def _vocab_amounts_path():
    return _vocab_dir() / "amounts.txt"

_AMOUNTS_TEMPLATE = (
    "# How you say HOW MANY, when you make a room bigger.\n"
    "#\n"
    "#   expand the nook BY 7    -- add seven more slots\n"
    "#   expand the nook TO 40   -- make it forty slots in total\n"
    "#\n"
    "# Each line is:  yourword = add     (that many MORE)\n"
    "#           or:  yourword = total   (that many ALTOGETHER)\n"
    "#\n"
    "# These were baked into the parser as ('by', 'to'), so saying it another\n"
    "# way -- or in another language -- needed a Python edit. The vocabulary\n"
    "# guard could not see them either: it reads lists written at the TOP of a\n"
    "# file or in a class, and those two sat inside a function.\n"
    "#\n"
    "# One thing the game decides, not this file: a word here that is ALSO a\n"
    "# paying word (park_words/paying.txt) counts as an amount only when a\n"
    "# NUMBER follows it. That is what lets 'by 7' mean seven more, and\n"
    "# 'by treasure' mean pay with a treasure.\n"
    "#\n"
    "# Lines starting with # are ignored. Works next turn; no restart.\n"
    "#\n"
    "by = add\n"
    "to = total\n"
    "#\n"
    "# --- Your own words go below ---\n"
    "#   e.g.   plus = add\n"
    "#          up to = total\n"
)


def _vocab_paying_path():
    return _vocab_dir() / "paying.txt"

_PAYING_TEMPLATE = (
    "# Ways of saying what you're paying WITH, when you add a slot to a room\n"
    "# by spending something you dug up.\n"
    "#\n"
    "#   expand the nook WITH a treasure\n"
    "#   expand the nook USING the old key\n"
    "#\n"
    "# One word or short phrase per line. Add your own -- 'via', 'by spending',\n"
    "# whatever you actually say. Lines starting with # are ignored.\n"
    "# Works next turn; no restart.\n"
    "#\n"
    "# These were hard-coded in the parser once, which meant the only way to\n"
    "# add a word was to edit Python. A word you might say differently belongs\n"
    "# in a file you can open.\n"
    "#\n"
    "with\n"
    "using\n"
    "for\n"
    # 'by' is a paying word, and it is safe here because the parser
    # only reads one as payment when what follows is NOT a number:
    # 'expand the nook by 7' is an amount, 'by treasure' is payment.
    "by\n"
    "by spending\n"
    "paying with\n"
    "in exchange for\n"
)

def _letter_arg(rest):
    """Pull a single starting-letter out of a browse phrase: 'c', 'starting
    with g', 'letter m' -> that letter; anything else -> None. Lets 'animals c'
    jump straight to the C's."""
    r = (rest or "").strip().lower()
    for lead in ("that start with", "starting with", "start with",
                 "beginning with", "begin with", "starting", "letter", "with",
                 "under", "by"):
        if r.startswith(lead):
            r = r[len(lead):].strip()
            break
    return r[:1] if r[:1].isalpha() else None

def _vocab_area_phrasings_path():
    return _vocab_dir() / "area_phrasings.txt"

_AREA_PHRASINGS_TEMPLATE = (
    "# Ways of saying which area a room is in. Hand-edit freely.\n"
    "#\n"
    "# Two kinds of word here, and the right-hand side says which:\n"
    "#\n"
    "#   <phrase> = joiner   the bit between the room and the area, as in\n"
    "#                       'the owl roost IS IN the aviaries'\n"
    "#   <phrase> = here     your way of saying the room you're standing in,\n"
    "#                       as in 'THIS ROOM is in the aviaries'\n"
    "#\n"
    "# Lines starting with # are ignored. One pair per line. Works next turn.\n"
    "#\n"
    "is in = joiner\n"
    "belongs in = joiner\n"
    "belongs to = joiner\n"
    "goes in = joiner\n"
    "is part of = joiner\n"
    "#\n"
    "this room = here\n"
    "this one = here\n"
    "here = here\n"
    "this place = here\n"
    "#\n"
    "#   <phrase> = filler   words to ignore in front of an area name, so\n"
    "#                       'is in A NEW AREA CALLED the woodland' still\n"
    "#                       names the area 'the woodland'\n"
    "#\n"
    "a brand new area called = filler\n"
    "a brand new area = filler\n"
    "a new area called = filler\n"
    "a new area named = filler\n"
    "a new area = filler\n"
    "an area called = filler\n"
    "an area named = filler\n"
    "a new one called = filler\n"
    "the area called = filler\n"
    "the area = filler\n"
    "an area = filler\n"
    "area = filler\n"
    "#\n"
    "#   <phrase> = making   an attempt to create an area on its own. Areas\n"
    "#                       aren't things you declare -- one exists as soon\n"
    "#                       as a room is in it -- so these get pointed at\n"
    "#                       the phrasing that works rather than refused.\n"
    "#\n"
    "make a new area = making\n"
    "make an area = making\n"
    "make area = making\n"
    "create a new area = making\n"
    "create an area = making\n"
    "create area = making\n"
    "add a new area = making\n"
    "add an area = making\n"
    "add area = making\n"
    "new area = making\n"
)

def _strip_lead(text, leads):
    """Drop leading filler words (case-insensitive), e.g. 'at the village'
    -> 'village'."""
    words = text.split()
    while words and words[0].lower().strip(".,") in leads:
        words.pop(0)
    return " ".join(words)

def _first_int(text, default=1):
    for tok in text.replace(",", " ").split():
        if tok.isdigit():
            return int(tok)
    return default

_DEFAULT_SPECIES_SKIP_WORDS = frozenset((
    "skip", "you pick", "you choose", "your pick", "your choice", "whatever",
    "dunno", "idk", "any", "anything", "surprise me", "no preference",
    "don't know", "dont know", "up to you", "pick one", "default",
))

_DEFAULT_SPECIES_ABORT_WORDS = frozenset((
    "cancel", "stop", "nevermind", "never mind", "quit", "forget it",
    "abort", "exit", "back out",
))

# ---- What can be CREATED, and the teachable words that ask for it ---------- #
#
# You can invent a new kind of ANIMAL (a species) or a new kind of ROOM (a room
# type). The trigger NOUNS are a hand-editable mapper -- like groups.txt /
# rooms.txt -- so 'make a critter', 'create a species', 'invent an animal',
# 'make a new room', 'design a habitat' all land, and a player can add their own
# noun in park_words/create.txt ('pond = room'). RULES (a make-verb or a
# 'new / kind of' marker + a creation noun) stay in code; the WORDS are theirs.
_DEFAULT_CREATION_WORDS = {
    # word -> what it makes ("animal" | "room")
    "critter": "animal", "creature": "animal", "species": "animal",
    "animal": "animal", "beast": "animal", "monster": "animal",
    "room": "room", "room type": "room", "room kind": "room",
    "kind of room": "room", "type of room": "room", "habitat": "room",
    "enclosure": "room", "dwelling": "room", "biome": "room",
}

def _vocab_paging_path():
    return _vocab_dir() / "paging.txt"

_DEFAULT_PAGING_WORDS = {
    "next": "next", "more": "next", "next page": "next", "go on": "next",
    "keep going": "next", "continue": "next", "and then": "next",
    "previous": "previous", "prev": "previous", "back a page": "previous",
    "page back": "previous", "the page before": "previous",
    "all": "all", "everyone": "all", "show me all": "all",
    "the whole list": "all",
}


def _load_paging_words():
    """Read park_words/paging.txt (seed on first access): 'word = next|
    previous|all' per line. Same shape as create.txt. Read fresh each turn so
    an edit lands on the next command with no restart."""
    path = _vocab_paging_path()
    _seed_file(path, _PAGING_TEMPLATE)
    out = dict(_DEFAULT_PAGING_WORDS)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, tgt = line.split("=", 1)
        word, tgt = word.strip().lower(), tgt.strip().lower()
        if word and tgt in ("next", "previous", "all"):
            out[word] = tgt
        elif word and tgt in tff_vocab.off_words(_vocab_dir()):
            # Every other word file honours 'word = off'. This one silently
            # dropped the line on the floor, because "off" isn't one of
            # next/previous/all -- so the one file whose words are printed
            # back at you in a footer was also the one you couldn't take a
            # word out of. Turning the last word for a direction off would
            # leave the footer pointing at nothing, so the footer asks what
            # the words actually ARE now (see _paging_footer_words).
            out.pop(word, None)
    return out


def _paging_footer_words():
    """{next|previous|all: the word to offer in the footer} -- the FIRST word
    in paging.txt pointing at each, so the footer says what actually works.

    It used to be three fixed strings ("'next' for more"), which is fine right
    up until somebody adds their own word or turns a shipped one off, at which
    point the game is instructing them to type something it no longer
    understands. Falls back to the shipped word if a direction has none left."""
    got, words = {}, _load_paging_words()
    for word, target in words.items():
        got.setdefault(target, word)
    for target, shipped in (("next", "next"), ("previous", "back a page"),
                            ("all", "all")):
        got.setdefault(target, shipped)
    return got


_PAGING_TEMPLATE = (
    "# Paging words -- how you ask for MORE of a long list. Hand-edit freely.\n"
    "#\n"
    "# Each line is:   yourword = next        (the next pageful)\n"
    "#            or:  yourword = previous    (the page before)\n"
    "#            or:  yourword = all         (dump the whole list at once)\n"
    "# Lines starting with # are ignored. One pair per line. Works next turn.\n"
    "#\n"
    "# --- The words that already work (here for reference; add more below) ---\n"
    "next = next\n"
    "more = next\n"
    "next page = next\n"
    "go on = next\n"
    "keep going = next\n"
    "continue = next\n"
    "and then = next\n"
    "previous = previous\n"
    "prev = previous\n"
    "back a page = previous\n"
    "page back = previous\n"
    "the page before = previous\n"
    "all = all\n"
    "everyone = all\n"
    "show me all = all\n"
    "the whole list = all\n"
    "#\n"
    "# --- Your own words go below ---\n"
    "#   e.g.   onwards = next\n"
    "#          rewind = previous\n"
)

# How many list rows go in one page. Sized for a screen reader taking it a
# line at a time and for Telegram's 4096-char message limit -- a page has to
# arrive whole, not split mid-creature by the chunker.
_PAGE_SIZE = 12

def _render_page(session, page):
    """One pageful plus a footer saying where you are and how to move."""
    rows = session.get("rows") or []
    title = session.get("title") or "The list"
    total = len(rows)
    pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    start = page * _PAGE_SIZE
    chunk = rows[start:start + _PAGE_SIZE]
    # A long title is a whole sentence (the village's "a safe home for those
    # who live here..."), and you'd hear it again on every page turn. Say it
    # in full on the first page, then lead with just the position.
    pos = "%d-%d of %d" % (start + 1, start + len(chunk), total)
    if len(title) > 60 and page > 0:
        head = "%s, %s:" % (title.split(" - ")[0].split(" (")[0], pos)
    else:
        head = "%s (%d), showing %d-%d:" % (title, total, start + 1,
                                            start + len(chunk))
    lines = [head] + list(chunk)
    # The summary/nudge footer shows once, on the first page only.
    footer = session.get("footer")
    if footer and page == 0:
        lines += ["", footer]
    if pages > 1:
        moves = []
        # The words the footer offers are the ones paging.txt actually
        # answers to. Three fixed strings here told you to say 'next' whatever
        # you had renamed it to -- the only place in the park that printed a
        # command at you without checking it still worked.
        say = _paging_footer_words()
        if page + 1 < pages:
            moves.append("'%s' for more" % say["next"])
        if page > 0:
            moves.append("'%s'" % say["previous"])
        moves.append("'%s' for the whole list" % say["all"])
        lines.append(_say("page_footer", "Page {page} of {pages} -- say "
                          "{moves}.", page=page + 1, pages=pages,
                          moves=_join_readable(moves)))
    return "\n".join(lines)

def _vocab_create_path():
    return _vocab_dir() / "create.txt"

# The words that mark "a KIND of thing" in 'make a new kind of cat'. Stored
# BARE: they are matched with a space either side, and a trailing space in a
# text file is invisible to the person editing it and the first thing a
# hand-edit loses.
_DEFAULT_KIND_MARKERS = ("new", "kind of", "type of", "sort of")

_CREATE_TEMPLATE = (
    "# Creation words -- what 'make a ___' MAKES. Hand-edit freely, no JSON.\n"
    "#\n"
    "# Each line is:   yourword = animal      (starts the make-a-critter Qs)\n"
    "#            or:  yourword = room        (starts the make-a-room Qs)\n"
    "#            or:  yourword = start       (a word that BEGINS a make)\n"
    "# Lines starting with # are ignored. One pair per line. Works next turn.\n"
    "#\n"
    "# --- The words that already work (here for reference; add more below) ---\n"
    + "".join(f"{w} = {t}\n" for w, t in _DEFAULT_CREATION_WORDS.items())
    + "#\n"
    "# --- Words that BEGIN a make ('make a pond', \"let's invent an owl\") ---\n"
    "# Turn one off with:  design = off\n"
    + "".join(f"{w} = start\n" for w in tff_vocab.CREATION_LEAD_WORDS)
    + "#\n"
    "# --- Words that mark 'a KIND of thing' ---\n"
    "# 'make a NEW cat' and 'make a KIND OF cat' invent a species; without one\n"
    "# of these, 'make a cat' is read as wanting a cat, not a new kind of one.\n"
    + "".join(f"{w} = marker\n" for w in _DEFAULT_KIND_MARKERS)
    + "#\n"
    "# --- Your own words go below ---\n"
    "#   e.g.   pond = room\n"
    "#          beastie = animal\n"
    "#          dream up = start\n"
    "#          variety of = marker\n"
)

# Ways out of a walkthrough. Deliberately generous: someone who has lost track
# reaches for whatever words come first, and every one of these used to be
# stored as an answer.
_DEFAULT_SPECIES_BACK_WORDS = frozenset((
    "back", "go back", "undo", "previous", "last question", "wait",
    "no wait", "oops", "that was wrong", "redo that",
))

_DEFAULT_SPECIES_REVIEW_WORDS = frozenset((
    "review", "what have we got", "what have we got so far", "so far",
    "what do we have", "show me", "show me what we have", "recap",
    "what did i say", "where are we",
))

# 'skip' is deliberately absent: it already means "you pick for me" and is
# checked first, so listing it here too would put one word in two kinds and
# make the file read as if it were ambiguous.
_DEFAULT_SPECIES_NONE_WORDS = frozenset((
    "none", "no", "nope", "nothing", "no thanks", "none of them",
    "not really", "no disabilities",
))

_DEFAULT_EDIT_DONE_WORDS = {"done", "finished", "finish", "stop", "nothing", "no more",
                    "that's all", "thats all", "nevermind", "never mind", "quit",
                    "cancel", "exit", "no"}

# The little keystroke slips that never spell a real word, mended before we
# parse ('care fro cozy room' -> '... for ...'). These are only the SHIPPED
# defaults -- the real, growable list lives in park_words/spellings.txt, which
# the player owns and can add to (any keyboard slips differently). Whole-word
# only, so a genuine word is never touched.
#
# NOTE: this is NOT how animal / room / meter / name typos are handled -- those
# are matched by closeness to the real word (keyboard-independent, see
# _near_creatures / _near_meters / the did-you-mean helpers). This tiny table is
# only for the in-between connector words that aren't park vocabulary.
_DEFAULT_SPELLING_FIXES = {
    "fro": "for", "foor": "for",
    "teh": "the", "hte": "the",
    "adn": "and", "nad": "and",
    "yuo": "you", "wiht": "with", "taht": "that",
}

def _vocab_spellings_path():
    return _vocab_dir() / "spellings.txt"

def _spellings_template():
    """Seed for spellings.txt: instructions + the shipped slips as a reference,
    then room for the player's own. Same shape as the other park_words files."""
    L = [
        "# Spelling fixes -- YOUR little typo mends. Hand-edit freely, no code.",
        "#",
        "# Each line is:   whatyoutype = whatyoumeant",
        "#   fro = for",
        "#   teh = the",
        "# The left word is swapped for the right one WHENEVER it appears, just",
        "# before the game reads your line -- so only put real slips here (things",
        "# you'd never mean on purpose), never a real animal or room name.",
        "# Lines starting with # are ignored. One pair per line. Works next turn.",
        "#",
        "# You do NOT need this for animal / room / meter names -- the game",
        "# already guesses those when they're close, on any keyboard. This is",
        "# just for the little in-between words like 'for' and 'the'.",
        "#",
        "# --- Slips that already mend (here for reference; add your own below) ---",
    ]
    L += [f"{w} = {r}" for w, r in sorted(_DEFAULT_SPELLING_FIXES.items())]
    L += ["#", "# --- Your own spelling fixes go below ---",
          "#   e.g.   fer = for", ""]
    return "\n".join(L)

# Navigation / orient commands that must ALWAYS work, even mid-walkthrough.
# A make-a-room / make-a-critter / edit walkthrough captures every line RAW as
# an answer to its current question. The in-walkthrough abort words
# (cancel/stop/quit/exit/back out) give a gentle "dropped, nothing saved"
# message -- but they only help a player who KNOWS them. The other instinct is
# to reach for a real command to break out, and that got silently swallowed:
# The keeper typed 'look' inside make-a-room to get their bearings and it became the
# room's NAME, marching the flow on to the next question.
#
# Matched only when the WHOLE line is one of these bare words -- deliberately
# NOT on the first word. The walkthroughs have freeform prose answers (a
# species description, an "about" line) that can legitimately start with 'look'
# or 'help', and edit selects a field literally called "where they live"; a
# first-word match hijacked those. A bare 'look' is unambiguous. 'back' is
# excluded on purpose -- inside a walkthrough it means "redo the last
# question", not "leave".
# Seeds the '= leave' half of session_words.txt; the file wins thereafter, so
# a player can add their own way of saying "no, get me out of here" (and a
# translator can swap the lot) without a code edit -- the same deal as every
# other word a player types.
# Ways of accepting the build-a-room offer beyond a plain 'yes'. Seeds the
# '= yes' half of session_words.txt. Kept out of answers.txt on purpose: these
# only make sense as an answer to THAT offer, and a global 'please = yes' would
# start confirming did-you-means the player never agreed to.
_DEFAULT_ROOM_OFFER_YES = frozenset((
    "make one", "a room", "new room", "please",
))

_DEFAULT_WALKTHROUGH_BREAKOUT = frozenset((
    "look", "where", "where am i", "help",
    "rooms", "park", "home", "out",
))


# ----- two that came down from higher buckets --------------------------- #
# Both are plumbing that had ended up living with the things that USED them.
# `_cap` is word-shaping, which is this module's job, and had four callers
# across three different buckets. `_session_key` -- "whose turn is this" --
# was defined in `tff_play_authoring`, a module of walkthroughs, and reached
# from `tff_play` only because the injection at the bottom of that file
# happens to hand it back up. Player identity is not a walkthrough.

def _cap(s):
    """Capitalise just the first character (leaves the rest as the player typed
    it, so 'the elders' home' -> 'The elders' home' and 'Elders Home' stays)."""
    s = s or ""
    return s[:1].upper() + s[1:]


def _session_key(who):
    """Whose session this is. Every half-finished interaction is keyed per
    player (MUD rule: the mode lives on the connection, not on the world).
    Blank/solo callers share the "" slot, which is exactly the old behaviour."""
    return (who or "").strip().lower()



# The two module-level values those readers own. `_GROUPING_CACHE` is a shelf:
# mutate it in place, never rebind it with `=` (the standing rule of this
# codebase -- a rebound shelf silently forks and the halves drift apart).

# Named views the game ALREADY talks about in its announcements ('X pairs are
# expecting', 'In memory ...') plus the catalogs 'look' and 'list' surface --
# the words that route TO those views were hard-coded in three places
# (look/list/_resolve_collective) with no way for an operator to add their own
# ('the fallen', 'up-the-duff'). These SEED park_words/views.txt; the file wins
# thereafter. Right-side must be one of _VALID_VIEW_TARGETS -- an unresolved
# line is skipped. See _load_view_words / _views_template.
_VALID_VIEW_TARGETS = frozenset(
    ("expecting", "memorial", "species", "rooms", "room_types", "meters",
     "village", "den"))

_GROUPING_CACHE = {"mtime": None, "data": None}

# ----- shared word readers, come down from the verbs --------------------- #
# Eight readers that several different buckets all wanted, so none of them
# could own one. Reading a player's word file is this module's job, and it
# already holds a dozen of these; these were left upstairs only because the
# first thing that needed one happened to be a verb.
#
# Which ones came down was MEASURED, not judged: a reader used only by the
# resolvers travelled with them into tff_play_who, and a reader used from more
# than one bucket came here. `_load_group_words`, `_species_sex_words`,
# `_peel_count` and `_load_meter_words` are the four that stayed together
# with the resolvers on that test.

def _meter_label(room_type, key):
    for m in (ROOM_TYPES.get(room_type, {}) or {}).get("meters", []):
        if m.get("key") == key:
            return m.get("label", key.title())
    return key.title()


# Number words the count prefix understands ('two cats', 'a few hens').
# 'couple' is deliberately absent -- it's a count only in 'a couple OF ...'
# (handled in _peel_count); bare 'couple(s)' is a bond word above.
def _number_words():
    """Word -> count, from tff_vocab merged with the editable numbers.txt
    (translate them, add your own, turn one off). Read fresh each call so a
    hand-edit lands next turn. Plain digits are handled directly by the callers;
    this is the WORDS for counts."""
    return tff_vocab.number_words(_vocab_dir())


def _little_words():
    """The little words the parser steps over ('the', 'into', 'my'), merged
    with the editable park_words/little_words.txt. Read fresh each call so a
    hand-edit lands next turn, like every other word file."""
    return tff_vocab.little_words(_vocab_dir())


def _joining_words():
    """The words that join two things in one command ('move X TO Y'), merged
    with the editable park_words/joining_words.txt."""
    return tff_vocab.joining_words(_vocab_dir())


def _load_grouping_words():
    """Read grouping.txt (seed on first access) -> (determiners, filler) sets.
    Falls back to the code defaults if the file is missing or empty."""
    path = _vocab_grouping_path()
    _seed_file(path, _GROUPING_TEMPLATE)
    try:
        mt = path.stat().st_mtime
    except OSError:
        mt = None
    if _GROUPING_CACHE["data"] is not None and _GROUPING_CACHE["mtime"] == mt:
        return _GROUPING_CACHE["data"]
    dets, filler = set(), set()
    for w, v in (_read_word_map(path) or []):
        if v == "all":
            dets.add(w)
        elif v == "ignore":
            filler.add(w)
    if not (dets or filler):
        dets, filler = (set(_DEFAULT_COLLECTIVE_DETERMINERS),
                        set(_DEFAULT_GROUP_FILLER_WORDS))
    data = (frozenset(dets), frozenset(filler))
    _GROUPING_CACHE["mtime"], _GROUPING_CACHE["data"] = mt, data
    return data


def _is_everyone_word(word):
    """True if `word` is a collective 'everyone' term (care hits all rooms)."""
    w = (word or "").strip().lower()
    return bool(w) and w in _load_everyone_words()


def _load_everywhere_words():
    """Read everywhere.txt (seed on first access) -> the set of words that mean
    'in every room'. Falls back to the code defaults if the file can't be read,
    so the feature never silently dies. Read fresh each call, so an edit lands
    on the very next command."""
    path = _vocab_everywhere_path()
    _seed_file(path, _EVERYWHERE_TEMPLATE)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return set(_DEFAULT_EVERYWHERE_WORDS)
    out = {w for w in (l.strip().lower() for l in raw.splitlines())
           if w and not w.startswith("#")}
    return out or set(_DEFAULT_EVERYWHERE_WORDS)


def _load_view_words():
    """Read park_words/views.txt (seed on first access): 'word = view' per line
    -> {word_lower: view_id}. Right side must be one of _VALID_VIEW_TARGETS;
    an unresolved line is skipped. Read fresh each call, so an edit lands on
    the very next command. Falls back to the code defaults if the file can't
    be read, so the feature never silently dies."""
    path = _vocab_views_path()
    _seed_file(path, _views_template())
    out = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return dict(_DEFAULT_VIEW_WORDS)
    off = tff_vocab.off_words(_vocab_dir())
    removed = set()
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, target = line.split("=", 1)
        word = _strip_lead(word.strip().lower(), ("the", "a", "an")).strip()
        target = target.strip().lower()
        if not word:
            continue
        # 'overview = off' removes a shipped view word, the way every other
        # word file works. Before this it was simply an unrecognised target
        # and got skipped -- so the shipped line stayed and the removal
        # silently did nothing, which is the worst of both.
        if target in off:
            removed.add(word)
        elif target in _VALID_VIEW_TARGETS:
            out[word] = target
    for word in removed:
        out.pop(word, None)
    return out or dict(_DEFAULT_VIEW_WORDS)


# ----- one more word-shaper, come down 2026-08-26 ----------------------- #
# "a" or "an". Six callers, in four different buckets (describing a creature,
# describing a room, the expecting list, build and convert). By the rule the
# rest of this refactor has used: a helper more than one bucket wants belongs
# underneath all of them, not in whichever one asked first.

def _an(word):
    return "an" if word[:1].lower() in "aeiou" else "a"


# ----- which care verbs touch what, come down 2026-08-26 --------------- #
# Derived from the player's own word files via tff_vocab, and read by BOTH
# the care bucket and the sound cue that decides which chime a turn earns.
# Wanted by more than one bucket, so it lives underneath both.

# The care VERB decides WHAT you touch. 'pet'/'hold' = creatures only;
# 'refill'/'fill'/'top up'/'feed'/'clean'/'water' = meters only; everything else
# ('care'/'tend') = both. So 'refill all' tops up meters and 'pet everyone'
# gives affection, each doing just its own side.
_AFFECTION_CARE_VERBS = frozenset(tff_vocab.AFFECTION_CARE_WORDS)
_METER_CARE_VERBS = frozenset(tff_vocab.METER_CARE_WORDS)


def _load_amount_words():
    """{word: "add"|"total"} for how you say how many, longest phrase first.

    park_words/amounts.txt. 'by 7' adds seven; 'to 40' means forty in total.
    Longest first for the same reason as the paying words: a two-word phrase
    has to be tried before a one-word one could match inside it.

    These were ('by', 'to') inside a function until 2026-08-22 -- player
    vocabulary in code, and invisible to dev/vocab_surfacing_smoke, which reads
    lists at the top of a file or in a class body and never inside a function.
    The keeper spotted it belonged in a file; the guard could not have told them.
    """
    path = _vocab_amounts_path()
    _seed_file(path, _AMOUNTS_TEMPLATE)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        raw = _AMOUNTS_TEMPLATE
    out = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, kind = (s.strip().lower() for s in line.split("=", 1))
        if word and kind in ("add", "total"):
            out[word] = kind
    if not out:
        out = {"by": "add", "to": "total"}
    return dict(sorted(out.items(), key=lambda kv: -len(kv[0])))


def _load_paying_words():
    """The words that introduce what you're paying with, longest first.

    Longest first because 'paying with' has to be tried before 'with' would
    match inside it and leave 'paying' stuck on the end of the room name."""
    path = _vocab_paying_path()
    _seed_file(path, _PAYING_TEMPLATE)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        raw = _PAYING_TEMPLATE
    words = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" in line:
            continue
        words.append(line.lower())
    words.sort(key=len, reverse=True)
    return words or ["with"]


# ----- moved down 2026-08-31 ------------------------------------------- #
# Four helpers and one cache pair that more than one bucket wanted, so none of
# them belonged to any single bucket. `_relation_tier` (looking and
# `_relation_to`), `_disabled_verbs` (seven callers across the verb
# machinery), `_view_lead_noise`, and the session-word reader with its cache.
#
# `_SESSION_CACHE` and `_SESSION_DEFAULTS` are deliberately NOT in __all__.
# `_session_words` rebinds `_SESSION_DEFAULTS` on first use (a lazy init), and
# a star-import would hand every module above a copy frozen at None -- the
# shelf-forking this codebase forbids. Both of their users moved down together,
# so nothing upstairs reads them any more and there is nothing to fork.
_SESSION_CACHE = {"mtime": None, "data": None}
_SESSION_DEFAULTS = None


def _relation_tier(cat, other):
    """WHICH relation `other` is to `cat` -- the internal tier, not the word.

    Checked in the order a person would say it: your partner is your partner
    even if you're also somehow family.

    Deliberately separate from the word for it. The caller used to group
    companions by the WORD `_relation_to` returned and then look each group up
    by the English name of the tier, so renaming 'partner' in describing.txt
    made every partner silently vanish from the 'Here with them:' line -- a
    rename that deletes people from a sentence, with nothing to say why.

    The six tiers used to be six `if`s right here, with their words in four
    more places in tff_play_core -- so a park could rename 'sibling' freely and
    could never have a grandparent. The SET lives in
    `tff_play_core.FAMILY_TIERS` now, read in order, and this walks it.
    """
    return relation_tier(cat, other)


def _disabled_verbs():
    """Verb WORDS the player has turned off in park_words/actions.txt with a
    'word = off' line -- so a shipped verb can be removed, or renamed by turning
    the built-in word off and adding your own ('x = off', 'examine = look').
    Read fresh each turn; empty by default. Only the left-hand WORD is disabled
    as something-you-type; the same word can still be an alias TARGET (so
    'excavate = dig' keeps working even after 'dig = off')."""
    path = _vocab_actions_path()
    _seed_file(path, _ACTIONS_TEMPLATE)
    off = set()
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return off
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, target = line.split("=", 1)
        word = word.strip().lower()
        if word and target.strip().lower() in tff_vocab.off_words(_vocab_dir()):
            off.add(word)
    return off


def _view_lead_noise():
    """Leading filler peeled off a view phrase ('look at the memorial').

    The parser's own little-words list, plus the group determiners and the
    look verbs -- all three already live in files, so adding 'ze' to the little
    words or turning 'examine' off is reflected here rather than needing this
    one spot edited too."""
    return (set(_little_words())
            | _load_grouping_words()[0]
            | {w for w in tff_vocab.VERB_GROUPS["look"]
               if w not in _disabled_verbs()})


def _session_words(kind):
    """Read session_words.txt (seed on first access) -> the set of words meaning
    `kind` ('skip' / 'cancel' / 'done'). Falls back to the shipped words."""
    global _SESSION_DEFAULTS
    if _SESSION_DEFAULTS is None:
        _SESSION_DEFAULTS = {
            "skip": set(_DEFAULT_SPECIES_SKIP_WORDS),
            "cancel": set(_DEFAULT_SPECIES_ABORT_WORDS),
            "done": set(_DEFAULT_EDIT_DONE_WORDS),
            "back": set(_DEFAULT_SPECIES_BACK_WORDS),
            "leave": set(_DEFAULT_WALKTHROUGH_BREAKOUT),
            "review": set(_DEFAULT_SPECIES_REVIEW_WORDS),
            "none": set(_DEFAULT_SPECIES_NONE_WORDS),
            "yes": set(_DEFAULT_ROOM_OFFER_YES),
        }
    _top_up_session_file()
    path = _vocab_session_path()
    _seed_file(path, _session_template())
    try:
        mt = path.stat().st_mtime
    except OSError:
        mt = None
    if _SESSION_CACHE["data"] is not None and _SESSION_CACHE["mtime"] == mt:
        return _SESSION_CACHE["data"].get(kind, frozenset())
    buckets = {k: set() for k in _SESSION_DEFAULTS}
    for w, v in (_read_word_map(path) or []):
        if v in buckets:
            buckets[v].add(w)
    if not any(buckets.values()):
        buckets = {k: set(v) for k, v in _SESSION_DEFAULTS.items()}
    for _k, _v in _SESSION_DEFAULTS.items():
        if not buckets.get(_k):
            buckets[_k] = set(_v)
    data = {k: frozenset(v) for k, v in buckets.items()}
    _SESSION_CACHE["mtime"], _SESSION_CACHE["data"] = mt, data
    return data.get(kind, frozenset())


def _top_up_session_file():
    """Append any KIND missing from an existing session_words.txt.

    _seed_file only writes a file that isn't there, so a player who already
    had this file would never see the kinds added later -- the words would
    work (code defaults cover them) but be invisible and un-editable, which
    is half the point of having the file at all. Appends only whole missing
    sections, so hand-edits and deletions inside a kind the player already
    has are left exactly alone. Best-effort; never breaks a turn.
    """
    path = _vocab_session_path()
    try:
        if not path.exists():
            return
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return
    present = set()
    for _w, v in (_read_word_map(path) or []):
        present.add(v)
    missing = [k for k in ("skip", "cancel", "done", "back", "review", "none",
                           "leave")
               if k not in present]
    if not missing:
        return
    blurbs = {
        "back": "undo my last answer, ask me that one again",
        "review": "show me everything you've got so far",
        "none": "'they don't have any' (e.g. no disabilities)",
        "skip": "'you pick for me' on this question",
        "cancel": "back out of the whole walkthrough",
        "done": "finished editing, that's all",
        "leave": "not an answer -- drop the questions, run this instead",
    }
    add = ["", "#", "# --- added by a newer version of the game ---"]
    for kind in missing:
        add += ["#", "# --- %s ---   (%s)" % (kind, blurbs.get(kind, ""))]
        add += ["%s = %s" % (w, kind)
                for w in sorted(_SESSION_DEFAULTS.get(kind, ()))]
    try:
        nl = chr(10)
        body = raw if raw.endswith(nl) else raw + nl
        path.write_text(body + nl.join(add) + nl, encoding="utf-8")
    except OSError:
        pass


# ----- moved down 2026-08-31 ------------------------------------------- #
# Three consumers, none of them one bucket: the dispatcher, `known_verbs`
# (the teaching side) and the front door's multi-word verb matcher.
def _known_verb_tokens_now():
    """The built-in verb tokens a TYPED word is matched against, minus any the
    player turned off in actions.txt. (Alias targets still use the full set --
    see _disabled_verbs -- so a turned-off word can be re-reached under a new
    name.)"""
    off = _disabled_verbs()
    base = (_KNOWN_VERB_TOKENS - off) if off else _KNOWN_VERB_TOKENS
    # Plus whatever the content declares. Excluded from that set by
    # construction is anything already shipped, so this can only ever ADD
    # words the game would otherwise have refused.
    try:
        extra = set(tff_engine.data_declared_verbs())
    except Exception:                       # pragma: no cover
        extra = set()
    return (base | extra) if extra else base


# ----- the verb GROUPS, and the small readers everybody wanted --------- #
# Moved down 2026-08-31.
#
# The verb-group frozensets used to sit in tff_play with a comment saying the
# dispatcher, the known-word validator and known_verbs() must never drift apart
# on them -- which made them un-liftable one at a time, and blocked three
# separate buckets in turn (`is_look` out of looking, `_match_put_room_in_area`
# out of going, `_reply_is_nonaction` out of sound). Moving them TOGETHER onto
# the floor keeps the guarantee exactly as it was -- one definition, derived
# from tff_vocab.VERB_GROUPS -- and makes it reachable from every bucket
# instead of one. The rule was never "these must live in tff_play"; it was
# "these must be one thing", and the floor is where one thing belongs.
#
# The readers below travel for the ordinary reason: more than one bucket wants
# each of them, so none of them is any bucket's own.

# Verb groups the dispatcher matches on. Kept as named constants so the
# dispatcher, the known-word validator, and known_verbs() (park mode) can never
# drift apart. Affection words a kin naturally emotes (*feeds*, *holds*,
# *cuddles*, *snuggles*, *nuzzles*) all resolve to `care`, so a relational kin's
# park emotes land as real moves without it having to leave its own voice.
_LOOK_VERBS = frozenset(tff_vocab.VERB_GROUPS["look"])


_MOVE_VERBS = frozenset(tff_vocab.VERB_GROUPS["move"])


# The core, documented care commands -- the ones wired to the care ACTION and
# advertised in help. These stay in code because they're what the game actually
# *does*; the many natural touch/affection SYNONYMS (stroke, scoop, reach, ...)
# are NOT hard-coded -- they ship as editable lines in the vocabulary file
# (see _DEFAULT_CARE_SYNONYM_FORMS / _VOCAB_TEMPLATE) so an operator can change,
# delete, or extend them without touching code.
_CARE_VERBS = frozenset(tff_vocab.VERB_GROUPS["care"])


_BREED_VERBS = frozenset(tff_vocab.VERB_GROUPS["breed"])


# 'list' / 'show me the ...' -- round up a GROUP and describe it, rather than
# treating the words as one thing to look at (which failed as "I don't see X").
_LIST_VERBS = frozenset(tff_vocab.VERB_GROUPS["list"])


# The stems every "nothing happened" reply starts from -- did-you-mean prompts,
# refusals, empty-target notes. Grounded in the actual fumble vocabulary in this
# file (the _say defaults and the _did_you_mean_* / "There's no ..." returns),
# not guessed. A success reply never contains these, so gating a success cue on
# "none of these present" can't silence a real action.
_NONACTION_STEMS = (
    "i don't know", "i couldn't find", "i couldn't tell", "did you mean",
    "there's no ", "there are no ", "there isn't", "there's nowhere",
    "there's no one", "no room for", "build one first", "i'm not sure",
    "i don't have", "i don't see", "i can't point",
)


# The same judgement, made by NAME. Every registered message whose shipped
# default reads like one of the stems above is a refusal, and stays one however
# the player rewords it. Worked out once, from the wording in the code, so a
# rewritten announcements.txt can't change the answer. See the note above
# `_TURN_KEYS` in tff_play_core for why this exists.
_NONACTION_KEYS = keys_saying(_NONACTION_STEMS)


# The structural words of 'let mice live in the barn' now live in
# park_words/living_frame.txt (seeded from _DEFAULT_LIVING_FRONT /
# _DEFAULT_LIVING_MID in tff_play_core). Read through _load_living_frame.
_LIVING_FRAME_CACHE = {"mtime": None, "data": None}


def _load_answer_words():
    """{'yes': {words}, 'no': {words}} from park_words/answers.txt, merged with
    the built-ins in tff_vocab -- which the file may add to, repoint, or turn
    OFF. Read fresh each turn."""
    return tff_vocab.answer_words(_vocab_dir())


def _affirm_words():
    return _load_answer_words()["yes"]


def _deny_words():
    return _load_answer_words()["no"]


def _picking_words():
    """{phrase: 0-based index} for choosing one of the offered guesses, from
    park_words/picking.txt. The file counts from 1 like a person does."""
    return tff_vocab.picking_words(_vocab_dir())


def _load_living_frame():
    """Read living_frame.txt -> (start_words, middle_words).

    Falls back to the shipped defaults if the file is missing or says nothing,
    so a park with an empty file still understands 'let mice live in the barn'
    rather than silently losing the sentence.
    """
    path = _vocab_living_frame_path()
    _seed_file(path, _LIVING_FRAME_TEMPLATE)
    try:
        mt = path.stat().st_mtime
    except OSError:
        mt = None
    if _LIVING_FRAME_CACHE["data"] is not None and _LIVING_FRAME_CACHE["mtime"] == mt:
        return _LIVING_FRAME_CACHE["data"]
    # Start from the shipped words so a REMOVAL has something to remove. Read
    # as a pure list of additions, 'some = off' would simply be an unrecognised
    # target and get skipped -- which is what the first version did, and it
    # looked like it worked because adding still did.
    start, mid = set(_DEFAULT_LIVING_FRONT), set(_DEFAULT_LIVING_MID)
    off = tff_vocab.off_words(_vocab_dir())
    for w, v in (_read_word_map(path) or []):
        v = (v or "").strip().lower()
        if v in off:
            # Removing a word here is how you get a NAME back: a word the
            # sentence steps over is a word a room or creature cannot be
            # found by in that sentence.
            start.discard(w)
            mid.discard(w)
        elif v == "start":
            start.add(w)
        elif v == "middle":
            mid.add(w)
    data = (frozenset(start), frozenset(mid))
    _LIVING_FRAME_CACHE["mtime"], _LIVING_FRAME_CACHE["data"] = mt, data
    return data


def _load_living_words():
    """Read living.txt (seed on first access) -> the set of trigger words for
    the 'let mice live in the mouse house' command. Falls back to the code
    defaults if the file can't be read, so the feature never silently dies.
    Read fresh each call, so an edit lands on the very next command."""
    path = _vocab_living_path()
    _seed_file(path, _LIVING_TEMPLATE)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return set(_DEFAULT_LIVING_WORDS)
    out = {w for w in (l.strip().lower() for l in raw.splitlines())
           if w and not w.startswith("#")}
    return out or set(_DEFAULT_LIVING_WORDS)


def _living_token_set():
    """Every single word that appears in a living.txt trigger phrase. Folding
    these into the front/middle peel sets means a trigger a player ADDS to the
    file ('may live in') is peeled correctly too -- the parse is file-driven,
    not hard-coded, so it stays translatable."""
    toks = set()
    for w in _load_living_words():
        toks.update(w.split())
    return toks


def _has_living_trigger(low):
    """True if `low` (a lowered command) carries a 'let live' trigger word as a
    whole word / phrase. Word-boundaried so 'deliver' doesn't match 'live'."""
    for w in _load_living_words():
        if re.search(r"\b" + re.escape(w) + r"\b", low):
            return True
    return False


def _living_lead_words():
    """The words a 'let mice live here' line may BEGIN with, from living.txt.

    The first word of each trigger phrase, minus the middle/joining words --
    so 'let' counts and 'live' doesn't, because 'live' only ever turns up after
    the species ('mice live in the mouse house'). A trigger a player ADDS ('may
    live in') contributes its own lead the same way, which is why this reads the
    file rather than naming the four English words we happen to ship."""
    mid = set(_load_living_frame()[1]) | set(_joining_words())
    return {w.split()[0] for w in _load_living_words() if w.split()} - mid


# ----- moved down 2026-08-31 ------------------------------------------- #
# Wanted by the authoring walkthroughs AND by the teaching bucket. It lived
# in tff_play_authoring, which is the one module that cannot be imported
# alone -- so nothing a real bucket depends on can live there. Down it goes.
def _load_create_words(include_starts=False):
    """Read park_words/create.txt (seed on first access): 'word = animal|room'
    per line. Extends/overrides the built-in creation nouns. Read fresh.
    `include_starts` also returns the 'word = start' lines (the words that BEGIN
    a make) -- kept out of the default result so the noun lookup stays nouns."""
    path = _vocab_create_path()
    _seed_file(path, _CREATE_TEMPLATE)
    out = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return out
    removed = set()
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, tgt = line.split("=", 1)
        word, tgt = word.strip().lower(), tgt.strip().lower()
        if not word:
            continue
        # This file's own header has always said "Turn one off with:
        # design = off". It never worked: 'off' is not one of the targets
        # below, so the line was skipped and the shipped word stayed. A file
        # that documents a feature it does not have is worse than one that
        # says nothing.
        if tgt in tff_vocab.off_words(_vocab_dir()):
            removed.add(word)
            continue
        _ok = (("animal", "room", "start", "marker") if include_starts
               else ("animal", "room"))
        if tgt in _ok:
            out[word] = tgt
    for word in removed:
        out.pop(word, None)
    return out


# ----- moved down 2026-09-01 ------------------------------------------- #
# How many names a single line will spell out before it tallies the rest.
# The news feed wanted it first; the room view wants it too now that a room
# can keep things. Both are the same question -- how much can one line say
# before it becomes a wall -- and the answer must not drift between them.
_FEED_NAME_CAP = 4

