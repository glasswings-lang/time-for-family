"""
Time for Family -- the headless "play by typing" layer (Phase 3).

Plain-English park descriptions out, validated structured commands in. This
sits on top of tff_engine (the wx-free brain) so an LLM kin, via a
hearthkin tool -- can play the game with no windows. Every function:

  * takes a `save_path` (the player/AI's own save file) as its first arg,
  * loads that save, lets real time pass (offline catch-up, so the world
    stays alive between turns), performs the action through the engine's
    pure action cores, saves, and
  * returns a plain-English string -- what the AI reads.

The verbs mirror the game's core loop: look, adopt, care, breed, build,
move. Each validates its inputs and explains failures in words, so the AI
can't break the rules and always gets a useful reply.

Content (species / room-type / text definitions) loads once from the TFF
install; only the SAVE differs per player, so an AI plays the same world
shape with its own separate park.
"""

import difflib
import re
import time
from pathlib import Path

import tff_aliases
import tff_engine
from tff_engine import (
    SPECIES_DATA, ROOM_TYPES, SETTINGS,
    new_state, load_state, save_state, apply_elapsed_time,
    state_is_fresh, all_creatures, find_room, find_creature_by_id,
    cat_age_seconds, cat_age_real_seconds, is_mature, is_elder,
    format_age_for_list,
    seed_room_pair, find_room_for_pair,
    has_compatible_room, build_new_room, attempt_breed, attempt_breed_all,
    process_expecting,
    move_creature_to_room, move_creature_to_village,
    refill_meter, pet_cat, pet_village_cat, pet_den_cat,
    room_type_compatible_species,
    room_allows_species,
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
import tff_help
import tff_playlog
import tff_vocab

# The plumbing now lives in tff_play_core: saying things, the word files,
# name matching, paging. Imported back wholesale so every call site below
# reads exactly as it did before the split. See that module's docstring for
# what stayed here and why.
from tff_play_core import *          # noqa: F401,F403
# The park for the length of one turn, and when to write it back.
# Lives BELOW every verb so nothing has to reach back up for it.
import tff_play_turn
from tff_play_turn import (_load, _save, _save_later,
                           _save_time_later,
                           _flush_deferred_saves, flush_park)
# Where you're standing, and what the game last asked you -- the player's own
# state, as opposed to the park's. Also below every verb: `care`, `look`, `go`
# and `build` all ask it where you are, and it asks them nothing back.
from tff_play_where import *      # noqa: F401,F403
# Working out who -- or what -- you meant: a creature, a room, a group, a
# meter, and the did-you-mean machinery for when none of them match cleanly.
# One question asked over and over, so it is one bucket, regardless of which
# verb happens to be asking it.
from tff_play_who import *        # noqa: F401,F403
# One sentence about one creature -- wanted by looking, by caring and by the
# group listings, so it sits underneath all three.
from tff_play_describe import *   # noqa: F401,F403
# Looking after them: petting, refilling, and how it feels to be tended.
# The first VERB bucket. It reaches back up into here for nothing at all --
# which is why the three buckets above it had to come out first.
from tff_play_care import *       # noqa: F401,F403
# New arrivals, and names. Both measured at ZERO reaches back up into here
# before they moved -- the cleanest two of the remaining buckets.
from tff_play_breed import *      # noqa: F401,F403
from tff_play_looking import *   # noqa: F401,F403
from tff_play_going import *     # noqa: F401,F403
from tff_play_news import *      # noqa: F401,F403
from tff_play_switches import *  # noqa: F401,F403
from tff_play_frontdoor import *  # noqa: F401,F403
from tff_play_teaching import *  # noqa: F401,F403
from tff_play_verbs import *  # noqa: F401,F403
from tff_play_sound import *  # noqa: F401,F403
from tff_play_settings import *  # noqa: F401,F403
from tff_play_catalogs import *  # noqa: F401,F403
from tff_play_build import *   # noqa: F401,F403
from tff_play_name import *       # noqa: F401,F403


# Affection granted per creature by the typed care/pet verbs, split so a
# DELIBERATE one-on-one pet counts for more than a blanket mass-care. The
# hands-on gesture is the stronger bond-builder; keeping mass-care gentle stops
# a whole room settling into 'beloved' in a few commands (which would switch off
# wild-release and let the park balloon). The kin can now SEE the climb — the
# reply shows affection % and the mood word ('now content' / 'still lonely') —
# so gentle is legible, not futile. The desktop GUI pet button keeps its own
# lighter 0.05 default in pet_cat.
_PET_AFFECTION = 0.18        # one deliberate pet/care of a single named creature
_MASS_CARE_AFFECTION = 0.10  # per creature in a room / species / everyone care


# ----- loading / saving ------------------------------------------------- #



# The park as loaded for the command currently running, and nothing longer.
# command() empties this on the way in and on the way out, so no turn can ever
# see a park older than itself, and a heartbeat's changes land on the next
# command exactly as they always did.






# Parks with bookkeeping still to write out, {path: state}.




# The keys apply_elapsed_time stashes when a catch-up pass actually did
# something. Any of them truthy means the world moved and the turn owes a real
# write, however read-only the command itself was.

# Parks whose ONLY unwritten change is the clock: a plain `look` advanced time
# and nothing else happened. Separate from _DEFERRED on purpose -- see below.
# How often a park writes itself out for the clock alone.










# ----- description helpers ---------------------------------------------- #























# ---------------------------------------------------------------------- #
# 'bonds' -- who is with whom, in one read.
#
# Every creature card already ends with "Here with them: ...", so the park has
# always known its own social shape. It just never said it anywhere but one
# creature at a time, which meant the shape only existed if you looked up every
# name in turn and held them all in your head at once -- and holding a roster in
# your head is the exact thing this game is careful never to require. Found by a
# player working out, card by card, who was standing with a newborn:
#
#     "I'm sad that the only indicater of these things is when you sift through
#      list after list of names and look per-name."
#
# In a place it draws the shape. Out in the park it answers the question that
# actually matters -- is anyone on their own -- and names who would BE company
# for them, because the park already knows who each creature counts as company;
# that is the same list it uses to decide they're lonely in the first place.
# Reporting sadness without the remedy would be the harder half done and the
# useful half left out.
# ---------------------------------------------------------------------- #



























# How a creature reacts to being petted comes ENTIRELY from each species'
# editable pet_responses pool (assets/text/species/<sp>/pet_responses.txt,
# with the live editable copy under user_data/). No hardcoded reactions live
# here -- the text files are the single source of truth. Each line is a full
# sentence with {name} as a placeholder ("{name} kneads your knee, purring.").












# `list` is a deliberate enumeration, so it can show more names than a care
# reply before it caps and tallies the rest -- but still bounded, not 9 KB.



























def _help_text(topic="", save_path=None, who=""):
    """The menu; one page ('help rooms'); one command or word ('help adopt');
    or all of it ('help everything'). See tff_help."""
    try:
        state = _load(save_path) if save_path else {}
        kind, here = _here_kind(state, who) if state else (None, None)
        names = tff_help.names_for(state, here if kind == "room" else None)
    except Exception:
        names = tff_help.names_for({})
    # One need of that kind of animal's own, and what to type for it.
    try:
        own = tff_engine.declared_needs(names["animal"])
        declared = tff_engine.data_declared_verbs()
        need = next((n for n in own
                     if _need_word(n, declared) not in ("pet", "care")), None)
        names["meet"] = _need_word(need, declared) if need else "pet"
        names["need"] = (need["label"] if need else "fuss").lower()
    except Exception:
        names["meet"], names["need"] = "pet", "fuss"
    names["animal"] = _species_word(names["animal"])
    pages = {p: _say(tff_help.SAID_BY[p][1], "", **names)
             for p in tff_help.PAGES}
    pages = {p: text for p, text in pages.items() if text.strip()}
    asked = " ".join((topic or "").lower().split()).strip(" .,!?'\"")
    if asked in tff_help.EVERYTHING:
        session = {"rows": list(pages.values()), "page": 0, "help_pages": 2}
        if save_path:
            _set_page_session(save_path, session, who)
        return _some_of_help(session, 0)
    if asked and asked not in tff_help.WHOLE_MENU:
        page = tff_help.page_named(asked)
        if page in pages:
            return pages[page]
        # A word you taught counts as the one it means.
        known = dict(tff_vocab.verb_word_map())
        for word, means in _effective_aliases().get("verbs", {}).items():
            if means in known:
                known.setdefault(word, known[means])
        found = tff_help.about(
            asked, known, pages,
            tff_vocab.verb_notes(_vocab_dir(), tff_grammar.default_verb_notes()),
            lambda words: _say("help_other_words",
                               "You can also say: {words}.", words=words),
            lambda page: _say("help_see_page",
                              "There's more under help {page}.", page=page))
        return found or _say("help_no_such_word",
                             "I don't have any help on '{word}'. Say 'help' on "
                             "its own for what there is.", word=topic.strip())
    rows = [_say("help_menu_row", "  help {page}: {about}", page=p,
                 about=_say(tff_help.SAID_BY[p][0], "")) for p in pages]
    return "\n".join(part for part in (
        _say("help_menu_intro",
                  "Type what you'd like to do, one thing at a time. For more "
                  "about any of these, say help and its name:"),
        "\n".join(rows), _say("help_menu_end",
             "Say help and any word, like help adopt, to hear about just "
             "that. Say help everything to hear it all, a bit at a time.")) if part.strip())


# ----- resolvers (forgiving name matching) ------------------------------ #

















def _ambiguity_reply(verb, amb):
    """Turn an _Ambiguous into the question the kin (or the human) answers."""
    # Two messages, not one sentence, because the second half is not always
    # TRUE. "Or say 'all' for every one" is good advice for care or breed and
    # nonsense for go -- you cannot stand in two rooms -- and 'all' answered
    # after `go to the cottages` replied "there's no list open just now",
    # which is the park offering a word it then doesn't know. Exactly the
    # fault the areas fix in this same commit was about, reintroduced by
    # reusing the standard question for a verb it didn't fit.
    #
    # The 'go' words come from the live verb group rather than a hand-written
    # list, same reasoning as _simple_target_verbs: a copy goes stale the
    # moment somebody teaches a new word for going somewhere, and then the
    # advice is wrong again for exactly one verb nobody thought about.
    reply = _say("ambiguous_which", "Which {kind} did you mean - {options}? "
                 "Say it again naming just one.",
                 kind=amb.kind, options=_join_or(amb.options))
    if verb not in _going_verbs():
        reply += " " + _say("ambiguous_or_all", "Or say 'all' for every one.")
    if getattr(amb, "too_many", 0):
        # More matched than we read out. Still a question -- naming one still
        # resolves it -- with the size of the pile stated rather than poured
        # out. Seventeen names is not a choice anybody can hold in their head,
        # but "17 match" tells you the fragment was too short, which is the
        # thing you actually needed to know.
        reply += " " + _say("ambiguous_count", "({count} match '{word}'.)",
                            count=amb.too_many,
                            word=getattr(amb, "word", "") or "that")
    if verb in _simple_target_verbs() and amb.options:
        reply += " For example: %s %s." % (verb, amb.options[0])
    return reply








# ----- learned vocabulary (the game picks up new words over time) ------- #
#
# The parser starts knowing only its built-in verbs and species. When it meets
# a word it doesn't know ('stroke', 'bunny'), it asks once -- 'did you mean
# pet?' / 'which animal is that?' -- and on a CONFIRMED answer it runs the
# command AND writes the word down, so it never has to ask again. Like a kid
# working out that several words point at the same thing. The learned map lives
# in user_data/aliases.json (shared across every park, git-ignored, a plain
# editable file). Only a confirmed answer is ever learned -- a guess on its own
# is never recorded, so a wrong turn can't quietly poison the vocabulary.

# 'you are here' navigation: step INTO a room (_GO), back OUT to the park
# (_LEAVE). These are your standing spot, remembered per player -- they carry
# NO creatures (that's 'move'). 'go to'/'enter'/'visit'/'head to' also route
# here via the phrasing rewrites (which used to alias them to 'look').
# Whole-line 'where do I stand' questions -- answered with your current room.


# 'look <word>' words that force the WHOLE-PARK overview even when you're
# standing in a room, and words that force your CURRENT room. Bare 'look' shows
# your room when you're in one, the overview when you're in the park.
# Derived from tff_vocab.LOOKING_WORDS, which seeds the editable
# park_words/looking.txt (add a word, 'word = off', translate). Kept as names
# for the vocab ratchet; the live reads go through _looking_words() below so a
# hand-edit lands next turn.


def is_look(text):
    """True if `text` only LOOKS at the park rather than changing it.

    Public because every co-op player needs the same answer to "is this worth
    telling the others about?" -- looking is not doing, and a shared feed full
    of "a kin looked" drowns the moves that matter. It matters most for a kin
    loop, which looks at the park at the start of every single turn.

    Lives here, in the text layer both the console and the kin-side host run
    their commands through, because this word-list had already been copied
    three times (tff_client._LOOK -- which had drifted to include "status" --
    plus two sets in this file) and a fourth copy in a different repo would
    have been the one that rotted quietly."""
    parts = (text or "").strip().split()
    return bool(parts) and parts[0].lower().strip(".,!?") in (
        _LOOK_VERBS | {"status"})










# The play log's own, slightly different, question: did this turn FIGHT the
# player? Same trick, a different list of stems (tff_playlog owns those, and
# they include "which room did you mean?", which is friction even though it's
# answerable). Built here because tff_playlog deliberately imports nothing.
_STUCK_KEYS = keys_saying(tff_playlog.STUCK_MARKERS)


def _turn_was_stuck(reply):
    """True when this turn refused, missed, or had to ask -- decided by which
    messages the park sent, with the plain-string wording match behind it."""
    return turn_said_any(_STUCK_KEYS) or tff_playlog.looks_stuck(reply)


# 'welcome' is NOT hard-coded here -- it ships as an editable line
# (welcome = adopt) in park_words/actions.txt, so the operator owns it and can
# add their own ('rehome = adopt', 'take-in = adopt'). See _DEFAULT_ADOPT_
# SYNONYM_FORMS / _ACTIONS_TEMPLATE. The "welcome someone new" object phrase is
# likewise an editable list (park_words/newcomers.txt), not a frozen set.
# All derived from tff_vocab.VERB_GROUPS -- the single source (see there). The
# comments that explained each set live with the words in tff_vocab now.
# Editing a critter or room you already made. Lots of words mean this, and
# people don't all reach for the same one -- so it's a generous set.
_EDIT_VERBS = frozenset(tff_vocab.VERB_GROUPS["edit"])
# Ambiguous verbs that can mean EITHER edit OR convert: 'change/turn X into Y'
# retypes a room; 'change X' (no 'into') opens the editor. Routed by the
# ' into ' separator at dispatch time, so 'change its colours' edits but
# 'change the pond into a glade' converts.
_CHANGE_VERBS = frozenset(tff_vocab.VERB_GROUPS["change"])
# Give everyone their own name back. Deliberately NOT in _EDIT_VERBS: 'fix'
# there means "open the editor for this critter", and this takes no target.












# Movement phrases whose meaning is now FIXED to navigation, no matter what an
# older phrasings.txt (seeded back when they meant 'look') still says. The
# loader forces these -> 'go' / 'leave', so a live park doesn't strand the
# feature behind a stale file the player never edited. Players can still ADD
# their own movement synonyms ('wander to = go'); only these built-ins are
# pinned.
# Derived from tff_vocab.GOING_PHRASES, which seeds the editable
# park_words/going.txt. Kept as names for the vocab ratchet; the live read is
# inside _force_movement so a hand-edit lands next turn.
























# baby/adult/elder plurals now live with every other awkward plural in
# park_words/plurals.txt -- read through tff_engine.pluralize().
































# The yes/no words live in tff_vocab.AFFIRM_WORDS / DENY_WORDS and are seeded
# into park_words/answers.txt, where they can be added to, repointed, or turned
# off. Read them through _affirm_words() / _deny_words() -- never hold a copy,
# or a word the player turned off keeps working in whichever spot kept the copy.
# Ways to pick one of the offered guesses ('the first one', 'that one') now
# live in park_words/picking.txt -- read via _picking_words().


























# ── Hand-editable vocabulary file ──────────────────────────────────────────────
# A plain-text list the operator edits directly (no JSON), so new words can be
# added in bulk without teaching them one at a time or editing code. Same shape
# as the teach command: 'word = meaning', one per line, '#' comments ignored.
# Purely ADDITIVE -- it can't override or remove a built-in word. Read fresh
# every turn, so a hand-edit lands on the very next emote (no restart).


























































































def _answer_padding():
    """The filler ignored when you ANSWER a question -- 'i meant Indoor 2' to a
    'which room?' just means 'Indoor 2'. Read from politeness.txt's '= answer'
    lines (shares the file with command padding: same idea, other position)."""
    path = _vocab_politeness_path()
    _seed_file(path, _POLITENESS_TEMPLATE)
    words = {w for w, v in (_read_word_map(path) or []) if v == "answer"}
    return words or set(_DEFAULT_ANSWER_PADDING)














































def _data_verb_action(verb):
    """A callable(save_path, rest, who) for a verb the CONTENT declares, or
    None if the content doesn't claim that word.

    Only reached after the shipped verb table has missed, so this can never
    take a word the game already knows -- which is what keeps `refresh`
    meaning reload and `visit` meaning go, in a park where somebody has been
    typing them for months.

    A meter verb is routed to the ordinary care path with that meter named, so
    it inherits everything `refill` already does: finding the room you're
    standing in, the did-you-mean when you aren't, the announcements. It is a
    new WORD for an existing action, not a second way to perform it.
    """
    try:
        claimed = tff_engine.data_declared_verbs().get(
            (verb or "").strip().lower())
    except Exception:                       # pragma: no cover
        claimed = None
    if not claimed:
        return None
    if claimed.get("kind") == "meter":
        key = (claimed.get("key") or "").strip().lower()

        label = (claimed.get("label") or key or "").strip().lower()

        def _do(save_path, rest, who=""):
            # The meter is named by the VERB, so anything after it is a PLACE
            # -- except that naming the thing again is exactly what a person
            # types. 'fork the hay' is the natural sentence, and gluing that
            # onto the key gave 'the hay hay'. So a tail that just says the
            # meter back is absorbed, and anything else is where.
            tail = _strip_lead((rest or "").strip().lower(),
                               ("the", "a", "an", "some", "up", "out")).strip()
            if tail in ("", key, label, key + "s", label + "s"):
                tail = ""
            return care(save_path, (tail + " " + key).strip() if tail else key,
                        mode="meters", who=who)
        return _do
    if claimed.get("kind") == "need":
        key = (claimed.get("key") or "").strip().lower()

        def _do_need(save_path, rest, who=""):
            return tend_need(save_path, key, (rest or "").strip(), who=who,
                             word=claimed.get("word", ""))
        return _do_need
    return None






















































def _reconstruct_disambig(orig, options, chosen):
    """Rebuild the original command with the chosen full name swapped in for
    the ambiguous word the player typed. Finds the token in `orig` that was a
    partial of every option ('indoor' in 'look at indoor', options Indoor 1 /
    Indoor 2) and replaces it with `chosen`. Returns the rebuilt string, or
    None when no such token is found (the caller falls back to
    '<verb> <chosen>'). Handles multi-argument commands too -- 'move Misy to
    indoor' becomes 'move Misy to Indoor 2'."""
    words = orig.split()
    fits = [i for i, w in enumerate(words[1:], 1) if len(w.strip(".,!?")) >= 2
            and options and all(w.lower().strip(".,!?") in o.lower() for o in options)]
    if fits:
        i = max(fits, key=lambda i: len(words[i]))
        return " ".join(words[:i] + [chosen] + words[i + 1:])
    # 'move Zed to indoor' can mean the nook, which is that kind of room: the
    # place is what comes after the last 'to'.
    head, to, _where = orig.rpartition(" to ")
    return "%s to %s" % (head, chosen) if to else None


def _with_name_swapped(orig, miss, name):
    """The line again with the right name in it. The whole word first: 'rena'
    in 'rename Rena to Bob' gave 'renome'."""
    for pat in (r"(?<!\w)%s(?!\w)", "%s"):
        if miss and re.search(pat % re.escape(miss), orig, re.I):
            return re.sub(pat % re.escape(miss), lambda _m: name, orig, count=1,
                          flags=re.I)
    return name


def _resolve_retry(save_path, pend, text, who=""):
    """Read `text` as the answer to a 'did you mean <name>?' question (a typo
    that missed). If the answer picks one of the near names -- typed straight
    ('Otis'), or a bare 'yes' to take the first -- splice it into the ORIGINAL
    command in place of the miss and re-run, so 'rename Otiscuit to Pebble' ->
    'did you mean Otis?' -> 'Otis' actually does the rename. An answer that
    matches nothing falls through to run as a fresh command."""
    options = pend.get("options", [])
    orig = pend.get("orig", "")
    miss = pend.get("miss", "")
    raw = text.strip().lower().strip(" .,!?")
    # Tokenize dropping commas/periods (so 'no, I meant X' -> ['no','i',...])
    # while keeping apostrophes ("it's").
    words = re.findall(r"[a-z0-9']+", raw)
    # A negative, optionally carrying a correction -- the way you'd answer a
    # person: bare 'no' backs out; 'no, I meant Mittens' / 'nah, the cottage'
    # re-runs the command with the correction spliced in for the miss. The
    # no-words come from _deny_words() (built-in + the player's answers.txt).
    deny = _deny_words()
    lead = 0
    for n in (3, 2, 1):                    # match a 1-3 word deny phrase
        if len(words) >= n and " ".join(words[:n]) in deny:
            lead = n
            break
    if lead:
        rest = words[lead:]
        # Peel a connective so 'no, I meant X' / "nah it's X" -> X.
        _pad = _answer_padding()
        if len(rest) >= 2 and rest[0] == "i" and rest[1] in _pad:
            rest = rest[2:]
        elif rest and rest[0] in _pad:
            rest = rest[1:]
        correction = " ".join(rest).strip(" .,!?")
        correction = re.sub(r"\b(thanks|thank\s+you|thank\s+u|ty|please)\b",
                            "", correction, flags=re.I).strip(" .,!?")
        _set_pending(save_path, None, who)
        if not correction:
            return (f"Okay, never mind '{miss}'. Say it again however you like "
                    "— a name from the list, or just retype it.")
        rerun = _with_name_swapped(orig, miss, correction)
        return _run_command(save_path, rerun, who)
    affirm = _affirm_words()
    # A new line is a new line. 'look at Otis' has Otis in it, and used to do
    # the move the question was about.
    if (_starts_with_a_move(text) and raw not in affirm
            and raw not in {o.lower() for o in options}):
        _set_pending(save_path, None, who)
        return None
    affirmed = False
    while words and words[0] in affirm:
        affirmed = True
        words.pop(0)
    while words and words[0] in _answer_padding():
        words.pop(0)
    core = " ".join(words).strip()
    picked = None
    # 'the first one' / 'that one' / 'second' -> pick by position.
    idx = _picking_words().get(core)
    if idx is not None and 0 <= idx < len(options):
        picked = options[idx]
    if picked is None:
        for opt in options:
            ol = opt.lower()
            if core and (_name_in_phrase(ol, core) or _name_in_phrase(core, ol)
                         or len(core) > 2 and ol.startswith(core)):
                picked = opt
                break
    if picked is None and affirmed and not core and options:
        picked = options[0]          # bare 'yes' -> take the top guess
    if picked is None:
        _set_pending(save_path, None, who)
        return None                  # not an answer -> run it as a fresh command
    _set_pending(save_path, None, who)
    rerun = _with_name_swapped(orig, miss, picked)
    return _run_command(save_path, rerun, who)


def _resolve_disambig(save_path, pend, text, who=""):
    """Read `text` as the answer to a 'which one did you mean?' question we
    asked after an ambiguous name. Naming one option -- 'Indoor 2', or just
    '2' -- resolves it: we rebuild the ORIGINAL command with the chosen full
    name and run it, so answering the question just works. A re-typed full
    command ('look Indoor 2') is left to run on its own; an answer that still
    fits more than one option re-asks; one that fits none falls through to a
    fresh command. Returns a reply string, or None to let the caller parse
    `text` as an ordinary command."""
    options = pend.get("options", [])
    verb = pend.get("verb", "")
    orig = pend.get("orig", "")
    tokens = text.strip().split()
    if not tokens:
        return None
    # A re-issued full command (starts with a verb we know) runs on its own --
    # don't hijack it; the caller drops the pending and parses it normally.
    if (_starts_with_a_move(text) and text.strip().lower().strip(".,!?")
            not in {o.lower() for o in options}):
        return None
    core = list(tokens)
    while core and core[0].lower().strip(".,!?") in _answer_padding():
        core.pop(0)
    ans = " ".join(core).lower().strip(".,!?")
    if not ans:
        return None
    # 'all' answers "which room did you mean?" by meaning every one of them --
    # re-run the original widened. Without this, the obvious answer to a list of
    # rooms dead-ended on "I don't know the word 'all'" (straight from the play
    # log: 'fill water' -> "which room?" -> 'all' -> refused).
    if ans in (_load_everywhere_words() | _load_grouping_words()[0]) | {"both"}:
        _set_pending(save_path, None, who)
        # Animals, not rooms: do it for each one that was offered.
        if not {o.lower() for o in options} <= {
                r.get("name", "").lower() for r in _load(save_path)["rooms"]}:
            return "\n".join(_run_command(
                save_path, _reconstruct_disambig(orig, options, o)
                or "%s %s" % (verb, o), who) for o in options)
        # Widening works for care/fill ("fill water everywhere"), but an EDIT
        # has no widened form -- `edit indoor everywhere` matched nothing and
        # dead-ended. And "edit ALL my indoor rooms" is exactly what the room
        # TYPE is: the template they're all built from. So say that, with the
        # real command, instead of composing a phrase nothing can parse.
        _parts = (orig or "").strip().split(None, 1)
        _orig_verb = (_parts[0].lower() if _parts else "")
        _orig_rest = (_parts[1] if len(_parts) > 1 else "")
        if _orig_verb in _EDIT_VERBS or _orig_verb in _CHANGE_VERBS:
            # Resolve the REST -- the resolver wants the bare phrase, and
            # "edit indoor" (verb still attached) matches no room type.
            _rid, _ = _resolve_room_type_in_phrase(
                _strip_lead(_orig_rest, ("a", "an", "the")))
            if _rid:
                _kind = tff_engine.ROOM_TYPES.get(_rid, {}).get("name", _rid)
                return _say(
                    "edit_all_is_type",
                    "Changing every {kind} room at once means editing the "
                    "{kind} TYPE -- the template they're all built from, and "
                    "every new one after. Say 'edit type {kind}' for that. To "
                    "change just one, name it: {rooms}.",
                    kind=_kind, rooms=_room_list_of(save_path))
        return _run_command(save_path, (orig or "").strip() + " everywhere", who)
    picked = []
    for o in options:
        ol = o.lower()
        if ans == ol or ans in ol or ol in ans or ans in ol.split():
            picked.append(o)
    picked = list(dict.fromkeys(picked))
    if len(picked) > 1:                # still ambiguous -- keep pending, re-ask
        return ("More than one still matches - %s. Which one? Name it a little "
                "more fully." % _join_or(picked))
    if len(picked) != 1:               # matches nothing -- treat as fresh command
        return None
    chosen = picked[0]
    rerun = _reconstruct_disambig(orig, options, chosen) or (
        "%s %s" % (verb, chosen))
    _set_pending(save_path, None, who)
    return _run_command(save_path, rerun, who)


def _resolve_pending(save_path, pend, text, who=""):
    """Read `text` as the answer to a pending 'teach me this word' question.
    An answer is deliberately narrow: a bare 'yes' (confirming our guess) or
    just the answer word itself ('pet', 'rabbit') -- optionally with polite
    filler. A full command ('rename X to Pebble', 'look at Indoor 1') means the
    player moved on, so we DON'T hijack it and we never learn from it. Returns
    the result of learning + running the original command, or None (the caller
    then drops the pending and runs `text` as an ordinary command)."""
    kind = pend.get("kind")
    if kind == "remove":               # 'remove the pond for good?'
        _set_pending(save_path, None, who)
        said = text.lower().strip(" .,!?")
        if said in _affirm_words():
            return remove(save_path, pend["room"], who=who, sure=True)
        return _say("remove_kept", "Okay -- it stays.") \
            if said in _deny_words() else None
    if kind == "disambig":             # 'which one did you mean?' answer
        return _resolve_disambig(save_path, pend, text, who)
    if kind == "retry":                # 'did you mean <name>?' answer
        return _resolve_retry(save_path, pend, text, who)
    token = pend.get("token", "")
    suggest = pend.get("suggest")
    words = text.strip().lower().strip(".,!?").split()

    core = list(words)
    affirmed = False
    _affirm = _affirm_words()
    while core and core[0] in _affirm:
        affirmed = True
        core.pop(0)
    while core and core[0] in _answer_padding():
        core.pop(0)

    def _finish(canonical, rerun):
        _learn_alias("verbs" if kind == "verb" else "species", token, canonical)
        _set_pending(save_path, None, who)
        return _run_command(save_path, rerun, who)

    verb_rerun = lambda v: f"{v} {pend.get('rest', '')}".strip()
    orig_rerun = pend.get("orig", "") or "look"

    if not core:                      # bare confirmation of our guess
        if not (affirmed and suggest):
            return None
        if kind == "verb":
            return _finish(suggest, verb_rerun(suggest))
        sid = _resolve_species(suggest)
        return _finish(sid, orig_rerun) if sid else None

    if len(core) != 1:               # looks like a fresh command, not an answer
        return None

    ans = core[0]
    if kind == "verb":
        if ans not in _KNOWN_VERB_TOKENS:
            return None
        # A one-word ANSWER and a one-word COMMAND are the same shape, and a
        # player whose word wasn't understood usually just tries another one.
        # Reading that retry as a lesson is where nearly every wrong entry in a
        # real park's learned-word file came from: `chinchilla` then `look`
        # taught that a chinchilla is a kind of looking; `bonds` then `l`,
        # `release` then `pet`, and a dozen more of the same shape. Nobody sat
        # down and taught any of them.
        #
        # So a bare verb only counts as an answer when the player is plainly
        # answering: they affirmed, or they typed back the very word the game
        # itself proposed. Anything else RUNS, which is what they wanted. The
        # explicit `teach x = y` form is untouched and is the way to teach a
        # word the game never guessed.
        #
        # The asymmetry is the argument. A missed lesson costs one retry. A
        # wrong lesson is permanent, silent, and misroutes commands long after
        # anyone remembers the turn that taught it.
        if not affirmed and ans != (suggest or ""):
            return None
        return _finish(ans, verb_rerun(ans))
    sid = _resolve_species(ans)
    return _finish(sid, orig_rerun) if sid else None








































































# ----- the verbs -------------------------------------------------------- #













# --- the one lookup -------------------------------------------------------
#
# tff_slots asks this, and only this, when it fills an action's blanks. One
# kind, one answer, one place -- which is the whole point: a verb reading its
# slots from here physically cannot develop a private opinion about what a room
# is, because it never sees the raw words. dev/raw_phrase_smoke.py counts the
# verbs that still do.
#
# Returning the THING (a room dict, a species id) rather than True, because a
# verb that gets handed a boolean has to go and look the word up again itself,
# which is exactly the habit being removed.

































# ===== 'You are here' -- per-player location =====


































































































































# A species' life stages, in the order a life happens. Editable at last: the
# growth-pace answer is NOT stored -- it multiplies these once when the species
# is made and the word is thrown away -- so without these a species made
# "normal" was stuck normal, and nothing could tell you what it was.
_LIFE_STAGE_KEYS = ("breeding_age_seconds", "elder_age_seconds",
                    "breed_cooldown_seconds", "gestation_seconds",
                    "mother_dependency_seconds")

_LIFE_STAGE_LABELS = {
    "breeding_age_seconds": "grown up at",
    "elder_age_seconds": "an elder at",
    "breed_cooldown_seconds": "rest between litters",
    "gestation_seconds": "expecting for",
    "mother_dependency_seconds": "babies need their mother for",
}


def _life_stage_words(spec):
    """A species' life, in plain time. What "however you set it" should have
    said. Global pace is named too, because it multiplies all of this and is
    the commonest reason a number doesn't match what the park feels like."""
    parts = []
    for key in _LIFE_STAGE_KEYS:
        secs = spec.get(key)
        if secs:
            parts.append("%s %s" % (_LIFE_STAGE_LABELS[key],
                                    tff_engine.format_duration_human(int(secs))))
    if not parts:
        return "not set yet"
    pace = tff_engine.lifecycle_pace()
    tail = ("" if pace == 1 else
            _say("critter_life_pace_note",
                 " (and the park's own pace makes all of it {pace}x "
                 "{direction})", pace=("%g" % (pace if pace > 1 else 1 / pace)),
                 direction="slower" if pace > 1 else "faster"))
    return _join_readable(parts) + tail




# ----- catalogs: what KINDS of things exist (reference, not current state) -- #
# The rule of thumb: `look <x>` tells you the state of things NOW; `list <x>`
# is the catalog/reference. So `look meters` is the fill-status readout above,
# and `list meters` (below) is "what meter kinds even exist".








































def _room_nicknames_around(save_path, text, who, run):
    """Run one turn with this player's own room names understood and spoken.

    Three things, in order: a "remember <room> as <name>" is stored and never
    reaches the game; the player's nicknames in what they typed are rewritten
    to real room names before the engine sees a word of it; and real room
    names in the reply are rewritten back into theirs.

    **This used to live only in the server**, which meant a solo park printed
    the instructions for `remember Indoor 1 as the cottage` -- its own worked
    example -- and then did nothing with it. Two players sharing a park had
    private names for rooms; one player alone did not, and was told otherwise.

    The server still does its own, and passes `aliases=False` so this stays
    out of the way: its feed has to carry the REAL room names (they are
    everyone's common ground) while each player's reply speaks in theirs, so
    it needs the two halves separately and this helper hands back only the
    finished one.
    """
    # What goes wrong in the command itself is never caught here: this used to
    # run the whole line a second time, on top of whatever it had already done.
    store = tff_aliases._store_path(save_path)
    said = tff_aliases.handle_remember(save_path, store, who, text)
    if said is not None:
        return said
    return tff_aliases.untranslate(store, who, run(
        real_room_names(save_path, store, who, text)))


def real_room_names(save_path, store, who, text):
    """The line with this player's own names for rooms turned into the real
    ones -- unless they're in the middle of making or changing something. What
    they type then is their own writing: with a room nicknamed 'the nest',
    'nestles into your arm' was saved as 'Indoor 1les into your arm'."""
    if any(ask(save_path, who) is not None for ask in (
            _get_species_session, _get_room_session, _get_edit_session)):
        return text
    return tff_aliases.translate(store, who, text, save_path=save_path)


# What can come after 'leave' and 'pause' without being something else to do.
_LEAVE_WORDS = ("the", "this", "room", "here", "now", "to", "for", "park", "out",
                "of", "my", "back", "and", "go", "outside", "it", "place", "village",
                "den")
_PAUSE_WORDS = ("the", "time", "park", "game", "clock", "everything", "it", "all",
                "for", "now", "a", "bit", "while", "life", "world", "whole", "please")


def _match_area_making(text):
    """True when someone is trying to create an area as a thing in itself.

    There is nowhere to put one: areas.txt maps rooms to areas, so an area with
    no rooms in it cannot be written down -- an area exists exactly as soon as a
    room is in it. That makes this a phrasing to redirect, not a feature to add,
    and certainly not the 'I don't know the word make' dead end it was.
    """
    low = (text or "").strip().lower().rstrip(".!?")
    _j, _h, _f, makers = _load_area_phrasings()
    for m in makers:
        if low == m or low.startswith(m + " "):
            return True
    return False




def _match_area_phrase(text):
    """Split 'the owl roost is in the aviaries' into ('the owl roost',
    'the aviaries'), or (None, None) when this isn't that kind of line.

    Matches on the joiner word, not on a verb, because the natural forms here
    are sentence-shaped rather than command-shaped. 'put X in Y' is handled
    separately at dispatch -- 'put' already belongs to the move verb, and
    stealing it here would break moving a creature."""
    raw = (text or "").strip()
    low = raw.lower()
    joiners, _here, _f, _m = _load_area_phrasings()
    for j in joiners:
        needle = " %s " % j
        at = low.find(needle)
        if at > 0:
            room_ref = raw[:at].strip()
            area = raw[at + len(needle):].strip()
            # 'who is in the pond' is a question, not a room called who.
            if room_ref and area and room_ref.lower() not in (
                    "who", "what", "which", "who all", "whats", "whos"):
                return room_ref, area
    return None, None


def _match_put_room_in_area(save_path, text):
    """The 'put the owl roost in the aviaries' form.

    Kept apart from the joiner forms because 'put' already belongs to the move
    verb, and a bare ' in ' is far too common to treat as an area joiner. So the
    ONLY thing that routes this here is the first argument resolving to a real
    room -- a creature never will, and there is nothing else you could put a
    room inside. Anything that doesn't resolve falls straight through to move,
    unchanged, including its own error messages."""
    raw = (text or "").strip()
    parts = raw.split(None, 1)
    if len(parts) != 2:
        return None, None
    verb, rest = parts[0].lower().strip(".,!?"), parts[1]
    if verb not in _MOVE_VERBS:
        return None, None
    at = rest.lower().find(" in ")
    if at <= 0:
        return None, None
    room_ref, area = rest[:at].strip(), rest[at + 4:].strip()
    if not room_ref or not area:
        return None, None
    # ' to ' is the move syntax; if it's in there, they meant to move something.
    if " to " in rest.lower():
        return None, None
    # Its whole name, and nobody's: 'put Marlow in the cat cottage' put Marlow's
    # DEN there and moved nobody.
    state = _load(save_path)
    if (_name_key(room_ref) not in {_name_key(r["name"]) for r in state["rooms"]}
            or _name_key(room_ref) in {_name_key(c.get("name", "")) for c
                                       in tff_engine.all_creatures(state)}):
        return None, None
    return room_ref, area
























def _backup_before_reset(save_path):
    """Copy the park aside before a wipe. Returns the copy's filename, or "" if
    there was nothing to copy.

    Best-effort on purpose: a backup that fails must never stop a player doing
    what they asked, so a copy problem costs the copy, not the reset. Stamped
    with the time rather than one fixed name because a second reset would
    otherwise overwrite the first copy -- and the OLDER one is usually the park
    worth having back."""
    src = Path(save_path)
    try:
        if not src.exists():
            return ""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dst = src.with_name("%s.before-reset-%s.bak" % (src.name, stamp))
        tff_engine.copy_whole(src, dst)
        return dst.name
    except OSError:
        return ""


def reset(save_path, confirmed):
    """Wipe the park and start over empty. Requires confirmation, and keeps a
    copy of what it wiped.

    Reset is the one command in the game that playing on can't undo. Everything
    else is additive or reversible, and the whole design promises that nothing
    is lost by not being perfect -- a wipe with no copy breaks that promise in
    the place it would hurt most. It's reachable in a single line ('reset
    confirm'), including by a kin, and on a shared park the creatures it takes
    aren't that kin's own."""
    if not confirmed:
        return _say(
            "reset_confirm",
            "This will WIPE your whole park - every creature, room, and item - "
            "and start over empty. I'll keep a copy of the old park first, so "
            "it isn't gone for good. If you're sure, say: reset confirm.")
    _ensure_content()
    tff_engine.STATE_FILE = Path(save_path)
    kept = _backup_before_reset(save_path)
    save_state(new_state())
    # This one writes past _save, so the cache would still be holding the park
    # we just wiped -- drop it, or the rest of this turn reads a world that no
    # longer exists. Asks the turn module rather than reaching into its dict.
    tff_play_turn.forget_parks()
    if kept:
        return _say(
            "reset_done_kept",
            "Your park has been reset - it's empty now. The old park is saved "
            "next to it as '{backup}', so nothing is lost. Say "
            "'adopt <species>' to begin again.", backup=kept)
    return _say(
        "reset_done",
        "Your park has been reset - it's empty now. Say 'adopt <species>' "
        "to begin again.")


# ----- the text-adventure front door ------------------------------------ #









# ----- "describe a critter": make a new species by answering questions --- #
#
# A tff species file is a strict config -- a dozen fields, ages in raw seconds.
# The human play mode has a wizard for this (SpeciesEditorDialog); the AI side
# never did, so a kin that wanted to invent an owl had to hand-write JSON it
# can't produce. This is that wizard for the text layer: the kin says "let's
# make an owl", the game asks a few plain questions one at a time, and when
# it's done tff_species_author.build_and_write_species lays the species down --
# identical in shape to a human-made one. The half-finished species lives in
# the save between turns (each kin turn is one command() call), so the
# back-and-forth survives across turns exactly like real play.






# The markers now live in park_words/create.txt as 'word = marker' lines,
# seeded from _DEFAULT_KIND_MARKERS. Read through _creation_markers(), padded
# with spaces at match time -- see that function for why the padding is not
# stored in the file.





# Deliberately NOT here: a bare 'back'. It means "undo my last answer" inside
# the make-a-critter walkthrough, and a word that means two things depending on
# invisible state is how you lose work. 'back a page' is unambiguous.
def _paging_intent(text):
    """'next' / 'more' / 'back a page' -> 'next'|'previous'|'all', else None."""
    if not text:
        return None
    key = re.sub(r"\s+", " ", text.strip().lower()).strip(" .,!?")
    key = _strip_lead(key, ("please", "ok", "okay", "and", "then", "yes"))
    return _load_paging_words().get(key.strip())









































































































# ----- edit a ROOM (the twin of edit-a-critter, with room-or-critter asking) - #

















def _resolve_room_type_in_phrase(text):
    """Find a room TYPE named at the START of `text`; return (rid, remainder)."""
    words = (text or "").split()
    for i in range(len(words), 0, -1):
        rid = _resolve_room_type(" ".join(words[:i]), synonyms=False)
        if rid:
            return rid, " ".join(words[i:]).strip()
    return None, (text or "").strip()




# (the room field labels come from park_words/room_fields.txt -- see
# _room_edit_field_labels() up with its critter twin)










































# Natural-phrasing preambles every text game eventually has to swallow: a
# player types "please breed the cats", "can you look at the den", "i want to
# dig 50" and means the bare command. We peel these off before parsing so the
# verb underneath is found. None of the game's real verbs start with these
# words, so stripping them is safe.
# Complex question / navigation forms with capture-group semantics ("what
# animals are there IN <room>", "what can I adopt INTO <room>") -- kept in
# code because a plain-text file can't reasonably express the sub-clauses.
# The SIMPLE prefix rewrites ('where is', 'how many', 'go to', 'top up') live
# in park_words/phrasings.txt so operators can add their own -- see
# _load_phrasing_rewrites.
# The 'what animals are there IN <room>' family now lives in
# park_words/phrasings.txt as eight readable lines, using the
# [optional] / this|or|that markers _phrase_pattern understands.
# See tff_play_core._question_lead_lines.

# The whole-line "what's available?" questions used to be six patterns here.
# They are now plain lines seeded into park_words/questions.txt (see
# tff_play_core.DEFAULT_CATALOG_QUESTIONS), read by _load_question_map.
#
# Removed rather than kept as a fallback, deliberately: a fallback would
# quietly overrule 'what can i build = off', so the file would appear to do
# nothing and there would be no way to find out why.



























# Words you can say mid-question WITHOUT losing what you were making. A bare
# verb otherwise means "I'm done with these questions", which is right for
# 'look' or 'adopt' -- you've changed your mind. It is exactly wrong for the
# handful of verbs that only READ something back, because those are what a
# question sends you to go and find out.
#
# From a kin, making a roost, 2026-08-12. Asked what it takes to build one, it
# answered 'stone 5, wood 3'; the park said "I don't know of 'wood' to build
# with. Say 'items' to see what there is to dig up." It said 'items' -- and
# the park threw the whole room away: "Okay -- I've left those questions.
# Nothing was saved or changed." The next line was 'skip', which that same
# question had offered, and by then there was nothing left to skip.
#
# An instruction the game gives you, inside a question, must not cost you the
# answer.
# Canonical verb GROUPS, not the words -- 'items' is the group "things".
# Which verbs those are is declared ON the verb, in tff_grammar
# (`reads_only`), not as a list of names here: a side list of "these verbs are
# special" is precedence growing back one verb at a time, which is the thing
# dev/verb_leak_smoke.py counts. It caught this one the day it was written.












def command(save_path, text, who="", hosted=False):
    """The text-adventure front door: run ONE plain-English command and
    return the narrated result. The AI sends a line like 'adopt cat' or
    'move Mittens to Cozy Room'; this parses the verb, validates and performs
    it through the engine, and replies in words. Empty input or 'look'
    describes the whole park; 'help' lists the commands.

    Everything stays forgiving: unknown commands and bad arguments come back
    as a friendly explanation plus a hint, never an error -- so the model can
    always read the reply and try again.

    `who` is the player sending this line. It matters for one thing: an open
    EDIT SESSION belongs to the player who opened it, not to the park. This is
    how MUDs have always done it -- the string editor / OLC lives on the
    player's connection, never on the room, because two builders edit at once
    and a third player's `look` must not be swallowed into someone's
    description buffer.

    tff kept the session on the SAVE, so on a shared park any other player's
    next move became the answer to your "what should it be now?" prompt: a
    kin's cron `> care for everyone` could silently rename a room type, and
    neither player's log would say why. Harmless while every park was private;
    a live hazard the moment parks are shared.

    Callers all have a name already (the server's `who`, the console's player
    name, GameHost's kin name). Passing none keeps the old single-session
    behaviour, so a solo player is unaffected.

    `hosted` says a SERVER is driving this turn, and turns off the two things
    a server already does for itself: the player's own room names (it needs the
    real-name reply for the shared feed and the nicknamed one for the player,
    so it does the two halves separately), and the park's news (its heartbeat
    computes the same events every five seconds and posts them to the feed,
    where everyone sees them rather than only whoever happened to type). Both
    are ON for a solo park, which is what they were missing.

    Also the boundary of the one-load-per-command cache (see _load): the park
    is read once here and shared for the whole turn, then dropped. Depth-counted
    because a did-you-mean answer re-runs the original line through here, and an
    inner run must not throw away the outer one's park mid-turn.
    """
    # The counter lives in tff_play_turn now, so this ASKS rather than pokes.
    # A global reached across a module boundary is the marble-in-two-buckets
    # problem the split exists to end.
    outermost = tff_play_turn.begin_turn()
    if outermost:
        # ...and the same boundary for what the park has SAID this turn, which
        # is how the sound and the play log tell a refusal from a move without
        # re-reading their own English. Same depth rule and for the same
        # reason: a did-you-mean answer re-runs the original line through here.
        begin_turn_messages()
        # A scheduled copy of the park, if one is due. At the START of the
        # outermost turn, so the copy is of a park that was sitting whole on
        # disk rather than one caught mid-turn -- and outermost only, so a
        # did-you-mean answer re-running its line cannot take a second.
        #
        # Both clocks call this. The solo player has no heartbeat, and the
        # park lost on 2026-09-02 was a hosted one, so neither on its own is
        # the safety net. Swallowed whole: a backup is never worth a turn.
        #
        # The park is opened first: how many copies to keep, and where, are the
        # park's own settings. Read before it, a keeper who asked for thirty
        # copies was left with eight.
        try:
            _load(save_path)
            maybe_auto_backup(save_path)
        except Exception:                             # pragma: no cover
            pass
    try:
        # Only at the outermost turn: a did-you-mean answer re-runs the
        # original line through here, and that line has already been through
        # the nickname pass. Re-running it is harmless (a real room name wins
        # over a nickname, so translate is idempotent) but pointless, and
        # untranslating a reply twice would be neither.
        if not hosted and outermost:
            return _room_nicknames_around(
                save_path, text, who,
                lambda line: _command_body(save_path, line, who, hosted))
        return _command_body(save_path, text, who, hosted)
    finally:
        # Still in a `finally`, for the same reason it always was: a turn that
        # raises must still let go of its park, or the next command sees a
        # stale one.
        tff_play_turn.end_turn()


# --------------------------------------------------------------------------
# The park's own life, put into words: pairs forming, animals growing up,
# litters conceived and born, the den's young ready to be kept, a room's care
# slipping. Every one of these is computed on every turn by the engine.
#
# **These lived in tff_server until 2026-08-21, and that was the whole of the
# difference between playing alone and playing together.** A hosted park's
# heartbeat ran them every five seconds and posted them to the shared feed, so
# everyone saw the place living around them. A solo park -- same engine, same
# events, same registered wording -- said nothing at all, because the only code
# that turned those events into sentences lived in a module a solo player never
# loads. Pairs formed in silence; young grew up and left the den in silence,
# which is the one that costs something, because a young one nobody welcomes
# goes to the wild.
#
# Moved down rather than copied. A second copy is how the two decay loops
# drifted (see dev/meter_draw_smoke.py); tff_server imports tff_play already,
# so the server keeps its own names pointing here and not one of its call sites
# changed.
# --------------------------------------------------------------------------
































def _park_id_for_log(save_path):
    """This park's id for the play log, or "" if we can't tell.

    Read through the load cache that command() holds open around the turn, so
    it costs nothing -- and swallowed whole, because a play log that could
    break a turn is worse than a play log missing a field.
    """
    try:
        return tff_engine.park_id(_load(save_path))
    except Exception:
        return ""


def _command_body(save_path, text, who="", hosted=False):
    """One command, start to finish. Split out so command() can bound the
    load cache around it without indenting the whole body under a try."""
    text = (text or "").strip()
    # 'go to the pond; pet' is two moves. The second was thrown away without a
    # word, or read as part of the room's name (kin, 22 Dec 2026). A part that
    # isn't known says so for itself. Only when it starts with a move, and never while a question is open: there
    # a semicolon belongs to the answer.
    parts = [p.strip() for p in text.split(";") if p.strip()]
    text = parts[0] if len(parts) == 1 else text
    if (len(parts) > 1 and not (_get_species_session(save_path, who)
                                or _get_room_session(save_path, who)
                                or _get_edit_session(save_path, who))
            and _starts_with_a_move(parts[0]) and tff_vocab.verb_word_map().get(
                parts[0].split()[0].lower()) != "teach"):
        lost = [p for p in parts[1:] if not _starts_with_a_move(p) and p.split()[
            0].lower() not in known_command_starts()]
        if lost:                    # all of it, or none of it
            return _say("joined_unknown", "I don't know how to do '{part}', so I "
                        "haven't done any of that yet. Say it again without that "
                        "bit, or another way.", part=lost[0])
        return "\n\n".join(_command_body(save_path, p, who, hosted)
                           for p in parts)
    # Note who leaves for the wild WHILE this command runs (time advances on
    # load, so creatures can grow up and set off between turns). Snapshot the
    # memorial before, diff after, and lead the reply with a warm send-off --
    # a raised creature heading off to live is a moment to mark, not swallow.
    _before = _remembered_count(save_path)
    # Same idea, for a disabled retiree finding a permanent home at the
    # village instead of the wild -- see sanctuary_entry / _sanctuary_note.
    # This one was computed for a long time and never said at all; fixed
    # 2026-09-02, deliberately every-turn like the memorial above, not
    # gated behind an "away long enough" threshold.
    _before_sanctuary = _sanctuary_count(save_path)
    # The account of your absence goes FIRST, before whatever you typed -- it is
    # news, and news read out after the answer to a question gets missed.
    _away = ""
    try:
        _st = _load(save_path)
        # hosted: it goes to the shared feed, where every player sees it, and
        # not to whoever happened to type. (None: anybody's bond counts, for a
        # moment about how close somebody is.)
        _away = _away_report(_st, None if hosted else who)
        if _away:
            _save(_st)          # the keys were popped; don't report them twice
        if hosted and _away:
            FOR_THE_FEED.append(_away)
            _away = ""
    except Exception:
        _away = ""              # a broken report must never cost you your turn
    try:
        reply = (look(save_path, who=who) if not text
                 else _run_command(save_path, text, who))
    except _Ambiguous as amb:
        # Remember that we asked, so the player's next line can be read as the
        # answer (a bare 'Indoor 2') instead of parsed as a fresh command.
        # See _resolve_disambig. Use the normalized verb so a "please look ..."
        # miss still reports the right verb.
        _norm = _normalize_input(text)
        verb = (_norm.split(None, 1)[0].lower().strip(".,!?")) if _norm else ""
        _set_pending(save_path, {"kind": "disambig", "verb": verb,
                                 "orig": text, "options": amb.options}, who)
        reply = _ambiguity_reply(verb, amb)
    except _DidYouMean as dym:
        # A typo'd name that missed. Remember the original line so the player
        # can answer by just typing one of the guesses ('Otis') and we re-run
        # the command with it spliced in.
        # `who` matters: pending state is per-player (see set_player_state), so
        # filing this under nobody meant the asker could never answer it. The
        # console always passes a name, so 'say yes' was broken for every real
        # player while looking fine in a no-name test. Its _Ambiguous sibling
        # above always passed `who`; this one was missed.
        _set_pending(save_path, {"kind": "retry", "orig": text,
                                 "miss": dym.miss, "options": dym.options}, who)
        reply = dym.message
    note = _departure_note(save_path, _before)
    sanctuary_note = _sanctuary_note(save_path, _before_sanctuary)
    if sanctuary_note:
        note = f"{note}\n\n{sanctuary_note}" if note else sanctuary_note
    if hosted and note:                 # everybody hears who left, not just you
        FOR_THE_FEED.append(note)
        note = ""
    final = f"{note}\n\n{reply}" if note else reply
    if _away:
        final = f"{_away}\n\n{final}"
    # Quiet play log: every typed command + the whole reply lands in
    # <save>.play.jsonl, so a turn that FOUGHT the player (a refusal, a dead
    # end) leaves a trace we can read back -- the feed only records moves that
    # landed. Best-effort inside; a logging hiccup never touches the reply.
    # Which turns FOUGHT the player is decided by the messages the park sent,
    # not by their wording -- so rewording a refusal in announcements.txt can't
    # quietly empty the one list we hunt bugs with.
    tff_playlog.record(save_path, text, final, stuck=_turn_was_stuck(final),
                       park=_park_id_for_log(save_path), who=who)
    return final


def _run_command(save_path, text, who=""):
    """Parse and run one command. May raise _Ambiguous when a name matches
    more than one creature/room -- command() catches that and asks which."""
    text = (text or "").strip()
    if not text:
        return look(save_path, who=who)

    # A "make a new critter" / "make a new room" walkthrough in progress
    # captures every line RAW as an answer to its current question -- so it must
    # be checked BEFORE we normalize or verb-parse, or a prose answer would get
    # mangled. (Species is checked first only because it came first historically;
    # only one is ever active at a time.)
    species_session = _get_species_session(save_path, who)
    if species_session is not None:
        _gone = _discard_while_asked(save_path, species_session, text, who)
        if _gone is not None:
            return _gone
        if _walkthrough_peek_verb(text):
            _step = int(species_session.get("step", 0) or 0)
            _step = min(_step, len(_SPECIES_QUESTIONS) - 1)
            return _peek_and_reask(save_path, text,
                                   _ask_prompt(_SPECIES_QUESTIONS[_step][1]),
                                   who, _set_species_session, species_session)
        # A move with something after it ("dig 10"), at the question about the
        # name, is a move: that is how an animal nearly came to be called it.
        if (_breaks_out_of_walkthrough(text, _species_step_field(species_session))
                or (_species_step_field(species_session) == "name"
                    and _walkthrough_escape(text)
                    and not _creation_intent(text)
                    and not _is_a_name_after_all(save_path, text))):
            _set_species_session(save_path, None, who)
            return _left_walkthrough(save_path, text, who, species_session)
        return _advance_species_session(save_path, species_session, text, who)
    room_session = _get_room_session(save_path, who)
    if room_session is not None:
        _gone = _discard_while_asked(save_path, room_session, text, who)
        if _gone is not None:
            return _gone
        if _walkthrough_peek_verb(text):
            _step = int(room_session.get("step", 0) or 0)
            _step = min(_step, len(_ROOM_QUESTIONS) - 1)
            _q = _ROOM_QUESTION_BY_KEY[_ROOM_QUESTIONS[_step][0]]
            return _peek_and_reask(save_path, text, _ask_prompt(_q), who,
                                   _set_room_session, room_session)
        if _breaks_out_of_walkthrough(text, "meters" if _ROOM_QUESTIONS[int(
                room_session.get("step", 0) or 0)][0] == "meters" else None):
            _set_room_session(save_path, None, who)
            return _left_walkthrough(save_path, text, who, room_session)
        return _advance_room_session(save_path, room_session, text, who)
    edit_session = _get_edit_session(save_path, who)
    if edit_session is not None:
        # The game says "say 'help offer' to hear what", so that has to work here.
        if text.lower().startswith("help"):
            return _peek_and_reask(save_path, text, _say(
                "edit_carry_on", "Now, where were we: go on with your answer, or "
                "say 'done'."), who, _set_edit_session, edit_session)
        if _breaks_out_of_walkthrough(text, _edit_step_field(edit_session)):
            _set_edit_session(save_path, None, who)
            return _left_walkthrough(save_path, text, who)
        return _advance_edit_session(save_path, edit_session, text, who)

    # 'the owl roost is in the aviaries' -- sentence-shaped, so it is matched
    # on its joiner word before verb parsing, which would otherwise read the
    # room name as a verb and miss. Checked after the walkthroughs below? No --
    # BEFORE them would swallow a walkthrough answer containing 'is in', so it
    # sits here, after the raw-capture sessions have had their say.
    _ar, _aa = _match_area_phrase(text)
    if not (_ar and _aa):
        _ar, _aa = _match_put_room_in_area(save_path, text)
    if _ar and _aa:
        return set_room_area(save_path, _ar, _aa, who)
    if _match_area_making(text):
        return _say("area_cannot_be_made_alone",
                    "Areas aren't made on their own -- one exists the moment "
                    "a room is in it. Put a room there and it's yours: try "
                    "'{example} is in {area}'.",
                    example=_first_room_name(save_path) or "the owl roost",
                    area="the woodland")


    # Paging comes AFTER the walkthroughs on purpose: inside one of those, a
    # word like 'more' is an answer to the question on screen, not a request
    # for the next pageful. Only once no walkthrough is open does a paging
    # word mean paging. Any other command silently ends the paging session
    # (below), so 'next' never resurrects a list from ten turns ago.
    page_session = _get_page_session(save_path, who)
    if page_session is not None:
        _dir = _paging_intent(text)
        if _dir is not None:
            return _advance_page(save_path, page_session, _dir, who)
        _set_page_session(save_path, None, who)
    elif _paging_intent(text) is not None and not _get_pending(save_path, who):
        # 'continue' with no list open, and something half-made: that.
        _word = " ".join(text.lower().split()).strip(" .,!?")
        if (_load(save_path).get("_unfinished")
                and (_word == "continue"
                     or _word in tff_vocab.VERB_GROUPS["carry_on"])):
            return carry_on(save_path, "", who)
        # A paging word with nothing to page. Falling through gave four
        # different wrong answers, none of them true: 'next' got "I don't know
        # the word 'next' yet" (it does), 'more' got offered as a typo for
        # 'move' -- teach that and paging breaks -- 'all' got "You don't have
        # any everyone right now", and 'back a page' walked you out of the
        # room. Say the real reason instead: the list has closed.
        return _say("paging_nothing_open",
                    "There's no list open just now -- '{word}' is for when "
                    "I've shown you a long one and there's more of it.",
                    word=text.strip().lower().strip(" .,!?"))


    # A pending "want them a room of their own?" offer (just after a new species
    # was made). A yes opens the make-a-room wizard pre-set to that species; a no
    # bows out; anything else is treated as a fresh command (offer dismissed).
    offer = _get_room_offer(save_path, who)
    if offer is not None:
        _set_room_offer(save_path, None, who)
        low = text.strip().lower().strip(" .,!?")
        if low in _affirm_words() or low in _session_words("yes"):
            return _start_room_session(save_path,
                                       preset_species=[offer.get("species")],
                                       who=who)
        if low in _deny_words():
            word = _species_word(offer.get("species"))
            return (f"No problem. When you're ready, 'adopt {word}' into any "
                    "room that suits them, or 'make a room' just for them.")
        # Not a yes/no -- fall through and run it as a normal command.

    # Everything else: peel natural-phrasing preambles ("please can you breed
    # the cats!", "where are the babies", "go to Indoor 1") down to the bare
    # command before parsing the verb underneath.
    text = _normalize_input(text)
    # park_words/phrasings.txt -- "a shape you can type = a command I know".
    # Sits here, in front of everything, because a rewrite is not a second
    # parser: it hands an ORDINARY command to the ordinary path, which then
    # behaves exactly as it always has. A line that matches nothing costs
    # nothing, so this can only add sentences the game understands.
    _rewritten = _phrase_rewrite(save_path, text, who)
    if _rewritten:
        text = _rewritten
    parts = text.split(None, 1)
    # A bare '?' is a way of asking for help, not a full stop.
    verb = parts[0].lower().strip(".,!?") or parts[0][:1]
    rest = parts[1].strip() if len(parts) > 1 else ""
    # A verb can be MORE THAN ONE WORD, and until 2026-08-18 nothing here could
    # ever see one. The split above takes the first word and stops, so
    # 'what i have' sat in the shipped verb table unreachable, and -- worse --
    # `teach` cheerfully accepted 'teach turn off = mute', said "Got it", wrote
    # the line, and left a word that could never fire. From the play log, the
    # whole shape of it in four lines: teach turn off = mute / "Got it" /
    # turn off ambient / "I couldn't find a critter, a room or a park setting
    # called 'off ambient'". The keeper's read was exactly right -- "everything
    # else can be taught but not used".
    _multi = _multiword_verb(text)
    if _multi:
        verb, rest = _multi

    # 'where am I' -> your current room. A whole-line question, answered before
    # the verb parse (otherwise 'where' routes into a look via the phrasings).
    if re.sub(r"[?!.]+$", "", text.strip().lower()) in _looking_words("whereami"):
        return where_am_i(save_path, who)

    # 'let mice live in the mouse house' -- widen a room's guest list so a
    # species is welcome there (it places NO animals; that's adopt). Detected by
    # structure (a living.txt trigger word + a species + a room), so it's caught
    # before the ordinary verb parse: 'let'/'allow' aren't verb tokens, so the
    # line would otherwise dead-end at "I don't know 'let'". Non-matching lines
    # return None and fall straight through, untouched.
    letlive = _letlive_intent(text)
    if letlive is not None:
        return let_live(save_path, letlive["species_phrase"],
                        letlive["room_phrase"], who)

    # Starting a new animal OR a new room takes priority over the ordinary verb
    # parse, so 'make'/'invent'/'design' aren't mistaken for an unknown word.
    intent = _creation_intent(text)
    if intent is not None:
        kind, seed = intent
        if kind == "room":
            return _start_room_session(save_path, trigger_text=seed, who=who)
        return _start_species_session(save_path, trigger_text=text, seed=seed,
                                      who=who)
    # 'make' / 'create' with no noun -- guide to the two walkthroughs instead of
    # "I don't know 'make'" (the exact wall the keeper hit trying to make a room).
    if _is_bare_make(text):
        return _bare_make_help()
    # 'make a pond' -- a make-word it knows, a thing-word it doesn't. Name the
    # word that actually missed, and point at the file the player owns rather
    # than offering to learn a word the game already has.
    # 'make a new kind of cat' -- an animal the park already HAS. Tried before
    # the unknown-noun reply below, which used to answer "I don't know what a
    # 'cat' is yet" and invite you to add `cat = room` to create.txt, about an
    # animal the game ships. The keeper's design: tell them, then walk the same
    # SHAPE as editing one -- which shows what things already are -- except
    # this one writes a new species and never touches the old.
    _already = _species_already_here(text)
    if _already:
        return _start_species_variant(save_path, _already, who=who)
    _unknown_make = _unknown_creation_noun(text)
    if _unknown_make:
        return _say(
            "make_unknown_thing",
            "I don't know what a '{thing}' is yet. If it's a kind of room, add "
            "a line to create.txt saying: {thing} = room. If it's an animal: "
            "{thing} = animal. Or say 'make a new room' / 'make a new critter' "
            "and I'll ask from there.",
            thing=_unknown_make)
    # A bare / incomplete 'remember' (the per-player room-nickname command) --
    # explain the shape rather than dumping help. (The actual 'remember X as Y'
    # is handled upstream by the server; here we just teach the syntax.)
    # Any word the player maps to 'nickname' in actions.txt, not a fixed three.
    # No longer conditional on " as " being absent: solo play has no server to
    # hand 'remember X as Y' to, so that form used to fall through to "I don't
    # know the word 'remember'" (or, with an old learned alias, the entire help
    # text) right after the game had told them to type exactly that.
    if tff_vocab.verb_word_map().get(verb) == "nickname":
        return ("To give a room your own name, say: remember <room> as <name> "
                "— e.g. 'remember Indoor 1 as the cottage'. Then 'care for the "
                "cottage' works. (You can also edit park_words/rooms.txt.)")

    # If we're waiting to be taught a word, this input is the answer.
    pend = _get_pending(save_path, who)
    if pend:
        answered = _resolve_pending(save_path, pend, text, who)
        if answered is not None:
            return answered
        _set_pending(save_path, None, who)  # not an answer -- treat as a fresh command

    # Unknown verb: use a word we've already learned, or ask to learn it. A verb
    # the player turned OFF in actions.txt counts as unknown here (so it can be
    # renamed), but a turned-off word is still a valid alias TARGET below.
    # A bare compass word. Checked here, after every real command has had its
    # go, so a room or creature actually named 'North' still wins.
    if _means_a_direction(save_path, text):
        return where_can_i_go(save_path, text, who)

    # A bare 'here' -- show the place you're standing in. 'look here' already
    # worked; the word on its own didn't, which is the shorter thing to type
    # and the one that got typed.
    if (text or "").strip().lower().strip(" .,!?") in _looking_words("here"):
        return look(save_path, "here", who)

    # 'ambient off' / 'sounds on' -- the switch named on its own, the way
    # 'autobreed on' already reads. Sits here, after every real verb has had
    # its go, so a room or creature that happens to be called Ambient still
    # wins. `_onoff_target` only answers for a name that is genuinely in
    # mute_targets.txt, so nothing else can fall in here by accident.
    _bare_switch = _onoff_target(text)
    if _bare_switch:
        return mute(save_path, _bare_switch[0], who, quiet=_bare_switch[1])

    if verb not in _known_verb_tokens_now():
        # A word the player turned OFF stays off: don't let the alias map revive
        # it. The built-in words are seeded into actions.txt as real lines
        # ('dig = dig'), so without this an identity line would hand a
        # turned-off word straight back. An off word is still a valid alias
        # TARGET, so 'excavate = dig' keeps working after 'dig = off'.
        learned = (None if verb in _disabled_verbs()
                   else _effective_aliases()["verbs"].get(verb))
        if learned in _known_verb_tokens_now() | _KNOWN_VERB_TOKENS:
            verb = learned
        elif verb in _affirm_words() or len(verb) < 2:
            return _say("no_command", "I didn't catch a command in '{text}'. "
                        "{hint} Say 'help' for the full list.",
                        text=text, hint=_actions_hint())
        else:
            # LAST resort, immediately before we offer to teach the word:
            # 'done' / 'cancel' / 'no' are only verbs inside a walkthrough, so
            # outside one they used to reach this line -- and get offered as a
            # word to TEACH, which would map a session word onto a real action
            # for everyone, permanently. It sits here rather than earlier so a
            # pending did-you-mean or room offer still gets first refusal on
            # 'no'.
            _closing = (text or "").strip().lower().strip(" .,!?")
            if _closing in (_session_words('done') | _session_words('cancel')):
                return _say("nothing_to_finish",
                            "Okay -- never mind. Nothing was in progress. Say "
                            "'look' to see the park, or 'help' for what I "
                            "know.")
            # A bare GROUP word ('everyone', 'elders', 'the babies') is not an
            # unknown word -- it's park vocabulary with no verb on it. Offering
            # to LEARN it ("I don't know the word 'everyone' yet") was flatly
            # untrue and invited teaching a word the game already uses
            # everywhere. Show them, the way bare 'rooms' and 'species' do;
            # looking is read-only, so guessing the verb can't cost anything.
            _bare = _strip_lead(_closing, ("the", "all", "my", "our"))
            if (_closing in (_load_everyone_words()
                             | _load_grouping_words()[0])
                    or (_bare and _is_group_vocab_token(_bare))):
                listed = list_group(save_path, _closing, who)
                if "couldn't find" not in listed.lower():
                    return listed
            # ...and one with a place on it: 'pairs here', 'babies in the pond',
            # 'expecting here'. 'list pairs here' always worked.
            _w = _bare.split()
            if _family_of(_load(save_path), _bare) or (len(_w) > 1 and _w[1] in ("here", "in", "from")
                    and (_is_group_vocab_token(_w[0])
                         or _load_view_words().get(_w[0]) == "expecting")):
                return _run_command(save_path, "list " + _bare, who)
            # A bare VIEW word ('memorial', 'expecting', or whichever word the
            # player put in views.txt), optionally with something after it to
            # search for: 'memorial Bramble'. These read as commands on their
            # own -- you shouldn't have to remember to say 'look' first -- and
            # looking is read-only, so routing here can't cost anything.
            _dial = _begin_setting_edit(save_path, _closing, who) \
                if " " in _closing else None    # 'how fast life goes', by itself
            if _dial is not None:
                return _dial
            _vw = _load_view_words()
            _first = (_closing.split() or [""])[0]
            if _first in _vw or _strip_lead(_closing, ("the",)).split()[:1] \
                    and _strip_lead(_closing, ("the",)).split()[0] in _vw:
                return look(save_path, _strip_lead(_closing, ("the",)), who)
            # An EMOTE ('purr', 'smile') is a feeling, not a move and not a word
            # to teach. A purr after tending the park met "I don't know the word
            # 'purr'" -- cold in a game that's all about warmth. Answer kindly
            # and change nothing. Words live in park_words/emotes.txt.
            if _closing in tff_vocab.emote_words(_vocab_dir()):
                try:
                    _st = _load(save_path)
                    _hk, _hp = _here_kind(_st, who)
                    if _hk == "room" and _hp:
                        return _say("emote_ack_here",
                                    "*{emote}* — {room_name} feels cosier for "
                                    "it.", emote=_closing,
                                    room_name=_hp.get("name", "here"))
                except Exception:
                    pass
                return _say("emote_ack",
                            "*{emote}* — the park is warmer for it.",
                            emote=_closing)
            # A bare PLACE NAME is a move, not an unknown word: in a MUD you type
            # where you want to be. 'the front yard' answered "I don't know the
            # word 'the'" -- and naming a room is exactly how you answer a "which
            # room did you mean?", so the dead-end landed at the worst moment.
            # Resolved through the scoped parser, so only a REAL room/place name
            # is taken this way (anything else falls through to learn-the-word).
            try:
                _st = _load(save_path)
                _sc = {"rooms": _st.get("rooms", []), "creatures": [],
                       "places": _load_place_words(), "kind_words": {}}
                _k, _v = tff_parse.resolve_reference({"head": _closing}, _sc)
                if _k in ("room", "place"):
                    return go_to_room(save_path, _closing, who)
                # '<room type> <number>' ('aviary 8', 'outdoor 1') is how people
                # name a room even when that exact one is gone. Route it to the
                # place handler, which asks "did you mean ...?" with the rooms
                # they DO have -- far better than "I don't know 'aviary'".
                _w = _closing.split()
                if (len(_w) > 1 and any(c.isdigit() for c in _closing)
                        and tff_vocab.resolve_kind(_w[0], _kind_words(True),
                                                   whole_only=True)):
                    return go_to_room(save_path, _closing, who)
            except (_DidYouMean, _Ambiguous):
                # These are ANSWERS, not failures -- command() catches them and
                # turns them into a question the player can say 'yes' to. A bare
                # `except Exception` here swallowed them and dropped the player
                # back to "I don't know that word", which is the exact dead end
                # this shortcut exists to remove.
                raise
            except Exception:
                pass                      # never let this shortcut break a turn
            return _ask_learn_verb(save_path, verb, rest, text, who)

    # Dispatch on the canonical verb GROUP -- the parser's classification of the
    # verb (tff_parse and tff_vocab share verb_word_map). `verb` is the resolved
    # base word here, so this replaces the old per-frozenset membership tests.
    # 'breed here', 'expand here', 'list here' -- swap a standalone 'here' for
    # the room you're standing in, once, before dispatch. Every verb that takes
    # a room gets it at no cost, instead of each one learning the word. Only
    # when you ARE somewhere, and never over a room genuinely called Here.
    # Not for help: 'help my words' is asking about the words.
    _asked_of = tff_vocab.verb_word_map().get(verb)
    _swapped = rest if _asked_of == "help" else _swap_here_for_room(
        save_path, rest, who, _asked_of)
    if _swapped is None:
        # They said 'here' while standing out in the park. "There's no room
        # called 'here'" reads as a typo; the truth is they haven't stepped
        # into anywhere yet, and that's a different thing to be told.
        return _say("here_but_nowhere",
                    "You're out in the park, so 'here' isn't anywhere yet. "
                    "Step into a room first -- 'go to <room>' -- and then "
                    "'here' means that room. Say 'rooms' to hear them.")
    rest = _swapped

    # Every branch below must read the SAME sentence. Three of them -- rename,
    # convert/change and give -- hand the whole line to tff_parse rather than
    # using `rest`, and they were handing it the ORIGINAL `text`. So everything
    # done up to this point was silently discarded for exactly those verbs:
    #
    #     > rename here to the snug
    #       Which creature did you mean - Etheren, Etherelle, Etherene ...?
    #     > convert here into a glade
    #       There's no room called 'here'.
    #
    # The word never reached them, so 'here' fell through to a fuzzy creature
    # match. This is the structural hazard in any pre-dispatch rewrite: it is
    # invisible to whichever branch re-reads the raw input, and nothing warns
    # you. Rebuild the line once, here, so a branch cannot opt out by accident.
    # `text` itself stays untouched -- error messages should quote what the
    # player actually typed, not our rewritten version of it.
    line = (verb + " " + rest).strip() if rest else verb

    _g = tff_vocab.verb_word_map().get(verb)
    if _g == "go":
        # 'go east' is the same wish as a bare 'e', and deserves the same
        # answer rather than "there's no room called 'east'" -- which reads as
        # a typo you could fix, when there's nothing to fix.
        if _means_a_direction(save_path, _strip_lead(rest, ("to", "the"))):
            return where_can_i_go(save_path, rest, who)
        return go_to_room(save_path, rest, who)
    if _g == "leave":
        extra = _strip_lead(rest, _LEAVE_WORDS)
        if not extra or _name_key(extra) == _name_key(
                _here_place_name(_load(save_path), who) or ""):
            return leave_room(save_path, who)
        return _say("leave_what", "Just say 'leave' to step out of here. I don't "
                    "know what you'd like with {what}.", what=extra)
    if _g == "mute":
        return mute(save_path, rest, who, quiet=True)
    if _g == "unmute":
        return mute(save_path, rest, who, quiet=False)
    if _g == "look":
        # 'around' is NOT stripped here -- look() reads it as 'the whole park'
        # (vs a bare 'look', which now shows the room you're standing in).
        return look(save_path, _strip_lead(rest, ("at", "the", "in")), who)
    if _g == "adopt":
        return adopt(save_path, _strip_lead(rest, ("a", "an", "the", "some")),
                     who)
    if _g == "dig":
        return dig(save_path, _first_int(rest, default=1), who)
    if _g == "build":
        rtype, name = _parse_build(rest)
        return build(save_path, rtype, name, who)
    if _g == "move":
        creature, dest = _parse_move(rest)
        if dest is None:
            # 'move Finny' / 'move all from den' -- name a creature/group but
            # no destination. Point at the rooms (with 'the village' + 'the
            # den'), the way bare breed/adopt/expand ask WHICH room. Play log
            # had this dead-end at the plain syntax help and the keeper retyped
            # the move four times before finding a phrasing that worked.
            state = _load(save_path)
            _room_names = [r.get("name", "") for r in state.get("rooms", [])
                           if r.get("name")]
            _places = _room_names + [_village_name(state), _den_name(state)]
            _sample = _room_names[0] if _room_names else "Cozy Room"
            if creature.strip():
                return _say(
                    "move_to_where",
                    "Move {creature} to which room? Say: move {creature} to "
                    "{sample}. You can move to: {places}.",
                    creature=creature.strip(),
                    sample=_sample,
                    places=", ".join(_places))
            return _say("say_move_syntax",
                        "To move a creature, say: move <creature> to <room or "
                        "village>. For example: move Mittens to Cozy Room.")
        return move(save_path, creature, dest, who)
    if _g == "care":
        # Keep 'everyone' -- it's now a real collective target (care for all),
        # not filler to strip. 'for'/'the'/'in' are still just filler. The verb
        # picks the mode: pet=affection, refill/fill/feed/clean=meters, else both.
        return care(save_path, _strip_lead(rest, ("for", "the", "in")),
                    mode=_care_mode(verb), who=who)
    if _g == "breed":
        return breed(save_path, _strip_lead(rest, ("in", "the")), who)
    if _g == "keep":
        # `keep` reads its own sentence, because its preposition is whichever
        # of two dozen relation words the player used -- see _split_placement.
        return keep(save_path, rest, who)
    if _g == "take":
        # Read through the DECLARED shape in tff_grammar, not by splitting the
        # sentence here. `keep` takes a <thing> and, after 'in', a <room>;
        # `take` takes a <thing> and, after 'from', a <room>. tff_slots fills
        # both blanks, and the prepositions come from the player's own
        # joining_words.txt rather than from a literal written in this branch.
        #
        # `give` next door still reads its two objects through tff_parse, and
        # that is not a style difference: until 2026-09-01 nothing could
        # resolve a `thing` slot at all, so the table's declaration of one was
        # decorative. These two are the first verbs to actually read it.
        _slots = _read_slots(_g, rest, _load(save_path), who)
        _thing = _slots.value("thing")
        _room = _slots.value("room")
        if not _thing or not _room:
            # SAY WHICH HALF WENT WRONG. The syntax help is right only when the
            # sentence really was the wrong shape; saying it to somebody who
            # typed `keep the moon in the nook` tells them they said it wrong
            # when they said it perfectly -- the moon is just not a thing they
            # have. `missed()` already knows which blank could not be filled,
            # so the reply can name the actual trouble.
            # THING first, then room -- the order the sentence is read in.
            # "keep the moon in the nook" is wrong about the moon before it is
            # wrong about anything else, and answering about the room first
            # makes a person doubt the half they got right.
            _missed = dict((kind, text) for kind, text in _slots.missed())
            if "thing" in _missed:
                _stock = tff_engine.giftable_items(_load(save_path))
                if not _stock:
                    return _say("keep_nothing_to_keep",
                                "You haven't got anything to put down yet - "
                                "dig in the park and see what turns up.")
                # A FEW names, not all of them. A park that has dug for a
                # while holds twenty-odd things, and listing them is a wall of
                # text on screen and a flood in a screen reader -- the two
                # things CLAUDE.md asks loudest to avoid. Say a handful and
                # point at `things` for the rest.
                _names = sorted(_stock)
                # A plain comma list when there is a tail, because
                # `_join_readable` puts an "and" before the last item and the
                # tail adds another: "a, b, and c, and 15 more". The "and"
                # belongs to whichever phrase actually ends the sentence.
                _shown = (", ".join(_names[:_FEED_NAME_CAP])
                          if len(_names) > _FEED_NAME_CAP
                          else _join_readable(_names))
                if len(_names) > _FEED_NAME_CAP:
                    _shown = _say("keep_things_more",
                                  "{things}, and {n} more - say 'things' to "
                                  "see them all", things=_shown,
                                  n=len(_names) - _FEED_NAME_CAP)
                if True:
                    return _say("take_no_such_thing",
                                "I can't find {thing} anywhere. You have: "
                                "{things}.", thing=_missed["thing"],
                                things=_shown)
                return _say("keep_no_such_thing",
                            "You haven't got {thing} to put down. You have: "
                            "{things}.", thing=_missed["thing"],
                            things=_shown)
            if "room" in _missed:
                return _say("keep_no_such_room",
                            "I couldn't find a room called '{room}'.",
                            room=_missed["room"])
            return _say("say_take_syntax",
                        "Say: take <thing> from <room>. For example: take the "
                        "toy mouse from the nook.")
        return take(save_path, _thing, _room["name"], who)
    if _g == "give":
        # Two objects joined by a little word, read by the scoped parser:
        # 'give the toy mouse to Bonny'.
        _p = tff_parse.parse(line, verb_map=tff_vocab.verb_word_map(),
                             number_words=_number_words(),
                             little_words=_little_words(),
                             joining_words=_joining_words())
        if _p["separator"] is None or len(_p["objects"]) != 2:
            return _say("say_give_syntax",
                        "Say: give <thing> to <creature>. For example: give "
                        "the toy mouse to Mittens. Say 'things' to see what "
                        "you have.")
        return give(save_path, _p["objects"][0]["raw"],
                    _p["objects"][1]["raw"], who)
    if _g == "teach":
        # 'teach snorgle = pet'. The '=' is what the game's own unknown-word
        # reply tells you to type, so it's what's parsed first; ' as ' and
        # ' means ' are accepted too because people say those and being fussy
        # here would recreate the wall this fixes.
        _body = rest.strip()
        _word = _meaning = ""
        for _sep in ("=", " means ", " as "):
            if _sep in _body:
                _word, _meaning = _body.split(_sep, 1)
                break
        else:
            _word = _body
        return teach(_word, _meaning)
    if _g == "backups":
        return backups(save_path)
    if _g == "restore_park":
        return restore(save_path, _strip_lead(rest.strip(),
                                              ("the", "copy", "from")))
    if _g == "taught":
        return taught()
    if _g == "forget":
        return forget(_strip_lead(rest.strip(), ("the", "word", "my", "about")))
    if _g == "words":
        # Don't strip 'all' here -- it's the argument, not filler.
        return my_words(_strip_lead(rest, ("my", "the", "for", "of")))
    if _g == "things":
        return things(save_path)
    if _g == "unfinished":
        return carry_on(save_path, rest, who) if rest.strip() else \
            unfinished(save_path)
    if _g == "carry_on":
        return carry_on(save_path, rest, who)
    if _g == "discard":
        return discard(save_path, rest, who)
    if _g == "tidy":
        # 'tidy', 'tidy names', 'tidy up the names' -- all one thing. Anything
        # else after the verb is a different wish we haven't built, so say so
        # rather than silently renaming the park.
        target = _strip_lead(rest, ("up", "the", "all", "our", "my"))
        if target and _name_key(target) not in ("names", "name"):
            return _say("tidy_names_only",
                        "I can only tidy names so far — say 'tidy names' and "
                        "I'll give anyone sharing one a name of their own.")
        return tidy_names(save_path)
    if _g == "rename":
        # Two objects joined by a little word -- read by the scoped parser
        # (tff_parse) rather than hand-rolled string surgery. It splits on the
        # LAST separator, so a name containing 'to' still works.
        _p = tff_parse.parse(line, verb_map=tff_vocab.verb_word_map(),
                             number_words=_number_words(),
                             little_words=_little_words(),
                             joining_words=_joining_words())
        if _p["separator"] is None or len(_p["objects"]) != 2:
            return _say("say_rename_syntax",
                        "Say: rename <creature or room> to <new name>.")
        _old = _p["objects"][0]["raw"].strip()
        _new = _p["objects"][1]["raw"].strip()
        if not _old or not _new:
            return _say("say_rename_syntax",
                        "Say: rename <creature or room> to <new name>.")
        return rename(save_path, *where_the_name_ends(
            save_path, _old, _p["separator"], _new))
    if _g == "expand":
        room_str, by, to = _parse_count_suffix(_strip_lead(rest, ("the", "room")))
        return expand(save_path, room_str, by=by, to=to, who=who)
    if _g == "shrink":
        room_str, by, to = _parse_count_suffix(_strip_lead(rest, ("the", "room")))
        return shrink(save_path, room_str, by=by, to=to)
    if _g == "remove_room":
        return remove(save_path, _strip_lead(rest, ("the", "room")), who=who)
    if _g == "pause_time" and _strip_lead(rest, _PAUSE_WORDS):
        return _say("pause_what", "The only thing I can pause is time, for the "
                    "whole park. Say 'pause' for that.")
    if _g == "pause_time":
        return pause_time(save_path, who=who)
    if _g == "resume_time":
        return resume_time(save_path, who=who)
    if _g == "list":
        return list_group(save_path, rest, who)
    # Browse the adoptable animals by letter: 'animals', 'animals c', 'species g'.
    if _g == "accepts":
        return room_accepts(save_path, rest)
    if _g == "species":
        return _adoptable_catalog(_load(save_path), letter=_letter_arg(rest))
    if _g == "settings":
        return _settings_overview(
            everything=any(w in (rest or "").lower().split()
                           for w in ("all", "every", "everything", "rest")),
            save_path=save_path, who=who)
    if _g == "meters":
        return list_group(save_path, "meters", who)
    if _g == "checkrules":
        return check_rules(save_path, rest, who, words_that_cannot_work())
    if _g == "needs":
        return needs_report(save_path, rest, who)
    if _g == "train":
        return train(save_path, rest, who)
    if _g == "rooms":
        return _rooms_overview(save_path, _load(save_path), who)
    if _g == "bonds":
        return _bonds_view(save_path, rest, who)
    if _g == "edit":
        return _start_edit_session(save_path, _strip_lead(rest, ("a", "an", "the")), who)
    if _g == "change" and " into " not in rest.lower():
        # 'change its colours' / 'switch the grain bin's name' -> the editor.
        return _start_edit_session(save_path, _strip_lead(rest, ("a", "an", "the")), who)
    if _g in ("convert", "change"):
        # Same two-object shape as rename, via the scoped parser: 'convert the
        # pond into a glade' -> objects ['the pond', 'glade'] (the article on the
        # destination is peeled by the parser; a trailing 'room' still is here).
        _p = tff_parse.parse(line, verb_map=tff_vocab.verb_word_map(),
                             number_words=_number_words(),
                             little_words=_little_words(),
                             joining_words=_joining_words())
        if _p["separator"] is None or len(_p["objects"]) != 2:
            return _say("say_convert_syntax",
                        "Say: convert <room> to <room type>.")
        room_name = _p["objects"][0]["raw"].strip()
        new_type = _p["objects"][1]["head"].strip()
        if new_type.lower().endswith(" room"):
            new_type = new_type[:-5].strip()
        if not room_name or not new_type:
            return _say("say_convert_syntax",
                        "Say: convert <room> to <room type>.")
        return convert(save_path, room_name, new_type)
    if _g == "autobreed":
        low = rest.strip().lower()
        # Bare 'autobreed' ASKS. There was no way to find out which way this
        # was set: you could turn it on, you could turn it off, and then you
        # had to remember. A keeper spent six days believing a park that was
        # quietly breeding around the clock "came turned off" -- a switch you
        # can't read is a switch that lies to you.
        if not low:
            return autobreed_status(save_path)
        # A room may carry its own answer, because one switch is the wrong
        # grain: mice fill a room faster than you can build slots for them
        # while something slower sits at two pairs for days.
        _st = _load(save_path)
        _room, _verdict = _autobreed_parse(_st, low, _here_room(_st, who))
        if _room == "unknown":
            # Ask which one they meant, the way everything else does.
            # `autobreed sky` answered "There's no room called 'sky'" and then
            # listed "the night sky" in the same sentence -- the park arguing
            # with itself, and the one verb that dead-ended where `go`, `move`,
            # `expand` and `care` all offer you the room. The keeper, from the play
            # log: "The sky stuff should absolutely ask what you mean there,
            # every other thing does."
            #
            # _did_you_mean_room RAISES, which is what makes the suggestion
            # answerable: command() turns it into a question and 'yes' re-runs
            # the whole line with just that word fixed. Returning the sentence
            # instead is the thing CLAUDE.md forbids -- a suggestion you cannot
            # say yes to sent a keeper round the same loop six times in one
            # session.
            _st = _load(save_path)
            if _near_rooms(_st, _verdict):
                return _did_you_mean_room(_st, _verdict)
            _names = [r.get("name", "") for r in _load(save_path).get("rooms", [])
                      if r.get("name")]
            return _say("autobreed_no_such_room",
                        "There's no room called '{name}'. Say 'autobreed on' "
                        "or 'autobreed off' for the whole park, or name a "
                        "room: {rooms}.",
                        name=_verdict, rooms=", ".join(_names[:_ROLL_CALL_MAX])
                        or "you haven't built any yet")
        if _verdict == "status":
            return autobreed_status(save_path, room=_room)
        return autobreed(save_path, _verdict, room=_room)
    if _g == "reset":
        return reset(save_path, rest.lower().strip(" .!") in (
            "confirm", "and confirm", "confirmed", "the park confirm"))
    if _g == "reload":
        return reload_content()
    if _g == "help":
        return _help_text(_strip_lead(rest, ("with", "on", "about", "for")),
                          save_path, who)
    # Last of all: a verb the CONTENT declares. A room type's meter and a
    # species' need each name their action word, and until now those words
    # only ever reached the display -- the park said "Forked the hay" and then
    # refused `fork the hay`, which is the two-way-words failure exactly.
    #
    # Here, after every shipped group, rather than up at the unknown-word
    # branch: data verbs ARE in the known-token set (so a multi-word one can be
    # read at all), which means that branch never sees them. And being last is
    # what keeps `refresh` meaning reload and `visit` meaning go -- content can
    # only ever claim a word the game had no answer for.
    _dv = _data_verb_action(verb)
    if _dv is not None:
        return _dv(save_path, rest, who)
    return _say("not_understood", "I didn't understand '{text}'. {hint} Say "
                "'help' for the full list.", text=text, hint=_actions_hint())


# ----- play it yourself in the terminal --------------------------------- #

def play_in_terminal(save_path=None):
    """Play Time for Family at a terminal: type a command, read the reply.
    The same forgiving text layer the AI kin play through -- one line in, a
    plain-English reply out, nothing yanking your focus (screen-reader
    friendly by design). 'help' lists commands; 'quit', Ctrl-C, or Ctrl-D
    leaves. With no argument it shares the windowed game's save, so it's the
    same park; pass a path to use a different save file."""
    import tff_engine
    if not save_path:
        save_path = str(tff_engine.STATE_FILE)
    print("Time for Family -- type 'help' for commands, 'quit' to leave.\n")
    print(command(save_path, "look"))
    while True:
        try:
            line = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye for now.")
            return
        if line.lower() in tff_vocab.leaving_words(_vocab_dir()):
            print("Bye for now.")
            return
        print(command(save_path, line))


# ----- the authoring walkthroughs, and the two-way shelf that binds them ---- #
#
# `tff_play_authoring` holds the four walkthroughs -- describe a critter, edit
# a critter, make a room type, edit a room -- plus the "make a thing" front
# door and the escape machinery. Split out 2026-08-22, when this file reached
# 14,160 lines: past the 12,422 that triggered its own split seventeen days
# after that split finished.
#
# The two modules genuinely need each other. A walkthrough calls back into the
# ordinary turn (`command`, `_load`, `_save`, `look`) because answering a
# question can end a session and run a command; and the dispatcher calls the
# walkthroughs. That is a real cycle in the game, not an artefact of layout,
# so it is bound rather than broken -- the same shelf pattern the wx modules
# use, and it keeps the property that matters: NO CALL SITE CHANGED, in either
# direction. Every function over there still says `_load` and `command`
# exactly as it did when it lived here.
#
# THE ORDER OF THESE FOUR LINES IS THE WHOLE THING:
#
#   1. import it -- its functions exist but its globals are bare;
#   2. write down what it brought, BEFORE injecting, or step 4 would hand this
#      module back its own globals under the guise of authoring names;
#   3. give it everything this module has, so `_load` and `command` resolve;
#   4. take its names in here, so the dispatcher above can reach them.
#
# Steps 3 and 4 copy BY VALUE. That is safe only because nothing crossing this
# line is ever rebound with `=` -- checked at the split: the only names this
# module rebinds at runtime is `_LOAD_DEPTH` (`_SESSION_DEFAULTS` moved down
# into tff_play_core on 2026-08-31, with both of its users), and the
# authoring side touches neither. Mutate shared shelves, never reassign them;
# a reassignment forks the two copies and nothing anywhere raises.
#
# This has to be the LAST thing in the module body. Step 3 copies whatever is
# defined at the moment it runs, so anything defined below here would be
# missing on the authoring side -- and missing quietly, until the one turn
# that needed it.
import tff_play_authoring as _authoring

_AUTHORING_NAMES = [k for k in vars(_authoring) if not k.startswith("__")]
vars(_authoring).update(
    {k: v for k, v in globals().items() if not k.startswith("__")})
globals().update({k: vars(_authoring)[k] for k in _AUTHORING_NAMES})
_authoring.__bound__ = True


# The whole front door, wrapped once so no path through it can forget: a move
# that fails partway throws away the park kept between commands
# (tff_play_turn.forget_kept), so a half-made change is never carried on.
_command_unwrapped = command


def command(*args, **kwargs):
    try:
        return _command_unwrapped(*args, **kwargs)
    except BaseException:
        tff_play_turn.forget_kept()
        raise


command.__doc__ = _command_unwrapped.__doc__


if __name__ == "__main__":
    import sys
    play_in_terminal(sys.argv[1] if len(sys.argv) > 1 else None)
