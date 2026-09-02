"""Teaching -- the park learning your words, and telling you which ones it knows.

WHAT KIND OF MARBLE THIS IS
---------------------------
`teach quiet = ambient`, `forget quiet`, `what have I taught you`, `my words`,
`vocab` -- everything about the vocabulary being YOURS rather than the game's.
Plus the lists the park hands back when it does not recognise something: which
verbs it knows, which words a player has added, and the suggestions offered
after a miss.

This is the bucket closest to the whole project's reason for existing. The rule
it serves is the one at the top of CLAUDE.md: **words are the keeper's, rules
are code.** Every function in here is part of making the first half true at
runtime, not just in a text file -- a word file you can edit but that the game
never re-reads is a promise, not a feature.

WHY `_ask_learn_verb` MATTERS MORE THAN ITS SIZE SUGGESTS
---------------------------------------------------------
It is what turns "I don't know that word" from a dead end into an offer. The
park's refusals are the most-read sentences it has, because they arrive exactly
when somebody is stuck, and this bucket owns nearly all of them.

WHAT TRAVELLED WITH IT
----------------------
Three lead-word readers (`_making_lead_words`, `_session_lead_words`,
`_vocab_answers_path`) came along: each had no caller anywhere outside this
bucket, so each was teaching's own rather than shared. `_load_answer_words`
went the other way -- down to `tff_play_core` -- because the dispatcher's yes/no
words wanted it too. **The test is who ELSE calls it, never where it happens to
sit today.**

Measured before it moved: three reaches up, all three of them those readers.
Zero once they came with it.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import difflib
import json
import re
from pathlib import Path

import tff_engine
# The content shelf, bound by NAME -- the SAME dict every module holds.
from tff_engine import SPECIES_DATA
import tff_vocab
from tff_play_core import *          # noqa: F401,F403
import tff_play_core
from tff_play_turn import _load, _save
from tff_play_where import *         # noqa: F401,F403
import tff_play_where
from tff_play_who import *           # noqa: F401,F403
import tff_play_who
# Teaching a word for a DIAL or a SWITCH is still teaching, but the thing
# being named belongs to those buckets, so the naming asks them.
from tff_play_settings import (_learn_setting_word, _setting_label,
                               _setting_words)
from tff_play_switches import _learn_mute_word

# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import save_state`. A bound import takes a private copy at
# import time, so anything that later swaps the engine's function is invisible
# here and this module quietly calls the old one.

__all__ = ["teach", "forget", "taught", "my_words", "vocab_files", "vocab_path",
           "known_verbs", "known_targets", "known_command_starts",
           "new_creature_file_header", "_ask_learn_verb", "_teach_refused",
           "_learn_alias", "_forget_from_actions", "_player_added_words",
           "_verb_suggestions", "_write_aliases", "_shipped_action_words",
           "_making_lead_words", "_session_lead_words", "_vocab_answers_path"]


def _vocab_answers_path():
    return _vocab_dir() / "answers.txt"


def _shipped_action_words():
    """Every word actions.txt was SHIPPED with -- the baseline under
    text/_shipped, or the seed template for a park older than that mechanism.

    This is the line between "yours" and "ours" in one editable file, and both
    halves of teaching need it: `taught` to list only your words, and `forget`
    to refuse to delete one of ours. Empty on any error, which fails toward
    treating everything as ours -- `taught` under-reports and `forget` removes
    nothing, both of which are recoverable. The other way round deletes the
    park's vocabulary."""
    known = set()
    try:
        shipped = tff_engine.shipped_baseline_path(_vocab_actions_path())
        text = (shipped.read_text(encoding="utf-8") if shipped.exists()
                else _ACTIONS_TEMPLATE)
        for line in text.splitlines():
            k = tff_engine.entry_key(line)
            if k:
                known.add(k)
    except Exception:
        return set()
    return known


def _making_lead_words():
    """The words that BEGIN making something -- 'make', 'create', 'invent',
    plus whatever create.txt adds as a 'word = start' line.

    Missing from both lists until 2026-08-12, and it is exactly the drift the
    docstring above warns about happening twice. 'make' is handled BEFORE the
    verb parse, so that it is never mistaken for an unknown word -- which is
    precisely why it appeared in no list of verbs, and why any caller
    filtering a kin's marked line on those lists dropped every making command
    without a sound.

    Read from create.txt like everything else here, so a making word a player
    adds works on a marked line the same day."""
    out = set()
    try:
        for word, tgt in _load_create_words(include_starts=True).items():
            if tgt == "start" and word:
                out.add(word.lower())
    except Exception:
        pass
    return out


def _session_lead_words():
    """The words a walkthrough ANSWER may begin with, from session_words.txt --
    'you pick', 'cancel', 'back', 'review'.

    While the park is asking questions ('what's it called?', 'what colours?'),
    these are the only replies that are vocabulary at all; the rest is the
    player's own words and no list can hold them. Without these a kin on a
    marked line could start inventing an animal and then not steer it -- not
    'you pick', not even 'cancel' -- so it sat in the question with no way
    out."""
    out = set()
    for kind in ("skip", "cancel", "done", "back", "review", "none", "leave"):
        try:
            for w in _session_words(kind):
                first = w.split()
                if first:
                    out.add(first[0])
        except Exception:
            continue
    return out


def _teach_refused(word):
    """Say so when a word can't be taught, instead of confirming it anyway.

    _learn_alias refuses a structural word ('the', 'a', 'to') outright -- see
    _unteachable, and the park that once had 'the' learned as a verb. But teach()
    ignored the refusal and answered "Got it -- 'the' now counts as 'pet'". A
    confirmation for something that did not happen is worse than a refusal: you
    go on believing you have the word, and only find out much later that nothing
    you taught took.
    """
    return _say(
        "teach_refused",
        "I can't make '{word}' mean something -- it's one of the little joining "
        "words every command is built from ('the', 'a', 'to'), so teaching it "
        "would break the rest. Pick a word you'd only ever use on purpose.",
        word=word)


def _player_added_words():
    """{'verbs': {...}, 'species': {...}} -- words YOU added, from wherever.

    Two stores, historically. `teach` used to write aliases.json and now
    migrates into the editable files, which left `taught` reading a store the
    game had moved away from: teach a word, ask what you have taught, be told
    nothing. Right about aliases.json and wrong about the park.

    The shipped baseline under text/_shipped is what makes the other half
    answerable -- it records what the game last shipped in each file, so
    "yours" is exactly "in the live file and not in that". Without a baseline
    (a park older than the mechanism) we can only report the JSON half, which
    is what this always did; better than claiming the shipped synonyms are
    yours."""
    live = _load_vocab_actions()
    base = _load_aliases()
    out = {"verbs": dict(base.get("verbs", {})),
           "species": dict(base.get("species", {}))}
    known = _shipped_action_words()
    for kind in ("verbs", "species"):
        for word, target in live.get(kind, {}).items():
            if word.lower() not in known:
                out[kind].setdefault(word, target)
    return out


# The short friendly list we suggest from / fuzzy-match a typo against.
def _verb_suggestions():
    """The short friendly list we suggest from / fuzzy-match a typo against.

    Derived from the LIVE verb vocabulary, not a hand-kept copy: the label of
    each doing-verb group (its own name, which is always one of its words),
    minus anything the player turned off in actions.txt, plus 'pet' because
    affection is its own wish and 'care' doesn't obviously cover it.

    It used to be a hardcoded list of 14. That meant teaching the game a new
    word never widened what it offered you, and turning a verb off left it
    still being suggested -- the game recommending a word it no longer answers
    to. Now it follows the file."""
    off = _disabled_verbs()
    out = []
    for group, words in tff_vocab.VERB_GROUPS.items():
        if group in ("go", "leave", "list", "change", "give", "tidy"):
            continue          # covered by another entry, or rarely the miss
        live = [w for w in words if w not in off]
        if live:
            out.append(group if group in live else live[0])
    for extra in ("pet",):
        if extra not in off and extra not in out:
            out.insert(min(6, len(out)), extra)
    return out


def _write_aliases(data):
    """Atomically persist the learned-vocabulary dict. Best-effort: a write
    failure never breaks a turn (learning/forgetting is not load-bearing)."""
    try:
        tff_engine.ensure_user_data_dir()
        path = _aliases_path()
        tmp = path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        tmp.replace(path)
    except OSError:
        pass


def _learn_alias(kind, token, canonical):
    """Remember a word the player taught -- IN THEIR OWN WORD FILES.

    It used to go into user_data/aliases.json, and the keeper put their finger on why
    that was wrong: "Shouldn't teaching the game write words to the file
    already?" It should. A word in the JSON is one they cannot see in
    park_words/, cannot reword, and -- the part that matters -- cannot turn off,
    because `word = off` only works in the text files. So every word the game
    learned from them was a word they could not un-teach without someone editing
    JSON on their behalf, which is the exact situation park_words exists to
    prevent.

    Both kinds already had a natural home in the shape the files use:
        verbs   -> park_words/actions.txt          'pett = pet'
        species -> park_words/creatures/<sid>.txt  one bare nickname per line

    Still writes the JSON as a fallback when the file write fails, so a
    read-only or full disk loses nothing it used to keep.
    """
    token = (token or "").strip().lower()
    if not token or not canonical:
        return False
    if kind == "verbs" and _unteachable(token):
        return False

    wrote = False
    try:
        if kind == "verbs":
            wrote = _append_learned_line(_vocab_actions_path(),
                                         f"{token} = {canonical}")
        elif kind == "species":
            sid = _species_id_only(canonical) or canonical
            path = _vocab_creature_path(sid)
            if path is not None:
                wrote = _append_learned_line(path, token)
    except Exception:
        wrote = False                 # never let vocabulary break a turn

    if not wrote:
        data = _load_aliases()
        data.setdefault(kind, {})[token] = canonical
        _write_aliases(data)
    return True


def _forget_from_actions(word):
    """Drop a player-added line for `word` from actions.txt. True if it went.

    Only a line the player added: a word the game ships is refused higher up
    ("that's one I'm built to know"), and the shipped baseline is how we tell
    the two apart -- the same record `taught` reads."""
    path = _vocab_actions_path()
    try:
        lines = path.read_text(encoding="utf-8").splitlines(True)
    except OSError:
        return False
    if word in _shipped_action_words():
        return False           # ours, not yours -- forget() says so plainly
    kept, dropped = [], False
    for line in lines:
        if tff_engine.entry_key(line) == word:
            dropped = True
            continue
        kept.append(line)
    if dropped:
        path.write_text("".join(kept), encoding="utf-8")
    return dropped


def known_verbs():
    """Every verb the game currently understands -- built-ins plus learned
    aliases. Park mode calls this to decide which of a kin's *action-emotes*
    are real moves (so *feeds luna* routes to the game, *smiles* is left as
    feeling).

    View words ('memorial', 'expecting', and whatever the player put in
    views.txt) count too: a bare view word is a real command now, and a caller
    filtering on this list would otherwise reject '> memorial' as not-a-move --
    which is exactly how a park-keeping kin loses a command it was told to
    use."""
    return (set(_known_verb_tokens_now())
            | set(_effective_aliases().get("verbs", {}))
            | set(_load_view_words()))


def known_targets(save_path):
    """Every name a park emote might act ON right now: this park's creatures and
    rooms, 'village', and all species names + nicknames. Park mode uses this to
    route an action-emote whose VERB it doesn't recognize yet (*grooms luna*) --
    the presence of a real target is what tells it that's a move to teach, not
    just feeling. Short (<2 char) names are dropped as too noisy to match on."""
    try:
        state = _load(save_path)
    except Exception:
        return set()
    names = {"village", "den"}
    for room in state.get("rooms", []):
        names.add(room.get("name", "").lower())
        for c in room.get("creatures", []):
            names.add(c.get("name", "").lower())
    for c in state.get("village", []):
        names.add(c.get("name", "").lower())
    for c in state.get("den", []):
        names.add(c.get("name", "").lower())
    for sid, data in SPECIES_DATA.items():
        names.add(sid.lower())
        names.add(((data.get("spec") or {}).get("name", "")).lower())
    names.update(_effective_aliases().get("species", {}))
    names.update(_load_everyone_words())
    # The village and the den answer to whatever this park CALLS them, and a
    # park that has renamed them mostly says the new name. Only the built-in
    # words were here, so '*settles Luna into Elders Rest*' named a real place
    # and was read as feeling. Areas are proper nouns for the same reason: a
    # room lives in 'the woodland', and the park prints that.
    for nm in (_village_name(state), _den_name(state)):
        if nm:
            names.add(nm.lower())
    for room in state.get("rooms", []):
        area = (room.get("area") or "").strip()
        if area:
            names.add(area.lower())
    return {n for n in names if len(n) >= 2}


def known_command_starts():
    """Every word a typed COMMAND may begin with -- the wider twin of
    known_verbs(), for a caller that already knows the player MEANT a command.

    The two answer different questions on purpose, and the difference is the
    point. known_verbs() asks 'is this emote an ACTION?' and must stay narrow:
    park mode leaves feeling alone, so a word that only ever shows up mid-
    sentence must never turn '*everyone gathers*' into a move. This one asks
    'could this line be a command?', which is all a caller needs when the
    player has already marked it as one (hearthkin's '> ' line) and the check
    is only guarding against a stray marker in quoted text.

    NOTHING CALLS THIS TODAY, and that is correct. Hearthkin used to filter a
    kin's '> ' line on it and stopped, because the filter was backwards: every
    destructive command IS a word the game knows, so '> reset' sailed through
    while '> Owl' -- an answer to the park's own question -- was dropped in
    silence. Its test now fails if anyone passes a word list to that router at
    all ("the '>' router lets the game decide, no word filter"). Kept because
    the question is a real one and the answer should be true if anyone asks
    it; do NOT reach for it to fix a marked line that isn't running. A marked
    line that does nothing is not being filtered -- look for a path that never
    calls the router at all, which is exactly what the group-chat path did.

    Everything extra comes from the SAME editable files the parser reads --
    answers.txt (yes / no, for a 'did you mean?'), paging.txt (more / next),
    and the lead words of living.txt -- so a word a player adds to any of them
    works on the '> ' line the same day, with no code edit. That is the whole
    reason it reads the files instead of holding a list of its own: a second
    list is a second thing to drift, and this one drifted once already (a
    '> memorial' was refused as not-a-move until view words were folded in)."""
    return (known_verbs()
            | _living_lead_words()
            | _session_lead_words()
            | _making_lead_words()
            | set(_load_answer_words().get("yes", ()))
            | set(_load_answer_words().get("no", ()))
            | set(_load_paging_words()))


def vocab_path():
    """Absolute path to the hand-editable vocabulary FOLDER (seeds the files if
    missing), so a surface can tell the operator where to edit."""
    _load_vocab_actions()
    _load_vocab_creatures()
    _load_everyone_words()
    return str(_vocab_dir())


def vocab_files():
    """(label, path) for every editable word-list file, for a UI picker. Seeds
    the always-there files, then lists Actions, Everyone, and one entry per known
    species' nickname file (which may not exist yet -- it's created when the UI
    saves to it). tff owns the layout; a UI just edits the files it's handed."""
    _ensure_content()          # which seeds + tops up every word file
    out = [
        (_say("wordfile_actions", "Actions — what a kin does (pet, feed…)"),
         str(_vocab_actions_path())),
        (_say("wordfile_everyone", "Everyone — words that care for all"),
         str(_vocab_everyone_path())),
        (_say("wordfile_newcomers", "Newcomers — 'someone new' words (adopt asks which)"),
         str(_vocab_newcomers_path())),
        (_say("wordfile_everywhere", "Everywhere — words meaning 'in every room'"),
         str(_vocab_everywhere_path())),
        (_say("wordfile_living", "Let live — words that welcome a species to a room"),
         str(_vocab_living_path())),
        (_say("wordfile_describing", "Describing — age / sex / mood / bond words"),
         str(_vocab_describing_path())),
        (_say("wordfile_what_each_does",
              "What each does — the note under every line of help"),
         str(_vocab_what_each_does_path())),
        (_say("wordfile_grouping", "Grouping — 'all' words and words to skip"),
         str(_vocab_grouping_path())),
        (_say("wordfile_politeness", "Politeness — padding peeled off a command"),
         str(_vocab_politeness_path())),
        (_say("wordfile_session", "Walkthrough — your skip / cancel / done words"),
         str(_vocab_session_path())),
        (_say("wordfile_questions", "Questions — your own ways of asking"),
         str(_vocab_questions_path())),
        (_say("wordfile_groups", "Groups — your names for kinds (the oldies…)"),
         str(_vocab_groups_path())),
        (_say("wordfile_rooms", "Rooms — nicknames for your rooms (the cottage…)"),
         str(_vocab_rooms_path())),
        (_say("wordfile_room_types", "Room types — names for KINDS of room (hutch…)"),
         str(_vocab_room_types_path())),
        (_say("wordfile_meters", "Meters — names for care meters (grub = food)"),
         str(_vocab_meters_path())),
        (_say("wordfile_create", "Create — what 'make a ___' makes (pond = room)"),
         str(_vocab_create_path())),
        (_say("wordfile_answers", "Answers — your yes / no words (mhm = yes)"),
         str(_vocab_answers_path())),
        (_say("wordfile_spellings", "Spellings — mend little slips (fro = for)"),
         str(_vocab_spellings_path())),
        (_say("wordfile_views", "Views — words for the game's own views (the fallen = memorial)"),
         str(_vocab_views_path())),
        (_say("wordfile_phrasings", "Phrasings — natural phrasings (find = look, where is = look)"),
         str(_vocab_phrasings_path())),
    ]
    for sid in sorted(SPECIES_DATA):
        out.append((_say("wordfile_creature_nicknames", "{kind} — nicknames",
                         kind=_species_word(sid).capitalize()),
                    str(_vocab_creature_path(sid))))
    return out


def new_creature_file_header(species_id):
    """The comment header a UI can prefill when the operator opens a species'
    nickname file that doesn't exist yet (so they're not staring at a blank)."""
    return _creature_file_content(species_id, ())


def _ask_learn_verb(save_path, token, rest, orig_text, who=""):
    # BEFORE blaming this word: does the park already know it? Naming a word
    # the game demonstrably has is worse than saying nothing, because it sends
    # the reader to fix the wrong half of the sentence -- and then offers to
    # teach them a word that already works.
    #
    # An EMOTE with anything after it was the clearest case. `purr` purrs;
    # `purr at Piper` answered "I don't know the word 'purr'" one line later,
    # because the emote check asks whether the WHOLE remainder is an emote.
    # The word was never the problem; the rest of the line was.
    try:
        _emotes = tff_vocab.emote_words(_vocab_dir())
    except Exception:
        _emotes = ()
    if token in _emotes:
        # Point at the teach that actually works. The taught phrase is the
        # emote plus the little word that follows it -- `teach purr at = pet`
        # -- not the whole line with somebody's name in it.
        _tail = (rest or "").split()
        _joiner = _tail[0].lower() if _tail and _tail[0].lower() in _little_words() else ""
        _phrase = ("%s %s" % (token, _joiner)).strip()
        return _say("emote_with_more",
                    "I know '{token}' — a bare '{token}' works. I just don't "
                    "know what to do with the rest of '{line}'. If you'd like "
                    "it to reach them, say: teach {phrase} = pet.",
                    token=token, line=(orig_text or "").strip(),
                    phrase=_phrase)
    # A JOINING word can never be taught -- teach() refuses it, and a park once
    # had 'the' learned as a verb, dormant until its target became a verb
    # token. Offering `teach the = <a word I know>` is holding that door open,
    # so the offer is not made rather than made and then declined.
    if _unteachable(token):
        return _say("unteachable_word",
                    "'{token}' is one of the little joining words every "
                    "command is built from, so I can't learn it as a command "
                    "of its own. I didn't understand '{line}'. Say 'help' for "
                    "what I do know.",
                    token=token, line=(orig_text or "").strip())
    # Never suggest a verb the player turned OFF -- otherwise 'dig = off' then a
    # typed 'dig' would offer "did you mean 'dig'?" and looping 'yes' back onto
    # the word they just disabled (exactly the did-you-mean loop we forbid).
    off = _disabled_verbs()
    pool = [v for v in _verb_suggestions() if v not in off]
    guess = difflib.get_close_matches(token, pool, n=1, cutoff=0.72)
    suggest = guess[0] if guess else None
    _set_pending(save_path, {"kind": "verb", "token": token, "rest": rest,
                             "orig": orig_text, "suggest": suggest}, who)
    if suggest:
        return _say("dym_verb",
                    "I don't know the word '{token}' yet -- did you mean "
                    "'{suggest}'? Say yes (or the right word) and I'll remember "
                    "it.", token=token, suggest=suggest)
    # Wording matters here as much as the code: the old line ("tell me which
    # one you mean and I'll remember it") invited the player to type a bare
    # word, which is exactly the retry we now decline to learn from. It asks
    # for the explicit form instead, so the offer the game makes and the offer
    # it can actually honour are the same offer.
    # A FEW examples, then point at help -- not a partial list presented as the
    # whole one. The keeper: "Why does the message still list so few bits? ...
    # Surely it should point you to help, the commands list is huge, with a
    # section on, like, you can teach that x means y". It named fifteen of
    # twenty-eight and read like that was everything. Six is enough to unstick
    # someone; 'help' has the rest, and 'help <word>' has just the one.
    return _say("dym_verb_list",
                "I don't know the word '{token}' yet. A few I do: {options}. "
                "Say 'help' for all of them, 'help <word>' for one -- or teach "
                "me yours: teach {token} = <a word I know>.",
                token=token, options=", ".join(list(pool)[:6]))


def taught():
    """A readable list of everything the operator has taught -- learned verb and
    creature aliases -- so a wrong entry can be spotted and forgotten without
    ever opening the vocabulary file. Returns a short human string."""
    data = _player_added_words()
    verbs = data.get("verbs", {})
    species = data.get("species", {})
    _hint = "\n\n" + _say(
        "taught_batch_hint",
        "For a whole batch at once, hand-edit your word-list file (say "
        "'vocab' for its location).")
    if not verbs and not species:
        return _say("taught_none",
                    "You haven't taught me any new words here yet -- I'm "
                    "running on my built-in vocabulary.") + _hint
    lines = []
    for w, c in sorted(verbs.items()):
        lines.append("  " + _say("taught_row_action", "{word} -> {means} "
                                 "(an action)", word=w, means=c))
    for w, c in sorted(species.items()):
        lines.append("  " + _say("taught_row_creature", "{word} -> {means} "
                                 "(a creature)", word=w,
                                 means=_species_word(c)))
    return (_say("taught_list",
                 "Words you've taught me here:\n{rows}\n\nSay 'forget <word>' "
                 "to remove one, or teach it again to change what it points "
                 "at.", rows="\n".join(lines)) + _hint)


def my_words(which=""):
    """'words' -- where your own words live, and how to add one.

    Getting stuck used to mean asking somebody who can read code, which is the
    wrong shape entirely: nearly every word the game answers to is a line in a
    plain text file the player owns. They just had no way to ASK where. Short
    by default -- the folder, the tip that matters most, and a couple of files
    -- because a list of twenty paths is its own kind of stuck. 'words all'
    when you want the lot."""
    files = vocab_files()
    folder = str(_vocab_dir())
    if not which or _name_key(which) not in _load_grouping_words()[0]:
        return _say(
            "words_where",
            "Your words live in plain text files here:\n  {folder}\n"
            "Edit any of them and it works on your very next line -- no "
            "restart.\n\nThe two most useful:\n  actions.txt -- your word for "
            "a thing the game does ('fuss = pet')\n  looking.txt -- your ways "
            "of asking what's around you\n\nOr don't edit anything: type your "
            "word at me, and when I don't know it I'll ask what it means and "
            "remember your answer.\n\nSay 'words all' for the full list of "
            "{n} files.", folder=folder, n=len(files))
    lines = [_say("words_all_head",
                  "Every word file you own, in {folder}:", folder=folder)]
    for label, path in files:
        lines.append("  - %s\n      %s" % (label, Path(path).name))
    return "\n".join(lines)


def forget(word):
    """Operator undoes a taught word -- removes any LEARNED alias for `word`
    (verb or creature) so it stops counting as a move / animal. Built-in words
    live in code, not the learned file, so they can't be forgotten -- we say so
    plainly rather than pretend. This is the accessible un-teach: correcting a
    mis-taught word never needs hand-editing the vocabulary file. Returns a
    short confirmation."""
    word = (word or "").strip().lower().strip("'\"")
    if not word:
        return _say("forget_syntax", "Say: forget <word>.")
    data = _load_aliases()
    removed = False
    for kind in ("verbs", "species"):
        if word in data.get(kind, {}):
            data[kind].pop(word, None)
            removed = True
    if removed:
        _write_aliases(data)
    # ...and the other store. `teach` migrates into the editable actions file,
    # so a word taught today lives THERE, and forget could not reach it: you
    # could add a word by asking and only take it back by hand-editing a file.
    # An undo that works for half the cases is the shape of trap this park is
    # meant not to have.
    if _forget_from_actions(word):
        removed = True
    if removed:
        return _say("forget_done",
                    "Okay -- I've forgotten '{word}'. It's just words again "
                    "now, not a move. (Teach it again any time with: teach "
                    "{word} = <a verb or animal I know>.)", word=word)
    if word in _KNOWN_VERB_TOKENS:
        return _say("forget_builtin",
                    "'{word}' is a word I'm built to know, not one you taught "
                    "-- so there's nothing to forget. If it's doing the wrong "
                    "thing, point it where you want with: teach {word} = <the "
                    "verb you mean>.", word=word)
    return _say("forget_not_taught",
                "I don't have '{word}' as a taught word, so there's nothing "
                "to forget.", word=word)


def teach(word, meaning):
    """Operator teaches the game that `word` means `meaning` -- where `meaning`
    is a verb or animal the game already knows. Used by park mode's teaching
    lane ('teach grooms = pet') so a brand-new emote verb slots in during play,
    without the kin ever seeing the plumbing. Returns a short confirmation."""
    word = (word or "").strip().lower()
    meaning = (meaning or "").strip().lower()
    if not word or not meaning:
        return _say("teach_syntax",
                    "Say: teach <word> = <a verb or animal I know>.")
    if meaning in _KNOWN_VERB_TOKENS or _effective_aliases().get("verbs", {}).get(meaning):
        canon = meaning if meaning in _KNOWN_VERB_TOKENS \
            else _effective_aliases()["verbs"][meaning]
        if not _learn_alias("verbs", word, canon):
            return _teach_refused(word)
        return _say("teach_verb_done",
                    "Got it -- '{word}' now counts as '{means}'.",
                    word=word, means=canon)
    # Declared: is the meaning an <animal>? (Converted 2026-08-18.)
    sid = _read_one("teach_meaning", 0, meaning, None).value("animal")
    if sid:
        if not _learn_alias("species", word, sid):
            return _teach_refused(word)
        return _say("teach_species_done",
                    "Got it -- '{word}' now means the {kind}.",
                    word=word, kind=_species_word(sid))
    noise = tff_vocab.mute_targets(_vocab_dir()).get(meaning)
    if noise and not _setting_words().get(meaning):
        if not _learn_mute_word(word, noise):
            return _say("teach_setting_already",
                        "You've already taught me that -- '{word}' means "
                        "{thing}.", word=word,
                        thing=tff_vocab.MUTABLE.get(noise, {}).get("name",
                                                                   noise))
        return _say("teach_noise_done",
                    "Got it -- '{word}' now means {thing}. Quiet it with: "
                    "mute {word}, or {word} off.",
                    word=word,
                    thing=tff_vocab.MUTABLE.get(noise, {}).get("name", noise))
    dial = _setting_words().get(meaning)
    if dial:
        # Dials are not verbs, so `teach` had no idea what to do with one --
        # it said "I don't know that" about a thing the park lists under
        # 'settings'. Renaming a dial was possible all along, but only by
        # opening settings.txt, which nothing tells you. Now the same sentence
        # that teaches a verb teaches a dial, and writes the line for you.
        if not _learn_setting_word(word, dial):
            # Already in the file. Saying "that's a joining word" here (the
            # generic refusal) blames the wrong thing entirely.
            if _setting_words().get(word) == dial:
                return _say("teach_setting_already",
                            "You've already taught me that -- '{word}' means "
                            "{thing}.", word=word, thing=_setting_label(dial))
            return _say("teach_setting_taken",
                        "'{word}' already means something else here. Pick "
                        "another word for {thing}.",
                        word=word, thing=_setting_label(dial))
        return _say("teach_setting_done",
                    "Got it -- '{word}' now means {thing}. Change it with: "
                    "change {word} to <what you want>.",
                    word=word, thing=_setting_label(dial))
    return _say("teach_unknown_meaning",
                "I don't know '{means}' myself, so I can't point '{word}' at "
                "it. Use a verb, an animal, or one of the park's dials -- say "
                "'settings' to hear those.",
                means=meaning, word=word)
