"""The verbs that never grew a family -- adopting, digging, giving, rules.

WHAT KIND OF MARBLE THIS IS
---------------------------
The handful of actions that are each a complete thing on their own. `adopt`
welcomes a pair, `dig` turns up materials, `give` hands something over,
`let ... live in ...` says which animals a room will take, `convert` trades
things in, `things` lists your pockets, and `check my rules` reads every rule
file back and says what is wrong with it.

**This bucket is grouped by what its marbles are NOT**, and that is a weaker
reason than any other bucket here has. Every other module in the stack answers
one question -- where am I, who did you mean, what happened while I was away.
This one is "the ones with no siblings". It is stated plainly rather than
dressed up, because the honest version is useful to whoever comes next: **if
two of these ever grow a family of their own, they should leave and take it
with them.** `adopt` is the likeliest -- adoption already reaches into rooms,
species, pairing and the den, and a second adoption verb would make it a
family.

Measured before it moved: **zero reaches up into `tff_play`.** That is real,
and it is worth noticing that a bucket can be well-separated and still be
weakly *named*. Separation and coherence are different properties, and only one
of them is measurable.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import difflib
import json
import pathlib
import random
import re
import shutil
import time

import tff_engine
# The content shelves, bound by NAME -- the SAME dicts every module holds, so a
# `reload` that refills them in place is visible here too. Binding a shelf is
# safe; REBINDING one with `=` is what this codebase forbids.
from tff_engine import ROOM_TYPES, SETTINGS, SPECIES_DATA
import tff_rules
from tff_play_core import *          # noqa: F401,F403
import tff_play_turn
from tff_play_turn import _load, _save, _save_later
from tff_play_where import *         # noqa: F401,F403
from tff_play_who import *           # noqa: F401,F403
from tff_play_describe import *      # noqa: F401,F403
from tff_play_catalogs import *      # noqa: F401,F403
from tff_play_looking import *       # noqa: F401,F403
# `adopt` peels the leading words off what was typed before resolving it.
from tff_play_frontdoor import _strip_front_tokens

# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import adopt_pair`. A bound import takes a private copy at
# import time, so anything that later swaps the engine's function is invisible
# here and this module quietly calls the old one.

__all__ = ["_welcome_home", "adopt", "dig", "_a_few_things", "give", "keep", "take", "let_live", "things", "convert",
           "backups", "_backup_summary", "restore",
           "maybe_auto_backup", "_auto_backups", "_backup_places",
           "_backup_files", "_backup_row",
           "_split_placement", "_placement_splits", "_find_placed_thing",
           "check_rules", "room_accepts", "_letlive_split", "_letlive_intent"]


def room_accepts(save_path, room):
    """'what can live in Glade 6' / 'what can I adopt into the nook' -> which
    animals that room takes and how much space is free. The read-only twin of
    the "It can house: ..." line you get when you build one."""
    state = _load(save_path)
    room = _strip_lead((room or "").strip(), ("the", "a", "an")).strip()
    if not room:
        rooms = [r.get("name", "") for r in state.get("rooms", []) if r.get("name")]
        if not rooms:
            return _say("list_no_rooms",
                        "There aren't any rooms yet -- dig for materials "
                        "and build one.")
        return ("Which room? Try 'what can live in %s'. Your rooms are: %s."
                % (rooms[0], ", ".join(rooms)))
    # Declared: `accepts` takes a <room>. (Converted 2026-08-18.)
    target = _read_one("accepts", 0, room, state).value("room")
    if target is None:
        return _did_you_mean_room(state, room)
    tid = target.get("type", "indoor")
    house = sorted(_species_word(s) for s in tff_engine.room_type_compatible_species(tid))
    free = int(target.get("slot_count", 0)) - len(target.get("creatures", []))
    if not house:
        return _say("room_takes_nobody",
                    "{room_name} doesn't take any animals yet -- no species "
                    "is set up to live in a {kind} room.",
                    room_name=target["name"], kind=tid)
    return _say("room_can_house",
                "{room_name} can house: {species}. {count} free slot{s} "
                "right now. Welcome a pair with 'adopt {one} into "
                "{room_name}'.",
                room_name=target["name"], species=_join_readable(house),
                count=free, s=("" if free == 1 else "s"), one=house[0])


def _letlive_split(low):
    """From a lowered 'let X live in Y' line, return (species_phrase,
    room_phrase). Peels the lead words off the front, then splits the rest on
    the first 'middle' joining word (live / belong / in / to ...): the species
    sits before it, the room after. Articles are kept on the room phrase so a
    room actually named 'the mouse house' still resolves. The peel sets are the
    code-side structural words (articles, prepositions) UNION the words from
    living.txt, so a hand-added trigger word peels just like a built-in one."""
    living = _living_token_set()
    # The structural halves read the SAME files the rest of the parser reads.
    # _LIVING_FRONT's articles and _LIVING_MID's prepositions were a second
    # copy of words that now live in park_words/little_words.txt and
    # joining_words.txt -- so a translator who put their articles in one file
    # found this frame still peeling English ones. Unioned rather than
    # replaced: the code tuples carry lead verbs ('let', 'permit') and shapes
    # ('can', 'stay') the little-word files have no business holding.
    #
    # little_words goes to FRONT only, deliberately. Articles are not peeled
    # from the middle, so a room actually named 'the mouse house' survives.
    _start, _mid = _load_living_frame()
    front = set(_start) | living | set(_little_words())
    mid = set(_mid) | living | set(_joining_words())
    after = _strip_front_tokens(low, front)
    words = after.split()
    for i, w in enumerate(words):
        if w.strip(".,!?") in mid:
            species_phrase = " ".join(words[:i]).strip()
            room_phrase = _strip_front_tokens(" ".join(words[i:]), mid)
            return species_phrase, room_phrase
    # No middle word at all -- treat the whole thing as the species guess, and
    # let the caller ask which room.
    return after, ""


def _letlive_intent(text):
    """Decide whether `text` is a 'let mice live in the mouse house' command,
    and if so return {species_phrase, room_phrase} for let_live to act on.
    Returns None for anything else, so we never hijack an ordinary command.

    The claim requires a trigger word from living.txt PLUS a SPECIES anchor
    (the extracted species phrase resolves, or is a close near-miss). Anchoring
    on the species -- not the room -- is deliberate: a room a player NAMED with
    a trigger word ('Live Oak', 'the Burrow they Let') must not turn 'care for
    Live Oak' into a guest-list edit. A missing / typo'd ROOM is handled inside
    let_live (it asks which room), so we don't need to resolve it here."""
    low = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not _has_living_trigger(low):
        return None
    _ensure_content()
    species_phrase, room_phrase = _letlive_split(low)
    if not species_phrase:
        return None
    sid = _resolve_species(species_phrase)
    species_near = bool(difflib.get_close_matches(
        species_phrase, _known_species_names(), n=1, cutoff=0.72))
    if not (sid or species_near):
        return None
    return {"species_phrase": species_phrase, "room_phrase": room_phrase}


def let_live(save_path, species_phrase, room_phrase, who=""):
    """Widen a room's guest list so a species is welcome to live there. Places
    no animals -- that's adopt; this just opens the door. 'let mice live in the
    mouse house'. Reuses the engine's room-retype planner, which widens safely
    and never evicts anyone on a widen. Missing / typo'd pieces ask back (a
    did-you-mean), never dead-end."""
    state = _load(save_path)
    # Declared: <animal> lives in <room>. (Converted 2026-08-18.)
    sid = (_read_one("letlive", 0, species_phrase, state).value("animal")
           if species_phrase else None)
    if sid is None:
        if not species_phrase:
            return _say("letlive_which_species",
                        "Which animal should be able to live there? Name one, "
                        "like 'let mice live in {room}'.",
                        room=room_phrase or "the room")
        # A named-but-unknown species: offer the closest guess, then re-run the
        # whole line once they confirm (the learn-species pending remembers it).
        return _ask_learn_species(save_path, species_phrase,
                                  f"let {species_phrase} live in {room_phrase}",
                                  who)
    word = _species_word(sid)
    word_pl = _species_word_plural(sid)
    # 'let mice live here' / '... in this room' / no room named -> the room the
    # player is standing in. Otherwise resolve the room they named.
    _rp_key = _strip_lead((room_phrase or "").strip().lower(),
                          ("in", "the", "this")).strip()
    if _rp_key in ("here", "room", "this room", ""):
        room = _here_room(state, who)
        if room is None:
            room_phrase = ""            # so the guide below reads cleanly
    else:
        # may raise _Ambiguous -> asks which
        room = _read_one("letlive", 1, room_phrase, state).value("room")
    if room is None:
        if room_phrase and _near_rooms(state, room_phrase):
            return _did_you_mean_room(state, room_phrase)   # raises -> answerable
        return _say("letlive_no_room",
                    "Which room should {word_pl} be able to live in? Name it, "
                    "like 'let {word_pl} live in Indoor 1' -- or 'make a room' "
                    "to build them one.",
                    word_pl=word_pl)
    _type_compat = tff_engine.room_type_compatible_species(room.get("type"))
    # An empty type-compat list means nobody has claimed this room type
    # yet -- that is OPEN, not closed, so let them move in and let the
    # species claim the type below. (This branch used to refuse every
    # species for such a room while `move` happily admitted cats.)
    if _type_compat and sid not in _type_compat:
        # The room's TYPE genuinely can't host this species (fish in an aviary).
        # Don't widen -- explain, and point at the room types that DO suit them.
        spec = (SPECIES_DATA.get(sid) or {}).get("spec") or {}
        good = [tff_engine.ROOM_TYPES.get(t, {}).get("name", t)
                for t in (spec.get("compatible_room_types") or [])]
        return _say("letlive_wrong_type",
                    "{room_name} is {a_type}, and {word_pl} can't live in that "
                    "kind of room. {word_cap} belong in {good}. Try 'make a "
                    "room' to build one just for them.",
                    room_name=room["name"],
                    a_type=tff_engine.ROOM_TYPES.get(room.get("type"), {})
                        .get("name", room.get("type", "that type")),
                    word_pl=word_pl, word_cap=word_pl.capitalize(),
                    good=(_join_readable(good) if good
                          else "a room type of their own"))
    allowed = list(room.get("allowed_species") or [])
    if sid in allowed:
        return _say("letlive_already",
                    "{word_pl} can already live in {room_name}. Welcome a pair "
                    "with 'adopt {word}'.",
                    word_pl=word_pl, room_name=room["name"], word=word)
    # Nobody claims this room TYPE yet, so there is nothing for the guest list
    # to be a narrowing OF: `plan_room_retype` intersects with the type's compat
    # set, an empty set intersects to empty, and the room came out exactly as
    # open as it went in -- while the reply said "Done". Which means the one
    # sentence in the game for saying who a custom room is FOR did nothing at
    # all, and the room went on taking every species that walked past it.
    # The species' own compatible_room_types is the single source of truth, so
    # that is where the claim has to be written.
    if not _type_compat:
        import tff_room_author
        tff_room_author.add_room_type_to_species(sid, room.get("type"))
        tff_engine.load_types()
        _type_compat = tff_engine.room_type_compatible_species(room.get("type"))
    plan = tff_engine.plan_room_retype(state, room["id"], allowed_species=allowed + [sid])
    if plan.get("status") != "ok":
        # A widen should always be 'ok'; if it somehow isn't, don't pretend.
        return _say("letlive_no_change",
                    "Nothing changed -- {word_pl} couldn't be added to "
                    "{room_name} just now.",
                    word_pl=word_pl, room_name=room["name"])
    tff_engine.apply_room_retype(state, room["id"], plan)   # widen -> no one is evicted
    _save(state)
    return _say("letlive_done",
                "Done -- {word_pl} can live in {room_name} now. Welcome a pair "
                "with 'adopt {word}'.",
                word_pl=word_pl, room_name=room["name"], word=word)


def things(save_path):
    """'things' -- what you have that can be given away."""
    state = _load(save_path)
    stock = tff_engine.giftable_items(state)
    if not stock:
        return _say("give_nothing_to_give",
                    "You haven't got anything to give yet — dig in the park "
                    "and see what turns up.")
    rows = [f"  - {name} ({count}) - {desc}" if desc else f"  - {name} ({count})"
            for name, (count, desc) in sorted(stock.items())]
    return _say("things_title",
                "What you have. You could give any of it to someone:") + "\n" + "\n".join(rows)


def convert(save_path, room, new_type):
    """Change a room's type. Creatures that don't fit the new type are moved
    to another room or the village."""
    state = _load(save_path)
    # Declared: <room> to <kind of room>. (Converted 2026-08-18.)
    target = _read_one("convert", 0, room, state).value("room")
    if target is None:
        return _say("miss_room_simple",
                    "There's no room called '{token}'.", token=room)
    tid = _read_one("convert", 1, new_type, state).value("roomtype")
    if tid is None:
        names = ", ".join(sorted(
            (s.get("name") or t) for t, s in ROOM_TYPES.items()))
        return _say("convert_no_such_type",
                    "There's no room type called '{token}'. Types: "
                    "{types}.", token=new_type, types=names)
    plan = tff_engine.plan_room_retype(state, target["id"], new_type=tid)
    status = plan.get("status")
    if status == "no_change":
        return _say("convert_already", "{room_name} is already "
                    "{kind_phrase} room.", room_name=target["name"],
                    kind_phrase="%s %s" % (_an(tid), tid))
    if status == "no_allowed_species":
        return _say("convert_no_species_left",
                    "Converting {room_name} to {kind} would leave it with "
                    "no species allowed, so I didn't.",
                    room_name=target["name"], kind=tid)
    if status != "ok":
        return _say("convert_failed",
                    "Couldn't convert {room_name} ({reason}).",
                    room_name=target["name"], reason=status)
    moved = tff_engine.apply_room_retype(state, target["id"], plan)
    _save(state)
    msg = _say("room_edit_type_changed",
               "Converted {room_name} to {kind_phrase} room.",
               room_name=target["name"],
               kind_phrase="%s %s" % (_an(tid), tid))
    if moved:
        msg += _say("convert_moved_out",
                    " Moved out (didn't fit the new type): {names}.",
                    names=", ".join(moved))
    return msg


def check_rules(save_path, phrase="", who="", also=()):
    """Read every rule file in the park back and say what is wrong with them.

    The one thing step one of the rules work gives a player on the day it
    lands, and the reason that step is worth shipping on its own.

    **A mistake in a rule file has always been silent.** Write a duration the
    park cannot read and `_parse_needs_text` drops the need without a word --
    not a warning, not a note in a log, nothing. The need simply is not in the
    game. Somebody who cannot see the file has no way to discover that what
    they wrote never took. Moving rules into files a person edits is worth
    very little if the files can be wrong in silence, and this is the half
    that was missing.

    Says the good news too, deliberately. A checker that only ever speaks up
    when something is broken teaches you to dread running it; one that says
    "all twenty-one are fine" is one you will actually type.
    """
    state = _load(save_path)
    lines, bad = [], set()

    def _duration_check(field, value):
        if field != "decay":
            return None
        if value.strip().lower() == "never":
            return None
        try:
            tff_engine.parse_duration(value)
        except (ValueError, TypeError):
            return _say("check_rules_bad_duration",
                        "I don't know how long that is.")
        return None

    # Every species' needs.txt, by name, so a complaint says WHOSE file.
    fields = tff_engine._need_line_fields()
    checked = 0
    for sid in sorted(tff_engine.SPECIES_DATA):
        path = (tff_engine.TEXT_DIR / "species"
                / str(sid) / "needs.txt")
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        checked += 1
        # An empty needs.txt is a design choice, not a mistake -- fish ship
        # one on purpose. Only complain about a file that tried and failed.
        if not [ln for ln in text.splitlines()
                if ln.strip() and not ln.strip().startswith("#")]:
            continue
        for p in tff_rules.problems(text, fields, required=("decay",),
                                    check_value=_duration_check, kind="need"):
            # Counted by FILE, not by complaint. One species with three slips
            # is one file to go and look at, and "3 of them" about 1 file is
            # the kind of number that makes somebody think their park is in
            # far worse shape than it is.
            bad.add(str(sid))
            lines.append(_say("check_rules_problem",
                              "{where}: {what} {fix}",
                              where=_species_word(sid),
                              what=p.message, fix=p.suggestion).strip())

    # Words given two jobs (tff_play_teaching.words_that_cannot_work).
    for where, said in also:
        bad.add(where)
        lines.append(said)

    # And the keeper's own moments -- the one rule file where a mistake is
    # invisible without this, because a moment that cannot be read simply
    # never fires and looks exactly like one whose condition is not true yet.
    moments_file = tff_engine._moments_path()
    if moments_file.exists():
        checked += 1
        for problem in tff_engine.moment_problems(state):
            bad.add("moments")
            lines.append(_say("check_rules_problem", "{where}: {what} {fix}",
                              where=_say("check_rules_moments_file", "moments"),
                              what=problem, fix="").strip())

    _save(state)
    if not bad:
        return _say("check_rules_all_well",
                    "I read {count} of your rule files and they all look "
                    "right to me.", count=checked)
    return (_say("check_rules_header",
                 "I read {count} of your rule files. {bad} of them have "
                 "something to put right:", count=checked, bad=len(bad))
            + "\n" + "\n".join("  " + ln for ln in lines))


def _a_few_things(stock):
    """What's in your pockets, for a sentence: a handful, then how to hear the
    rest. The whole list is a flood in a screen reader."""
    names = sorted(stock)
    if len(names) <= _FEED_NAME_CAP:
        return _join_readable(names)
    return _say("keep_things_more",
                "{things}, and {n} more - say 'things' to see them all",
                things=", ".join(names[:_FEED_NAME_CAP]),
                n=len(names) - _FEED_NAME_CAP)


def give(save_path, item_phrase, creature_phrase, who=""):
    """'give the toy mouse to Bonny' -- hand a dug-up thing to a creature.

    Anything you've dug up can be given. A gift is permanent, belongs to that
    creature, and remembers who it came from -- care that doesn't drain away."""
    state = _load(save_path)
    item_phrase = _strip_lead((item_phrase or "").strip(),
                              ("a", "an", "the", "some", "my", "our"))
    creature_phrase = _strip_lead((creature_phrase or "").strip(),
                                  ("to", "a", "an", "the"))
    stock = tff_engine.giftable_items(state)
    if not item_phrase or not creature_phrase:
        return _say("say_give_syntax",
                    "Say: give <thing> to <creature>. For example: give the "
                    "toy mouse to Mittens. Say 'things' to see what you have.")
    if not stock:
        return _say("give_nothing_to_give",
                    "You haven't got anything to give yet — dig in the park "
                    "and see what turns up.")
    # Which thing? Exact first, then a forgiving partial, then ask.
    key = _resolve_gift_item(item_phrase, stock)   # raises _DidYouMean / _Ambiguous
    if key is None:
        # A thing the park HAS, that you have none of, is a different answer
        # from a thing the park has never heard of -- and until now it got the
        # second one, under a list of the twenty-odd things nobody asked
        # about. `give_none_left` was registered and wired and had never once
        # been said, because the branch it hung off could not be reached.
        # Asked of the item POOLS, not of your history: the park does not need
        # to remember that you once had a shell for "you've none left" to be
        # true, and making it remember would mean changing what three separate
        # places do when a count hits zero.
        ran_out = tff_engine.a_giftable_kind(item_phrase)
        if ran_out:
            return _say("give_none_left",
                        "You've no {thing} left to give.", thing=ran_out)
        return _say("give_no_such_thing",
                    "You haven't got {thing} to give. You have: {things}.",
                    thing=item_phrase, things=_a_few_things(stock))
    # Declared: give <thing> to <creature>. (The creature half; the thing half
    # needs your pockets, not the park, so it keeps its own lookup.)
    cat, where = (_read_one("give", 1, creature_phrase, state)
                  .value("creature") or (None, None))   # may raise
    if cat is None:
        if _near_creatures(state, creature_phrase):
            return _did_you_mean_creature(state, creature_phrase)  # raises
        return _say("give_no_such_creature",
                    "There's no one here called '{name}'.",
                    name=creature_phrase)
    gift, err = tff_engine.give_item(state, key, cat, keeper=who)
    if err == "none_left":
        return _say("give_none_left",
                    "You've no {thing} left to give.", thing=key)
    if err:
        return _say("give_no_such_thing",
                    "You haven't got {thing} to give. You have: {things}.",
                    thing=item_phrase, things=_a_few_things(stock))
    _save(state)
    left = tff_engine.giftable_items(state).get(key, (0, ""))[0]
    said = _say("give_given",
                "You give {name} the {thing}. {desc} It's theirs now.",
                name=cat.get("name", "?"), thing=key,
                desc=(gift.get("description") or "").strip())
    # A plain ribbon has nothing said about it, and no gap where it would be.
    return said.replace("  ", " ").strip() + (
        "" if left else _say("give_last_one",
                             " That was your last {thing}.", thing=key))


def _placement_splits(rest):
    """Every way this sentence could split into (thing, relation, as typed, holder).

    RIGHTMOST relation first, then longest phrase, because an item's own NAME
    can contain a relation word: "bell on a string on the sun-warmed mat" has
    two `on`s and only the second one is the placement. Splitting at the first
    one cut the item in half and then asked which bell you meant.

    This does not try to be clever about which is right -- it offers them in
    the likeliest order and lets the caller test each against the real
    resolvers, the same way the slot gate lets the matcher try a longer span.
    Guessing from the words alone is exactly what this codebase keeps getting
    wrong; asking what actually resolves is what it keeps getting right.

    The words come from park_words/relations.txt, so a keeper who wants
    `slightly behind` or `wedged under` adds ONE LINE and it works.
    """
    text = (rest or "").strip()
    low = text.lower()
    words = relation_words(_vocab_dir())
    found = []
    for phrase in words:
        pat = re.compile(r"(?<![\w'])" + re.escape(phrase) + r"(?![\w'])", re.I)
        for m in pat.finditer(low):
            if m.start() > 0:
                found.append((m.start(), len(phrase), m.end(), phrase))
    # Drop any match that sits INSIDE another one. "slightly behind" contains
    # "behind", and "behind" starts later -- so rightmost-first picked the
    # short one and collapsed a spot the keeper had deliberately made distinct.
    # Same for "wedged under" -> "under". A phrase contained in a longer match
    # is not a candidate; it is a fragment of one.
    kept = []
    for start, plen, end, phrase in found:
        inside = any(s2 <= start and end <= e2 and (e2 - s2) > (end - start)
                     for s2, _l2, e2, _p2 in found)
        if not inside:
            kept.append((start, plen, end, phrase))
    found = kept
    found.sort(key=lambda f: (-f[0], -f[1]))
    out = []
    for start, _len, end, phrase in found:
        out.append((text[:start].strip(), words[phrase],
                    text[start:end].strip(), text[end:].strip()))
    return out


def _split_placement(rest):
    """The likeliest single split, or (rest, "", "", "") if there is no relation
    word in the sentence at all. Kept for callers that want one answer."""
    splits = _placement_splits(rest)
    return splits[0] if splits else ((rest or "").strip(), "", "", "")


def keep(save_path, rest, who=""):
    """'keep the toy mouse in the nook', 'put the bell on the sun-warmed mat'.

    A thing can go loose in a room, or somewhere in relation to another thing
    that is already there. Both are the same sentence with a different word in
    the middle, and which word you used is remembered and said back to you.

    The first brick under rooms being PLACES rather than concepts. A placed
    thing does nothing mechanical, deliberately -- see
    docs/design/placing-things.md, where whether it SHOULD is an open question
    marked for the keeper, not to be answered by quietly implementing it.
    """
    state = _load(save_path)
    stock = tff_engine.giftable_items(state)
    if not stock:
        return _say("keep_nothing_to_keep",
                    "You haven't got anything to put down yet - dig in the "
                    "park and see what turns up.")

    # Try each way the sentence could split, rightmost relation first, and take
    # the first where BOTH halves resolve. An item's own NAME can contain a
    # relation word ("bell on a string"), so the words alone cannot decide --
    # the resolvers can. Guessing from words is what this codebase keeps
    # getting wrong; asking what actually resolves is what it keeps getting
    # right.
    chosen = None
    for item_phrase, relation, as_typed, holder_phrase in _placement_splits(rest):
        item_phrase = _strip_lead(item_phrase, ("a", "an", "the", "some", "my", "our"))
        holder_phrase = _strip_lead(holder_phrase, ("a", "an", "the"))
        if not item_phrase or not holder_phrase:
            continue
        try:
            key = _resolve_gift_item(item_phrase, stock)
        except (_DidYouMean, _Ambiguous):
            continue
        if key is None:
            continue
        try:
            room = _resolve_room(state, holder_phrase)
        except (_DidYouMean, _Ambiguous):
            room = None
        holder_room, holder_name = (None, None)
        if room is None:
            holder_room, holder_name = _find_placed_thing(state, holder_phrase)
        if room is None and holder_room is None:
            continue
        chosen = (key, relation, as_typed, room, holder_room, holder_name)
        break

    if chosen is None:
        item_phrase, _r, _t, holder_phrase = _split_placement(rest)
        item_phrase = _strip_lead(item_phrase, ("a", "an", "the", "some", "my", "our"))
        if not item_phrase or not holder_phrase:
            return _say("say_keep_syntax",
                        "Say: keep <thing> in <room>. For example: keep the "
                        "toy mouse in the nook. Say 'things' to see what you "
                        "have.")
        if _resolve_gift_item(item_phrase, stock) is None:
            # The same answer the give door gives, because they are the same
            # question -- CLAUDE.md's symmetry rule applied to a refusal.
            ran_out = tff_engine.a_giftable_kind(item_phrase)
            if ran_out:
                return _say("keep_none_left",
                            "You've no {thing} left to put down.",
                            thing=ran_out)
            return _say("keep_no_such_thing",
                        "You haven't got {thing} to put down. You have: "
                        "{things}.", thing=item_phrase,
                        things=_a_few_things(stock))
        return _say("keep_no_such_room",
                    "I couldn't find a room called '{room}'.",
                    room=_strip_lead(holder_phrase, ("a", "an", "the")))

    key, relation, as_typed, room, holder_room, holder_name = chosen

    if room is not None:
        thing, err = tff_engine.keep_item(state, key, room, keeper=who)
        if err:
            return _say("keep_no_such_thing",
                        "You haven't got {thing} to put down. You have: "
                        "{things}.", thing=key,
                        things=_join_readable(sorted(stock)))
        _save(state)
        return _say("keep_kept", "You put the {thing} in {room}. {desc}",
                    thing=key, room=room["name"],
                    desc=(thing.get("description") or "").strip()).strip()

    full = tff_engine.spot_taken_by(holder_room, relation, holder_name)
    if full:
        # What else is free comes from relations.txt, so the park offers the
        # keeper's own vocabulary back. Add a relation to the file and it turns
        # up here; there is no list of somewhere-elses in the code.
        free = tff_engine.free_spots(holder_room, holder_name,
                                     relations_known(_vocab_dir()))
        free = [relation_label(r, _vocab_dir()) for r in free][:_FEED_NAME_CAP]
        return _say("keep_spot_taken",
                    "The {holder} has already got the {things} {relation} it. "
                    "You could put the {thing} {free} it instead, or just "
                    "in {room}.", holder=holder_name,
                    things=_join_readable(sorted(full)),
                    relation=relation_label(relation, _vocab_dir()),
                    thing=key, free=_join_or(free) if free else "beside",
                    room=holder_room["name"])

    thing, err = tff_engine.keep_item(state, key, holder_room, keeper=who,
                                      relation=relation, holder=holder_name,
                                      as_typed=as_typed)
    if err:
        return _say("keep_no_such_thing",
                    "You haven't got {thing} to put down. You have: {things}.",
                    thing=key, things=_join_readable(sorted(stock)))
    _save(state)
    return _say("keep_placed",
                "You put the {thing} {relation} the {holder}, in {room}. {desc}",
                thing=key,
                relation=as_typed or relation_label(relation, _vocab_dir()),
                holder=holder_name, room=holder_room["name"],
                desc=(thing.get("description") or "").strip()).strip()


def _find_placed_thing(state, phrase):
    """(room, item name) for a thing already sitting in some room, or (None, None).

    Looked up across every room rather than just where you are standing,
    because `put the bell on the basket` should work whichever room the basket
    is in -- naming a thing is as specific as naming a room, and asking a
    person to also say which room would be the kind of bookkeeping this game
    exists to avoid.
    """
    want = (phrase or "").strip().lower()
    if not want:
        return None, None
    for room in state.get("rooms", []) or []:
        for kept in tff_engine.things_in(room):
            name = kept.get("item", "")
            if name.lower() == want:
                return room, name
    for room in state.get("rooms", []) or []:
        for kept in tff_engine.things_in(room):
            name = kept.get("item", "")
            if want in name.lower() or name.lower() in want:
                return room, name
    return None, None


def take(save_path, item_phrase, room_phrase, who=""):
    """'take the toy mouse from the nook' -- the other half of `keep`.

    Symmetric add/remove is a rule here, not a nicety: CLAUDE.md requires it,
    and a room you can put things into but never take them out of is a trap
    rather than a place.
    """
    state = _load(save_path)
    item_phrase = _strip_lead((item_phrase or "").strip(),
                              ("a", "an", "the", "some", "my", "our"))
    room_phrase = _strip_lead((room_phrase or "").strip(),
                              ("from", "out", "of", "a", "an", "the"))
    if not item_phrase or not room_phrase:
        return _say("say_take_syntax",
                    "Say: take <thing> from <room>. For example: take the toy "
                    "mouse from the nook.")
    room = _resolve_room(state, room_phrase)   # raises _DidYouMean/_Ambiguous
    if room is None:
        return _say("keep_no_such_room",
                    "I couldn't find a room called '{room}'.", room=room_phrase)
    kept = tff_engine.things_in(room)
    if not kept:
        return _say("take_room_empty",
                    "There's nothing in {room} to pick up.", room=room["name"])
    key = _resolve_gift_item(item_phrase, {t["item"]: (1, "") for t in kept})
    if key is None:
        return _say("take_not_in_room",
                    "There's no {thing} in {room}. In there: {things}.",
                    thing=item_phrase, room=room["name"],
                    things=_join_readable(sorted(t["item"] for t in kept)))
    thing, err = tff_engine.unkeep_item(state, key, room)
    if err:
        return _say("take_not_in_room",
                    "There's no {thing} in {room}. In there: {things}.",
                    thing=item_phrase, room=room["name"],
                    things=_join_readable(sorted(t["item"] for t in kept)))
    _save(state)
    return _say("take_taken", "You pick the {thing} up from {room}.",
                thing=key, room=room["name"])



def dig(save_path, times=1, who=""):
    """Dig in the park to gather materials for building rooms. Pass `times`
    to dig many times in one go (1-1000) — one big dig gathers a real haul so
    you can afford a room without spamming the command. Any daily digs budget
    (the digs_per_day setting) still applies, but the default is unlimited
    (digs_per_day = 0), so normally you can dig as much as you like.

    Digging is a PARK action -- you gather materials out in the park, not inside
    a room. From a room / village / den it redirects you to the park first."""
    state = _load(save_path)
    kind, _place = _here_kind(state, who)
    if kind != "park":
        return _say("dig_not_in_park",
                    "Digging happens out in the park. Say 'go to the park' "
                    "first, then dig.")
    try:
        times = int(times)
    except (TypeError, ValueError):
        times = 1
    # A thousand at once, since 28 Dec 2026: 'dig 1000' quietly dug a hundred,
    # and Christmas Day was a hundred and ninety lines of 'dig 100'.
    times = max(1, min(1000, times))
    found = {}
    # do_dig has always said WHICH kind of thing you turned up -- a common or
    # uncommon item, an object, or a treasure -- and hands back a description
    # for the last two. The batch rewrite counted them all into one haul, so
    # finding a treasure read exactly like finding an acorn and the description
    # was dropped on the floor. Treasures are kept aside here so they can say
    # what they are. (The five GUI-era messages that used to do this were
    # retired in that change; they were a duplicate set, not the missing
    # wiring. `dig_found_object` was retired later, when objects stopped
    # getting a line -- see the roll-call below.)
    notable = {}
    digs_done = 0
    for _ in range(times):
        event = tff_engine.do_dig(state)
        if event.get("kind") == "no_digs_left":
            break
        digs_done += 1
        ekind = event.get("kind")
        if ekind in ("item", "object", "treasure"):
            name = event["name"]
            found[name] = found.get(name, 0) + 1
            if ekind == "treasure":
                entry = notable.setdefault(
                    name, {"kind": ekind,
                           "description": event.get("description", ""),
                           "n": 0})
                entry["n"] += 1
    _save(state)
    if digs_done == 0:
        return _say("dig_no_digs_left",
                    "No digs left for today - the ground needs to rest. "
                    "Try again later.")
    if not found:
        haul = _say("dig_nothing_found", "nothing this time")
    else:
        haul = _join_readable([
            _say("dig_haul_entry", "{n} {name}",
                 n=n, name=tff_engine.pluralize(name, n))
            for name, n in sorted(found.items())])
    if digs_done == 1:
        lines = [_say("dig_report_one",
                      "Dug 1 time and found: {haul}.", haul=haul)]
    else:
        lines = [_say("dig_report_many",
                      "Dug {digs_done} times and found: {haul}.",
                      digs_done=digs_done, haul=haul)]
    # TREASURES get a line of their own. Objects don't: they are already in
    # the tally above, and describing every kind turned up made a 100-dig
    # report a second pass over the same haul -- reported by the keeper as
    # repetitive, from a real 100-dig in its own park.
    #
    # Rarest first, and that half matters more than the filter. The list used
    # to be sorted ALPHABETICALLY and then cut at six -- so a big dig showed
    # the same six openers every single time (Hamster wheel, beeswax candle
    # stub, bell on a string...) while the one-off find sat in the "...and 11
    # more" bucket. The cap wasn't hiding the boring ones, it was hiding the
    # interesting one, every time, by construction. Fewest-found leads now, so
    # the thing worth reading is the thing that survives the cap.
    shown = sorted(((name, info) for name, info in notable.items()
                    if info["kind"] == "treasure"),
                   key=lambda kv: (kv[1]["n"], kv[0]))
    for name, info in shown[:_ROLL_CALL_MAX]:
        lines.append(_say("dig_found_treasure",
                          "You found a treasure: {name} — {description}",
                          name=name, description=info["description"]))
    if len(shown) > _ROLL_CALL_MAX:
        lines.append(_say("dig_found_more", "...and {n} more worth a look.",
                          n=len(shown) - _ROLL_CALL_MAX))
    return "\n".join(line for line in lines if line)


def _welcome_home(state, sid, room, sexes):
    """Bring them in, and say who came: a pair, or however many were asked for."""
    added = tff_engine.seed_room_pair(state, sid, room, sexes) or []
    _save(state)
    if sorted(sexes) == ["F", "M"]:
        return _say(
            "adopt_welcomed",
            "Welcomed {names} - a pair of {word_pl} - into {room_name}. "
            "They've got a home from the moment they arrived.",
            names=" and ".join(c.get("name", "?") for c in added),
            word_pl=_species_word_plural(sid), room_name=room["name"])
    return _say(
        "adopt_welcomed_some",
        "Welcomed {names} - {what} - into {room_name}, with a home from the "
        "moment of arriving.",
        names=_cap_and_tally([c.get("name", "?") for c in added], None),
        what=_say("adopt_how_many", "{n} {sex}{kind}", n=len(sexes),
                  sex="" if len(set(sexes)) > 1 else
                  _sex_word(added[0], sid) + " ",
                  kind=_species_word(sid) if len(sexes) == 1
                  else _species_word_plural(sid)),
        room_name=room["name"])


def adopt(save_path, species, who=""):
    """Welcome a pair of a species into a room you've prepared for them.
    `species` is a loaded species name like 'cat' or 'rabbit', optionally with a
    room: 'adopt mossling to Glade 4' / 'adopt fish into the pond' drops the pair
    into THAT room. Adoption is space-first: you make a home ready, THEN welcome
    them in. If no room that suits them has two free slots, this politely refuses
    and points you to the park — dig for materials, build a room, then adopt."""
    state = _load(save_path)
    # ------------------------------------------------------------------
    # ADOPT IS DECLARED, NOT HAND-READ.  (The first verb converted, 2026-08-18.)
    #
    # It used to do all of this for itself: a regex for 'to|into', a peel for
    # sex words, a peel for the "someone new" placeholder, then its own two
    # lookups in its own order. Every other verb did the same job differently,
    # which is the measured disease (dev/raw_phrase_smoke.py).
    #
    # Now the shape is declared once, in tff_grammar.VERBS -- `adopt` takes an
    # <animal> and, after 'into', a <room> -- and tff_slots fills the blanks in
    # using the game's one lookup. This function never sees the raw words, so
    # it cannot invent an order.
    #
    # What stayed: every sentence below. The messages are the good part.
    # ------------------------------------------------------------------
    # HOW MANY, and which, before the kind of animal. 'adopt 4 fish' offered to
    # learn "4 fish" as a name for fish and then brought two; 'adopt male cat'
    # brought a pair (26 and 27 Dec 2026). No number and no sex is still a pair.
    asked, words = species, (species or "").split()
    count, words = _peel_count(words)
    sex = _sexw().get(words[0].lower()) if len(words) > 1 else None
    species = " ".join(words)
    sexes = ([sex] * (count or 1) if sex else ["F", "M"] if count is None else
             [random.choice("FM")] if count == 1 else
             ["FM"[i % 2] for i in range(count)])
    n = len(sexes)
    slots = _read_slots("adopt", species, state, who)
    sid = slots.value("animal")
    typed = slots.text("animal")

    if slots.empty("animal"):
        return _say("adopt_what",
                    "Adopt which animal? There are {n} kinds — name one like "
                    "'adopt cat', or say 'animals' to hear them all (or "
                    "'animals c' for just the ones starting with C).",
                    n=len(SPECIES_DATA))
    if sid is None:
        return _ask_learn_species(save_path, typed, f"adopt {asked}", who)

    species = typed
    word = _species_word(sid)
    word_pl = _species_word_plural(sid)   # 'fish' not 'fishs'
    target = slots.value("room")
    into = slots.text("room")

    # No room named, but you're STANDING in one that would have them: that's
    # the room you mean. The keeper, on fighting to get their mice housed: "even when
    # I was right there". Adoption otherwise takes the first suitable room in
    # the save, so standing in the mouse house they had just built and named,
    # `adopt mice` welcomed them into Indoor 2 across the park.
    #
    # Only when the room genuinely qualifies -- allows them AND has two free
    # slots for the pair. If it doesn't, say nothing and let the ordinary search
    # run: standing in an aviary and saying `adopt mice` should still find them
    # an indoor room, not refuse because the perch you happen to be on is wrong.
    if not into:
        _here = _here_room(state, who)
        if _here is not None and tff_engine.room_allows_species(_here, sid):
            if _here.get("slot_count", 0) - len(_here.get("creatures", [])) >= n:
                target, into = _here, _here.get("name")

    # A specific room was named -- honour it (validate species + two free
    # slots), rather than picking any suitable room.
    if into:
        if target is None:
            if _near_rooms(state, into):
                return _did_you_mean_room(state, into)
            return _say(
                "adopt_no_room_called",
                "There's no room called '{into}'. Build one first (try "
                "'make a new room'), then adopt {word_pl} into it.",
                into=into, word_pl=word_pl)
        if not tff_engine.room_allows_species(target, sid):
            # Two very different "no": the room's TYPE could host them (it's just
            # not on the guest list yet) -> teach the new 'let ... live' verb.
            # Or the type genuinely can't (fish in an aviary) -> make a room.
            if sid in tff_engine.room_type_compatible_species(target.get("type")):
                return _say(
                    "adopt_room_species_letlive",
                    "{room_name} isn't set up for {word_pl} yet -- but it could "
                    "be. Say 'let {word_pl} live in {room_name}', then adopt "
                    "them.",
                    room_name=target["name"], word=word, word_pl=word_pl)
            return _say(
                "adopt_room_species_wrong",
                "{room_name} doesn't accept {word_pl}. Adopt them into a "
                "{word}-friendly room, or make one just for them.",
                room_name=target["name"], word=word, word_pl=word_pl)
        free = target.get("slot_count", 0) - len(target.get("creatures", []))
        if free < n != 2:
            return _say("adopt_room_too_small",
                        "{room_name} has {free} free, and that's {n} {word_pl}. "
                        "Expand it ('expand {room_name} by {more}'), or adopt "
                        "fewer.", room_name=target["name"], free=max(0, free),
                        n=n, word_pl=word if n == 1 else word_pl,
                        more=n - max(0, free))
        if free < n:
            _key = "adopt_room_full_one" if free == 1 else "adopt_room_full_none"
            _default = ("{room_name} only has 1 free slot -- a pair needs two. "
                        "Expand it ('expand {room_name} by 2') or free a slot."
                        if free == 1 else
                        "{room_name} is full -- a pair needs two free slots. "
                        "Expand it ('expand {room_name} by 2') or free two "
                        "slots.")
            return _say(_key, _default, room_name=target["name"])
        return _welcome_home(state, sid, target, sexes)
    # A pair needs a single suitable room with two free slots — they come
    # home together. Shared engine helper keeps this identical to the
    # desktop Species dialog.
    room = tff_engine.find_room_for_pair(state, sid, n)
    if room is None:
        # Distinguish "you have a suitable room but it's nearly full" from
        # "you have nowhere for them at all" so the nudge fits.
        if tff_engine.has_compatible_room(state, sid):
            return _say(
                "adopt_no_space_here",
                "There's no room with space for {n} {word_pl} yet. "
                "Make room -- expand a {word}-friendly room, free up a "
                "couple of slots, or dig in the park and build another -- "
                "then adopt them into the space you've readied.",
                n=n, word=word, word_pl=word if n == 1 else word_pl)
        return _say(
            "adopt_no_home_ready",
            "You don't have a home ready for {word_pl} yet. Adopting is "
            "about preparing a space and then welcoming someone into it: "
            "dig in the park for materials (try 'dig 50'), build a "
            "{word}-friendly room, then 'adopt {species}' to welcome a "
            "pair into it.",
            word=word, word_pl=word_pl, species=species)
    return _welcome_home(state, sid, room, sexes)


NEWLINE = chr(10)
_BACKUP_LIST_CAP = 20


def _backup_summary(path):
    """(when, kind, numbers) for one file beside the park, or None if it is
    not a park at all.

    Three answers, not two. A file that PARSES but has no rooms key is
    somebody else's backup living in the same folder (the aliases store keeps
    one), and listing it as a park would be a lie. A file that does not parse
    is a park-shaped thing we cannot read, and saying so is the whole point of
    this list -- staying silent about it is what cost a park in the first
    place.
    """
    when = time.strftime("%d %B, %H:%M", time.localtime(path.stat().st_mtime))
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return (when, "unreadable", None)
    if not isinstance(data, dict) or "rooms" not in data:
        return None
    rooms = data.get("rooms") or []
    return (when, "park", {
        "rooms": len(rooms),
        "animals": sum(len(r.get("creatures") or []) for r in rooms),
        "village": len(data.get("village") or []),
        "village_name": data.get("village_name") or "the village",
    })




_AUTO_MARK = ".auto-"


def _backup_places(save_path):
    """Every folder a copy of this park might be in, park's own folder first.

    Two, because a keeper who points the copies at another drive must not
    then find that `backups` has stopped seeing the older ones sitting beside
    the park -- a list that quietly drops half of what exists is worse than
    no list, and this whole feature was written because somebody could not
    tell what they had.
    """
    src = pathlib.Path(save_path)
    places = [src.parent]
    chosen = str(SETTINGS.get("backup_folder", "") or "").strip()
    if chosen:
        try:
            other = pathlib.Path(chosen).expanduser()
            if other.resolve() != src.parent.resolve():
                places.append(other)
        except (OSError, ValueError):
            pass
    return places


def _auto_backups(save_path):
    """Just the copies this park made on a schedule, oldest last.

    Kept separate from every other copy on purpose. `reset`, `restore` and an
    unreadable save each leave a copy behind because something happened; those
    are evidence and are never pruned. Only the ones the clock made are the
    clock's to tidy away.
    """
    src = pathlib.Path(save_path)
    found = []
    for place in _backup_places(save_path):
        try:
            found += [p for p in place.iterdir()
                      if p.name.startswith(src.name + _AUTO_MARK)
                      and p.suffix == ".bak"]
        except OSError:
            continue
    found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return found


def maybe_auto_backup(save_path):
    """Keep a copy of the park if one is due. Returns its name, or "".

    No bookkeeping anywhere: whether one is due is read off the newest
    automatic copy's own date. A stamp kept in the save would be one more
    thing to migrate, to get out of step, and to lose along with the park it
    was meant to protect -- and this runs on both clocks (a solo turn and the
    hosted heartbeat), which is exactly where two copies of a counter drift.

    Best-effort throughout. A backup that fails must never cost a turn; the
    worst case is the same as yesterday, when there were no automatic copies
    at all.
    """
    try:
        every = int(SETTINGS.get("backup_every_seconds", 0) or 0)
    except (TypeError, ValueError):
        return ""
    if every <= 0:
        return ""                          # switched off, and that is allowed
    src = pathlib.Path(save_path)
    try:
        if not src.exists():
            return ""
        existing = _auto_backups(save_path)
        if existing and (time.time() - existing[0].stat().st_mtime) < every:
            return ""
        # Stamped to the second, and then made unique anyway. Two copies in
        # the same second would otherwise be the same filename, and the
        # second would silently overwrite the first -- a backup feature
        # quietly destroying a backup, which is the joke this whole day has
        # been about. (`_backup_before_reset` has the same shape and the same
        # hole; it is rarer there because a person has to type twice.)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        # Last place first: the folder the keeper chose, if they chose one.
        # Falls back to beside the park rather than refusing -- a backup that
        # declines to happen because a drive is unplugged is the worst of
        # both worlds.
        where = _backup_places(save_path)[-1]
        try:
            where.mkdir(parents=True, exist_ok=True)
        except OSError:
            where = src.parent
        dst = where / ("%s%s%s.bak" % (src.name, _AUTO_MARK, stamp))
        bump = 1
        while dst.exists():
            bump += 1
            dst = where / ("%s%s%s-%d.bak"
                           % (src.name, _AUTO_MARK, stamp, bump))
        shutil.copy2(str(src), str(dst))
    except OSError:
        return ""
    try:
        keep = max(1, int(SETTINGS.get("backup_keep", 8) or 8))
    except (TypeError, ValueError):
        keep = 8
    try:
        for old in _auto_backups(save_path)[keep:]:
            old.unlink()
    except OSError:
        pass                               # a copy we cannot tidy is not a bug
    return dst.name

def _backup_files(save_path):
    """Every copy of this park beside it, newest first. Shared by `backups`
    and `restore` so the two can never disagree about what exists."""
    src = pathlib.Path(save_path)
    found = []
    for place in _backup_places(save_path):
        try:
            found += [p for p in place.iterdir()
                      if p.name.startswith(src.name + ".")
                      and p.suffix == ".bak"]
        except OSError:
            continue
    found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for path in found:
        try:
            got = _backup_summary(path)
        except OSError:
            continue
        if got is not None:
            out.append((path,) + got)
    return out


def _backup_row(when, kind, n):
    """One line of the copies list, in the keeper's words."""
    if kind == "unreadable":
        return _say("backups_unreadable_row",
                    "  - {when} - this one can't be read either", when=when)
    village = ""
    if n["village"]:
        village = _say("backups_village", ", {n} in {village_name}",
                       n=n["village"], village_name=n["village_name"])
    return _say(
        "backups_row",
        "  - {when} - {rooms} {roomword}, {animals} {animalword}{village}",
        when=when, rooms=n["rooms"], animals=n["animals"], village=village,
        roomword=("room" if n["rooms"] == 1 else "rooms"),
        animalword=("animal" if n["animals"] == 1 else "animals"))


def restore(save_path, phrase):
    """Put one of those copies back, keeping what was there first.

    The order matters more than anything else in this function, and it is the
    reason it exists: a park was lost on 2026-09-02 because something replaced
    a save without keeping the old one. A rescue that can itself lose a park
    is not a rescue. So the current park is copied aside BEFORE the chosen
    copy is written, and if that copy fails nothing is touched at all.

    Matched on the date the list shows, not on a file name -- 'restore 19
    August' is what somebody who just read the list would type. A phrase that
    matches more than one copy asks rather than guessing, because guessing
    wrong here overwrites a park.
    """
    rows = _backup_files(save_path)
    if not rows:
        return _say("backups_none",
                    "No copies of this park yet. One is kept whenever you say "
                    "'reset', and whenever the park finds a save it can't "
                    "read.")
    listing = NEWLINE.join(_backup_row(w, k, n) for _p, w, k, n in rows)
    typed = (phrase or "").strip()
    if not typed:
        return _say("restore_which",
                    "Bring back which copy? Say the date, like 'bring "
                    "back 19 August'. What you have:") + NEWLINE + listing

    want = typed.lower()
    hits = [r for r in rows
            if want in r[1].lower() or want in r[0].name.lower()]
    if not hits:
        return _say("restore_no_match",
                    "I couldn't find a copy from '{typed}'. What you have:",
                    typed=typed) + NEWLINE + listing
    if len(hits) > 1:
        more = NEWLINE.join(_backup_row(w, k, n) for _p, w, k, n in hits)
        return _say("restore_several",
                    "More than one copy matches '{typed}'. Say a bit more:",
                    typed=typed) + NEWLINE + more

    path, when, kind, n = hits[0]
    if kind == "unreadable":
        # Refused, not attempted. Writing an unreadable file over a park is
        # the exact accident this whole feature was written after.
        return _say("restore_unreadable",
                    "The copy from {when} can't be read, so I haven't touched "
                    "your park.", when=when)

    src = pathlib.Path(save_path)
    kept = ""
    try:
        if src.exists():
            stamp = time.strftime("%Y%m%d-%H%M%S")
            dst = src.with_name("%s.before-restore-%s.bak" % (src.name, stamp))
            shutil.copy2(str(src), str(dst))
            kept = dst.name
        shutil.copy2(str(path), str(src))
    except OSError as exc:
        return _say("restore_failed",
                    "I couldn't put that copy back, so nothing has changed. "
                    "({reason})", reason=exc)

    # The park on disk is a different park now, so anything held from before
    # is a world that no longer exists -- same reason `reset` does this.
    tff_play_turn.forget_parks()
    village = ""
    if n["village"]:
        village = _say("backups_village", ", {n} in {village_name}",
                       n=n["village"], village_name=n["village_name"])
    return _say(
        "restore_done",
        "Put back the copy from {when} - {rooms} {roomword}, {animals} "
        "{animalword}{village}. I kept what was here first, as {kept}.",
        when=when, rooms=n["rooms"], animals=n["animals"], village=village,
        kept=kept, roomword=("room" if n["rooms"] == 1 else "rooms"),
        animalword=("animal" if n["animals"] == 1 else "animals"))

def backups(save_path):
    """Every copy of this park that exists, newest first, in plain words.

    Written 2026-09-02, the day a park was lost. The copies were all sitting
    in the folder the whole time under names like
    `server_park.json.before-reset-20260819-125207.bak`, and the only person
    who needed to read them could not: "it's a fucking mess in there. I can't
    even figure out what's what."

    So the answer is not a tidier naming scheme -- it is the park saying what
    is in each one. A date and a count of rooms and animals is what tells you
    which copy is the one you want back.
    """
    rows = _backup_files(save_path)
    if not rows:
        return _say("backups_none",
                    "No copies of this park yet. One is kept whenever you say "
                    "'reset', and whenever the park finds a save it can't "
                    "read.")
    lines = [_backup_row(w, k, n) for _p, w, k, n in rows]
    head = _say("backups_header",
                "Copies of your park, newest first ({count}):",
                count=len(lines))
    extra = lines[_BACKUP_LIST_CAP:]
    lines = lines[:_BACKUP_LIST_CAP]
    if extra:
        lines.append(_say("backups_and_more", "  ...and {n} more.",
                          n=len(extra)))
    return NEWLINE.join([head] + lines)