"""New arrivals -- pairing, litters, and letting the park do it for you.

WHAT KIND OF MARBLE THIS IS
---------------------------
Somebody new coming into being. `breed` when you ask for it, `autobreed` when
you'd rather the park quietly got on with it, and everything in between: who
is eligible, who is too closely related, how big a litter is, where the babies
go when the room is full, and how a birth is announced.

Measured before it moved, and it came out at **zero** reaches back up into
`tff_play` -- the cleanest of the remaining buckets, and clean before any
preparation at all. Two of its helpers went DOWN first because the shared news
feed wanted them too: `_meet_line` (one newborn, introduced) to
`tff_play_describe`, and `_all_creatures` (everyone anywhere) to
`tff_play_who`. Neither was breeding's alone, so neither belonged to it.

TWO RULES IN HERE THAT ARE EASY TO BREAK
----------------------------------------
**A litter bigger than one turn answers NOW and delivers after.** That is not
a cap -- every litter still happens in full. It is what stops a big room's
breed command taking a visible pause. Guarded by `dev/litter_queue_smoke.py`.

**Breeding a big room must stay LINEAR in the pairs.** The park once kept a
timer for every couple who COULD form, which is the square of the room: one
generation coming of age in a room of 837 produced 171,976 timers and a 10.3 MB
save, at 1.2 seconds a command. The bonding clock is now one number per
creature. Guarded by `dev/breeding_scale_smoke.py`, which counts CALLS rather
than seconds so it can't be fooled by a fast machine.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import random
import re

import tff_engine
# The content shelves, bound by NAME -- the SAME dicts every module holds, so a
# `reload` that refills them in place is visible here too. Binding a shelf is
# safe; REBINDING one with `=` is what this codebase forbids.
from tff_engine import ROOM_TYPES, SETTINGS, SPECIES_DATA
import tff_vocab
from tff_play_core import *          # noqa: F401,F403
import tff_play_core
from tff_play_turn import _load, _save, _save_later
from tff_play_where import (_here_from_state, _here_kind, _here_place_name,
                            _here_room)
from tff_play_who import *           # noqa: F401,F403
import tff_play_who
from tff_play_describe import _describe_creature, _meet_line

# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import attempt_breed`. A bound import takes a private copy
# at import time, so anything that later swaps the engine's function is
# invisible here and this module quietly calls the old one.

__all__ = [
    "breed", "autobreed", "autobreed_status",
    "_breed_one", "_breed_group", "_newcomers", "_park_population",
    "_autobreed_parse", "_autobreed_exceptions_line",
]


def _park_population(state):
    return (sum(len(r.get("creatures", [])) for r in state.get("rooms", []))
            + len(state.get("village", [])))


def _newcomers(state, known_ids):
    """Creatures in the park that weren't there before, in birth order."""
    out = []
    for cat in _all_creatures(state):
        if cat.get("id") not in known_ids:
            out.append(cat)
    return out


def _breed_one(state, target):
    """Try to breed a single room and return the friendly reply. Breeds EVERY
    ready pair in the room, not just one. Caller saves."""
    before = _park_population(state)
    known = {c.get("id") for c in _all_creatures(state)}
    results, blocking, nesting = tff_engine.attempt_breed_all(
        state, target["id"], limit=SETTINGS.get("breed_batch_size"))
    # (announcement key, the wording we ship) per blocking reason -- NOT the
    # finished sentences. Only the one actually chosen goes through `_say`,
    # because `_say` notes the key of every line it produces and building all
    # nine would tell the play log that a breed refused nine ways every time
    # one succeeded. Same reason the sound cue is careful about it.
    #
    # The keys are the OLD ones wherever the game already had a message for
    # this (breed_no_pairs, breed_all_old...), stranded since the window went.
    # The WORDING is the one the text game grew, which is warmer and doesn't
    # say "Select one" at a player who has nothing to select.
    messages = {
        # NOT "try again later". A missed roll returns before the cooldown is
        # ever set (attempt_breed bails at the chance check, and
        # cooldown_table[pair_id] is only written on a conception), so there is
        # nothing whatsoever to wait for -- "later" invented a wait and could
        # have someone sitting on their hands for hours. Affection is the real
        # lever: the chance is scaled 0.7x at no affection to 1.3x at beloved,
        # so petting them is a thing you can actually DO about it.
        "fail": ("breed_no_litter",
                 "The pairs here tried but none caught this time - it's a "
                 "chance, not a wait, so you can try again right away. "
                 "Petting them helps: a beloved pair catches more often."),
        "no_pairs": ("breed_no_pairs",
                     "There are no breeding pairs here yet. You need an adult "
                     "male and female of the same species in this room."),
        "all_young": ("breed_all_young",
                      "The creatures here are still too young to breed."),
        "all_old": ("breed_all_old",
                    "The pairs here are past breeding age now - they've earned "
                    "a peaceful retirement, so there'll be no more litters "
                    "here."),
        # Filled in below with the actual time when the engine can say it.
        # 'soon' and 'a little longer' are not answers -- they are the shape of
        # an answer with the number taken out, and someone waiting on a litter
        # has no way to tell a minute from an afternoon.
        "still_bonding": ("breed_all_still_bonding",
                          "A male and female here are still bonding - give "
                          "them a little longer and they'll pair up."),
        "still_growing": ("breed_all_still_growing",
                          "The only possible couple here is still growing up "
                          "- they'll be old enough to bond soon."),
        "all_resting": ("breed_all_resting_many",
                        "The breeding pairs here are resting after a recent "
                        "litter - they'll be ready to try again after their "
                        "cooldown."),
        "low_care": ("breed_low_care",
                     "The care meters here are too low to breed - care for "
                     "the room first, then try again."),
    }
    if not results:
        # tff_engine.closest_bonding_pair / closest_growing_pair exist for
        # exactly this, and the second one's docstring even says so ("Used to
        # make the breed_still_growing message specific"). Neither was ever
        # called from anywhere. So the game has always known how long the wait
        # was and told the player "soon" instead -- while the pair-level
        # messages in tff_announcements said "about {remaining} until they
        # pair" all along. Two answers to one question, and the vague one was
        # on the path people actually reach by typing 'breed'.
        if blocking == "all_resting":
            _left = tff_engine.soonest_pair_ready_seconds(state, target["id"])
            if _left:
                return _say(
                    "breed_resting_when",
                    "The pairs here are resting after a recent litter - the "
                    "first is ready again in about {remaining}.",
                    remaining=tff_engine.format_age_for_list(
                        _left, under_minute_label="under a minute"))
        if blocking == "still_bonding":
            _near = tff_engine.closest_bonding_pair(state, target["id"])
            if _near:
                _a, _b, _left = _near
                return _say(
                    "breed_still_bonding",
                    "{cat_a_name} and {cat_b_name} are still bonding — "
                    "about {remaining} until they pair. They'll pair on "
                    "their own; come back then.",
                    cat_a_name=_a.get("name", "one of them"),
                    cat_b_name=_b.get("name", "the other"),
                    remaining=tff_engine.format_age_for_list(
                        max(0, _left), under_minute_label="under a minute"))
        elif blocking == "still_growing":
            _near = tff_engine.closest_growing_pair(state, target["id"])
            if _near:
                _a, _b, _left = _near
                return _say(
                    "breed_still_growing",
                    "{cat_a_name} and {cat_b_name} are still growing up — "
                    "about {remaining} until they're old enough to start "
                    "bonding.",
                    cat_a_name=_a.get("name", "one of them"),
                    cat_b_name=_b.get("name", "the other"),
                    remaining=tff_engine.format_age_for_list(
                        max(0, _left), under_minute_label="under a minute"))
        chosen = messages.get(blocking)
        if chosen is None:
            return _say("breed_failed_here",
                        "Couldn't breed here ({reason}).",
                        reason=blocking)
        return _say(chosen[0], chosen[1])
    conceived = [r for r in results if r[0] == "conceived"]
    tried = len(results)                 # ready pairs actually attempted
    misses = tried - len(conceived)      # tried, but the chance-roll missed
    if not conceived:
        # Every ready pair tried and missed its roll this time. Say so, and say
        # WHY — breeding isn't guaranteed — so a repeat isn't read as broken.
        pw = "pair" if tried == 1 else "pairs"
        _nest = ""
        if nesting:
            _nest = " " + _say(
                "breed_room_nesting",
                "{count} more pairs in {room} are waiting their turn - their "
                "litters will come through over the next little while.",
                count=nesting, room=target["name"])
        return (f"All {tried} ready {pw} in {target['name']} tried, but none "
                "caught this time - breeding isn't guaranteed. Breed again to "
                f"give them another go.{_nest}")
    tff_engine.process_expecting(state)  # places babies now for zero-gestation species
    born = _park_population(state) - before
    n_litters = len(conceived)
    litter_word = "litter" if n_litters == 1 else "litters"
    # Name the stragglers explicitly: otherwise "on the way" reads as "all of
    # them," and the repeat that lands the pairs who missed looks like a glitch.
    if misses:
        mpw = "pair" if misses == 1 else "pairs"
        retry = (f" {misses} other ready {mpw} didn't catch this time - "
                 f"breed {target['name']} again to try them.")
    else:
        retry = ""
    # A room too big to settle in one turn says so, plainly, and the world
    # delivers the rest while the player carries on. Not a cap and not a
    # refusal -- every one of them is still coming.
    nest_line = ""
    if nesting:
        nest_line = " " + _say(
            "breed_room_nesting",
            "{count} more pairs in {room} are waiting their turn - their "
            "litters will come through over the next little while.",
            count=nesting, room=target["name"])
    if born > 0:
        baby_word = "baby" if born == 1 else "babies"
        fresh = _newcomers(state, known)
        head = (f"{n_litters} new {litter_word} in {target['name']}! "
                f"{born} new {baby_word}:")
        body = head + (chr(10) + chr(10).join(
            "  - " + _meet_line(c) for c in fresh) if fresh else "")
        tail = (retry.strip() + nest_line).strip()
        return body + (chr(10) + tail if tail else "")
    return (f"{n_litters} {litter_word} on the way in {target['name']} - the "
            f"babies will arrive after their gestation.{retry}{nest_line}")


def _breed_group(state, group):
    """Breed every room a group phrase spans ('breed all', 'breed the birds').
    Breeding is room-scoped in the engine, so the group fans out to each room
    it covers and the outcomes are summarised in one line. Caller passed a
    group with include_village=False, so village/den creatures don't appear."""
    rooms, seen = [], set()
    for _cat, loc in group["pairs"]:
        if isinstance(loc, dict) and loc["id"] not in seen:
            seen.add(loc["id"])
            rooms.append(loc)
    if not rooms:
        return _say("breed_nowhere_for_group",
                    "There's nowhere to breed for {label} - breeding happens "
                    "in rooms, not the village or the den.",
                    label=group["label"])
    # A group that lands on exactly one room ('breed the birds' -> the one
    # aviary, 'breed glade' -> Glade 4) reads best as the plain single-room
    # message, not a one-item 'Elsewhere -' summary.
    if len(rooms) == 1:
        reply = _breed_one(state, rooms[0])
        _save(state)
        return reply
    litters, expecting, quiet = [], [], 0
    for target in rooms:
        before = _park_population(state)
        results, blocking, _nesting = tff_engine.attempt_breed_all(
            state, target["id"], limit=SETTINGS.get("breed_batch_size"))
        if not results:
            quiet += 1
            continue
        conceived = [r for r in results if r[0] == "conceived"]
        misses = len(results) - len(conceived)
        if not conceived:
            quiet += 1
            continue
        tff_engine.process_expecting(state)
        born = _park_population(state) - before
        # Flag stragglers so a repeat 'breed all' (which lands the pairs that
        # missed their roll) isn't a surprise.
        more = (_say("breed_some_missed", " ({n} didn't catch, breed again)",
                     n=misses) if misses else "")
        if born > 0:
            litters.append(_say("breed_room_gained", "{room} (+{n}){more}",
                                room=target["name"], n=born, more=more))
        else:
            expecting.append(target["name"])
    _save(state)
    # AGGREGATE, don't enumerate. This used to append one clause per room and
    # join them with "; " into a single "Elsewhere - A: resting; B: no pair;
    # ..." line -- unbounded in room count. In a real park (~27 rooms) that was
    # a 600-char line spoken in one breath, and it lagged NVDA hard: the same
    # wall the village/den paging already fixed, and the "aggregated NVDA
    # announcements" rule in CLAUDE.md. Name the NEWS (new litters, who's
    # expecting), capped; then tally the quiet rooms in a single phrase, so the
    # reply stays bounded however big the park grows.
    parts = []
    if litters:
        parts.append(_say("breed_new_litters", "New litters in {rooms}.",
                          rooms=_cap_and_tally(litters, "room")))
    if expecting:
        n = len(expecting)
        if n <= _ROLL_CALL_MAX:
            parts.append(_say("breed_expecting_one", "{rooms} is expecting.",
                              rooms=_join_readable(expecting))
                         if n == 1 else
                         _say("breed_expecting_many", "{rooms} are expecting.",
                              rooms=_join_readable(expecting)))
        else:
            parts.append(_say("breed_expecting_lots",
                              "{n} more pairs are expecting, on the way.",
                              n=n))
    if quiet:
        parts.append(_say("breed_others_quiet_one",
                          "The other {n} room is resting or waiting for a "
                          "pair.", n=quiet)
                     if quiet == 1 else
                     _say("breed_others_quiet_many",
                          "The other {n} rooms are resting or waiting for a "
                          "pair.", n=quiet))
    return " ".join(parts) if parts else _say("breed_nothing_this_time",
                                              "Nothing bred this time.")


def breed(save_path, room, who=""):
    """Try to breed. `room` can be a single room ('breed Indoor 1', 'breed 2',
    'breed room 6'), a species or group ('breed the cats', 'breed the bonded
    pairs'), or the whole park ('breed all' / 'breed everyone'). A group fans
    out to every room it covers. Tells you in words why a pair can't yet."""
    state = _load(save_path)
    # Bare 'breed' with no room -> ask WHICH, don't fumble the empty string into
    # _resolve_room (miss) -> "There's no room called ''". A keeper kin that just
    # says "Breed." should be prompted for its object, the way 'adopt' already
    # asks "which animal?" -- not dead-ended. This was the exact wall a park-mode
    # kin hit: it narrated "Breed." and got a confusing empty-room error back.
    if not (room or "").strip():
        # Standing somewhere? Then a bare 'breed' means HERE. Every other verb
        # already takes the room you're in without being told twice -- 'pet',
        # 'look', 'care' -- so asking "breed which room?" of someone who is
        # plainly stood in one reads as the game losing track of where they
        # are. Falls through to the ordinary room resolution below, so
        # everything that follows ('no pairs yet', 'too young') is unchanged.
        room = _here_place_name(state, who)
    if not (room or "").strip():
        room_names = [r.get("name", "") for r in state.get("rooms", [])
                      if r.get("name")]
        if not room_names:
            return _say("breed_none_yet",
                        "There are no rooms to breed in yet -- dig for materials "
                        "and build a home first.")
        return _say("breed_which",
                    "Breed which room? Your rooms are: {options}. Try 'breed "
                    "{first}', or 'breed all' to try every room at once.",
                    options=", ".join(room_names), first=room_names[0])
    # A group / whole-park phrase first ('breed all', 'breed the birds').
    # Breeding can't happen in the village or den, so keep the group room-only.
    # Declared: a <group> before a <room>. (Converted 2026-08-18.) Breeding
    # can't happen in the village or den, so the group stays room-only -- which
    # is a rule about breeding, not about reading, and stays here.
    _bs = _read_one("breed", 0, room, state)
    group = _bs.value("group")
    if group is not None and _bs.text("group"):
        group = _resolve_collective(state, room, include_village=False)
    if group is not None:
        if group.get("error"):
            return group["error"]
        # A group that spans rooms you aren't in is the same reach as caring at
        # a distance, so it follows the same rule. Standing somewhere narrows it
        # to there; out in the park it points you at a room.
        #
        # This retires 'breed all', and the play log says that costs nothing.
        # Before rooms existed it was how they bred at all -- 50 uses across
        # 17-24 July, against 3 bare 'breed'. From the day you could stand
        # somewhere, it stopped dead: 0 uses in the six days since, from their AND
        # the kin, against 62 bare 'breed'. The keeper: "We don't, anymore. Since
        # rooms I've not touched it, and I've noticed that the kin don't
        # either." The park had already voted with its feet.
        _standing_room = _here_room(state, who)
        _rooms = [r for r in (group.get("rooms") or []) if isinstance(r, dict)]
        if _standing_room is not None:
            _rooms = [r for r in _rooms
                      if r.get("id") == _standing_room.get("id")]
            if not _rooms:
                return _say(
                    "breed_group_elsewhere",
                    "None of {label} are here in {here}. Step into the room "
                    "they're in and say 'breed'.",
                    label=group.get("label", "those"),
                    here=_standing_room.get("name", "this room"))
            group = dict(group, rooms=_rooms, pairs=[
                (c, loc) for c, loc in (group.get("pairs") or [])
                if isinstance(loc, dict)
                and loc.get("id") == _standing_room.get("id")])
        elif _rooms:
            # Any room at all, not just several. Guarding on `> 1` left the
            # one-candidate case breeding a room from the park and reporting
            # "the breeding pairs HERE" -- the same lie about where you are,
            # just harder to notice because it only shows up in a small park.
            #
            # Name WHERE they are, the way the affection path does. This used to
            # borrow care_here_park, so 'breed the cats' -- a named group, not a
            # park-wide sweep -- was answered with a sentence about tending the
            # whole park at once and a pointer to 'look park'. Every phrasing
            # got it: 'breed all', 'breed everyone', 'breed all rooms',
            # 'breed the cats'. The keeper: "I'm still getting the old message when
            # I try breed all. What happened to checking all itterations of a
            # move?" -- a fair question; one phrasing was checked and the rest
            # assumed.
            # Rooms where this group's members ACTUALLY are, not every room the
            # park has. Built from the pairs, the same way the affection path
            # does it: `_rooms` spans the whole group query, so 'breed the cats'
            # was naming the fish tank and the tribble bin.
            _where, _seen = [], set()
            for _c, _loc in (group.get("pairs") or []):
                if isinstance(_loc, dict) and _loc.get("id") not in _seen:
                    _seen.add(_loc.get("id"))
                    _where.append(_loc.get("name", "a room"))
            if not _where:
                _where = [r.get("name", "a room") for r in _rooms]
            # Phrased so no verb has to agree with the label -- "Everyone aren't
            # here" was the first attempt, and "all the cats is" would be the
            # other half of that mistake.
            return _say(
                "breed_group_from_park",
                "You're out in the park. To breed {label}, go to {rooms} and "
                "say 'breed' once you're there.",
                label=(group.get("label", "them") or "them"),
                rooms=_cap_and_tally(_where, "room"))
        return _breed_group(state, group)
    target = _resolve_room(state, room)
    if target is None:
        return _did_you_mean_room(state, room)
    # Same rule as care: it happens in a room, so you have to be in it. From
    # Indoor 2, `breed the owl roost` answered "The breeding pairs HERE are
    # resting" -- 'here' being a room on the far side of the park. The keeper:
    # "everything in rooms stays in those rooms."
    _standing_room = _here_room(state, who)
    if _standing_room is None or _standing_room.get("id") != target.get("id"):
        return _say(
            "care_room_elsewhere",
            "{room_name} is somewhere else -- go there first ('go to "
            "{room_name}') and a plain '{verb}' tends it.",
            room_name=target.get("name", "that room"), verb="breed")
    reply = _breed_one(state, target)
    _save(state)
    return reply


def _autobreed_exceptions_line(state):
    """The rooms that have been given their own answer, as one line, or ''.

    The status readout has to name these. A park-wide 'ON' while the mouse
    house is quietly switched off is a lie by omission, and the whole reason
    the bare 'autobreed' reports at all is that a switch you can't read is a
    switch that lies to you."""
    overrides = tff_engine.rooms_overriding_auto_breeding(state)
    if not overrides:
        return ""
    on = [r.get("name", "?") for r, v in overrides if v]
    off = [r.get("name", "?") for r, v in overrides if not v]
    parts = []
    if on:
        parts.append(_say("autobreed_rooms_on", "breeding on their own: {rooms}",
                          rooms=_join_readable(on[:_ROLL_CALL_MAX])))
    if off:
        parts.append(_say("autobreed_rooms_off", "held still: {rooms}",
                          rooms=_join_readable(off[:_ROLL_CALL_MAX])))
    return _say("autobreed_exceptions",
                "Rooms with their own answer — {parts}.",
                parts=_join_readable(parts))


def autobreed_status(save_path, room=None):
    """Say which way auto-breeding is set, without changing it. With a room,
    says how that one room is set and whether that's its own answer or the
    park's."""
    state = _load(save_path)
    if room is not None:
        effective = tff_engine.room_auto_breeding(state, room)
        own = room.get("auto_breeding") is not None
        name, word = room.get("name", "that room"), "ON" if effective else "OFF"
        # Four literal keys rather than one built by string interpolation.
        # A key assembled at run time is invisible to anything that scans the
        # source, so dev/orphan_messages_smoke.py correctly reported all four
        # as text the player could reword to no effect -- it had no way to see
        # them being called.
        if own and effective:
            return _say("autobreed_room_status_own_on",
                        "{room} has its own answer: auto-breeding is {word} "
                        "there. Say 'autobreed follow the park in {room}' to hand "
                        "it back.", room=name, word=word)
        if own:
            return _say("autobreed_room_status_own_off",
                        "{room} has its own answer: auto-breeding is {word} "
                        "there. Say 'autobreed follow the park in {room}' to hand "
                        "it back.", room=name, word=word)
        if effective:
            return _say("autobreed_room_status_inherited_on",
                        "{room} follows the park, so auto-breeding is {word} "
                        "there. Say 'autobreed off in {room}' to give it its own "
                        "answer.", room=name, word=word)
        return _say("autobreed_room_status_inherited_off",
                    "{room} follows the park, so auto-breeding is {word} "
                    "there. Say 'autobreed on in {room}' to give it its own "
                    "answer.", room=name, word=word)
    extra = _autobreed_exceptions_line(state)
    if state.get("auto_breeding", False):
        line = _say("autobreed_status_on",
                    "Auto-breeding is ON — pairs will have babies on their "
                    "own over time, even while you're away. Say 'autobreed "
                    "off' to stop that.")
    else:
        line = _say("autobreed_status_off",
                    "Auto-breeding is OFF — nobody will have babies unless you "
                    "say 'breed <room>'. Say 'autobreed on' if you'd like them to.")
    return (line + " " + extra).strip() if extra else line


def autobreed(save_path, on, room=None):
    """Turn auto-breeding on or off — for the whole park, or for one room.

    With a room, `on` may also be None, meaning "stop having your own answer
    and follow the park again"."""
    state = _load(save_path)
    if room is not None:
        effective = tff_engine.set_room_auto_breeding(state, room, on)
        _save(state)
        name = room.get("name", "that room")
        if on is None:
            return _say("autobreed_room_follow",
                        "{room} follows the park again — auto-breeding is "
                        "{word} there.", room=name,
                        word="ON" if effective else "OFF")
        if on:
            return _say("autobreed_room_on",
                        "Auto-breeding is ON in {room} — its pairs will have "
                        "babies on their own, whatever the rest of the park "
                        "is doing.", room=name)
        return _say("autobreed_room_off",
                    "Auto-breeding is OFF in {room} — nothing there will "
                    "breed unless you say 'breed {room}'. The rest of the "
                    "park is unaffected.", room=name)
    tff_engine.set_auto_breeding(state, on)
    _save(state)
    extra = _autobreed_exceptions_line(state)
    if on:
        line = _say("autobreed_park_on",
                    "Auto-breeding is ON - bonded pairs will have babies on "
                    "their own over time, even between your visits.")
    else:
        line = _say("autobreed_park_off",
                    "Auto-breeding is OFF - pairs will only breed when you "
                    "say 'breed <room>'.")
    return (line + " " + extra).strip() if extra else line


def _autobreed_parse(state, rest):
    """Read 'autobreed [<room>] [on|off|follow the park]'.

    Returns (room_or_None, verdict) where verdict is True (on), False (off),
    None (follow the park again) or the string 'status' for "just tell me".

    The room is found by looking for any of the park's actual room names in
    the text, longest first so 'the mouse house' isn't claimed by a room
    called 'House'. Matching against the save rather than a pattern means
    this needs no word list of its own and works for whatever anyone named
    their rooms.

    A room named with no on/off word REPORTS rather than switching. The old
    parser read "anything that isn't an off-word" as ON, so 'autobreed the
    mouse house' would silently turn it on when the person was plainly asking
    a question -- the same dead end that made a bare 'autobreed' answer worth
    having in the first place.
    """
    text = " ".join((rest or "").lower().split())
    room, best_key = None, ""
    for r in (state.get("rooms") or []):
        name = " ".join((r.get("name") or "").lower().split())
        # A leading article is optional on both sides. A room called "the
        # mouse house" must answer to 'mouse house' -- it said "there's no
        # room called 'mouse house'" while listing "the mouse house" as one of
        # the rooms you could name, which is the game arguing with itself.
        for key in (name, _strip_lead(name, ("the", "a", "an")).strip()):
            if key and key in text and len(key) > len(best_key):
                room, best_key = r, key
    if best_key:
        text = " ".join(text.replace(best_key, " ", 1).split())
    # Whole words, never substrings. 'on' lives inside 'moon' and 'no' inside
    # 'nothing', so a substring test on a room name we failed to match would
    # read 'autobreed the moon pool' as "switch the entire park on".
    ordered = [w.strip(".,!?'\"") for w in text.split()]
    words = {w for w in ordered if w}
    follow = words & {"follow", "follows", "default", "inherit", "clear", "park"}
    off = words & {"off", "stop", "disable", "no", "none"}
    on = words & {"on", "yes", "enable", "start"}
    filler = {"the", "a", "an", "in", "for", "to", "of", "and", "room", "again",
              "please", "back", "it", "its", "this", "that"}
    accounted = follow | off | on | filler
    # In the order they typed it. A set here quietly alphabetises, so a
    # mistyped 'mose house' came back as "there's no room called 'house mose'"
    # -- which reads as the game garbling you on top of not finding it.
    leftover = [w for w in ordered if w and w not in accounted]
    # Something we couldn't account for, and no room matched: almost certainly
    # a mistyped room name. Say so rather than quietly doing it park-wide --
    # switching the whole park because a name was misspelled is the worst
    # place this could land.
    if room is None and leftover:
        return "unknown", " ".join(leftover)
    if follow:
        return room, (None if room is not None else "status")
    if off:
        return room, False
    if on:
        return room, True
    return room, "status"
