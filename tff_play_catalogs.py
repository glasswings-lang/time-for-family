"""Catalogs -- the lists of what KINDS of thing exist.

WHAT KIND OF MARBLE THIS IS
---------------------------
Not what you have; what there IS. Every species the park knows, every kind of
room you could build, every kind of care meter, and the letter-by-letter
browser that keeps those lists readable when a park has invented forty of
something.

The distinction that draws the line: `list cats` rounds up YOUR cats and lives
with looking. `list species` says what a cat IS, alongside gryphons and
tribbles you have never adopted. One answers "who is here", the other "what is
possible" -- and only the second one has to stay readable as a modder adds to
it, which is why the capping and the letter-paging are in here and nowhere
else.

WHY THIS BUCKET WAS FOUND AT ALL
--------------------------------
By nearly losing one of its marbles. `_room_types_catalog` was drafted into
`tff_play_build` on 2026-08-31 -- it lists kinds of ROOM, so it looked like
building. Pulling it would have dragged `_CATALOG_MAX` across for one of that
constant's four users, which is exactly how a bucket ends up holding somebody
else's marbles. Taking it back out raised the real question -- what ARE the
other three? -- and the answer was a bucket nobody had named.

Then measured, off the bytecode, the way `dev/buckets_smoke.py` works:

    catalogs    238 lines    reaches up into tff_play:  0

**Zero, before any preparation at all** -- the cleanest of every bucket lifted
so far. And it halves the next one: `looking` reached up 14 times with the
catalogs still in `tff_play`, and 7 once they were out. The tangle was not in
the big thing; it was in what the big thing stood on.

`_CATALOG_MAX` came WITH the bucket rather than going down to
`tff_play_core`, because all four of its users are in here. It was never a
shared constant -- it was this bucket's own marble, sitting in a bucket that
did not exist yet, which is what made it look shared.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import tff_engine
# The content shelves, bound by NAME -- the SAME dicts every module holds, so a
# `reload` that refills them in place is visible here too. Binding a shelf is
# safe; REBINDING one with `=` is what this codebase forbids.
from tff_engine import ROOM_TYPES, SPECIES_DATA
from tff_play_core import *          # noqa: F401,F403
import tff_play_core

# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import get_room_recipe`. A bound import takes a private copy
# at import time, so anything that later swaps the engine's function is
# invisible here and this module quietly calls the old one.

__all__ = [
    "_CATALOG_MAX",
    "_loaded_species_list", "_species_blurb", "_species_census",
    "_species_roll_call", "_species_catalog", "_adoptable_catalog",
    "_room_types_catalog", "_meter_kinds_catalog",
]


# How many entries a catalog lists before it caps and says "…and N more". Keeps
# `list room types` / `list species` / `list meters` bounded when a player (or
# a fumbling fuzz test) has made a great many custom kinds.
_CATALOG_MAX = 25


def _loaded_species_list():
    """A comma list of every adoptable animal, for the 'I don't know that one'
    error paths. Capped so it can't become a wall as species multiply -- past
    the cap it shows the first batch and points at the browsable 'animals'
    list (which pages by letter). `_CATALOG_MAX` is defined below but resolved
    at call time, so referencing it here is fine."""
    names = sorted(_species_word(sid) for sid in SPECIES_DATA)
    if not names:
        return "(none loaded)"
    if len(names) > _CATALOG_MAX:
        return (", ".join(names[:_CATALOG_MAX])
                + _say("species_list_and_more",
                       ", and {n} more (say 'animals' to hear them all)",
                       n=len(names) - _CATALOG_MAX))
    return ", ".join(names)


def _species_blurb(word):
    """The species-level write-up for `word` ('glimmer' / 'glimmers'), or ""
    when there's no such animal. This is the MUD-style 'what IS this thing'
    read -- the shape of it, how it moves -- which nothing in the game could
    express before: room types have always carried a `description`, species
    had no equivalent, so a creature's whole appearance lived only in the
    per-individual lines drawn at random.

    Falls back to the per-individual pool when no blurb is written yet, so an
    older critter still says SOMETHING rather than nothing."""
    if not word:
        return ""
    # _resolve_species already handles ids, display names, the editable
    # nicknames ('bunny') and plurals ('glimmers'), so 'look at glimmers'
    # lands the same as 'look at glimmer'.
    sid = _resolve_species(word)
    if not sid:
        return ""
    data = SPECIES_DATA.get(sid) or {}
    spec = data.get("spec") or {}
    name = _species_word(sid)
    plural = _species_word_plural(sid)
    blurb = (spec.get("description") or "").strip()
    if not blurb:
        pool = [d for d in (data.get("descriptions") or []) if str(d).strip()]
        if pool:
            blurb = _say("species_no_blurb_but",
                         "No write-up for {kinds} yet, but one of them might "
                         "be described as: {example}.",
                         kinds=plural, example=str(pool[0]).strip())
        else:
            blurb = _say("species_no_blurb", "No write-up for {kinds} yet.",
                         kinds=plural)
    # The room type's NAME, not its id. The ids carry underscores --
    # "chinchilla_nook", "server_room" -- and this line is read aloud. Every
    # other place that shows a room type has always used the display name;
    # this one printed the raw key, on shipped species as much as made-up
    # ones, which is the same raw-internal-id wart that got two announcements
    # reworded already.
    where = [ROOM_TYPES.get(rid, {}).get("name", rid)
             for rid in (spec.get("compatible_room_types") or [])]
    lines = ["%s%s" % (name[:1].upper(), name[1:]), "", blurb]
    if where:
        lines.append("")
        lines.append(_say("species_lives_in", "They live in: {places}.",
                          places=_join_readable(sorted(where))))
    lines.append(_say("species_profile_footer",
                      "Say 'adopt {name}' to welcome a pair, or 'edit {name}' "
                      "to change how they're written.", name=name))
    return "\n".join(lines)


def _species_census(state):
    """{species_id: (count, [place names])} for every creature in the park --
    rooms, village, den. The 'what's already here', by kind."""
    present, locs = {}, {}
    def add(c, place):
        sid = c.get("species")
        if not sid:
            return
        present[sid] = present.get(sid, 0) + 1
        locs.setdefault(sid, [])
        if place not in locs[sid]:
            locs[sid].append(place)
    for room in state.get("rooms", []):
        for c in room.get("creatures", []):
            add(c, room.get("name", "a room"))
    for c in state.get("village", []):
        add(c, _village_name(state))
    for c in state.get("den", []):
        add(c, _den_name(state))
    return {sid: (present[sid], locs[sid]) for sid in present}


def _species_roll_call(creatures):
    """'2 brownies, 2 dogs' -- who lives somewhere, by kind, not by count.

    Pulled out of _rooms_overview on 2026-08-22 so the areas reply could say
    the same thing. It was inline there, and the areas reply grew its own
    bare-number version instead -- which is how one rule ends up living in two
    places that drift. The keeper, on the areas reply: *"you do need to be told
    what creatures are in a room, whether it's in an area or not."*

    Uses _species_word_plural where it can, so 'fish' doesn't become 'fishs' --
    the species JSON knows its own plural. Falls back to naive 'add s' only
    when the word isn't a real species id (defensive; every creature has one).

    Returns "" for nobody, so the caller picks its own word for empty.
    """
    counts = {}
    for c in creatures or []:
        w = _species_word(c.get("species", "creature"))
        counts[w] = counts.get(w, 0) + 1
    bits = []
    for w, n in counts.items():
        if n == 1:
            bits.append(f"{n} {w}")
            continue
        sid = None
        for s in SPECIES_DATA:
            if _species_word(s) == w:
                sid = s
                break
        bits.append(f"{n} {_species_word_plural(sid) if sid else w + 's'}")
    return ", ".join(bits)


def _species_catalog(state):
    """'list species' / 'what animals are there' -- the animals ALREADY in the
    park (by kind + where), then a calm one-line invitation of the others you
    could welcome. Deliberately NOT a checklist: no 'X of Y', no counts of what
    you're 'missing', no completion nudge -- an invitation, not an obligation."""
    census = _species_census(state)
    lines = []
    if census:
        lines.append(_say("species_catalog_title", "Animals in your park:"))
        for sid in sorted(census, key=_species_word):
            n, places = census[sid]
            word = _species_word_plural(sid) if n != 1 else _species_word(sid)
            lines.append("  " + _say(
                "species_catalog_row", "- {kind} — {n}, in {places}",
                kind=word, n=n, places=_join_readable(places)))
    else:
        lines.append(_say("species_catalog_none",
                          "No animals in your park yet."))
    others = [sid for sid in SPECIES_DATA if sid not in census]
    if others:
        ow = sorted(_species_word(s) for s in others)
        # Cap the invitation so a park with dozens of custom species can't turn
        # this into a wall (the fumbler found this).
        names = (_join_readable(ow) if len(ow) <= _CATALOG_MAX
                 else _join_readable(ow[:_CATALOG_MAX])
                 + _say("species_catalog_and_more", ", and {n} more",
                        n=len(ow) - _CATALOG_MAX))
        lines.append("")
        lines.append(_say(
            "species_catalog_others",
            "Others you could welcome, if you'd like: {names}. (Build them a "
            "home, then 'adopt <name>'.)", names=names))
    return "\n".join(lines)


def _adoptable_catalog(state, letter=None):
    """The animals you can welcome, browsable BY FIRST LETTER so the list stays
    readable no matter how many species exist. This is deliberately self-
    organising: a brand-new species just falls into its letter, with no category
    to tag or keep up to date.

    Bare -> one line per letter (A: ai / C: cat, chicken, chinchilla / ...),
    led by what you already keep so 'more of what I have' is right at the top.
    With a letter -> just that letter's animals. A screen reader takes the
    letter lines one at a time, and 'animals c' skips straight to what you want
    instead of hearing the whole roster."""
    words = sorted(_species_word(sid) for sid in SPECIES_DATA)
    if not words:
        return _say("catalog_no_animals",
                    "There are no animals to adopt yet.")
    if letter:
        L = letter[:1].lower()
        picks = [w for w in words if w[:1].lower() == L]
        if not picks:
            return _say("adoptable_none_with_letter",
                        "No animals start with '{letter}' yet. Say 'animals' "
                        "to hear them all.", letter=L.upper())
        return _say("adoptable_with_letter",
                    "Animals starting with {letter}: {names}. Welcome one "
                    "with 'adopt {first}'.", letter=L.upper(),
                    names=_join_readable(picks), first=picks[0])
    groups = {}
    for w in words:
        groups.setdefault(w[:1].upper(), []).append(w)
    lines = []
    census = _species_census(state)
    if census:
        kept = sorted(
            _species_word_plural(s) if census[s][0] != 1 else _species_word(s)
            for s in census)
        lines.append(_say("adoptable_already_keep", "You already keep: "
                          "{names}.", names=_join_readable(kept)))
    lines.append(_say("adoptable_title",
                      "{n} animals you can welcome — say 'adopt <name>', or "
                      "'animals c' for just one letter:", n=len(words)))
    for L in sorted(groups):
        lines.append("  " + _say("adoptable_row", "{letter}: {names}",
                                 letter=L, names=", ".join(groups[L])))
    return "\n".join(lines)


def _room_types_catalog(state):
    """'list room types' / 'what can I build' -- every KIND of room, who lives
    there, and what it costs to build one."""
    if not ROOM_TYPES:
        return _say("catalog_no_room_types",
                    "No room types are loaded.")
    tids = sorted(ROOM_TYPES, key=lambda t: ROOM_TYPES[t].get("name", t))
    lines = [_say("room_types_title", "Kinds of room you can build:")]
    for tid in tids[:_CATALOG_MAX]:
        spec = ROOM_TYPES[tid]
        house = tff_engine.room_type_compatible_species(tid)
        who = (_join_readable([_species_word(s) for s in house]) if house
               else _say("room_types_no_animals", "no animals yet"))
        cost = tff_engine.format_recipe(tff_engine.get_room_recipe(spec), type_spec=spec)
        lines.append("  " + _say("room_types_row",
                                 "- {name} — for {who} — needs {cost}",
                                 name=spec.get("name", tid), who=who,
                                 cost=cost))
    if len(tids) > _CATALOG_MAX:
        lines.append("  " + _say("catalog_and_more_kinds",
                                 "...and {n} more kinds.",
                                 n=len(tids) - _CATALOG_MAX))
    lines.append("")
    lines.append(_say("room_types_build_hint",
                      "Build one with 'build <kind>' (dig for the "
                      "materials first)."))
    return "\n".join(lines)


def _meter_kinds_catalog(state):
    """'list meters' -- the meter KINDS each room type has (what you'd tend in
    each). The reference behind 'look meters' (which shows current levels)."""
    if not ROOM_TYPES:
        return _say("catalog_no_room_types",
                    "No room types are loaded.")
    tids = sorted(ROOM_TYPES, key=lambda t: ROOM_TYPES[t].get("name", t))
    lines, any_m, shown = [_say("meter_kinds_title",
                                "Care meters, by kind of room:")], False, 0
    for tid in tids:
        spec = ROOM_TYPES[tid]
        labels = [m.get("label", m.get("key", "")) for m in spec.get("meters", [])]
        if labels:
            any_m = True
            shown += 1
            if shown <= _CATALOG_MAX:
                lines.append("  " + _say(
                    "meter_kinds_row", "- {name} rooms: {labels}",
                    name=spec.get("name", tid), labels=", ".join(labels)))
    if not any_m:
        return _say("catalog_no_meters",
                    "No care meters are defined on any room type.")
    if shown > _CATALOG_MAX:
        lines.append("  " + _say("catalog_and_more_kinds",
                                 "...and {n} more kinds.",
                                 n=shown - _CATALOG_MAX))
    return "\n".join(lines)
