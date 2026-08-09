"""vocab_surfacing_smoke - the guard that stops player words getting trapped in code.

The rule (Rozaya's, non-negotiable): every word a player TYPES, and every word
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
SCANNED = (
    "tff_play.py", "tff_play_core.py", "tff_vocab.py", "tff_parse.py", "tff_engine.py",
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

SURFACED = {
    # --- park_words/, the words a player types ---
    "tff_play_core.py:_DEFAULT_CREATURE_NICKNAMES": "park_words/creatures/<species>.txt",
    "tff_vocab.py:PLACEHOLDER_WORDS": "park_words/placeholders.txt",
    "tff_vocab.py:LEADING_NOISE": "park_words/little_words.txt",
    "tff_vocab.py:OBJECT_SEPARATORS": "park_words/joining_words.txt",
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
    "tff_play.py:_DEFAULT_PAGING_WORDS": "park_words/paging.txt",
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
    "tff_play_core.py:_ROOM_QUALIFIERS": "prefix-strip shapes ('the indoor room ')",
    "tff_play.py:_KIND_MARKERS": "'a KIND OF' markers",
    # HALF DONE, deliberately still listed. The frame now unions these with
    # living.txt AND with park_words/little_words.txt (front) and
    # joining_words.txt (middle), so a player who adds their own article or
    # joining word has it peeled here too -- translation in the ADDITIVE
    # direction works. What is still stuck is removal: these tuples are fixed,
    # so a shipped English word ('some', 'stay') cannot be turned off if it
    # collides with something a player has named. Clearing the entry means
    # making that possible, not adding another union.
    "tff_play.py:_LIVING_FRONT": "'LET mice live in X' frame; adds work, removal doesn't",
    "tff_play.py:_LIVING_MID": "'let mice LIVE IN X' frame; adds work, removal doesn't",

    # The catalog verbs themselves were surfaced 2026-07-28 (see SURFACED,
    # tff_vocab.CATALOG_VERB_GROUPS). This last one is a different namespace:
    # it's the TARGET of 'list <x>', not a verb, and it duplicates the "rooms"
    # view that park_words/views.txt already defines ('rooms = rooms',
    # 'overview = rooms' -> the identical _rooms_overview call further down).
    # Deleting it means adding 'room', 'park' and 'creature park' to views.txt
    # -- and 'park = rooms' collides with looking.txt, where a bare 'park'
    # already means "look at the whole park". That collision needs deciding
    # before the words move, so it is not a straight surfacing.
    "tff_play.py:creature park|overview|park": "'list <target>' words; belongs in "
                                               "views.txt, but 'park' collides "
                                               "with looking.txt",

    # --- yes / no / picking one of the offered guesses.
    # answers.txt exists but the loader UNIONs it with these, so 'no = off'
    # does nothing. Add-only is not editable.

    # --- words the game PRINTS BACK that the player can't change.

    # --- answering the make-a-critter walkthrough.

    # --- time words, and the words used to edit the word files themselves.
    "tff_vocab.py:OFF_TARGETS": "off/none/remove/x -- how you turn a word off",


    # --- question shapes with player phrasings baked into regexes.
    "tff_play.py:_QUESTION_LEAD": "'what animals are there IN <room>' sub-clause forms",
    "tff_play.py:_CATALOG_QUESTIONS": "'what can I build/adopt' whole-line forms",

    # --- second copies that have already drifted from the real word lists.
    # These are the BUG hardcoding causes, not just an editability problem.

    # --- odds and ends with no file.
}

INTERNAL = {
    # Not player words: these match the game's OWN replies so it can tell a
    # refusal from something that actually happened. Nobody types them.
    # (They ARE coupled to the shipped wording -- reword those lines heavily in
    # announcements.txt and detection could stop matching. A real fragility, but
    # a different problem from words trapped in code.)
    "tff_play.py:_NONACTION_STEMS": "matches the game's own refusal replies",
    "tff_playlog.py:_STUCK_MARKERS": "matches the game's own refusal replies",
    # Internal state keys, not words. These are the names apply_elapsed_time
    # stashes its catch-up results under, read to tell "the world moved on the
    # way past" from "only the clock did" -- which decides whether a read-only
    # turn may defer its write. Nobody types them and nobody reads them.
    "tff_play.py:_WORLD_MOVED_KEYS": "save-state keys, not player words",
    # Which walkthrough QUESTION is open, not anything anyone types. These are
    # the questions whose answer is a word of the player's own choosing, where
    # a bare verb is an answer rather than a command.
    "tff_play.py:_ANSWER_MAY_BE_A_VERB": "walkthrough field keys, not words",
    # Derived from a surfaced list, or a schema for one.
    "tff_play.py:_VALID_VIEW_TARGETS": "derived from the surfaced view vocabulary",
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
    "tff_play.py:_PLACE_KINDS": "internal place ids; the words live in places.txt",
    "tff_play.py:_SPECIES_QUESTIONS": "field key + announcement key; wording in announcements.txt",
    "tff_play.py:_ROOM_QUESTIONS": "field key + announcement key; wording in announcements.txt",
    "tff_play.py:_SPECIES_ANSWER_KEYS": "field-key aliases, not words",
    "tff_play.py:all|next|previous": "the allowed right-hand values of paging.txt, not words",
    "tff_play.py:item|object|treasure": "internal dig-event kinds",
    "tff_play.py:Cc|Cf|Zl": "unicode general-category codes",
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
    "tff_play.py:_GROUPING_CACHE": "mtime/data cache dict",
    "tff_play.py:_QUESTIONS_CACHE": "mtime/data cache dict",
    "tff_play.py:_POLITENESS_CACHE": "mtime/data cache dict",
    "tff_play.py:_SESSION_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_CLOSENESS_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_PLACEHOLDER_CACHE": "mtime/data cache dict",
    "tff_vocab.py:_SETTING_CACHE": "mtime/data cache dict",
    # Save-file field names, never spoken and never typed. Which kinds of
    # pending state count as "the game asked you something".
    "tff_play.py:_QUESTION_FIELDS": "save-state field names, not words",
    "tff_play.py:_LIFE_STAGE_KEYS": "spec field names, not words",
    "tff_play.py:_LIFE_STAGE_LABELS": "how each stage reads inside one sentence -- the words you EDIT with are in critter_fields.txt",
    # The bracket PAIRS are a rule, not a word: which characters count as
    # "this is a fill-in", not what the fill-in is called. The words inside
    # them are surfaced (park_words/placeholders.txt) and translatable.
    "tff_vocab.py:PLACEHOLDER_BRACKETS": "which brackets count as a fill-in -- a rule",
    "tff_vocab.py:_PLURALS_CACHE": "mtime/data cache dict",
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
MAX_TODO = 8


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
