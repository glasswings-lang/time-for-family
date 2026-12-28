"""Building rooms -- making them, growing them, and paying for it.

WHAT KIND OF MARBLE THIS IS
---------------------------
Turning materials into somewhere to live. `build` a new room from its recipe,
`expand` one that has filled up, `shrink` one back down, and the small machinery
that decides WHAT you spend when you say "using treasure" or "with acorns".

WHY THIS ONE CAME OUT FIRST, AND IT IS NOT BECAUSE IT IS SMALL
--------------------------------------------------------------
Measured 2026-08-31, before anything moved, by walking the call graph off the
bytecode the way `dev/buckets_smoke.py` does:

    building     609 lines    reaches up into tff_play:  2
    going        983 lines    reaches up into tff_play:  6
    looking    1,186 lines    reaches up into tff_play: 19

**Dependency is the ordering, not size** -- the lesson this project has now
learned twice and written down twice. Building reached up for exactly two
names, and both were word-file readers rather than verbs, which is the cheapest
shape a reach can have.

THE TWO READERS WENT DOWN, NOT ACROSS
-------------------------------------
`_load_amount_words` (how you say how many: "by 7" adds seven, "to 40" means
forty in total) and `_load_paying_words` ("using treasure", "with acorns") were
both wanted by `expand` -- and also by `_parse_count_suffix`, which is not
building. A reader more than one bucket wants belongs UNDERNEATH both of them,
so both moved into `tff_play_core`. Same test that sent eight helpers down when
`tff_play_who` came out; a marble two buckets need is not either bucket's.

WHAT DID NOT COME WITH IT
-------------------------
`_room_types_catalog` lists the KINDS of room you could build, and it looks
like it belongs here. It does not: it is a catalog, it shares `_CATALOG_MAX`
with `_species_catalog` and `_meter_kinds_catalog`, and catalogs are their own
kind of marble still to be sorted. Bringing it would have dragged that constant
across for one of its four users -- which is how a bucket ends up holding
somebody else's marbles again.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import re

import tff_engine
# The content shelves, bound by NAME -- the SAME dicts every module holds, so a
# `reload` that refills them in place is visible here too. Binding a shelf is
# safe; REBINDING one with `=` is what this codebase forbids.
from tff_engine import ROOM_TYPES, SETTINGS
from tff_play_core import *          # noqa: F401,F403
from tff_play_turn import _load, _save
from tff_play_name import _name_taken, clean_name
from tff_play_where import _set_pending, _here_kind, _here_room, _load_place_words
from tff_play_who import (_did_you_mean_room, _near_rooms, _peel_count, _read_one,
                          _resolve_room_type)

# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import expand_room_slots`. A bound import takes a private
# copy at import time, so anything that later swaps the engine's function is
# invisible here and this module quietly calls the old one.

__all__ = [
    "build", "expand", "shrink", "remove",
    "_parse_build", "_expand_with_collectible", "_expand_every_room",
    "_pick_collectible", "_collectible_choices", "_spent_summary",
    "_refund_slots",
]


def build(save_path, room_type, name="", who=""):
    """Build a new room of a given type (e.g. 'indoor', 'outdoor', 'aquatic',
    'aviary', 'glade'). Optionally pass a name for the room. Needs the right
    materials in your inventory -- if you're short, this tells you what's
    missing.

    Building is a PARK action -- you raise a new room out in the park (then 'go
    to' it to be with its creatures). From a room / village / den it redirects
    you to the park first."""
    state = _load(save_path)
    kind, _place = _here_kind(state, who)
    if kind != "park":
        return _say("build_not_in_park",
                    "Rooms are built out in the park. Say 'go to the park' "
                    "first, then build.")
    names = ", ".join(sorted(
        (s.get("name") or t) for t, s in ROOM_TYPES.items()))
    # Bare 'build' with no type -> ask WHICH KIND cleanly, the way 'adopt' asks
    # which animal, instead of the reads-as-an-error "There's no room type
    # called ''". (A keeper told to 'build it bigger' that just says "build"
    # lands here now.)
    if not (room_type or "").strip():
        return _say("build_which",
                    "Build which kind of room? You can build: {options}. "
                    "Try 'build indoor'.", options=names)
    # Declared: build takes a <kind of room>. (Converted 2026-08-18.)
    tid = _read_one("build", 0, room_type, state).value("roomtype")
    if tid is None:
        return _say("build_no_such_type",
                    "There's no room type called '{token}'. Available "
                    "types: {types}.", token=room_type, types=names)
    type_spec = ROOM_TYPES.get(tid, {})
    recipe = tff_engine.get_room_recipe(type_spec)
    missing = tff_engine.recipe_shortfall(state, recipe, type_spec=type_spec)
    if missing:
        _tn = type_spec.get('name', tid)
        return _say("build_failed_missing",
                    "Can't build {kind_phrase} yet - you {reason}. (Full "
                    "recipe: {recipe}.) Dig in the park to gather "
                    "materials.",
                    kind_phrase="%s %s" % (_an(_tn), _tn),
                    reason=tff_engine.format_shortfall(missing),
                    recipe=tff_engine.format_recipe(recipe, type_spec=type_spec))
    # The same rules a renamed room has: two rooms called Snug, and nothing
    # could tell which one you meant.
    name = clean_name(name)
    taken = name and _name_taken(state, name, kind="room")
    if taken:
        return taken
    # Treasure-gated types (the Glade) need a treasure picked: the kind there's
    # most of, never the only one of something -- and it's said, below.
    treasure_name, treasures = None, _collectible_choices(state, "treasures")
    if tff_engine.get_treasure_cost(type_spec) > 0 and treasures:
        treasure_name = treasures[0][0]
        about = state["inventory"]["treasures"][treasure_name].get("description", "")
    room, _taken = tff_engine.build_new_room(
        state, tid, name or None,
        add_starters=False, treasure_name=treasure_name,
    )
    if room is None:
        return _say("build_failed",
                    "Couldn't build the {type_name} - something was "
                    "missing at the last moment.",
                    type_name=type_spec.get("name", tid))
    # Remembered so `remove` can refund the exact treasure later -- the rest
    # of the recipe is read fresh from the type at removal time (it's data,
    # not something that needs recording per-room), but WHICH treasure was
    # spent is a per-build choice with no other record of it.
    if treasure_name:
        room.update(build_treasure=treasure_name, build_treasure_about=about)
    room["built_from"] = dict(recipe)   # converting it later changes the recipe
    _save(state)
    compat = ", ".join(_species_word(s) for s in tff_engine.room_type_compatible_species(tid))
    return _say("build_success",
                "Built {room_name} ({kind_phrase} room, {slots} slots). It "
                "can house: {species}. Move a creature in with: move "
                "<creature> to {room_name}.",
                room_name=room["name"],
                kind_phrase="%s %s" % (_an(tid), tid),
                slots=room.get("slot_count", 4),
                species=(compat or "no species yet")) + (
        " " + _say("build_spent_treasure", "It took a treasure: {thing}.",
                   thing=treasure_name) if treasure_name else "")


def _parse_build(rest):
    rest = _strip_lead(rest, ("a", "an", "the"))
    low = rest.lower()
    name = ""
    for sep in (" called ", " named ", " name "):
        i = low.find(sep)
        if i != -1:
            rest, name = rest[:i].strip(), rest[i + len(sep):].strip()
            break
    if rest.lower().endswith(" room"):
        rest = rest[:-5].strip()
    return rest, name


def _collectible_choices(state, section):
    """[(name, count)] for the treasures or objects a player actually holds,
    MOST PLENTIFUL FIRST.

    The order is the whole point, because it decides what 'with a treasure'
    spends when the player didn't name one. Sorted by name, it spent the
    alphabetically first kind every time -- so a lone 'antique brass button'
    went before forty spare marbles, and one unlucky letter could spend the only
    one of something. These are objects whose descriptions say things like "the
    kind you keep, and never quite say why"; the default has to reach for what
    is plentiful and leave the singletons alone. Name dropped in as tie-break so
    the order stays predictable rather than dependent on dict insertion."""
    inv = (state.get("inventory") or {}).get(section) or {}
    out = []
    for name, entry in sorted(inv.items()):
        n = int((entry or {}).get("count", 0) or 0)
        if n > 0:
            out.append((name, n))
    out.sort(key=lambda pair: (-pair[1], pair[0].lower()))
    return out


def _pick_collectible(state, section, wanted):
    """Match what the player typed against their treasures or objects.

    Returns (name, None), (None, "") when they named nothing specific, or
    (None, error). Forgiving the same way room names are: exact first, then a
    unique substring either way, so 'expand the nook with the old key' and
    'with old key' both land."""
    have = _collectible_choices(state, section)
    if not have:
        return None, None
    want = (wanted or "").strip().lower()
    want = _strip_lead(want, ("a", "an", "the", "one", "my")).strip()
    if want in ("treasure", "treasures", "object", "objects", ""):
        return None, ""                 # "with a treasure" -- pick for them
    names = [n for n, _c in have]
    for n in names:
        if n.lower() == want:
            return n, None
    subs = [n for n in names if want in n.lower() or n.lower() in want]
    if len(subs) == 1:
        return subs[0], None
    if len(subs) > 1:
        return None, _say(
            "expand_which_collectible",
            "A few match '{typed}': {options}. Name just one.",
            typed=wanted, options=_join_or(subs))
    # Capped: a real park holds hundreds of treasures, and listing every one
    # buries the answer in the wall it was meant to replace.
    return None, _say(
        "expand_no_such_collectible",
        "You don't have '{typed}'. You have: {options}.",
        typed=wanted, options=_cap_and_tally(
            ["%s x%s" % (n, c) for n, c in have], "kind"))


def _spent_summary(spent, label):
    """'3 old keys and 3 sea glass marbles', not the same name six times.

    Spending forty of one kind used to read out that kind forty times over --
    tolerable on a screen, dreadful heard aloud, which is how this game is
    mostly met. Counted per kind, in the order they went."""
    order, counts = [], {}
    for n in spent:
        if n not in counts:
            order.append(n)
            counts[n] = 0
        counts[n] += 1
    parts = ["%s %s" % (counts[n], tff_engine.pluralize(n, counts[n])) for n in order]
    return _cap_and_tally(parts, "kind")


def _expand_with_collectible(state, save_path, target, wanted, section,
                             want=1):
    """Add ONE slot in exchange for one treasure or one object.

    Restored from the retired GUI, where adding a slot had three ways to pay:
    common items, one treasure, or one object. Only the commons path was rebuilt
    for the text game, so a treasure quietly dropped to a single use -- giving it
    to a creature -- and objects to none at all. The engine never lost the
    ability (consume_treasure / consume_object were untouched the whole time),
    and all three replies were still sitting registered in tff_announcements.
    What went missing was the way in.

    One item, one slot, exactly as it was. The economics are not being
    reinvented here: 5 commons OR 1 treasure OR 1 object, which is what made a
    treasure worth keeping for something rather than spending on the first room
    that filled up."""
    label = "treasure" if section == "treasures" else "object"
    name, err = _pick_collectible(state, section, wanted)
    if err:
        return err
    if name is None and err is None:
        return _say(
            "expand_no_collectibles",
            "You haven't found any {label}s yet -- they turn up while digging "
            "in the park. Adding a slot with common items works too.",
            label=label)
    specific_kind = name                # None means "any of them will do"
    if name is None:                    # "with a treasure" -- take the first
        have = _collectible_choices(state, section)
        name = have[0][0]
    # Spend up to `want` of them, one slot each, the way the commons path adds
    # several at once. When the player named ONE kind, only that kind is spent
    # and we stop when it runs out -- 'with the old key' must never quietly
    # reach for a different treasure. When they left it open ('with a
    # treasure'), keep taking whatever is next, so 'by 6 with a treasure' on a
    # park holding thousands does the whole six.
    named = specific_kind is not None
    spent, new_total = [], int(target.get("slot_count",
                                          len(target.get("creatures", []))))
    for _ in range(max(1, want)):
        pick = name if named else None
        if pick is None:
            have = _collectible_choices(state, section)
            if not have:
                break
            pick = have[0][0]
        consumed = (tff_engine.consume_treasure(state, pick) if section == "treasures"
                    else tff_engine.consume_object(state, pick))
        if consumed is None:
            break
        new_total = tff_engine.expand_room_slots(state, target["id"], 1)
        target.setdefault("slot_spend", []).append({
            "kind": section,
            "name": consumed.get("name", pick),
            "description": consumed.get("description", ""),
        })
        spent.append(consumed.get("name", pick))
    if not spent:
        return _say("expand_collectible_gone",
                    "You don't have a {label} called '{name}' any more.",
                    label=label, name=name)
    _save(state)
    # One is the old wording, kept exactly; several gets its own line rather
    # than reading out a list of forty buttons.
    if len(spent) == 1:
        if section == "treasures":
            return _say("slot_added_treasure",
                        "Added a slot to {room_name} (now {total}). "
                        "Spent treasure: {treasure_name}.",
                        room_name=target["name"], total=new_total,
                        treasure_name=spent[0])
        return _say("slot_added_object",
                    "Added a slot to {room_name} (now {total}). "
                    "Spent object: {object_name}.",
                    room_name=target["name"], total=new_total,
                    object_name=spent[0])
    short = ""
    if len(spent) < max(1, want):
        short = _say(
            "expand_collectibles_ran_out",
            " (that used up your {label}s after {n}; there are more to find "
            "while digging)", label=label, n=len(spent))
    return _say(
        "slot_added_collectibles",
        "Added {n} slots to {room_name} (now {total}). Spent {n} {label}s: "
        "{names}.{short}",
        n=len(spent), room_name=target["name"], total=new_total,
        label=label, names=_spent_summary(spent, label), short=short)


def _refund_slots(state, target, count):
    """Give back what was spent on the last `count` slots added by `expand`.

    Reads `target["slot_spend"]`, one entry per slot bought, popping from the
    end -- shrinking gives back the most recently bought slots first, the same
    order a person would think to undo them in. A room whose slots predate
    this tracking (or were never bought via expand -- the room's starting
    size) simply has nothing to pop, and nothing is refunded for those; there
    is no cost on record to give back.

    Returns a list of {"name", "count"} refunded, for the reply to name.
    """
    history = target.get("slot_spend") or []
    take = min(count, len(history))
    if take <= 0:
        return []
    refunded, by_name = [], {}
    inventory = state.setdefault("inventory", {})
    for _ in range(take):
        entry = history.pop()
        if entry.get("kind") == "common":
            section = inventory.setdefault("common", {})
            for name, n in (entry.get("items") or {}).items():
                section[name] = section.get(name, 0) + n
                by_name[name] = by_name.get(name, 0) + n
        else:
            section_key = entry.get("kind", "treasures")
            section = inventory.setdefault(section_key, {})
            name = entry.get("name")
            if not name:
                continue
            slot = section.setdefault(
                name, {"count": 0, "description": entry.get("description", "")})
            slot["count"] = slot.get("count", 0) + 1
            by_name[name] = by_name.get(name, 0) + 1
    refunded = [{"name": n, "count": c} for n, c in by_name.items()]
    return refunded


@_needs("rooms")
def remove(save_path, room, who="", sure=False):
    """Remove a room entirely -- 'remove the old aviary'.

    Refuses if anyone lives there; removing a room can never evict a
    creature. Empty it first with 'move <creature> to <another room>'.

    Refunds two things back into your inventory: the room type's own build
    recipe, read fresh from the type (data, not something recorded per-room
    -- that recipe was never going to move) plus whichever treasure was
    spent on it, if any (that one IS recorded, on `build_treasure`, since
    which specific treasure got spent is a per-build choice nothing else
    remembers); and every slot bought on top of the starting size via
    `expand`, through the same `_refund_slots` machinery `shrink` uses.

    2026-09-02: "remove", not "delete" -- there's nothing to delete in this
    game, only things to take apart and get the materials back from, same
    as everything else here.
    """
    state = _load(save_path)
    if not (room or "").strip():
        return _say("remove_which_room",
                    "Remove which room? Say 'remove <room>'.")
    # Its own name, whole, before anything looser: a yes to 'the pond garden'
    # took Pond.
    said = re.sub(r"\s+for good$", "", room, flags=re.I)
    sure = sure or said != room
    target = next((r for r in state["rooms"] if r["name"].lower() in (
        said.lower(), "the " + said.lower())), None) or _resolve_room(state, said)
    if target is None:
        return _say("miss_room_simple",
                    "There's no room called '{token}'.", token=said)
    living = len(target.get("creatures") or [])
    if living:
        return _say("remove_occupied",
                    "{room} has {living} living in it, so it can't be "
                    "removed. Move them somewhere else first.",
                    room=target["name"], living=living)
    # Asked first, since 28 Dec 2026: 'remove here' took the room you were
    # standing in, at once. Only a yes will do: see _resolve_pending.
    if not sure:
        name = target["name"]
        _set_pending(save_path, {"kind": "remove", "room": name}, who)
        return _say("remove_sure",
                    "Remove {room} for good? It's empty, and you'd get back "
                    "what it's made of. Say yes, or no.", room=name)
    type_spec = ROOM_TYPES.get(target.get("type"), {})
    recipe = target.get("built_from") or tff_engine.get_room_recipe(type_spec)
    inventory = state.setdefault("inventory", {})
    refunded = {}
    kept = [t["item"] for t in tff_engine.things_in(target)]
    for item in kept:                   # what you put in it was still yours
        tff_engine.unkeep_item(state, item, target)
    for name, n in recipe.items():
        if name == "_any_common":
            section, item_name = "common", "materials"
        else:
            section = ("uncommon" if name in tff_engine.ITEMS_UNCOMMON
                        else "common")
            item_name = name
        bucket = inventory.setdefault(section, {})
        bucket[item_name] = bucket.get(item_name, 0) + n
        refunded[item_name] = refunded.get(item_name, 0) + n
    treasure_name = target.get("build_treasure")
    if treasure_name:
        tsec = inventory.setdefault("treasures", {})
        slot = tsec.setdefault(treasure_name, {
            "count": 0, "description": target.get("build_treasure_about", "")})
        slot["count"] = slot.get("count", 0) + 1
        refunded[treasure_name] = refunded.get(treasure_name, 0) + 1
    for r in _refund_slots(state, target, len(target.get("slot_spend") or [])):
        refunded[r["name"]] = refunded.get(r["name"], 0) + r["count"]
    state["rooms"] = [r for r in state["rooms"] if r["id"] != target["id"]]
    _save(state)
    names = _join_readable(
        ["%s %s" % (c, tff_engine.pluralize(n, c))
         for n, c in sorted(refunded.items())])
    return _say("remove_done",
                "{room} is gone. You get back: {names}.",
                room=target["name"], names=names or "nothing") + (
        " " + _say("remove_kept_things", "And what you'd put in it: {things}.",
                   things=_join_readable(kept)) if kept else "")


def shrink(save_path, room, by=1, to=None):
    """Take spaces back out of a room. 'shrink the fish tank to 100'.

    The counterpart to expand, which for a long time had none: rooms could only
    ever get bigger. That was liveable while size meant nothing but capacity,
    and stopped being liveable once how often a room needs tending started
    depending on how full it is.

    Refunds what was spent on the slots being removed, most-recently-bought
    first (see `_refund_slots`). This wasn't always true -- an earlier version
    took space back for free and gave nothing back, which quietly cost a
    player materials they'd earned. Fixed 2026-09-01.
    """
    state = _load(save_path)
    if not (room or "").strip():
        return _say("shrink_which_room",
                    "Shrink which room? Say 'shrink <room> to <number>', "
                    "like 'shrink the fish tank to 100'.")
    target = _resolve_room(state, room)
    if target is None:
        return _say("miss_room_simple",
                    "There's no room called '{token}'.", token=room)
    living = len(target.get("creatures") or [])
    before = int(target.get("slot_count") or 0)
    new_count, reason = tff_engine.shrink_room_slots(
        state, target["id"], by=by, to=to)
    if reason == "no_smaller":
        return _say("shrink_not_smaller",
                    "{room} already holds {count}. Say a smaller number to "
                    "make it cosier.", room=target["name"], count=before)
    if reason == "occupied":
        return _say("shrink_occupied",
                    "{room} has {living} living in it, so it can't go below "
                    "that. Move some of them somewhere else first.",
                    room=target["name"], living=living)
    if new_count is None:
        return _say("miss_room_simple",
                    "There's no room called '{token}'.", token=room)
    refunded = _refund_slots(state, target, before - new_count)
    _save(state)
    refund_note = ""
    if refunded:
        names = _join_readable(
            ["%s %s" % (r["count"], tff_engine.pluralize(r["name"], r["count"]))
             for r in refunded])
        refund_note = _say("shrink_refund", " You get back: {names}.",
                            names=names)
    if new_count == living and new_count < before:
        return _say("shrink_done_snug",
                    "{room} is down to {count} - just enough for everyone "
                    "living there.{refund}", room=target["name"],
                    count=new_count, refund=refund_note)
    return _say("shrink_done",
                "{room} is down to {count} spaces.{refund}",
                room=target["name"], count=new_count, refund=refund_note)


def expand(save_path, room, by=1, to=None, pay_with_override=None, who=""):
    """Add slot(s) to a room, paid in common items (dig for them). `by` adds
    that many at once; `to` grows the room until it holds that many -- so a
    player can say 'expand indoor 1 by 8' or 'expand indoor 1 to 16' instead of
    typing 'expand' eight times.

    `who` is the player, for 'expand by 30' -- an amount with no room means the
    room you are standing in. `pay_with_override` is how the sweep in
    `_expand_every_room` hands the payment down: it has already peeled the
    'with a treasure' half off the phrase, and re-gluing it back on with the
    word 'with' would put a paying word in code that lives in a file."""
    state = _load(save_path)
    # 'expand the nook with the old key' -- paying with a treasure or an object
    # instead of commons. Split off before anything else so the room half is
    # resolved exactly as it always was, and 'with' never reaches the room name.
    pay_with = None
    # The paying words come from park_words/paying.txt, not from this pattern.
    # They were 'with|using|for' in here, which meant adding a word you happen
    # to say -- 'via', 'by spending' -- needed a Python edit. `teach` cannot
    # help either: it only knows verbs and animals, so 'teach using = with'
    # dead-ends on "I don't know 'with' myself".
    # 'by' can be a paying word ("expand the nook by treasure") even though it
    # is ALSO the amount word ("expand the nook by 7"). The two are told apart
    # by what follows: a number means amount, a thing means payment. That is
    # how a person tells them apart too, so it is a reading rule, not a guess.
    #
    # The guard belongs on the AMOUNT words only, and this is the bit I got
    # wrong first time: guarding "a payment that is entirely a number" still
    # let 'by 4 using treasures' match on 'by', swallowing "4 using treasures"
    # as the payment and breaking a phrasing that had always worked. A paying
    # word CAN legitimately be followed by a number -- "with 3 treasures" --
    # so the guard cannot be about numbers in general. Only 'by' and 'to'
    # collide, because only they mean an amount, and they are named here for
    # that reason rather than by taste.
    _amounts = _load_amount_words()
    _m_with = re.search(
        r"^(.*?)\s+(?:%s)\s+(.+)$"
        % "|".join(re.escape(w) + (r"(?!\s+\d)" if w.lower() in _amounts
                                   else "")
                   for w in _load_paying_words()),
        (room or "").strip(), flags=re.I)
    if pay_with_override is not None:
        pay_with = pay_with_override
    if _m_with:
        room, pay_with = _m_with.group(1).strip(), _m_with.group(2).strip()
        _count, _what = _peel_count(pay_with.split())   # 'with 3 treasures'
        if _count and _what:
            by, pay_with = _count, " ".join(_what)
        for _pile in ("common", "uncommon"):
            for _item in (state.get("inventory") or {}).get(_pile) or {}:
                if pay_with.lower() in (_item.lower(), tff_engine.pluralize(
                        _item, 2).lower()):
                    return _say("expand_any_common",
                                "More space takes any common things you have, "
                                "not one kind. Say 'expand {room}' and I'll use "
                                "what there's plenty of.", room=room)
        # 'expand Indoor 2 BY 6 with treasure' -- the amount sits between the
        # room and the payment, so it has to be peeled here. The generic
        # trailing-number peel further down never sees it: after the 'with'
        # split the tail is 'by 6', which ends in a digit but leaves 'Indoor 2
        # by' as the room, and that only resolved at all because room matching
        # is forgiving. The amount was then silently dropped and exactly one
        # slot was added, which is how 'by 6 with treasure' bought one slot
        # while 'by 100' in commons bought twenty-four.
        # ANYWHERE in what's left, not just at the end. Anchoring it to the
        # end was right while 'by' could only mean an amount: the payment had
        # already been split off, so 'by 6' was the tail. With 'by treasure'
        # now a payment too you get 'the nook by 7' AND 'by treasure' in the
        # same line, and either half can be last.
        #
        # This is the second time the amount has gone missing here, and both
        # times it went missing SILENTLY: the room matcher is forgiving enough
        # to find 'the gryphon roost' inside 'the gryphon roost by 7 by
        # treasure', so the leftover was swallowed, `by` kept its default of
        # 1, and the park said "Added 1 slot" as though that was the ask.
        # Asking for seven and being told cheerfully that one happened is the
        # confident-wrong-answer shape rule 7 is about.
        _m_by = re.search(
            r"(?:^|\s)(%s)\s+(\d+)(?:\s|$)"
            % "|".join(re.escape(w) for w in _amounts), room, flags=re.I)
        if _m_by:
            room = (room[:_m_by.start()] + " " + room[_m_by.end():]).strip()
            if _amounts.get(_m_by.group(1).lower()) == "total":
                to = int(_m_by.group(2))
            else:
                by = int(_m_by.group(2))
    # 'expand by 30' / 'expand to 16' -- an amount and no room at all. The
    # count parser only peels a TRAILING 'by N', so with nothing in front of it
    # the whole phrase stayed on as the room name and came back "There's no
    # room called 'by 30'". Read as the amount, and taken to mean the room
    # you're standing in: naming a number but no room is only ambiguous if you
    # are nowhere, and then the ask-which prompt below still catches it.
    # Bare 'expand' deliberately does NOT do this -- it keeps asking which,
    # because no amount and no room is a question, not an instruction.
    _m_only = re.match(r"^(%s)\s+(\d+)$"
                       % "|".join(re.escape(w) for w in _load_amount_words()),
                       (room or "").strip(), flags=re.I)
    if _m_only:
        if _load_amount_words().get(_m_only.group(1).lower()) == "total":
            to = int(_m_only.group(2))
        else:
            by = int(_m_only.group(2))
        here = _here_room(state, who)
        room = here.get("name", "") if here else ""
    # Bare 'expand' with no room -> ask WHICH (with the room list), rather than
    # falling into _resolve_room('') -> "There's no room called ''" with no hint.
    # Same graceful-object-prompt as 'adopt'/'breed'; a keeper told to "expand a
    # full room" that just says "expand" now gets pointed at its rooms.
    if not (room or "").strip():
        room_names = [r.get("name", "") for r in state.get("rooms", [])
                      if r.get("name")]
        if not room_names:
            return _say("expand_none_yet",
                        "There are no rooms to expand yet -- dig for materials "
                        "and build a home first.")
        return _say("expand_which",
                    "Expand which room? Your rooms are: {options}. Try 'expand "
                    "{first}' (or 'expand {first} by 2' to add several slots).",
                    options=", ".join(room_names), first=room_names[0])
    # 'expand outdoor 3 3' / 'expand glade 20' -- a trailing bare number is the
    # AMOUNT ('by N') when what's left still names one room. Guard against eating
    # a room's OWN number: 'expand indoor 2' must stay Indoor 2, not "indoor by
    # 2", so only peel when the remainder resolves to exactly one room.
    if (to is None and by == 1 and _name_key(room) not in {
            _name_key(r.get("name", "")) for r in state["rooms"]}):
        m = re.search(r"^(.*?)\s+(\d+)\s*$", room.strip())
        if m:
            head, n = m.group(1).strip(), int(m.group(2))
            try:
                if head and _read_one("expand", 0, head, state).value("room"):
                    room, by = head, n
            except _Ambiguous:
                pass  # ambiguous remainder -> keep the whole thing as the room
    # Declared: expand takes a <room>. (Converted 2026-08-18.)
    target = _read_one("expand", 0, room, state).value("room")
    if target is None:
        # 'expand all' / 'expand all the aviaries' -- every room, or every room
        # of one kind. Tried only AFTER a real room name misses, so the
        # room-name-beats-everything rule still holds: a room actually called
        # 'all the aviaries' is itself, not a sweep. The words meaning "every
        # room" come from park_words/everywhere.txt, so adding your own phrasing
        # is a text edit and not a code one.
        _low = (room or "").strip().lower()
        _first, _, _tail = _low.partition(" ")
        if _low in _load_everywhere_words() or _first in _load_everywhere_words():
            return _expand_every_room(save_path, _tail.strip(), by, to,
                                      pay_with, who)
        # The village and the den are real PLACES a player can name, they just
        # have no slots to add -- "there's no room called 'village'" reads as
        # "you typed it wrong" about somewhere they can plainly see in `look`.
        _rl = (room or "").strip().lower().lstrip("the ").strip()
        _place = _load_place_words().get(_rl)
        if _place in ("village", "den"):
            _pn = _den_name(state) if _place == "den" else _village_name(state)
            return _say("expand_no_slots",
                        "{place} doesn't have slots to add -- it's home to "
                        "everyone who's settled there, and it never runs out "
                        "of room. Rooms are the ones you expand.",
                        place=_cap(_pn))
        # A near-miss on the room's NAME is the commonest way to fail here, and
        # a flat "there's no room called that" is a dead end when the answer is
        # one letter away. From the keeper's own session, three of six stuck
        # commands in one evening were this: 'expand gryphan roost by 5',
        # 'expand snale jail by 118', 'expand sunbeam nook by 196'. Every
        # other verb that resolves a room already offers the suggestion; expand
        # was the one that didn't, and expanding is what you do MOST once a
        # room fills up.
        if _near_rooms(state, room):
            return _did_you_mean_room(state, room)   # raises -> answerable
        # A room TYPE, not a room: 'expand sunbeam nook' when the one you built
        # got renamed. Say which rooms are of that kind rather than claiming
        # the words mean nothing.
        _tid = _resolve_room_type(room, synonyms=False)
        if _tid:
            _of_kind = [r.get("name", "") for r in state.get("rooms", [])
                        if r.get("type") == _tid and r.get("name")]
            if _of_kind:
                return _say(
                    "expand_which_of_kind",
                    "'{token}' is a kind of room, not one of yours. Your "
                    "{token} rooms are: {rooms}. Say 'expand {first} by 2'.",
                    token=room, rooms=_join_readable(_of_kind),
                    first=_of_kind[0])
        return _say("miss_room_simple",
                    "There's no room called '{token}'.", token=room)
    current = int(target.get("slot_count", len(target.get("creatures", []))))
    if to is not None:
        by = to - current
        if by <= 0:
            return _say("expand_already_that_big",
                        "{room_name} already holds {count} - no need to "
                        "expand.",
                        room_name=target["name"], count=current)
    if by <= 0:
        return _say("expand_already_that_big", "{room_name} already holds "
                    "{count} - no need to expand.", room_name=target["name"],
                    count=current)
    if pay_with is not None:
        low = pay_with.lower()
        # Which pile they meant. A named item that is in neither pile falls to
        # treasures, whose error lists what they actually have.
        section = "objects" if (
            "object" in low
            or any(n.lower() in low or low in n.lower()
                   for n, _c in _collectible_choices(state, "objects"))
        ) else "treasures"
        _want = by
        if to is not None:
            _cur = int(target.get("slot_count",
                                  len(target.get("creatures", []))))
            _want = to - _cur
            if _want <= 0:
                return _say(
                    "expand_already_big_enough",
                    "{room} already holds {n} -- no need to expand.",
                    room=target["name"], n=_cur)
        return _expand_with_collectible(state, save_path, target, pay_with,
                                        section, want=max(1, _want))
    cost = int(SETTINGS.get("slot_expansion_common_cost", 5))
    added, new_count = 0, current
    for _ in range(by):
        if tff_engine.recipe_shortfall(state, {"_any_common": cost}):
            break
        taken = tff_engine.deduct_recipe(state, {"_any_common": cost})
        new_count = tff_engine.expand_room_slots(state, target["id"])
        target.setdefault("slot_spend", []).append({
            "kind": "common", "items": taken or {},
        })
        added += 1
    if added == 0:
        # Name the other two ways to pay. Someone out of commons but holding a
        # dozen treasures used to be told only to go and dig.
        _t = tff_engine.total_collectible_count(
            (state.get("inventory") or {}).get("treasures") or {})
        _o = tff_engine.total_collectible_count(
            (state.get("inventory") or {}).get("objects") or {})
        _alt = ""
        if _t or _o:
            _bits = []
            if _t:
                _bits.append("a treasure (%s)" % _t)
            if _o:
                _bits.append("an object (%s)" % _o)
            _alt = _say(
                "expand_pay_another_way",
                " You could spend {options} instead -- say 'expand {room} "
                "with a treasure'.",
                options=_join_or(_bits), room=target["name"])
        return _say(
            "expand_not_enough_commons",
            "Adding a slot to {room} costs {cost} common items, and you don't "
            "have enough. Dig in the park for more.{alt}",
            room=target["name"], cost=cost, alt=_alt)
    _save(state)
    plural = "s" if added != 1 else ""
    short = "" if added >= by else _say(
        "expand_ran_short",
        " (that used up your common items after {n}; dig for more to keep "
        "going)", n=added)
    return _say("expand_added", "Added {n} slot{s} to {room} - it now holds "
                "{total}.", n=added, s=plural, room=target["name"],
                total=new_count) + short


def _expand_every_room(save_path, type_word, by, to, pay_with=None, who=""):
    """'expand all' / 'expand all aviary' -- grow every room, or every room of
    one kind.

    Each room goes back through `expand` itself rather than a second copy of
    the paying rules. Whatever one room can be paid with, a sweep can too, and
    the two can never drift apart -- which is the failure this project keeps
    finding (a sentence, or a rule, quietly existing twice).

    Running out of materials partway is the ordinary case, not an error: it
    says how far it got and stops. Nothing is refunded and nothing is undone,
    because each room's slot was really added.
    """
    state = _load(save_path)
    rooms = [r for r in state.get("rooms", []) if r.get("name")]
    if not rooms:
        return _say("expand_none_yet",
                    "There are no rooms to expand yet -- dig for materials "
                    "and build a home first.")
    if type_word:
        tid = _resolve_room_type(type_word)
        if tid is None:
            return _say("expand_all_no_such_kind",
                        "There's no kind of room called '{token}'. Say "
                        "'expand all' for every room, or name a kind you "
                        "have.", token=type_word)
        rooms = [r for r in rooms if r.get("type") == tid]
        if not rooms:
            return _say("expand_all_none_of_kind",
                        "You don't have any {kind} rooms to expand.",
                        kind=type_word)
    def _slots(name):
        st = _load(save_path)
        for rr in st.get("rooms", []):
            if rr.get("name", "").lower() == (name or "").lower():
                return int(rr.get("slot_count",
                                  len(rr.get("creatures", []))))
        return -1

    grown, stopped = [], ""
    for r in rooms:
        name = r.get("name", "")
        # Whether a room actually grew is read from the SAVE, not from the
        # reply. Every one of those sentences is the keeper's to reword, so a
        # sweep that decided "did that work?" by looking for words in them
        # would quietly stop working the day they edited one.
        before = _slots(name)
        if to is not None and before >= to and r is not rooms[-1]:
            continue                    # big enough already; on to the next
        reply = expand(save_path, name, by=by, to=to,
                       pay_with_override=pay_with, who=who)
        if _slots(name) > before:
            grown.append(name)
        elif not grown:
            return reply          # nothing worked -- let the real reason show
        else:
            stopped = reply
            break
    line = _say("expand_all_done",
                "Grew {n} room{s}: {rooms}.",
                n=len(grown), s="" if len(grown) == 1 else "s",
                rooms=_join_readable(grown))
    if stopped:
        line += "\n" + _say("expand_all_stopped",
                            "Then it stopped: {why}", why=stopped)
    return line
