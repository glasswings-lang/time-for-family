"""Working out who -- or what -- you meant.

The third bucket. Everything that turns a WORD YOU TYPED into a real thing in
the park: a creature, a room, a room type, a group ("all the old cats"), a
place-scope ("everywhere"), or one of a room's care meters. And, when it can't,
everything that works out what you probably meant instead and asks you.

WHAT KIND OF MARBLE THIS IS
---------------------------
One question, asked over and over in a park where the player is a person and
not a parser: **which one did you mean?** It does not matter that a creature, a
room and a water meter are different sorts of thing -- the WORK is the same
work, and it was scattered across a thousand lines of verbs, so the same
near-miss logic existed in several places and could be fixed in one of them
while looking exactly like fixing all of them. That has happened here before:
a single name-matching fault turned out to live in three separate copies.

Note what that means for the meters. `_near_meters`, `_did_you_mean_meter` and
`_resolve_meter_target` used to sit with `care`, because care is what needs
them. They are not care; they are "which meter did you mean", which is this
question wearing a different hat. Sorting by SUBJECT rather than by who calls
it is the whole point -- and it is why `care` came out of this refactor smaller
than the line count suggested it would.

WHY IT CAME OUT SECOND, NOT FIRST
---------------------------------
Measured, not judged. Before `tff_play_where` was lifted out, this group
reached back UP into `tff_play` nine times. Afterwards: zero. The order was
not a matter of taste -- doing `care` first, as the handoff recommended on size
grounds, would have left care reaching up into both this bucket and the last
one, which is precisely the tangle both earlier splits created.

WHAT TRAVELLED, AND WHAT DIDN'T
-------------------------------
Also measured. A word-file reader used ONLY by the resolvers came along
(`_load_group_words`, `_species_sex_words`, `_peel_count`, `_load_meter_words`).
A reader wanted by more than one bucket went DOWN to `tff_play_core` instead,
because a marble two buckets both need belongs under both of them, not in
whichever one happened to ask first.

THE RULE THIS FILE LIVES BY
---------------------------
A did-you-mean **raises `_DidYouMean`**; it never returns the sentence. That is
not a style preference. Returning a suggestion as prose turns it into a
question the player cannot answer -- the keeper followed one such reply literally
and looped six times in a single session. `command()` catches the signal and
turns it into something `yes` resolves. Never swallow `_DidYouMean` or
`_Ambiguous` in a bare `except Exception`: they are answers, not failures.

Depends only on `tff_engine`, `tff_play_core`, `tff_play_turn` and
`tff_play_where`. Reaches back into nothing.
"""

import difflib
import itertools
import re
import time

import tff_engine
import tff_vocab
# Both are PURE -- neither imports anything at all, of ours or otherwise --
# so they belong at the top rather than hidden inside the functions that use
# them. They were deferred in the verbs, which reads as dodging a cycle that
# does not exist. dev/buckets_smoke.py flagged them the moment this code
# arrived, which is the check earning its place: a deferred import is either
# a real cycle-dodge with a reason written down, or it wants hoisting.
import tff_grammar
import tff_slots
from tff_play_core import *          # noqa: F401,F403
from tff_play_where import (_here_from_state, _here_kind, _here_room,
                            _load_place_words, _place_kind_only)

# The two content shelves, bound by NAME on purpose: they are the SAME dict
# objects the engine and every other module hold, so a `reload` that clears and
# refills them in place is visible here too. (Binding a shelf is safe; REBINDING
# one with `=` is the thing this codebase forbids, because that silently forks
# it and the halves drift with no error anywhere.)
from tff_engine import ROOM_TYPES, SPECIES_DATA

# The engine is reached through the MODULE, never bound in with
# `from tff_engine import ...`. Same rule as tff_play_turn and tff_play_where:
# a bound import takes a private copy at import time, so anything that later
# swaps the engine's function is invisible here.
# 'the little ones' / 'little guys' / 'wee ones' are the BABY age-group, not the
# whole park -- rewritten to the stage word 'babies' so they scope like a group.
_LITTLE_ONES_RE = re.compile(
    r"\b(?:little|wee)\s+(?:ones|one|guys|gals|folk|folks|uns)\b", re.I)


__all__ = [
    "_resolve_gift_item",
    "_colour_words", "_family_of", "_peel_count", "_species_sex_words", "_is_group_vocab_token",
    "_group_vocabulary", "_did_you_mean_group", "_bare_group_scope",
    "_creature_matches", "_in_stage", "_group_label", "_load_group_words",
    "_resolve_room_type", "_parse_collective_scope", "_as_room_type",
    "_resolve_group_location", "_peel_room_name",
    "_group_filter_did_you_mean", "_resolve_group_filters",
    "_several_kinds", "_resolve_collective",
    "_tucked_called", "_tucked_stage", "_tucked_words", "_tucked_said",
    "_did_you_mean_creature", "_near_rooms", "_did_you_mean_room",
    "_resolve_creature", "_load_meter_words", "_room_meter_aliases",
    "_resolve_meter_target", "_strip_all_scope",
    "_resolve_all_rooms_meter", "_meter_vocabulary", "_near_meters",
    "_did_you_mean_meter", "_near_creatures", "_LITTLE_ONES_RE",
    # "the one lookup" -- reading a verb's declared blanks out of a
    # typed phrase and resolving each one. Same question as the rest of
    # this file, so it lives here rather than with adopt/care.
    "_slot_resolve", "_peel_animal_words", "_declared_shape",
    "_read_one", "_rooms_to_types", "_read_slots",
    "_load_newcomer_words", "_is_newcomer_word",
    "_all_creatures", "_focus_is_the_room",
]


def _peel_count(tokens):
    """If `tokens` leads with a count -- a digit ('3'), a number word ('two',
    'a few') or 'a couple of' -- return (limit, remaining_tokens); else
    (None, tokens). Leading 'a'/'an'/'the' should already be stripped by the
    caller (they're group fillers)."""
    if not tokens:
        return None, tokens
    first = tokens[0].lower().strip(".,")
    if first.isdigit():
        return int(first), tokens[1:]
    _nums = _number_words()
    if first in _nums:
        return _nums[first], tokens[1:]
    if first == "couple" and len(tokens) > 1 and tokens[1].lower() == "of":
        return 2, tokens[2:]
    return None, tokens


def _species_sex_words():
    """Per-species sex labels that differ from the generic male/female --
    'bucks'/'does' (rabbit), 'roosters'/'hens' (chicken) -- each mapping to
    (sex, species_id) so 'care for all the does' filters to female rabbits."""
    out = {}
    for sid, data in SPECIES_DATA.items():
        spec = (data or {}).get("spec", {}) or {}
        for label, sx in ((spec.get("sex_label_female"), "F"),
                          (spec.get("sex_label_male"), "M")):
            w = (label or "").strip().lower()
            if w and w not in ("male", "female"):
                out[w] = (sx, sid)
                out[w + "s"] = (sx, sid)
    return out


def _is_group_vocab_token(tok):
    """True when `tok` is a word the group system understands — a filter
    (age / sex / mood), a species or a species' own sex label, or filler.
    A creature's NAME is none of these, which is what lets a bare phrase be
    told apart from a single creature."""
    t = tok.lower().strip(".,")
    return (
        t in _load_grouping_words()[1] or t in _sexw() or t in _stagew()
        or t in _moodw() or t in _bondw() or t in _number_words()
        or t in _species_sex_words() or t == "disabled" or t in _stage_names()
        or _as_room_type(t) is not None
        or _resolve_species(t) is not None
    )


def _group_vocabulary():
    """Every word the group system understands, as one flat set: the filters
    (sex / age / mood / bond), 'everyone'-ish words, and each species by name
    and in the plural. Used only to GUESS at a typo -- resolution stays exact.
    """
    vocab = set()
    for group in (_sexw(), _stagew(), _moodw(), _bondw(), _stage_names()):
        vocab |= {w for w in group if w}
    vocab |= {"everyone", "everybody", "all"}
    # Walk SPECIES_DATA, not _loaded_species_list(). That helper returns a
    # human SENTENCE for error messages -- "cat, dog, brownie, ..." -- so this
    # loop was iterating a string one CHARACTER at a time, adding 'c', 'a',
    # 't', ',', ' ', and then dropping every one of them at the len >= 3 filter
    # below. The result: not a single species name was ever in here, so no
    # species has ever been forgiven a typo inside a group -- and every new
    # species a modder adds would have inherited the same silence. The helper
    # also truncates past _CATALOG_MAX, so even split on commas it would have
    # quietly lost species once the roster grew.
    for sid in SPECIES_DATA:
        vocab.add(str(sid).lower())
        for fn in (_species_word, _species_word_plural):
            try:
                vocab.add(fn(sid).lower())
            except Exception:
                pass               # a species with odd words must not break it
    return {w for w in vocab if len(w) >= 3}


def _did_you_mean_group(phrase):
    """A group phrase that missed by ONE typo'd word -- 'look mail glimmers',
    'pet the elderr cats', 'list the babys'.

    Names, rooms and meters have all been forgiving of a slip for a while;
    the GROUP words never were, so 'mail' fell all the way through to the
    generic miss and (worse) got answered with a guess about rooms. The keeper
    hit this repeatedly -- it's the last big island of "spell it exactly".

    Fires only when correcting that ONE word would make the whole phrase
    group-shaped, so a creature called Bessie is never reinterpreted as a
    group. Raises _DidYouMean with the WORD as the miss, so answering 'yes'
    re-runs the original line with just that word fixed. Returns None when
    nothing's close, and the caller falls through to its other guesses.
    """
    words = [w for w in re.findall(r"[a-z0-9']+", (phrase or "").lower())]
    if not words or len(words) > 6:
        return None
    vocab = _group_vocabulary()
    unknown = [w for w in words
               if not _is_group_vocab_token(w) and w not in vocab]
    if len(unknown) != 1:
        return None                      # zero typos, or too muddled to guess
    bad = unknown[0]
    if len(bad) < 3 or bad in vocab:
        return None
    near = difflib.get_close_matches(bad, sorted(vocab), n=3, cutoff=0.75)
    near = [w for w in near if w != bad]
    if not near:
        return None
    raise _DidYouMean(
        _say("dym_group",
             "I couldn't tell what '{token}' means. Did you mean {options}? "
             "Say yes, or name the one you mean.",
             token=bad, options=_join_readable(near)),
        miss=bad, options=near)


def _bare_group_scope(raw):
    """Recognize a determiner-LESS group phrase, the way people (and kins)
    actually type it: 'elder cats', 'male chickens', 'lonely ones',
    '3 cats from the village'. Returns the scope string to hand to the
    group resolver, or None if `raw` isn't a bare group.

    Guardrail: EVERY word in the filter portion (after peeling a leading
    count and any 'in/from <where>' clause) must be known group vocabulary.
    So 'elder cats' is a group but 'old Bessie' — a creature — is not,
    because 'bessie' isn't a filter/species word. This keeps a natural
    reach ('move the elder cats to the village') from failing as "no
    creature called 'elder cats'" without ever hijacking a real name."""
    lead = _strip_lead(raw or "", _load_grouping_words()[1])
    toks = lead.split()
    if not toks:
        return None
    # Peel a leading count ('3 cats', 'two hens', 'a couple of ...').
    _, toks = _peel_count(toks)
    if not toks:
        return None
    # Split off a location clause; only the filter portion is validated.
    lowered = [t.lower() for t in toks]
    filt = toks
    for kw in ("in", "from"):
        if kw in lowered:
            filt = toks[:lowered.index(kw)]
            break
    if not filt:
        return None
    # A colour is only a colour beside something it describes: 'grey cats', 'the
    # grey ones'. On its own it's somebody's name -- there's a cat called Grey.
    known = [_is_group_vocab_token(t) for t in filt]
    if any(known) and all(k or t.lower() == "and" or set(
            t.lower().split("-")) <= _colour_words()
            for k, t in zip(known, filt)):
        return lead
    return None


def _colour_words(owners=None):
    """Every word in a colour: 'dawn grey' and 'letter-brown' are 'dawn',
    'grey', 'letter' and 'brown'. Of these creatures, or of every kind."""
    lists = ([c.get("colors") or [] for c in owners] if owners is not None else
             [s.get("colors") or [] for s in SPECIES_DATA.values()])
    return {w for cs in lists for c in cs
            for w in re.split(r"[\s-]+", str(c).lower())}


def _in_stage(cat, said):
    """Whether `said` is the stage this one is in. An animal's own names come
    first: 'babies' is the babies, whatever else is still growing. For an
    animal with no stage called that, a baby is anybody still growing up and an
    elder is anybody past having babies."""
    mine = tff_engine.stage_of(cat)
    stages = SPECIES_DATA.get(cat.get("species", "cat"), {}).get(
        "spec", {}).get("stages") or [mine]
    plain = _stagew().get(said, said)
    if said in tff_vocab.YOUNG_WORDS and _resolve_species(said) == cat.get(
            "species"):             # a kitten is a baby cat, and only a cat
        plain = "baby"
    for word, part in itertools.product((said, plain),
                                        ("name", "key")):
        if any(s[part].lower() == word for s in stages):
            return mine[part].lower() == word
    return mine["kind"] == plain


def _creature_matches(cat, filters, room=None):
    """True when `cat` satisfies every attribute in `filters` (a dict with any
    of 'sex', 'stage', 'mood', 'species')."""
    if not filters.get("colors", set()) <= _colour_words([cat]) or (
            filters.get("disabled") and not cat.get("disability")):
        return False
    if "sex" in filters:
        sex_val = "F" if cat.get("sex") == "F" else "M"
        if sex_val != filters["sex"]:
            return False
    if "stage" in filters and not _in_stage(cat, filters["stage"]):
        return False
    if "mood" in filters and _mood_word(cat, room) != filters["mood"]:
        return False
    if "species" in filters and cat.get("species") != filters["species"]:
        return False
    if "bond" in filters:
        paired = bool(cat.get("pair_id"))
        if filters["bond"] == "paired" and not paired:
            return False
        if filters["bond"] == "single" and paired:
            return False
    return True


def _group_label(filters, location_label):
    """A readable name for a filtered group: 'all the baby cats', 'all the
    lonely ones', 'all the adult males in Indoor 1'. The most concrete category
    present becomes the noun (species > sex > stage); the rest are adjectives so
    the phrase reads naturally instead of trailing a bare 'ones'."""
    # Every word in here comes from describing.txt. The filters carry the
    # internal tier ('baby', 'lonely'), never the word for it -- so a park
    # that calls a baby a wee one hears 'all the wee ones', not 'all the
    # babies'. This phrase is echoed back on nearly every bulk command, and
    # it used to answer in our English however the file had been reworded.
    labels = describing_labels()

    def _sex_adj(sx):
        return labels[("sex", "male" if sx == "M" else "female")]

    adjs = []
    if "mood" in filters:
        adjs.append(labels.get(("mood", filters["mood"]), filters["mood"]))
    if "bond" in filters:
        adjs.append(labels[("bond", "paired" if filters["bond"] == "paired"
                            else "single")])
    stage_word = filters.get("stage")
    adjs += filters.get("said", [])
    if "species" in filters:
        noun = _species_word_plural(filters["species"])
        if "stage" in filters:
            adjs.append(stage_word)
        if "sex" in filters:
            adjs.append(_sex_adj(filters["sex"]))
    elif "sex" in filters:
        if "stage" in filters:
            adjs.append(stage_word)
        noun = labels[("sex_many", "male" if filters["sex"] == "M"
                       else "female")]
    elif "stage" in filters:
        noun = tff_engine.pluralize(stage_word, 2)
    else:
        noun = labels[("group", "ones")] if adjs else labels[("group", "creatures")]
    label = _say("group_label_all", "all the {what}",
                 what=" ".join(adjs + [noun]))
    return (_say("group_label_in", "{label} in {where}", label=label,
                 where=location_label) if location_label else label)


def _load_group_words():
    """Read park_words/groups.txt: 'my word = a known group' per line ->
    {phrase_lower: target}. The target is a group word the filter parser already
    understands (babies / adults / elders / males / females / lonely / happy /
    beloved / paired / single). Applied as a text rewrite in
    _parse_collective_scope, so a player can name any kind of creature in their
    own words. Read fresh each call; bad lines skipped."""
    out = {}
    for word, target in tff_vocab.word_pairs(_vocab_groups_path(), _groups_template()):
        # Store article-stripped ('the oldies' -> 'oldies') so it matches
        # whether or not a command already peeled a leading 'the' (the care /
        # look dispatch does), exactly like room nicknames.
        word = _strip_lead(word.strip().lower(), ("the", "a", "an")).strip()
        target = target.strip().lower()
        if word and target:
            out[word] = target
    return out


def _resolve_room_type(name, synonyms=True):
    """A KIND of room -- for build / convert. Resolves the exact id or display
    name first; then, with `synonyms` on, a friendly kind word from the merged,
    editable table (park_words/room_types.txt layered over the built-ins) -- so
    'build water' -> aquatic and 'build hutch' works once they teach it. This is
    the LOOSE match (a kind word anywhere in the phrase wins), right for a verb
    that's explicitly asking for a kind.

    `synonyms=False` (group scoping via `_as_room_type`) uses only the player's
    OWN taught words, matched whole-phrase, so a creature named 'Wild' or 'the
    wild ones' isn't reinterpreted as a room-type filter by a shipped synonym."""
    if not _spaced(name):
        return None
    for tid, spec in ROOM_TYPES.items():
        if _spaced(name) in (_spaced(tid), _spaced(spec.get("name"))):
            return tid
    if synonyms:
        return tff_vocab.resolve_kind(name, _kind_words(True), whole_only=False)
    return tff_vocab.resolve_kind(name, _kind_words(False), whole_only=True)


def _parse_collective_scope(phrase):
    """Decide whether `phrase` names a GROUP and, if so, what it's scoped to.

    Returns:
      * None                 -- not a collective phrase (caller falls back to
                                single-target handling: 'Mittens', 'Indoor 1').
      * ''                   -- the whole park ('everyone', 'all', 'critters').
      * a scope string       -- what follows the collective word:
                                'all the cats'      -> 'the cats'
                                'everyone in Indoor 1' -> 'in Indoor 1'
                                'every rabbit'      -> 'rabbit'

    So the caller (care / move) only has to resolve the returned scope against
    a species / room / room-type to know which creatures the group covers."""
    raw = (phrase or "").strip()
    # The player's OWN group words first (park_words/groups.txt: 'the oldies =
    # elders'), longest phrase first, so they can even override a built-in.
    _gw = _load_group_words()
    for _ph in sorted(_gw, key=len, reverse=True):
        raw = re.sub(r"\b" + re.escape(_ph) + r"\b", _gw[_ph], raw, flags=re.I)
    # 'little ones' / 'wee ones' -> the baby group (not everyone). 'grown ups'
    # / 'old timers' -> the adult / elder groups (the two-word forms the
    # single-word stage table can't catch).
    raw = _LITTLE_ONES_RE.sub("babies", raw)
    for _ph in _stage_names():              # 'the big ones' -> 'the big-ones'
        if "-" in _ph:
            raw = re.sub(r"\b%s\b" % re.escape(_ph.replace("-", " ")), _ph,
                         raw, flags=re.I)
    raw = re.sub(r"\bgrown\s+ups?\b", "adults", raw, flags=re.I)
    raw = re.sub(r"\bold\s+timers?\b", "elders", raw, flags=re.I)
    low = raw.lower()
    if not low:
        return None
    # 'the park' / 'the whole park' / 'park' == the whole park (it IS the
    # whole game), so it reads as 'everyone, everywhere'.
    _bare = _strip_lead(low, ("the", "whole", "my")).strip()
    if _bare == "park":
        return ""
    # 'the village' / 'sanctuary' / 'the den' / 'the nursery' as a WHOLE place
    # -- reuse the existing 'in <place>' location machinery so 'care for the
    # village' works just like 'look village' does. The synonyms come from
    # park_words/views.txt (target 'village' or 'den'), so an operator can add
    # their own ('the meadow = village', 'the crib = den').
    _place = _load_view_words().get(_bare)
    if _place == "village":
        return "in the village"
    if _place == "den":
        return "in the den"
    # The whole phrase is itself an 'everyone' word -> the entire park.
    if _is_everyone_word(low):
        return ""
    words = low.split()
    # 'all …' / 'every …' / 'each …' -- a determiner followed by a category.
    if words[0] in _load_grouping_words()[0]:
        rest = raw.split(None, 1)
        tail = rest[1].strip() if len(rest) > 1 else ""
        # 'all of the cats' -> 'the cats'
        return _strip_lead(tail, ("of",))
    # A leading 'everyone'/'critters'/'little ones' word, then a scope
    # ('everyone in Indoor 1', 'the critters in the barn').
    everyone_words = _load_everyone_words()
    for n in (2, 1):  # match a two-word everyone term ('little ones') first
        if len(words) > n and " ".join(words[:n]) in everyone_words:
            parts = raw.split(None, n)
            return parts[n].strip() if len(parts) > n else ""
    # Determiner-less groups people actually type: 'elder cats',
    # 'male chickens', '3 cats from the village'. Only fires when the whole
    # filter portion is known group vocabulary (see _bare_group_scope), so a
    # creature's name is never mistaken for a group.
    return _bare_group_scope(raw)


def _as_room_type(word):
    w = word.strip()
    if w.lower().endswith(" rooms"):
        w = w[:-6]
    elif w.lower().endswith(" room"):
        w = w[:-5]
    # No loose synonyms here (group scoping) -- exact names + taught words only,
    # so 'the wild ones' / a creature named 'Home' isn't read as a room type.
    return _resolve_room_type(w, synonyms=False)


def _resolve_group_location(state, loc):
    """Resolve the 'in <where>' part of a group phrase to the rooms it spans.

    Returns (rooms, include_village, location_label, error). `loc` == '' means
    the whole park (every room; village folded in by the caller's own
    include_village flag). Otherwise it's a room, a room-type, or the village.
    May raise _Ambiguous for a genuinely ambiguous room name."""
    all_rooms = state.get("rooms", [])
    if loc == "":
        return all_rooms, None, "", None
    s = _strip_lead(loc, ("the", "of"))
    if (s.lower() in ("village",)
            or s.lower() == _strip_lead(_village_name(state).lower(), ("the",)).strip()):
        return [], "only", _village_name(state), None
    if (s.lower() in ("den",)
            or s.lower() == _strip_lead(_den_name(state).lower(), ("the",)).strip()):
        return [], "den", _den_name(state), None
    room = _resolve_room(state, s)
    if room is not None:
        return [room], False, room["name"], None
    rtid = _as_room_type(s)
    if rtid is not None:
        return ([r for r in all_rooms if r.get("type") == rtid], False,
                f"the {rtid} rooms", None)
    return None, None, None, (
        f"I couldn't find a room called '{loc}'. Try a room name, a room type "
        "like 'indoor', or 'village'.")


def _peel_room_name(state, tokens):
    """Pull a room NAME out of a group's filter words.

    Returns (loc, remaining_tokens). `loc` is '' when no room name is in
    there. Matches the longest run of tokens at either END of the phrase --
    'data center elders' (room first) and 'elders data center' (room last)
    are both natural, and both used to fail.

    Article-agnostic via `_name_key`, so 'the data center' and 'data center'
    are the same room. Longest match wins, so a park with both 'the meadow'
    and 'the meadow annex' resolves the longer one rather than stopping at
    the shorter. Consuming EVERY token is allowed: 'all the data center'
    means everyone in it.
    """
    if not tokens:
        return "", tokens
    by_key = {}
    for r in state.get("rooms", []) or []:
        nm = r.get("name") or ""
        if nm:
            by_key.setdefault(_name_key(nm), nm)
    # The village and the den are places you can scope a group to, and 'here'
    # resolves to one of their names when you're standing there -- so 'pet
    # everyone here' in the village arrives as 'everyone <village name>' and
    # has to peel the same way a room name does. Their own words come from
    # park_words/places.txt, so a keeper's name for the village works too.
    for nm in (_village_name(state), _den_name(state)):
        if nm:
            by_key.setdefault(_name_key(nm), nm)
    for word, target in (_load_place_words() or {}).items():
        if target == "village":
            by_key.setdefault(_name_key(word), _village_name(state))
        elif target == "den":
            by_key.setdefault(_name_key(word), _den_name(state))
    if not by_key:
        return "", tokens
    for span in range(len(tokens), 0, -1):
        head = _name_key(" ".join(tokens[:span]))
        if head in by_key:
            return by_key[head], tokens[span:]
        tail = _name_key(" ".join(tokens[len(tokens) - span:]))
        if tail in by_key:
            return by_key[tail], tokens[:len(tokens) - span]
    return "", tokens


def _group_filter_did_you_mean(token, state=None):
    """One mistyped describing word inside a group -- 'all the belovid ones',
    'look all meeters', 'pet all the baby browniesl'.

    Raises _DidYouMean when something's close, so 'yes' re-runs the line with
    just that word fixed; returns None when nothing is, and the caller falls
    through to its plain "I couldn't tell what that means" reply.

    This gap was worth finding the slow way. Read as single commands, the log's
    'look all meeters' turns look like ordinary typos. Read as EPISODES -- the
    turns either side -- they're the same wall on four separate nights: type it,
    get a flat refusal listing filters, mistype the correction, give up and ask
    a completely different way. _did_you_mean_group already existed and does
    exactly this job, but it never ran here: once the phrase is group-SHAPED
    ('all ...'), resolution comes down this path, and this path only ever
    returned a sentence. A sentence you cannot say yes to is a dead end, which
    is the whole reason CLAUDE.md's rule is RAISE, never return.

    Meter names are candidates too, because 'look all meeters' is asking to SEE
    the meters, and the near-miss for it lives in the meter vocabulary rather
    than the group words.
    """
    token = (token or "").strip().lower()
    if len(token) < 3:
        return None
    cands = set(_group_vocabulary())
    if state is not None:
        try:
            cands.update(_near_meters(state, token) or [])
        except Exception:
            pass                       # a meter lookup must never break a group
    # 0.75 is not a fresh guess -- it's the cutoff _did_you_mean_group already
    # uses, and every typo in the real play log clears it: belovid->beloved
    # .86, meeters->meters .92, browniesl->brownies .94, mail->male .75.
    near = [w for w in difflib.get_close_matches(token, sorted(cands), n=3,
                                                 cutoff=0.75) if w != token]
    # 'browniesl' matches BOTH 'brownies' and 'brownie', and "did you mean
    # brownies and brownie?" is two answers to a question with one answer --
    # exactly the sort of clutter the cog-acc rules exist to keep out of a
    # reply. difflib hands these back closest-first, so keeping the first of
    # any singular/plural pair keeps the better one.
    trimmed = []
    for w in near:
        if any(w.startswith(k) or k.startswith(w) for k in trimmed):
            continue
        trimmed.append(w)
    near = trimmed
    if not near:
        return None
    raise _DidYouMean(
        _say("dym_group_filter",
             "I couldn't tell what '{token}' means in that group. Did you mean "
             "{options}? Say yes, or name the one you mean.",
             token=token, options=_join_readable(near)),
        miss=token, options=near)


def _resolve_group_filters(tokens, state=None):
    """Turn the descriptive tokens of a group phrase into a filter dict --
    'young male cats' -> {'stage':'baby','sex':'M','species':'cat'}. Returns
    (filters, error): error is set when a word isn't a known attribute,
    species, or filler.

    `state` is optional and only used to offer a near-miss suggestion; without
    it the behaviour is exactly as before.
    """
    filters = {}
    sex_labels = _species_sex_words()
    # Read the operator's describing / grouping words once for the whole phrase
    # rather than per token.
    _sexd, _staged, _moodd, _bondd = _load_describing_words()
    _filler, _own = _load_grouping_words()[1], _stage_names()
    for t in tokens:
        if t in _filler or (t == "and" and "colors" in filters):
            continue
        if t in _own:
            filters["stage"] = _own[t]
        elif t in tff_vocab.YOUNG_WORDS:
            filters.update(stage="baby", species=_resolve_species(t))
        elif t == "disabled":
            filters["disabled"] = True
            filters.setdefault("said", []).append(t)
        elif t in _sexd:
            filters["sex"] = _sexd[t]
        elif t in _staged:
            filters["stage"] = _staged[t]
        elif t in _moodd:
            filters["mood"] = _moodd[t]
        elif t in _bondd:
            filters["bond"] = _bondd[t]
        elif t in sex_labels:
            sx, sid = sex_labels[t]
            filters["sex"] = sx
            filters["species"] = sid
        else:
            sid = _resolve_species(t)
            if sid is not None:
                filters["species"] = sid
            elif set(t.split("-")) <= _colour_words():
                filters.setdefault("colors", set()).update(t.split("-"))
                filters.setdefault("said", []).append(t)
            else:
                # Offer the near miss FIRST, as an answerable question. Only if
                # nothing's close do we fall back to listing what you can say.
                _group_filter_did_you_mean(t, state)
                # Was a raw f-string -- a player-visible line with no way to
                # reword it. It also listed every filter EXCEPT a room name,
                # which is what the person typing it usually meant.
                return None, _say(
                    "group_filter_unknown",
                    "I couldn't tell what '{token}' means in that group. You "
                    "can pick by age (baby / adult / elder), sex (male / "
                    "female), mood (lonely), colour (grey / white), species "
                    "(cats / rabbits), or a room's name.", token=t)
    return filters, None


def _several_kinds(state, phrase, include_village):
    """'the cats and dogs', 'Rex and the kittens': everybody in every part, or
    None when it isn't that. The last kind named used to win, and a name nobody
    has was dropped without a word."""
    parts = [p.strip() for p in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+",
                                         (phrase or "").strip(), flags=re.I)]
    if len(parts) < 2 or not all(parts):
        return None
    everyone = {_name_key(c.get("name", "")): (c, w) for w, there in [
        *((r, r["creatures"]) for r in state["rooms"]),
        ("village", state.get("village", [])), ("den", state.get("den", []))]
        for c in there}
    if _name_key(phrase) in everyone:
        return None
    # A place at the end is for all of them: 'cats and dogs in the pond'.
    place = re.search(r"\s(?:in|from)\s.*$", parts[-1], re.I)
    stages = {**_load_describing_words()[1], **_stage_names()}
    found, unknown = [], []
    for part in parts:
        if _name_key(part) in everyone and not {part.lower()} <= _colour_words():
            cat, where = everyone[_name_key(part)]
            found.append({"label": cat["name"], "pairs": [(cat, where)],
                          "rooms": [where] if isinstance(where, dict) else [],
                          "refill_meters": False, "one": True})
            continue
        if place and not re.search(r"\s(?:in|from)\s", part, re.I):
            part += place.group(0)
        kind = re.split(r"\s(?:in|from)\s", part, flags=re.I)[0].split()[-1].lower()
        if (_resolve_species(kind) or kind in _load_everyone_words()
                or kind in stages and kind.endswith("s")):
            group = _resolve_collective(state, "all " + _strip_lead(
                part, ("all", "the", "every")), include_village=include_village)
            if group and not group.get("error"):
                found.append(group)
                continue
        unknown.append(part)
    if unknown:
        # Only when somebody WAS named: 'grey and white cats' is one group.
        if not any(g.get("one") for g in found) or any(
                _resolve_creature(state, u)[0] for u in unknown):
            return None
        return {"error": _say(
            "group_name_unknown", "I don't know who {who} is, so I haven't done "
            "anything yet. Say it again with the right name, or without them.",
            who=_join_readable(unknown))}
    pairs = {id(c): (c, w) for g in found for c, w in g["pairs"]}
    rooms = {r["id"]: r for g in found for r in g["rooms"]}
    return {"label": _join_readable([g["label"] for g in found]),
            "named": all(g.get("one") for g in found),
            "pairs": list(pairs.values()), "rooms": list(rooms.values()),
            "refill_meters": any(g["refill_meters"] for g in found)}


def _family_of(state, phrase):
    """'Luna's babies', 'lunas sisters', 'the friends of Luna' as a group, or
    None. The game knew all of this and showed it on Luna's card, but 'pet
    Luna's babies' petted Luna. Who counts as what is FAMILY_TIERS' business."""
    low = _strip_lead((phrase or "").strip().lower(), ("all", "the", "every"))
    said = re.fullmatch(r"(?P<who>.+?)['\u2019]?(?P<s>s)['\u2019]? (?P<rel>[a-z]+)"
                        r"|(?P<rel2>[a-z]+) of (?P<who2>.+)", low)
    rel = said and (said["rel"] or said["rel2"])
    if not rel or rel not in tff_vocab.FAMILY_WORDS:
        return None
    whose = said["who"] or said["who2"]
    everyone = [(c, r) for r in state["rooms"] for c in r["creatures"]] + [
        (c, "village") for c in state.get("village", [])] + [
        (c, "den") for c in state.get("den", [])]
    them = next((c for name in (whose, whose + "s") for c, _w in everyone
                 if _name_key(c.get("name", "")) == _name_key(name)), None)
    if them is None:
        return None
    (tier, sex), rows = tff_vocab.FAMILY_WORDS[rel], family_tiers()
    _key, mine, theirs, *_words = next(r for r in rows if r[0] == tier)
    pairs = [(c, w) for c, w in everyone if c is not them
             and sex in (None, c.get("sex"))
             and handle_ids(them, mine) & handle_ids(c, theirs)]
    return {"label": _say("group_label_family", "{name}'s {what}",
                          name=them["name"], what=rel), "pairs": pairs,
            "rooms": [w for _c, w in pairs if isinstance(w, dict)],
            "refill_meters": False}


def _resolve_collective(state, phrase, *, include_village=False):
    """Resolve a group phrase to the creatures it covers, for the bulk care /
    bulk move verbs. Groups can filter by species, age-stage, sex, and mood,
    and scope to a room / room-type / village -- e.g. 'all the lonely cats',
    'all the young males in Indoor 1', 'everyone in the outdoor rooms'.

    Returns None when `phrase` isn't a collective phrase at all (so the caller
    keeps its existing single-target behaviour). Otherwise returns a dict:

        {'label': str,                 # human name for the group
         'pairs': [(cat, location)],   # location = room dict, or 'village'
         'rooms': [room, ...],         # rooms the group spans (meter refills)
         'refill_meters': bool}        # whether care should top up room meters

    or {'error': msg} when the phrase IS a group but a word / room can't be
    resolved. May raise _Ambiguous (from _resolve_room) when a room name is
    genuinely ambiguous -- command() catches it and asks which one."""
    family = _family_of(state, phrase)
    if family is not None:
        return family
    several = _several_kinds(state, phrase, include_village)
    if several is not None:
        return several

    # A creature's OWN NAME beats a species word. This is the documented
    # precedence (room name > place > creature > kind word) and the group path
    # was quietly ignoring it for a bare single name, because the list check
    # above deliberately needs two or more.
    #
    # From the keeper's park, 2026-08-10. A glade held a sprite called Glimmer,
    # and the room's own line said so -- "A bit of fuss wouldn't go amiss in
    # here, Glimmer most of all" -- and then:
    #
    #     > pet Glimmer
    #       All the glimmers -- no one to care for there right now.
    #
    # The park named someone, was asked for them by that name, and answered
    # about a species instead. Naming a creature after a species is refused
    # now, but that guard came later than the creature: a name pool can hand
    # one out, and a species can be invented after the animal was named.
    #
    # Returning None means "not a group phrase", so the caller's ordinary
    # single-target path takes it -- which is the path that finds them.
    _bare = (phrase or "").strip().lower()
    if _bare:
        _same = [c for c in tff_engine.all_creatures(state)
                 if (c.get("name") or "").strip().lower() == _bare]
        if len(_same) == 1:
            return None

    # 'the expecting' / 'pregnant ones' / 'due' -- the parents from state's
    # expecting records, returned as a real group so every verb that takes a
    # group works uniformly: 'pet expecting', 'move expecting to Indoor 1',
    # 'list expecting'. Play log had 'pet expecting' answered as "I don't
    # know 'expecting' yet" -- a wall on a word the game USES in its own
    # announcements. look/list already had hardcoded expecting views that
    # fire BEFORE this, so their pair-summary output is unchanged. The word
    # set comes from park_words/views.txt so an operator can add their own
    # ('up-the-duff = expecting') without touching code.
    _bare_exp = _strip_lead((phrase or "").strip().lower(),
                            ("all", "the", "every", "my")).strip()
    _bare_exp = re.sub(r"\s+ones?$", "", _bare_exp).strip()
    if _load_view_words().get(_bare_exp) == "expecting":
        parent_ids = set()
        for rec in tff_engine.unborn(state):
            for baby in rec.get("babies") or []:    # who it is, is on each baby
                parent_ids.update(baby.get("parent_ids") or [])
        pairs = [(c, r) for r in state.get("rooms", [])
                 for c in r.get("creatures", []) if c.get("id") in parent_ids]
        rooms_touched = list({r["id"]: r for _c, r in pairs}.values())
        pairs += [(c, "village") for c in state.get("village", [])
                  if c.get("id") in parent_ids]
        return {"label": "the expecting pairs",
                "pairs": pairs,
                "rooms": rooms_touched,
                # Meter-refill is a ROOM thing; the expecting pairs are a set
                # of specific creatures scattered across rooms, so a bare
                # 'care for expecting' should pet them without also topping
                # up meters in every room they happen to sit in.
                "refill_meters": False}
    scope = _parse_collective_scope(phrase)
    if scope is None:
        return None

    tokens = scope.split()
    # Optional leading count ('3 cats', 'two hens', 'a couple of cats' -> at
    # most that many).
    limit, tokens = _peel_count(tokens)
    # Split off a location clause. 'from' is accepted as a synonym for 'in'
    # ('cats from the village' == 'cats in the village') — people reach for
    # either. The rest is filters.
    lowered = [t.lower() for t in tokens]
    loc_kw = next((k for k in ("in", "from") if k in lowered), None)
    if loc_kw is not None:
        cut = lowered.index(loc_kw)
        filter_tokens = lowered[:cut]
        loc = " ".join(tokens[cut + 1:]).strip()
    else:
        filter_tokens = lowered
        loc = ""
    # A room NAME sitting among the filter words ('all the data center elders',
    # 'all elders data center') is a location too. Without this it reached the
    # filter reader, which knows about ages and species and nothing else, and
    # answered "I couldn't tell what 'data' means in that group" -- while
    # listing the filters you CAN use and never mentioning rooms, so the reply
    # sent you looking in the wrong place entirely. 'in <room>' worked the
    # whole time; putting the room first is just as ordinary English.
    # Names are checked BEFORE type words, the same precedence a bare room
    # lookup uses: a real name always beats a type word buried inside it.
    if not loc:
        loc, filter_tokens = _peel_room_name(state, filter_tokens)
    # A room-type word in the filter portion ('indoor cats', 'the aquatic
    # ones') is really a location — pull it out so it scopes to those rooms
    # rather than failing as an unknown filter word.
    if not loc:
        rt = [t for t in filter_tokens if _as_room_type(t)]
        if rt:
            loc = rt[0]
            filter_tokens = [t for t in filter_tokens if t not in rt]
    # 'the park' is the whole park — treat 'in the park' like the whole-park
    # scope so the village and den fold in, not just the rooms.
    if loc and _strip_lead(loc.lower(), ("the", "whole")).strip() == "park":
        loc = ""

    filters, ferr = _resolve_group_filters(filter_tokens, state)
    if ferr:
        return {"error": ferr}
    src_rooms, village_mode, loc_label, lerr = _resolve_group_location(state, loc)
    if lerr:
        return {"error": lerr}

    # Which creatures the group actually covers.
    pairs = []
    if village_mode not in ("only", "den"):
        for room in src_rooms:
            for c in room.get("creatures", []):
                if _creature_matches(c, filters, room=room):
                    pairs.append((c, room))
    # Village creatures join when the scope is the whole park (and the caller
    # allows it, e.g. move) or when the village was named explicitly.
    if village_mode == "only" or (loc == "" and include_village):
        for c in state.get("village", []):
            if _creature_matches(c, filters):
                pairs.append((c, "village"))
    # Den families join the same way — named explicitly ('care for everyone
    # in the den') or folded into a whole-park scope.
    if village_mode == "den" or (loc == "" and include_village):
        for c in state.get("den", []):
            if _creature_matches(c, filters):
                pairs.append((c, "den"))

    # A leading count caps how many the group covers ('3 cats from the
    # village' moves at most three). Meter refills stay off for a counted
    # group (it's a targeted subset, not a whole room).
    everyone = pairs
    if limit is not None:
        pairs = pairs[:limit]

    if not pairs:
        lots = _tucked_called(state, phrase)
        if lots:
            return {"error": _tucked_said(state, lots)}
    if filters:
        label = _group_label(filters, loc_label)
    elif loc_label:
        label = f"everyone in {loc_label}"
    else:
        label = "everyone"
    if limit is not None:
        base = re.sub(r"^(all the |all |everyone(?: in)? )", "", label).strip()
        label = f"{limit} of the {base}" if base else f"{limit} creatures"

    return {"label": label, "pairs": pairs, "rooms": list(src_rooms),
            "limit": limit, "everyone": everyone,
            "refill_meters": not filters and limit is None}


def _tucked_called(state, phrase):
    """The lots tucked away that this names: by what they are ('the eggs', 'bird
    eggs in Aviary 1'), or by the name of somebody in a cocoon."""
    low, _, place = _strip_lead((phrase or "").strip(" .,!?").lower(), (
        "all", "the", "my", "every", "any", "for", "with", "by")).partition(" in ")
    room = _resolve_room(state, place) if place else None
    out = []
    for lot in tff_engine.tucked_away(state):
        stage = _tucked_stage(lot)
        words = {stage, tff_engine.pluralize(stage, 2)}
        words |= {"%s %s" % (_species_word(lot["species"]), w) for w in words}
        if lot.get("known"):
            words.add(lot["babies"][0]["name"].lower())
        if low in words and (not room or lot.get("room_id") == room["id"]):
            out.append(lot)
    return out


def _tucked_stage(lot):
    """What their stage is called: 'egg'."""
    stages = tff_engine.tff_stages.stages_of(
        (SPECIES_DATA.get(lot["species"]) or {}).get("spec", {}))
    return next((s["name"].lower() for s in stages if s["key"] == lot["tucked"]),
                lot["tucked"])


def _tucked_words(lots):
    """'3 bird eggs (about 2 hours to go), and Pip in a cocoon'. One piece for
    all of a kind, however many lots they came in: it's read out on every look."""
    kinds = {}
    for lot in lots:
        kinds.setdefault((lot["species"], _tucked_stage(lot), bool(
            lot.get("known"))), []).append(lot)
    said = []
    for (species, stage, known), some in kinds.items():
        inside = [baby["name"] for lot in some for baby in lot["babies"]]
        # Twins share an egg, and nobody knows until it hatches.
        n = len({tff_engine.one_birth(b) for lot in some for b in lot["babies"]})
        left = min(lot.get("due_at", 0) for lot in some) - time.time()
        stages = tff_engine.pluralize(stage, n)
        what = _say("tucked_named", "{names} in {stage}",
                    names=_cap_and_tally(inside, "one"),
                    stage=stages if n > 1 else "%s %s" % (_an(stage), stage)
                    ) if known else _say(
            "tucked_some", "{n} {kind} {stage}", n=n, kind=_species_word(species),
            stage=stages)
        said.append(what + (_say(
            "tucked_when", " (about {time} to go)", time=tff_engine.format_age_for_list(
                left, under_minute_label=_say("tucked_soon", "a minute")))
            if left > 0 else _say("tucked_waiting", " (waiting for somewhere to live)")))
    return _cap_and_tally(said, "one")


def _tucked_said(state, lots):
    """Where each of them is, a line for each place."""
    where = {}
    for lot in lots:
        where.setdefault(lot.get("room_id"), []).append(lot)
    names = {r["id"]: r["name"] for r in state.get("rooms", [])}
    return "\n".join(_say("tucked_where", "Tucked away in {place}: {what}.",
                          place=names.get(rid) or _say("tucked_safe", "a safe place"),
                          what=_tucked_words(some)) for rid, some in where.items())


def _did_you_mean_creature(state, phrase):
    """A helpful 'no match' reply instead of a dead end: offer the closest
    interpretations so a near-miss self-corrects next turn. Suggests a group
    form when the phrase looks group-shaped, and the nearest creature names.
    This is the safety net under the parser — most natural phrasings now just
    work (see _bare_group_scope); this catches the genuine misses."""
    lots = _tucked_called(state, phrase)
    if lots:
        return _tucked_said(state, lots)
    p = (phrase or "").strip()
    low = p.lower()
    parts = []
    toks = re.findall(r"[a-z0-9']+", low)
    # One typo'd GROUP word ('mail glimmers', 'the elderr cats') gets a real
    # correction before anything else -- otherwise it fell through to a guess
    # about rooms, which reads as the game misunderstanding the whole request.
    # Raises _DidYouMean when it has a guess; returns None to fall through.
    _did_you_mean_group(p)
    # Only suggest a group form when a MEANINGFUL group word is present
    # (a filter / bond / species / room-type) — not a bare count or filler,
    # so 'two cats' never suggests 'all the two cats'.
    def _meaningful(t):
        return (t in _sexw() or t in _stagew() or t in _moodw()
                or t in _bondw() or t in _species_sex_words()
                or _as_room_type(t) is not None
                or _resolve_species(t) is not None)
    # 'indoor 8' is a room-type word plus a NUMBER -- that names one specific
    # room, not a group, so offering 'all the indoor 8' was nonsense the
    # player couldn't act on. (Straight from the play log: 'rename indoor 8
    # to Indoor 1' answered with exactly that.) Let it fall through to the
    # room suggestions the caller adds instead.
    room_shaped = (any(_as_room_type(t) is not None for t in toks)
                   and any(t.isdigit() for t in toks))
    if not room_shaped and any(_meaningful(t) for t in toks):
        parts.append(f"the group \"all the {p}\"")
    names = [c.get("name", "") for c in tff_engine.all_creatures(state) if c.get("name")]
    near = [n for n in names if low and (low in n.lower() or n.lower() in low)]
    if not near:
        near = difflib.get_close_matches(p, names, n=3, cutoff=0.6)
    near = list(dict.fromkeys(near))[:4]
    if near:
        # OR, not AND: these are alternatives to choose between, and "did you
        # mean a creature named Mianie and Lumine? Say yes" reads as though
        # both are the answer, leaving "say yes" pointing at nothing you can
        # identify. A bare 'yes' takes the closest, which is only a sensible
        # offer if the sentence says the names are a choice.
        parts.append("a creature named " + _join_or(near))
    if parts:
        msg = _say("dym_creature", "I couldn't find '{token}'. Did you mean "
                                   "{options}? Say yes, or name the one you "
                                   "mean.", token=p, options=" or ".join(parts))
        # Concrete near-names -> make it answerable: raise so command() remembers
        # the original line and the player can just type one of the names.
        if near:
            raise _DidYouMean(msg, miss=p, options=near)
        return msg
    return _say("miss_creature_generic",
                "I couldn't find '{token}'. Try a creature's name, a group like "
                "'all the cats', 'the elder ones', or '3 hens from the village', "
                "or a place like 'the village' or 'the den'.", token=p)


def _near_rooms(state, phrase):
    """The room names closest to `phrase` (substring either way first, then a
    fuzzy match). Empty when nothing is close -- so a caller can tell a room
    mistype ('outdor 3') from a genuine non-room word ('bunnies')."""
    p = (phrase or "").strip().lower()
    names = [r.get("name", "") for r in state.get("rooms", []) if r.get("name")]
    if not p or not names:
        return []
    near = [n for n in names if p in n.lower() or n.lower() in p]
    if near:
        # Substring hits come out unordered; closest first (see below).
        near.sort(key=lambda n: difflib.SequenceMatcher(
            None, p, n.lower()).ratio(), reverse=True)
        return list(dict.fromkeys(near))[:3]

    # A near-miss on a room TYPE ('outdor 3') is a STRONGER signal than a loose
    # fuzzy hit on a name, so it's tried first. This only bites once rooms are
    # renamed: with the outdoor room called 'the front yard', nothing resembles
    # 'outdor 3' by name, so the guess landed on 'Indoor 2' -- confidently, and
    # a different type entirely.
    words = re.findall(r"[a-z]+", p)
    types = {tid.lower() for tid in ROOM_TYPES}
    want_num = next((w for w in re.findall(r"\d+", p)), None)
    for w in words:
        if len(w) < 4:
            continue
        hit = difflib.get_close_matches(w, sorted(types), n=1, cutoff=0.8)
        if not hit:
            continue
        rooms = [r.get("name", "") for r in state.get("rooms", [])
                 if str(r.get("type", "")).lower() == hit[0] and r.get("name")]
        # 'indor 2' means a particular one -- float any room carrying that
        # number, so a bare 'yes' (which takes the first) lands on it.
        if want_num:
            rooms.sort(key=lambda n: want_num not in n)
        if rooms:
            return list(dict.fromkeys(rooms))[:3]

    # Without the word they all share: 'living room' is as near to 'server room'
    # as to anything, by the 'room' of it.
    bare = lambda n: re.sub(r"\s+room\b", "", n.lower()) or n.lower()
    matched = [n.lower() for m in difflib.get_close_matches(
        bare(p), [bare(n) for n in names], n=3, cutoff=0.5)
        for n in names if bare(n) == m]
    # Keep difflib's ORDER -- it ranks by closeness, and rebuilding the list by
    # walking `names` threw that away and handed back park order instead.
    # 'Indoor 1' answered "did you mean Indoor 2, Outdoor 3, and Indoor 8?",
    # burying the obvious near-miss behind two worse ones -- and a bare 'yes'
    # takes the FIRST, so bad ranking picked the wrong room too.
    by_lower = {n.lower(): n for n in names}
    return list(dict.fromkeys(
        by_lower[m] for m in matched if m in by_lower))[:3]


def _did_you_mean_room(state, phrase):
    """A helpful 'no such room' reply: offer the closest room names instead of
    a dead end, so a mistype ('breed outdoor 6', 'glaid 4') self-corrects next
    turn rather than stalling on 'there's no room called ...'."""
    p = (phrase or "").strip()
    names = [r.get("name", "") for r in state.get("rooms", []) if r.get("name")]
    if not names:
        return _say("miss_room_none_yet",
                    "There's no room called '{token}' - there aren't any rooms "
                    "yet. Dig for materials and build one first.", token=p)
    near = _near_rooms(state, phrase)
    if near:
        raise _DidYouMean(
            _say("dym_room", "There's no room called '{token}'. Did you "
                             "mean {options}? Say yes, or name the one you "
                             "mean.", token=p, options=_join_readable(near)),
            miss=p, options=near)
    return _say("miss_room_list",
                "There's no room called '{token}'. Your rooms are: {options}.",
                token=p, options=", ".join(names))


# Said about somebody, and never part of a name.
_NOBODY_BY_NAME = ("it", "me", "him", "her", "them", "us", "he", "she", "they",
                   "we", "you", "i")


def _resolve_creature(state, name):
    """Return (cat, location) where location is the room dict or the string
    'village'; (None, None) if not found. Exact name match first, then a
    substring fallback ('pet Juna please' -> Juna) -- but only when exactly
    one distinct creature is named, so an ambiguous phrase doesn't silently
    act on just one of several."""
    if not name:
        return None, None
    key = name.strip().lower()
    everyone = [((c, w), c.get("name", "")) for w, there in [
        *((r, r.get("creatures", [])) for r in state.get("rooms", [])),
        ("village", state.get("village", [])), ("den", state.get("den", []))]
        for c in there]
    exact = next((at for at, n in everyone if n.lower() == key), None)
    if exact:
        return exact
    # Substring fallback: a creature name buried in a longer PHRASE -- as a
    # whole word, not as letters inside a longer one. See _name_in_phrase.
    cands = [(at, n) for at, n in everyone if _name_in_phrase(n, key)]
    if cands:
        survivors = _disambiguate(cands)
        if len(survivors) == 1:
            return survivors[0][0]  # (cat, location)
        # The phrase named two or more creatures ('pet Juna and Otiscuit') --
        # ask which one instead of acting on just one.
        raise _Ambiguous("creature", [n for _, n in survivors])
    # The typed word is a PARTIAL of one or more creature names ('wis' ->
    # Wisker / Wisp). One resolves; two or more ask which one.
    # Never by letters in the middle: 'it' is in Kit, and 'pet him' petted
    # Chimer. Those are asked about instead.
    partial = [] if key in _NOBODY_BY_NAME else _partial_matches(everyone, key)
    if len(partial) == 1:
        return (partial[0][0] if partial[0][1].lower().startswith(key)
                else (None, None))
    if len(partial) >= 2:
        names = [n for _, n in partial]
        if len(names) > PARTIAL_MATCH_CAP:
            # Ask as normal, reading out only the first few, and say how many
            # there were. A four-name choice stays a four-name choice this way;
            # only the reading-out is bounded.
            raise _Ambiguous("creature", names[:PARTIAL_MATCH_CAP],
                             too_many=len(names), word=key)
        raise _Ambiguous("creature", names)
    return None, None


def _load_meter_words():
    """Read park_words/meters.txt (seed on first access): 'word = meter' per
    line -> {word_lower: target_lower}. The target is matched against a room's
    real meters (by key / label / label's first word) at use time, so a taught
    word only resolves in rooms that actually have that meter. Read fresh."""
    out = {}
    for word, target in tff_vocab.word_pairs(_vocab_meters_path(), _meters_template()):
        word = _strip_lead(word.strip().lower(), ("the", "a", "an")).strip()
        target = target.strip().lower()
        if word and target:
            out[word] = target
    return out


def _room_meter_aliases(room):
    """{alias_lower: meter_key} for a room's meters -- the key, its label, and
    the label's first word ('water quality' also answers to 'water'), so a
    player can name a meter however the game printed it. Then the player's OWN
    taught words (park_words/meters.txt) are overlaid, but only where they match
    a meter this room actually has."""
    rtype = room.get("type", "indoor")
    out = {}
    meter_targets = {}   # {key: {its matchable words}} for the taught overlay
    for key in room.get("meters", {}):
        out[key.lower()] = key
        label = _meter_label(rtype, key).lower()
        out[label] = key
        first = label.split()[0] if label.split() else label
        out.setdefault(first, key)
        meter_targets[key] = {key.lower(), label, first}
    for word, target in _load_meter_words().items():
        for key, matchable in meter_targets.items():
            if target in matchable:
                out[word] = key
                break
    return out


def _resolve_meter_target(state, phrase, who=""):
    """Detect a SINGLE-meter request -- 'refill the water in Glade 4', "top up
    Glade 4's spring", or a bare 'refill the seed' when only one room has it.
    Returns (room, meter_key), or None when it isn't a single-meter phrase (so
    group phrases like 'everyone in Indoor 1' and plain room care fall through
    untouched). May raise _Ambiguous when a bare meter name lives in two rooms."""
    p = (phrase or "").strip()
    if not p:
        return None
    forms = []
    m = re.search(r"^(.*?)\s+in\s+(.+)$", p, re.I)      # 'water in Glade 4'
    if m:
        forms.append((m.group(1), m.group(2)))
    m = re.search(r"^(.+?)'s\s+(.+)$", p)               # "Glade 4's spring"
    if m:
        forms.append((m.group(2), m.group(1)))
    for meter_part, room_part in forms:
        room = _resolve_room(state, room_part.strip())  # may raise _Ambiguous
        if room is None:
            continue
        mp = _strip_lead(meter_part.strip().lower(),
                         ("the", "a", "an", "its")).strip()
        mk = _room_meter_aliases(room).get(mp)
        if mk:
            return room, mk
        return None  # room named, but the word isn't a meter -> not a meter req
    # Bare meter name, no room. If you're STANDING in a room that has that
    # meter, that's the one you mean -- asking "which room did you mean?" of
    # someone who is visibly in one is the game forgetting where you are. It
    # asked that on a bare `fill water` in a 25-room park, listing every room
    # including the one they were standing in.
    mp = _strip_lead(p.lower(), ("the", "a", "an")).strip()
    standing = _here_room(state, who)
    if standing is not None:
        mk = _room_meter_aliases(standing).get(mp)
        if mk:
            return standing, mk
    # Otherwise: the one room that has it, or ask when several do.
    hits = [(r, _room_meter_aliases(r).get(mp)) for r in state.get("rooms", [])]
    hits = [(r, k) for r, k in hits if k]
    if len(hits) == 1:
        return hits[0]
    if len(hits) >= 2:
        raise _Ambiguous("room", [r.get("name", "?") for r, _ in hits])
    return None


def _strip_all_scope(phrase):
    """Peel an 'everywhere' / 'all rooms' scope off a meter phrase. Returns
    (core, is_all): 'water everywhere' -> ('water', True); 'all water' ->
    ('water', True); 'water in Glade 4' -> unchanged, False."""
    p = (phrase or "").strip()
    low = p.lower()
    m = re.search(r"^(.*?)\s+in\s+(?:all|every|each)\s+(?:the\s+)?rooms?\s*$", low)
    if m:
        return p[:m.end(1)].strip(), True
    for w in sorted(_load_everywhere_words(), key=len, reverse=True):
        if low.endswith(" " + w):
            return p[:len(p) - len(w) - 1].strip(), True
    m = re.match(r"^(?:all|every|each)\s+(?:the\s+)?(.+)$", low)
    if m:
        return p[m.start(1):].strip(), True
    return p, False


def _resolve_all_rooms_meter(state, phrase):
    """'fill water everywhere' / 'fill all water' / 'top up the water in all
    rooms' -> the meter WORD to top up in EVERY room that has one by that name;
    None when this isn't an all-rooms meter phrase.

    Returns the WORD, not a key, on purpose: room types name their meters
    differently (a glade's 'spring' and an indoor room's 'water' are different
    keys), so each room resolves the word for itself at use time. Verifying the
    remainder really names a meter is also what keeps 'all cats' out of here."""
    core, is_all = _strip_all_scope(phrase)
    if not is_all or not core:
        return None
    word = _strip_lead(core.lower(), ("the", "a", "an", "its")).strip()
    if not word:
        return None
    for r in state.get("rooms", []):
        if _room_meter_aliases(r).get(word):
            return word
    return None


def _meter_vocabulary(state):
    """Every word that names a meter right now -- each room's meter keys and
    labels (via _room_meter_aliases), plus the generic 'meters'/'meter' the
    overview answers to. Used to spot a meter-word typo."""
    words = {"meters", "meter"}
    for r in state.get("rooms", []):
        words.update(_room_meter_aliases(r).keys())
    return words


def _near_meters(state, phrase):
    """Meter words closest to `phrase` (substring either way first, then a fuzzy
    match). Empty when nothing's close, so a caller can tell a meter typo
    ('meaters') from an unrelated word ('bunnies'). The generic 'meters' is
    floated to the front -- a bare 'meaters' means 'all the meters'."""
    p = _strip_lead((phrase or "").strip().lower(),
                    ("the", "a", "an", "all", "my")).strip()
    vocab = _meter_vocabulary(state)
    if not p or not vocab:
        return []
    near = [w for w in vocab if len(p) >= 3 and (p in w or w in p)]
    if not near:
        near = difflib.get_close_matches(p, list(vocab), n=3, cutoff=0.75)
    near = list(dict.fromkeys(near))
    # NEVER suggest back the exact word they typed. 'look food' used to answer
    # "I couldn't find a meter called 'food'. Did you mean food?" -- food IS a
    # meter, so the miss was elsewhere, and echoing the word as the fix is a
    # dead end you can't act on. Dropping it lets the caller fall through to a
    # guess that might actually help. (Straight from the play log.)
    near = [w for w in near if w != p]
    # 'meter' and 'meters' mean the same thing to the player -- show just the
    # plural rather than the clunky 'meter and meters'.
    if "meters" in near and "meter" in near:
        near.remove("meter")
    near.sort(key=lambda w: (w not in ("meters", "meter"), w))
    return near[:3]


def _did_you_mean_meter(state, phrase):
    """A helpful reply for a meter-word typo ('refill the meaters') -- suggest
    the nearest meter and make it ANSWERABLE (raise _DidYouMean), instead of the
    confusing 'my animals are ...' list. Raises when it finds a near meter;
    returns None when nothing's close, so the caller falls through to its other
    guesses."""
    p = (phrase or "").strip()
    near = _near_meters(state, p)
    if not near:
        return None
    raise _DidYouMean(
        # Verb-neutral on purpose: this fires on a LOOK as well as a fill, and
        # promising to "top it up" when someone only asked to look at a meter
        # reads as the game doing something they didn't ask for.
        _say("dym_meter", "I couldn't find a meter called '{token}'. Did "
                          "you mean {options}? Say yes, or name the one you "
                          "mean.",
             token=p, options=_join_readable(near)),
        miss=p, options=near)


def _near_creatures(state, phrase):
    """Creature names closest to `phrase` (substring either way first, then a
    fuzzy match). Empty when nothing's close -- lets a caller tell a name typo
    ('mitns' -> Mittens) from an unrelated word."""
    p = (phrase or "").strip().lower()
    names = [c.get("name", "") for c in tff_engine.all_creatures(state) if c.get("name")]
    if not p or not names:
        return []
    # Two directions, and only one of them may be loose. A typed fragment
    # inside a NAME is the point ('mitns' reaching for Mittens). A name inside
    # the typed PHRASE has to be a whole word, or every ordinary sentence
    # collects the short names hiding in it: 'rename the server room' offered
    # ver, Roo and Ser, which are three real creatures spelled out of
    # 'ser-ver roo-m'.
    near = [n for n in names
            if p in n.lower() or _name_in_phrase(n, p)]
    if not near:
        matched = difflib.get_close_matches(
            p, [n.lower() for n in names], n=PARTIAL_MATCH_CAP, cutoff=0.6)
        near = [n for n in names if n.lower() in matched]
    return list(dict.fromkeys(near))[:PARTIAL_MATCH_CAP]


# ----- reading the SLOTS out of a typed line ----------------------------- #
# "the one lookup": given a verb and the phrase after it, work out which slot
# is which and resolve each one. It sat up among the verbs because `adopt` and
# `care` are what call it -- but reading a phrase and turning each piece into a
# real thing in the park is this bucket's whole job, not theirs. Left behind on
# the first pass of this cut and folded in straight afterwards, once `care`'s
# remaining reaches were counted and this was one of them.
#
# `_load_newcomer_words` / `_is_newcomer_word` came with it: nothing else in
# the park uses either, so they belong to whoever does.

def _load_newcomer_words():
    """Read newcomers.txt (seed on first access) -> a set of objectless 'add
    someone' phrases that mean 'adopt, ask which animal'. Falls back to the code
    defaults if the file can't be read, so the feature never silently dies."""
    words = tff_vocab.own_word_set(_vocab_newcomers_path(), _DEFAULT_NEWCOMER_WORDS,
                                   _NEWCOMERS_TEMPLATE)
    # BOTH the raw phrase and its article-stripped form, because the dispatcher
    # peels a leading 'a/an/the/some' off the object before adopt sees it -- so
    # 'a newcomer' in the file must still match the 'newcomer' that arrives.
    return (words | {_strip_lead(w, ("a", "an", "the", "some")).strip()
                     for w in words}) - {""}


def _is_newcomer_word(phrase):
    """True if `phrase` is an objectless 'add someone new' placeholder (adopt
    then asks which animal). Article-agnostic on the input side too."""
    p = (phrase or "").strip().lower().strip(" .!?")
    if not p:
        return False
    words = _load_newcomer_words()
    return p in words or _strip_lead(p, ("a", "an", "the", "some")).strip() in words


def _slot_resolve(state, kind, text, who=""):
    p = (text or "").strip()
    if not p:
        return None
    if kind == "animal":
        return _resolve_species(p)
    if kind == "room":
        return _resolve_room(state, p)          # may raise _Ambiguous
    if kind == "roomtype":
        return _resolve_room_type(p)
    if kind == "place":
        # Just a PLACE -- the village, the den, the park -- which is what the
        # sheet says <place> means. Deliberately not _resolve_place, which
        # falls through to rooms: a slot kind that quietly also matches the
        # next kind along makes the declared order a lie.
        return _place_kind_only(state, p)
    if kind == "meter":
        return _resolve_meter_target(state, p, who)
    if kind == "allmeter":
        # 'fill water everywhere' -- ONE meter, EVERY room. Its own kind
        # because it is its own thing: not a meter in a room, a meter across
        # the park.
        return _resolve_all_rooms_meter(state, p) or None
    if kind == "group":
        group = _resolve_collective(state, p, include_village=True)
        if group and group.get("limit"):
            # '2 cats' is two of the ones here with you, before anybody else.
            here = _here_from_state(state, who)
            group["pairs"] = sorted(group["everyone"], key=lambda at: (
                at[1].get("id") if isinstance(at[1], dict) else at[1]
            ) != here)[:group["limit"]]
        return group
    if kind == "creature":
        cat, where = _resolve_creature(state, p)
        # (creature, where) or nothing. Handing back a half-pair would make
        # every caller re-check, which is the habit being removed.
        return (cat, where) if cat is not None else None
    if kind == "number":
        return _first_int(p, default=None)
    if kind == "thing":
        # Something in your pockets. The grammar table has DECLARED a `thing`
        # slot since `give` was written, and nothing here could read it -- so
        # `give` reads its two objects through tff_parse instead, and any verb
        # wanting a thing had to do the same. Added 2026-09-01 with `keep` and
        # `take`, which is the first pair to read the slot the table says they
        # have.
        #
        # Ambiguity propagates on purpose, exactly like `creature` above: two
        # bells is a question for the ordinary path to ask, not a reason for a
        # slot to come back empty.
        # In your pockets OR sitting in a room. A thing does not stop being a
        # thing because you put it down -- and `take <thing> from <room>` is
        # precisely the case where it is NOT in the inventory. Resolving only
        # against the pockets made `take` answer with its own syntax help,
        # which reads as "you typed that wrong" when the sentence was perfect.
        stock = dict(tff_engine.giftable_items(state))
        for room in state.get("rooms", []) or []:
            for kept in tff_engine.things_in(room):
                name = kept.get("item", "")
                if name and name not in stock:
                    stock[name] = (1, kept.get("description", ""))
        return _resolve_gift_item(p, stock)
    if kind == "text":
        return p
    return None


def _peel_animal_words(phrase):
    """The words in front of a KIND of animal that aren't part of its name.

    Lived inside `adopt` until 2026-08-18, which meant every other verb was
    without it. Two of them, both from the play log:

      * a generic stand-in for "someone new" -- the placeholder a keeper is
        literally TOLD to type -- used to be handed to the species lookup and
        come back "I don't know 'someone new' yet";
      * a sex word in front ('adopt female dog'), answered "I don't know
        'female dog' yet", i.e. the game claiming not to know what a dog was.

    Adoption welcomes pairs, so a sex word can't be honoured anyway -- but
    refusing to understand the sentence is a different thing from saying so.
    Both word lists are the player's (newcomers.txt, describing.txt)."""
    p = (phrase or "").strip()
    if _is_newcomer_word(p):
        return ""
    first, sep, rest = p.partition(" ")
    if sep and first.lower() in _load_describing_words()[0] and rest.strip():
        return rest.strip()
    return p


def _declared_shape(name):
    """The blanks an action declares. Verbs are on the player's sheet; the
    handful reached by the SHAPE of a sentence ('let mice live in ...') are in
    SHAPES, because there is no word for a person to look up."""
    row = tff_grammar.VERBS.get(name) or tff_grammar.SHAPES.get(name) or {}
    return row.get("slots") or []


def _read_one(verb, index, phrase, state, who=""):
    """ONE of `verb`'s declared blanks, filled from `phrase`.

    For a verb whose phrase was already cut in two upstream (move's 'X to Y').
    The kinds and their ORDER still come from the table -- which is the part
    that matters; splitting a sentence in half is a separate job from deciding
    what each half means, and only the second one is what drifted."""
    shape = _declared_shape(verb)
    if index >= len(shape):
        return tff_slots.Slots([])
    kinds = shape[index][1]
    return tff_slots.read(
        [(None, kinds, shape[index][2])], phrase,
        lambda kind, text: _slot_resolve(state, kind, text, who),
        strip_lead=lambda t: _strip_lead(t, ("a", "an", "the", "some", "my")),
        normalise=lambda kind, text: (_peel_animal_words(text)
                                      if kind == "animal" else text))


def _rooms_to_types(phrase, state=None):
    """'aviary, the night sky' -> 'aviary, sky'.

    Each part is left exactly as typed unless it names a ROOM the player
    built, in which case it becomes that room's kind. Anything else -- a type
    word, a typo, a word we've never seen -- passes through untouched, so the
    ordinary answer (and the ordinary did-you-mean) is unchanged."""
    # The word boundaries here are literal backslash-b. They were real
    # BACKSPACE characters until 2026-08-22 -- someone wrote "\b" in a
    # non-raw context once and the file has carried 0x08 ever since -- so
    # this could never split on "and", only on commas. "the owl roost and
    # the glade" came through as ONE part, matched no room, and passed
    # through as a single nonsense entry. Exactly the hazard CLAUDE.md
    # already records for word-stripping regexes, in its invisible form.
    parts = [p.strip() for p in re.split(r",|\band\b", phrase or "")
             if p.strip()]
    if not parts:
        return phrase
    if state is None:
        try:
            state = tff_engine.load_state()
        except Exception:
            return phrase
    out = []
    for part in parts:
        try:
            room = _resolve_room(state, part)
        except (_DidYouMean, _Ambiguous):
            raise
        except Exception:
            room = None
        out.append(room.get("type") if isinstance(room, dict) and room.get("type")
                   else part)
    return ", ".join(out)


def _read_slots(verb, phrase, state, who="", kinds=None):
    """Fill in `verb`'s declared blanks from `phrase`. See tff_slots.

    `kinds` narrows the first blank to a subset of what the table declares,
    for a verb whose ACCEPTABLE kinds depend on how it was said -- 'pet the
    water' is nonsense, so the affection verbs don't offer the meter kinds.
    It can only ever REMOVE kinds, and it never reorders them: the order stays
    the one declared in tff_grammar, which is the whole point."""
    shape = _declared_shape(verb)
    if kinds is not None and shape:
        keep = [k for k in str(shape[0][1]).split("|") if k in kinds]
        shape = [(shape[0][0], "|".join(keep), shape[0][2])] + list(shape[1:])
    # The table names one preposition; a player uses whichever they like, and
    # those words live in park_words/joining_words.txt like every other word.
    joins = tuple(_joining_words())
    syn = {"into": joins, "to": joins, "in": joins, "with": joins,
           "by": joins, "as": joins}
    return tff_slots.read(
        shape, phrase,
        lambda kind, text: _slot_resolve(state, kind, text, who),
        synonyms=syn,
        strip_lead=lambda t: _strip_lead(t, ("a", "an", "the", "some", "my")),
        normalise=lambda kind, text: (_peel_animal_words(text)
                                      if kind == "animal" else text))


# ----- two plain lookups that several buckets wanted -------------------- #
# `_all_creatures` is everyone anywhere -- rooms, village and den -- which
# is what every group resolver in this file works over. `_focus_is_the_room`
# answers whether a typed phrase NAMES a room and nothing else, through the
# same normaliser the room resolver matches on. Both were sitting up among
# the verbs; both are this file's question.

def _all_creatures(state):
    """Every creature anywhere -- rooms, village, den."""
    out = []
    for room in (state.get("rooms") or []):
        for key in ("creatures", "occupants", "slots", "members"):
            v = room.get(key)
            if isinstance(v, list):
                out.extend(c for c in v if isinstance(c, dict))
                break
    for key in ("village", "den"):
        out.extend(c for c in (state.get(key) or []) if isinstance(c, dict))
    return out


def _focus_is_the_room(focus, room):
    """True when a look phrase NAMES that room and nothing else.

    Compared through `_name_key`, the same normaliser the room resolver
    matches on, so 'the front yard' / 'front yard' / 'Front Yard' all count as
    naming it -- a stricter compare here would be tighter than the lookup it's
    qualifying, which is the mistake `_name_key`'s own docstring records.
    Leading filler is peeled first so 'look at the cat house' still counts."""
    bare = _strip_lead((focus or "").strip().lower(),
                       ("at", "the", "in", "all", "my", "of"))
    if not bare:
        return False
    return _name_key(bare) in {_name_key(room.get("name") or ""),
                               str(room.get("id", "")).strip().lower()}


# ----- which THING did you mean --------------------------------------- #
# Moved here 2026-08-31. `give` wanted it and so did the parser's slot gate,
# which is two buckets -- and this module is 'working out who, or WHAT, you
# meant', so a thing-resolver was always one of its own.
#
# The gate's call had its arguments the wrong way round for as long as it
# existed, so every `<thing>` rule silently never fired. See
# dev/thing_slot_smoke.py.
def _resolve_gift_item(phrase, stock):
    """Find which giftable thing the player means. Exact name, then a phrase
    containing/contained by one name. Several equally good matches ask which."""
    # A dash is a space on the way in, so "moss-covered stone", typed just as
    # the park spells it, matches (22 Dec 2026: it didn't).
    _plain = _spaced
    low = _plain(phrase)
    for name in stock:
        if _plain(name) == low:
            return name
    # Whole words only. A bare substring made every short phrase ambiguous --
    # "the" is inside "weathered postcard" and "clothes peg", and the slot
    # matcher probes short spans before long ones, so a perfectly good sentence
    # died on a two-letter guess. Matching on word boundaries keeps the
    # forgiving behaviour ("mouse" -> "toy mouse") without the accidents.
    def _has_words(haystack, needle):
        h, n = _plain(haystack).split(), _plain(needle).split()
        return bool(n) and any(h[i:i + len(n)] == n for i in range(len(h) - len(n) + 1))
    # Two directions, and they are not the same question.
    #   forward: you typed less than the full name ("mouse" -> "toy mouse").
    #            Several matches is a genuine ambiguity worth asking about.
    #   reverse: your phrase CONTAINS a name ("pet Juna please"). If it
    #            contains two ("the toy mouse on the sun-warmed mat") the
    #            phrase is not one thing at all -- it is a whole sentence -- so
    #            the answer is "no match", never "which did you mean".
    forward = [n for n in stock if _has_words(n, low)]
    reverse = [n for n in stock if _has_words(low, n)]
    if not forward and len(reverse) > 1:
        return None
    hits = forward or reverse
    hits = list(dict.fromkeys(hits))
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        raise _Ambiguous("thing", hits)
    near = difflib.get_close_matches(low, list(stock), n=3, cutoff=0.6)
    if near:
        raise _DidYouMean(
            _say("dym_gift",
                 "You haven't got '{token}'. Did you mean {options}? Say yes, "
                 "or name the one you mean.",
                 token=phrase, options=_join_readable(near)),
            miss=phrase, options=near)
    return None

