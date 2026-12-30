"""The news -- what the park tells you happened while you were away.

WHAT KIND OF MARBLE THIS IS
---------------------------
Time passes whether or not anybody is typing, so the first thing a returning
player needs is an account of it: who paired, who was born, who grew up, who
went to the wild, which meters ran down, what the den is holding. Each strand
has its own feed-line builder; `_park_news` assembles them and `_away_report`
decides whether enough time has passed to be worth saying anything at all.

WHY THIS IS A BUCKET AND NOT RESIDUE
------------------------------------
Because it was measured, and "residue" turned out to be a guess nobody had
checked. After the seven buckets of 2026-08-31 came out, what was left in
`tff_play` was described in this project's own notes as the dispatcher plus
odds and ends. Measured, the odds and ends contained this: **13 functions, 614
lines, reaching up into `tff_play` exactly ZERO times** -- larger than three of
the buckets lifted that day and cleaner than any of them was to start with.

Only the dispatcher calls into it from outside (`_away_report`,
`_departure_note`, all from `_command_body`), which is
downward and exactly what a dispatcher is for.

THE RULE IN HERE THAT IS EASY TO BREAK
---------------------------------------
**Aggregate, never one line per creature.** Every builder in here takes a LIST
and produces one sentence. That is not a style preference: per-creature
announcements at scale flood NVDA's UIA queue and freeze the screen reader,
which is the same cascade as AppendText-per-chunk. `_cap_names` and
`_FEED_NAME_CAP` are what keep a busy park's news to a readable line instead of
a wall. See CLAUDE.md, "Aggregated NVDA announcements".

WHAT TRAVELS AND WHAT WATCHES
------------------------------
`NEWS_SEP` is read by `tff_play_authoring` and `_FEED_NAME_CAP` by
`tff_server`, both through `tff_play`'s namespace. Both are read-only there and
neither is ever rebound, so the star-import hands them the same values. If
either ever needs to CHANGE at runtime, it must not be reassigned in two
places -- that is the shelf-fork this codebase forbids.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import json
import time

import tff_announcements
import tff_engine
# The content shelves, bound by NAME -- the SAME dicts every module holds, so a
# `reload` that refills them in place is visible here too. Binding a shelf is
# safe; REBINDING one with `=` is what this codebase forbids.
from tff_engine import ROOM_TYPES, SETTINGS, SPECIES_DATA
from tff_play_core import *          # noqa: F401,F403
from tff_play_turn import _load, _save
from tff_play_where import *         # noqa: F401,F403
from tff_play_who import *           # noqa: F401,F403
from tff_play_describe import *      # noqa: F401,F403
from tff_play_looking import *       # noqa: F401,F403

# `format_announcement` is reached through `tff_announcements`, which DEFINES
# it -- not through `tff_engine`, which merely re-exports it by importing it.
# Both resolve to the same object today; only one of them says where it lives.
#
# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import load_state`. A bound import takes a private copy at
# import time, so anything that later swaps the engine's function is invisible
# here and this module quietly calls the old one.

__all__ = [
    "_away_report", "_park_news", "_departure_note", "FOR_THE_FEED",
    "_snapshot_details", "_format_arrivals", "_save_trouble", "_babies_born",
    "_laid_lines", "_twin_lines",
    "_need_feed_lines", "_life_feed_lines", "_stage_lines",
    "_den_feed_lines", "_meter_feed_lines", "_autobreed_feed_lines",
    "_litter_word", "_cap_names", "_join_names",
    "NEWS_SEP", "_AWAY_REPORT_MIN_SECONDS",
    "_sanctuary_note", "_expecting_no_room_lines",
]


# _FEED_NAME_CAP moved down into tff_play_core on 2026-09-01: the room view
# wants the same cap now that a room can keep things, and a cap two buckets
# share is neither one's own.


# Ten minutes. Long enough that you left the keyboard, short enough that a
# tea break still gets you the news.
_AWAY_REPORT_MIN_SECONDS = 600


# What a shared park's feed is owed from the command just run. A command moves
# time along like the heartbeat does, and what happened in it used to be thrown
# away on the belief that the heartbeat would say it. It never could.
FOR_THE_FEED = []


# These arrive unasked, beside the answer to something you did ask, and NVDA
# runs a paragraph of near-identical sentences together into one blur.
NEWS_SEP = "\n"


def _cap_names(names):
    """Names for a feed line, capped and tallied. A line that names all forty
    is the wall of text the roll-call cap exists to stop, arriving unasked and
    read aloud."""
    names = [n for n in names if n]
    if len(names) <= _FEED_NAME_CAP:
        return _join_names(names)
    # Commas only for the named ones -- _join_names would put an 'and' before
    # the last, and "A, B, C, and D and 2 more" is a sentence nobody can hear.
    rest = len(names) - _FEED_NAME_CAP
    return "%s and %d more" % (", ".join(names[:_FEED_NAME_CAP]), rest)


def _join_names(names):
    names = [n for n in names if n]
    if len(names) <= 1:
        return names[0] if names else ""
    if len(names) == 2:
        return "%s and %s" % (names[0], names[1])
    return "%s, and %s" % (", ".join(names[:-1]), names[-1])


def _litter_word(rec):
    """What this species calls a litter ('litter', 'clutch', 'shimmer'), or
    the plain word when the species doesn't say."""
    try:
        spec = SPECIES_DATA.get(rec.get("species", ""), {}).get("spec", {})
        return spec.get("litter_label") or "litter"
    except Exception:
        return "litter"


def _sanctuary_note(save_path, before_count, state=None):
    """A disabled retiree's arrival at the village, said every single turn
    it happens -- never gated behind "were you away long enough", the trap
    _departure_note's own history already warns about. sanctuary_log is
    append-only (see tff_engine.sanctuary_entry), so anything past
    before_count is new since this command started.

    Reads the LIVE, in-command state through `_load` rather than a fresh
    disk read (unlike _departure_note's own before/after reads). It has to:
    a read-only command like `look` defers its write until the command
    finishes (see tff_play_turn._save_later), which lands AFTER this note is
    built. A raw re-read here would see yesterday's file and silently miss
    the exact turn it happened on -- the original bug, moved one layer down
    instead of fixed. `_load` inside an active command returns the shared,
    already-ticked object, not a disk round-trip.
    """
    try:
        state = state or _load(save_path)
    except Exception:
        return ""
    log = state.get("sanctuary_log", [])
    new = log[before_count:]
    if not new:
        return ""
    village_name = state.get("village_name", "Village")
    names = [e.get("name", "one") for e in new]
    if len(names) == 1:
        return _say("sanctuary_arrival_one",
                    "{name} has retired to {village_name} for good.",
                    name=names[0], village_name=village_name)
    return _say("sanctuary_arrival_many",
                "Some have retired to {village_name} for good: {names}.",
                names=_cap_and_tally(names, "one"), village_name=village_name)


def _need_feed_lines(state):
    """Animals whose species-declared needs have just slipped low, as feed
    lines. The twin of _meter_feed_lines, one layer in.

    A room's meters were watched; an ANIMAL's needs were not, so a need could
    drain the whole way to empty and the park never mentioned it -- you would
    only find out by looking at each animal, one at a time. The keeper, on being
    asked whether saying so would nag: *"it's not a nag if you don't know."*

    Said in the SPECIES' OWN WORDS, which is the whole point of needs.txt
    carrying them: "Juniper is looking for the light", not "cat need low".
    Grouped by the word rather than by the need, so everyone the park would
    describe the same way is named in one line.

    **Training is skipped entirely.** A track that only goes up has no "low" to
    report; it starts at nothing and stays there until you teach somebody, and
    a park telling you daily that nobody has learned to sit yet is the nag this
    isn't.

    One-shot per creature+need, remembered on the creature so a restart doesn't
    start it over, and re-armed only when the need genuinely climbs back out of
    the low band -- so topping one up a little doesn't buy you a second telling.

    Room creatures only, matching where needs decay at all: the village is a
    sanctuary and the den a nursery, and being told about a need you cannot
    reach is the chore-you-can't-do this feature exists to avoid.

    Linear in the animals, not in animals x needs x rooms: species' needs are
    looked up once per species, not once per creature (the breeding_scale
    lesson -- a park of 3,044 makes that difference the whole cost).
    """
    low_bands = ("call a low one", "call an empty one")
    by_word, marks = {}, 0
    by_species = {}
    for room in state.get("rooms", []):
        for cat in room.get("creatures", []):
            sid = cat.get("species", "cat"), tff_engine.stage_of(cat)["key"]
            if sid not in by_species:
                # Petting is excluded from the UNSOLICITED notice, and only
                # from this one. The park has told you about low affection
                # since long before needs existed -- 'could use some
                # attention', at ATTENTION_BELOW, in the room glance and the
                # rooms overview. Letting it through here says the same thing
                # twice in two different shapes on the same turn, which is the
                # NVDA double-announce CLAUDE.md warns about rather than a
                # second helping of information.
                #
                # This is NOT petting going back to being a special case: it
                # is still a need in the list, still decays through the shared
                # loop, still tended by the same verb, still shown in the
                # detail view and still answered by `needs`. What is special
                # is that it already HAS a notice, and nothing else does.
                by_species[sid] = [n for n in tff_engine.needs_of(cat)
                                   if n.get("decay_seconds")
                                   and n.get("key") != tff_engine.AFFECTION_NEED]
            needs = by_species[sid]
            if not needs:
                continue
            noticed = cat.get("needs_low_noticed")
            if not isinstance(noticed, dict):
                noticed = {}
            for need in needs:
                key = need.get("key")
                at = tff_engine.creature_need_value(cat, need)
                is_low = tff_engine.need_level_key(need, at) in low_bands
                if is_low and not noticed.get(key):
                    noticed[key] = True
                    marks += 1
                    word = tff_engine.need_phrase(need, at)
                    by_word.setdefault(word, []).append(cat.get("name", "one"))
                elif not is_low and noticed.get(key):
                    noticed.pop(key, None)  # climbed back out -- may speak again
                    marks += 1
            if marks:
                cat["needs_low_noticed"] = noticed

    lines = []
    for word, names in by_word.items():
        if len(names) == 1:
            lines.append(tff_announcements.format_announcement("need_low_one",
                                             name=names[0], word=word))
        else:
            lines.append(tff_announcements.format_announcement("need_low_many",
                                             names=_cap_names(names), word=word))
    return [l for l in lines if l]


def _stage_lines(news):
    """Who has gone into a new stage, as tff_engine.grow_everybody tells it:
    one line for everybody who went the same way, however many there are, and
    every stage they went through in order. Then anybody new, where somebody's
    life came round to its beginning."""
    ways, anew = {}, []
    for name, path, was in news if isinstance(news, list) else []:
        if was:
            anew.append(_say("stage_after", "{name}, after {was}", name=name,
                             was=was))
        else:
            ways.setdefault(tuple(path), []).append(name)
    said = _say("word_to", " to ")
    return [_say("stage_moved", "{names} went from {path}.",
                 names=_cap_and_tally(names, "one"), path=said.join(path))
            for path, names in ways.items()] + ([_say(
                "stage_anew", "Somebody new, where a life came to its end: "
                "{names}.", names=_cap_and_tally(anew, "one"))] if anew else [])


def _life_feed_lines(pairs, stages, friendships=None, settled=None):
    """The park's own life, as feed lines: pairs forming, and creatures going
    into a new stage, or deciding a room is home.

    Every one of these was already computed on each beat and thrown away. The
    wording comes from announcements.txt keys that have been registered and
    unreachable since the old window was retired -- `pair_formed_one` and its
    five siblings -- so this gives them a way to be said rather than inventing
    new ones.

    ONE line per kind of event, however many creatures it covers. A line each
    is what floods a screen reader, and these arrive unasked."""
    lines = []

    if pairs:
        if len(pairs) == 1:
            a, b, room = pairs[0]
            lines.append(tff_announcements.format_announcement(
                "pair_formed_one",
                cat_a_name=a.get("name", "one"),
                cat_b_name=b.get("name", "another"),
                room_name=room))
        else:
            lines.append(tff_announcements.format_announcement(
                "pair_formed_many",
                pair_descriptions=_cap_names(
                    ["%s and %s" % (a.get("name", "one"), b.get("name", "another"))
                     for a, b, _r in pairs])))

    # Friendship: the quieter thing, and the commoner one. Two creatures who
    # simply live together, any age, any sex. Computed on every beat since it
    # was written and never once spoken.
    if friendships:
        if len(friendships) == 1:
            a, b, room = friendships[0]
            lines.append(tff_announcements.format_announcement(
                "friendship_formed_one",
                cat_a_name=a, cat_b_name=b, room_name=room))
        else:
            lines.append(tff_announcements.format_announcement(
                "friendship_formed_many",
                friend_descriptions=_cap_names(
                    ["%s and %s" % (a, b) for a, b, _r in friendships])))

    lines += _stage_lines(stages)
    names = [n for n, _sp in settled or [] if n]
    if len(names) == 1:
        lines.append(tff_announcements.format_announcement(
            "creature_settled_one", name=names[0]))
    elif names:
        lines.append(tff_announcements.format_announcement(
            "creature_settled_many", names=_cap_names(names)))
    return [l for l in lines if l]


def _den_feed_lines(state, result):
    """Turn a den_homecoming_pass result into warm feed lines using the game's
    own announcement wording, so what NVDA hears on the console matches what the
    desktop speaks. Parents commuting home stay silent (same as the desktop);
    the cozy beat is the young growing up, not the parents' commute."""
    den_name = state.get("den_name", "the den")
    village_name = state.get("village_name", "Village")
    lines = []

    def _introduce(names):
        """Names -> one introduction per line, so a little one arrives as
        somebody rather than as a word. The colouring, sex and personality
        line were all rolled the moment the creature existed; this feed only
        ever printed the name, which is the least of what it knew."""
        try:
            by_name = {c.get("name"): c for c in _all_creatures(state)}
        except Exception:
            return _join_names(names)
        lines = []
        for n in names:
            cat = by_name.get(n)
            try:
                lines.append(_meet_line(cat) if cat else n)
            except Exception:
                lines.append(n)
        if not any(l != n for l, n in zip(lines, names)):
            return _join_names(names)       # nothing extra known; stay terse
        # Trailing full stop dropped: each personality line already ends in
        # one, and the template supplies the sentence break after the list.
        body = chr(10).join("  - " + l.rstrip() for l in lines)
        return chr(10) + body.rstrip(".")

    def emit(bucket, one_key, many_key):
        items = result.get(bucket, [])
        if not items:
            return
        if len(items) == 1:
            name, species = items[0]
            s = tff_announcements.format_announcement(
                one_key, name=name, species_word=_species_word(species),
                den_name=den_name, village_name=village_name)
        else:
            s = tff_announcements.format_announcement(
                many_key, den_name=den_name, village_name=village_name,
                names=_introduce([n for n, _ in items]))
        if s:
            lines.append(s)

    emit("young_ready", "den_young_ready_one", "den_young_ready_many")
    emit("young_to_wild", "den_young_to_wild_one", "den_young_to_wild_many")
    emit("young_to_village", "den_young_to_village_one", "den_young_to_village_many")
    return lines


def _meter_feed_lines(state):
    """Rooms whose care has just slipped into 'getting low', as feed lines.

    Nothing anywhere noticed this. The words (`meter_low_one` / `_many`) and
    even the sound cue survived the old window's retirement; the watcher that
    fired them did not, so meters ran down in silence and the first anyone knew
    was a room that wouldn't breed.

    The threshold is the band the game ALREADY calls low (_meter_word), not a
    number of its own. A separate setting could drift from the word, and then
    the park would announce "getting low" about a meter it describes as fine.

    One-shot per room+meter, remembered on the room itself so a restart doesn't
    start the nagging again, and re-armed only when the meter genuinely
    recovers. Without that this fires every five seconds forever."""
    # The BANDS, not the words for them. _meter_word returns whatever
    # meters.txt says, and that file is the player's -- comparing against the
    # English we shipped meant renaming "getting low" silently switched this
    # whole notice off. Compare the key, print the word.
    low_bands = ("call a low one", "call an empty one")
    names, marks = [], 0
    for room in state.get("rooms", []):
        noticed = room.get("meters_low_noticed")
        if not isinstance(noticed, dict):
            noticed = {}
        for key, value in (room.get("meters") or {}).items():
            try:
                is_low = _meter_level_key(float(value)) in low_bands
            except (TypeError, ValueError):
                continue
            if is_low and not noticed.get(key):
                noticed[key] = True
                marks += 1
                names.append((_meter_label(room.get("type", "indoor"), key),
                              room.get("name", "a room")))
            elif not is_low and noticed.get(key):
                noticed.pop(key, None)      # recovered -- may speak again
                marks += 1
        if marks:
            room["meters_low_noticed"] = noticed

    if not names:
        return []
    if len(names) == 1:
        meter, room_name = names[0]
        return [tff_announcements.format_announcement("meter_low_one",
                                      meter=meter, room_name=room_name)]
    return [tff_announcements.format_announcement(
        "meter_low_many",
        summary=_cap_names(["%s in %s" % (m, r) for m, r in names]))]


def _expecting_no_room_lines(state, newly_warned):
    """Feed lines for expecting pairs whose babies just lost their room.

    `newly_warned` is tff_engine.check_expecting_room_space's return: expecting
    records that just flipped from "fine" to "nowhere for the baby to go".
    That function existed, fully built, with a docstring saying exactly this
    was its purpose -- and had zero callers anywhere. Fixed 2026-09-02, wired
    the same as elder production earlier the same night.

    Named by parent, same as _expecting_view already does (find_parents_of),
    not by the raw internal pair id the original announcement template used
    -- 'Pair p1103 is expecting' is not a sentence a keeper who can't read
    code should ever have to parse.
    """
    if not newly_warned:
        return []
    rooms_by_id = {r["id"]: r for r in state.get("rooms", [])}
    rows = []
    for rec in newly_warned:
        room = rooms_by_id.get(rec.get("room_id"))
        room_name = room.get("name", "a room") if room else "a room"
        species = rec.get("species", "cat")
        babies = rec.get("babies") or []
        who = ""
        if babies:
            mother, father = tff_engine.find_parents_of(state, babies[0])
            names = [c.get("name") for c in (mother, father)
                     if c and c.get("name")]
            if len(names) == 2:
                who = _join_readable(names)
        if not who:
            who = "a %s pair" % _species_word(species)
        gestation = ""
        try:
            due = rec.get("due_at")
            left = int(due - time.time()) if due else 0
            if left > 0:
                gestation = " in %s" % (
                    tff_engine.format_duration_human(left))
        except (TypeError, ValueError):
            gestation = ""
        rows.append({
            "who": who, "room_name": room_name,
            "species_word": _species_word(species),
            "litter_label": tff_engine.litter_label_for(rec),
            "gestation": gestation,
        })
    if len(rows) == 1:
        r = rows[0]
        return [tff_announcements.format_announcement(
            "expecting_no_room_one", **r)]
    summary = _cap_and_tally(
        ["%s in %s" % (r["who"], r["room_name"]) for r in rows], "one")
    return [tff_announcements.format_announcement(
        "expecting_no_room_many", summary=summary)]


def _autobreed_feed_lines(state, conceived, now):
    """Auto-breeding's own news, as feed lines: which pairs are expecting.

    Auto-breeding was the one pass on the beat whose results were still thrown
    away. It bred for real -- babies appeared -- and said nothing, so the only
    way to learn a litter was coming was to count the room. The words for it
    have been written, registered and documented the whole time
    (`auto_breed_conceived_one` / `_many`); they had never had a caller.

    ONE line however many pairs caught, the same rule as every other line here:
    these arrive unasked and are read aloud, so a line per pair is the flood
    the roll-call cap exists to stop.

    Deliberately NOT the `_offline_*` variants. Those belong to the catch-up
    pass, which is a different question -- "while you were away" is a claim
    about the reader's absence, and this beat has no idea whether anyone was
    watching. Saying it here would be guessing, in the reader's own voice.
    """
    if not conceived:
        return []

    def _litter(rec, room):
        sp = _species_word(rec.get("species", "cat"))
        n = len(rec.get("babies") or [])
        where = (room or {}).get("name", "a room")
        return "%s in %s%s" % (sp, where, " (%d on the way)" % n if n else "")

    if len(conceived) == 1:
        room, rec = conceived[0]
        due = rec.get("due_at")
        gestation = ""
        try:
            if due:
                gestation = tff_engine.format_duration_human(max(0, int(due - now)))
        except Exception:
            gestation = ""
        # No pair number: it is bookkeeping nobody can type, pet or move, and
        # a number where a name would go reads like a clipboard.
        return [tff_announcements.format_announcement(
            "auto_breed_conceived_one",
            room_name=(room or {}).get("name", "a room"),
            litter_label=_litter_word(rec),
            species_word_plural=_species_word(rec.get("species", "cat")),
            gestation=gestation)]

    return [tff_announcements.format_announcement(
        "auto_breed_conceived_many",
        summary=_cap_names([_litter(rec, room) for room, rec in conceived]))]


def _departure_note(save_path, before_count, state=None):
    """A warm one-line send-off for anyone who left for the wild since
    `before_count` -- the memorial is append-only, so entries past that index
    are this turn's departures. Aggregated (never a per-creature flood), and it
    points at 'look memorial' so the player learns they can see who's gone."""
    # The live park, for the reason _sanctuary_note gives: a `look` hasn't
    # written it yet, so read off the disk nobody had left.
    rem = (state or _load(save_path)).get("remembered", [])
    # One whose life came round again is told by _stage_lines, with who's there.
    new = [d for d in rem[before_count:] if d.get("reason") != "again"]
    if not new:
        return ""

    def names(ds):
        ns = [d.get("name", "one") for d in ds]
        if len(ns) > _ROLL_CALL_MAX:
            return _join_readable(ns[:2]) + _say("departure_and_others",
                                                 ", and {n} others",
                                                 n=len(ns) - 2)
        return _join_readable(ns)

    grown = [d for d in new if d.get("reason") == "grown"]
    others = [d for d in new if d.get("reason") != "grown"]
    parts = []
    if grown:
        parts.append(
            _say("departure_grown_one",
                 "{names} has grown up and set off into the wild to live.",
                 names=names(grown))
            if len(grown) == 1 else
            _say("departure_grown_many",
                 "{n} little ones have grown up and headed into the wild: "
                 "{names}.", n=len(grown), names=names(grown)))
    if others:
        parts.append(
            # The two keys below were stranded when the desktop window went:
            # registered, in every player's announcements.txt, and unreachable
            # -- for exactly this event. Reusing them clears two orphans and
            # avoids a third message meaning the same thing.
            _say("wild_emigration_one",
                 "{name} has gone to live in the wild.",
                 name=names(others))
            if len(others) == 1 else
            _say("wild_emigration_many",
                 "Some have gone to live in the wild: {names}.",
                 n=len(others), names=names(others)))
    return " ".join(parts) + _say(
        "departure_see_memorial",
        " (You can see everyone who's left with 'look memorial'.)")


def _snapshot_details(state):
    """{id: (name, what they are, where they live)} for everybody, so an arrival
    can be announced as WHO, WHAT, and WHERE -- not just a bare list of names."""
    places = [(r.get("name", "a room"), r.get("creatures", []))
              for r in state.get("rooms", [])]
    places += [("the village", state.get("village", [])),
               ("the den", state.get("den", []))]
    return {c.get("id"): (c.get("name", "a little one"),
                          _species_word(c.get("species", "")) + born_with(c),
                          where)
            for where, there in places for c in there}


def _format_arrivals(records):
    """Turn (name, species, where) tuples into a feed-ready phrase grouped by
    room: 'Pepper (cat) and Sage (cat) in Cozy Room; Rue (rabbit) in the den'.
    Says what each newcomer is and where they landed, keeping the names."""
    by_where = {}
    for name, species, where in records:
        by_where.setdefault(where, []).append(
            "%s (%s)" % (name, species))
    return "; ".join("%s in %s" % (_join_names(who), where)
                     for where, who in by_where.items())


def _babies_born(pop):
    """Everybody born since it was last said, once each. Auto-breeding's own
    catch-up delivers babies too: a birth is a birth however it was started."""
    breeding = pop("_offline_breeding") or ([],)
    return list({b.get("id") or b.get("name"): b
                 for rec in (pop("_offline_births") or []) + list(breeding[0])
                 for b in rec.get("babies") or [] if b.get("name")}.values())


def _twin_lines(born):
    """Whoever arrived together. The park has marked twins since it had them and
    never told anybody (the keeper asked, 29 Dec 2026)."""
    births = {}
    for baby in born:
        births.setdefault(tff_engine.one_birth(baby), []).append(baby["name"])
    words = {2: _say("word_twins", "twins"), 3: _say("word_triplets", "triplets"),
             4: _say("word_quadruplets", "quadruplets")}
    said = [_say("born_together", "{names} are {twins}", names=_join_names(names),
                 twins=words.get(len(names)) or _say(
                     "word_from_one_birth", "all {n} from one birth", n=len(names)))
            for names in births.values() if len(names) > 1]
    return [_say("born_together_news", "{who}.", who="; ".join(said[:4]) + (
        _say("born_together_more", "; and {n} more like them", n=len(said) - 4)
        if len(said) > 4 else ""))] if said else []


def _laid_lines(state, pop):
    """Who's been laid, or planted, since it was last said, and hasn't come out
    since: news of its own, because nobody has arrived yet."""
    still = [id(lot) for lot in tff_engine.tucked_away(state)]
    lots = [lot for lot in pop("_offline_laid") or [] if id(lot) in still]
    return [_say("tucked_news", "Something new. {what}",
                 what=_tucked_said(state, lots))] if lots else []


def _save_trouble(pop):
    """The park couldn't be read when it was opened: what was opened instead,
    said once, wherever this park says things."""
    kept, when = pop("_unreadable_backup"), pop("_copy_from")
    if not kept:
        return []
    if when:
        return [_say(
            "save_opened_a_copy",
            "I couldn't read your park when I opened it, so I've opened the "
            "newest good copy, from {when}. Anything after that is missing. I "
            "kept the one I couldn't read, as {kept}.", when=when, kept=kept)]
    return [_say(
        "save_was_unreadable",
        "I couldn't read your park when I opened it, so I've started a "
        "fresh one and kept the old file as {kept}. Say 'backups' to see "
        "what copies you have, or 'bring back' to put one back.", kept=kept)]


def _park_news(state, pop, who=""):
    """What the park did during an ordinary turn, or ''.

    The live twin of _away_report: same events, but worded as things that just
    happened rather than things you missed, because you were sitting right
    here. Built from the same six line-makers a hosted park's heartbeat posts
    to the feed, so the two never say it differently.

    Quiet by default. Every source is one-shot -- a pair forms once, a creature
    crosses into elderhood once, a meter is noticed as low once and re-arms
    only when it genuinely recovers -- so an ordinary turn adds nothing at all
    and this stays out of the way of the reply you asked for.
    """
    lines = _save_trouble(pop) + _laid_lines(state, pop)
    born = _babies_born(pop)
    twins = _twin_lines(born)
    if born:
        there = _snapshot_details(state)
        born = [there[b["id"]] for b in born if b.get("id") in there]
    if born:
        lines.append(tff_announcements.format_announcement(
            "world_voice_arrival", arrivals=_format_arrivals(born),
            names=", ".join(name for name, _, _ in born)))
    lines.extend(twins)
    lines.extend(_autobreed_feed_lines(
        state, pop("_offline_conceptions"), time.time()))
    # Each on its own: one that somehow breaks costs you its line, and never a
    # turn. The den first after the park's own life: a young one who is ready to
    # be welcomed leaves for the wild if nobody does, so of everything here it's
    # the one line that is worth a turn's attention. (Who set off is said by
    # _departure_note.) The keeper's own moments, from moments.txt, last:
    # everything above is the park telling you something you may need to act on,
    # and a moment is the park being alive at you.
    for told in (
            lambda: _life_feed_lines(pop("_offline_pairs") or [],
                                     pop("_offline_stages") or [],
                                     pop("_offline_friends") or [],
                                     pop("_offline_settled")),
            lambda: _den_feed_lines(state, dict(
                pop("_offline_den_home") or {}, young_to_wild=[])),
            lambda: _meter_feed_lines(state), lambda: _need_feed_lines(state),
            lambda: tff_engine.moments_pass(state, who)):
        try:
            lines.extend(told() or [])
        except Exception:                   # pragma: no cover
            pass
    # Elder production: computed, and its own docstring says it exists "so
    # the caller can build a single aggregated announcement" -- but no
    # caller ever did, live or hosted (tff_server.py's heartbeat computes
    # the identical pass and throws the result away too, unassigned). Fixed
    # 2026-09-02 in both places at once, using the summarize_production
    # helper that was already sitting there fully built for exactly this.
    produced = pop("_offline_production")
    if produced:
        summary = tff_engine.summarize_production(produced)
        if summary:
            lines.append(_say("elders_produced", "Elders produced: {summary}.",
                              summary=summary))
    lines.extend(_expecting_no_room_lines(
        state, pop("_offline_expecting_no_room")) or [])
    # Everything else this turn computed and nobody is saying yet. Popped, not
    # left: an unread key is re-read on the next turn and said twice.
    for _k in ("_offline_sanctuary", "_offline_dep_cleared", "_offline_nesting"):
        pop(_k)
    # One per line, and NO trailing one: the caller already puts a blank line
    # between the news and your reply, and a third newline reads as a gap
    # that something was meant to fill.
    lines = [ln for ln in lines if ln]
    return NEWS_SEP.join(lines) if lines else ""


def _away_report(state, who=""):
    """What happened while you weren't here, as one short block -- or ''.

    The engine has always worked this out. apply_elapsed_time runs every offline
    pass and stashes each result on the state ("caller can read
    state['_offline_production'] to surface what happened", says its own
    comment), and one of them notes that "the announcer pops the key". The
    announcer was the wxPython GUI's, and it went with the GUI. So since that
    retirement the game has computed a full account of your absence on every
    single launch and silently discarded it, while a hundred-odd "While you were
    away..." messages sat registered and unreachable.

        "So that's where the new updates went! I wondered why I didn't get
         updates when I launched the game"

    Bounded on purpose, and this is not a nicety. This park holds 2,151 in the
    village alone; a report that named every creature would be exactly the wall
    of text the roll-call cap exists to prevent, arriving at the worst possible
    moment -- the first thing spoken on opening the game. So every line names a
    couple and tallies the rest, and each POPS its key so a report is delivered
    once and never repeats on the next command.
    """
    lines = []

    def pop(key, default=None):
        return state.pop(key, default) if key in state else default

    # An absence, not a tick. Below this the park was simply running while you
    # read the last reply, and the things that happen in ten minutes are not
    # news you came back to.
    away = pop("_offline_elapsed", 0.0) or 0.0
    if away < _AWAY_REPORT_MIN_SECONDS:
        # Not an absence -- an ordinary turn. These used to be dropped on the
        # floor here, which is why a solo session was SILENT: play steadily and
        # the window is never ten minutes, so pairs formed, animals grew up and
        # the den's young came of age with nothing ever said. A hosted park
        # said all of it, every five seconds, in the feed. Same events, same
        # words, and only one of the two was allowed to speak them.
        return _park_news(state, pop, who)

    lines.extend(_save_trouble(pop) + _laid_lines(state, pop))
    # New pairs -- (cat_a, cat_b, room_name)
    pairs = pop("_offline_pairs") or []
    if pairs:
        if len(pairs) == 1:
            a, b, room = pairs[0]
            lines.append(_say(
                "pair_formed_offline_one",
                "While you were away, {cat_a_name} and {cat_b_name} became a "
                "pair in {room_name}.",
                cat_a_name=a.get("name", "one"), cat_b_name=b.get("name", "another"),
                room_name=room))
        else:
            lines.append(_say(
                "pair_formed_offline_many",
                "While you were away, new pairs formed: {pair_descriptions}.",
                pair_descriptions=_cap_and_tally(
                    ["%s and %s" % (a.get("name", "one"), b.get("name", "another"))
                     for a, b, _r in pairs], "pair")))

    # Born while away, and whoever started expecting.
    born = _babies_born(pop)
    if born:
        lines.append(_say(
            "away_births",
            "While you were away, {n} {word} born: {names}.",
            n=len(born), word=("baby was" if len(born) == 1
                               else "babies were"),
            names=_cap_and_tally([b["name"] + born_with(b) for b in born],
                                 "baby")))
        lines.extend(_twin_lines(born))
    lines.extend(_autobreed_feed_lines(
        state, pop("_offline_conceptions"), time.time()))

    grown = _stage_lines(pop("_offline_stages"))
    if grown:
        lines.append(_say("away_stages", "While you were away: {what}",
                          what=" ".join(grown)))
    names = [n for n, _sp in pop("_offline_settled") or [] if n]
    if len(names) == 1:
        lines.append(_say("creature_settled_offline_one",
                          "While you were away, {name} decided this is home.",
                          name=names[0]))
    elif names:
        lines.append(_say("creature_settled_offline_many",
                          "While you were away, some decided this is home: "
                          "{names}.", names=_cap_and_tally(names, "one")))

    # Who left for the wild, and who retired to the village, isn't reported
    # here: _departure_note and _sanctuary_note say it once, every turn.
    pop("_offline_sanctuary")

    # The den's overflow nursery -- who is now waiting for a room. This looked
    # for something the engine never sent and had never once been said, and it's
    # the one line here worth acting on.
    den = pop("_offline_den_home") or {}
    if isinstance(den, dict):
        lines.extend(_den_feed_lines(state, dict(den, young_to_wild=[])) or [])

    # Elder production, fixed 2026-09-02 alongside its live twin in
    # _park_news -- see that comment. "Shown by the inventory" never held
    # up: the item lands as a bare count indistinguishable from something
    # dug up, with nothing naming who made it, where, or when.
    produced = pop("_offline_production")
    if produced:
        summary = tff_engine.summarize_production(produced)
        if summary:
            lines.append(_say(
                "elders_produced_offline",
                "While you were away, elders produced: {summary}.",
                summary=summary))

    # check_expecting_room_space: same fix, same night. Reused as-is (not a
    # separate "_offline" wording) -- same as _meter_feed_lines/_need_feed_
    # lines are shared between this function and _park_news rather than
    # duplicated with "while you were away" bolted on.
    lines.extend(_expecting_no_room_lines(
        state, pop("_offline_expecting_no_room")) or [])

    # Keys we deliberately don't report on, popped so they can't pile up in
    # the save: friendships (quiet by design), cleared nursing tethers
    # (plumbing, not news).
    # `_offline_breeding` is no longer here: it carried the litters born while
    # you were away and was thrown out with the plumbing. It is popped and
    # reported alongside the other births, above.
    for _quiet in ("_offline_friends", "_offline_dep_cleared", "_offline_nesting"):
        pop(_quiet)

    if not lines:
        return ""
    return _say("away_header", "While you were away:") + "\n" + "\n".join(
        "  - " + ln.replace("While you were away, ", "").replace(
            "While you were away ", "") for ln in lines)
