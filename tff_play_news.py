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
`_departure_note`, `_remembered_count`, all from `_command_body`), which is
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
import tff_play_core
from tff_play_turn import _load, _save
from tff_play_where import *         # noqa: F401,F403
import tff_play_where
from tff_play_who import *           # noqa: F401,F403
import tff_play_who
from tff_play_describe import *      # noqa: F401,F403
import tff_play_describe
from tff_play_looking import *       # noqa: F401,F403
import tff_play_looking

# `format_announcement` is reached through `tff_announcements`, which DEFINES
# it -- not through `tff_engine`, which merely re-exports it by importing it.
# Both resolve to the same object today; only one of them says where it lives.
#
# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import load_state`. A bound import takes a private copy at
# import time, so anything that later swaps the engine's function is invisible
# here and this module quietly calls the old one.

__all__ = [
    "_away_report", "_park_news", "_departure_note", "_drop_news",
    "_remembered_count", "_need_feed_lines", "_life_feed_lines",
    "_den_feed_lines", "_meter_feed_lines", "_autobreed_feed_lines",
    "_litter_word", "_cap_names", "_join_names",
    "NEWS_SEP", "_NEWS_KEYS", "_AWAY_REPORT_MIN_SECONDS",
    "_sanctuary_count", "_sanctuary_note", "_expecting_no_room_lines",
]


# _FEED_NAME_CAP moved down into tff_play_core on 2026-09-01: the room view
# wants the same cap now that a room can keep things, and a cap two buckets
# share is neither one's own.


# Ten minutes. Long enough that you left the keyboard, short enough that a
# tea break still gets you the news.
_AWAY_REPORT_MIN_SECONDS = 600


_NEWS_KEYS = ("_offline_pairs", "_offline_births", "_offline_life_stages",
              "_offline_sanctuary", "_offline_den_home", "_offline_friends",
              "_offline_production", "_offline_dep_cleared",
              "_offline_breeding")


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


def _drop_news(pop):
    """Consume this turn's event keys without saying anything, and return ''.

    For a HOSTED park, where the feed has already said all of it. The keys
    still have to go: the engine writes them onto the state every turn, and a
    key nobody pops is a key that gets saved to the park and read again next
    turn, so silence has to mean cleared rather than skipped.
    """
    for key in _NEWS_KEYS:
        pop(key)
    return ""


def _remembered_count(save_path):
    """How many creatures are in the save's memorial right now (raw read, no
    time advance). 0 if the save doesn't exist yet or can't be read."""
    try:
        with open(save_path, encoding="utf-8") as f:
            return len(json.load(f).get("remembered", []))
    except (OSError, ValueError):
        return 0


def _sanctuary_count(save_path):
    """How many entries are in the save's sanctuary_log right now (raw read,
    no time advance). Same job as _remembered_count, same reason: read
    before the command runs so the caller can diff after."""
    try:
        with open(save_path, encoding="utf-8") as f:
            return len(json.load(f).get("sanctuary_log", []))
    except (OSError, ValueError):
        return 0


def _sanctuary_note(save_path, before_count):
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
        state = _load(save_path)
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
            sid = cat.get("species", "cat")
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
                by_species[sid] = [n for n in tff_engine.species_needs(sid)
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
                    word = tff_engine.need_state_word(need, at)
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


def _life_feed_lines(pairs, stages, friendships=None):
    """The park's own life, as feed lines: pairs forming, and creatures
    crossing into elderhood, retirement, or deciding a room is home.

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

    if stages and len(stages) == 3:
        elders, retirees, settled = stages
        for group, one_key, many_key in (
            (elders, "creature_became_elder_one", "creature_became_elder_many"),
            (retirees, "creature_retired_one", "creature_retired_many"),
            (settled, "creature_settled_one", "creature_settled_many"),
        ):
            names = [n for n, _sp in (group or []) if n]
            if not names:
                continue
            if len(names) == 1:
                lines.append(tff_announcements.format_announcement(one_key, name=names[0]))
            else:
                lines.append(tff_announcements.format_announcement(
                    many_key, names=_cap_names(names)))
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


def _departure_note(save_path, before_count):
    """A warm one-line send-off for anyone who left for the wild since
    `before_count` -- the memorial is append-only, so entries past that index
    are this turn's departures. Aggregated (never a per-creature flood), and it
    points at 'look memorial' so the player learns they can see who's gone."""
    try:
        with open(save_path, encoding="utf-8") as f:
            rem = json.load(f).get("remembered", [])
    except (OSError, ValueError):
        return ""
    new = rem[before_count:]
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


def _park_news(state, pop):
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
    lines = []
    try:
        lines.extend(_life_feed_lines(pop("_offline_pairs") or [],
                                      pop("_offline_life_stages") or None,
                                      pop("_offline_friends") or []) or [])
    except Exception:                       # pragma: no cover
        pass
    # The den first among the rest: a young one who is ready to be welcomed
    # leaves for the wild if nobody does, so of everything here this is the one
    # line that is worth a turn's attention.
    try:
        den = pop("_offline_den_home")
        if den:
            lines.extend(_den_feed_lines(state, den) or [])
    except Exception:                       # pragma: no cover
        pass
    try:
        lines.extend(_meter_feed_lines(state) or [])
    except Exception:                       # pragma: no cover
        pass
    try:
        lines.extend(_need_feed_lines(state) or [])
    except Exception:                       # pragma: no cover
        pass
    # The keeper's own moments, from moments.txt. Last of the feed lines on
    # purpose: everything above is the park telling you something you may need
    # to act on, and a moment is the park being alive at you. Wrapped like its
    # neighbours so a moments file that somehow breaks costs you a line of
    # flavour and never a turn.
    try:
        lines.extend(tff_engine.moments_pass(state) or [])
    except Exception:                       # pragma: no cover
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
    # The park could not be read when it was opened, and load_state kept the
    # old file rather than throwing it away. Said HERE because this is where
    # a turn already says what happened while you were gone, and popped like
    # everything else here so it is said once and not on every turn after.
    _kept = pop("_unreadable_backup")
    if _kept:
        lines.append(_say(
            "save_was_unreadable",
            "I couldn't read your park when I opened it, so I've started a "
            "fresh one and kept the old file as {kept}. Say 'backups' to see "
            "what copies you have, or 'bring back' to put one back.", kept=_kept))
    # Everything else this turn computed and nobody is saying yet. Popped, not
    # left: an unread key is re-read on the next turn and said twice.
    for _k in ("_offline_births", "_offline_sanctuary",
               "_offline_dep_cleared", "_offline_breeding"):
        pop(_k)
    # One per line, and NO trailing one: the caller already puts a blank line
    # between the news and your reply, and a third newline reads as a gap
    # that something was meant to fill.
    lines = [ln for ln in lines if ln]
    return NEWS_SEP.join(lines) if lines else ""


def _away_report(state, speak=True):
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
        return _park_news(state, pop) if speak else _drop_news(pop)

    if not speak:
        return _drop_news(pop)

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

    # Births placed while away -- process_expecting's records.
    births = pop("_offline_births") or []
    # Auto-breeding's own catch-up delivers babies too, and its results were
    # popped and discarded further down as "not news". They are the same news:
    # `_offline_births` is a FINAL sweep whose own comment says that when
    # auto-breeding is on it "usually finds nothing", because the catch-up loop
    # already matured those records. So with auto-breeding on, litters born
    # while you were away were reported by nobody -- you came back to a fuller
    # park and no line about it.
    #
    # Folded into the same line rather than given one of its own: a birth is a
    # birth however it was started, and two lines for one event is how a report
    # meant to be heard turns into a wall. Deduped by baby id, since a record
    # can legitimately be reached by both passes.
    breeding = pop("_offline_breeding") or []
    if isinstance(breeding, (list, tuple)) and len(breeding) == 2:
        room_births = breeding[0] or []
        if isinstance(room_births, list):
            births = list(births) + [r for r in room_births
                                     if isinstance(r, dict)]
    if births:
        _names, _seen = [], set()
        for rec in births:
            if isinstance(rec, dict):
                for baby in (rec.get("babies") or []):
                    if not isinstance(baby, dict) or not baby.get("name"):
                        continue
                    key = baby.get("id") or (baby["name"], id(baby))
                    if key in _seen:
                        continue
                    _seen.add(key)
                    _names.append(baby["name"])
        if _names:
            lines.append(_say(
                "away_births",
                "While you were away, {n} {word} born: {names}.",
                n=len(_names), word=("baby was" if len(_names) == 1
                                     else "babies were"),
                names=_cap_and_tally(_names, "baby")))

    # Life stages -- (new_elders, new_retirees, new_settled), each (name, species)
    stages = pop("_offline_life_stages") or []
    if len(stages) == 3:
        elders, retirees, settled = stages
        for group, one_key, one_dflt, many_key, many_dflt, noun in (
            (elders, "creature_became_elder_offline_one",
             "While you were away, {name} became an elder.",
             "creature_became_elder_offline_many",
             "While you were away, some became elders: {names}.", "elder"),
            (retirees, "creature_retired_offline_one",
             "While you were away, {name} retired from breeding.",
             "creature_retired_offline_many",
             "While you were away, some retired from breeding: {names}.",
             "one"),
            (settled, "creature_settled_offline_one",
             "While you were away, {name} decided this is home.",
             "creature_settled_offline_many",
             "While you were away, some decided this is home: {names}.",
             "one"),
        ):
            names = [n for n, _sp in (group or []) if n]
            if not names:
                continue
            if len(names) == 1:
                lines.append(_say(one_key, one_dflt, name=names[0]))
            else:
                lines.append(_say(many_key, many_dflt,
                                  names=_cap_and_tally(names, noun)))

    # Emigration / sanctuary -- (emigrants, sanctuary_arrivals), each a list
    # of (name, species_id) tuples -- see wild_emigration_pass. This used to
    # read `isinstance(n, str)` against those tuples, which is never true,
    # so wild_names was always empty and this whole block silently said
    # nothing -- invisible until 2026-09-02 because the chance that fed it
    # was ALSO always zeroed at the call site (see apply_elapsed_time).
    # Fixed together: real names extracted, and the village half (which
    # wasn't even attempted before) now reported too.
    sanct = pop("_offline_sanctuary") or []
    if len(sanct) == 2:
        to_wild, to_village = sanct
        wild_names = [t[0] for t in (to_wild or [])
                      if isinstance(t, (list, tuple)) and t]
        if wild_names:
            if len(wild_names) == 1:
                lines.append(_say(
                    "wild_emigration_offline_one",
                    "While you were away, {name} went to live in the wild.",
                    name=wild_names[0]))
            else:
                lines.append(_say(
                    "wild_emigration_offline_many",
                    "While you were away, some went to live in the wild: "
                    "{names}.",
                    names=_cap_and_tally(wild_names, "one")))
        # The village half is deliberately NOT reported here. This branch
        # only runs on a genuine long absence (see the threshold above);
        # ordinary continuous play falls through to _park_news instead,
        # which never saw this key at all. Reporting it only here would
        # mean a sanctuary arrival during ordinary play was never announced
        # -- exactly the original bug, just moved. It's reported once,
        # every turn either way, from sanctuary_log via _sanctuary_note
        # (mirrors how wild emigration already works through `remembered`
        # and _departure_note) -- see tff_play.py's dispatcher.

    # The den's overflow nursery -- who is now waiting, and who ran out of time.
    den = pop("_offline_den_home") or {}
    if isinstance(den, dict):
        ready = [c.get("name") for c in (den.get("young_ready") or [])
                 if isinstance(c, dict) and c.get("name")]
        if ready:
            lines.append(_say(
                "away_den_ready",
                "While you were away, {n} at {den_name} grew big enough to "
                "need a room: {names}.",
                n=len(ready), den_name=_den_name(state),
                names=_cap_and_tally(ready, "one")))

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
    for _quiet in ("_offline_friends", "_offline_dep_cleared"):
        pop(_quiet)

    if not lines:
        return ""
    return _say("away_header", "While you were away:") + "\n" + "\n".join(
        "  - " + ln.replace("While you were away, ", "").replace(
            "While you were away ", "") for ln in lines)
