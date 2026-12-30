"""Looking -- what the park shows you when you ask what is there.

WHAT KIND OF MARBLE THIS IS
---------------------------
Every view of YOUR park: a room, the whole park, a group, the meters, the
bonds, the memorial, who is expecting, and the small ambient line that says
somebody just leaned on somebody else. If it answers "what is here", it is in
here.

The line that separates it from `tff_play_catalogs`: `list cats` rounds up YOUR
cats and lives here; `list species` says what a cat IS, beside gryphons you
have never adopted, and lives there. Yours versus possible.

THE BIGGEST BUCKET, AND IT WENT LAST FOR A REASON
--------------------------------------------------
Measured 2026-08-31 it reached up into `tff_play` **nineteen** times -- by far
the worst of the remaining three, and it is also the largest. Every instinct
says do the big one first. **Doing it first would have been the worst possible
order.** Three things came out from underneath it instead:

    catalogs out         looking's reaches: 19 -> 14
    paging + shared helpers down to core/where     -> 7
    settings out                                    -> 0

**Zero, without one line of looking itself being touched.** The tangle was
never in this module; it was in what it was standing on. That is the single
most useful thing this session learned, and it learned it three times.

WHAT STAYED BEHIND, AND WHY
---------------------------
`is_look` did not come. It is the only thing here that wanted `_LOOK_VERBS`,
and that constant lives in a block whose own comment says the dispatcher, the
known-word validator and `known_verbs()` must never drift apart on it. Taking
one member of that group out to satisfy one 16-line function -- which nothing
inside the module even calls -- would have traded a real guarantee for a
tidier import list.

`_AMBIENT_LAST_WINDOW` did come, and it is safe to star-import because it is
only ever MUTATED (`[path] =`, `.clear()`), never rebound. `dev/play_smoke.py`
and `dev/world_voice_smoke.py` both reach for `tff_play._AMBIENT_LAST_WINDOW`
and clear it; they still hold the same dict this module does. Rebinding it
anywhere would fork those two apart in silence.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import os
import random
import re
import time
from pathlib import Path

import tff_engine
# The content shelves, bound by NAME -- the SAME dicts every module holds, so a
# `reload` that refills them in place is visible here too. Binding a shelf is
# safe; REBINDING one with `=` is what this codebase forbids.
from tff_engine import ROOM_TYPES, SETTINGS, SPECIES_DATA
import tff_vocab
from tff_play_core import *          # noqa: F401,F403
from tff_play_turn import _load, _save, _save_later, _save_time_later
from tff_play_where import *         # noqa: F401,F403
from tff_play_who import *           # noqa: F401,F403
from tff_play_describe import *      # noqa: F401,F403
from tff_play_catalogs import *      # noqa: F401,F403
from tff_play_settings import _settings_overview

# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import load_state`. A bound import takes a private copy at
# import time, so anything that later swaps the engine's function is invisible
# here and this module quietly calls the old one.

__all__ = [
    "look", "_look", "list_group", "_rooms_overview", "_room_at_a_glance",
    "_describe_room", "_meters_overview", "_single_meter_overview",
    "_memorial_view", "_memorial_note", "_expecting_view", "_ambient_moment",
    "_bonds_park", "_bonds_here", "_bonds_view", "_bonds_pairs_in",
    "_bonds_places", "_company_summary", "_gifts_summary", "_room_with_count",
    "_closeness_line", "_room_closeness_line", "_closeness_pool_for",
    "_nearby_line", "_looking_words", "_no_room_nudge", "_actions_hint",
    "_den_countdown", "_den_room_nudge", "_personality",
    "_ROOM_CREATURE_CAP", "ATTENTION_BELOW", "_AMBIENT_LAST_WINDOW",
]


# How many residents a room view will name one by one. Up to here, being told
# who's actually in the room is the warm part and it reads as a sentence. Past
# it, the room is summarised instead (see _room_at_a_glance) and `list <room>`
# is the roll call -- twelve dense lines handed to a screen reader in one breath
# is a wall of noise, and looking at a room is the thing you do most.
_ROOM_CREATURE_CAP = 5


# Care below this reads as "could use some attention". One rule, one place --
# the park overview and the at-a-glance room view must not drift apart on what
# counts as needing you.
ATTENTION_BELOW = 0.3


# Which ambient window each park last spoke in, {save path: window index}.
# Deliberately in memory rather than on the save: a `look` writes nothing but
# the clock, and that write is allowed to be dropped (see _save_time_later), so
# a bookmark stored there would be unreliable exactly when it mattered. Making
# the turn write the whole park instead would cost more than the feature is
# worth on a park of a few thousand. Losing it on restart means one extra
# observation after a restart, which is nothing.
_AMBIENT_LAST_WINDOW = {}


def _looking_words(target):
    """The live set of looking words meaning `target` ('park' / 'here' /
    'whereami'), built-ins merged with the editable park_words/looking.txt.
    Read fresh each call so a hand-edit lands on the next line typed."""
    merged = tff_vocab.looking_words(_vocab_dir())
    return {w for w, t in merged.items() if t == target}


def _personality(cat):
    """A creature's stored personality line (its `description`), or ''.
    Surfaced only when the focus is a SINGLE creature (look-at / petting);
    room and bulk-care views stay concise so a full room reads cleanly."""
    return (cat.get("description") or "").strip()


def _closeness_pool_for(cat, other):
    """The closeness lines to draw on for these two.

    A species' own closeness.txt wins, but only when BOTH creatures are that
    species -- the park-wide pool is deliberately written to be true of any two
    animals, and it's the only honest thing to say about a pair that don't
    share a body plan. A species with an empty file (the normal case) uses the
    park's lines exactly as it always did.

    The keeper: "We need per-species bonding indicaters; AIs can't shuffle, fish
    certainly can't."
    """
    park = list(getattr(tff_engine, "CLOSENESS_LINES", []) or [])
    sid = cat.get("species", "")
    if not sid or other.get("species", "") != sid:
        return park
    own = (SPECIES_DATA.get(sid) or {}).get("closeness") or []
    return list(own) if own else park


def _closeness_line(cat, other):
    """One line noticing that two creatures belong together, from the editable
    closeness pools. Returns '' if there's nothing to draw on."""
    pool = _closeness_pool_for(cat, other)
    if not pool:
        return ""
    line = random.choice(pool)
    try:
        return normalize_placeholders(line).format(
            name=cat.get("name", "?"), other=other.get("name", "?"))
    except (KeyError, IndexError, ValueError):
        return line


def _room_closeness_line(room):
    """Pick one pair of close creatures in `room` and say something true about
    them. Samples a few creatures rather than scanning every one, so a
    thousand-creature room costs the same as a small one. '' when nobody in
    here has anyone."""
    creatures = room.get("creatures", []) if room else []
    if len(creatures) < 2:
        return ""
    for _ in range(6):                     # a few tries, then give up quietly
        cat = random.choice(creatures)
        companions = tff_engine.companions_present(cat, room)
        if companions:
            return _closeness_line(cat, random.choice(companions))
    return ""


def _room_with_count(room):
    """'the bird house — 12 owls, 4 finches', for a room worth naming as a row.

    It used to say '28 creatures'. A bare number tells you a room is worth
    visiting and not what is in it, and this was the ONE place in the game
    that did that -- `rooms` has always named the species. Changed 2026-08-22
    on the keeper's correction; see docs/design/areas-and-neighbours.md.
    """
    who = _species_roll_call(room.get("creatures"))
    if not who:
        n = len(room.get("creatures") or [])
        who = "%s %s" % (n, tff_engine.pluralize("creature", n))
    return "%s — %s" % (room.get("name", "a room"), who)


def _nearby_line(rooms):
    """The 'Nearby:' half of an area reply: occupied rooms named with their
    counts, then the empty ones collapsed onto the end of the same line.

    Same rule as the room survey (see rooms_overview_empty): an empty room is
    still named and still reachable, it just doesn't get to bury the rooms with
    animals in them. Here it shares one line rather than getting a footer,
    because 'nearby' is a sentence, not a table."""
    occupied = [r for r in rooms if r.get("creatures")]
    empty = [r for r in rooms if not r.get("creatures")]
    parts = []
    if occupied:
        parts.append(_cap_and_tally(
            [_room_with_count(r) for r in occupied], "room"))
    if empty:
        names = _cap_and_tally(
            [r.get("name", "a room") for r in empty], "room")
        word = tff_engine.pluralize("room", len(empty))
        if occupied:
            parts.append("%s empty %s here too: %s"
                         % (len(empty), word, names))
        else:
            parts.append("%s empty %s: %s" % (len(empty), word, names))
    return ". ".join(parts)


def _no_room_nudge(state):
    """Nudge to build a first room when creatures live offstage but there's
    nowhere to bring them home to."""
    if state.get("rooms"):
        return ""
    if state.get("village") or state.get("den"):
        return ("You haven't built any rooms yet. Dig in the park ('dig 50') "
                "and 'build indoor' to make a home you can welcome creatures "
                "into.")
    return ""


def _actions_hint():
    # Short, and pointing somewhere. This used to list seven verbs of
    # twenty-eight and stop -- the keeper: "Surely it should point you to help, the
    # commands list is huge, with a section on, like, you can teach that x means
    # y". A handful of examples is enough to unstick someone; the full list is
    # one word away, and so is adding a word of your own.
    return _say(
        "miss_actions_hint",
        "You can: look, adopt <animal>, care for <room>, move <creature> to "
        "<room>. Say 'help' for everything I do, 'help <word>' for one of "
        "them, or teach me your own: teach <your word> = <a word I know>.")


def _den_countdown(cat):
    """A '— you've got X to make them a room' suffix for a den row, so the den
    view shows how long each little one has before they grow up and head to the
    wild. Ready/overdue ones say so, so you know which to house FIRST."""
    remaining = tff_engine.time_until_mature(cat)
    if remaining <= 0:
        return _say("den_countdown_ready",
                    " — ready to head out; make them a room to keep them")
    return _say("den_countdown",
                " — about {remaining} to give them a room",
                remaining=tff_engine.format_age_for_list(
                    remaining, under_minute_label="under a minute"))


def _den_room_nudge(state):
    """A gentle 'build a room' nudge when there are healthy young growing up
    at the den — build a home and welcome one before they head to the wild.
    Returns a string, or '' when there's nothing to nudge about."""
    den = state.get("den", [])
    healthy_young = [
        c for c in den
        if c.get("den_role") == "young" and not c.get("disability")
    ]
    if not healthy_young:
        return ""
    return _say(
        "den_room_nudge",
        "Little ones are waiting at {place} for a room of their own. To keep "
        "one, build or expand a room and welcome them in before they grow up "
        "and head off into the wild — dig in the park, then build (or 'expand "
        "<room>' if you've got space to widen).", place=_den_name(state))


def _memorial_note(entry):
    """What this creature was to anyone, for their memorial line -- the gift
    they were given and who gave it, and who they were close to at the end.

    This is where loss belongs in a cozy game: earned by having loved them,
    not inflicted for being away. Entries written before the memorial carried
    any of this simply have nothing to add, and get their plain line.

    One short clause, never a paragraph: the memorial can run to thousands of
    names, and a screen reader has to get through it."""
    bits = []
    gifts = entry.get("gifts") or []
    if gifts:
        g = gifts[-1]
        item, giver = g.get("item", ""), (g.get("from") or "").strip()
        if item and giver:
            bits.append(_say("memorial_gift",
                             "who you gave the {thing} to", thing=item)
                        if giver.lower() in ("", "_you")
                        else _say("memorial_gift_from",
                                  "who {giver} gave the {thing} to",
                                  giver=giver, thing=item))
        elif item:
            bits.append(_say("memorial_gift_given",
                             "who was given the {thing}", thing=item))
    close = entry.get("close_to") or []
    if close:
        bits.append(_say("memorial_close",
                         "who was never far from {who}",
                         who=_join_readable(close[:2])))
    if not bits:
        return ""
    return _say("memorial_note", " — {note}", note=_join_readable(bits))


def _company_summary(cat, room):
    """Who this creature has here, as one plain sentence -- 'Her partner Winsty,
    her friends Pip and Bramble, and two of her family are here.' Empty string
    when nobody they know is present. Aggregated into ONE line on purpose: a
    line per companion would flood a screen reader in a big room."""
    companions = tff_engine.companions_present(cat, room)
    if not companions:
        return ""
    by_rel = {}
    for other in companions:
        by_rel.setdefault(_relation_tier(cat, other), []).append(
            other.get("name", "?"))
    # Grouped by TIER and worded from describing.txt -- one word for one and
    # one for more than one, both yours. The six pairs used to sit right here
    # in code, a second copy of words the file already held.
    labels = describing_labels()
    parts = []
    for rel in ("partner", "friend", "parent", "child", "sibling",
                "close to"):
        names = by_rel.get(rel)
        if not names:
            continue
        label_one = labels[("kin", rel)]
        label_many = labels[("kin_many", rel)]
        if len(names) > _ROLL_CALL_MAX:
            parts.append(_say("company_just_a_count", "{n} {who}",
                              n=len(names), who=label_many))
        else:
            parts.append(_say(
                "company_group", "{who} {names}",
                who=label_one if len(names) == 1 else label_many,
                names=_join_readable(names)))
    if not parts:
        return ""
    return _say("company_here", "Here with them: {who}.",
                who=_join_readable(parts))


def _gifts_summary(cat):
    """This creature's gifts, as one line, naming who each came from where we
    know. Aggregated (never a line each) and capped, so a much-loved creature
    doesn't bury the view or flood a screen reader."""
    gifts = tff_engine.gifts_of(cat)
    if not gifts:
        return ""
    parts = []
    for g in gifts[-_ROLL_CALL_MAX:]:
        item = g.get("item", "something")
        giver = (g.get("from") or "").strip()
        parts.append(_say("gift_from", "{thing} from {giver}", thing=item,
                          giver=giver) if giver else item)
    extra = len(gifts) - len(parts)
    if extra > 0:
        parts.append(_say("gifts_and_more", "and {n} more", n=extra))
    return _say("gifts_held", "Gifts: {gifts}.", gifts=_join_readable(parts))


def _bonds_pairs_in(creatures):
    """The partnerships standing in one place, each with any of their little
    ones who are here too. A pair only counts as a pair HERE when both halves
    are in the room -- half a couple is one of the ways to be alone, not a
    partnership, and saying otherwise would hide exactly what we're looking for."""
    by_pair = {}
    for cat in creatures:
        pid = cat.get("pair_id")
        if pid:
            by_pair.setdefault(pid, []).append(cat)
    bits = []
    for pid, members in by_pair.items():
        if len(members) < 2:
            continue
        bit = _join_readable([m.get("name", "?") for m in members[:2]])
        kids = [c.get("name", "?") for c in creatures
                if c.get("parent_pair_id") == pid]
        if kids:
            shown = kids[:_ROLL_CALL_MAX]
            bit += ", with their %s %s" % (
                "little one" if len(shown) == 1 else "little ones",
                _join_readable(shown))
            if len(kids) > len(shown):
                bit += " and %d more" % (len(kids) - len(shown))
        bits.append(bit)
    return bits


def _bonds_places(state):
    """Every place a creature can be standing, as (name, creatures) -- the same
    three tff_engine.all_creatures walks: rooms, the village, the den."""
    for room in state.get("rooms", []) or []:
        yield (room.get("name") or "a room", room.get("creatures") or [])
    village = state.get("village") or []
    if village:
        yield (_village_name(state), village)
    den = state.get("den") or []
    if den:
        yield (_den_name(state), den)


def _bonds_here(state, place_name, creatures):
    """The social shape of ONE place, aggregated. Never a line per creature --
    this park holds thousands in the village and a line each is the wall of text
    the roll-call cap exists to prevent."""
    if not creatures:
        return _say("bonds_empty", "There's nobody in {place} yet.",
                    place=place_name)
    container = {"creatures": creatures}
    index = tff_engine.room_company_index(container)
    alone = [c.get("name", "?") for c in creatures
             if not tff_engine.has_company(c, container, index)]
    lines = [_say("bonds_title", "{place} -- who's with whom.",
                  place=place_name)]
    pairs = _bonds_pairs_in(creatures)
    if pairs:
        shown = pairs[:_ROLL_CALL_MAX]
        # Semicolons between couples, NOT _join_readable. Each bit already ends
        # in a list of its own ('Three and Arift, with their little one Scree'),
        # so joining them with 'and' ran two families together into one:
        # "...their little one Scree and Hammonkin and Thistrell" reads as three
        # babies belonging to the first couple. A separator has to outrank the
        # punctuation already inside the things it separates.
        line = _say("bonds_pairs", "Together here: {pairs}.",
                    pairs="; ".join(shown))
        if len(pairs) > len(shown):
            line += " " + _say("bonds_pairs_more",
                               "...and {n} more pairs.", n=len(pairs) - len(shown))
        lines.append(line)
    together = len(creatures) - len(alone)
    # Only worth a count when it's a PROPORTION. With nobody alone, "5 of the 5
    # here have someone nearby" is the next line said twice, in worse words.
    if together and alone:
        lines.append(_say(
            "bonds_company",
            "{n} of the {total} here have someone they know nearby.",
            n=together, total=len(creatures)))
    if alone:
        shown = alone[:_ROLL_CALL_MAX]
        line = _say("bonds_alone_here", "On their own here: {names}.",
                    names=_join_readable(shown))
        if len(alone) > len(shown):
            line += " " + _say("bonds_alone_more", "...and {n} more.",
                               n=len(alone) - len(shown))
        lines.append(line)
    else:
        lines.append(_say("bonds_nobody_alone", "Nobody here is on their own."))
    return "\n".join(l for l in lines if l)


def _bonds_park(state):
    """The whole park's exception report: who is on their own, and who would be
    company for them. Out here you don't want the roster read at you -- you want
    the ones that need you, and something you can DO about it."""
    everyone = list(tff_engine.all_creatures(state))
    if not everyone:
        return _say("bonds_park_empty", "There's nobody in the park yet.")
    where, lonely = {}, []
    for place_name, creatures in _bonds_places(state):
        if not creatures:
            continue
        container = {"creatures": creatures}
        # One index per place, asked once per creature standing in it -- the
        # walk-per-creature version is every-creature-times-every-creature, and
        # this park's village alone would make that thousands squared.
        index = tff_engine.room_company_index(container)
        for cat in creatures:
            if cat.get("id"):
                where[cat["id"]] = place_name
            if not tff_engine.has_company(cat, container, index):
                lonely.append((cat, place_name))
    if not lonely:
        return _say("bonds_park_none",
                    "Everyone in the park has someone with them.")
    lines = [_say("bonds_park_title", "{n} on their own right now:",
                  n=len(lonely))]
    # Only the ones we're about to NAME cost a park-wide walk for their people.
    all_of_them = {"creatures": everyone}
    for cat, place_name in lonely[:_ROLL_CALL_MAX]:
        name = cat.get("name", "?")
        kin = tff_engine.companions_present(cat, all_of_them)
        if not kin:
            lines.append("  " + _say(
                "bonds_alone_no_kin",
                "{name}, in {place} -- nobody they know yet.",
                name=name, place=place_name))
            continue
        spots = {}
        for other in kin:
            spots.setdefault(where.get(other.get("id")) or "somewhere",
                             []).append(other.get("name", "?"))
        bits = []
        for spot, names in list(spots.items())[:_ROLL_CALL_MAX]:
            bits.append("%s in %s" % (
                _join_readable(names[:_ROLL_CALL_MAX]), spot))
        lines.append("  " + _say(
            "bonds_alone_remedy", "{name}, in {place} -- {who}.",
            name=name, place=place_name, who=_join_readable(bits)))
    if len(lonely) > _ROLL_CALL_MAX:
        lines.append(_say("bonds_park_more", "...and {n} more on their own.",
                          n=len(lonely) - _ROLL_CALL_MAX))
    return "\n".join(l for l in lines if l)


def _bonds_view(save_path, rest, who=""):
    """'bonds' -- the shape of where you're standing, or the park's lonely ones
    when you're out in it. 'bonds <place>' asks about somewhere by name."""
    state = _load(save_path)
    arg = _strip_lead((rest or "").strip().lower(), ("in", "the", "at", "of"))
    if arg:
        # Both sides of this come out of the player's own word files -- the
        # place words (park / grounds / outside) and the collective words
        # (everyone / everywhere / the gang). A tuple of them written here
        # would be four words nobody could translate or turn off, which is the
        # thing dev/vocab_surfacing_smoke.py exists to catch, and it did.
        if _load_place_words().get(arg) == "park" or _is_everyone_word(arg):
            return _bonds_park(state)
        for place_name, creatures in _bonds_places(state):
            if _name_key(place_name) == _name_key(arg):
                return _bonds_here(state, place_name, creatures)
        return _say("bonds_no_such_place",
                    "There's no place called '{name}'. Say 'rooms' to hear "
                    "them, or just 'bonds' for the whole park.", name=arg)
    kind, place = _here_kind(state, who)
    if kind == "room" and place is not None:
        return _bonds_here(state, place.get("name") or "here",
                           place.get("creatures") or [])
    if kind == "village":
        return _bonds_here(state, _village_name(state),
                           state.get("village") or [])
    if kind == "den":
        return _bonds_here(state, _den_name(state), state.get("den") or [])
    return _bonds_park(state)


def _describe_room(state, room, heading=True):
    rtype = room.get("type", "indoor")
    creatures = room.get("creatures", [])
    cap = room.get("slot_count", len(creatures))
    lines = []
    if heading:
        lines.append(_say(
            "room_heading",
            "{name} ({a} {kind} room) - {filled} of {slots} slots filled:",
            name=room["name"], a=_an(rtype), kind=rtype,
            filled=len(creatures), slots=cap))
    if creatures:
        if len(creatures) <= _ROOM_CREATURE_CAP:
            for c in creatures:
                lines.append(f"  - {_describe_creature(c, room=room)}")
        else:
            lines.extend("  " + ln for ln in _room_at_a_glance(room))
    else:
        lines.append("  " + _say("room_empty", "(empty)"))
    lots = [r for r in tff_engine.tucked_away(state) if r.get("room_id") == room["id"]]
    if lots:
        lines.append("  " + _say("room_tucked", "Tucked away: {what}.",
                                 what=_tucked_words(lots)))
    meters = room.get("meters", {})
    if meters:
        parts = [f"{_meter_label(rtype, k)} {_meter_word(v)}"
                 for k, v in meters.items()]
        lines.append("  " + _say("room_care", "Care: {meters}.",
                                 meters=", ".join(parts)))
    # What is being KEPT in here. ONE line however many things, for the same
    # reason the roll call caps: a line per object is a wall of text and a
    # flooded screen-reader queue. See CLAUDE.md, "Aggregated NVDA
    # announcements".
    _kept = tff_engine.things_in(room)
    if _kept:
        # A thing placed somewhere says WHERE, in the words the player used --
        # "the bell on the sun-warmed mat". A thing put down loose just says
        # its name. Still ONE line however many there are: a line per object is
        # a wall of text and a flooded screen-reader queue.
        _parts = []
        for _t in _kept:
            _name = _t.get("item", "")
            if not _name:
                continue
            _rel = _t.get("as_typed") or (
                relation_label(_t["relation"], _vocab_dir())
                if _t.get("relation") else "")
            if _rel and _t.get("holder"):
                _parts.append(_say("room_thing_placed", "{thing} {relation} the {holder}",
                                   thing=_name, relation=_rel,
                                   holder=_t["holder"]))
            else:
                _parts.append(_name)
        _shown = _parts[:_FEED_NAME_CAP]
        _line = _join_readable(_shown)
        if len(_parts) > _FEED_NAME_CAP:
            _line = _say("room_things_more", "{things} and {n} more",
                         things=_line, n=len(_parts) - _FEED_NAME_CAP)
        if _parts:
            lines.append("  " + _say("room_things", "In here: {things}.",
                                     things=_line))
    # One closeness line: something true about two creatures in here who belong
    # together. ONE, however big the room -- a line per pair would bury the room
    # and flood a screen reader. Words come from the editable closeness.txt.
    _close = _room_closeness_line(room)
    if _close:
        lines.append("  " + _close)
    # The way to the full roll call goes LAST. A screen reader reads in order,
    # so what you might act on shouldn't sit in the middle of the description.
    if len(creatures) > _ROOM_CREATURE_CAP:
        lines.append("  " + _say(
            "room_glance_more",
            "Say 'list {room}' to meet them a page at a time.",
            room=room.get("name", "the room")))
    return "\n".join(lines)


def _room_at_a_glance(room):
    """A crowded room in a couple of lines instead of a roll call.

    A room view used to read out a dozen residents in full -- name, age, care
    percentage, breeding status, each -- every time you looked. The keeper's little
    one put it plainly: "it makes NVDA read lots at once so it goes roar." A
    screen reader handed twelve dense lines in one breath is a wall of noise,
    and looking at a room is the thing you do most.

    So: a small room still names everyone (a handful of animals reads as a
    sentence, and that's the warm part). A crowded one says who lives here, how
    they're doing, and who most needs you -- and points at `list`, which was
    always the roll call and pages properly. Same idiom as bulk care: small
    groups keep their personality, big ones get a warm summary."""
    creatures = room.get("creatures", [])
    out = []
    tally = {}
    for c in creatures:
        sid = c.get("species", "cat")
        tally[sid] = tally.get(sid, 0) + 1
    bits = []
    for sid, n in sorted(tally.items(), key=lambda kv: -kv[1]):
        word = _species_word(sid) if n == 1 else _species_word_plural(sid)
        bits.append(f"{n} {word}")
    out.append(_say("room_glance_who", "{who} live here.",
                    who=_join_readable(bits)))
    # How they're doing, as a word rather than a column of percentages. Care
    # ebbing is expected and harmless, so a room that's drifted low must not be
    # read out as a tally of everyone you've failed -- "994 could use some
    # attention" is a wall of guilt for something the game promises never to
    # punish. When it's most of the room, it's one warm nudge and one name.
    low = [c for c in creatures if c.get("affection", 0.5) < ATTENTION_BELOW]
    lowest = (min(low, key=lambda c: c.get("affection", 0.5))
              if low else None)
    name = lowest.get("name", "someone") if lowest else ""
    if not low:
        out.append(_say("room_glance_all_well", "Everyone here is content."))
    elif len(low) == 1:
        out.append(_say("room_glance_needs_one",
                        "{name} could use some attention.", name=name))
    elif len(low) * 2 >= len(creatures):
        out.append(_say("room_glance_needs_many",
                        "A bit of fuss wouldn't go amiss in here — {name} "
                        "most of all.", name=name))
    else:
        out.append(_say("room_glance_needs",
                        "{n} could use some attention — {name} most of all.",
                        n=len(low), name=name))
    return out


def _single_meter_overview(state, word):
    """'look food' -> how that ONE meter stands in every room that has one by
    that name; None when the word doesn't name a meter (so the caller falls
    through to its other guesses). Resolved per room, because room types name
    their meters differently."""
    word = (word or "").strip().lower()
    if not word:
        return None
    hits = [(r, _room_meter_aliases(r).get(word)) for r in state.get("rooms", [])]
    hits = [(r, k) for r, k in hits if k]
    if not hits:
        return None
    label = _meter_label(hits[0][0].get("type", "indoor"), hits[0][1])
    lines = [_say("one_meter_title", "{meter}, room by room:", meter=label)]
    for r, k in hits:
        lines.append("  " + _say(
            "one_meter_row", "- {room}: {level}", room=r.get("name", "?"),
            level=_meter_word((r.get("meters") or {}).get(k, 0))))
    lines.append(_say("one_meter_fill_hint",
                      "Top it up everywhere with 'fill {word} everywhere'.",
                      word=word))
    return "\n".join(lines)


def _meters_overview(state):
    """A COMPACT care readout: one line per room listing its meters and how
    full each is. For 'look meters' / 'look all meters' -- the read-only
    counterpart to 'refill all'. Rooms with no meters are skipped; rooms that
    need attention are called out at the end so a low meter isn't buried."""
    rooms = [r for r in state.get("rooms", []) if r.get("meters")]
    if not rooms:
        return _say("care_meters_none_yet",
                    "No care meters to check yet — build a room and its "
                    "meters (food, water, and so on) show up here.")
    lines = [_say("meters_overview_title", "Care meters:")]
    low = []
    for r in rooms:
        rtype = r.get("type", "indoor")
        parts = []
        for k, v in r["meters"].items():
            parts.append("%s %s" % (_meter_label(rtype, k), _meter_word(v)))
            if v < 0.5:
                low.append("%s in %s" % (_meter_label(rtype, k), r.get("name")))
        lines.append("  " + _say("meters_overview_row", "- {room}: {meters}.",
                                 room=r.get("name"), meters=", ".join(parts)))
    if low:
        lines.append("")
        lines.append(_say("meters_low_note",
                          "Could use a top-up: {list}. (Say 'refill all' to "
                          "fill every meter.)", list="; ".join(low)))
    else:
        lines.append("")
        lines.append(_say("meters_all_topped_up",
                          "Everything's topped up — nobody's going hungry."))
    return "\n".join(lines)


def _memorial_view(state, save_path=None, who="", query=""):
    """The 'in memory' roster -- creatures who grew up and headed off to the
    wild. Newest first.

    PAGINATED, like every other long list: it used to cap at 30 and say "and N
    more before them", which in a park with thousands of names meant everyone
    but the most recent thirty was unreachable -- and now that an entry can say
    who someone belonged to, those were exactly the ones worth reaching.

    `query` searches by name (and by who they were close to, so 'memorial
    Bramble' finds the ones who were never far from Bramble)."""
    rem = state.get("remembered", [])
    if not rem:
        return _say("memorial_empty",
                    "No one's headed off to the wild yet -- everyone who's "
                    "ever lived here is still here.")
    q = (query or "").strip().lower()
    entries = list(reversed(rem))
    if q:
        entries = [r for r in entries
                   if q in (r.get("name", "") or "").lower()
                   or any(q in (n or "").lower()
                          for n in (r.get("close_to") or []))
                   or any(q in (g.get("item", "") or "").lower()
                          or q in (g.get("from", "") or "").lower()
                          for g in (r.get("gifts") or []))]
        if not entries:
            return _say("memorial_no_match",
                        "No one in the memorial matches '{query}'. Say "
                        "'memorial' on its own to look through everyone.",
                        query=query)
    rows = []
    for r in entries:
        name = r.get("name", "?")
        sp = _species_word(r.get("species", "cat"))
        note = _memorial_note(r)
        rows.append("  " + _say("memorial_row", "- {name} the {kind}{note}",
                                name=name, kind=sp, note=note))
    title = (_say("memorial_title_search",
                  "In memory -- matching '{query}'", query=query) if q
             else _say("memorial_title",
                       "In memory -- grown up and off to live wild, with "
                       "fondness:"))
    if save_path is None:                 # callers that can't page (GUI paths)
        return title + chr(10) + chr(10).join(rows[:30])
    return _paginate(save_path, who, title, rows)


def _expecting_view(state, where=""):
    """The pairs the game keeps saying are 'expecting' -- who and where, in one
    room if `where` names it ('expecting here')."""
    only = _resolve_room(state, where) if where else None
    exp = [r for r in tff_engine.unborn(state)
           if only is None or r.get("room_id") == only["id"]]
    if not exp:
        return _say("no_pairs_expecting",
                    "No pairs are expecting right now.")
    lines = [_say("expecting_title", "Expecting babies soon:")]
    for rec in exp:
        sp = _species_word(rec.get("species", "cat"))
        room = next((r for r in state.get("rooms", [])
                     if r.get("id") == rec.get("room_id")), None)
        where = (_say("expecting_where", " in {room}", room=room["name"])
                 if room else "")
        n = len(rec.get("babies") or [])
        count = (_say("expecting_how_many", " ({n} on the way)", n=n)
                 if n else "")
        # The same fact without the brackets, for the named row -- which
        # already spends its brackets on the kind. Two nested parentheticals
        # in one spoken line is a lot to hold.
        count_plain = (_say("expecting_how_many_plain", ", {n} on the way", n=n)
                       if n else "")
        # How long until they arrive. `due_at` has been on every record since
        # expecting existed and nothing ever printed it, so the one question
        # this list is opened to answer -- when? -- was the one it couldn't.
        # Omitted rather than guessed when the record has no due time, and
        # omitted once it's overdue: "arriving in 0 seconds" for something the
        # next tick will deliver is worse than saying nothing.
        when = ""
        try:
            due = rec.get("due_at")
            left = int(due - time.time()) if due else 0
            if left > 0:
                when = _say("expecting_when", ", arriving in {when}",
                            when=tff_engine.format_duration_human(left))
        except (TypeError, ValueError):
            when = ""
        # WHO is expecting. Every record carries the babies, and every baby
        # carries parent_ids -- so the names have been one lookup away since
        # expecting existed, and the row said "a cat pair" anyway. Exactly the
        # miss `due_at` above was, in the same function, one commit earlier.
        #
        # The named row is its OWN message rather than a {who} slot added to
        # the old one: a park that has already reworded `expecting_row` keeps
        # its wording for the unnamed case, and nobody's edited line suddenly
        # acquires a placeholder it doesn't mention. Same reason the aggregated
        # announcements ship _one / _many variants instead of one clever line.
        who = ""
        babies = rec.get("babies") or []
        if babies:
            mother, father = tff_engine.find_parents_of(state, babies[0])
            names = [c.get("name") for c in (mother, father)
                     if c and c.get("name")]
            # Both or neither. One name reads as though the other parent isn't
            # there, which is a sadder sentence than the game means.
            if len(names) == 2:
                who = _join_readable(names)
        if who:
            # Their shape, chosen over the literal one for length: NVDA reads
            # this list aloud a row at a time.
            lines.append("  " + _say(
                "expecting_row_named", "- {who} ({kind}){where}{count}{when}",
                who=who, kind=_species_word_plural(rec.get("species", "cat")),
                where=where, count=count_plain, when=when))
        else:
            lines.append("  " + _say("expecting_row", "- {a} {kind} pair{where}"
                                     "{count}{when}", a=_an(sp), kind=sp,
                                     where=where, count=count, when=when))
    return "\n".join(lines)


def _ambient_moment(save_path=None):
    """One quiet observation about the park, or '' -- at most one per
    `ambient_interval_seconds`, however often you look.

    The words come from the editable ambient.txt pool, which has been loaded
    and never spoken since the old window was retired: the pool, the setting
    and the `ambient_moment` message all survived, and the thing that fired
    them did not.

    The keeper: "there's no reason ambient events can't happen. we had that in the
    old version of the game."
    """
    try:
        interval = float(tff_engine.SETTINGS.get("ambient_interval_seconds", 1200) or 0)
    except (TypeError, ValueError):
        return ""
    if interval <= 0:                       # 0 means off, as the setting says
        return ""
    pool = list(getattr(tff_engine, "AMBIENT_MOMENTS", []) or [])
    if not pool:
        return ""
    # Normalised through Path, and case-folded: the heartbeat hands us a
    # string and the `look` path reads a Path object, and on Windows those
    # stringify differently ('/tmp/p.json' vs '\\tmp\\p.json'). Keyed on the raw
    # string the two never matched, so the marker they share to keep from
    # repeating each other did nothing at all.
    try:
        path = os.path.normcase(str(Path(save_path or tff_engine.STATE_FILE)))
    except (TypeError, ValueError):
        path = str(save_path or tff_engine.STATE_FILE)
    window = int(time.time() // interval)
    # First caller in a window wins, and there are two: a `look`, and (on a
    # served park) the heartbeat pushing one into the shared feed without being
    # asked. They share this marker deliberately -- both run in the server
    # process, and the same observation arriving twice is worse than either way
    # of delivering it. The heartbeat gets there first in practice, which is
    # the one that reads like the park speaking rather than answering.
    if _AMBIENT_LAST_WINDOW.get(path) == window:
        return ""
    _AMBIENT_LAST_WINDOW[path] = window
    # [time] is the one substitution an ambient line gets, added 2026-09-07
    # with time of day itself. The shipped pool used to contain "A quiet
    # afternoon." flat, and the park said it at three in the morning -- a
    # string in a pool with nothing to check it against, because until now
    # there was nothing to check. The header still says creature and room
    # names are NOT substituted, and that stays true: an ambient line is meant
    # to be true of the world rather than tied to anyone, and the time of day
    # is exactly that.
    line = random.choice(pool)
    if "[time]" in line:
        line = line.replace("[time]", tff_engine.time_of_day_word())
    return _say("ambient_moment", "{moment}", moment=line)


def _rooms_overview(save_path, state, who=""):
    """The compact, PAGINATED park survey: one line per room -- name, type, how
    full, and who lives there BY COUNT -- with the village, the den, who needs
    love, and a gentle nudge folded into a footer shown once. Both 'look park'
    and 'list rooms' land here, so the survey is ONE thing, handed over a
    screenful at a time instead of a wall. 'look at <room>' zooms into one."""
    rooms = state.get("rooms", [])
    if not rooms:
        return _say("rooms_overview_none",
                    "No rooms yet. Dig for materials, then 'build indoor'.")
    # Two DIFFERENT questions, deliberately kept apart -- they were one number
    # once, and conflating them is what made a roomful of family read as
    # "6 feeling lonely" in the survey while 'look at' the same room called
    # five of the six content.
    #
    #   "feeling lonely" asks what the mood word asks -- is anyone they KNOW
    #   here with them -- so the survey and 'look at <room>' can never disagree
    #   about who is lonely. It goes through _mood_word for exactly that reason:
    #   one rule, one place, no second threshold to drift.
    #
    #   "could use some attention" (the footer) is about the care meters, and
    #   that's all it's ever been -- it's what stops a quick scan hiding a room
    #   nobody has topped up. Care ebbing is harmless and expected, so it is NOT
    #   loneliness and must not be worded as it.
    # Which ROOMS need a hand, not one park-wide number. A count you can't act
    # on is a count that only makes you feel behind: "27 across the park could
    # use some attention" named 27 animals in no particular place, and pointed
    # at the lowest one by PERCENTAGE -- a number the rest of the game
    # deliberately never shows, because a number invites completing it.
    attention_rooms = []   # [(room name, how many)]
    empty_rows = []        # rendered rows for rooms nobody lives in
    empty_names = []       # ...and just their names, for the one-line summary
    rows = []
    for r in rooms:
        cs = r.get("creatures", [])
        cap = int(r.get("slot_count", len(cs)))
        residents = _species_roll_call(cs) or _say(
            "rooms_overview_room_empty", "empty")
        line = _say(
            "rooms_overview_room",
            "  - {name} ({type}) - {filled}/{cap}: {residents}",
            name=r.get("name"), type=r.get("type", "room"),
            filled=len(cs), cap=cap, residents=residents)
        n_lonely = 0
        n_attention = 0
        _idx = tff_engine.room_company_index(r)   # once for the room, not per resident
        for c in cs:
            aff = c.get("affection", 0.5)
            if _mood_word(c, r, _idx) == "lonely":
                n_lonely += 1
            if aff < ATTENTION_BELOW:
                n_attention += 1
        if n_lonely:
            line += _say("rooms_overview_room_lonely",
                         " - {lonely} feeling lonely", lonely=n_lonely)
        if n_attention:
            attention_rooms.append((r.get("name", "a room"), n_attention))
        if not cs:
            empty_names.append(r.get("name", "a room"))
        (rows if cs else empty_rows).append(line)
    # Empty rooms go last, as ONE line rather than one line each. A park
    # accumulates them -- built ahead, or emptied as animals grow up and move
    # on -- and at 19 of 27 they buried the eight rooms with animals in them
    # under a page of nothing. Still named, still reachable, out of the way.

    # Footer -- shown once under the first page: the village + den (their own
    # places now), who could use some love, who's expecting, a gentle nudge, and
    # how to zoom in.
    foot = []
    # Empty rooms as ONE footer line rather than one row each. A park
    # accumulates them -- built ahead, or emptied as animals grow up and move
    # on -- and at 19 of 27 they buried the eight rooms with animals in them
    # under a page of nothing. In the FOOTER, not the rows, so the count in
    # the heading stays the count of rooms you're being shown. Still named,
    # still reachable, out of the way.
    if empty_names:
        foot.append(_say(
            "rooms_overview_empty",
            "  - and {n} empty {word}: {names}",
            n=len(empty_names), names=", ".join(empty_names),
            word=tff_engine.pluralize("room", len(empty_names))))
    v, d = len(state.get("village", [])), len(state.get("den", []))
    _vn, _dn = _village_name(state), _den_name(state)
    if v == 1:
        foot.append(_say("rooms_overview_village_one",
                         "  - {place} - 1 resident", place=_vn))
    elif v:
        foot.append(_say("rooms_overview_village_many",
                         "  - {place} - {count} residents", place=_vn, count=v))
    if d == 1:
        foot.append(_say("rooms_overview_den_one",
                         "  - {place} - 1 growing up", place=_dn))
    elif d:
        foot.append(_say("rooms_overview_den_many",
                         "  - {place} - {count} growing up", place=_dn, count=d))
    if attention_rooms:
        # Named rooms, busiest first, so the reply is somewhere to GO. Capped
        # at three: past that it stops being a nudge and starts being a list.
        _top = sorted(attention_rooms, key=lambda rc: -rc[1])[:3]
        _where = ", ".join(f"{nm} ({n})" for nm, n in _top)
        _more = len(attention_rooms) - len(_top)
        foot.append(_say(
            "rooms_overview_attention",
            "Could use a hand when you're passing: {where}.",
            where=_where + (f", and {_more} more" if _more else "")))
    lots = tff_engine.tucked_away(state)
    if lots:
        foot.append(_say("room_tucked", "Tucked away: {what}.",
                         what=_tucked_words(lots)))
    expecting = tff_engine.unborn(state)
    if expecting:
        _ne = len(expecting)
        # This line is on every single `look`, and "soon" was doing no work on
        # it: the due_at was sitting in the expecting records the whole time.
        # The FIRST one due is the useful number -- a tally of thirteen pairs
        # says nothing about whether to wait around.
        _due = tff_engine.soonest_due_seconds(state)
        if _due is not None and _due > 0:
            foot.append(_say(
                "rooms_overview_expecting_when",
                "Expecting: {n} {pairword} going to have babies - the first in "
                "about {remaining}.",
                n=_ne, pairword=("pair is" if _ne == 1 else "pairs are"),
                remaining=tff_engine.format_age_for_list(
                    _due, under_minute_label="under a minute")))
        elif _due is not None:
            foot.append(_say(
                "rooms_overview_expecting_now",
                "Expecting: {n} {pairword} due any moment now.",
                n=_ne, pairword=("pair is" if _ne == 1 else "pairs are")))
        else:
            foot.append(_say(
                "rooms_overview_expecting",
                "Expecting: {n} {pairword} going to have babies soon.",
                n=_ne, pairword=("pair is" if _ne == 1 else "pairs are")))
    nudge = _den_room_nudge(state) or _no_room_nudge(state)
    if nudge:
        foot.append(nudge)
    # The 'to see who's inside' hint points at a room the player ACTUALLY has
    # (the first one), not a generic 'Indoor 1' they may never have built.
    _eg = rooms[0].get("name", "a room")
    foot.append(_say(
        "rooms_overview_footer",
        "(Say 'list {room}' or 'look at {room}' to see who's inside.)",
        room=_eg))
    return _paginate(save_path, who, _say("rooms_overview_title", "Rooms"),
                     rows, footer="\n".join(foot))


def list_group(save_path, phrase, who=""):
    """'list cats' / 'show me the elders' / 'list Indoor 1' -- round up a GROUP
    (or a room, or the whole park) and describe it. Asking to SEE a set of
    creatures used to get mistaken for looking at one thing by that name and
    fail with "I don't see X"; this reuses the group engine to answer properly."""
    state = _load(save_path)
    p = _strip_lead((phrase or "").strip(), ("me", "us", "my")).strip()
    low = p.lower()
    # Bare 'list' -> the COMPACT room scan.
    #
    # The WORDS that used to sit beside it here ('rooms', 'park', 'overview'
    # ...) were a duplicate of the 'rooms' view, which already routes to this
    # same function. They now live in park_words/views.txt with every other
    # view word, so they can be translated and added to. A side effect worth
    # having: they are now matched after 'the'/'all' are stripped, so
    # 'list the park' works too, which it never did.
    if not low:
        return _rooms_overview(save_path, state, who)
    # Named views (park_words/views.txt): memorial / expecting / species /
    # rooms / room_types / meters. Full-phrase mapping wins over first-word so
    # 'species list' still routes correctly; the first-word fallback lets
    # 'list animals c' pick the catalog while treating 'c' as the letter arg.
    _lb = _strip_lead(low, ("the", "all")).strip()
    _views = _load_view_words()
    _lb0 = _lb.split(None, 1)[0] if _lb else ""
    _view = _views.get(_lb) or _views.get(_lb0)
    if _view == "memorial":
        return _memorial_view(state, save_path, who, _view_remainder(_lb))
    if _view == "expecting":
        return _expecting_view(state, _view_remainder(_lb))
    if _view == "species":
        # 'list animals' / 'list animals c' -- trailing token is a letter to jump
        # to. Only the FIRST word of _lb is the catalog word (via _lb0); the
        # rest is the letter arg.
        letter = _letter_arg(_lb.split(None, 1)[1]) if " " in _lb else None
        return _adoptable_catalog(state, letter=letter)
    if _view == "room_types":
        return _room_types_catalog(state)
    if _view == "settings":
        return _settings_overview(
            everything=any(w in _lb.split()
                           for w in ("all", "every", "everything", "rest")),
            save_path=save_path, who=who)
    if _view == "meters":
        return _meter_kinds_catalog(state)
    if _view == "rooms":
        return _rooms_overview(save_path, state, who)
    room = _resolve_room(state, p)             # may raise _Ambiguous -> asks which
    # Only when the phrase NAMES the room and nothing else -- the same
    # narrowing as `look`, and for the same reason. `_resolve_room` matches a
    # room name buried anywhere in the phrase, so 'cats in Indoor 1' found
    # Indoor 1 and listed all of it; the group engine one branch below resolves
    # that phrase perfectly ('all the cats in Indoor 1', two cats) and never
    # got asked. `care for the cats here` worked the whole time, which is what
    # made this so odd from outside: the same words filtered when you tended
    # them and didn't when you asked to see them.
    if room is not None and _focus_is_the_room(p, room):
        cs = room.get("creatures", [])
        if not cs:
            return _describe_room(state, room)         # the '(empty)' + care line is fine
        # 'list <room>' is the PAGED full residents view (the narrative
        # 'look at <room>' caps and points here), so every creature stays
        # reachable via 'next'/'all' without ever flooding the synth.
        cap = int(room.get("slot_count", len(cs)))
        # Pass the room, or every one of them reads as 'lonely' -- the mood
        # word only knows someone has company if it's told where they are, and
        # a glimmer in a pond with 993 of its own family is not lonely.
        rows = [f"  - {_describe_creature(c, room=room)}" for c in cs]
        return _paginate(save_path, who,
                         f"{room['name']} - {len(cs)} of {cap}", rows)
    group = _resolve_collective(state, p, include_village=True)
    if (group is None or "error" in group) and room is not None:
        # Not a group after all, but a room name was in there -- answer with
        # the room, exactly as before the narrowing above. Every phrasing that
        # used to reach a room still reaches it.
        cs = room.get("creatures", [])
        if not cs:
            return _describe_room(state, room)
        cap = int(room.get("slot_count", len(cs)))
        return _paginate(save_path, who,
                         f"{room['name']} - {len(cs)} of {cap}",
                         [f"  - {_describe_creature(c, room=room)}" for c in cs])
    if group is not None and "error" not in group:
        pairs = group.get("pairs", [])
        label = group.get("label", "creatures")
        if not pairs:
            bare = re.sub(r"^(all the |all |every |the )", "", label).strip()
            # Owning none of a KIND is the moment you most want to read about
            # it -- 'look at glimmer' before deciding to adopt one. This used
            # to dead-end at "you don't have any", so the only way to find out
            # what an animal was, was to already have it.
            blurb = _species_blurb(bare)
            if blurb:
                return blurb
            whose, _s, what = label.partition("'s ")
            return (_say("family_none", "{name} has no {what} in the park.",
                         name=whose, what=what) if what else
                    _say("list_none", "You don't have any {what} right now.",
                         what=bare or label))
        # Paged, not capped. This used to show 15 and then say "...and 23
        # more (23 in the village)" -- which named a tally but left those 23
        # unreachable BY NAME unless you could invent a filter that isolated
        # them. In a park that's been played for a while, that's most of it.
        rows = []
        for cat, loc in pairs:
            in_room = loc if isinstance(loc, dict) else None
            place = (_village_name(state) if loc == "village"
                     else _den_name(state) if loc == "den"
                     else loc.get("name", "a room") if isinstance(loc, dict)
                     else str(loc))
            rows.append("  - %s - in %s"
                        % (_describe_creature(cat, room=in_room), place))
        return _paginate(save_path, who,
                         "%s%s" % (label[:1].upper(), label[1:]), rows)
    if group is not None and "error" in group:
        return group["error"]
    cat, _where = _resolve_creature(state, p)
    if cat is not None:
        return look(save_path, p, who)         # they named one creature
    # A mistyped group word ('list the babys') -- raises when it has a guess.
    _did_you_mean_group(p)
    return _say("miss_list",
                "I couldn't find a group or room called '{token}' to list. Try "
                "'list cats', 'list elders', 'list the lonely ones', 'list "
                "rooms', or a room name.", token=p)


def _look(save_path, focus="", who=""):
    """Describe the park (or one room / creature / the village) in plain
    English. Call with no focus for the whole park; pass a room name, a
    creature name, or 'village' to zoom in. Reading-only -- it never changes
    anything except letting time pass."""
    state = _load(save_path)
    _save_time_later(state)  # the clock only -- see _save_time_later
    focus = (focus or "").strip()

    # 'You are here': a bare 'look' shows the room you're standing in; an
    # explicit 'look park' / 'look around' shows the whole-park overview; 'look
    # here' shows your current room by name. You're never stranded from the big
    # picture -- the overview is one word ('park') away. 'look at the park' and
    # 'look whole park' still mean the overview, as they always did.
    _flow = _strip_lead(focus.lower(), ("the", "whole", "at")).strip()
    _flow = re.sub(r"\s+(?:room|area)$", "", _flow).strip()
    if focus and _flow in _looking_words("park"):
        focus = ""                                   # explicit whole-park
    elif focus and _flow in _looking_words("here"):
        _kind, _place = _here_kind(state, who)
        if _kind == "room":
            return _describe_room(state, _place)
        if _kind in ("village", "den"):
            focus = _kind                            # show that place's view
        else:
            focus = ""                               # not anywhere -> the park
    elif not focus:
        _kind, _place = _here_kind(state, who)
        if _kind == "room":
            return _describe_room(state, _place)            # bare look -> your room
        if _kind in ("village", "den"):
            focus = _kind                            # bare look -> your place
        # else fall through: you're in the park, show the whole-park overview

    # Named views the game already talks about ('X pairs are expecting', 'In
    # memory ...') and the compact catalogs. The word -> view mapping lives
    # in park_words/views.txt (seeded from _DEFAULT_VIEW_WORDS), so an
    # operator can teach 'the fallen = memorial' or 'up-the-duff = expecting'
    # without touching code. The file also feeds list_group and
    # _resolve_collective's expecting branch, so all three verbs share one
    # source of truth for these words.
    _bare_focus = _strip_lead(focus.lower(), ("the", "all", "my")).strip()
    _bare_focus = re.sub(r"\s+(?:ones?|guys|pairs?)$", "", _bare_focus).strip()
    _vwords = _load_view_words()
    _view = _vwords.get(_bare_focus) if focus else None
    # A view word followed by something to search for -- 'memorial Bramble'.
    # Only the memorial searches today, so only it takes a remainder; the other
    # views still require the whole phrase to be the view word.
    _view_query = ""
    if _view is None and focus:
        _f0 = _bare_focus.split()[0] if _bare_focus.split() else ""
        if _vwords.get(_f0) == "memorial":
            _view, _view_query = "memorial", _view_remainder(_bare_focus)
    if _view == "rooms":
        return _rooms_overview(save_path, state, who)
    if _view == "settings":
        # 'all' is stripped off the front before the view is matched, so ask the
        # phrase the player actually typed rather than the tidied one.
        _all = any(w in (focus or "").lower().split()
                   for w in ("all", "every", "everything", "rest"))
        return _settings_overview(everything=_all, save_path=save_path, who=who)
    if _view == "meters":
        return _meters_overview(state)
    # 'look food' / 'look at the water' -> that ONE meter, room by room. Without
    # this, looking at a REAL meter by name missed and the suggester echoed the
    # word straight back ("I couldn't find a meter called 'food'. Did you mean
    # food?") -- a dead end on a word that was right all along. (Play log.)
    # Skipped when a room is literally named that, so a room never gets shadowed.
    if focus and not any(r.get("name", "").lower() == _bare_focus
                         for r in state.get("rooms", [])):
        _one = _single_meter_overview(state, _bare_focus)
        if _one:
            return _one
    # Catalogs -- 'look species' / 'look room types' answer like their `list`
    # forms (no separate "current state" reading exists for a catalog).
    if _view == "species":
        return _species_catalog(state)
    if _view == "room_types":
        return _room_types_catalog(state)
    if _view == "memorial":
        return _memorial_view(state, save_path, who,
                              _view_query or _view_remainder(focus))
    if _view == "expecting":
        return _expecting_view(state)

    if focus:
        if focus.lower() == "village":
            village = state.get("village", [])
            if not village:
                return _say(
                    "village_empty",
                    "{place} is quiet right now — no one's settled here yet. "
                    "It's a home for those who can't return to the wild, or "
                    "who'd simply rather stay.",
                    place=_cap(_village_name(state)))
            # Paged. The village is where a long-running park accumulates --
            # everyone who's grown old or can't return to the wild settles
            # here and stays -- so this was the one listing with no cap at
            # all, and it grew without bound. At 58 residents it was a
            # 59-line, 5,700-character wall in a single breath: unusable on
            # a screen reader, and split across messages by Telegram's
            # chunker mid-creature.
            return _paginate(
                save_path, who,
                _say("village_title",
                     "{place} - a safe home for those who live here (no one "
                     "needs moving; they're settled)",
                     place=_cap(_village_name(state))),
                [f"  - {_describe_creature(c)}" for c in village])
        if focus.lower() == "den":
            den = state.get("den", [])
            if not den:
                return _say(
                    "den_empty",
                    "{place} is empty just now — it's the overflow nursery. "
                    "When a litter is born with no room to spare, the little "
                    "ones wait here until you make space to keep them.",
                    place=_cap(_den_name(state)))
            # Paged, exactly like the village beside it (this was the twin
            # that got missed -- a full-den dump is what crashed the synth).
            page = _paginate(
                save_path, who,
                _say("den_title",
                     "{place} - little ones waiting for a room of their own",
                     place=_cap(_den_name(state))),
                # tag=False: the 'can breed in X' tag is the SAME moment as
                # growing-up for a den baby, so the countdown replaces it.
                [f"  - {_describe_creature(c, tag=False)}{_den_countdown(c)}"
                 for c in den])
            nudge = _den_room_nudge(state)
            return page + ("\n\n" + nudge if nudge else "")
        room = _resolve_room(state, focus)
        # A room named by the WHOLE phrase is what you asked for. A room name
        # merely sitting INSIDE a longer phrase is a place, not the subject --
        # 'look cats here' and 'look cats in Indoor 2' both described the whole
        # room and threw the filter away without a word, so asking after one
        # species in a mixed room answered with all of it. Silently: 'look
        # brownies here' and 'look cats here' returned identical text, which
        # gives you no way to tell you weren't answered.
        #
        # `_resolve_room` is loose ON PURPOSE and stays that way -- burying a
        # room name in a phrase is exactly what 'care for Juna and Otiscuit in
        # Indoor 1' needs. It's `look` that has a filter to lose, so the
        # narrowing belongs here rather than in the resolver.
        #
        # The group branch below already carries the same lesson for creature
        # names ("try group parsing first, it knows the shape"); the room
        # lookup simply sat above it and got there first.
        if room is not None and _focus_is_the_room(focus, room):
            return _describe_room(state, room)
        # A GROUP phrase FIRST ('look baby hedgehogs', 'look at the elder
        # cats', 'look pairs in bin') -- BEFORE the single-creature lookup.
        # The creature-name substring fallback matches any name buried in the
        # phrase, so 'look pairs in bin' used to return the chinchilla Bin
        # (whose name is a substring of 'bin') instead of the group of pairs
        # in the tribble bin room. Group parsing knows the shape; try it first.
        try:
            grp = _resolve_collective(state, focus, include_village=True)
        except _Ambiguous:
            grp = None
        if grp is not None and "error" not in grp:
            return list_group(save_path, focus, who)
        # The phrase parsed as a group but the location didn't resolve
        # ('pairs in bin' when 'bin' isn't a known room / room type). Surface
        # the group parser's own error instead of falling through -- otherwise
        # we'd fuzzy-match a creature whose name happens to sit inside the
        # phrase, which is the exact bug this reorder exists to fix.
        if grp is not None and "error" in grp:
            return grp["error"]
        # Nothing in the phrase turned out to be a group after all, so a room
        # name inside it was the best answer available -- take it, exactly as
        # before this narrowing. Failing over rather than refusing keeps every
        # phrasing that used to reach a room still reaching it.
        if room is not None:
            return _describe_room(state, room)
        cat, where = _resolve_creature(state, focus)
        if cat is not None:
            place = (_village_name(state) if where == "village"
                     else _den_name(state) if where == "den" else where["name"])
            # Every part ends like a sentence, or the next runs into it.
            persona = " ".join(x + ("" if x[-1] in ".!?*'\"" else ".")
                               for x in (_say(
                "creature_card_colours", "{colours}.",
                colours=_colours(cat).capitalize()) if _colours(cat) else "",
                _personality(cat), _say(
                    "creature_card_disability", "Born with: {what}.",
                    what=cat["disability"].rstrip("."))
                if cat.get("disability") else "") if x)
            persona_line = f" {persona}" if persona else ""
            # The single-creature view gets the FULL status line the desktop
            # GUI shows (precise age, maturity countdown, elder / retired-from-
            # breeding, beloved) -- the detail that was lost moving to text.
            # tag=False here so the compact breed tag doesn't double up with it.
            _room = where if isinstance(where, dict) else None
            _company = _company_summary(cat, _room)
            _company_line = f"\n  {_company}" if _company else ""
            _gifts = _gifts_summary(cat)
            _company_line += f"\n  {_gifts}" if _gifts else ""
            # What this creature is to YOU -- permanent, per keeper, in words.
            _bond_val = tff_engine.bond_with(cat, who)
            _bw = tff_engine.bond_word(_bond_val)
            # Compare the stable TIER, not the printed word -- the word is the
            # player's to reword in how_close.txt, and a reworded 'stranger'
            # would otherwise start showing a bond line for everyone.
            if tff_engine.bond_tier(_bond_val) != tff_engine.BOND_STRANGER:
                _company_line += "\n  " + _say("bond_line",
                                               "You and {name}: {word}.",
                                               name=cat.get("name", "?"),
                                               word=_bw)
            return (_describe_creature(cat, tag=False, room=_room) + "."
                    + persona_line + "\n  "
                    + _say("creature_card_lives_in", "Lives in: {place}.",
                           place=place)
                    + tff_engine._status_line_for(cat) + _company_line)
        # A GROUP word mistyped ('look mail glimmers') -> fix the word. This
        # comes BEFORE the room guess on purpose: 'glimmers' is close enough
        # to the room 'the glimmer pond' that the room guess won, and being
        # asked about a room when you asked about male glimmers reads as the
        # game losing the thread entirely. Raises when it has a guess.
        _did_you_mean_group(focus)
        # A room-shaped mistype ('look at glaid 4') -> point at the near room,
        # ANSWERABLY. This used to just return the sentence, so 'look indor 2'
        # asked "did you mean the room Indoor 2?" and then had no idea what
        # 'yes' meant -- while the same typo through care/breed worked fine.
        # A question you can't answer is worse than no question.
        near = _near_rooms(state, focus)
        if near:
            raise _DidYouMean(
                _say("miss_look_near_room",
                     "I couldn't find '{token}'. Did you mean the room "
                     "{options}? Say yes, or name the one you mean.",
                     token=focus, options=_join_readable(near)),
                miss=focus, options=near)
        lots = _tucked_called(state, focus)
        if lots:                            # somebody in a cocoon, by name
            return _tucked_said(state, lots)
        # A meter-word typo ('look meaters') -> point at the meters view so the
        # corrected 'look meters' just works, rather than a dead end.
        _did_you_mean_meter(state, focus)   # raises _DidYouMean when close
        return _say("miss_look",
                    "I couldn't find a room, creature, 'village', or 'den' "
                    "called '{token}'. {hint}",
                    token=focus, hint=_actions_hint())

    # Whole-park overview.
    if tff_engine.state_is_fresh(state):
        return ("Your park is empty and waiting. Start in the park: 'dig 50' "
                "to gather materials, then 'build indoor' (or another room "
                "type) to make a home ready. Once a room's built you can "
                f"'adopt' a pair into it. Species you can welcome: "
                f"{_loaded_species_list()}.")

    # Plain 'look' in the park is the COMPACT, paginated survey -- one line per
    # room by count, with the village / den / expecting / nudge folded into a
    # footer shown once. 'look at <room>' zooms in. Same report as 'list rooms'.
    return _rooms_overview(save_path, state, who)


def look(save_path, focus="", who=""):
    """Describe the park (or one room / creature / the village), then -- now and
    then -- one quiet observation about the place.

    A thin wrapper around `_look`, which has many exits; the observation is
    appended in one place rather than at each of them."""
    reply = _look(save_path, focus=focus, who=who)
    moment = _ambient_moment()
    if moment and isinstance(reply, str) and reply.strip():
        return reply.rstrip() + "\n\n" + moment
    return reply
