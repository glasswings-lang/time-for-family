"""vocab_surfacing_smoke - the guard that stops player words getting trapped in code.

The rule (Moss's, non-negotiable): every word a player TYPES, and every word
the game PRINTS BACK, lives in an editable text file -- not a frozenset in the
source -- because the person adapting the game (for a dyslexic five-year-old,
say, or into another language) is a non-coder and must be able to reword it
without opening a .py file.

This test takes a census of every bag-of-words in the source and pins each one's
status. It exists because the rule kept getting dropped session after session:
hardcoding a word list is the path of least resistance, and nothing stopped it.

It fails when:
  * a NEW word list appears that isn't registered here (surface it, or declare
    it INTERNAL with a reason), OR
  * the hardcoded-backlog count GOES UP (the ratchet -- you may shrink the debt
    by surfacing a list, never grow it), OR
  * the registry lists something that no longer exists (keep it honest).

As a list gets surfaced into a text file, move it from TODO_SURFACE to SURFACED
and drop MAX_TODO by one. The backlog can only go down.

Run from project root:   python dev/vocab_surfacing_smoke.py

---------------------------------------------------------------------------
2026-07-28 -- THE SCAN WAS WIDENED. Read this before panicking at the number.

The previous version of this guard reported a backlog of 4 and passed. That
number was not true; it was an artefact of a scan with four blind spots. It
regex-matched `tff_play.py` ONLY, for names ending in one of a fixed list of
suffixes, assigned ONLY to `frozenset(` or `(`, ONLY at module level. So:

  * every word list in tff_vocab / tff_engine / tff_species_author /
    tff_room_author / tff_server was invisible;
  * a list written `= {` or `= [` was invisible (that is most dicts and every
    list -- _AFFIRM, _ORDINAL_PICK, EDITABLE_FIELDS, _IRREGULAR_PLURALS ...);
  * a name like EDITABLE_FIELDS or BOND_TIERS was invisible (wrong suffix);
  * a word list written inline inside a function was invisible.

This version parses the real syntax tree of every source file, at module level,
inside classes, and inline in `x in ("a", "b", "c")` tests. The backlog went
4 -> 50 on the day the scan widened. Nothing regressed; the debt was always
there. Do not "fix" the number by narrowing the scan again.
---------------------------------------------------------------------------
"""
import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every source file that can hold a player-facing word. Adding a new module to
# the project means adding it here -- an unscanned file is a place the rule
# stops applying, which is exactly how the last backlog got hidden.
# ADDING A MODULE TO THE TEXT LAYER? ADD IT HERE, IN THE SAME COMMIT.
# A file that isn't in this tuple isn't scanned, so every word list in it is
# invisible and the number falls without anybody lowering it. That is exactly
# the narrowing this ratchet's own docstring forbids, and a code SPLIT is the
# sneakiest way to do it -- nobody edits this file and the debt walks out on
# its own. tff_play_authoring.py was added 2026-08-22 for that reason: the
# split took six registered lists out of sight in one move.
SCANNED = (
    # tff_rules.py was missed when it landed (2026-08-24) and tff_play_turn.py
    # was missed the same day -- both exactly the "sneakiest way" this
    # docstring warns about, both caught by the ghost check rather than by
    # anybody remembering. Two new modules in one day, two omissions.
    # tff_play_where.py made three (2026-08-26), caught the same way: it left
    # with two registered lists and the scan could not see either. Nobody has
    # ever remembered this list unprompted. The ghost check is the reason that
    # has never cost anything -- do not weaken it.
    "tff_play.py", "tff_play_authoring.py", "tff_play_turn.py", "tff_rules.py",
    "tff_play_where.py", "tff_play_who.py",
    "tff_play_describe.py", "tff_play_care.py",
    "tff_play_breed.py", "tff_play_name.py",
    "tff_play_core.py", "tff_vocab.py", "tff_parse.py", "tff_engine.py",
    "tff_species_author.py", "tff_room_author.py", "tff_server.py",
    "tff_console.pyw", "tff_aliases.py", "tff_carer.py", "tff_playlog.py",
    "tff_feed.py", "tff_client.py", "tff_lock.py", "tff_sound.py",
)

# --- the registry -------------------------------------------------------------
# Every entry is "file.py:NAME" for a named list, or "file.py:w1|w2|w3" (the
# first three words, sorted) for one written inline. Each maps to a one-line
# reason -- that reason is the paper trail, and it gets printed on failure.
#
# SURFACED = seeded into an editable text file, file wins. The good ones.
# TODO_SURFACE = still only in code. THIS IS THE DEBT. Shrink it; never grow it.
# INTERNAL = not a player-facing word list. Exempt, with a reason.

# NOTE: the shipped whole-line questions are not listed here and that is
# correct. They are generated by _catalog_questions_seed_pairs() and seeded
# into park_words/questions.txt, so there is no hardcoded literal left in the
# source for this census to find. A registry entry for them would be a ghost.
SURFACED = {
    # --- park_words/, the words a player types ---
    "tff_play_core.py:_DEFAULT_CREATURE_NICKNAMES": "park_words/creatures/<species>.txt",
    "tff_vocab.py:PLACEHOLDER_WORDS": "park_words/placeholders.txt",
    "tff_vocab.py:LEADING_NOISE": "park_words/little_words.txt",
    "tff_vocab.py:OBJECT_SEPARATORS": "park_words/joining_words.txt",
    "tff_vocab.py:OFF_TARGETS": "park_words/turning_off.txt (never empties)",
    "tff_vocab.py:ON_TARGETS": "park_words/turning_on.txt (never empties)",
    "tff_vocab.py:MUTABLE": "park_words/mute_targets.txt (words half surfaced; the rest is how each is switched)",
    "tff_play_core.py:_DEFAULT_LIVING_FRONT": "park_words/living_frame.txt (= start)",
    "tff_play_core.py:_DEFAULT_LIVING_MID": "park_words/living_frame.txt (= middle)",
    "tff_play_core.py:_ROOM_QUALIFIERS": "park_words/room_wordiness.txt",
    "tff_play_core.py:_DEFAULT_KIND_MARKERS": "park_words/create.txt (= marker)",
    "tff_vocab.py:SETTING_SPECS": "park_words/settings.txt (the plain labels are the seed)",
    "tff_play_core.py:_DEFAULT_EVERYONE_WORDS": "park_words/everyone.txt",
    "tff_play_core.py:_DEFAULT_NEWCOMER_WORDS": "park_words/newcomers.txt",
    "tff_play_core.py:_DEFAULT_EVERYWHERE_WORDS": "park_words/everywhere.txt",
    "tff_play_core.py:_DEFAULT_DIRECTION_WORDS": "park_words/directions.txt",
    "tff_play_core.py:_DEFAULT_LIVING_WORDS": "park_words/living.txt",
    "tff_play_core.py:_DEFAULT_VIEW_WORDS": "park_words/views.txt",
    "tff_play_core.py:_DEFAULT_PHRASING_REWRITES": "park_words/phrasings.txt",
    "tff_play_core.py:_DEFAULT_COLLECTIVE_DETERMINERS": "park_words/grouping.txt",
    "tff_play_core.py:_DEFAULT_GROUP_FILLER_WORDS": "park_words/grouping.txt",
    "tff_play_core.py:_DEFAULT_SEX_WORDS": "park_words/describing.txt (sex)",
    "tff_play_core.py:_DEFAULT_STAGE_WORDS": "park_words/describing.txt (stage)",
    "tff_play_core.py:_DEFAULT_MOOD_WORDS": "park_words/describing.txt (mood)",
    # The OTHER half of describing.txt, added 2026-08-10: not what you may
    # type but what the park SAYS. The file only ran one way before --
    # teach it 'wee = baby' and every reply still said "baby".
    "tff_play_core.py:_LABEL_LINE_KEYS":
        "park_words/describing.txt (call a ... = your word)",
    # The relation SET, and the line keys it generates. Every word in here is
    # renameable in describing.txt today -- the kin rows of _LABEL_LINE_KEYS
    # are now derived from this table rather than hand-written beside it, so
    # the two cannot drift.
    #
    # This entry said "the SET is still code" for exactly one day. It isn't
    # now: FAMILY_TIERS is the SEED for park_words/family.txt, the file is
    # generated from it, and family_tiers() reads the file back. Adding a
    # grandparent is four lines in a text file and takes effect next turn.
    # Left as a correction rather than a quiet edit, because this registry is
    # where a half-finished job would hide.
    "tff_play_core.py:FAMILY_TIERS":
        "park_words/family.txt (the set, the order, and how each is "
        "recognised); the words it prints "
        "are park_words/describing.txt (call a ... = your word)",
    "tff_play_core.py:FAMILY_HANDLES":
        "park_words/family.txt (the words it lists in its own header)",
    # The five things that have levels, and where each of their words starts.
    # Both halves are in the file: the block names are what you read at the
    # top of each block, and the amounts are the lines under them. Said
    # precisely because this registry is where a half-done job would hide:
    # what a park CAN change is where a rung BEGINS. What it cannot yet do is
    # add a rung, because a new rung needs a WORD for it too -- in meters.txt,
    # needs_words.txt, how_close.txt or describing.txt depending on the
    # ladder -- and that is a bigger job than moving a number.
    "tff_engine.py:LADDERS":
        "park_words/how_much.txt (the ladders, and where each rung starts)",
    "tff_vocab.py:FAMILY_FIELD_WORDS":
        "park_words/family_fields.txt (via the same field_words helper "
        "needs_fields.txt uses)",
    "tff_play_core.py:_METER_LEVEL_KEYS":
        "park_words/meters.txt (call a ... = your word)",
    "tff_vocab.py:TIME_LABELS":
        "park_words/time_words.txt (call a ... = your word)",
    "tff_vocab.py:_TIME_LABEL_KEYS":
        "park_words/time_words.txt (the line keys for the above)",
    "tff_play_core.py:_DEFAULT_BOND_WORDS": "park_words/describing.txt (bond)",
    "tff_play_core.py:_DEFAULT_CARE_SYNONYM_FORMS": "park_words/actions.txt (= pet)",
    "tff_play_core.py:_DEFAULT_ADOPT_SYNONYM_FORMS": "park_words/actions.txt (= adopt)",
    "tff_play_core.py:_DEFAULT_TIDY_SYNONYM_FORMS": "park_words/actions.txt (= tidy)",
    "tff_play_core.py:_DEFAULT_POLITE_LEADS": "park_words/politeness.txt (= command)",
    "tff_play_core.py:_DEFAULT_ANSWER_PADDING": "park_words/politeness.txt (= answer)",
    "tff_play_core.py:_DEFAULT_SPECIES_SKIP_WORDS": "park_words/session_words.txt (= skip)",
    "tff_play_core.py:_DEFAULT_SPECIES_ABORT_WORDS": "park_words/session_words.txt (= cancel)",
    "tff_play_core.py:_DEFAULT_SPECIES_BACK_WORDS": "park_words/session_words.txt (= back)",
    "tff_play_core.py:_DEFAULT_SPECIES_REVIEW_WORDS": "park_words/session_words.txt (= review)",
    "tff_play_core.py:_DEFAULT_SPECIES_NONE_WORDS": "park_words/session_words.txt (= none)",
    "tff_play_core.py:_DEFAULT_EDIT_DONE_WORDS": "park_words/session_words.txt (= done)",
    "tff_play_core.py:_DEFAULT_WALKTHROUGH_BREAKOUT": "park_words/session_words.txt (= leave)",
    "tff_play_core.py:_DEFAULT_ROOM_OFFER_YES": "park_words/session_words.txt (= yes)",
    "tff_play_core.py:_DEFAULT_CREATION_WORDS": "park_words/create.txt",
    "tff_play_core.py:_DEFAULT_PAGING_WORDS": "park_words/paging.txt",
    "tff_play_core.py:_DEFAULT_SPELLING_FIXES": "park_words/spellings.txt",
    "tff_vocab.py:KIND_WORDS": "park_words/room_types.txt",
    "tff_vocab.py:VERB_GROUPS": "park_words/actions.txt (real editable lines)",
    "tff_vocab.py:AFFECTION_CARE_WORDS": "park_words/actions.txt (subset of care)",
    "tff_vocab.py:METER_CARE_WORDS": "park_words/actions.txt (subset of care)",
    "tff_vocab.py:EMOTE_WORDS": "park_words/emotes.txt",
    "tff_vocab.py:LOOKING_WORDS": "park_words/looking.txt",
    "tff_vocab.py:GOING_PHRASES": "park_words/going.txt",
    "tff_vocab.py:CREATION_LEAD_WORDS": "park_words/create.txt (= start)",
    "tff_vocab.py:NUMBER_WORDS": "park_words/numbers.txt",
    "tff_vocab.py:AFFIRM_WORDS": "park_words/answers.txt (add / off / repoint)",
    "tff_vocab.py:DENY_WORDS": "park_words/answers.txt (add / off / repoint)",
    "tff_vocab.py:CLOSENESS_WORDS": "park_words/how_close.txt (what the game CALLS a bond)",
    "tff_vocab.py:NEED_LEVEL_WORDS": "park_words/needs_words.txt (what the park CALLS how a need is doing -- both the taught rungs and the topped-up ones)",
    "tff_vocab.py:IRREGULAR_PLURALS": "park_words/plurals.txt (item names AND life stages)",
    "tff_vocab.py:PACE_WORDS": "park_words/growing.txt (fast / normal / slow)",
    "tff_vocab.py:LEAVING_WORDS": "park_words/leaving.txt (console AND terminal)",
    "tff_vocab.py:PICKING_WORDS": "park_words/picking.txt (1-based in the file)",
    "tff_vocab.py:TIME_WORDS": "park_words/time_words.txt",
    "tff_species_author.py:_FALLBACK_NAMES_F": "text/new_critter/names_female.txt",
    "tff_species_author.py:_FALLBACK_NAMES_M": "text/new_critter/names_male.txt",
    "tff_species_author.py:_FALLBACK_COLORS": "text/new_critter/colors.txt",
    "tff_species_author.py:_FALLBACK_DESCRIPTIONS": "text/new_critter/descriptions.txt",
    "tff_species_author.py:_FALLBACK_PET_RESPONSES": "text/new_critter/pet_responses.txt",
    "tff_room_author.py:_DEFAULT_METER_LABELS": "text/new_room/meters.txt",
    "tff_vocab.py:CATALOG_VERB_GROUPS": "park_words/actions.txt (real editable lines)",
    "tff_vocab.py:CRITTER_FIELD_WORDS": "park_words/critter_fields.txt (typed words AND printed labels)",
    "tff_vocab.py:IRREGULAR_PAST": "park_words/past_tense.txt (the action words that aren't just +ed)",
    "tff_vocab.py:NEED_FIELD_WORDS": "park_words/needs_fields.txt (the labels down the left of a species' needs.txt)",
    "tff_vocab.py:ROOM_FIELD_WORDS": "park_words/room_fields.txt (typed words AND printed labels)",
    # --- text/, the content pools the game prints ---
    "tff_engine.py:DEFAULT_ITEMS_COMMON": "text/items_common.txt",
    "tff_engine.py:DEFAULT_ITEMS_UNCOMMON": "text/items_uncommon.txt",
    "tff_engine.py:DEFAULT_OBJECTS": "text/objects.txt",
    "tff_engine.py:DEFAULT_TREASURES": "text/treasures.txt",
    "tff_engine.py:DEFAULT_CLOSENESS": "text/closeness.txt",
    "tff_engine.py:DEFAULT_AMBIENT": "text/ambient.txt",
}

TODO_SURFACE = {
    # --- grammar FRAMES: the shape around a surfaced list, not a word choice.
    # Each has one call site. Moving these is a design judgement about grammar,
    # not a straight surfacing -- don't move them just to lower the number.
    # HALF DONE, deliberately still listed. The frame now unions these with
    # living.txt AND with park_words/little_words.txt (front) and
    # joining_words.txt (middle), so a player who adds their own article or
    # joining word has it peeled here too -- translation in the ADDITIVE
    # direction works. What is still stuck is removal: these tuples are fixed,
    # so a shipped English word ('some', 'stay') cannot be turned off if it
    # collides with something a player has named. Clearing the entry means
    # making that possible, not adding another union.

    # The catalog verbs themselves were surfaced 2026-07-28 (see SURFACED,
    # tff_vocab.CATALOG_VERB_GROUPS). This last one is a different namespace:
    # it's the TARGET of 'list <x>', not a verb, and it duplicates the "rooms"
    # view that park_words/views.txt already defines ('rooms = rooms',
    # 'overview = rooms' -> the identical _rooms_overview call further down).
    # Deleting it means adding 'room', 'park' and 'creature park' to views.txt
    # -- and 'park = rooms' collides with looking.txt, where a bare 'park'
    # already means "look at the whole park". That collision needs deciding
    # (The 'list <target>' words moved into park_words/views.txt. The feared
    # collision was not one: the park IS its rooms, so 'look park' and 'list
    # park' meaning the same thing is the right answer, not a conflict. There
    # is no literal left here for the census to find.)

    # --- yes / no / picking one of the offered guesses.
    # answers.txt exists but the loader UNIONs it with these, so 'no = off'
    # does nothing. Add-only is not editable.

    # --- words the game PRINTS BACK that the player can't change.

    # --- answering the make-a-critter walkthrough.

    # --- time words, and the words used to edit the word files themselves.


    # --- question shapes with player phrasings baked into regexes.

    # --- second copies that have already drifted from the real word lists.
    # These are the BUG hardcoding causes, not just an editability problem.

    # --- odds and ends with no file.
}

INTERNAL = {
    # Not player words: these match the game's OWN replies so it can tell a
    # refusal from something that actually happened. Nobody types them.
    # No longer the primary detector, and no longer coupled to the shipped
    # wording: both consumers now ask which MESSAGE was sent (by key, which
    # survives any rewording) and fall back to these stems only for the
    # refusals that are still plain strings in the code -- and a string in the
    # code can't be reworded. Landed 2026-08-09; the reasoning is in
    # docs/design/refusals-by-name-not-by-wording.md and the guarantee is
    # pinned by dev/reworded_refusals_smoke.py.
    # Not words either. These are the walkthrough's own machinery: which
    # question fills which field, and which GROUPS in session_words.txt count
    # as the walkthrough's own control words. Both are lists of internal keys
    # and group names -- the words a player actually says live in
    # critter_fields.txt and session_words.txt, and are edited there.
    "tff_play_authoring.py:_SPECIES_FINE_DETAIL_FIELDS": "question -> field map, not words",
    "tff_play_authoring.py:_WALKTHROUGH_CONTROL_GROUPS": "names of session_words.txt groups",
    "tff_play.py:_NONACTION_STEMS": "matches the game's own refusal replies",
    "tff_playlog.py:STUCK_MARKERS": "matches the game's own refusal replies",
    # Internal state keys, not words. These are the names apply_elapsed_time
    # stashes its catch-up results under, read to tell "the world moved on the
    # way past" from "only the clock did" -- which decides whether a read-only
    # turn may defer its write. Nobody types them and nobody reads them.
    "tff_play_turn.py:_WORLD_MOVED_KEYS": "save-state keys, not player words",
    # Which walkthrough QUESTION is open, not anything anyone types. These are
    # the questions whose answer is a word of the player's own choosing, where
    # a bare verb is an answer rather than a command.
    "tff_play_authoring.py:_ANSWER_MAY_BE_A_VERB": "walkthrough field keys, not words",
    # Derived from a surfaced list, or a schema for one.
    "tff_play_core.py:_VALID_VIEW_TARGETS": "derived from the surfaced view vocabulary",
    "tff_play_core.py:_DESCRIBING_KIND": "the allowed right-hand values of describing.txt",
    "tff_vocab.py:TWO_OBJECT_VERBS": "canonical group ids -- a grammar rule, not words",
    "tff_play.py:_HERE_IS_A_DESTINATION": "canonical group ids -- which verbs "
                                          "read a trailing 'here' as the place "
                                          "to put someone ('adopt mice here', "
                                          "'move Finny here'), so it arrives as "
                                          "'to <room>'. Same kind of entry as "
                                          "_HERE_IS_A_SCOPE below: a grammar "
                                          "rule about verbs, not words a player "
                                          "types. (Was _HERE_IS_REDUNDANT until "
                                          "adopt stopped throwing the word away; "
                                          "the rename is what tripped this "
                                          "check, which is the check working.)",
    "tff_play.py:_HERE_IS_A_SCOPE": "canonical group ids -- which verbs read a "
                                    "trailing 'here' as a scope rather than a "
                                    "target. The words a player types for those "
                                    "verbs are already in the verb files; this "
                                    "is the grammar rule they map onto",
    "tff_play.py:at|from|in": "prepositions already in front of a place, so the "
                              "here-swap doesn't add a second one -- a grammar "
                              "frame like _KIND_MARKERS, not player vocabulary",
    "tff_vocab.py:UNIT_SECONDS": "how long a second/minute/hour/day IS -- a rule",
    "tff_engine.py:BOND_TIERS": "thresholds + stable tier KEYS; the words the "
                                "player hears are in park_words/how_close.txt",
    # Internal identifiers and storage formats, never typed or printed.
    "tff_play_core.py:_SEX_CANON": "male/female -> the stored 'M'/'F'",
    "tff_play_where.py:_PLACE_KINDS": "internal place ids; the words live in places.txt",
    "tff_play_authoring.py:_SPECIES_QUESTIONS": "field key + announcement key; wording in announcements.txt",
    "tff_play_authoring.py:_ROOM_QUESTIONS": "field key + announcement key; wording in announcements.txt",
    "tff_play_authoring.py:_SPECIES_ANSWER_KEYS": "field-key aliases, not words",
    "tff_play_authoring.py:_SPECIES_QUESTION_CURRENT": "question key to edit-field key; the words on both sides live in critter_fields.txt",
    "tff_play_core.py:all|next|previous": "the allowed right-hand values of paging.txt, not words",
    "tff_play.py:item|object|treasure": "internal dig-event kinds",
    "tff_play_name.py:Cc|Cf|Zl": "unicode general-category codes",
    "tff_engine.py:DEFAULT_SETTINGS": "setting keys + numbers",
    "tff_engine.py:_TEXT_FILE_HEADERS": "header prose written INTO the editable file itself",
    "tff_species_author.py:NEW_SPECIES_DEFAULTS": "spec keys + numbers",
    "tff_species_author.py:_TEXT_POOL_FILES": "filenames",
    "tff_species_author.py:_PACE_SCALED_KEYS": "spec keys",
    "tff_species_author.py:_PACE_SPEEDS": "the three speeds and what they do to the numbers -- a rule",
    "tff_species_author.py:_NEW_CRITTER_POOLS": "filenames + seed lists for text/new_critter/",
    "tff_vocab.py:_FIELD_SETS": "filename + seed wording per field-word set",
    "tff_room_author.py:NEW_ROOM_TYPE_DEFAULTS": "spec keys + numbers",
    "tff_sound.py:SOUND_RECIPES": "sound ids + synthesis numbers",
    # Cache scaffolding that happens to hold two string keys.
    "tff_play_core.py:_DESCRIBING_CACHE": "mtime/data cache dict",
    "tff_play_core.py:_GROUPING_CACHE": "mtime/data cache dict",
    "tff_play.py:_LIVING_FRAME_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_OFF_WORDS_CACHE": "mtime/data cache dict",
    "tff_play_core.py:_ROOM_WORDINESS_CACHE": "mtime/data cache dict",
    "tff_play.py:_QUESTIONS_CACHE": "mtime/data cache dict",
    "tff_play.py:_POLITENESS_CACHE": "mtime/data cache dict",
    "tff_play.py:_SESSION_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_CLOSENESS_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_NEED_WORDS_CACHE": "mtime/data cache dict",
    "tff_play.py:_NEWS_KEYS": "state keys the engine stamps, not words -- see _drop_news",
    "tff_vocab.py:_VERB_NOTES_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_ON_WORDS_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_MUTE_WORDS_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_PLACEHOLDER_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_SETTING_CACHE": "mtime/data cache dict",
    # Save-file field names, never spoken and never typed. Which kinds of
    # pending state count as "the game asked you something".
    "tff_play_where.py:_QUESTION_FIELDS": "save-state field names, not words",
    "tff_play.py:_LIFE_STAGE_KEYS": "spec field names, not words",
    "tff_play.py:_LIFE_STAGE_LABELS": "how each stage reads inside one sentence -- the words you EDIT with are in critter_fields.txt",
    # The bracket PAIRS are a rule, not a word: which characters count as
    # "this is a fill-in", not what the fill-in is called. The words inside
    # them are surfaced (park_words/placeholders.txt) and translatable.
    "tff_vocab.py:PLACEHOLDER_BRACKETS": "which brackets count as a fill-in -- a rule",
    "tff_vocab.py:_PLURALS_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_PAST_CACHE": "mtime/data cache dict",
    "tff_play.py:change|give|go": "canonical group ids skipped when building the offered-verb list, not words",
}

# The ratchet -- a hardcoded LITERAL, not len(TODO_SURFACE) (that would let the
# backlog grow freely). Lower it by one each time you surface a list; a change
# that RAISES it fails on purpose, so a new hardcoded word list can't slip in
# registered-as-todo without a reviewer seeing this number go up.
#
# History: started at 34 under the old narrow scan; places surfaced -> 31; the
# 20 core action-verb sets -> 11; looking/going/creation leads -> 4. Then the
# scan was widened (see the note at the top of this file) and the true count
# turned out to be 50. Catalog verbs surfaced (CATALOG_VERB_GROUPS, seeded into
# actions.txt, plus three inline dispatch copies deleted) -> 46. The two
# field-name sets and their two printed-label twins folded into one source
# (tff_vocab.CRITTER_FIELD_WORDS / ROOM_FIELD_WORDS -> critter_fields.txt +
# room_fields.txt) -> 42. Yes/no made properly editable rather than add-only
# (AFFIRM_WORDS / DENY_WORDS -> answers.txt honours 'off') -> 40. The spoken
# words (how_close.txt, plurals.txt) plus three drifted second-copies now
# derived from the live vocabulary -> 34. Nine inline duplicates of files
# that already existed replaced by reads of those files -> 24. The starter
# pools a new critter/room begins from (text/new_critter/, text/new_room/)
# and the growing-up words -> 17. Leaving words, time words, picking words,
# and 'nursery' (already in places.txt) -> 11. The room-nickname verbs became
# real verb tokens in actions.txt -> 10.
MAX_TODO = 0


# --- the census ---------------------------------------------------------------

def _strings(node):
    """Every string constant directly inside a collection literal, one level of
    nesting included (so a ('word', 'label') pair list is read as words)."""
    if isinstance(node, ast.Call):
        fn = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
        if fn in ("frozenset", "set", "tuple", "list", "dict"):
            return sum((_strings(a) for a in node.args), [])
        return []
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        out = []
        for e in node.elts:
            if isinstance(e, ast.Constant) and isinstance(e.value, str):
                out.append(e.value)
            elif isinstance(e, (ast.Tuple, ast.List)):
                out += [s.value for s in e.elts
                        if isinstance(s, ast.Constant) and isinstance(s.value, str)]
        return out
    if isinstance(node, ast.Dict):
        return [k.value for k in node.keys
                if isinstance(k, ast.Constant) and isinstance(k.value, str)]
    return []


def _wordlike(s):
    """A short single-line string -- the shape a word or a spoken line has."""
    s = s.strip()
    return bool(s) and len(s) <= 40 and "\n" not in s


def _is_const_name(name):
    return bool(name) and name.lstrip("_")[:1].isupper() and name.upper() == name


def census():
    """{entry_key: (file, line, words)} for every bag-of-words in the source."""
    found = {}
    for fname in SCANNED:
        path = ROOT / fname
        if not path.exists():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))

        # Named constants, at module level AND inside a class body (the server's
        # _LOOK lives in a class -- a module-level-only scan misses it).
        bodies = [tree.body]
        bodies += [n.body for n in tree.body if isinstance(n, ast.ClassDef)]
        for body in bodies:
            for node in body:
                if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and _is_const_name(node.targets[0].id)):
                    continue
                raw = _strings(node.value)
                words = [s for s in raw if _wordlike(s)]
                if len(words) >= 2 and len(words) >= len(raw) * 0.5:
                    found[f"{fname}:{node.targets[0].id}"] = (
                        fname, node.lineno, words)

        # Word lists written inline: `x in ("a", "b", "c")`. Keyed on the words
        # themselves, not the line number, so moving the code doesn't churn the
        # registry -- but CHANGING the words does, which is the friction we want
        # on a list that shouldn't be in code at all.
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Compare)
                    and any(isinstance(o, (ast.In, ast.NotIn)) for o in node.ops)):
                continue
            for comp in node.comparators:
                raw = _strings(comp)
                words = [s for s in raw if _wordlike(s)]
                if len(words) >= 3 and len(words) == len(raw):
                    key = f"{fname}:" + "|".join(sorted(words)[:3])
                    found.setdefault(key, (fname, node.lineno, words))
    return found


_fail = []


def check(cond, msg):
    print(("  PASS  " if cond else "  FAIL  ") + msg)
    if not cond:
        _fail.append(msg)


def main():
    found = census()
    registered = set(SURFACED) | set(TODO_SURFACE) | set(INTERNAL)

    unregistered = set(found) - registered
    if unregistered:
        print("  UNREGISTERED word lists -- surface each into a text file, or")
        print("  add it to INTERNAL in dev/vocab_surfacing_smoke.py with a reason:")
        for k in sorted(unregistered):
            fname, line, words = found[k]
            print(f"      {fname}:{line}  {k.split(':', 1)[1]}"
                  f"  ({len(words)}: {', '.join(words[:6])})")
    check(not unregistered, "every word list is registered")

    stale = registered - set(found)
    check(not stale,
          "registry has no ghosts "
          + (f"-- registered but gone from the source: {sorted(stale)}"
             if stale else ""))

    todo_now = len(set(TODO_SURFACE) & set(found))
    check(todo_now <= MAX_TODO,
          f"hardcoded backlog did not grow ({todo_now} <= {MAX_TODO})")

    print()
    print(f"  files scanned:                     {len(SCANNED)}")
    print(f"  surfaced (editable in a text file): {len(set(SURFACED) & set(found))}")
    print(f"  INTERNAL (exempt, with a reason):   {len(set(INTERNAL) & set(found))}")
    print(f"  TODO -- trapped in code:            {todo_now}")
    print()
    print("  the backlog:")
    for key in sorted(set(TODO_SURFACE) & set(found)):
        fname, line, _ = found[key]
        print(f"      {fname}:{line}  {TODO_SURFACE[key]}")

    print()
    if _fail:
        print(f"FAILED: {len(_fail)} check(s)")
        sys.exit(1)
    print("ALL PASS -- no player word is trapped in code without a paper trail.")


if __name__ == "__main__":
    main()
