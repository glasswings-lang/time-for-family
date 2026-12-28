"""Going -- moving yourself, moving them, and the shape of the park.

WHAT KIND OF MARBLE THIS IS
---------------------------
Standing somewhere and going somewhere else. `go to`, `leave`, `where am I`,
`where can I go`, moving one creature or a whole group to another room, and the
areas that group rooms together so a park of thirty has a shape instead of a
list.

THE LAST OF THE THREE, AND IT GOT CHEAPER BY WAITING
-----------------------------------------------------
The three buckets named in the original plan were looking, going and building.
Measured 2026-08-31, going reached up into `tff_play` **six** times -- and four
of those six (`_describe_room`, `_looking_words`, `_nearby_line`, `look`) were
looking's. Lifting going first, on size, would have pointed all four back UP
into `tff_play`: the exact mistake both pre-2026 splits made.

Waiting cost nothing and fixed it. Once `tff_play_looking` was out, going
reached up for **one** eight-line helper that nothing else calls -- so it came
along, and this module reaches up for nothing at all.

WHAT STAYED BEHIND, AND WHY IT MATTERS
--------------------------------------
`_match_area_phrase`, `_match_put_room_in_area` and `_match_area_making` are
area code and they look like they belong here. They did not come. All three are
called ONLY by `_run_command`, nothing in this module calls them, and one of
them wants `_MOVE_VERBS` -- which lives in a block of verb-group constants whose
own comment says the dispatcher, the known-word validator and `known_verbs()`
must never drift apart on them. Moving one member of that group, to satisfy
three functions the dispatcher alone calls, would have traded a real guarantee
for a tidier import list. They are dispatcher marbles wearing an area coat.

`_lines` IS exported, though nothing outside this module wants it. The first
draft held it back -- the name is generic enough to collide one day -- and
`dev/buckets_smoke.py` rejected that: a bucket must export every function it
defines, so a reader of `__all__` sees the whole module rather than a curated
half. The guard is right and the instinct was wrong.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import time

import tff_engine
# The content shelves, bound by NAME -- the SAME dicts every module holds, so a
# `reload` that refills them in place is visible here too. Binding a shelf is
# safe; REBINDING one with `=` is what this codebase forbids.
import tff_vocab
from tff_play_core import *          # noqa: F401,F403
from tff_play_turn import _load, _save, _save_later
from tff_play_where import *         # noqa: F401,F403
from tff_play_who import *           # noqa: F401,F403
from tff_play_describe import *      # noqa: F401,F403
from tff_play_looking import *       # noqa: F401,F403

# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import move_creature_to_room`. A bound import takes a private
# copy at import time, so anything that later swaps the engine's function is
# invisible here and this module quietly calls the old one.

__all__ = [
    "_left_behind", "go_to_room", "leave_room", "where_am_i", "where_can_i_go", "move",
    "set_room_area",
    "_move_group", "_parse_move", "_move_refusal", "_swap_here_for_room",
    "_summarize_group_move", "_leave_den", "_first_room_name",
    "_area_rooms", "_area_map", "_write_room_area", "_load_room_areas",
    "_strip_area_filler", "_load_area_phrasings", "_room_nicknames_around",
    "_means_a_direction", "_load_direction_words", "_going_verbs",
    "_lines",
    "_HERE_IS_A_DESTINATION", "_HERE_IS_A_SCOPE",
]


# Verb groups where 'here' can only ever mean "where I'm standing", never name
# the thing being acted on -- so a trailing 'here' is agreement, not an
# argument, and substituting a room name into the phrase corrupts it. Kept
# deliberately short: every other verb keeps the plain swap, which is what
# taught 'breed here' and 'expand here' to work in the first place.
# Verb groups where a trailing 'here' names the room to put them IN, so it has
# to arrive as 'into <room>' for the verb's own room parsing to see it.
#
# Adopt used to DROP the word instead, on the reasoning -- written into
# _swap_here_for_room -- that "adopt already puts the pair in the room you're
# standing in, so 'here' is agreement, not an argument". It does not, and never
# did: with no room named, adoption takes the first suitable room in the save.
# So from the live play log, 13:09 today, standing in the mouse house they had
# just built, named, and set up for mice:
#
#     > adopt mice here
#       Welcomed Junip and Pebbinch - a pair of mice - into Indoor 2.
#
# Dropping the word is what hid it: the command could not fail, because the
# part that said WHERE was thrown away before anything could check it. Passing
# it through as 'into <room>' means the ordinary room checks run, including the
# helpful ones ("isn't set up for mice yet -- but it could be").
# 'move' belongs here too, and its absence was the loudest 'here' bug left.
# The plain substitution gave `move Finny here` the tail "Finny Indoor 1", which
# _parse_move can't split (it looks for ' to '), so the game answered with a
# sentence that is not a command:
#     > move Tigers here
#       Move Tigers Indoor 1 to which room? Say: move Tigers Indoor 1 to ...
# The comment that used to sit in _swap_here_for_room said "'move Finny here'
# means TO here, and an 'in' there would break the destination parse" -- half
# right, and never tested: it correctly ruled out 'in' and then emitted nothing
# at all. 'to' is the word both verbs want (adopt accepts 'to' or 'into'), and
# it is the most natural phrasing of the very thing the keeper was fighting --
# standing in the room they built and telling the game to put them here.
_HERE_IS_A_DESTINATION = frozenset({"adopt", "move"})


# Verb groups where a trailing 'here' after other words is a SCOPE, and the
# room name has to arrive as 'in <room>' for the group parser to see the shape.
# 'look cats here' became 'look cats <room>', which parses as neither a group
# nor a room-and-filter, so it fell back to describing the whole room and the
# filter vanished. These are the groups whose 'in <room>' phrasing already
# works ('care for everyone in Indoor 2'), so the swap just has to speak it.
# Everything else keeps the plain substitution -- 'move Finny here' means TO
# here, and an 'in' there would break the destination parse.
_HERE_IS_A_SCOPE = frozenset({"look", "list", "care"})


def _lines(parts):
    """Join a multi-line reply, dropping any line the player has silenced.

    Emptying a message in announcements.txt means "don't say this to me",
    and each line of this reply is its own entry -- so dropping the blanks
    is what honours that. Without it, silencing one line would leave a
    hole in the middle of the reply instead of removing it."""
    return "\n".join(p for p in parts if p and p.strip())


def _going_verbs():
    """Verbs that move YOU somewhere, where 'all' is not an answer.

    Derived from the live verb group, never a hand copy -- see
    _simple_target_verbs for the same reasoning and the same bug it avoids.
    """
    off = _disabled_verbs()
    return {w for w in tff_vocab.VERB_GROUPS.get("go", ()) if w not in off}


def _load_direction_words():
    """Read directions.txt (seed on first access) -> the set of compass words.
    Read fresh each call, so an edit lands on the very next command."""
    path = _vocab_directions_path()
    _seed_file(path, _DIRECTIONS_TEMPLATE)
    try:
        raw = tff_vocab.word_text(path)
    except OSError:
        return set(_DEFAULT_DIRECTION_WORDS)
    out = {w for w in (l.strip().lower() for l in raw.splitlines())
           if w and not w.startswith("#")}
    return out or set(_DEFAULT_DIRECTION_WORDS)


def _means_a_direction(save_path, phrase):
    """True when `phrase` is a compass word AND nothing here is called that.

    A real place always wins. Somebody who names a room North means the room,
    and having to edit a word file first to be allowed to walk into their own
    room would be a silly thing to ask of anyone."""
    word = (phrase or "").strip().lower().strip(" .,!?")
    if word not in _load_direction_words():
        return False
    state = _load(save_path)
    key = _name_key(word)
    if any(_name_key(r.get("name")) == key for r in state.get("rooms", [])):
        return False
    return key not in (_name_key(_village_name(state)),
                       _name_key(_den_name(state)))


def _load_area_phrasings():
    """Read area_phrasings.txt -> (joiners, here_words), both lowercase lists.

    Longest first: 'belongs in' has to be tried before 'is in' would match
    inside a longer phrase, and 'this room' before 'this one'. Sorting here
    rather than asking the keeper to order the file is the whole point -- the
    file is theirs to add to in any order."""
    path = _vocab_area_phrasings_path()
    _seed_file(path, _AREA_PHRASINGS_TEMPLATE)
    buckets = {"joiner": [], "here": [], "filler": [], "making": []}
    try:
        raw = tff_vocab.word_text(path)
    except OSError:
        raw = _AREA_PHRASINGS_TEMPLATE
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        phrase, kind = line.split("=", 1)
        phrase, kind = phrase.strip().lower(), kind.strip().lower()
        if phrase and kind in buckets:
            buckets[kind].append(phrase)
    for v in buckets.values():
        v.sort(key=len, reverse=True)
    return (buckets["joiner"], buckets["here"],
            buckets["filler"], buckets["making"])


def _strip_area_filler(area):
    """Drop a leading 'a new area called' and friends from an area name.

    Without this, 'the owl roost is in a new area called the woodland' created
    an area literally named 'a new area called the woodland' -- and said nothing
    was wrong, so the park quietly grew a nonsense area that only showed up
    later in a list. The phrasing is a completely natural thing to type, which
    is what makes swallowing it whole the wrong answer rather than a pedantic
    one.

    Longest-first from the word file, and looped, so 'a new area called the
    area' unwinds rather than stopping after one pass."""
    _j, _h, fillers, _m = _load_area_phrasings()
    out = (area or "").strip()
    changed = True
    while changed and out:
        changed = False
        low = out.lower()
        for f in fillers:
            if low.startswith(f + " "):
                out = out[len(f):].strip()
                changed = True
                break
    return out or (area or "").strip()


def _load_room_areas():
    """Read park_words/areas.txt: 'a room = an area' per line -> list of
    (room_ref, area) pairs in file order.

    Same shape as _load_room_aliases and deliberately so: the left side is a
    room reference (real name or bare number) resolved against the live rooms
    at use time, so a line keeps working after a rename or a rebuild. Read
    fresh each call; bad lines skipped.

    A list rather than a dict because the resolution happens later and two
    lines can legitimately name the same room -- last one wins there, where the
    rooms are actually known, rather than here on the raw text."""
    path = _vocab_areas_path()
    _seed_file(path, _AREAS_TEMPLATE)
    out = []
    try:
        raw = tff_vocab.word_text(path)
    except OSError:
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        room_ref, area = line.split("=", 1)
        room_ref, area = room_ref.strip(), area.strip()
        if room_ref and area:
            out.append((room_ref, area))
    return out


def _write_room_area(room_name, area):
    """Put `room_name = area` into areas.txt, replacing that room's line if it
    has one and appending if it doesn't.

    NEVER rewrites the file from parsed data. Comments, blank lines, the
    keeper's own ordering, and any line the parser didn't understand all
    survive untouched -- this is a file they write in too, and a feature that
    quietly reformats someone's file the first time they use it is worse than
    not having the feature.

    Written via a temp file and one replace, so a crash mid-write can't leave a
    half-file. That is NOT a cross-process lock: on a shared park two players
    setting an area in the same instant could still have one write win. The
    park's own lock isn't reachable from here, and inventing a second lock
    beside it would be worse than the narrow race it closes.
    """
    path = _vocab_area_phrasings_path().with_name("areas.txt")
    _seed_file(path, _AREAS_TEMPLATE)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        # Words back in code (7 Dec 2026): the file holds only the keeper's
        # own lines, so a missing one starts empty, not as a template copy.
        raw = ""
    out, replaced = [], False
    for line in raw.splitlines():
        bare = line.strip()
        if bare and not bare.startswith("#") and "=" in bare:
            left = bare.split("=", 1)[0].strip()
            if left.lower() == room_name.lower():
                if not replaced:
                    out.append("%s = %s" % (room_name, area))
                    replaced = True
                continue          # drop any duplicate lines for this room
        out.append(line)
    if not replaced:
        # Appended flush against whatever is already there. An earlier version
        # inserted a blank line first, which looked tidy for one entry and left
        # a gap between every pair by the fourth -- steadily reformatting a file
        # The keeper writes in, which is the one thing this function must not do.
        out.append("%s = %s" % (room_name, area))
    text = "\n".join(out).rstrip("\n") + "\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)   # first area set
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        return False
    return True


def _area_map(state):
    """{room_id: area_name} for every room areas.txt could be matched to.

    Rooms the file never mentions are simply absent -- that is rule 3 ("a room
    with no area stays reachable"), and absence is how the caller knows to list
    it under 'elsewhere in the park' rather than beside anything.

    A line naming a room that no longer exists is skipped in silence. It is not
    a mistake worth a message: rooms get renamed and rebuilt, the keeper edits
    this file by hand, and a stale line costs nothing except itself."""
    out = {}
    for room_ref, area in _load_room_areas():
        room = _resolve_room(state, room_ref)
        if isinstance(room, dict) and room.get("id") is not None:
            out[room["id"]] = area
    return out


def _area_rooms(state, phrase):
    """(area name, [rooms in it]) if `phrase` names an area -- else (None, []).

    Added 2026-08-22. Two bugs, one cause: the areas reply names areas
    ("Other areas: the orchard") and `direction_area_howto_park` says in as
    many words "say 'go to' any room or area by name" -- and `go to the
    orchard` answered "There's no room called 'orchard'". The park advertising
    a word it cannot hear is the dead-end shape this project keeps ruling out,
    and it is worse than an ordinary unknown word because the game supplied
    the word itself one line earlier.

    Worse, silently: `park_words/room_types.txt` ships `meadow = glade`, so an
    area called "the meadow" was read as *a glade room* and walked you into a
    room that was in no area at all. No refusal anywhere in it -- a confident
    answer about the wrong place, which is the failure rule 6 in CLAUDE.md is
    about. Area names are free text, and `meadow` / `pond` / `garden` / `yard`
    are all natural things to call an area and all collide with kind words.

    **Where an area sits in the precedence.** The rule is room name > place >
    creature > kind word (CLAUDE.md, the parser conventions). An area goes in
    between CREATURE and KIND WORD, so:

      * a room's own name still beats an area outright -- the rule the whole
        every-word-in-a-file arc was built around, unchanged;
      * a creature's name still wins, so a cat called Meadow is still a cat;
      * an area beats a kind word, which is the fix.

    Both of those are checked here as EXACT matches rather than through the
    fuzzy resolvers, deliberately: this runs before the ordinary lookup, and
    reaching for _resolve_creature here would raise somebody else's
    did-you-mean out of a branch that is only trying to decide whether to get
    involved at all. Exact-only means the interception is narrow -- a phrase
    that is precisely an area name and precisely nothing else -- and every
    other phrase falls through to the code that handled it before.

    A park with an empty areas.txt gets (None, []) on every call and so is
    byte-for-byte untouched. That is rule 4.
    """
    areas = _area_map(state)
    if not areas:
        return None, []
    key = _name_key(phrase)
    if not key:
        return None, []
    # Is it an area at all? ASKED FIRST, and the order is the whole cost of
    # this function. The guards below walk every creature in the park, and on
    # a real park that is 2,273 of them -- in the village alone, 1,557. Asked
    # in the obvious order (guards, then "and is it an area?") every `go to`
    # that ISN'T a room name would pay that walk: every typo, every creature,
    # every kind word, on a park where the answer is almost always no.
    #
    # That is the shape of the bonding-timer fault (CLAUDE.md, the world
    # model): a cost added innocently on a path that runs constantly, correct
    # in every test and ruinous on the only park that matters. Asking the
    # cheap question first -- there are a handful of areas -- means the walk
    # happens only when the phrase really is an area name, which is rare and
    # is a turn where you are about to be moved anyway.
    name = None
    for a in areas.values():
        if _name_key(a) == key:
            name = a
            break
    if name is None:
        return None, []
    rooms = state.get("rooms", []) or []
    if any(_name_key(r.get("name", "")) == key for r in rooms):
        return None, []                       # a room's own name always wins
    for holder in list(rooms) + [{"creatures": state.get("village", [])},
                                 {"creatures": state.get("den", [])}]:
        for c in holder.get("creatures", []) or []:
            if (c.get("name", "") or "").strip().lower() == key:
                return None, []               # ...and so does a creature's
    by_id = {r.get("id"): r for r in rooms if r.get("id") is not None}
    return name, [by_id[rid] for rid, a in areas.items()
                  if _name_key(a) == key and rid in by_id]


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
    try:
        import tff_aliases
        store = tff_aliases._store_path(save_path)
        said = tff_aliases.handle_remember(save_path, store, who, text)
        if said is not None:
            return said
        text = tff_aliases.translate(store, who, text, save_path=save_path)
        return tff_aliases.untranslate(store, who, run(text))
    except Exception:
        # A nickname store that can't be read is a park without nicknames,
        # never a park that won't take a command.
        return run(text)


def _first_room_name(save_path):
    """A real room name for an example line, so the hint is copy-pasteable
    rather than naming a room they don't have."""
    try:
        for r in _load(save_path).get("rooms", []):
            if r.get("name"):
                return r["name"]
    except Exception:
        pass
    return ""


def _leave_den(cat):
    """Strip the den bookkeeping when a player moves an overflow youngster into
    a room, so den_homecoming_pass no longer tracks it (it's been kept)."""
    for k in ("litter_id", "den_role", "in_den_since", "ready_since",
              "den_announced", "dependent_on", "dependent_until"):
        cat.pop(k, None)


def _move_refusal(cat, reason):
    if reason == "is_dependent":
        return _say("move_still_nursing",
                    "{name} is a baby still nursing - move its mother "
                    "instead and the baby comes along.", name=cat["name"])
    if reason == "dest_full":
        return _say("room_is_full", "That room is full.")
    return _say("move_failed", "Couldn't move {name} ({reason}).",
                name=cat["name"], reason=reason)


def _parse_move(rest):
    """Split 'move <creature> <sep> <room>' into (creature, dest). Accepts
    ' to ' and ' into ' as separators -- adopt already accepts both, and the
    play log had 'move all from den into aviary' fall off a cliff into the
    syntax help because move only knew ' to '. rfind picks the LAST separator
    so 'move all in Cozy Room to village' still splits at the final ' to '."""
    low = rest.lower()
    best_i, best_len = -1, 0
    for sep in (" to ", " into "):
        i = low.rfind(sep)
        if i > best_i:
            best_i, best_len = i, len(sep)
    if best_i == -1:
        return rest, None
    creature = rest[:best_i].strip()
    dest = _strip_lead(rest[best_i + best_len:].strip(), ("the",))
    return creature, dest


def _summarize_group_move(moved, skipped, dest_label):
    """Turn the moved / couldn't-move lists into one plain-English sentence.

    Every name list here goes through _cap_and_tally: 'move all elders to the
    village' in a packed park named two hundred creatures in one breath, which
    is a wall in the transcript and a wall in NVDA's mouth. Same rule as bulk
    care -- a few names for flavour, then a warm count."""
    if not moved and not skipped:
        return _say("move_none_needed",
                    "No one needed moving -- they're already in {place}.",
                    place=dest_label)
    parts = []
    if moved:
        parts.append(_say("move_group_done", "Moved {names} to {place}.",
                          names=_cap_and_tally(moved, "creature"),
                          place=dest_label))
    full = [n for n, r in skipped if r == "dest_full"]
    wrong = [n for n, r in skipped if r == "species"]
    other = [n for n, r in skipped if r not in ("dest_full", "species")]
    if full:
        parts.append(_say("move_group_no_room",
                          "No room for {names} -- {place} is full.",
                          names=_cap_and_tally(full, "creature"),
                          place=dest_label))
    if wrong:
        parts.append(_say("move_group_wrong_species",
                          "{place} doesn't accept {names}.",
                          place=dest_label,
                          names=_cap_and_tally(wrong, "creature")))
    if other:
        parts.append(_say("move_group_failed", "Couldn't move {names}.",
                          names=_cap_and_tally(other, "creature")))
    return " ".join(parts)


def _swap_here_for_room(save_path, rest, who="", group=None):
    """Replace a standalone 'here' in a command's tail with the room you're in.

    'breed here' answered "there's no room called 'here'", which reads as a
    typo you could fix. The word means something -- it's just that only `look`
    knew it. Doing the swap once, before dispatch, teaches it to every verb
    that takes a room at once.

    `group` is the canonical verb group, because the swap is right for a verb
    whose object IS a place ('breed here', 'expand here') and wrong for one
    where 'here' only says where you're standing. `adopt cat here` became
    `adopt cat Indoor 1`, and the species resolver was then handed 'cat
    Indoor 1' as if it were the name of an animal -- so a perfectly ordinary
    sentence answered "I don't know 'cat Indoor 1' yet", and offered to LEARN
    it, which would have written that into the vocabulary. Adopt already puts
    the pair in the room you're standing in, so 'here' is agreement, not an
    argument: drop it rather than gluing it onto the species."""
    words = (rest or "").split()
    if not words:
        return rest
    here_words = _looking_words("here")
    # A bare 'adopt here' names a place and no animal. Substituting the room in
    # would hand the species resolver a room name -- "I don't know 'mouse house'
    # yet ... tell me which animal" -- which invites the player to teach the
    # game that their room is a kind of creature. Drop it and let adopt ask its
    # own question ("Adopt which animal?"), which is the thing actually missing.
    if (group in _HERE_IS_A_DESTINATION and len(words) == 1
            and words[0].strip(" .,!?").lower() in here_words):
        return ""
    if not any(w.strip(" .,!?").lower() in here_words for w in words):
        return rest
    state = _load(save_path)
    where = _here_place_name(state, who)
    if not where:
        return None                       # word used, but you're nowhere yet
    # A room genuinely called 'Here' wins, same rule as the compass words.
    keys = {_name_key(r.get("name")) for r in state.get("rooms", [])}
    out = []
    for i, w in enumerate(words):
        bare = w.strip(" .,!?").lower()
        if bare in here_words and _name_key(bare) not in keys:
            # Trailing 'here' after something else is a scope, so it has to
            # arrive as 'in <room>' -- see _HERE_IS_A_SCOPE. Leading 'here'
            # ('here' / 'look here') IS the subject and takes the bare name,
            # and a preposition already in front of it means the sentence has
            # said 'in' itself.
            said_it_already = (i > 0 and words[i - 1].strip(" .,!?").lower()
                               in ("in", "at", "from", "to", "inside"))
            # Does the sentence name a destination AFTER this 'here'? Then the
            # 'here' is saying WHICH ONES, not where to put them --
            # 'move all here to the yard' is the ones in this room, going to
            # the yard. Reading it as the destination emitted a second 'to',
            # so the line became 'move all to the living room to the yard',
            # _parse_move split at the wrong one, and the leftover preposition
            # arrived in the group filter as an unknown word. Which word got
            # blamed depended on the room's name -- 'to' here, 'the' in
            # The keeper's park -- for one bug.
            dest_follows = any(
                w2.strip(" .,!?").lower() in ("to", "into")
                for w2 in words[i + 1:])
            scoped = (i > 0 and not said_it_already
                      and (group in _HERE_IS_A_SCOPE
                           or (group in _HERE_IS_A_DESTINATION and dest_follows)))
            dest = (group in _HERE_IS_A_DESTINATION and i > 0
                    and not said_it_already and not dest_follows)
            if dest:
                # 'to', not 'into': it's what _parse_move splits on, and adopt
                # accepts either. One word both destination verbs can read.
                out.append("to " + where)
            elif scoped:
                out.append("in " + where)
            else:
                out.append(where)
        else:
            out.append(w)
    return " ".join(out)


def _left_behind(state, moved):
    """Who has just been left in a room without their mate, said out loud, or
    "". It used to happen without a word (the keeper, 28 Dec 2026)."""
    pids = {c.get("pair_id") for c in moved} - {None}
    left = [(c["name"], r["name"]) for r in state.get("rooms", [])
            for c in r["creatures"] if c.get("pair_id") in pids]
    if not left:
        return ""
    return "\n" + _say(
        "move_left_behind",
        "Left without their mate: {names}, in {rooms}. If they're young enough "
        "they can find someone new. To keep them together, say 'move {first} "
        "to the village' too.",
        names=_cap_and_tally([n for n, _r in left], None), first=left[0][0],
        rooms=_join_readable(list(dict.fromkeys(r for _n, r in left))))


def _move_group(state, save_path, group, destination):
    """Move a whole group at once -- 'move all in Indoor 1 to village', 'move
    everyone to Cozy Room', 'move all the cats to Indoor 2'. Resolves the
    destination once, then relocates each creature the group covers, collecting
    which moved and which couldn't (full room, wrong species) so the reply names
    both. Nursing babies ride along with their mother rather than being counted
    or refused separately."""
    dest = (destination or "").strip()
    if not dest:
        return _say("move_group_where",
                    "Move them where? Say: move <group> to <room or village>. "
                    "For example: move everyone in Indoor 1 to village.")
    pairs = group["pairs"]
    if not pairs:
        label = group["label"]
        return _say("move_group_nobody", "{label} -- no one to move.",
                    label=label[:1].upper() + label[1:])

    # Declared: the same WHERE blank as `move` -- a place before a room.
    # (Converted 2026-08-18.) May raise _Ambiguous; command() asks which room.
    _dst = _read_one("move", 1, dest, state)
    to_village = _dst.value("place") == "village"
    dest_room = None
    if not to_village:
        dest_room = _dst.value("room")
        if dest_room is None:
            if _near_rooms(state, dest):
                return _did_you_mean_room(state, dest)  # raises -> answerable
            return _say("miss_move_no_room", "There's no room called '{token}'. "
                        "Build one first, or move to 'village'.",
                        token=destination)

    moved, skipped, went = [], [], []
    for cat, where in pairs:
        name = cat.get("name", "a creature")
        # A nursing baby whose mother is in the same source room rides along
        # when the mother moves -- don't move or refuse it on its own.
        offstage = where in ("village", "den")
        dep_on = cat.get("dependent_on")
        if dep_on and not offstage:
            if any(c.get("id") == dep_on for c in where.get("creatures", [])):
                continue
        # Skip anything already relocated this pass (e.g. carried as a
        # dependent before we reached its own turn in the list).
        if offstage:
            if cat not in state.get(where, []):
                continue
        elif cat not in where.get("creatures", []):
            continue

        if to_village:
            if where == "village":
                continue
            if where == "den":
                _leave_den(cat)
                state.get("den", []).remove(cat)
                cat["moved_to_village_at"] = time.time()
                state.setdefault("village", []).append(cat)
                m, reason = cat, None
            else:
                m, reason = tff_engine.move_creature_to_village(state, where["id"], cat["id"])
        else:
            if where == dest_room:
                continue
            if not tff_engine.room_allows_species(dest_room, cat.get("species")):
                skipped.append((name, "species"))
                continue
            if offstage:
                if len(dest_room.get("creatures", [])) >= dest_room.get("slot_count", 0):
                    skipped.append((name, "dest_full"))
                    continue
                if where == "den":
                    _leave_den(cat)
                state.get(where, []).remove(cat)
                dest_room["creatures"].append(cat)
                m, reason = cat, None
            else:
                m, reason = tff_engine.move_creature_to_room(
                    state, where["id"], dest_room["id"], cat["id"])
        if m is not None:
            moved.append(name)
            went.append(cat)
        else:
            skipped.append((name, reason))

    if moved:
        _save(state)
    dest_label = _village_name(state) if to_village else dest_room["name"]
    return _summarize_group_move(moved, skipped, dest_label) + (
        _left_behind(state, went) if to_village else "")


def set_room_area(save_path, room_ref, area, who=""):
    """Put a room in an area, from inside the game.

    Reuses _resolve_room so a typed reference lands the same way it does for
    every other command, near-misses included -- rather than growing a second,
    subtly different way of naming a room."""
    state = _load(save_path)
    area = _strip_area_filler((area or "").strip().rstrip(".!").strip())
    if not area:
        return _say("area_set_no_area",
                    "Which area? Try something like 'the owl roost is in "
                    "the aviaries'.")

    _joiners, here_words, _f, _m = _load_area_phrasings()
    if (room_ref or "").strip().lower() in here_words:
        room = _here_room(state, who)
        if room is None:
            return _say("area_set_not_in_a_room",
                        "You're out in the park, so there's no 'this room' "
                        "to place. Name the room, or step into it first.")
    else:
        # Declared: <room>. (Converted 2026-08-18.)
        room = _read_one("set_area", 0, room_ref, state).value("room")
        if not isinstance(room, dict):
            names = [r.get("name", "") for r in state.get("rooms", [])
                     if r.get("name")]
            return _say("area_set_no_such_room",
                        "I don't see a room called '{ref}'. Your rooms are: "
                        "{rooms}.",
                        ref=room_ref,
                        rooms=_cap_and_tally(names, "room") or "none yet")

    name = room.get("name", "")
    was = _area_map(state).get(room.get("id"))
    if not _write_room_area(name, area):
        return _say("area_set_failed",
                    "I couldn't write to your areas file just now, so {room} "
                    "is still where it was. Nothing was lost.", room=name)
    if was and was.lower() != area.lower():
        return _say("area_set_moved",
                    "Moved {room} out of {old} and into {area}.",
                    room=name, old=was, area=area)
    if was:
        return _say("area_set_already",
                    "{room} was already in {area}.", room=name, area=area)
    return _say("area_set_done",
                "{room} is in {area} now.", room=name, area=area)


def where_am_i(save_path, who=""):
    """Say where this player is standing -- a named room, the village, the den,
    or the park."""
    state = _load(save_path)
    kind, place = _here_kind(state, who)
    if kind == "park":
        return _say("here_where_park",
                    "You're out in the park. Step into a room with 'go to "
                    "<room>' -- then a bare 'look' shows just that room.")
    return _say("here_where_room",
                "You're in {room_name}. Say 'leave' to step back out to the "
                "park.", room_name=_here_place_label(state, kind, place))


def leave_room(save_path, who=""):
    """Step back OUT to the park (clears 'here'). From the park a bare 'look'
    shows the whole overview again."""
    state = _load(save_path)
    kind, place = _here_kind(state, who)
    if kind == "park":
        return _say("here_already_park",
                    "You're already out in the park. Step into a room with 'go "
                    "to <room>'.")
    _set_here(save_path, None, who)
    return _say("here_left",
                "You step back out to the park, leaving {room_name}. A bare "
                "'look' now shows the whole park again.",
                room_name=_here_place_label(state, kind, place))


def go_to_room(save_path, target, who=""):
    """Step INTO a place -- a room, the village, or the den. It becomes 'here',
    so a bare 'look' shows it and 'let mice live here' knows which room you mean.
    Carries no creatures (that's 'move'). A miss / typo asks back, never dead-
    ends."""
    state = _load(save_path)
    phrase = _strip_lead((target or "").strip(),
                         ("to", "into", "in", "the", "a", "an", "over",
                          "toward", "towards", "inside"))
    if not phrase:
        room_names = [r.get("name", "") for r in state.get("rooms", [])
                      if r.get("name")]
        if not room_names:
            return _say("here_go_none",
                        "There are no rooms to step into yet -- dig for "
                        "materials and build one first.")
        return _say("here_go_where",
                    "Go where? Your rooms are: {options} (or 'go to the "
                    "village' / 'go to the den'). Try 'go to {first}'.",
                    options=", ".join(room_names), first=room_names[0])
    # An AREA is somewhere you can go. Tried before the ordinary lookup
    # because a kind word would otherwise swallow it (see _area_rooms), and
    # after nothing at all on a park with no areas.txt.
    #
    # Deliberately NOT the "standing in an area, not in a room" state that
    # docs/design/areas-and-neighbours.md calls the bulk of the gating work.
    # That is a new place to be, and every command that asks "where am I" has
    # to answer for it. This is the cheap half the same doc recommends trying
    # first: the park sorts out which room you meant and walks you there.
    _area_name, _area_in = _area_rooms(state, phrase)
    if _area_name and _area_in:
        # Occupancy ranks the candidates, exactly as it does for a kind word
        # (the-next-big-pieces.md piece 1): an empty room is not an equally
        # good answer to "take me to the aviaries". All empty is not a menu,
        # it is information -- so it gets said, with the rooms named, and
        # every one of them is still reachable by name.
        # Not the room you're already standing in. "Go to the cottages" from
        # inside one of the cottages offering you the cottage you are in is a
        # choice between staying put and staying put.
        _from = _here_room(state, who)
        _here_id = _from.get("id") if isinstance(_from, dict) else None
        _cands = [r for r in _area_in if r.get("id") != _here_id] or _area_in
        _occupied = [r for r in _cands if r.get("creatures")]
        _pick = _occupied or _cands
        if len(_pick) == 1:
            _room = _pick[0]
            _set_here(save_path, _room["id"], who)
            return (_say("here_entered_area",
                         "You head over to {area}, and into {room_name}.",
                         area=_area_name, room_name=_room.get("name", "here"))
                    + "\n\n" + _describe_room(_room))
        if _occupied:
            # Answerable: naming one of them re-runs the command. Same shape
            # as every other "which room did you mean".
            raise _Ambiguous("room", [r.get("name", "?") for r in _occupied])
        return _say("here_area_all_empty",
                    "{area} is all empty just now — {rooms}. Say 'go to' one "
                    "of them by name, or 'rooms' to hear the whole park.",
                    area=_area_name,
                    rooms=_join_readable([r.get("name", "a room")
                                          for r in _cands]))

    # Declared: go takes a <place> before a <room>, so 'go to the village'
    # means the village. (Converted 2026-08-18.) A compass direction never
    # reaches here -- command() answers those before the verb runs -- but it
    # stays on the sheet because it is a thing you can say to 'go'.
    _slot = _read_one("go", 0, phrase, state)     # may raise _Ambiguous
    place = _slot.value("room")
    kind = _slot.value("place") or ("room" if place is not None else None)
    if kind is None:
        # A CREATURE'S NAME is a place, in the one sense that matters: it is
        # where they are. `go to Thatcher` used to fall through to the fuzzy
        # room guess below and answer "did you mean the data center?" -- an
        # unrelated room, and an answerable one, so saying yes walked you to
        # entirely the wrong place. Meanwhile `where is Thatcher` knew perfectly
        # well he was in the owl roost. The park had the answer and refused to
        # use it.
        #
        # Tried BEFORE the fuzzy room hit and AFTER the real room lookup above,
        # which is the existing precedence: a room somebody NAMED still wins,
        # and only then does an exact creature beat a fuzzy room.
        try:
            _cat, _loc = _resolve_creature(state, phrase)
        except (_DidYouMean, _Ambiguous):
            raise                       # answers, not failures -- let them ask
        except Exception:
            _cat, _loc = None, None
        if _cat is not None and _loc is not None:
            _name = _cat.get("name", phrase)
            if isinstance(_loc, dict):
                _set_here(save_path, _loc["id"], who)
                return (_say("here_entered_with",
                             "You step into {room_name}, where {name} is.",
                             room_name=_loc.get("name", "here"), name=_name)
                        + "\n\n" + _describe_room(_loc))
            # The village or the den -- same step, that place's own view.
            _set_here(save_path, _loc, who)
            return (_say("here_entered_with",
                         "You step into {room_name}, where {name} is.",
                         room_name=_here_place_label(state, _loc, None),
                         name=_name)
                    + "\n\n" + look(save_path, _loc, who))
        if _near_rooms(state, phrase):
            return _did_you_mean_room(state, phrase)   # raises -> answerable
        return _say("here_go_no_room",
                    "There's no room called '{room}'. Say 'rooms' to hear "
                    "them, or 'make a room' to build one.", room=phrase)
    if kind == "park":
        # Stepping OUT to the park -- stored as _here=None -- then the whole-park
        # overview, same as a bare 'look' out here.
        _set_here(save_path, None, who)
        return (_say("here_entered_park", "You head out into the park.")
                + "\n\n" + look(save_path, "park", who))
    if kind == "room":
        _set_here(save_path, place["id"], who)
        return (_say("here_entered", "You step into {room_name}.",
                     room_name=place["name"]) + "\n\n" + _describe_room(place))
    # The village / den -- step in, then show that place's own view (paginated).
    _set_here(save_path, kind, who)
    label = _here_place_label(state, kind, None)
    return (_say("here_entered", "You step into {room_name}.", room_name=label)
            + "\n\n" + look(save_path, kind, who))


def move(save_path, creature, destination, who=""):
    """Move a creature to a room (by name) or to the village. e.g. move
    'Mittens' to 'Indoor 1', or move 'Mittens' to 'village'. Paired creatures
    and nursing mothers bring their dependents along; a baby still nursing
    can't be moved without its mother. A group phrase ('all in Indoor 1',
    'everyone', 'all the cats') moves the whole group at once."""
    state = _load(save_path)
    # ------------------------------------------------------------------
    # MOVE IS DECLARED, NOT HAND-READ.  (Converted 2026-08-18.)
    #
    # Both halves. WHO is a group before it is one animal -- 'all the cats'
    # has to win over a creature lookup -- and WHERE is a place before it is
    # a room, so 'to the village' means the village. Both orders are one line
    # in tff_grammar.VERBS["move"] now instead of four lookups in here.
    # ------------------------------------------------------------------
    src = _read_one("move", 0, creature, state)
    group = src.value("group")
    if group is not None:
        if group.get("error"):
            return group["error"]
        _here = _here_room(state, who)
        # Standing in a room, a group means the ones in it, as it does for
        # every other verb. 'move all elders to village', said among the cats,
        # emptied the pond (27 Dec 2026). Naming a place still reaches it.
        if (_here is not None and "park" not in creature.lower().split()
                and len(group.get("rooms") or []) == len(state["rooms"])
                and _explicit_creature_list(state, creature) is None):
            others = [loc for _c, loc in group["pairs"] if loc is not _here]
            group = dict(group, pairs=[p for p in group["pairs"]
                                       if p[1] is _here])
            if others and not group["pairs"]:
                return _say(
                    "move_group_elsewhere",
                    "{label}: none of them are here in {here}. They're in "
                    "{rooms}. Go there first, or say 'move {label_low} in the "
                    "park to {dest}'.",
                    label=group["label"][:1].upper() + group["label"][1:],
                    label_low=group["label"], here=_here["name"],
                    rooms=_cap_and_tally(list(dict.fromkeys(
                        r["name"] for r in others)), "room"), dest=destination)
        return _move_group(state, save_path, group, destination)
    cat, where = src.value("creature") or (None, None)
    if cat is None:
        return _did_you_mean_creature(state, creature)
    dest = (destination or "").strip()

    dst = _read_one("move", 1, dest, state)
    if dst.value("place") == "village":
        if where == "village":
            return _say("move_already_in_village",
                        "{name} is already in {place}.",
                        name=cat["name"], place=_village_name(state))
        if where == "den":
            _leave_den(cat)
            state.get("den", []).remove(cat)
            cat["moved_to_village_at"] = time.time()
            state.setdefault("village", []).append(cat)
            _save(state)
            return _say("creature_to_village",
                        "{name} has gone to live in {village_name}. You can "
                        "visit them any time.",
                        name=cat["name"], village_name=_village_name(state))
        moved, reason = tff_engine.move_creature_to_village(state, where["id"], cat["id"])
        if moved:
            _save(state)
            return _say("creature_to_village",
                        "{name} has gone to live in {village_name}. You can "
                        "visit them any time.",
                        name=cat["name"], village_name=_village_name(state)
                        ) + _left_behind(state, [cat])
        return _move_refusal(cat, reason)

    dest_room = dst.value("room")
    if dest_room is None:
        if _near_rooms(state, dest):
            return _did_you_mean_room(state, dest)  # raises -> answerable
        return _say("move_no_such_room",
                    "There's no room called '{token}'. Build one first, "
                    "or move to 'village'.", token=destination)
    if where == dest_room:
        return _say("move_already_there", "{name} is already in {room_name}.",
                    name=cat["name"], room_name=dest_room["name"])
    if not tff_engine.room_allows_species(dest_room, cat.get("species")):
        _sp = cat.get("species")
        _wpl = _species_word_plural(_sp)
        # As with adopt: if the room's TYPE could host them, they're just not on
        # the guest list yet -- teach 'let ... live'. Otherwise the type can't.
        if _sp in tff_engine.room_type_compatible_species(dest_room.get("type")):
            return _say(
                "move_room_species_letlive",
                "{room_name} isn't set up for {word_pl} yet -- but it could be. "
                "Say 'let {word_pl} live in {room_name}', then move them in.",
                room_name=dest_room["name"], word_pl=_wpl)
        return _say(
            "move_room_species_wrong",
            "{room_name} doesn't accept {word_pl}. Try a room that does, or "
            "build one.",
            room_name=dest_room["name"], word_pl=_wpl)
    if len(dest_room.get("creatures", [])) >= dest_room.get("slot_count", 0):
        return _say("room_is_full_build_another",
                    "{room_name} is full ({slots} slots). Free a slot or "
                    "build another room.",
                    room_name=dest_room["name"],
                    slots=dest_room["slot_count"])
    # Offstage sources (village / den) have no source-room, so place the
    # creature directly (mirrors how the engine seeds creatures into rooms).
    # Claiming a youngster out of the den is the "keep this one" path — it
    # sheds the den tags so the homecoming pass leaves it be.
    if where in ("village", "den"):
        if where == "den":
            _leave_den(cat)
        state.get(where, []).remove(cat)
        dest_room["creatures"].append(cat)
        _save(state)
        src_label = _den_name(state) if where == "den" else _village_name(state)
        return _say("move_welcomed_in",
                    "Welcomed {name} from {place} into {room_name}.",
                    name=cat["name"], place=src_label,
                    room_name=dest_room["name"])
    moved, reason = tff_engine.move_creature_to_room(
        state, where["id"], dest_room["id"], cat["id"])
    if moved:
        _save(state)
        return _say("creature_moved", "{name} moved to {room_name}.",
                    name=cat["name"], room_name=dest_room["name"])
    return _move_refusal(cat, reason)


def where_can_i_go(save_path, word, who=""):
    """Answer a compass word with where you can actually go from here.

    A direction is a movement INTENT, and the honest reply to one in a park
    with no compass is the thing a text adventure has always printed at the
    bottom of a room: the exits. Never a dead end, and never an offer to learn
    'east' as a verb -- a structural word taught as a verb lies dormant until
    its token becomes real, and then fires on every line that starts with it.

    When park_words/areas.txt has anything in it, the same exits get grouped:
    the rooms sharing your area named individually, the other areas named as
    areas. Twenty-seven rooms in one undifferentiated list is not a shape, and
    a shape is the whole point of the file.

    **The unauthored park is untouched.** No areas.txt content means the exact
    reply this function gave before -- that matters more than the feature does.
    Areas are optional, most parks will never have one, and the first rule of
    this whole piece (docs/design/areas-and-neighbours.md, rule 4) is that
    drawing a map must never make a room harder to reach than it is today.
    Every branch below still names somewhere to go, and 'go to <room>' is
    resolved elsewhere and never consulted this file at all.
    """
    state = _load(save_path)
    here = _here_room(state, who)
    rooms = [r for r in state.get("rooms", []) if r.get("name")]
    names = [r.get("name", "") for r in rooms]
    if here is not None:
        names = [n for n in names if n != here.get("name")]
    places = names + [_village_name(state), _den_name(state)]
    if not places:
        return _say("direction_nowhere",
                    "There's nowhere to go yet — the park is still empty. "
                    "Try 'dig 50' out here, then 'build' somewhere.")

    areas = _area_map(state)
    if areas:
        # Rule 2: the village and the den are always reachable and never
        # "nearby". They aren't places you stand -- the village alone holds
        # more creatures than every room combined -- so putting them in an
        # area would make the map about storage.
        by_area = {}
        for r in rooms:
            a = areas.get(r.get("id"))
            if a:
                by_area.setdefault(a, []).append(r)
        unplaced = [r for r in rooms if not areas.get(r.get("id"))]
        here_area = areas.get(here.get("id")) if here is not None else None

        # One announcement key PER LINE, joined here -- not one key holding
        # newlines. announcements.txt is strictly 'key: template', one line
        # each, read with a per-line loop: a literal newline inside a value
        # orphans everything after it, and an orphan has no colon so it is
        # skipped in silence. The room survey already does it this way
        # (rooms_overview_*), and it has the better property anyway -- each
        # line is separately rewordable.
        if here_area:
            nearby = [r for r in by_area.get(here_area, [])
                      if r.get("id") != here.get("id")]
            # Sort the real areas, THEN append the catch-all, so it stays last.
            # Sorting it with them put "elsewhere in the park" ahead of
            # "indoors" on the strength of its first letter, which reads as
            # though it were an area of its own -- and it is precisely not one.
            others = sorted(a for a in by_area if a != here_area)
            if unplaced:
                others.append("elsewhere in the park")
            return _lines([
                _say("direction_area_here",
                     "You're in {here}, in {area}.",
                     here=here.get("name", "a room"), area=here_area),
                _say("direction_area_nearby", "Nearby: {nearby}.",
                     nearby=(_nearby_line(nearby) if nearby
                             else "nothing else here yet")),
                _say("direction_area_others", "Other areas: {others}.",
                     others=(_join_readable(others) if others
                             else "none yet")),
                _say("direction_area_howto_room",
                     "Say 'leave' to step back out, 'go to' any room by "
                     "name, or 'rooms' to hear them all."),
            ])

        # Standing in a room the file never placed, or out in the park. Both
        # get the areas as areas: there is no "nearby" to answer with, and
        # listing every room individually is what the file exists to stop.
        listed = sorted(by_area)
        if unplaced:
            listed.append("elsewhere in the park")
        if here is not None:
            return _lines([
                _say("direction_area_here_unplaced",
                     "You're in {here}, which isn't in any area yet.",
                     here=here.get("name", "a room")),
                _say("direction_area_all", "Areas in the park: {areas}.",
                     areas=_join_readable(listed)),
                _say("direction_area_howto_room",
                     "Say 'leave' to step back out, 'go to' any room by "
                     "name, or 'rooms' to hear them all."),
            ])
        return _lines([
            _say("direction_area_park", "The park is in areas: {areas}.",
                 areas=_join_readable(listed)),
            _say("direction_area_howto_park",
                 "Say 'go to' any room or area by name, or 'rooms' to hear "
                 "them all."),
        ])

    where = _cap_and_tally(places, "place")
    if here is not None:
        return _say("direction_from_room",
                    "There's no compass here — the park is places with names. "
                    "You're in {here}. Say 'leave' to step back out, or 'go "
                    "to' one of: {places}.",
                    here=here.get("name", "a room"), places=where)
    return _say("direction_from_park",
                "There's no compass here — the park is places with names. "
                "From out here you can go to: {places}. Say 'rooms' to hear "
                "them all.", places=where)
