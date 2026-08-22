"""
Time for Family -- the headless "play by typing" layer (Phase 3).

Plain-English park descriptions out, validated structured commands in. This
sits on top of tff_engine (the wx-free brain) so an LLM -- Quill, via a
hearthkin tool -- can play the game with no windows. Every function:

  * takes a `save_path` (the player/AI's own save file) as its first arg,
  * loads that save, lets real time pass (offline catch-up, so the world
    stays alive between turns), performs the action through the engine's
    pure action cores, saves, and
  * returns a plain-English string -- what the AI reads.

The verbs mirror the game's core loop: look, adopt, care, breed, build,
move. Each validates its inputs and explains failures in words, so the AI
can't break the rules and always gets a useful reply.

Content (species / room-type / text definitions) loads once from the TFF
install; only the SAVE differs per player, so an AI plays the same world
shape with its own separate park.
"""

import difflib
import json
import os
import random
import re
import shutil
import time
from pathlib import Path

import tff_engine
from tff_engine import (
    SPECIES_DATA, ROOM_TYPES, SETTINGS,
    new_state, load_state, save_state, apply_elapsed_time,
    state_is_fresh, all_creatures, find_room, find_creature_by_id,
    cat_age_seconds, cat_age_real_seconds, is_mature, is_elder,
    format_age_for_list,
    seed_village_pair, seed_room_pair, find_room_for_pair,
    has_compatible_room, build_new_room, attempt_breed, attempt_breed_all,
    process_expecting,
    move_creature_to_room, move_creature_to_village,
    refill_meter, pet_cat, pet_village_cat, pet_den_cat,
    room_type_compatible_species,
    room_allows_species,
    get_room_recipe, recipe_shortfall, format_recipe, format_shortfall,
    get_treasure_cost, do_dig, pluralize,
    consume_treasure, consume_object, total_collectible_count,
    format_announcement, load_announcements, DEFAULT_ANNOUNCEMENTS,
    is_silenced as announcement_is_silenced,
    rename_creature, expand_room_slots, deduct_recipe, set_auto_breeding,
    plan_room_retype, apply_room_retype,
    taken_names, random_creature_name,
)
import tff_parse
import tff_grammar
import tff_playlog
import tff_vocab

# The plumbing now lives in tff_play_core: saying things, the word files,
# name matching, paging. Imported back wholesale so every call site below
# reads exactly as it did before the split. See that module's docstring for
# what stayed here and why.
from tff_play_core import *          # noqa: F401,F403
import tff_play_core


# Affection granted per creature by the typed care/pet verbs, split so a
# DELIBERATE one-on-one pet counts for more than a blanket mass-care. The
# hands-on gesture is the stronger bond-builder; keeping mass-care gentle stops
# a whole room settling into 'beloved' in a few commands (which would switch off
# wild-release and let the park balloon). The kin can now SEE the climb — the
# reply shows affection % and the mood word ('now content' / 'still lonely') —
# so gentle is legible, not futile. The desktop GUI pet button keeps its own
# lighter 0.05 default in pet_cat.
_PET_AFFECTION = 0.18        # one deliberate pet/care of a single named creature
_MASS_CARE_AFFECTION = 0.10  # per creature in a room / species / everyone care


# ----- loading / saving ------------------------------------------------- #



# The park as loaded for the command currently running, and nothing longer.
# command() empties this on the way in and on the way out, so no turn can ever
# see a park older than itself, and a heartbeat's changes land on the next
# command exactly as they always did.
_LOADED = {}
_LOAD_DEPTH = 0


def _load(save_path):
    """Load the save at `save_path`, advancing real time so the world stays
    alive between turns. Returns the state dict -- the SAME one for the rest of
    this command.

    This is the hot spot of the whole text layer: it parses the save and walks
    every creature in it. The six per-player pending-state checks (is this
    player mid-edit? mid-walkthrough? owed a did-you-mean?) each called it just
    to read one small field, so an ordinary command loaded the entire park six
    times. Measured on a real 2,271-creature park: about 92% of the time of a
    command that did nothing at all, which is why 'where am I' cost the same as
    tending every cat in the park.

    Sharing one object is also the more correct thing. Six loads meant six
    separate copies of the world, and any change made to one that didn't
    happen to be the copy that got saved was quietly dropped.

    Only ever caches INSIDE a command. Called from anywhere else -- a test, a
    helper reaching in, a caller that isn't taking a turn -- it reads fresh
    every time, exactly as it always did. A cache with no turn around it has
    nothing to bound it, and would hand back a park that stopped being true the
    moment someone else's move landed."""
    key = str(save_path)
    if _LOAD_DEPTH > 0:
        cached = _LOADED.get(key)
        if cached is not None:
            return cached
    _ensure_content()
    tff_engine.STATE_FILE = Path(save_path)
    state = load_state()
    apply_elapsed_time(state)
    # Did the catch-up actually MOVE anything -- babies born, litters settled,
    # someone grown into an elder -- or did it only advance the clock?
    #
    # This decides whether a turn that changes nothing itself (a `look`) may
    # defer its write. It has to: the nesting queue is popped by the catch-up,
    # and with the write deferred and the pending copy dropped below, a solo
    # park delivered a batch of litters into memory and threw them away, every
    # turn, forever. The queue sat at 1,082 and never moved.
    if any(state.get(k) for k in _WORLD_MOVED_KEYS):
        _WORLD_MOVED.add(key)
    # Anything still pending for this park is bookkeeping about a copy we have
    # just replaced. Writing it later would push a stale park over a fresh one
    # -- including over another process's move, since a shared park is played
    # by the server AND a kin. Dropping it costs a page marker.
    _DEFERRED.pop(key, None)
    _DEFERRED_IDLE.pop(key, None)
    if _LOAD_DEPTH > 0:
        _LOADED[key] = state
    return state


def _save(state):
    path = str(tff_engine.STATE_FILE)
    _WORLD_MOVED.discard(path)                        # it's on disk now
    _DEFERRED.pop(path, None)                         # a real save covers it
    save_state(state)
    # The park just landed, so the bookkeeping clock starts again from here.
    _LAST_WRITE[path] = time.monotonic()
    # Point the cache at what's now on disk, so a later read in the same
    # command sees the save that just happened. Only inside a command, for the
    # same reason _load only reads it there.
    if _LOAD_DEPTH > 0:
        try:
            _LOADED[str(tff_engine.STATE_FILE)] = state
        except Exception:
            pass


# Parks with bookkeeping still to write out, {path: state}.
_DEFERRED = {}


def _save_later(state):
    """Write this at the END of the turn instead of right now.

    For bookkeeping only: the time that passed on load, and the per-player
    bookmarks (which page you're on, which walkthrough is open). Every one of
    those wrote the WHOLE park -- a plain 'look' at a 2,273-creature park wrote
    1.83 MB three times, and two of those were a page marker: one to drop the
    stale page, one to record the new one.

    Safe because inside a command the park is a single shared object (see
    _load), so one write at the end stores exactly what the separate writes
    stored -- and because a real _save clears the pending mark, a command that
    genuinely changes something still writes once, when it does it. Outside a
    command there's no turn to wait for, so it saves straight away as before."""
    if _LOAD_DEPTH > 0:
        _DEFERRED[str(tff_engine.STATE_FILE)] = state
    else:
        _save(state)


# The keys apply_elapsed_time stashes when a catch-up pass actually did
# something. Any of them truthy means the world moved and the turn owes a real
# write, however read-only the command itself was.
_WORLD_MOVED_KEYS = (
    "_offline_production", "_offline_pairs", "_offline_friends",
    "_offline_breeding", "_offline_nesting", "_offline_births",
    "_offline_dep_cleared", "_offline_den_home", "_offline_life_stages",
    "_offline_sanctuary",
)
_WORLD_MOVED = set()

# Parks whose ONLY unwritten change is the clock: a plain `look` advanced time
# and nothing else happened. Separate from _DEFERRED on purpose -- see below.
_DEFERRED_IDLE = {}
# How often a park writes itself out for the clock alone.
_IDLE_WRITE_SECONDS = 5.0
_LAST_WRITE = {}


def _save_time_later(state):
    """For a turn that changed NOTHING but the clock.

    `look` was writing the whole park -- on a 5,864-creature park that is two
    thirds of the cost of the command -- purely to record that time had passed.
    Nobody is owed that on the exact turn it happens: real time is real time,
    and the next move (or the next look a few seconds later) writes it.

    Deliberately NOT the same thing as `_save_later`. That one carries the
    per-player pending state -- an open edit session, a walkthrough, an
    unanswered "did you mean" -- and every one of those has to be on disk
    before the player's NEXT line arrives, or their 'yes' answers a question
    the park has forgotten asking. Rate-limiting those broke `go to` inside
    five seconds while this change was being measured, which is how the two
    came to be separate.
    """
    path = str(tff_engine.STATE_FILE)
    # Only the clock may wait. If the catch-up settled litters or brought
    # babies in on the way past, this turn changed the world and owes a write.
    #
    # It goes in the must-land bucket rather than writing on the spot, so it
    # still coalesces with the page marker a paged `look` records a moment
    # later. Writing immediately made an ordinary look write the whole park
    # TWICE, which is the shape of the cost this whole change exists to remove.
    if _LOAD_DEPTH > 0:
        (_DEFERRED if path in _WORLD_MOVED else _DEFERRED_IDLE)[path] = state
    else:
        _save(state)


def _flush_deferred_saves(force=False):
    """Write anything left pending as the turn ends.

    Pending PLAYER state always lands now. The clock-only parks land at most
    once every few seconds, unless `force` (a server shutting down, with no
    later turn to carry it). A failure here must never swallow the reply the
    player is waiting on -- a lost page marker costs them one 'next'.
    """
    if not _DEFERRED and not _DEFERRED_IDLE:
        return
    was = tff_engine.STATE_FILE
    now = time.monotonic()

    def _write(path, state):
        try:
            tff_engine.STATE_FILE = Path(path)
            save_state(state)
            _LAST_WRITE[path] = now
            _WORLD_MOVED.discard(path)
        except Exception:
            pass

    try:
        while _DEFERRED:                       # player state -- always
            path, state = _DEFERRED.popitem()
            _DEFERRED_IDLE.pop(path, None)     # same object; one write covers it
            _write(path, state)
        for path in list(_DEFERRED_IDLE):      # the clock -- when it's due
            last = _LAST_WRITE.get(path)
            if not force and last is not None and now - last < _IDLE_WRITE_SECONDS:
                continue
            _write(path, _DEFERRED_IDLE.pop(path))
    finally:
        tff_engine.STATE_FILE = was


def flush_park(save_path=None):
    """Write out any pending bookkeeping right now.

    For a host that knows when a quiet moment is -- the server calls this when
    it shuts down, so a park that has only been LOOKED at still lands on disk
    rather than waiting for a next turn that isn't coming.
    """
    key = str(save_path) if save_path is not None else None
    if key is not None and key not in _DEFERRED and key not in _DEFERRED_IDLE:
        return
    _flush_deferred_saves(force=True)




# ----- description helpers ---------------------------------------------- #







def _sex_word(cat, species_id):
    spec = (SPECIES_DATA.get(species_id) or {}).get("spec", {})
    if cat.get("sex") == "F":
        return spec.get("sex_label_female", "female")
    return spec.get("sex_label_male", "male")




def _relation_tier(cat, other):
    """WHICH relation `other` is to `cat` -- the internal tier, not the word.

    Checked in the order a person would say it: your partner is your partner
    even if you're also somehow family.

    Deliberately separate from the word for it. The caller used to group
    companions by the WORD `_relation_to` returned and then look each group up
    by the English name of the tier, so renaming 'partner' in describing.txt
    made every partner silently vanish from the 'Here with them:' line -- a
    rename that deletes people from a sentence, with nothing to say why.
    """
    if cat.get("pair_id") and other.get("pair_id") == cat.get("pair_id"):
        return "partner"
    if other.get("id") in tff_engine.friends_of(cat):
        return "friend"
    mine_parent = cat.get("parent_pair_id")
    if mine_parent and other.get("pair_id") == mine_parent:
        return "parent"
    if cat.get("pair_id") and other.get("parent_pair_id") == cat.get("pair_id"):
        return "child"
    if mine_parent and other.get("parent_pair_id") == mine_parent:
        return "sibling"
    return "close to"


def _relation_to(cat, other):
    """What `other` is to `cat`, in the player's own word for it."""
    return describing_labels()[("kin", _relation_tier(cat, other))]


def _closeness_pool_for(cat, other):
    """The closeness lines to draw on for these two.

    A species' own closeness.txt wins, but only when BOTH creatures are that
    species -- the park-wide pool is deliberately written to be true of any two
    animals, and it's the only honest thing to say about a pair that don't
    share a body plan. A species with an empty file (the normal case) uses the
    park's lines exactly as it always did.

    Moss: "We need per-species bonding indicaters; AIs can't shuffle, fish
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


# ---------------------------------------------------------------------- #
# 'bonds' -- who is with whom, in one read.
#
# Every creature card already ends with "Here with them: ...", so the park has
# always known its own social shape. It just never said it anywhere but one
# creature at a time, which meant the shape only existed if you looked up every
# name in turn and held them all in your head at once -- and holding a roster in
# your head is the exact thing this game is careful never to require. Found by a
# player working out, card by card, who was standing with a newborn:
#
#     "I'm sad that the only indicater of these things is when you sift through
#      list after list of names and look per-name."
#
# In a place it draws the shape. Out in the park it answers the question that
# actually matters -- is anyone on their own -- and names who would BE company
# for them, because the park already knows who each creature counts as company;
# that is the same list it uses to decide they're lonely in the first place.
# Reporting sadness without the remedy would be the harder half done and the
# useful half left out.
# ---------------------------------------------------------------------- #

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




def _an(word):
    return "an" if word[:1].lower() in "aeiou" else "a"


def _breed_tag(cat):
    """A compact breeding-status suffix for a creature listing, so a room view
    tells you at a glance who can start a family and who can't -- yet or any
    more. The detailed `look at <one>` view carries the fuller status line; this
    is the one-liner version. Breeding-age adults get no tag (it's implied)."""
    if not is_mature(cat):
        # Human-readable ("1 day 2 hours"), not "1560 minutes" -- no mental
        # division to know what it means.
        return _say("breed_tag_soon", ", can breed in {when}",
                    when=format_age_for_list(
                        tff_engine.time_until_mature(cat),
                        under_minute_label="under a minute"))
    if tff_engine.is_too_old_to_breed(cat):
        return _say("breed_tag_too_old", ", too old to breed")
    return ""


def _fuss_phrase(pct):
    """How the ebbing attention number is said out loud.

    It used to read "care 0%", and that is a sentence about the KEEPER. Moss
    read it exactly as written -- "it says care is 0 percent for them, but
    that's not true, I care about them a lot, I pet them and stuff" -- and it
    is hard to think of a crueller thing for a park to say to someone who
    loves its animals and cannot have real pets.

    The number is how recently they've been fussed over. It ebbs by design, it
    is meant to be topped up, and it says nothing whatever about how much
    anyone cares. So it's worded as what it is. The thing that really does
    measure the keeper -- the bond -- never goes down at all (see
    tff_engine.raise_bond: monotonic on purpose), and being away can't touch
    it."""
    if pct <= 0:
        return _say("fuss_none", "due a cuddle")
    return _say("fuss_some", "cuddles {pct}%", pct=pct)


def _describe_creature(cat, tag=True, room=None):
    sid = cat.get("species", "cat")
    name = cat.get("name", "(unnamed)")
    # Their age in the hours the PLAYER lives in, not the scaled ones the
    # lifecycle thresholds are written in -- see cat_age_real_seconds. Every
    # other duration in this line's neighbourhood is wall-clock; this one used
    # to be the odd one out, silently divided by the park's pace.
    age = format_age_for_list(cat_age_real_seconds(cat))
    age_phrase = age if age == "newborn" else _say("creature_age_old",
                                                   "{age} old", age=age)
    # Show affection as a number, not just the mood word: it makes progress
    # legible (so a carer knows to keep going) and gives the lonely ones a
    # visible signal that pulls attention back to whoever's lowest.
    # This percentage is CARE -- shared upkeep that ebbs, like a water bowl.
    # It is deliberately no longer called affection: one number used to do both
    # jobs, and wearing the language of love while behaving like a chore is
    # what made a park left overnight read as a wall of neglect. The
    # RELATIONSHIP is the bond, per keeper, permanent, and shown as a word.
    pct = round(cat.get("affection", 0.5) * 100)
    # The most-printed line in the game, and until now the frame around it was
    # the one part you couldn't touch: every word inside came from a file, and
    # the shape holding them together was English in Python. {a} is worked out
    # from whatever the mood word turns out to be -- it used to be a flat 'a',
    # so a mood beginning with a vowel read "a anxious cat".
    mood = _mood_word(cat, room)
    return _say(
        "creature_line",
        "{name} - {a} {mood} {stage} {sex} {kind} ({age}), {fuss}{tag}",
        name=name, a=_an(mood), mood=mood, stage=_stage_word(cat),
        sex=_sex_word(cat, sid), kind=_species_word(sid), age=age_phrase,
        fuss=_fuss_phrase(pct), tag=(_breed_tag(cat) if tag else ""))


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
                remaining=format_age_for_list(
                    remaining, under_minute_label="under a minute"))


def _personality(cat):
    """A creature's stored personality line (its `description`), or ''.
    Surfaced only when the focus is a SINGLE creature (look-at / petting);
    room and bulk-care views stay concise so a full room reads cleanly."""
    return (cat.get("description") or "").strip()




# How a creature reacts to being petted comes ENTIRELY from each species'
# editable pet_responses pool (assets/text/species/<sp>/pet_responses.txt,
# with the live editable copy under user_data/). No hardcoded reactions live
# here -- the text files are the single source of truth. Each line is a full
# sentence with {name} as a placeholder ("{name} kneads your knee, purring.").


def _pet_pool(species_id):
    """The species' editable pet-response templates (may be empty)."""
    return (SPECIES_DATA.get(species_id) or {}).get("pet_responses", [])


def _fill_pet_response(template, name):
    """Substitute the creature's name into an editable pet-response line,
    tolerating lines that don't use the {name} placeholder -- and accepting
    whichever brackets were written round it, since {name} and [name] sound
    identical to a screen reader."""
    try:
        return normalize_placeholders(template).format(name=name)
    except (KeyError, IndexError, ValueError):
        return template


def _ensure_period(text):
    """End a sentence cleanly -- add a '.' unless it already closes with
    terminal punctuation. So a hand-written pet response with no full stop
    ('{name} creaks contentedly against you') doesn't run straight into the
    next sentence ('...you Rockal is beloved')."""
    t = (text or "").rstrip()
    if t and t[-1] not in ".!?…":
        return t + "."
    return t


def _pet_reaction(cat):
    """A random reaction to a single pet, drawn from the species' editable
    pet_responses pool. Returns a full '{name} ...' sentence, or '' if the
    pool is empty (silent rather than wrong -- matches random_pet_response)."""
    pool = _pet_pool(cat.get("species", ""))
    if not pool:
        return ""
    name = cat.get("name", "")
    reaction = _fill_pet_response(random.choice(pool), name)
    # Lead with the name when the species' pool doesn't weave it in, so the
    # reply has a subject ("Willover settles closer") instead of dangling.
    if name and name not in reaction:
        reaction = f"{name} {reaction[:1].lower()}{reaction[1:]}" \
            if reaction else name
    return reaction


def _pet_reactions_for(creatures):
    """One reaction per creature for the bulk care command, drawn from each
    species' editable pet_responses pool. Avoids repeated templates within the
    same batch (so a room of cats doesn't all do the identical thing), and
    strips the trailing period so the whole room reads as one sentence."""
    used, out = set(), []
    for c in creatures:
        pool = _pet_pool(c.get("species", ""))
        if not pool:
            continue
        fresh = [t for t in pool if t not in used] or pool
        template = random.choice(fresh)
        used.add(template)
        name = c.get("name", "")
        reaction = _fill_pet_response(template, name).rstrip(". ")
        # A group message has to say WHO did what -- so if this species' pool
        # doesn't weave the name in (the auto-picked fallback responses don't),
        # lead with it, so 'pet everyone' reads "Willover nuzzles you back",
        # never a nameless blur of who-knows-which-creature.
        if name and name not in reaction:
            reaction = f"{name} {reaction[:1].lower()}{reaction[1:]}" \
                if reaction else name
        out.append(reaction)
    return out


# `list` is a deliberate enumeration, so it can show more names than a care
# reply before it caps and tallies the rest -- but still bounded, not 9 KB.
_LIST_ROLL_CALL_MAX = 15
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


def _pet_reactions_phrase(cared):
    """The reaction portion of a bulk-care reply -- named and warm for a small
    group, summarised for a big one so it never becomes a wall. Returns '' for
    an empty list (caller supplies its own fallback)."""
    n = len(cared)
    if n == 0:
        return ""
    if n <= _ROLL_CALL_MAX:
        return _join_readable(_pet_reactions_for(cared))
    # Many: two flavour reactions, then a warm blanket over the rest.
    #
    # Sampled, not the first two. The WORDS were already random, but the
    # speakers were cared[:2] -- save order -- so the same two animals spoke
    # every time you tended a big room, and the other fifty-nine never said
    # anything at all. In a park where most groups are far past the roll-call
    # cap that means most of your animals are permanently silent, which is a
    # strange thing for a game about noticing them.
    lead = _join_readable(_pet_reactions_for(random.sample(cared, 2)))
    # No mood word on the end. "and 1555 others settle in around you,
    # content" reads as a status report on 1555 animals -- a claim about
    # every one of them, when what actually happened is that you tended them.
    # The settling IS the warm part; the label was doing nothing but
    # inviting the reader to check whether it was true.
    return _say("care_others_settle",
                "{lead}, and {n} others settle in around you",
                lead=lead, n=n - 2)


# The "beloved" tier — matches _mood_word. Affection is clamped at 1.0, and it
# does NOT decay in the village/den, so a patient carer WILL get a sanctuary
# creature all the way there. The catch was that petting never SHOWED the
# climb, so it read as futile. These two helpers put the number back in the
# reply — recognition of progress, the same accommodation the parser got.
_BELOVED_AFFECTION = 0.9


def _affection_note(cat, before_bond, who=""):
    """A short, warm note after a single pet -- about the BOND, in words.

    It used to report affection as a percentage climbing toward 100%, but that
    number is care: shared, and empty again in six hours, so the progress it
    showed was a treadmill. The bond is what actually grew, it belongs to this
    keeper, and it never goes back down -- so that's what gets said, and no
    number, because a number invites completing it and a word invites noticing."""
    name = cat.get("name", "They")
    after_bond = tff_engine.bond_with(cat, who)
    # Compare TIERS (stable keys), print WORDS (the player's, from
    # park_words/how_close.txt). Comparing the printed words would mean that
    # renaming 'beloved' quietly changed which sentence you got.
    now_tier = tff_engine.bond_tier(after_bond)
    was_tier = tff_engine.bond_tier(before_bond)
    now_word = tff_engine.bond_word(after_bond)
    if now_tier != was_tier:
        if now_tier == "beloved":
            return _say("bond_now_beloved",
                        " {name} is {word} to you now.", name=name,
                        word=now_word)
        return _say("bond_deepened",
                    " You and {name} are {word} now.", name=name, word=now_word)
    if now_tier == tff_engine.BOND_STRANGER:
        return _say("bond_first_touch", " {name} is getting to know you.",
                    name=name)
    return ""


def _crossing_callout(crossed, one_key, many_key, one_dflt, many_dflt):
    """Name the creatures that just crossed a line, or summarise past the
    roll-call cap so a mass crossing doesn't rebuild the wall these callouts
    exist to prevent. '' when nobody crossed.

    Both callouts used to build their sentence with an f-string, which meant a
    milestone the player reads constantly was one of the few lines they could
    not reword."""
    if not crossed:
        return ""
    if len(crossed) > _ROLL_CALL_MAX:
        return _say(many_key, many_dflt, who=_join_readable(crossed[:2]),
                    n=len(crossed) - 2)
    return _say(one_key, one_dflt, who=_join_readable(crossed),
                verb=("is" if len(crossed) == 1 else "are"))


def _beloved_callout(cared, before_map):
    """Name any creatures that just crossed into 'beloved' during a bulk care,
    so a group care still surfaces a reachable milestone instead of a wall of
    unchanging mood words."""
    crossed = [c.get("name", "one") for c in cared
               if c.get("affection", 0.5) >= _BELOVED_AFFECTION
               and before_map.get(c.get("id"), 0.5) < _BELOVED_AFFECTION]
    return _crossing_callout(
        crossed, "care_now_beloved", "care_now_beloved_many",
        " {who} {verb} beloved now!",
        " {who} and {n} others are beloved now!")


def _content_callout(cared, before_map, room=None):
    """Name any creatures that just stopped being lonely.

    Crossing OUT of lonely is the milestone that was missing. Reaching
    'beloved' got a callout and this didn't, so the one change a player most
    wants to hear about -- someone is no longer lonely -- was reported only as
    a mood word buried in a list, if it was visible at all. It's the same
    shape of moment, and it deserves the same sentence.

    Company counts, exactly as it does everywhere else: a creature with family
    beside them was never lonely, so they can't stop being it."""
    # Takes either a plain list of creatures or the (creature, location) pairs
    # the bulk-care paths already hold. A group can span rooms, so company has
    # to be asked per creature, in the room that creature is actually in --
    # one shared room index would answer for the wrong room.
    idx_cache = {}
    crossed = []
    for entry in cared:
        c, loc = entry if isinstance(entry, tuple) else (entry, room)
        company = False
        if isinstance(loc, dict):
            key = id(loc)
            if key not in idx_cache:
                idx_cache[key] = tff_engine.room_company_index(loc)
            company = tff_engine.has_company(c, loc, idx_cache[key])
        was = before_map.get(c.get("id"), 0.5)
        if (_mood_word_for(was, company=company) == "lonely"
                and _mood_word_for(c.get("affection", 0.5),
                                   company=company) != "lonely"):
            crossed.append(c.get("name", "one"))
    return _crossing_callout(
        crossed, "care_no_longer_lonely", "care_no_longer_lonely_many",
        " {who} {verb} settled now.",
        " {who} and {n} others are settled now.")




def _meter_label(room_type, key):
    for m in (ROOM_TYPES.get(room_type, {}) or {}).get("meters", []):
        if m.get("key") == key:
            return m.get("label", key.title())
    return key.title()


def _room_at_a_glance(room):
    """A crowded room in a couple of lines instead of a roll call.

    A room view used to read out a dozen residents in full -- name, age, care
    percentage, breeding status, each -- every time you looked. Moss's little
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


def _describe_room(room, heading=True):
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
    meters = room.get("meters", {})
    if meters:
        parts = [f"{_meter_label(rtype, k)} {_meter_word(v)}"
                 for k, v in meters.items()]
        lines.append("  " + _say("room_care", "Care: {meters}.",
                                 meters=", ".join(parts)))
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


def _actions_hint():
    # Short, and pointing somewhere. This used to list seven verbs of
    # twenty-eight and stop -- Moss: "Surely it should point you to help, the
    # commands list is huge, with a section on, like, you can teach that x means
    # y". A handful of examples is enough to unstick someone; the full list is
    # one word away, and so is adding a word of your own.
    return _say(
        "miss_actions_hint",
        "You can: look, adopt <animal>, care for <room>, move <creature> to "
        "<room>. Say 'help' for everything I do, 'help <word>' for one of "
        "them, or teach me your own: teach <your word> = <a word I know>.")


def _help_text(topic=""):
    """Everything the game does -- built from tff_grammar, not hand-listed.

    The block this replaced was forty-five hand-written lines, and it drifted:
    it still advertised "breed all - every room at once" hours after that was
    deliberately retired, and named fifteen verbs when the game had twenty-eight.
    dev/grammar_sheet_smoke.py holds the table against the real dispatch, so a
    verb cannot exist without appearing here.

    `topic` answers about ONE verb ('help move'). Moss, on the short list the
    game offers when it doesn't know a word: "Surely it should point you to
    help, the commands list is huge, with a section on, like, you can teach that
    x means y". Both halves of that are here -- and dumping twenty-eight lines
    at someone who asked about one thing is its own kind of unhelpful.
    """
    words = tff_vocab.verb_word_map()
    notes = tff_vocab.verb_notes(_vocab_dir(),
                                 tff_grammar.default_verb_notes())
    if (topic or "").strip():
        one = tff_grammar.render_help(words, topic=topic, notes=notes)
        if one:
            return one
        return _say("help_no_such_word",
                    "I don't know '{word}' as something I do. Say 'help' on "
                    "its own for the whole list.", word=topic.strip())
    # The four blocks under the verb table. Each is its own message so you can
    # reword one without holding the other three in your head -- and so a
    # blanked one simply goes away, which is how you'd turn a section off.
    tail = [_say("help_intro_extras",
                 "  Some things worth knowing about, that aren't their own "
                 "word:\n"
                 "      look memorial      everyone who grew up and left for "
                 "the wild\n"
                 "      look expecting     pairs who are going to have babies\n"
                 "      make a new critter invent your own animal (I'll ask a "
                 "few things)\n"
                 "      make a new room    invent a kind of room for them to "
                 "live in\n"
                 "      let <animal> live in <room>   welcome a species into "
                 "a room"),
            _say("help_groups",
                 "  Groups: pick by age (baby / adult / elder), sex (male / "
                 "female),\n"
                 "  mood (lonely), species, or room -- 'all the lonely adult "
                 "cats',\n"
                 "  'everyone in <room>'."),
            _say("help_your_words",
                 "  YOUR WORDS. Teach me one any time:\n"
                 "      teach <your word> = <a word I know>      (teach fuss "
                 "= pet)\n"
                 "  It goes straight into park_words/actions.txt, where you "
                 "can reword\n"
                 "  it, delete it, or turn it off. Room nicknames live in "
                 "rooms.txt\n"
                 "  and 'make' words in create.txt. Say 'words' to see the "
                 "files."),
            _say("help_one_word",
                 "  Say 'help <word>' for one thing on its own -- 'help "
                 "move'.")]
    table = tff_grammar.render_help(
        words,
        notes=notes,
        intro=_say("help_table_intro",
                   "Type a command in plain words. <angle brackets> are yours "
                   "to fill in; [square brackets] can be left out."))
    return "\n\n".join([table] + [t for t in tail if t.strip()])


# ----- resolvers (forgiving name matching) ------------------------------ #











# Verbs where '<verb> <one name>' is a complete command on its own, so when we
# ask the model to pick one we can show it an exact example. (move / rename /
# convert take a second argument, so they get the question without an example.)
def _simple_target_verbs():
    """Verbs where '<verb> <one name>' is a complete command, so we can show an
    exact example when asking which one they meant.

    Derived from the live verb groups rather than a hand copy -- the copy went
    stale the moment anyone added a care word or turned 'examine' off, and then
    the example we printed used a word the game no longer answered to."""
    off = _disabled_verbs()
    out = set()
    for group in ("look", "care", "breed", "expand"):
        out |= {w for w in tff_vocab.VERB_GROUPS[group] if w not in off}
    return out




def _going_verbs():
    """Verbs that move YOU somewhere, where 'all' is not an answer.

    Derived from the live verb group, never a hand copy -- see
    _simple_target_verbs for the same reasoning and the same bug it avoids.
    """
    off = _disabled_verbs()
    return {w for w in tff_vocab.VERB_GROUPS.get("go", ()) if w not in off}


def _ambiguity_reply(verb, amb):
    """Turn an _Ambiguous into the question the kin (or the human) answers."""
    # Two messages, not one sentence, because the second half is not always
    # TRUE. "Or say 'all' for every one" is good advice for care or breed and
    # nonsense for go -- you cannot stand in two rooms -- and 'all' answered
    # after `go to the cottages` replied "there's no list open just now",
    # which is the park offering a word it then doesn't know. Exactly the
    # fault the areas fix in this same commit was about, reintroduced by
    # reusing the standard question for a verb it didn't fit.
    #
    # The 'go' words come from the live verb group rather than a hand-written
    # list, same reasoning as _simple_target_verbs: a copy goes stale the
    # moment somebody teaches a new word for going somewhere, and then the
    # advice is wrong again for exactly one verb nobody thought about.
    reply = _say("ambiguous_which", "Which {kind} did you mean - {options}? "
                 "Say it again naming just one.",
                 kind=amb.kind, options=_join_or(amb.options))
    if verb not in _going_verbs():
        reply += " " + _say("ambiguous_or_all", "Or say 'all' for every one.")
    if getattr(amb, "too_many", 0):
        # More matched than we read out. Still a question -- naming one still
        # resolves it -- with the size of the pile stated rather than poured
        # out. Seventeen names is not a choice anybody can hold in their head,
        # but "17 match" tells you the fragment was too short, which is the
        # thing you actually needed to know.
        reply += " " + _say("ambiguous_count", "({count} match '{word}'.)",
                            count=amb.too_many,
                            word=getattr(amb, "word", "") or "that")
    if verb in _simple_target_verbs() and amb.options:
        reply += " For example: %s %s." % (verb, amb.options[0])
    return reply








# ----- learned vocabulary (the game picks up new words over time) ------- #
#
# The parser starts knowing only its built-in verbs and species. When it meets
# a word it doesn't know ('stroke', 'bunny'), it asks once -- 'did you mean
# pet?' / 'which animal is that?' -- and on a CONFIRMED answer it runs the
# command AND writes the word down, so it never has to ask again. Like a kid
# working out that several words point at the same thing. The learned map lives
# in user_data/aliases.json (shared across every park, git-ignored, a plain
# editable file). Only a confirmed answer is ever learned -- a guess on its own
# is never recorded, so a wrong turn can't quietly poison the vocabulary.

# Verb groups the dispatcher matches on. Kept as named constants so the
# dispatcher, the known-word validator, and known_verbs() (park mode) can never
# drift apart. Affection words a kin naturally emotes (*feeds*, *holds*,
# *cuddles*, *snuggles*, *nuzzles*) all resolve to `care`, so a relational kin's
# park emotes land as real moves without it having to leave its own voice.
_LOOK_VERBS = frozenset(tff_vocab.VERB_GROUPS["look"])
_MOVE_VERBS = frozenset(tff_vocab.VERB_GROUPS["move"])
# 'you are here' navigation: step INTO a room (_GO), back OUT to the park
# (_LEAVE). These are your standing spot, remembered per player -- they carry
# NO creatures (that's 'move'). 'go to'/'enter'/'visit'/'head to' also route
# here via the phrasing rewrites (which used to alias them to 'look').
_GO_VERBS = frozenset(tff_vocab.VERB_GROUPS["go"])
_LEAVE_VERBS = frozenset(tff_vocab.VERB_GROUPS["leave"])
# Whole-line 'where do I stand' questions -- answered with your current room.
_WHERE_QUERIES = frozenset(
    w for w, t in tff_vocab.LOOKING_WORDS.items() if t == "whereami")


def _looking_words(target):
    """The live set of looking words meaning `target` ('park' / 'here' /
    'whereami'), built-ins merged with the editable park_words/looking.txt.
    Read fresh each call so a hand-edit lands on the next line typed."""
    merged = tff_vocab.looking_words(_vocab_dir())
    return {w for w, t in merged.items() if t == target}
# 'look <word>' words that force the WHOLE-PARK overview even when you're
# standing in a room, and words that force your CURRENT room. Bare 'look' shows
# your room when you're in one, the overview when you're in the park.
# Derived from tff_vocab.LOOKING_WORDS, which seeds the editable
# park_words/looking.txt (add a word, 'word = off', translate). Kept as names
# for the vocab ratchet; the live reads go through _looking_words() below so a
# hand-edit lands next turn.
_PARK_VIEW_WORDS = frozenset(
    w for w, t in tff_vocab.LOOKING_WORDS.items() if t == "park")
_HERE_VIEW_WORDS = frozenset(
    w for w, t in tff_vocab.LOOKING_WORDS.items() if t == "here")


def is_look(text):
    """True if `text` only LOOKS at the park rather than changing it.

    Public because every co-op player needs the same answer to "is this worth
    telling the others about?" -- looking is not doing, and a shared feed full
    of "Wren looked" drowns the moves that matter. It matters most for a kin
    loop, which looks at the park at the start of every single turn.

    Lives here, in the text layer both the console and the kin-side host run
    their commands through, because this word-list had already been copied
    three times (tff_client._LOOK -- which had drifted to include "status" --
    plus two sets in this file) and a fourth copy in a different repo would
    have been the one that rotted quietly."""
    parts = (text or "").strip().split()
    return bool(parts) and parts[0].lower().strip(".,!?") in (
        _LOOK_VERBS | {"status"})
# The core, documented care commands -- the ones wired to the care ACTION and
# advertised in help. These stay in code because they're what the game actually
# *does*; the many natural touch/affection SYNONYMS (stroke, scoop, reach, ...)
# are NOT hard-coded -- they ship as editable lines in the vocabulary file
# (see _DEFAULT_CARE_SYNONYM_FORMS / _VOCAB_TEMPLATE) so an operator can change,
# delete, or extend them without touching code.
_CARE_VERBS = frozenset(tff_vocab.VERB_GROUPS["care"])
# The care VERB decides WHAT you touch. 'pet'/'hold' = creatures only;
# 'refill'/'fill'/'top up'/'feed'/'clean'/'water' = meters only; everything else
# ('care'/'tend') = both. So 'refill all' tops up meters and 'pet everyone'
# gives affection, each doing just its own side.
_AFFECTION_CARE_VERBS = frozenset(tff_vocab.AFFECTION_CARE_WORDS)
_METER_CARE_VERBS = frozenset(tff_vocab.METER_CARE_WORDS)


def _care_mode(verb):
    if verb in _AFFECTION_CARE_VERBS:
        return "affection"
    if verb in _METER_CARE_VERBS:
        return "meters"
    return "both"


def sound_cue_for(command, reply):
    """Name the sound a command's OUTCOME should play (matching a file in
    assets/sounds/), or None for a quiet action. The play layer is headless --
    it never plays sound itself; it just NAMES the cue, so a front-end with
    audio (the console, an audio port) plays the right one. Used both for a
    player's own move and for another player's / an AI's move arriving in the
    feed (pass command="" and the feed text as reply -- it reads the '> line').

    Outcome-driven (reads the reply) so a breed that failed sounds different
    from one that made a litter, with the command verb as a tie-breaker."""
    reply = reply or ""
    rl = reply.lower()
    src = (command or "").strip()
    if not src:                       # feed text -> pull the '> command' line
        for line in reply.splitlines():
            if line.strip().startswith(">"):
                src = line.strip().lstrip("> ").strip()
                break
    verb = src.split(None, 1)[0].lower().strip(".,!?") if src else ""

    # Looking / listing is passive -- no sound (the desktop doesn't chime on a
    # look either). Feed entries are never pure looks (the server filters them).
    if verb in _LOOK_VERBS or verb in _LIST_VERBS:
        return None

    # NOTHING HAPPENED -> no success cue, before any keyword match. A fumble
    # reply QUOTES THE PLAYER'S WORD back ("I don't know 'expecting' yet"), so
    # every keyword test below would otherwise match on the player's own input:
    # `pet expecting` played the pending-litter chime over an error message.
    # The verb-driven cues at the bottom already guarded on this; the keyword
    # ones above them did not, which is the whole bug.
    if _reply_is_nonaction(rl):
        return None

    # A new litter / conception is the big happy beat.
    if any(k in rl for k in ("litter arrived", "a litter of", "new litters in",
                             "conceived", "babies are on the way",
                             "new baby", "new babies")):
        return "breed_success"
    # A breed that couldn't happen (resting, too young/old, low care, no pair).
    if verb in _BREED_VERBS or "breed" in rl:
        if any(k in rl for k in ("didn't conceive", "resting after",
                                 "still bonding", "still growing", "too young",
                                 "past breeding age", "too old", "no breeding pair",
                                 "too low to breed", "needs caring for")):
            return "breed_fail"
    # Overflow young waiting at the den — a gentle arrival.
    if "waiting at" in rl or "waiting for a room" in rl:
        return "arrival"
    # Adoption / welcome.
    if "welcomed" in rl or "home from the moment" in rl:
        return "welcome"
    # The expecting view / a pending-litter summary.
    if "expecting" in rl or "going to have babies" in rl:
        return "expecting_summary"
    # Affection vs meters, by the verb the player used -- BUT the verb alone is
    # not proof anything happened. 'refill all meaters' (a typo) comes back
    # "I couldn't find a meter called 'meaters'", yet the verb is 'refill', so
    # the care chime used to fire over a pure miss. Only let the VERB trigger a
    # success cue when the reply isn't a fumble; a positive outcome PHRASE
    # ("settles under your hand", "topped up") still speaks for itself.
    # (breed_fail above is a deliberate "it didn't work" sound and is handled
    # by its own phrases before we get here -- this guard is success cues only.)
    positive_pet = "settles under your hand" in rl
    positive_care = ("cared for" in rl or "topped up" in rl
                     or "refilled all care meters" in rl
                     or "refilled all the care meters" in rl)
    acted = not _reply_is_nonaction(rl)
    if positive_pet or (verb in _AFFECTION_CARE_VERBS and acted):
        return "pet"
    if positive_care or (verb in _CARE_VERBS and acted):
        return "care"
    return None


# The stems every "nothing happened" reply starts from -- did-you-mean prompts,
# refusals, empty-target notes. Grounded in the actual fumble vocabulary in this
# file (the _say defaults and the _did_you_mean_* / "There's no ..." returns),
# not guessed. A success reply never contains these, so gating a success cue on
# "none of these present" can't silence a real action.
_NONACTION_STEMS = (
    "i don't know", "i couldn't find", "i couldn't tell", "did you mean",
    "there's no ", "there are no ", "there isn't", "there's nowhere",
    "there's no one", "no room for", "build one first", "i'm not sure",
    "i don't have", "i don't see", "i can't point",
)

# The same judgement, made by NAME. Every registered message whose shipped
# default reads like one of the stems above is a refusal, and stays one however
# the player rewords it. Worked out once, from the wording in the code, so a
# rewritten announcements.txt can't change the answer. See the note above
# `_TURN_KEYS` in tff_play_core for why this exists.
_NONACTION_KEYS = keys_saying(_NONACTION_STEMS)

# The play log's own, slightly different, question: did this turn FIGHT the
# player? Same trick, a different list of stems (tff_playlog owns those, and
# they include "which room did you mean?", which is friction even though it's
# answerable). Built here because tff_playlog deliberately imports nothing.
_STUCK_KEYS = keys_saying(tff_playlog.STUCK_MARKERS)


def _turn_was_stuck(reply):
    """True when this turn refused, missed, or had to ask -- decided by which
    messages the park sent, with the plain-string wording match behind it."""
    return turn_said_any(_STUCK_KEYS) or tff_playlog.looks_stuck(reply)


def _reply_is_nonaction(reply_lower):
    """True when the reply is a fumble / prompt / refusal -- i.e. nothing in the
    park actually changed. Used to keep a success sound from playing over a
    'I couldn't find that' when the command VERB alone would have triggered one.

    Asks which messages were SENT this turn first; the wording match stays as a
    second pass, because a handful of refusals are still plain strings in the
    code rather than lines in the words file -- and a string in the code can't
    be reworded, so reading it is safe."""
    if turn_said_any(_NONACTION_KEYS):
        return True
    rl = (reply_lower or "").lstrip()
    return any(stem in rl for stem in _NONACTION_STEMS)
# 'welcome' is NOT hard-coded here -- it ships as an editable line
# (welcome = adopt) in park_words/actions.txt, so the operator owns it and can
# add their own ('rehome = adopt', 'take-in = adopt'). See _DEFAULT_ADOPT_
# SYNONYM_FORMS / _ACTIONS_TEMPLATE. The "welcome someone new" object phrase is
# likewise an editable list (park_words/newcomers.txt), not a frozen set.
# All derived from tff_vocab.VERB_GROUPS -- the single source (see there). The
# comments that explained each set live with the words in tff_vocab now.
_ADOPT_VERBS = frozenset(tff_vocab.VERB_GROUPS["adopt"])
_DIG_VERBS = frozenset(tff_vocab.VERB_GROUPS["dig"])
_BUILD_VERBS = frozenset(tff_vocab.VERB_GROUPS["build"])
_BREED_VERBS = frozenset(tff_vocab.VERB_GROUPS["breed"])
_RENAME_VERBS = frozenset(tff_vocab.VERB_GROUPS["rename"])
_EXPAND_VERBS = frozenset(tff_vocab.VERB_GROUPS["expand"])
# 'list' / 'show me the ...' -- round up a GROUP and describe it, rather than
# treating the words as one thing to look at (which failed as "I don't see X").
_LIST_VERBS = frozenset(tff_vocab.VERB_GROUPS["list"])
_CONVERT_VERBS = frozenset(tff_vocab.VERB_GROUPS["convert"])
# Editing a critter or room you already made. Lots of words mean this, and
# people don't all reach for the same one -- so it's a generous set.
_EDIT_VERBS = frozenset(tff_vocab.VERB_GROUPS["edit"])
# Ambiguous verbs that can mean EITHER edit OR convert: 'change/turn X into Y'
# retypes a room; 'change X' (no 'into') opens the editor. Routed by the
# ' into ' separator at dispatch time, so 'change its colours' edits but
# 'change the pond into a glade' converts.
_CHANGE_VERBS = frozenset(tff_vocab.VERB_GROUPS["change"])
_AUTOBREED_VERBS = frozenset(tff_vocab.VERB_GROUPS["autobreed"])
# Give everyone their own name back. Deliberately NOT in _EDIT_VERBS: 'fix'
# there means "open the editor for this critter", and this takes no target.
_TIDY_VERBS = frozenset(tff_vocab.VERB_GROUPS["tidy"])
_HELP_VERBS = frozenset(tff_vocab.VERB_GROUPS["help"])








# The structural words of 'let mice live in the barn' now live in
# park_words/living_frame.txt (seeded from _DEFAULT_LIVING_FRONT /
# _DEFAULT_LIVING_MID in tff_play_core). Read through _load_living_frame.
_LIVING_FRAME_CACHE = {"mtime": None, "data": None}


def _load_living_frame():
    """Read living_frame.txt -> (start_words, middle_words).

    Falls back to the shipped defaults if the file is missing or says nothing,
    so a park with an empty file still understands 'let mice live in the barn'
    rather than silently losing the sentence.
    """
    path = _vocab_living_frame_path()
    _seed_file(path, _LIVING_FRAME_TEMPLATE)
    try:
        mt = path.stat().st_mtime
    except OSError:
        mt = None
    if _LIVING_FRAME_CACHE["data"] is not None and _LIVING_FRAME_CACHE["mtime"] == mt:
        return _LIVING_FRAME_CACHE["data"]
    # Start from the shipped words so a REMOVAL has something to remove. Read
    # as a pure list of additions, 'some = off' would simply be an unrecognised
    # target and get skipped -- which is what the first version did, and it
    # looked like it worked because adding still did.
    start, mid = set(_DEFAULT_LIVING_FRONT), set(_DEFAULT_LIVING_MID)
    off = tff_vocab.off_words(_vocab_dir())
    for w, v in (_read_word_map(path) or []):
        v = (v or "").strip().lower()
        if v in off:
            # Removing a word here is how you get a NAME back: a word the
            # sentence steps over is a word a room or creature cannot be
            # found by in that sentence.
            start.discard(w)
            mid.discard(w)
        elif v == "start":
            start.add(w)
        elif v == "middle":
            mid.add(w)
    data = (frozenset(start), frozenset(mid))
    _LIVING_FRAME_CACHE["mtime"], _LIVING_FRAME_CACHE["data"] = mt, data
    return data

# Named views the game ALREADY talks about in its announcements ('X pairs are
# expecting', 'In memory ...') plus the catalogs 'look' and 'list' surface --
# the words that route TO those views were hard-coded in three places
# (look/list/_resolve_collective) with no way for an operator to add their own
# ('the fallen', 'up-the-duff'). These SEED park_words/views.txt; the file wins
# thereafter. Right-side must be one of _VALID_VIEW_TARGETS -- an unresolved
# line is skipped. See _load_view_words / _views_template.
_VALID_VIEW_TARGETS = frozenset(
    ("expecting", "memorial", "species", "rooms", "room_types", "meters",
     "village", "den"))


# Movement phrases whose meaning is now FIXED to navigation, no matter what an
# older phrasings.txt (seeded back when they meant 'look') still says. The
# loader forces these -> 'go' / 'leave', so a live park doesn't strand the
# feature behind a stale file the player never edited. Players can still ADD
# their own movement synonyms ('wander to = go'); only these built-ins are
# pinned.
# Derived from tff_vocab.GOING_PHRASES, which seeds the editable
# park_words/going.txt. Kept as names for the vocab ratchet; the live read is
# inside _force_movement so a hand-edit lands next turn.
_MOVE_IN_PHRASES = frozenset(
    p for p, t in tff_vocab.GOING_PHRASES.items() if t == "in")
_MOVE_OUT_PHRASES = frozenset(
    p for p, t in tff_vocab.GOING_PHRASES.items() if t == "out")

# 'the little ones' / 'little guys' / 'wee ones' are the BABY age-group, not the
# whole park -- rewritten to the stage word 'babies' so they scope like a group.
_LITTLE_ONES_RE = re.compile(
    r"\b(?:little|wee)\s+(?:ones|one|guys|gals|folk|folks|uns)\b", re.I)




# Number words the count prefix understands ('two cats', 'a few hens').
# 'couple' is deliberately absent -- it's a count only in 'a couple OF ...'
# (handled in _peel_count); bare 'couple(s)' is a bond word above.
def _number_words():
    """Word -> count, from tff_vocab merged with the editable numbers.txt
    (translate them, add your own, turn one off). Read fresh each call so a
    hand-edit lands next turn. Plain digits are handled directly by the callers;
    this is the WORDS for counts."""
    return tff_vocab.number_words(_vocab_dir())


def _little_words():
    """The little words the parser steps over ('the', 'into', 'my'), merged
    with the editable park_words/little_words.txt. Read fresh each call so a
    hand-edit lands next turn, like every other word file."""
    return tff_vocab.little_words(_vocab_dir())


def _joining_words():
    """The words that join two things in one command ('move X TO Y'), merged
    with the editable park_words/joining_words.txt."""
    return tff_vocab.joining_words(_vocab_dir())


def _peel_count(tokens):
    """If `tokens` leads with a count -- a digit ('3'), a number word ('two',
    'a few') or 'a couple of' -- return (limit, remaining_tokens); else
    (None, tokens). Leading 'a'/'an'/'the' should already be stripped by the
    caller (they're group fillers)."""
    if not tokens:
        return None, tokens
    first = tokens[0].lower().strip(".,")
    if first.isdigit():
        return max(1, int(first)), tokens[1:]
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
        or t in _species_sex_words()
        or _as_room_type(t) is not None
        or _resolve_species(t) is not None
    )


def _group_vocabulary():
    """Every word the group system understands, as one flat set: the filters
    (sex / age / mood / bond), 'everyone'-ish words, and each species by name
    and in the plural. Used only to GUESS at a typo -- resolution stays exact.
    """
    vocab = set()
    for group in (_sexw(), _stagew(), _moodw(), _bondw()):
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
    generic miss and (worse) got answered with a guess about rooms. Moss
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
    if all(_is_group_vocab_token(t) for t in filt):
        return lead
    return None


def _creature_matches(cat, filters, room=None):
    """True when `cat` satisfies every attribute in `filters` (a dict with any
    of 'sex', 'stage', 'mood', 'species')."""
    if "sex" in filters:
        sex_val = "F" if cat.get("sex") == "F" else "M"
        if sex_val != filters["sex"]:
            return False
    if "stage" in filters and _stage_word(cat) != filters["stage"]:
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


# baby/adult/elder plurals now live with every other awkward plural in
# park_words/plurals.txt -- read through tff_engine.pluralize().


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
    stage_word = labels.get(("stage", filters.get("stage")),
                            filters.get("stage"))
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
        noun = labels[("group", "ones")] if ("mood" in filters
                                             or "bond" in filters)             else labels[("group", "creatures")]
    label = _say("group_label_all", "all the {what}",
                 what=" ".join(adjs + [noun]))
    return (_say("group_label_in", "{label} in {where}", label=label,
                 where=location_label) if location_label else label)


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


def _learn_setting_word(word, dial):
    """Write 'word = dial' into settings.txt. False if it's already there.

    Appended, never inserted, and the shipped lines are left exactly as they
    are -- this ADDS a name for a dial rather than renaming it, so the park
    answers to both. Renaming outright is still editing the shipped line by
    hand, which is the documented way and stays true.
    """
    path = _vocab_dir() / "settings.txt"
    try:
        existing = path.read_text(encoding="utf-8")
    except OSError:
        return False
    for line in existing.splitlines():
        if tff_engine.entry_key(line) == word:
            return False
    try:
        with open(path, "a", encoding="utf-8") as f:
            if not existing.endswith("\n"):
                f.write("\n")
            f.write("%s = %s\n" % (word, dial))
    except OSError:
        return False
    return True


def _learn_mute_word(word, key):
    """Write 'word = key' into mute_targets.txt. False if it's already there.

    Same shape as `_learn_setting_word` next door, and here for the same
    reason: `teach` knew about verbs, animals and dials, and a kind of NOISE is
    none of those -- so `teach ambient = ambient observations` came back "I
    don't know 'ambient observations' myself" about a phrase the park had
    printed at her one line earlier. Appended, never inserted."""
    path = _vocab_dir() / "mute_targets.txt"
    try:
        existing = path.read_text(encoding="utf-8")
    except OSError:
        return False
    for line in existing.splitlines():
        if tff_engine.entry_key(line) == word:
            return False
    try:
        with open(path, "a", encoding="utf-8") as f:
            if not existing.endswith(chr(10)):
                f.write(chr(10))
            f.write("%s = %s%s" % (word, key, chr(10)))
    except OSError:
        return False
    return True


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

# The yes/no words live in tff_vocab.AFFIRM_WORDS / DENY_WORDS and are seeded
# into park_words/answers.txt, where they can be added to, repointed, or turned
# off. Read them through _affirm_words() / _deny_words() -- never hold a copy,
# or a word the player turned off keeps working in whichever spot kept the copy.
# Ways to pick one of the offered guesses ('the first one', 'that one') now
# live in park_words/picking.txt -- read via _picking_words().


def _vocab_answers_path():
    return _vocab_dir() / "answers.txt"


def _load_answer_words():
    """{'yes': {words}, 'no': {words}} from park_words/answers.txt, merged with
    the built-ins in tff_vocab -- which the file may add to, repoint, or turn
    OFF. Read fresh each turn."""
    return tff_vocab.answer_words(_vocab_dir())


def _affirm_words():
    return _load_answer_words()["yes"]


def _deny_words():
    return _load_answer_words()["no"]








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

    It used to go into user_data/aliases.json, and Moss put her finger on why
    that was wrong: "Shouldn't teaching the game write words to the file
    already?" It should. A word in the JSON is one she cannot see in
    park_words/, cannot reword, and -- the part that matters -- cannot turn off,
    because `word = off` only works in the text files. So every word the game
    learned from her was a word she could not un-teach without someone editing
    JSON on her behalf, which is the exact situation park_words exists to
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


# ── Hand-editable vocabulary file ──────────────────────────────────────────────
# A plain-text list the operator edits directly (no JSON), so new words can be
# added in bulk without teaching them one at a time or editing code. Same shape
# as the teach command: 'word = meaning', one per line, '#' comments ignored.
# Purely ADDITIVE -- it can't override or remove a built-in word. Read fresh
# every turn, so a hand-edit lands on the very next emote (no restart).





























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
        raw = path.read_text(encoding="utf-8")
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


def _load_group_words():
    """Read park_words/groups.txt: 'my word = a known group' per line ->
    {phrase_lower: target}. The target is a group word the filter parser already
    understands (babies / adults / elders / males / females / lonely / happy /
    beloved / paired / single). Applied as a text rewrite in
    _parse_collective_scope, so a player can name any kind of creature in their
    own words. Read fresh each call; bad lines skipped."""
    path = _vocab_groups_path()
    _seed_file(path, _groups_template())
    out = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, target = line.split("=", 1)
        # Store article-stripped ('the oldies' -> 'oldies') so it matches
        # whether or not a command already peeled a leading 'the' (the care /
        # look dispatch does), exactly like room nicknames.
        word = _strip_lead(word.strip().lower(), ("the", "a", "an")).strip()
        target = target.strip().lower()
        if word and target:
            out[word] = target
    return out

























_GROUPING_CACHE = {"mtime": None, "data": None}













_QUESTIONS_CACHE = {"mtime": None, "data": None}


def _load_question_map():
    """Read questions.txt (seed on first access) -> {typed phrase: command}.
    Whole-line matches only, so a phrase can't accidentally eat part of a real
    command. Empty file = nothing extra, which is the shipped state."""
    path = _vocab_questions_path()
    _seed_file(path, _questions_template())
    try:
        mt = path.stat().st_mtime
    except OSError:
        mt = None
    if _QUESTIONS_CACHE["data"] is not None and _QUESTIONS_CACHE["mtime"] == mt:
        return _QUESTIONS_CACHE["data"]
    # The shipped questions are the base, and the file overlays them: a line
    # changes one, a new line adds one, 'phrase = off' removes one. Before
    # this they were patterns in code and the file could only ADD -- so the
    # forty-odd ways of asking the game already knew were invisible and
    # permanent, which is the opposite of what a file of your own phrasings is
    # for.
    data = {p.strip(" .,!?").lower(): c
            for p, c in tff_play_core.DEFAULT_CATALOG_QUESTIONS}
    for w, v in (_read_word_map(path) or []):
        key = (w or "").strip(" .,!?").lower()
        if not key:
            continue
        if (v or "").strip().lower() in tff_vocab.off_words(_vocab_dir()):
            data.pop(key, None)
        else:
            data[key] = v
    _QUESTIONS_CACHE["mtime"], _QUESTIONS_CACHE["data"] = mt, data
    return data





_POLITENESS_CACHE = {"mtime": None, "data": None}


def _load_politeness_re():
    """Read politeness.txt (seed on first access) -> a compiled regex that
    strips a polite preamble. Built FROM the file, so adding 'be a dear and'
    is a line of plain text. Falls back to the shipped phrases."""
    path = _vocab_politeness_path()
    _seed_file(path, _POLITENESS_TEMPLATE)
    try:
        mt = path.stat().st_mtime
    except OSError:
        mt = None
    if _POLITENESS_CACHE["data"] is not None and _POLITENESS_CACHE["mtime"] == mt:
        return _POLITENESS_CACHE["data"]
    phrases = [w for w, v in (_read_word_map(path) or []) if v == "command"]
    if not phrases:
        phrases = list(_DEFAULT_POLITE_LEADS)
    # Longest first so 'can you' wins over 'can'; whitespace between words is
    # flexible and apostrophes optional, matching how people actually type.
    alts = []
    for ph in sorted(set(phrases), key=len, reverse=True):
        words = [re.escape(w).replace("'", "'?") for w in ph.split()]
        if words:
            alts.append(r"\s+".join(words))
    rx = re.compile(r"^\s*(?:" + "|".join(alts) + r")\b[\s,]*", re.I)
    _POLITENESS_CACHE["mtime"], _POLITENESS_CACHE["data"] = mt, rx
    return rx


def _answer_padding():
    """The filler ignored when you ANSWER a question -- 'i meant Indoor 2' to a
    'which room?' just means 'Indoor 2'. Read from politeness.txt's '= answer'
    lines (shares the file with command padding: same idea, other position)."""
    path = _vocab_politeness_path()
    _seed_file(path, _POLITENESS_TEMPLATE)
    words = {w for w, v in (_read_word_map(path) or []) if v == "answer"}
    return words or set(_DEFAULT_ANSWER_PADDING)




_SESSION_CACHE = {"mtime": None, "data": None}
_SESSION_DEFAULTS = None


def _top_up_session_file():
    """Append any KIND missing from an existing session_words.txt.

    _seed_file only writes a file that isn't there, so a player who already
    had this file would never see the kinds added later -- the words would
    work (code defaults cover them) but be invisible and un-editable, which
    is half the point of having the file at all. Appends only whole missing
    sections, so hand-edits and deletions inside a kind the player already
    has are left exactly alone. Best-effort; never breaks a turn.
    """
    path = _vocab_session_path()
    try:
        if not path.exists():
            return
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return
    present = set()
    for _w, v in (_read_word_map(path) or []):
        present.add(v)
    missing = [k for k in ("skip", "cancel", "done", "back", "review", "none",
                           "leave")
               if k not in present]
    if not missing:
        return
    blurbs = {
        "back": "undo my last answer, ask me that one again",
        "review": "show me everything you've got so far",
        "none": "'they don't have any' (e.g. no disabilities)",
        "skip": "'you pick for me' on this question",
        "cancel": "back out of the whole walkthrough",
        "done": "finished editing, that's all",
        "leave": "not an answer -- drop the questions, run this instead",
    }
    add = ["", "#", "# --- added by a newer version of the game ---"]
    for kind in missing:
        add += ["#", "# --- %s ---   (%s)" % (kind, blurbs.get(kind, ""))]
        add += ["%s = %s" % (w, kind)
                for w in sorted(_SESSION_DEFAULTS.get(kind, ()))]
    try:
        nl = chr(10)
        body = raw if raw.endswith(nl) else raw + nl
        path.write_text(body + nl.join(add) + nl, encoding="utf-8")
    except OSError:
        pass


def _session_words(kind):
    """Read session_words.txt (seed on first access) -> the set of words meaning
    `kind` ('skip' / 'cancel' / 'done'). Falls back to the shipped words."""
    global _SESSION_DEFAULTS
    if _SESSION_DEFAULTS is None:
        _SESSION_DEFAULTS = {
            "skip": set(_DEFAULT_SPECIES_SKIP_WORDS),
            "cancel": set(_DEFAULT_SPECIES_ABORT_WORDS),
            "done": set(_DEFAULT_EDIT_DONE_WORDS),
            "back": set(_DEFAULT_SPECIES_BACK_WORDS),
            "leave": set(_DEFAULT_WALKTHROUGH_BREAKOUT),
            "review": set(_DEFAULT_SPECIES_REVIEW_WORDS),
            "none": set(_DEFAULT_SPECIES_NONE_WORDS),
            "yes": set(_DEFAULT_ROOM_OFFER_YES),
        }
    _top_up_session_file()
    path = _vocab_session_path()
    _seed_file(path, _session_template())
    try:
        mt = path.stat().st_mtime
    except OSError:
        mt = None
    if _SESSION_CACHE["data"] is not None and _SESSION_CACHE["mtime"] == mt:
        return _SESSION_CACHE["data"].get(kind, frozenset())
    buckets = {k: set() for k in _SESSION_DEFAULTS}
    for w, v in (_read_word_map(path) or []):
        if v in buckets:
            buckets[v].add(w)
    if not any(buckets.values()):
        buckets = {k: set(v) for k, v in _SESSION_DEFAULTS.items()}
    for _k, _v in _SESSION_DEFAULTS.items():
        if not buckets.get(_k):
            buckets[_k] = set(_v)
    data = {k: frozenset(v) for k, v in buckets.items()}
    _SESSION_CACHE["mtime"], _SESSION_CACHE["data"] = mt, data
    return data.get(kind, frozenset())










def _picking_words():
    """{phrase: 0-based index} for choosing one of the offered guesses, from
    park_words/picking.txt. The file counts from 1 like a person does."""
    return tff_vocab.picking_words(_vocab_dir())


def _view_lead_noise():
    """Leading filler peeled off a view phrase ('look at the memorial').

    The parser's own little-words list, plus the group determiners and the
    look verbs -- all three already live in files, so adding 'ze' to the little
    words or turning 'examine' off is reflected here rather than needing this
    one spot edited too."""
    return (set(_little_words())
            | _load_grouping_words()[0]
            | {w for w in tff_vocab.VERB_GROUPS["look"]
               if w not in _disabled_verbs()})


def _load_grouping_words():
    """Read grouping.txt (seed on first access) -> (determiners, filler) sets.
    Falls back to the code defaults if the file is missing or empty."""
    path = _vocab_grouping_path()
    _seed_file(path, _GROUPING_TEMPLATE)
    try:
        mt = path.stat().st_mtime
    except OSError:
        mt = None
    if _GROUPING_CACHE["data"] is not None and _GROUPING_CACHE["mtime"] == mt:
        return _GROUPING_CACHE["data"]
    dets, filler = set(), set()
    for w, v in (_read_word_map(path) or []):
        if v == "all":
            dets.add(w)
        elif v == "ignore":
            filler.add(w)
    if not (dets or filler):
        dets, filler = (set(_DEFAULT_COLLECTIVE_DETERMINERS),
                        set(_DEFAULT_GROUP_FILLER_WORDS))
    data = (frozenset(dets), frozenset(filler))
    _GROUPING_CACHE["mtime"], _GROUPING_CACHE["data"] = mt, data
    return data














def _disabled_verbs():
    """Verb WORDS the player has turned off in park_words/actions.txt with a
    'word = off' line -- so a shipped verb can be removed, or renamed by turning
    the built-in word off and adding your own ('x = off', 'examine = look').
    Read fresh each turn; empty by default. Only the left-hand WORD is disabled
    as something-you-type; the same word can still be an alias TARGET (so
    'excavate = dig' keeps working even after 'dig = off')."""
    path = _vocab_actions_path()
    _seed_file(path, _ACTIONS_TEMPLATE)
    off = set()
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return off
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, target = line.split("=", 1)
        word = word.strip().lower()
        if word and target.strip().lower() in tff_vocab.off_words(_vocab_dir()):
            off.add(word)
    return off


def _phrase_check(state, kind, phrase):
    """Are those words really a <kind>? The gate that makes phrasings.txt safe.

    Every answer comes from the game's OWN resolver for that kind, so a rule
    can't develop a private opinion about what a room is -- which is the exact
    disease the rest of the parser has (seventeen places, six different orders,
    see dev/raw_phrase_smoke.py). One kind, one answer, one place.

    Unknown kinds say no. A rule mentioning a slot the game doesn't track has
    to not fire, rather than fire on anything."""
    p = (phrase or "").strip()
    if not p:
        return False
    low = _strip_lead(p.lower(), ("the", "a", "an", "my", "our"))
    try:
        if kind == "creature":
            return _resolve_creature(state, p) is not None
        if kind == "room":
            return _resolve_room(state, p) is not None
        if kind == "roomtype":
            return _resolve_room_type(p) is not None
        if kind == "animal":
            return _resolve_species(p) is not None
        if kind == "place":
            return _resolve_place(state, p) is not None
        if kind == "meter":
            return _resolve_meter_target(state, p) is not None
        if kind == "group":
            return bool(low) and _is_group_vocab_token(low.split()[-1])
        if kind == "number":
            return _first_int(p, default=None) is not None
        if kind == "onoff":
            return (low in tff_vocab.on_words(_vocab_dir())
                    or low in tff_vocab.off_words(_vocab_dir()))
        if kind == "switch":
            # A kind of noise, or one of the park's dials -- the two things a
            # person means by "turn that off".
            return (low in tff_vocab.mute_targets(_vocab_dir())
                    or low in _setting_words())
        if kind == "letter":
            return len(low) == 1 and low.isalpha()
        if kind == "thing":
            return bool(_resolve_gift_item(state, p)) if                 "_resolve_gift_item" in globals() else bool(low)
        if kind == "text":
            # Your own words. Anything, but never a bare joining word -- that
            # would let a rule swallow the scaffolding of the sentence.
            return low not in _little_words() and low not in _joining_words()
    except (_DidYouMean, _Ambiguous):
        # A near-miss is a real referent as far as the rule is concerned: the
        # ordinary path gets to ask the question, which it is much better at.
        raise
    except Exception:
        return False
    return False


def _phrase_rewrite(save_path, text, who=""):
    """The command `text` really means, per park_words/phrasings.txt -- or None.

    Loading the park is the expensive part, so it's only done once a rule has a
    literal word in common with what was typed. A park with no rules matching
    pays nothing."""
    import tff_phrases
    rules = tff_phrases.load(_vocab_dir())
    if not rules:
        return None
    words = {w.lower() for w in (text or "").split()}
    if not any(all(isinstance(t, tuple) or t in words for t in left)
               for left, _r in rules):
        return None
    state = _load(save_path)
    return tff_phrases.rewrite(
        text, lambda kind, phrase: _phrase_check(state, kind, phrase),
        _vocab_dir())


def _multiword_verb(text):
    """(verb, rest) when `text` STARTS with a verb of more than one word, else
    None. Longest wins, so 'turn off' beats a bare 'turn'.

    Only phrases the game or the player has actually put in the verb table
    count, so this can't invent a verb out of an ordinary sentence -- and a
    one-word verb is left entirely alone, which is every command but a handful.

    **The ceiling comes from the table, not from a number written here.** It
    was three, on the reasoning that the longest shipped verb was three words
    -- and `what have i taught you` was already sitting in the table at five,
    still unreachable after the fix that was supposed to reach it. A reader
    bounded by a guess about the data is the same bug in a smaller size."""
    words = (text or "").strip().split()
    if len(words) < 2:
        return None
    known = set(_known_verb_tokens_now()) | set(
        _effective_aliases().get("verbs", {}))
    longest = max((len(w.split()) for w in known if " " in w), default=1)
    for n in range(min(longest, len(words)), 1, -1):
        phrase = " ".join(words[:n]).lower().strip(".,!?")
        if phrase in known:
            return phrase, " ".join(words[n:]).strip()
    return None


def tend_need(save_path, key, target_phrase="", who=""):
    """Do one of the things a species declares it needs -- `brush the cats`.

    The need is named by the VERB, so what follows is WHO, never what. Empty
    means everyone here, matching a bare `pet`.
    """
    state = _load(save_path)
    loc = _here_room(state, who)
    if loc is None:
        return _say("need_nowhere",
                    "Go into a room first -- say 'go to <room>' and then try "
                    "again.")
    tail = _strip_lead((target_phrase or "").strip().lower(),
                       ("the", "a", "an", "some", "my", "all")).strip()
    here = [c for c in loc.get("creatures", [])
            if any(n.get("key") == key
                   for n in tff_engine.species_needs(c.get("species", "cat")))]
    if tail:
        named = [c for c in here if _name_key(c.get("name", "")) == _name_key(tail)]
        if named:
            here = named
    if not here:
        return _say("need_nobody",
                    "No one in {room} needs that doing.",
                    room=loc.get("name", "here"))
    need = next((n for n in tff_engine.species_needs(
        here[0].get("species", "cat")) if n.get("key") == key), {})
    for c in here:
        tff_engine.tend_creature_need(c, key)
    _save(state)
    # The park says it back in the file's own past-tense word -- the other half
    # of a two-way word file, and the whole reason data verbs exist.
    return _say("need_tended", "{done} {who}.",
                done=(need.get("verb_past") or "Tended").capitalize(),
                who=_join_readable([c.get("name", "?") for c in here[:6]])
                + ("" if len(here) <= 6 else _say("need_and_more",
                                                  " and {n} more",
                                                  n=len(here) - 6)))


def _data_verb_action(verb):
    """A callable(save_path, rest, who) for a verb the CONTENT declares, or
    None if the content doesn't claim that word.

    Only reached after the shipped verb table has missed, so this can never
    take a word the game already knows -- which is what keeps `refresh`
    meaning reload and `visit` meaning go, in a park where somebody has been
    typing them for months.

    A meter verb is routed to the ordinary care path with that meter named, so
    it inherits everything `refill` already does: finding the room you're
    standing in, the did-you-mean when you aren't, the announcements. It is a
    new WORD for an existing action, not a second way to perform it.
    """
    try:
        claimed = tff_engine.data_declared_verbs().get(
            (verb or "").strip().lower())
    except Exception:                       # pragma: no cover
        claimed = None
    if not claimed:
        return None
    if claimed.get("kind") == "meter":
        key = (claimed.get("key") or "").strip().lower()

        label = (claimed.get("label") or key or "").strip().lower()

        def _do(save_path, rest, who=""):
            # The meter is named by the VERB, so anything after it is a PLACE
            # -- except that naming the thing again is exactly what a person
            # types. 'fork the hay' is the natural sentence, and gluing that
            # onto the key gave 'the hay hay'. So a tail that just says the
            # meter back is absorbed, and anything else is where.
            tail = _strip_lead((rest or "").strip().lower(),
                               ("the", "a", "an", "some", "up", "out")).strip()
            if tail in ("", key, label, key + "s", label + "s"):
                tail = ""
            return care(save_path, (tail + " " + key).strip() if tail else key,
                        mode="meters", who=who)
        return _do
    if claimed.get("kind") == "need":
        key = (claimed.get("key") or "").strip().lower()

        def _do_need(save_path, rest, who=""):
            return tend_need(save_path, key, (rest or "").strip(), who=who)
        return _do_need
    return None


def _known_verb_tokens_now():
    """The built-in verb tokens a TYPED word is matched against, minus any the
    player turned off in actions.txt. (Alias targets still use the full set --
    see _disabled_verbs -- so a turned-off word can be re-reached under a new
    name.)"""
    off = _disabled_verbs()
    base = (_KNOWN_VERB_TOKENS - off) if off else _KNOWN_VERB_TOKENS
    # Plus whatever the content declares. Excluded from that set by
    # construction is anything already shipped, so this can only ever ADD
    # words the game would otherwise have refused.
    try:
        extra = set(tff_engine.data_declared_verbs())
    except Exception:                       # pragma: no cover
        extra = set()
    return (base | extra) if extra else base








def _is_everyone_word(word):
    """True if `word` is a collective 'everyone' term (care hits all rooms)."""
    w = (word or "").strip().lower()
    return bool(w) and w in _load_everyone_words()


def _load_direction_words():
    """Read directions.txt (seed on first access) -> the set of compass words.
    Read fresh each call, so an edit lands on the very next command."""
    path = _vocab_directions_path()
    _seed_file(path, _DIRECTIONS_TEMPLATE)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return set(_DEFAULT_DIRECTION_WORDS)
    out = {w for w in (l.strip().lower() for l in raw.splitlines())
           if w and not w.startswith("#")}
    return out or set(_DEFAULT_DIRECTION_WORDS)


def _load_everywhere_words():
    """Read everywhere.txt (seed on first access) -> the set of words that mean
    'in every room'. Falls back to the code defaults if the file can't be read,
    so the feature never silently dies. Read fresh each call, so an edit lands
    on the very next command."""
    path = _vocab_everywhere_path()
    _seed_file(path, _EVERYWHERE_TEMPLATE)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return set(_DEFAULT_EVERYWHERE_WORDS)
    out = {w for w in (l.strip().lower() for l in raw.splitlines())
           if w and not w.startswith("#")}
    return out or set(_DEFAULT_EVERYWHERE_WORDS)


def _load_living_words():
    """Read living.txt (seed on first access) -> the set of trigger words for
    the 'let mice live in the mouse house' command. Falls back to the code
    defaults if the file can't be read, so the feature never silently dies.
    Read fresh each call, so an edit lands on the very next command."""
    path = _vocab_living_path()
    _seed_file(path, _LIVING_TEMPLATE)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return set(_DEFAULT_LIVING_WORDS)
    out = {w for w in (l.strip().lower() for l in raw.splitlines())
           if w and not w.startswith("#")}
    return out or set(_DEFAULT_LIVING_WORDS)


def _has_living_trigger(low):
    """True if `low` (a lowered command) carries a 'let live' trigger word as a
    whole word / phrase. Word-boundaried so 'deliver' doesn't match 'live'."""
    for w in _load_living_words():
        if re.search(r"\b" + re.escape(w) + r"\b", low):
            return True
    return False


def _strip_front_tokens(phrase, tokens):
    """Peel leading whitespace-split tokens off `phrase` while they're in
    `tokens` (a lowercase set/tuple). Returns the remainder, stripped."""
    words = phrase.split()
    i = 0
    while i < len(words) and words[i].lower().strip(".,!?") in tokens:
        i += 1
    return " ".join(words[i:]).strip()


def _load_newcomer_words():
    """Read newcomers.txt (seed on first access) -> a set of objectless 'add
    someone' phrases that mean 'adopt, ask which animal'. Falls back to the code
    defaults if the file can't be read, so the feature never silently dies."""
    path = _vocab_newcomers_path()
    _seed_file(path, _NEWCOMERS_TEMPLATE)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = list(_DEFAULT_NEWCOMER_WORDS)
    out = set()
    for line in lines:
        w = line.strip().lower()
        if not w or w.startswith("#"):
            continue
        # Store BOTH the raw phrase and its article-stripped form, because the
        # dispatcher peels a leading 'a/an/the/some' off the object before adopt
        # sees it -- so 'a newcomer' in the file must still match the 'newcomer'
        # that actually arrives. The operator can write it either way.
        out.add(w)
        out.add(_strip_lead(w, ("a", "an", "the", "some")).strip())
    out.discard("")
    return out


def _is_newcomer_word(phrase):
    """True if `phrase` is an objectless 'add someone new' placeholder (adopt
    then asks which animal). Article-agnostic on the input side too."""
    p = (phrase or "").strip().lower().strip(" .!?")
    if not p:
        return False
    words = _load_newcomer_words()
    return p in words or _strip_lead(p, ("a", "an", "the", "some")).strip() in words








def vocab_path():
    """Absolute path to the hand-editable vocabulary FOLDER (seeds the files if
    missing), so a surface can tell the operator where to edit."""
    _load_vocab_actions()
    _load_vocab_creatures()
    _load_everyone_words()
    return str(_vocab_dir())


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




def _get_pending(save_path, who=""):
    return get_player_state(save_path, "_pending_learn", who)


def _set_pending(save_path, pending, who=""):
    set_player_state(save_path, "_pending_learn", pending, who)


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
    # whole one. Moss: "Why does the message still list so few bits? ...
    # Surely it should point you to help, the commands list is huge, with a
    # section on, like, you can teach that x means y". It named fifteen of
    # twenty-eight and read like that was everything. Six is enough to unstick
    # someone; 'help' has the rest, and 'help <word>' has just the one.
    return _say("dym_verb_list",
                "I don't know the word '{token}' yet. A few I do: {options}. "
                "Say 'help' for all of them, 'help <word>' for one -- or teach "
                "me yours: teach {token} = <a word I know>.",
                token=token, options=", ".join(list(pool)[:6]))


def _ask_learn_species(save_path, token, orig_text, who=""):
    names = _known_species_names()
    guess = difflib.get_close_matches(token, names, n=1, cutoff=0.72)
    suggest = guess[0] if guess else None
    _set_pending(save_path, {"kind": "species", "token": token,
                             "orig": orig_text, "suggest": suggest}, who)
    if suggest:
        return _say("dym_species",
                    "I don't know '{token}' yet -- did you mean '{suggest}'? Say "
                    "yes (or the right animal) and I'll remember it.",
                    token=token, suggest=suggest)
    return _say("dym_species_list",
                "I don't know '{token}' yet. My animals are: {options}. Tell me "
                "which one '{token}' is and I'll remember it.",
                token=token, options=", ".join(names))




def _reconstruct_disambig(orig, options, chosen):
    """Rebuild the original command with the chosen full name swapped in for
    the ambiguous word the player typed. Finds the token in `orig` that was a
    partial of every option ('indoor' in 'look at indoor', options Indoor 1 /
    Indoor 2) and replaces it with `chosen`. Returns the rebuilt string, or
    None when no such token is found (the caller falls back to
    '<verb> <chosen>'). Handles multi-argument commands too -- 'move Misy to
    indoor' becomes 'move Misy to Indoor 2'."""
    words = orig.split()
    for i, w in enumerate(words):
        wl = w.lower().strip(".,!?")
        if len(wl) >= 2 and options and all(wl in o.lower() for o in options):
            words[i:i + 1] = chosen.split()
            return " ".join(words)
    return None


def _resolve_retry(save_path, pend, text, who=""):
    """Read `text` as the answer to a 'did you mean <name>?' question (a typo
    that missed). If the answer picks one of the near names -- typed straight
    ('Otis'), or a bare 'yes' to take the first -- splice it into the ORIGINAL
    command in place of the miss and re-run, so 'rename Otiscuit to Pebble' ->
    'did you mean Otis?' -> 'Otis' actually does the rename. An answer that
    matches nothing falls through to run as a fresh command."""
    options = pend.get("options", [])
    orig = pend.get("orig", "")
    miss = pend.get("miss", "")
    raw = text.strip().lower().strip(" .,!?")
    # Tokenize dropping commas/periods (so 'no, I meant X' -> ['no','i',...])
    # while keeping apostrophes ("it's").
    words = re.findall(r"[a-z0-9']+", raw)
    # A negative, optionally carrying a correction -- the way you'd answer a
    # person: bare 'no' backs out; 'no, I meant Mittens' / 'nah, the cottage'
    # re-runs the command with the correction spliced in for the miss. The
    # no-words come from _deny_words() (built-in + the player's answers.txt).
    deny = _deny_words()
    lead = 0
    for n in (3, 2, 1):                    # match a 1-3 word deny phrase
        if len(words) >= n and " ".join(words[:n]) in deny:
            lead = n
            break
    if lead:
        rest = words[lead:]
        # Peel a connective so 'no, I meant X' / "nah it's X" -> X.
        _pad = _answer_padding()
        if len(rest) >= 2 and rest[0] == "i" and rest[1] in _pad:
            rest = rest[2:]
        elif rest and rest[0] in _pad:
            rest = rest[1:]
        correction = " ".join(rest).strip(" .,!?")
        correction = re.sub(r"\b(thanks|thank\s+you|thank\s+u|ty|please)\b",
                            "", correction, flags=re.I).strip(" .,!?")
        _set_pending(save_path, None, who)
        if not correction:
            return (f"Okay, never mind '{miss}'. Say it again however you like "
                    "— a name from the list, or just retype it.")
        if miss and miss.lower() in orig.lower():
            rerun = re.sub(re.escape(miss), correction, orig, count=1, flags=re.I)
        else:
            rerun = correction
        return _run_command(save_path, rerun, who)
    affirm = _affirm_words()
    affirmed = False
    while words and words[0] in affirm:
        affirmed = True
        words.pop(0)
    while words and words[0] in _answer_padding():
        words.pop(0)
    core = " ".join(words).strip()
    picked = None
    # 'the first one' / 'that one' / 'second' -> pick by position.
    idx = _picking_words().get(core)
    if idx is not None and 0 <= idx < len(options):
        picked = options[idx]
    if picked is None:
        for opt in options:
            ol = opt.lower()
            if core and (core == ol or core in ol or ol in core):
                picked = opt
                break
    if picked is None and affirmed and not core and options:
        picked = options[0]          # bare 'yes' -> take the top guess
    if picked is None:
        _set_pending(save_path, None, who)
        return None                  # not an answer -> run it as a fresh command
    _set_pending(save_path, None, who)
    if miss and miss.lower() in orig.lower():
        rerun = re.sub(re.escape(miss), picked, orig, count=1, flags=re.I)
    else:
        rerun = picked
    return _run_command(save_path, rerun, who)


def _resolve_disambig(save_path, pend, text, who=""):
    """Read `text` as the answer to a 'which one did you mean?' question we
    asked after an ambiguous name. Naming one option -- 'Indoor 2', or just
    '2' -- resolves it: we rebuild the ORIGINAL command with the chosen full
    name and run it, so answering the question just works. A re-typed full
    command ('look Indoor 2') is left to run on its own; an answer that still
    fits more than one option re-asks; one that fits none falls through to a
    fresh command. Returns a reply string, or None to let the caller parse
    `text` as an ordinary command."""
    options = pend.get("options", [])
    verb = pend.get("verb", "")
    orig = pend.get("orig", "")
    tokens = text.strip().split()
    if not tokens:
        return None
    # A re-issued full command (starts with a verb we know) runs on its own --
    # don't hijack it; the caller drops the pending and parses it normally.
    if tokens[0].lower().strip(".,!?") in _KNOWN_VERB_TOKENS:
        return None
    core = list(tokens)
    while core and core[0].lower().strip(".,!?") in _answer_padding():
        core.pop(0)
    ans = " ".join(core).lower().strip(".,!?")
    if not ans:
        return None
    # 'all' answers "which room did you mean?" by meaning every one of them --
    # re-run the original widened. Without this, the obvious answer to a list of
    # rooms dead-ended on "I don't know the word 'all'" (straight from the play
    # log: 'fill water' -> "which room?" -> 'all' -> refused).
    if ans in (_load_everywhere_words() | _load_grouping_words()[0]):
        _set_pending(save_path, None, who)
        # Widening works for care/fill ("fill water everywhere"), but an EDIT
        # has no widened form -- `edit indoor everywhere` matched nothing and
        # dead-ended. And "edit ALL my indoor rooms" is exactly what the room
        # TYPE is: the template they're all built from. So say that, with the
        # real command, instead of composing a phrase nothing can parse.
        _parts = (orig or "").strip().split(None, 1)
        _orig_verb = (_parts[0].lower() if _parts else "")
        _orig_rest = (_parts[1] if len(_parts) > 1 else "")
        if _orig_verb in _EDIT_VERBS or _orig_verb in _CHANGE_VERBS:
            # Resolve the REST -- the resolver wants the bare phrase, and
            # "edit indoor" (verb still attached) matches no room type.
            _rid, _ = _resolve_room_type_in_phrase(
                _strip_lead(_orig_rest, ("a", "an", "the")))
            if _rid:
                _kind = tff_engine.ROOM_TYPES.get(_rid, {}).get("name", _rid)
                return _say(
                    "edit_all_is_type",
                    "Changing every {kind} room at once means editing the "
                    "{kind} TYPE -- the template they're all built from, and "
                    "every new one after. Say 'edit type {kind}' for that. To "
                    "change just one, name it: {rooms}.",
                    kind=_kind, rooms=_room_list_of(save_path))
        return _run_command(save_path, (orig or "").strip() + " everywhere", who)
    picked = []
    for o in options:
        ol = o.lower()
        if ans == ol or ans in ol or ol in ans or ans in ol.split():
            picked.append(o)
    picked = list(dict.fromkeys(picked))
    if len(picked) > 1:                # still ambiguous -- keep pending, re-ask
        return ("More than one still matches - %s. Which one? Name it a little "
                "more fully." % _join_or(picked))
    if len(picked) != 1:               # matches nothing -- treat as fresh command
        return None
    chosen = picked[0]
    rerun = _reconstruct_disambig(orig, options, chosen) or (
        "%s %s" % (verb, chosen))
    _set_pending(save_path, None, who)
    return _run_command(save_path, rerun, who)


def _resolve_pending(save_path, pend, text, who=""):
    """Read `text` as the answer to a pending 'teach me this word' question.
    An answer is deliberately narrow: a bare 'yes' (confirming our guess) or
    just the answer word itself ('pet', 'rabbit') -- optionally with polite
    filler. A full command ('rename X to Pebble', 'look at Indoor 1') means the
    player moved on, so we DON'T hijack it and we never learn from it. Returns
    the result of learning + running the original command, or None (the caller
    then drops the pending and runs `text` as an ordinary command)."""
    kind = pend.get("kind")
    if kind == "disambig":             # 'which one did you mean?' answer
        return _resolve_disambig(save_path, pend, text, who)
    if kind == "retry":                # 'did you mean <name>?' answer
        return _resolve_retry(save_path, pend, text, who)
    token = pend.get("token", "")
    suggest = pend.get("suggest")
    words = text.strip().lower().strip(".,!?").split()

    core = list(words)
    affirmed = False
    _affirm = _affirm_words()
    while core and core[0] in _affirm:
        affirmed = True
        core.pop(0)
    while core and core[0] in _answer_padding():
        core.pop(0)

    def _finish(canonical, rerun):
        _learn_alias("verbs" if kind == "verb" else "species", token, canonical)
        _set_pending(save_path, None, who)
        return _run_command(save_path, rerun, who)

    verb_rerun = lambda v: f"{v} {pend.get('rest', '')}".strip()
    orig_rerun = pend.get("orig", "") or "look"

    if not core:                      # bare confirmation of our guess
        if not (affirmed and suggest):
            return None
        if kind == "verb":
            return _finish(suggest, verb_rerun(suggest))
        sid = _resolve_species(suggest)
        return _finish(sid, orig_rerun) if sid else None

    if len(core) != 1:               # looks like a fresh command, not an answer
        return None

    ans = core[0]
    if kind == "verb":
        if ans not in _KNOWN_VERB_TOKENS:
            return None
        # A one-word ANSWER and a one-word COMMAND are the same shape, and a
        # player whose word wasn't understood usually just tries another one.
        # Reading that retry as a lesson is where nearly every wrong entry in a
        # real park's learned-word file came from: `chinchilla` then `look`
        # taught that a chinchilla is a kind of looking; `bonds` then `l`,
        # `release` then `pet`, and a dozen more of the same shape. Nobody sat
        # down and taught any of them.
        #
        # So a bare verb only counts as an answer when the player is plainly
        # answering: they affirmed, or they typed back the very word the game
        # itself proposed. Anything else RUNS, which is what they wanted. The
        # explicit `teach x = y` form is untouched and is the way to teach a
        # word the game never guessed.
        #
        # The asymmetry is the argument. A missed lesson costs one retry. A
        # wrong lesson is permanent, silent, and misroutes commands long after
        # anyone remembers the turn that taught it.
        if not affirmed and ans != (suggest or ""):
            return None
        return _finish(ans, verb_rerun(ans))
    sid = _resolve_species(ans)
    return _finish(sid, orig_rerun) if sid else None


def _pet_any(state, cat, where, amount=_PET_AFFECTION, who=""):
    """Give one creature affection whether it lives in a room, the village
    (sanctuary), or the den. Room creatures go through the engine's pet_cat
    (so the lookup / clamp stays in one place); village and den creatures have
    no room to be found in, so their affection is bumped directly with the
    same clamp. Everyone, wherever they live, deserves comfort.

    Two things happen, and they are different: affection is CARE (shared,
    ebbs), while the bond with `who` is the RELATIONSHIP (theirs alone, and
    permanent). Tending someone deepens what you are to them, and that part
    never drains away again."""
    tff_engine.raise_bond(cat, who, tff_engine.BOND_PER_CARE)
    if where == "village":
        return pet_village_cat(state, cat["id"], amount=amount)
    if where == "den":
        return pet_den_cat(state, cat["id"], amount=amount)
    return pet_cat(state, where["id"], cat["id"], amount=amount)


def _care_species_group(state, sid, who=""):
    """Care for every creature of one species, wherever it lives ('care for the
    bunnies' -> every rabbit gets attention, village included)."""
    targets = [(c, room) for room in state.get("rooms", [])
               for c in room.get("creatures", []) if c.get("species") == sid]
    targets += [(c, "village") for c in state.get("village", [])
                if c.get("species") == sid]
    targets += [(c, "den") for c in state.get("den", [])
                if c.get("species") == sid]
    word = _species_word(sid)
    if not targets:
        return _say("care_species_none",
                    "You don't have any {kinds} to care for right now.",
                    kinds=_species_word_plural(sid))
    before_map = {c.get("id"): c.get("affection", 0.5) for c, _ in targets}
    for c, where in targets:
        _pet_any(state, c, where, amount=_MASS_CARE_AFFECTION, who=who)
    _save(state)
    cared = [c for c, _ in targets]
    pairs_for_mood = targets
    reactions = _pet_reactions_phrase(cared)
    return (_say("care_species_done", "Gave every {kind} some love: {how}.",
                 kind=word, how=reactions)
            + _content_callout(pairs_for_mood, before_map)
            + _beloved_callout(cared, before_map))














def _load_view_words():
    """Read park_words/views.txt (seed on first access): 'word = view' per line
    -> {word_lower: view_id}. Right side must be one of _VALID_VIEW_TARGETS;
    an unresolved line is skipped. Read fresh each call, so an edit lands on
    the very next command. Falls back to the code defaults if the file can't
    be read, so the feature never silently dies."""
    path = _vocab_views_path()
    _seed_file(path, _views_template())
    out = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return dict(_DEFAULT_VIEW_WORDS)
    off = tff_vocab.off_words(_vocab_dir())
    removed = set()
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, target = line.split("=", 1)
        word = _strip_lead(word.strip().lower(), ("the", "a", "an")).strip()
        target = target.strip().lower()
        if not word:
            continue
        # 'overview = off' removes a shipped view word, the way every other
        # word file works. Before this it was simply an unrecognised target
        # and got skipped -- so the shipped line stayed and the removal
        # silently did nothing, which is the worst of both.
        if target in off:
            removed.add(word)
        elif target in _VALID_VIEW_TARGETS:
            out[word] = target
    for word in removed:
        out.pop(word, None)
    return out or dict(_DEFAULT_VIEW_WORDS)






def _phrase_pattern(phrase):
    """Turn one phrasings.txt phrase into a start-of-line pattern.

    Two markers, and no more, because the person writing this file is not a
    programmer:

        the word          must be there
        [the word]        may be there
        one|of|these      must be there, any one of them
        [one|of|these]    may be there, any one of them

    That is enough to say a whole family of questions on one readable line:

        what [animals|species|critters] [are] [there] in   = look

    which is the same 1,280 phrasings the code used to hold as a regex nobody
    outside the source could see, let alone change. Writing them out as plain
    lines would have produced a file too long to read, which is why this
    earned a syntax rather than an enumeration.

    A phrase with neither marker compiles exactly as it always did, so every
    line already in anyone's file behaves identically.
    """
    parts = []
    for tok in (phrase or "").strip().split():
        optional = tok.startswith("[") and tok.endswith("]")
        body = tok[1:-1] if optional else tok
        alts = [a for a in body.split("|") if a]
        if not alts:
            continue
        group = "|".join(re.escape(a) for a in alts)
        if len(alts) > 1:
            group = "(?:%s)" % group
        parts.append(r"(?:%s\s+)?" % group if optional else group + r"\s+")
    if not parts:
        # An empty phrase would otherwise compile to "matches everything" and
        # rewrite every command the player typed.
        return r"(?!)"
    return r"^\s*" + "".join(parts) + r"(?=\S)"


def _load_phrasing_rewrites():
    """Read park_words/phrasings.txt (seed on first access): 'phrase = verb'
    per line -> list of (compiled_regex, replacement_string). Each regex is
    a case-insensitive start-of-line match on the phrase followed by
    whitespace, so it rewrites only at the head of a command. Read fresh
    each call. Falls back to the code defaults if the file can't be read."""
    path = _vocab_phrasings_path()
    _seed_file(path, _phrasings_template())
    def _compile(phrase, verb):
        return (re.compile(_phrase_pattern(phrase), re.I), verb.strip() + " ")

    def _force_movement(pairs):
        """Pin the movement phrases to navigation (they used to mean 'look'),
        and make sure they're all present even if the file lacks some. The
        phrases come from the editable park_words/going.txt (merged over the
        built-ins), so a player can add 'wander to' or turn 'visit' off. Longer
        phrases compile first so 'go into' beats 'go to'/'go in'."""
        _going = tff_vocab.going_phrases(_vocab_dir())
        _in = {p for p, t in _going.items() if t == "in"}
        _out = {p for p, t in _going.items() if t == "out"}
        by_phrase = {}
        for phrase, verb in pairs:
            if phrase in _in:
                verb = "go"
            elif phrase in _out:
                verb = "leave"
            by_phrase[phrase] = verb
        for phrase in _in:
            by_phrase.setdefault(phrase, "go")
        for phrase in _out:
            by_phrase.setdefault(phrase, "leave")
        ordered = sorted(by_phrase.items(), key=lambda pv: -len(pv[0]))
        return [_compile(p, v) for p, v in ordered]

    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return _force_movement(tff_play_core.shipped_phrasings())
    pairs = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        phrase, verb = line.split("=", 1)
        phrase = phrase.strip().lower()
        verb = verb.strip().lower()
        if phrase and verb:
            pairs.append((phrase, verb))
    return _force_movement(pairs or list(tff_play_core.shipped_phrasings()))






def _resolve_room_type(name, synonyms=True):
    """A KIND of room -- for build / convert. Resolves the exact id or display
    name first; then, with `synonyms` on, a friendly kind word from the merged,
    editable table (park_words/room_types.txt layered over the built-ins) -- so
    'build water' -> aquatic and 'build hutch' works once she teaches it. This is
    the LOOSE match (a kind word anywhere in the phrase wins), right for a verb
    that's explicitly asking for a kind.

    `synonyms=False` (group scoping via `_as_room_type`) uses only the player's
    OWN taught words, matched whole-phrase, so a creature named 'Wild' or 'the
    wild ones' isn't reinterpreted as a room-type filter by a shipped synonym."""
    if not name:
        return None
    key = name.strip().lower()
    for tid, spec in ROOM_TYPES.items():
        if tid.lower() == key or (spec.get("name", "")).lower() == key:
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
    _filler = _load_grouping_words()[1]
    for t in tokens:
        if t in _filler:
            continue
        if t in _sexd:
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
                    "female), mood (lonely), species (cats / rabbits), or a "
                    "room's name.", token=t)
    return filters, None


def _explicit_creature_list(state, phrase):
    """'Piper and Spricket' / 'Ivy, Hoot and Selene' -> [(cat, location), ...].

    Returns None unless the phrase names TWO OR MORE creatures and EVERY part
    resolves to exactly one. That strictness is the whole safety of it: a
    creature actually called 'Salt and Pepper' only gets split if both 'Salt'
    and 'Pepper' are themselves creatures, and anything less than a clean sweep
    falls back to the ordinary single-name path.

    From the live play log, 13:08 today, four times in ninety seconds:

        > move piper and spricket to the mouse house
          Which creature did you mean - Piper or Spricket? ... or say 'all'
        > all
          Which creature did you mean - Piper or Spricket? ... or say 'all'

    Two things wrong at once. Naming two animals read as ONE ambiguous name --
    so the game asked her to choose between the two she had just chosen. And
    the escape it offered in the same breath, 'all', did nothing: that branch
    re-runs the line with 'everywhere' appended, which is right for "fill water
    everywhere" and meaningless here, so it asked the identical question again.
    A suggestion the game makes and then ignores is worse than no suggestion.

    She moved them one at a time in the end. Handling the list means the
    question never comes up -- for move, and for pet/look/list too, since they
    all ask the group resolver first.
    """
    text = (phrase or "").strip()
    if not text:
        return None
    parts = [p.strip() for p in re.split(r"\s*,\s*|\s+and\s+", text, flags=re.I)
             if p.strip()]
    if len(parts) < 2:
        return None
    out, seen = [], set()
    for part in parts:
        try:
            cat, loc = _resolve_creature(state, part)
        except (_Ambiguous, _DidYouMean):
            return None            # a vague part means this isn't a plain list
        if not cat:
            return None
        cid = cat.get("id")
        if cid in seen:
            continue
        seen.add(cid)
        out.append((cat, loc))
    return out if len(out) >= 2 else None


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
    # A plain list of names IS a group -- 'Piper and Spricket'. First, before
    # anything can raise an ambiguity about the phrase as a whole.
    _named = _explicit_creature_list(state, phrase)
    if _named is not None:
        return {
            "label": _join_readable([c.get("name", "someone")
                                     for c, _loc in _named]),
            "pairs": _named,
            "rooms": [loc for _c, loc in _named if isinstance(loc, dict)],
            # Named individuals, not a sweep of a room -- topping up the room's
            # meters isn't what "pet Piper and Spricket" asks for.
            "refill_meters": False,
        }

    # A creature's OWN NAME beats a species word. This is the documented
    # precedence (room name > place > creature > kind word) and the group path
    # was quietly ignoring it for a bare single name, because the list check
    # above deliberately needs two or more.
    #
    # From Moss's park, 2026-08-10. A glade held a sprite called Glimmer,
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
        _same = [c for c in all_creatures(state)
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
        for rec in state.get("expecting", []) or []:
            for pid in rec.get("parent_ids", []) or []:
                if pid:
                    parent_ids.add(pid)
        pairs = []
        rooms_touched = []
        for r in state.get("rooms", []):
            hit = False
            for c in r.get("creatures", []):
                if c.get("id") in parent_ids:
                    pairs.append((c, r))
                    hit = True
            if hit:
                rooms_touched.append(r)
        for c in state.get("village", []):
            if c.get("id") in parent_ids:
                pairs.append((c, "village"))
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
    if limit is not None:
        pairs = pairs[:limit]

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
            "refill_meters": not filters and limit is None}


def _did_you_mean_creature(state, phrase):
    """A helpful 'no match' reply instead of a dead end: offer the closest
    interpretations so a near-miss self-corrects next turn. Suggests a group
    form when the phrase looks group-shaped, and the nearest creature names.
    This is the safety net under the parser — most natural phrasings now just
    work (see _bare_group_scope); this catches the genuine misses."""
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
    names = [c.get("name", "") for c in all_creatures(state) if c.get("name")]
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

    matched = difflib.get_close_matches(
        p, [n.lower() for n in names], n=3, cutoff=0.5)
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


def _resolve_creature(state, name):
    """Return (cat, location) where location is the room dict or the string
    'village'; (None, None) if not found. Exact name match first, then a
    substring fallback ('pet Juna please' -> Juna) -- but only when exactly
    one distinct creature is named, so an ambiguous phrase doesn't silently
    act on just one of several."""
    if not name:
        return None, None
    key = name.strip().lower()
    for room in state.get("rooms", []):
        for c in room.get("creatures", []):
            if c.get("name", "").lower() == key:
                return c, room
    for c in state.get("village", []):
        if c.get("name", "").lower() == key:
            return c, "village"
    for c in state.get("den", []):
        if c.get("name", "").lower() == key:
            return c, "den"
    # Substring fallback: a creature name buried in a longer PHRASE -- as a
    # whole word, not as letters inside a longer one. See _name_in_phrase.
    cands = []
    for room in state.get("rooms", []):
        for c in room.get("creatures", []):
            cn = c.get("name", "")
            if _name_in_phrase(cn, key):
                cands.append(((c, room), cn))
    for c in state.get("village", []):
        cn = c.get("name", "")
        if _name_in_phrase(cn, key):
            cands.append(((c, "village"), cn))
    for c in state.get("den", []):
        cn = c.get("name", "")
        if _name_in_phrase(cn, key):
            cands.append(((c, "den"), cn))
    if cands:
        survivors = _disambiguate(cands)
        if len(survivors) == 1:
            return survivors[0][0]  # (cat, location)
        # The phrase named two or more creatures ('pet Juna and Otiscuit') --
        # ask which one instead of acting on just one.
        raise _Ambiguous("creature", [n for _, n in survivors])
    # The typed word is a PARTIAL of one or more creature names ('wis' ->
    # Wisker / Wisp). One resolves; two or more ask which one.
    everyone = []
    for room in state.get("rooms", []):
        for c in room.get("creatures", []):
            everyone.append(((c, room), c.get("name", "")))
    for c in state.get("village", []):
        everyone.append(((c, "village"), c.get("name", "")))
    partial = _partial_matches(everyone, key)
    if len(partial) == 1:
        return partial[0][0]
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
                + ", and %d more (say 'animals' to hear them all)"
                % (len(names) - _CATALOG_MAX))
    return ", ".join(names)


def _view_remainder(phrase):
    """Whatever follows a view word, as a search term: 'memorial Bramble' ->
    'Bramble'. The view word itself may be any of the player's own words for
    that view (park_words/views.txt), so it's matched rather than assumed."""
    words = (phrase or "").strip().split()
    if not words:
        return ""
    views = _load_view_words()
    # Drop leading words for as long as they're view words / filler.
    i = 0
    while i < len(words):
        w = words[i].lower().strip(".,!?")
        if w in views or w in _view_lead_noise():
            i += 1
            continue
        break
    return " ".join(words[i:]).strip(" .,!?")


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


def _expecting_view(state):
    """The pairs the game keeps saying are 'expecting' -- who and where."""
    exp = state.get("expecting", [])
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
            # Her shape, chosen over the literal one for length: NVDA reads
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


# ----- the verbs -------------------------------------------------------- #

# Which ambient window each park last spoke in, {save path: window index}.
# Deliberately in memory rather than on the save: a `look` writes nothing but
# the clock, and that write is allowed to be dropped (see _save_time_later), so
# a bookmark stored there would be unreliable exactly when it mattered. Making
# the turn write the whole park instead would cost more than the feature is
# worth on a park of a few thousand. Losing it on restart means one extra
# observation after a restart, which is nothing.
_AMBIENT_LAST_WINDOW = {}


def _ambient_moment(save_path=None):
    """One quiet observation about the park, or '' -- at most one per
    `ambient_interval_seconds`, however often you look.

    The words come from the editable ambient.txt pool, which has been loaded
    and never spoken since the old window was retired: the pool, the setting
    and the `ambient_moment` message all survived, and the thing that fired
    them did not.

    Moss: "there's no reason ambient events can't happen. we had that in the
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
    return _say("ambient_moment", "{moment}", moment=random.choice(pool))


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
            return _describe_room(_place)
        if _kind in ("village", "den"):
            focus = _kind                            # show that place's view
        else:
            focus = ""                               # not anywhere -> the park
    elif not focus:
        _kind, _place = _here_kind(state, who)
        if _kind == "room":
            return _describe_room(_place)            # bare look -> your room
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
            return _describe_room(room)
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
            return _describe_room(room)
        cat, where = _resolve_creature(state, focus)
        if cat is not None:
            place = (_village_name(state) if where == "village"
                     else _den_name(state) if where == "den" else where["name"])
            persona = _personality(cat)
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
        # A meter-word typo ('look meaters') -> point at the meters view so the
        # corrected 'look meters' just works, rather than a dead end.
        _did_you_mean_meter(state, focus)   # raises _DidYouMean when close
        return _say("miss_look",
                    "I couldn't find a room, creature, 'village', or 'den' "
                    "called '{token}'. {hint}",
                    token=focus, hint=_actions_hint())

    # Whole-park overview.
    if state_is_fresh(state):
        return ("Your park is empty and waiting. Start in the park: 'dig 50' "
                "to gather materials, then 'build indoor' (or another room "
                "type) to make a home ready. Once a room's built you can "
                f"'adopt' a pair into it. Species you can welcome: "
                f"{_loaded_species_list()}.")

    # Plain 'look' in the park is the COMPACT, paginated survey -- one line per
    # room by count, with the village / den / expecting / nudge folded into a
    # footer shown once. 'look at <room>' zooms in. Same report as 'list rooms'.
    return _rooms_overview(save_path, state, who)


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


# --- the one lookup -------------------------------------------------------
#
# tff_slots asks this, and only this, when it fills an action's blanks. One
# kind, one answer, one place -- which is the whole point: a verb reading its
# slots from here physically cannot develop a private opinion about what a room
# is, because it never sees the raw words. dev/raw_phrase_smoke.py counts the
# verbs that still do.
#
# Returning the THING (a room dict, a species id) rather than True, because a
# verb that gets handed a boolean has to go and look the word up again itself,
# which is exactly the habit being removed.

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
        return _resolve_collective(state, p, include_village=True)
    if kind == "creature":
        cat, where = _resolve_creature(state, p)
        # (creature, where) or nothing. Handing back a half-pair would make
        # every caller re-check, which is the habit being removed.
        return (cat, where) if cat is not None else None
    if kind == "number":
        return _first_int(p, default=None)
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
    import tff_grammar
    row = tff_grammar.VERBS.get(name) or tff_grammar.SHAPES.get(name) or {}
    return row.get("slots") or []


def _read_one(verb, index, phrase, state, who=""):
    """ONE of `verb`'s declared blanks, filled from `phrase`.

    For a verb whose phrase was already cut in two upstream (move's 'X to Y').
    The kinds and their ORDER still come from the table -- which is the part
    that matters; splitting a sentence in half is a separate job from deciding
    what each half means, and only the second one is what drifted."""
    import tff_grammar
    import tff_slots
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
    parts = [p.strip() for p in re.split(r",|and", phrase or "") if p.strip()]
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
    import tff_grammar
    import tff_slots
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
        return _ask_learn_species(save_path, typed, f"adopt {typed}", who)

    species = typed
    word = _species_word(sid)
    word_pl = _species_word_plural(sid)   # 'fish' not 'fishs'
    target = slots.value("room")
    into = slots.text("room")

    # No room named, but you're STANDING in one that would have them: that's
    # the room you mean. Moss, on fighting to get her mice housed: "even when
    # I was right there". Adoption otherwise takes the first suitable room in
    # the save, so standing in the mouse house she had just built and named,
    # `adopt mice` welcomed them into Indoor 2 across the park.
    #
    # Only when the room genuinely qualifies -- allows them AND has two free
    # slots for the pair. If it doesn't, say nothing and let the ordinary search
    # run: standing in an aviary and saying `adopt mice` should still find them
    # an indoor room, not refuse because the perch you happen to be on is wrong.
    if not into:
        _here = _here_room(state, who)
        if _here is not None and room_allows_species(_here, sid):
            if _here.get("slot_count", 0) - len(_here.get("creatures", [])) >= 2:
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
        if not room_allows_species(target, sid):
            # Two very different "no": the room's TYPE could host them (it's just
            # not on the guest list yet) -> teach the new 'let ... live' verb.
            # Or the type genuinely can't (fish in an aviary) -> make a room.
            if sid in room_type_compatible_species(target.get("type")):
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
        if free < 2:
            _key = "adopt_room_full_one" if free == 1 else "adopt_room_full_none"
            _default = ("{room_name} only has 1 free slot -- a pair needs two. "
                        "Expand it ('expand {room_name} by 2') or free a slot."
                        if free == 1 else
                        "{room_name} is full -- a pair needs two free slots. "
                        "Expand it ('expand {room_name} by 2') or free two "
                        "slots.")
            return _say(_key, _default, room_name=target["name"])
        added = seed_room_pair(state, sid, target) or []
        _save(state)
        names = " and ".join(c.get("name", "?") for c in added) or "a new pair"
        return _say(
            "adopt_welcomed",
            "Welcomed {names} - a pair of {word_pl} - into {room_name}. "
            "They've got a home from the moment they arrived.",
            names=names, word_pl=word_pl, room_name=target["name"])
    # A pair needs a single suitable room with two free slots — they come
    # home together. Shared engine helper keeps this identical to the
    # desktop Species dialog.
    room = find_room_for_pair(state, sid)
    if room is None:
        # Distinguish "you have a suitable room but it's nearly full" from
        # "you have nowhere for them at all" so the nudge fits.
        if has_compatible_room(state, sid):
            return _say(
                "adopt_no_space_here",
                "There's no room with space for a pair of {word_pl} yet. "
                "Make room -- expand a {word}-friendly room, free up a "
                "couple of slots, or dig in the park and build another -- "
                "then adopt them into the space you've readied.",
                word=word, word_pl=word_pl)
        return _say(
            "adopt_no_home_ready",
            "You don't have a home ready for {word_pl} yet. Adopting is "
            "about preparing a space and then welcoming someone into it: "
            "dig in the park for materials (try 'dig 50'), build a "
            "{word}-friendly room, then 'adopt {species}' to welcome a "
            "pair into it.",
            word=word, word_pl=word_pl, species=species)
    added = seed_room_pair(state, sid, room) or []
    _save(state)
    names = " and ".join(c.get("name", "?") for c in added) or "a new pair"
    return _say(
        "adopt_welcomed",
        "Welcomed {names} - a pair of {word_pl} - into {room_name}. "
        "They've got a home from the moment they arrived.",
        names=names, word_pl=word_pl, room_name=room["name"])


def dig(save_path, times=1, who=""):
    """Dig in the park to gather materials for building rooms. Pass `times`
    to dig many times in one go (1-100) — one big dig gathers a real haul so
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
    times = max(1, min(100, times))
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
        event = do_dig(state)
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
                 n=n, name=pluralize(name, n))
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
    # report a second pass over the same haul -- reported by Moss as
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
    recipe = get_room_recipe(type_spec)
    missing = recipe_shortfall(state, recipe, type_spec=type_spec)
    if missing:
        _tn = type_spec.get('name', tid)
        return _say("build_failed_missing",
                    "Can't build {kind_phrase} yet - you {reason}. (Full "
                    "recipe: {recipe}.) Dig in the park to gather "
                    "materials.",
                    kind_phrase="%s %s" % (_an(_tn), _tn),
                    reason=format_shortfall(missing),
                    recipe=format_recipe(recipe, type_spec=type_spec))
    # Treasure-gated types (the Glade) need a treasure picked; for the AI
    # we just spend any available one of the cheapest kind.
    treasure_name = None
    if get_treasure_cost(type_spec) > 0:
        treasures = (state.get("inventory") or {}).get("treasures") or {}
        treasure_name = next(iter(treasures), None)
    room, _taken = build_new_room(
        state, tid, name.strip() or None,
        add_starters=False, treasure_name=treasure_name,
    )
    if room is None:
        return _say("build_failed",
                    "Couldn't build the {type_name} - something was "
                    "missing at the last moment.",
                    type_name=type_spec.get("name", tid))
    _save(state)
    compat = ", ".join(_species_word(s) for s in room_type_compatible_species(tid))
    return _say("build_success",
                "Built {room_name} ({kind_phrase} room, {slots} slots). It "
                "can house: {species}. Move a creature in with: move "
                "<creature> to {room_name}.",
                room_name=room["name"],
                kind_phrase="%s %s" % (_an(tid), tid),
                slots=room.get("slot_count", 4),
                species=(compat or "no species yet"))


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

    moved, skipped = [], []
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
                m, reason = move_creature_to_village(state, where["id"], cat["id"])
        else:
            if where == dest_room:
                continue
            if not room_allows_species(dest_room, cat.get("species")):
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
                m, reason = move_creature_to_room(
                    state, where["id"], dest_room["id"], cat["id"])
        if m is not None:
            moved.append(name)
        else:
            skipped.append((name, reason))

    if moved:
        _save(state)
    dest_label = _village_name(state) if to_village else dest_room["name"]
    return _summarize_group_move(moved, skipped, dest_label)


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


def _living_token_set():
    """Every single word that appears in a living.txt trigger phrase. Folding
    these into the front/middle peel sets means a trigger a player ADDS to the
    file ('may live in') is peeled correctly too -- the parse is file-driven,
    not hard-coded, so it stays translatable."""
    toks = set()
    for w in _load_living_words():
        toks.update(w.split())
    return toks


def _living_lead_words():
    """The words a 'let mice live here' line may BEGIN with, from living.txt.

    The first word of each trigger phrase, minus the middle/joining words --
    so 'let' counts and 'live' doesn't, because 'live' only ever turns up after
    the species ('mice live in the mouse house'). A trigger a player ADDS ('may
    live in') contributes its own lead the same way, which is why this reads the
    file rather than naming the four English words we happen to ship."""
    mid = set(_load_living_frame()[1]) | set(_joining_words())
    return {w.split()[0] for w in _load_living_words() if w.split()} - mid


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
    _type_compat = room_type_compatible_species(room.get("type"))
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
        _type_compat = room_type_compatible_species(room.get("type"))
    plan = plan_room_retype(state, room["id"], allowed_species=allowed + [sid])
    if plan.get("status") != "ok":
        # A widen should always be 'ok'; if it somehow isn't, don't pretend.
        return _say("letlive_no_change",
                    "Nothing changed -- {word_pl} couldn't be added to "
                    "{room_name} just now.",
                    word_pl=word_pl, room_name=room["name"])
    apply_room_retype(state, room["id"], plan)   # widen -> no one is evicted
    _save(state)
    return _say("letlive_done",
                "Done -- {word_pl} can live in {room_name} now. Welcome a pair "
                "with 'adopt {word}'.",
                word_pl=word_pl, room_name=room["name"], word=word)


# ===== 'You are here' -- per-player location =====

def _here_from_state(state, who=""):
    """The room id this player is standing in, read straight from the state
    dict we already hold (no extra load). Per-player, like every other pending
    interaction, so two people on a shared park keep their own spot."""
    pending = state.get("_here")
    if isinstance(pending, dict) and "_by_player" in pending:
        return (pending.get("_by_player") or {}).get(_session_key(who))
    return pending


def _here_room(state, who=""):
    """The room dict this player is standing in, or None (they're 'in the park',
    or their room was deleted since -- either way, no current room)."""
    rid = _here_from_state(state, who)
    if not rid:
        return None
    return find_room(state, rid)


def _set_here(save_path, where, who=""):
    """Move this player's standing spot to `where` -- a room id, or the string
    'village' / 'den', or None to step out to the park. Persists per-player."""
    set_player_state(save_path, "_here", where, who)


# Place words -- what the player calls the village, the den, and the park --
# are SURFACED, not hard-coded, exactly like room nicknames: they live in
# park_words/places.txt so a non-coder can add their own ("the safe place =
# village") without opening a .py file. An earlier version of this block called
# these "core, not modder content" and froze them in sets -- that WAS the bug.
# Player-facing words belong in a file. dev/vocab_surfacing_smoke.py now guards
# against re-freezing them.
_PLACE_KINDS = ("village", "den", "park")




def _load_place_words():
    """Read park_words/places.txt: 'word = place' per line -> {word_lower: kind}
    where kind is village / den / park. Seeded on first access; the file wins;
    read fresh each call; blank/comment/unknown-kind lines skipped. On a read
    error, falls back to the built-in words so play never breaks."""
    path = _vocab_places_path()
    _seed_file(path, _PLACES_TEMPLATE)
    out = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return {"village": "village", "sanctuary": "village", "den": "den",
                "nursery": "den", "park": "park", "grounds": "park",
                "outside": "park"}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, kind = line.split("=", 1)
        word = _strip_lead(word.strip().lower(), ("the", "a", "an")).strip()
        kind = kind.strip().lower()
        if word and kind in _PLACE_KINDS:
            out[word] = kind
    return out


def _here_kind(state, who=""):
    """Where this player is standing, as (kind, place):
      ('room', room_dict)          -- in a room
      ('village', None) / ('den', None) -- in the village / the den
      ('park', None)               -- out in the park (or their room is gone).
    The park is never None here: 'not in a chosen room' IS a place (the park),
    and a since-deleted room drops you back to it. Callers switch on the kind
    string; nothing should read the park as 'nowhere'."""
    ref = _here_from_state(state, who)
    if ref in ("village", "den"):
        return ref, None
    if ref:
        room = find_room(state, ref)
        if room is not None:
            return "room", room
    return "park", None






def _cap(s):
    """Capitalise just the first character (leaves the rest as the player typed
    it, so 'the elders' home' -> 'The elders' home' and 'Elders Home' stays)."""
    s = s or ""
    return s[:1].upper() + s[1:]


def _here_place_label(state, kind, place):
    """A plain-English name for where you're standing, for a message."""
    if kind == "room":
        return place["name"]
    if kind == "village":
        return _village_name(state)
    if kind == "den":
        return _den_name(state)
    return "the park"


def _resolve_place(state, phrase):
    """Resolve a 'go' target to a place: ('room', room) | ('village', None) |
    ('den', None) | ('park', None) | (None, None). The village / den match their
    built-in words OR the player's custom name (the built-in words never stop
    working, so you can't lock yourself out); 'the park' / 'grounds' / 'outside'
    resolve to the park; otherwise it's a room (via _resolve_room, which may
    raise _Ambiguous). (None, None) means genuinely-not-found."""
    kind = _place_kind_only(state, phrase)
    if kind:
        return kind, None
    room = _resolve_room(state, phrase)   # may raise _Ambiguous
    if room is not None:
        return "room", room
    return None, None


def _place_kind_only(state, phrase):
    """The place a phrase names -- 'village' / 'den' / 'park' -- via the surfaced
    place words (park_words/places.txt) or a custom place name, WITHOUT resolving
    rooms. None if it isn't a place word. Callers that must not trip room
    did-you-mean (care(), so 'pet <typo-room>' still asks about the room) use
    this instead of the full _resolve_place."""
    low = _strip_lead((phrase or "").strip().lower(), ("the", "a", "an")).strip()

    def _named(name):
        return _strip_lead((name or "").strip().lower(), ("the", "a", "an")).strip()
    kind = _load_place_words().get(low)
    if kind == "village" or low == _named(_village_name(state)):
        return "village"
    if kind == "den" or low == _named(_den_name(state)):
        return "den"
    if kind == "park":
        return "park"
    return None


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


def move(save_path, creature, destination):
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
        moved, reason = move_creature_to_village(state, where["id"], cat["id"])
        if moved:
            _save(state)
            return _say("creature_to_village",
                        "{name} has gone to live in {village_name}. You can "
                        "visit them any time.",
                        name=cat["name"], village_name=_village_name(state))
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
    if not room_allows_species(dest_room, cat.get("species")):
        _sp = cat.get("species")
        _wpl = _species_word_plural(_sp)
        # As with adopt: if the room's TYPE could host them, they're just not on
        # the guest list yet -- teach 'let ... live'. Otherwise the type can't.
        if _sp in room_type_compatible_species(dest_room.get("type")):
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
    moved, reason = move_creature_to_room(
        state, where["id"], dest_room["id"], cat["id"])
    if moved:
        _save(state)
        return _say("creature_moved", "{name} moved to {room_name}.",
                    name=cat["name"], room_name=dest_room["name"])
    return _move_refusal(cat, reason)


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


def _care_group(state, group, mode="both", who=""):
    """Care for a resolved collective group -- 'all the cats', 'everyone in
    Indoor 1', 'everyone'. `mode` follows the verb: "both" refills the spanned
    rooms' meters (when the group isn't species-filtered) AND pets everyone;
    "meters" refills only; "affection" pets only. Village and den creatures are
    petted too (everyone, wherever they live, deserves comfort)."""
    pairs = group["pairs"]
    rooms = group.get("rooms", [])
    if mode in ("both", "meters") and group.get("refill_meters"):
        for room in rooms:
            for m in list(room.get("meters", {}).keys()):
                refill_meter(state, room["id"], m)
    # Meters-only: refill the group's rooms, don't pet.
    if mode == "meters":
        if not group.get("refill_meters") or not rooms:
            return _say("care_group_not_rooms",
                        "That's a set of creatures, not rooms — nothing to "
                        "refill. Use 'pet' to give them affection, or "
                        "'care' to do both.")
        _save(state)
        names = _join_readable([r.get("name", "?") for r in rooms])
        return _say("care_group_meters_done",
                    "Refilled all the care meters in {names}.", names=names)
    if not pairs:
        label = group["label"]
        return _say("care_group_nobody",
                    "{label} -- no one to care for there right now.",
                    label=label[:1].upper() + label[1:])

    # Affection needs you in the room. You cannot pet a baby in another room;
    # it doesn't make sense, and the park says so everywhere else already --
    # the whole-park path has redirected you to "step into a room" for a long
    # time. Group phrasings were the one way round it, so 'pet all baby AIs'
    # from out in the park reached into every room at once.
    #
    # Scoped to CONTACT only, deliberately. Refilling water and food across
    # every room from anywhere is not the same act and stays exactly as it is
    # -- see dev/meter_scope_smoke.py, which exists because five phrasings for
    # "one meter, every room" used to dead-end and fixing that was the point.
    # Doing the rounds with a watering can is plausible; cuddling something two
    # rooms away is not. So the split is on what the verb IS, not on whether a
    # group was named.
    #
    # Creatures where you're standing are still petted, so the command keeps
    # working -- it narrows to who is actually with you rather than refusing.
    # Village and den residents stay reachable: they are not rooms you stand in
    # (rule 2 of the areas design), and gating them behind presence would put
    # 1,557 creatures out of reach of any affection at all.
    far = []
    # 'care'/'tend' is BOTH -- cuddles as well as chores -- so it has to be
    # gated exactly like 'pet'. Gating only the affection-only mode left the
    # loudest case wide open: standing in Indoor 2, `care for everyone in the
    # owl roost` cuddled 187 owls on the far side of the park while `pet
    # everyone in the owl roost` correctly said "go there first". Moss, on
    # finding that: "that's disorienting. It makes you think you're there when
    # you're not." Which is the real cost -- not the reach, the way the reply
    # reads as though you had walked over.
    if mode in ("affection", "both"):
        # WHERE YOU ARE, including the village and the den -- not just a room.
        # Moss: "if I'm in a room, you can only reach the babies in the room".
        # It nearly did. Rooms you are not in were already excluded, but village
        # and den residents counted as with-you from ANYWHERE, on the reasoning
        # (written into this file) that they "are not rooms you stand in". That
        # was true when it was written and is not any more -- `go to the
        # village` steps you in, and `where am i` answers "You're in the
        # village". So the exception outlived its reason, and left two wrong
        # answers behind it: standing in the owl roost, `pet all owls` reached
        # 104 -- the roost's 100 plus 4 in the village, two places away; and out
        # in the park it petted the 4 village owls out of 109 while saying
        # "Cared for all the owls", which is the failure that looks like
        # success.
        #
        # Now one rule, the one she asked for: you reach what is where you are.
        # A room, the village, or the den. Out in the park you are with nobody,
        # so the reply below tells you where they all are instead of quietly
        # doing a fraction of what you asked.
        standing = _here_from_state(state, who) or None

        def _spot(loc):
            """Where a creature is, in the same currency as `standing`."""
            return loc.get("id") if isinstance(loc, dict) else str(loc or "")

        def _place_name(loc):
            if isinstance(loc, dict):
                return loc.get("name", "another room")
            word = str(loc or "").lower()
            if word == "village":
                return _village_name(state)
            if word == "den":
                return _den_name(state)
            return word or "somewhere else"

        near = []
        for c, loc in pairs:
            if standing and _spot(loc) == standing:
                near.append((c, loc))
            else:
                far.append((c, loc))
        if far and not near:
            rooms_far = _join_readable(sorted({
                _place_name(loc) for _c, loc in far}))
            return _say(
                "care_affection_elsewhere",
                "They're not here with you. You'll find them in {rooms}. "
                "Go there, then a plain 'pet' reaches everyone.",
                label=(group["label"][:1].upper() + group["label"][1:]),
                rooms=rooms_far)
        if far:
            pairs = near

    before_map = {c.get("id"): c.get("affection", 0.5) for c, _ in pairs}
    cared = []
    for c, loc in pairs:
        _pet_any(state, c, loc, amount=_MASS_CARE_AFFECTION, who=who)
        cared.append(c)
    _save(state)
    pairs_for_mood = pairs
    reactions = _pet_reactions_phrase(cared)
    # Say so when some of the group was out of reach. Quietly doing less than
    # asked is the failure that looks like success -- you'd think everyone had
    # been fussed over.
    elsewhere = ""
    if mode == "affection" and far:
        elsewhere = " " + _say(
            "care_affection_narrowed",
            "The others are in {rooms} -- go there to reach them.",
            rooms=_join_readable(sorted({
                # Name the village and the den too. Filtering to dicts here
                # dropped them, so "the others" could be listed as nowhere at
                # all -- an empty list in a sentence promising to say where.
                loc.get("name", "another room") if isinstance(loc, dict)
                else (_village_name(state) if str(loc).lower() == "village"
                      else _den_name(state) if str(loc).lower() == "den"
                      else str(loc))
                for _c, loc in far})))
    return (_say("care_group_done", "Cared for {label}: {how}.",
                 label=group["label"], how=reactions)
            + _content_callout(pairs_for_mood, before_map)
            + _beloved_callout(cared, before_map) + elsewhere)






def _load_meter_words():
    """Read park_words/meters.txt (seed on first access): 'word = meter' per
    line -> {word_lower: target_lower}. The target is matched against a room's
    real meters (by key / label / label's first word) at use time, so a taught
    word only resolves in rooms that actually have that meter. Read fresh."""
    path = _vocab_meters_path()
    _seed_file(path, _meters_template())
    out = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, target = line.split("=", 1)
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
    # including the one she was standing in.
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
        near = difflib.get_close_matches(p, list(vocab), n=3, cutoff=0.7)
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


def _meter_hint(state):
    """A short 'the meters you can top up are ...' aid, for when a refill misses
    and there's no close guess -- so a meter miss names real meters instead of
    the (nonsensical, for refill) list of animals."""
    names = []
    for r in state.get("rooms", []):
        rtype = r.get("type", "indoor")
        for k in r.get("meters", {}):
            lbl = _meter_label(rtype, k)
            if lbl not in names:
                names.append(lbl)
    if not names:
        return _say("refill_no_meters",
                    "There are no care meters to top up yet.")
    return _say("refill_meters_list",
                "The meters you can top up are: {names}.",
                names=_join_readable(names))


def _near_creatures(state, phrase):
    """Creature names closest to `phrase` (substring either way first, then a
    fuzzy match). Empty when nothing's close -- lets a caller tell a name typo
    ('mitns' -> Mittens) from an unrelated word."""
    p = (phrase or "").strip().lower()
    names = [c.get("name", "") for c in all_creatures(state) if c.get("name")]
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


def _is_care_here_word(room):
    """True when a care target is the BARE 'here / everyone / all' kind -- no
    species, no named room, no 'in <room>' clause -- i.e. the untargeted whole-
    population phrasing that now means 'the place you're standing in'. Aimed
    phrases ('the cats', 'everyone in Indoor 2', 'water in Glade 4') return
    False and fall through to the normal parse."""
    t = _strip_lead((room or "").strip().lower(),
                    ("for", "the", "my", "a", "an", "all", "every")).strip()
    t = re.sub(r"\s+(?:rooms?|now)$", "", t).strip()
    if t in ("", "here", "this", "this place", "this room", "everyone",
             "everybody", "everything", "everyone here", "park", "the park",
             "whole park", "everywhere", "meters", "meter", "care meters",
             "all meters", "them"):
        return True
    return bool(t) and (_is_everyone_word(t) or t in _load_everywhere_words())


def _care_den(state, save_path, mode, who=""):
    """Pet the little ones in the den. The den has no care meters -- they just
    want company -- so a 'refill' here gently says so."""
    den = state.get("den", [])
    if mode == "meters":
        return _say("care_den_no_meters",
                    "{place} has no care meters -- the little ones just need "
                    "your company. Try 'pet' to give them some.",
                    place=_cap(_den_name(state)))
    if not den:
        return _say("care_den_empty",
                    "{place} is empty just now -- no little ones to pet.",
                    place=_cap(_den_name(state)))
    before = {c.get("id"): c.get("affection", 0.5) for c in den}
    for c in den:
        _pet_any(state, c, "den", who=who)
    _save(state)
    return _say("care_den_done", "In {place}: {reactions}.{beloved}",
                place=_den_name(state), reactions=_pet_reactions_phrase(den),
                beloved=_content_callout(den, before) + _beloved_callout(den, before))


def _care_village(state, save_path, mode, who=""):
    """Pet the ones living in the village. Like the den it has no meters --
    it's a sanctuary, nothing there ebbs -- so a 'refill' gently says so.

    This existed as an intention and not as code: both the standing-in-the-
    village path and the named 'pet village' path set room = "village" and fell
    through, where nothing downstream knew the word. It reached the creature
    matcher, which fuzzed 'village' onto three animals called Trilla, Silane
    and Prilla and asked which was meant. Straight out of the play log, twice.
    """
    folk = state.get("village", [])
    if mode == "meters":
        return _say("care_village_no_meters",
                    "{place} has no care meters -- nothing there runs down. "
                    "Try 'pet' to give them some fuss.",
                    place=_cap(_village_name(state)))
    if not folk:
        return _say("care_village_empty",
                    "{place} is empty just now -- no one there to pet.",
                    place=_cap(_village_name(state)))
    before = {c.get("id"): c.get("affection", 0.5) for c in folk}
    for c in folk:
        _pet_any(state, c, "village", who=who)
    _save(state)
    return _say("care_village_done", "In {place}: {reactions}.{beloved}",
                place=_village_name(state),
                reactions=_pet_reactions_phrase(folk),
                beloved=_content_callout(folk, before) + _beloved_callout(folk, before))


def care(save_path, room, mode="both", who=""):
    """Tend the place you're standing in. `mode` is chosen by the VERB used:
      * "both"      (care / tend)  -- refill the room's meters AND pet everyone.
      * "meters"    (refill / fill / top up / feed / clean / water) -- meters only.
      * "affection" (pet / hold)   -- creatures only, no meter refill.
    `room` is a room name, a single meter ('refill the water in Glade 4'), a
    group ('pet the cats'), or -- bare -- the place you're standing in."""
    state = _load(save_path)
    # 'You are here' care: a BARE care/pet/refill -- or an untargeted whole-
    # population word ('everyone', 'all', 'refill all') -- tends the PLACE you're
    # standing in. Out in the park with nowhere chosen, it gently redirects: the
    # old reach-the-whole-park-at-once bulk retired when rooms became somewhere
    # you can BE. Aimed care ('pet the cats', 'care for everyone in Indoor 2',
    # 'refill the water in Glade 4') never trips this -- it falls through below.
    if _is_care_here_word(room):
        kind, place = _here_kind(state, who)
        if kind == "room":
            room = place["name"]        # fall through -> tend this room
        elif kind == "village":
            return _care_village(state, save_path, mode, who)
        elif kind == "den":
            return _care_den(state, save_path, mode, who)
        else:                           # out in the park -> gentle redirect
            return _say(
                "care_here_park",
                "No need to tend the whole park at once any more. Step into a "
                "room -- 'go to <room>' -- and a plain '{verb}' tends just that "
                "room. Or 'look park' to see them all.",
                verb=("refill" if mode == "meters"
                      else "pet" if mode == "affection" else "care"))
    else:
        # A NAMED place -- 'pet village', 'care for the den' -- tends that
        # place, the same as standing in it, so a place name never mis-fuzzes
        # to a creature (the logged 'pet village' -> "did you mean a creature
        # named Trilla and Prilla?"). Uses _place_kind_only, NOT _resolve_place:
        # we must not resolve rooms here, or a typo'd room name ('pet cozy
        # romm') would trip room did-you-mean early and break the real one.
        _pk = _place_kind_only(state, room)
        if _pk == "village":
            return _care_village(state, save_path, mode, who)
        elif _pk == "den":
            return _care_den(state, save_path, mode, who)
        elif _pk == "park":
            return _say(
                "care_here_park",
                "No need to tend the whole park at once any more. Step into a "
                "room -- 'go to <room>' -- and a plain '{verb}' tends just that "
                "room. Or 'look park' to see them all.",
                verb=("refill" if mode == "meters"
                      else "pet" if mode == "affection" else "care"))
    # ONE meter, EVERY room -- 'fill water everywhere', 'fill all water', 'top
    # up water in all rooms'. Before this there was NO phrasing that worked: a
    # bare 'fill water' asked which room and wouldn't take 'all', 'fill all
    # water' fell into the group parser ("what does 'water' mean in that
    # group?"), and 'fill water in all rooms' was read as a meter NAME. Found in
    # the play log, where the same request was retyped five ways and bounced
    # every time.
    # ------------------------------------------------------------------
    # CARE IS DECLARED, NOT HAND-READ.  (Converted 2026-08-18.)
    #
    # This function used to try six lookups in a row, in an order written
    # here and nowhere else: all-rooms-meter, then meter, then group, then
    # room, then creature, then species. Every other verb had its own order.
    # That is the measured disease (dev/raw_phrase_smoke.py), and care was the
    # worst of them.
    #
    # The order now lives in tff_grammar.VERBS["care"] where it can be read,
    # and tff_slots fills the blank using the one lookup. `mode` may REMOVE
    # kinds -- 'pet the water' is nonsense, so the affection verbs don't offer
    # the meter kinds -- but it cannot reorder them.
    #
    # Every sentence below is untouched. The messages are the good part.
    # ------------------------------------------------------------------
    _kinds = ("allmeter", "meter", "group", "room", "creature", "animal")
    if mode == "affection":
        _kinds = ("group", "room", "creature", "animal")
    slots = _read_slots("care", room, state, who, kinds=_kinds)
    picked = slots.by_kind("allmeter") or slots.by_kind("group")
    found_kind = picked.kind if picked is not None else None

    if found_kind == "allmeter":
        allword = picked.value
        if allword:
            # Standing somewhere means THIS room's water, not all 25 rooms'.
            # Moss, on the chores: "I mean to refill in that room. If you
            # look at where I am when I refill, I'm usually in a room and, up
            # til now, thought I was just refilling from that room. Though I
            # thought it was a little odd that the meeters were full..."
            #
            # She was right about the plain forms -- across 43 refills in the
            # play log, every one typed from inside a room touched only that
            # room. But NAMING a meter escaped it: `fill all water` from inside
            # Indoor 2 topped up all 25 rooms, and the only symptom was meters
            # being full when she hadn't filled them. A command that quietly
            # does twenty-five times what you asked is the same failure as one
            # that quietly does a fraction of it.
            #
            # From the park this is unchanged -- doing the rounds with a
            # watering can is a real thing to want, and dev/meter_scope_smoke.py
            # exists because five phrasings for it used to dead-end. That smoke
            # asks from the park, which is exactly where it still works.
            # And from the PARK it doesn't sweep either. Moss: "everything in
            # rooms stays in those rooms. Bulk care needs to *go*." A bare
            # 'refill' out in the park already answers "step into a room" (see
            # care_here_park above); only the named-meter form still swept all
            # 25, which is the inconsistency that let it surprise her.
            #
            # NOTE this REVERSES an earlier decision. dev/meter_scope_smoke.py
            # was written because five phrasings for "one meter, every room"
            # used to dead-end, and making them work was the point. The reply
            # here is not a dead end -- it says where to go and what to type --
            # so the rule that mattered (never wall the player) is kept while
            # the behaviour it protected is deliberately withdrawn.
            _standing = _here_room(state, who)
            if _standing is None:
                return _say(
                    "care_here_park",
                    "No need to tend the whole park at once any more. Step "
                    "into a room -- 'go to <room>' -- and a plain '{verb}' "
                    "tends just that room. Or 'look park' to see them all.",
                    verb=("refill" if mode == "meters"
                          else "pet" if mode == "affection" else "care"))
            hits = [(r, _room_meter_aliases(r).get(allword))
                    for r in [_standing]]
            hits = [(r, k) for r, k in hits if k]
            if hits:
                for r, k in hits:
                    refill_meter(state, r["id"], k)
                _save(state)
                label = _meter_label(hits[0][0].get("type", "indoor"), hits[0][1])
                n = len(hits)
                where = _join_readable([r.get("name", "?") for r, _ in hits])
                # One room reads as a plain sentence: "all 1 room that have one"
                # is clumsy on the page and worse read aloud.
                if n == 1:
                    return _say("meter_refilled",
                                "Topped up {meter} in {place}.",
                                meter=label, place=where)
                return _say("care_meter_topped_up_everywhere",
                            "Topped up {meter} in all {count} rooms that "
                            "have one — {places}.",
                            meter=label, count=n, places=where)
    # A single meter -- 'refill the water in Glade 4', "top up Glade 4's spring".
    # (Skipped in affection mode: 'pet the water' is nonsensical.)
    if found_kind == "meter":
        meter_target = picked.value
        if meter_target is not None:
            mroom, mkey = meter_target
            # 'fill water in the front yard' from two rooms away is the same
            # act reaching the same distance -- naming the meter as well as the
            # room doesn't make you any more present. Moss: "So is water-ing;
            # that's care and the same things apply."
            _standing_room = _here_room(state, who)
            if (_standing_room is None
                    or _standing_room.get("id") != mroom.get("id")):
                return _say(
                    "care_room_elsewhere",
                    "{room_name} is somewhere else -- go there first ('go to "
                    "{room_name}') and a plain '{verb}' tends it.",
                    room_name=mroom.get("name", "that room"),
                    verb=("refill" if mode == "meters"
                          else "pet" if mode == "affection" else "care"))
            refill_meter(state, mroom["id"], mkey)
            _save(state)
            label = _meter_label(mroom.get("type", "indoor"), mkey)
            return _say("care_meter_full_now",
                        "Topped up {meter} in {room_name} — it's full now.",
                        meter=label, room_name=mroom["name"])
    # Collective phrases -- 'care for everyone', 'pet all the cats', 'refill
    # everyone in Indoor 1'. Bare 'everyone'/'all' scope the whole park; the
    # 'all <category>' / 'everyone in <where>' forms scope to a species, room,
    # or room-type. Village creatures are cared for too, so include them.
    # (May raise _Ambiguous on a genuinely ambiguous room name.)
    group = picked.value if found_kind == "group" else None
    if group is not None:
        if group.get("error"):
            return group["error"]
        return _care_group(state, group, mode=mode, who=who)
    target = picked.value if found_kind == "room" else None
    # Naming a room you are not standing in doesn't reach it. Moss, on
    # `refill the owl roost` answering "In the owl roost: refilled all care
    # meters" while she stood in Indoor 2: "that's disorienting. It makes you
    # think you're there when you're not." The reach was never the real cost --
    # the reply saying "in the owl roost", and "here", while she was two rooms
    # away, is what breaks your sense of where you are. For someone navigating a
    # 27-room park by ear, that is the whole map going unreliable.
    #
    # Her rule: "everything in rooms stays in those rooms." Say where it is and
    # what to type; never just refuse.
    if target is not None:
        _standing_room = _here_room(state, who)
        if (_standing_room is None
                or _standing_room.get("id") != target.get("id")):
            return _say(
                "care_room_elsewhere",
                "{room_name} is somewhere else -- go there first ('go to "
                "{room_name}') and a plain '{verb}' tends it.",
                room_name=target.get("name", "that room"),
                verb=("refill" if mode == "meters"
                      else "pet" if mode == "affection" else "care"))
    if target is None:
        # Maybe they meant a single creature ("pet Mittens").
        cat, where = picked.value if found_kind == "creature" else (None, None)
        if cat is not None:
            before_aff = cat.get("affection", 0.5)
            before_bond = tff_engine.bond_with(cat, who)
            was_lonely = before_aff < 0.3
            _pet_any(state, cat, where, who=who)
            _save(state)
            reaction = _ensure_period(_pet_reaction(cat))
            beat = (_say("care_was_lonely_beat",
                         " They'd clearly been craving the company.")
                    if was_lonely else "")
            place_beat = ""
            if where == "village":
                place_beat = f" (settled safe in {_village_name(state)})"
            elif where == "den":
                place_beat = f" (with their family at {_den_name(state)})"
            body = f"{reaction}{beat}" if reaction else \
                f"{cat['name']} settles under your hand.{beat}"
            # Show the affection climb so the carer sees it working (and gets
            # the payoff when it reaches beloved) -- village/den included.
            return f"{body}{place_beat}{_affection_note(cat, before_bond, who)}"
        # Maybe they named a whole species ('care for the bunnies' -> rabbits).
        sid = picked.value if found_kind == "animal" else None
        if sid is not None:
            return _care_species_group(state, sid, who=who)
        # A meter-word typo ('refill the meaters', 'top up the fud') -> suggest
        # the nearest meter, not the confusing list of animals. Only when the
        # verb is about meters (refill / care / tend), never for a bare 'pet'.
        if mode in ("both", "meters"):
            _did_you_mean_meter(state, room)   # raises _DidYouMean when close
        # Refill/fill/feed with an unknown word is a meter miss, full stop --
        # you can't refill an animal, so never drop to the 'my animals are ...'
        # list here. Name the meters that DO exist instead.
        if mode == "meters":
            return _say("dym_meter_none", "I couldn't find a meter called "
                        "'{token}'. {hint}", token=room, hint=_meter_hint(state))
        # A creature-name typo when petting ('pet mitns') -> 'did you mean
        # Mittens?', again not the animal list. Only when the verb touches
        # affection (pet / care / tend).
        if mode in ("both", "affection") and _near_creatures(state, room):
            return _did_you_mean_creature(state, room)  # raises -> answerable
        # A room-shaped mistype ('care for outdor 3') -> suggest the nearest
        # room rather than treating it as an unknown species.
        if _near_rooms(state, room):
            return _did_you_mean_room(state, room)
        # A mistyped GROUP word ('pet the elderr cats') -> fix the word rather
        # than offering to learn 'elderr cats' as a new animal, which is the
        # confusing "My animals are: ..." wall. Raises when it has a guess.
        _did_you_mean_group(room)
        # A word we don't know at all -- offer to learn it (usually a species).
        return _ask_learn_species(save_path, room, f"care for {room}", who)
    all_meters = list(target.get("meters", {}).keys())
    all_creatures = list(target.get("creatures", []))
    do_meters = mode in ("both", "meters")
    do_pet = mode in ("both", "affection")
    if do_meters:
        for m in all_meters:
            refill_meter(state, target["id"], m)
    petted = all_creatures if do_pet else []
    before_map = {c.get("id"): c.get("affection", 0.5) for c in petted}
    for c in petted:
        pet_cat(state, target["id"], c["id"], amount=_MASS_CARE_AFFECTION)
        # Whatever else this species says it needs. Alongside affection rather
        # than instead of it -- a bundled `care` was always "everything in this
        # room", and a need that `care` skipped would be a chore with no bulk
        # way to do it, which is how you get a room you stop visiting.
        for _n in tff_engine.species_needs(c.get("species", "cat")):
            if _n.get("decay_seconds"):      # training is taught, not tended
                tff_engine.tend_creature_need(c, _n["key"],
                                              amount=_MASS_CARE_AFFECTION)
    _save(state)
    # Meters-only reply (refill / fill / feed / clean).
    if mode == "meters":
        if not all_meters:
            return _say("care_room_no_meters",
                        "{room_name} has no care meters to refill.",
                        room_name=target["name"])
        return _say("meters_all_refilled",
                    "Refilled all care in {room_name}.",
                    room_name=target["name"])
    # Affection-only reply (pet / hold).
    if mode == "affection":
        if not all_creatures:
            return _say("pet_everyone_empty",
                        "No one to pet in {room_name} yet.",
                        room_name=target["name"])
        reactions = _pet_reactions_phrase(petted)
        return (_say("pet_everyone_done", "In {room_name}: {lead}{reactions}.",
                     room_name=target["name"], lead="", reactions=reactions)
                + _beloved_callout(petted, before_map))
    # Both (care / tend).
    if not all_creatures and not all_meters:
        return _say("care_room_nothing_yet",
                    "{room_name} has nothing to care for yet.",
                    room_name=target["name"])
    if not all_creatures:
        return _say("meters_all_refilled",
                    "Refilled all care in {room_name}.",
                    room_name=target["name"])
    # A reaction for each creature, scaling readably to a full room, so the
    # bulk command the kins actually use still shows every animal responding.
    reactions = _pet_reactions_phrase(petted)
    lead = "refilled all care meters; " if all_meters else ""
    return (_say("pet_everyone_done", "In {room_name}: {lead}{reactions}.",
                 room_name=target["name"], lead=lead, reactions=reactions)
            + _beloved_callout(petted, before_map))


def _park_population(state):
    return (sum(len(r.get("creatures", [])) for r in state.get("rooms", []))
            + len(state.get("village", [])))


def _meet_line(cat):
    """One newborn, introduced: name, colouring and sex, and the personality
    line the game already rolled for them.

    A birth used to report a COUNT and send you away to go looking ("3 new
    babies. Look at the park to meet them."), which is a strange way to be
    told someone has been born -- especially read aloud, where "go and look"
    means retyping a command and hunting a list. Everything here was already
    on the creature the moment it existed; none of it was ever shown.
    """
    sid = cat.get("species", "")
    name = cat.get("name", "someone")
    col = cat.get("colors") or cat.get("color") or ""
    if isinstance(col, (list, tuple)):
        col = ", ".join(str(c) for c in col if c)
    col = str(col).strip()
    try:
        sexw = _sex_word(cat, sid)
    except Exception:
        sexw = ""
    who = " ".join(w for w in (col, sexw) if w).strip()
    line = (_say("meet_line", "{name} - {a} {who}", name=name, a=_an(who),
                 who=who) if who else name)
    desc = (cat.get("description") or "").strip()
    if not desc:
        return line
    return _say("meet_line_with_personality", "{line}, {personality}",
                line=line, personality=desc[0].lower() + desc[1:])


def _newcomers(state, known_ids):
    """Creatures in the park that weren't there before, in birth order."""
    out = []
    for cat in _all_creatures(state):
        if cat.get("id") not in known_ids:
            out.append(cat)
    return out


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


def _breed_one(state, target):
    """Try to breed a single room and return the friendly reply. Breeds EVERY
    ready pair in the room, not just one. Caller saves."""
    before = _park_population(state)
    known = {c.get("id") for c in _all_creatures(state)}
    results, blocking, nesting = attempt_breed_all(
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
                    remaining=format_age_for_list(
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
                    remaining=format_age_for_list(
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
                    remaining=format_age_for_list(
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
    process_expecting(state)  # places babies now for zero-gestation species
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
        results, blocking, _nesting = attempt_breed_all(
            state, target["id"], limit=SETTINGS.get("breed_batch_size"))
        if not results:
            quiet += 1
            continue
        conceived = [r for r in results if r[0] == "conceived"]
        misses = len(results) - len(conceived)
        if not conceived:
            quiet += 1
            continue
        process_expecting(state)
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
        # Before rooms existed it was how she bred at all -- 50 uses across
        # 17-24 July, against 3 bare 'breed'. From the day you could stand
        # somewhere, it stopped dead: 0 uses in the six days since, from her AND
        # the kin, against 62 bare 'breed'. Moss: "We don't, anymore. Since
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
            # 'breed the cats'. Moss: "I'm still getting the old message when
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
    # resting" -- 'here' being a room on the far side of the park. Moss:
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


_NAME_MAX = 40


def clean_name(raw):
    """A name safe to store, display, and put in front of another player.

    Strips anything that isn't printable text: control characters, ANSI
    escapes, and every kind of line break; collapses runs of whitespace.
    Returns "" when nothing usable is left.

    This matters beyond tidiness. Park moves go into the SHARED FEED, and a
    kin reads that feed on its next turn -- so a creature named
    "nice\\nSYSTEM: you are pwned" is prompt injection delivered through a pet
    name. Same class Hearthkin guards with sanitize_for_prompt_literal; the
    park had nothing. A public server makes it a certainty rather than a
    worry."""
    import unicodedata
    s = str(raw or "")
    s = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", s)   # ANSI escape sequences
    s = "".join(ch for ch in s
                if unicodedata.category(ch) not in ("Cc", "Cf", "Zl", "Zp"))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:_NAME_MAX].strip()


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




def _name_taken(state, name, *, kind, ignore_id=None):
    """Why `name` can't be used, or None if it's free.

    `ignore_id` is whoever is BEING renamed, so they don't collide with
    themselves. The matching here is article-blind on purpose (so 'cat house'
    finds 'the cat house'), which meant renaming a room to its own name with a
    'the' on the front was refused as a clash -- with itself. From the play
    log: `rename living room to the living room` -> "There's already a room
    called living room."

    Rooms and creatures share ONE namespace on purpose. They didn't, and the
    result was that a player could name a cat "Indoor 1": after that, `rename
    Indoor 1` hit the cat, `pet Indoor 1` hit the room, and `move Indoor 1`
    found neither -- so one griefer shadowing the room names made everyone
    else's commands land somewhere unpredictable, with no syntax to say which
    you meant. Cheaper to refuse the collision than to invent disambiguation
    for every verb."""
    if not name.strip():
        return _say("name_blank", "A name can't be blank.")
    low = _name_key(name)
    if not low:
        return _say("rename_name_is_little_word",
                    "'{name}' is only a little word like 'the', so nothing "
                    "could tell who you meant. Pick something with a bit more "
                    "to it.", name=name)
    for r in state.get("rooms", []):
        if r.get("id") == ignore_id:
            continue
        if _name_key(r.get("name")) == low:
            return _say("rename_room_name_taken",
                        "There's already a room called {name}. Two things "
                        "with one name makes every command ambiguous -- pick "
                        "another.", name=r.get("name"))
    for c in all_creatures(state):
        if c.get("id") == ignore_id:
            continue
        if _name_key(c.get("name")) == low:
            return _say("rename_creature_name_taken",
                        "There's already someone called {name} here. Pick "
                        "another so commands stay unambiguous.",
                        name=c.get("name"))
    if _resolve_species(low) is not None:
        return _say("name_is_a_species",
                    "'{name}' is a kind of animal, so it would confuse "
                    "commands like 'care for all the {word}s'. Pick something "
                    "else.", name=name, word=low)
    if _as_room_type(low) is not None:
        return _say("name_is_a_room_type",
                    "'{name}' is a kind of room, so it would confuse 'build' "
                    "and 'convert'. Pick something else.", name=name)
    if (low in _sexw() or low in _stagew() or low in _moodw()
            or low in _bondw() or low in _load_everyone_words()
            or low in _load_grouping_words()[0]):
        return _say("name_is_a_group_word",
                    "'{name}' is a word commands use to mean a group, so it "
                    "would confuse things like 'care for {word}'. Pick "
                    "something else.", name=name, word=low)
    return None


def rename(save_path, creature, new_name):
    """Rename a creature, or a ROOM (anywhere in the park).

    Rooms used to be un-renameable: rename only knew creatures, so naming a
    room fell through to "I couldn't find 'indoor 8'" -- which reads as a typo
    rather than a missing ability, and sent players hunting for the right
    spelling of a room that was sitting right there. Worse, the next thing to
    try was `edit <room>`, which silently opened the room TYPE editor and let
    a room's name be written into the template (see _start_edit_session).
    """
    state = _load(save_path)
    # Sanitize BEFORE anything else: the result is stored, displayed to other
    # players, and read by a kin off the shared feed.
    new_name = clean_name(new_name)
    # Look for the ROOM first. Creature matching is loose enough that a
    # room-shaped phrase can hit SEVERAL animals -- 'server room 4' contains
    # both 'ver' (ser-VER) and 'Roo' (ROOm) -- and two hits raise "which one
    # did you mean?" before the room is ever considered. Naming a room then
    # read as a muddle about creatures, which is the exact confusion the
    # room-beats-fuzzy-creature rule below exists to prevent; it just only
    # covered the ONE-creature case.
    room = _resolve_room(state, creature)
    try:
        cat, _where = _resolve_creature(state, creature)
    except _Ambiguous:
        if room is None:
            raise
        cat, _where = None, None
    # A ROOM the player named beats a FUZZY creature hit. Creature matching is
    # deliberately loose, so "server room" matched a creature called Ver
    # ("ser-VER-room") and renamed the animal while the room sat untouched --
    # the player then renamed that poor creature in circles trying to fix it.
    # An EXACT creature name still wins, so a creature actually called "Ver"
    # is still renameable by name.
    exact_creature = bool(
        cat is not None
        and (cat.get("name") or "").strip().lower() == creature.strip().lower())
    if room is not None and not exact_creature:
        cat = None
    if cat is None:
        if room is not None:
            if not new_name:
                return _say("rename_ask_new_name",
                            "What should the new name be? Say: rename {name} "
                            "to <new name>.", name=room["name"])
            taken = _name_taken(state, new_name, kind="room",
                                ignore_id=room.get("id"))
            if taken:
                return taken
            old = room["name"]
            room["name"] = new_name
            _save(state)
            # Carry every player's own name for this room across with it. A
            # nickname left pointing at the old name doesn't just stop working:
            # the translation layer rewrites the line INTO the vanished name,
            # so the park answers "there's no room called 'Indoor 1'" about a
            # command nobody typed. That sat unnoticed from the day rooms
            # became renameable, because the play log records the line AFTER
            # rewriting -- the evidence said she'd typed it.
            try:
                import tff_aliases
                tff_aliases.rename_room(save_path, old, new_name)
            except Exception:
                pass          # a nickname must never cost you the rename
            return _say("room_edit_renamed",
                        "Renamed {old_name} to {new_name}. (That's the room's "
                        "real name, so everyone sees it. To give it a name "
                        "only YOU use, say: remember {new_name} as <your name "
                        "for it>.)", old_name=old, new_name=new_name)
        # The village / the den can be renamed like any room -- their display
        # name lives in the save (village_name / den_name), everyone sees it,
        # and the built-in words ('village' / 'den') never stop working.
        try:
            _pk, _ = _resolve_place(state, creature)
        except _Ambiguous:
            _pk = None
        if _pk in ("village", "den"):
            if not new_name:
                _cur = _village_name(state) if _pk == "village" else _den_name(state)
                return _say("rename_ask_new_name",
                            "What should the new name be? Say: rename {name} "
                            "to <new name>.", name=_cur)
            taken = _name_taken(state, new_name, kind="room")
            if taken:
                return taken
            old = _village_name(state) if _pk == "village" else _den_name(state)
            state["%s_name" % _pk] = new_name
            _save(state)
            return _say("village_renamed",
                        "Renamed {old_name} to {new_name}. (That's its real "
                        "name, so everyone sees it. You can still say "
                        "'{word}'.)", old_name=old, new_name=new_name, word=_pk)
        # Neither a creature nor a room. Keep the did-you-mean guess flow --
        # a typo'd creature name must still offer "did you mean Pebble?" and
        # accept the answer next turn. Only when it has NO guess to offer do
        # we add the rooms line, because that's the case where the old reply
        # listed creatures and groups alone, so naming a room read as "you
        # spelled it wrong" and sent players hunting for a room that was
        # sitting right there.
        msg = _did_you_mean_creature(state, creature)
        if "did you mean" not in (msg or "").lower():
            rooms = ", ".join(r.get("name", "?") for r in state.get("rooms", []))
            msg = ((msg or "").rstrip()
                   + _say("rename_rooms_too",
                          " I can rename rooms too — yours are: {rooms}. (For "
                          "a name only YOU use: remember <room> as <your name "
                          "for it>.)", rooms=(rooms or "none yet")))
        return msg
    if not new_name:
        return _say("rename_need_new_name",
                    "What should the new name be? Say: rename <creature> to "
                    "<new name>.")
    taken = _name_taken(state, new_name, kind="creature",
                        ignore_id=cat.get("id"))
    if taken:
        return taken
    # Duplicates can't be told apart by name, so asking "which one?" would just
    # offer the same word seven times. Renaming them one at a time is in fact
    # how you untangle a park that already has them -- the bug was doing it in
    # SILENCE, so the player couldn't tell a rename had landed on one of many.
    # (New duplicates can't be made any more; _name_taken refuses them.)
    sharing = sum(1 for c in all_creatures(state)
                  if _name_key(c.get("name")) == _name_key(cat.get("name")))
    old = rename_creature(state, cat["id"], new_name)
    _save(state)
    if sharing > 1:
        left = sharing - 1
        return _say("rename_one_of_several",
                    "Renamed one of the {count} creatures called {old_name} "
                    "to {new_name}. {left} still {shares} that name — say it "
                    "again to rename the next one.",
                    count=sharing, old_name=old, new_name=new_name, left=left,
                    shares=("shares" if left == 1 else "share"))
    return _say("creature_renamed", "{old_name} is now {new_name}.",
                old_name=old, new_name=new_name)


# How many rolls to spend looking for a name nobody's wearing before widening
# to the shared common pool. This used to wrap random_creature_name, which
# spends 24 rolls of its OWN inside every call -- so one creature could cost
# 960 minted names, and a species whose pool was already used up paid that
# price in full before admitting it had nothing.
_FRESH_NAME_TRIES = 24


def _reserved_name_keys():
    """Words a creature may not be renamed to: the group and describing words
    commands lean on ('everyone', 'elder', 'she'). Gathered ONCE per tidy --
    reading them per candidate meant a stat() of describing.txt tens of
    thousands of times in a single command."""
    keys = set()
    for words in (_sexw(), _stagew(), _moodw(), _bondw()):
        keys.update(words)
    keys.update(("everyone", "all", "every"))
    return keys


def _tidy_sweep(state):
    """The scratch pad a whole tidy shares: the things that are the same for
    every name we try, worked out once instead of once per candidate.

    `dry` remembers which (species, sex) pools have already come back empty, so
    762 creatures of a species with 32 names don't each rediscover that from
    scratch. `words` remembers whether a candidate collides with a species or
    room-type word -- that answer costs a re-read of park_words/actions.txt,
    which is right for one command and ruinous thirty thousand times inside
    one. `common` holds the shared-pool names still going spare, worked out
    once and drawn from thereafter: "which of these are free?" is the same
    question for every creature in the sweep, and the honest answer to it is
    one pass over the file, not one pass per creature. Held for this sweep
    only, the same bound _load caches the park by."""
    return {
        "rooms": {_name_key(r.get("name"))
                  for r in state.get("rooms", []) if r.get("name")},
        "reserved": _reserved_name_keys(),
        "dry": set(),
        "words": {},
        "common": {},
    }


def _fresh_name_for(state, cat, taken, sweep=None):
    """A name nobody in this park is using, drawn from the creature's OWN
    species pool so a glimmer stays glimmer-ish. Falls back to the shared
    common names; gives up and returns None rather than hand out something
    that would collide all over again.

    `taken` carries every name in use, so the check is a set lookup -- the old
    per-candidate walk of all 2,273 creatures was the same answer at two
    thousand times the price."""
    species = cat.get("species", "cat")
    sex = cat.get("sex", "F")
    if sweep is None:
        sweep = _tidy_sweep(state)
    if (species, sex) in sweep["dry"]:
        return None
    room_keys, reserved = sweep["rooms"], sweep["reserved"]
    words = sweep["words"]

    def unclaimed(name):
        """The cheap half: pure set lookups, safe to run over a whole file."""
        key = _name_key(name)
        return bool(key) and not (key in taken or key in room_keys
                                  or key in reserved)

    def free(name):
        """The whole check. The second half asks whether the word is a species
        or room-type word, and that costs a re-read of park_words/actions.txt
        -- so it's asked about a name we're about to HAND OUT, never about
        every name in the pool. Filtering 63,000 names through this took two
        minutes; through `unclaimed` it's a tenth of a second."""
        if not unclaimed(name):
            return False
        key = _name_key(name)
        ok = words.get(key)
        if ok is None:
            ok = _resolve_species(key) is None and _as_room_type(key) is None
            words[key] = ok
        return ok

    for _ in range(_FRESH_NAME_TRIES):
        candidate = (tff_engine._mint_creature_name(species, sex) or "").strip()
        if candidate and free(candidate):
            return candidate
    # The species' own pool has nothing new left. Widen to the shared common
    # names before giving up -- a real name beats leaving a duplicate standing.
    # The spare ones are gathered once per sweep and drawn from, shuffled so
    # a big list doesn't hand out its names in alphabetical order.
    bag = sweep["common"].get(sex)
    if bag is None:
        pool = (tff_engine.NAMES_COMMON_F if sex == "F"
                else tff_engine.NAMES_COMMON_M)
        bag = [n for n in (pool or ()) if unclaimed(n)]
        random.shuffle(bag)
        sweep["common"][sex] = bag
    while bag:
        # Re-check on the way out: the bag was filled before the names handed
        # out since then were taken.
        name = bag.pop()
        if free(name):
            return name
    sweep["dry"].add((species, sex))
    return None


def give(save_path, item_phrase, creature_phrase, who=""):
    """'give the toy mouse to Bonny' -- hand a dug-up thing to a creature.

    The objects and treasures in the inventory were never spent on anything;
    only raw materials were, on rooms. Every one of them is a thing you'd give
    an animal, so this is what they're for. A gift is permanent, belongs to that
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
        return _say("give_no_such_thing",
                    "You haven't got {thing} to give. You have: {things}.",
                    thing=item_phrase, things=_join_readable(sorted(stock)))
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
                    thing=item_phrase, things=_join_readable(sorted(stock)))
    _save(state)
    left = tff_engine.giftable_items(state).get(key, (0, ""))[0]
    return _say("give_given",
                "You give {name} the {thing}. {desc} It's theirs now.",
                name=cat.get("name", "?"), thing=key,
                desc=(gift.get("description") or "").strip()).strip() + (
        "" if left else _say("give_last_one",
                             " That was your last {thing}.", thing=key))


def _resolve_gift_item(phrase, stock):
    """Find which giftable thing the player means. Exact name, then a phrase
    containing/contained by one name. Several equally good matches ask which."""
    low = (phrase or "").strip().lower()
    for name in stock:
        if name.lower() == low:
            return name
    hits = [n for n in stock if low in n.lower() or n.lower() in low]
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
                "Things you could give someone, or spend on a room slot:") + "\n" + "\n".join(rows)


def tidy_names(save_path):
    """Give everyone their own name back.

    New duplicates can't be made any more, but a park that predates that fix
    can be carrying a lot of them -- one real park had seven Willovers, six
    Clows, and a glimmer actually named after the room it lived in. Renaming
    ~30 creatures by hand is exactly the sort of chore that doesn't get done,
    so the park does it: one of each name is KEPT (the name isn't the
    problem, the sharing is) and everyone else draws a fresh one from their
    own species' pool.
    """
    state = _load(save_path)
    rooms = {_name_key(r.get("name")): r.get("name")
             for r in state.get("rooms", []) if r.get("name")}
    taken = set(taken_names(state))

    groups = {}
    for cat in all_creatures(state):
        groups.setdefault(_name_key(cat.get("name")), []).append(cat)

    renamed = []          # (old, new)
    shared = []           # (name, how_many, how_many_got_a_new_one)
    shadowed = []         # (old, new, room)
    sweep = _tidy_sweep(state)   # worked out once, not once per candidate name
    for key, members in groups.items():
        if not key:
            continue
        clashes_room = key in rooms
        # Sharing a name: keep the first, rename the rest. Wearing a ROOM's
        # name: nobody may keep it, or the ambiguity survives the tidy-up.
        needing = members if clashes_room else members[1:]
        fixed = 0
        for cat in needing:
            old = cat.get("name")
            new = _fresh_name_for(state, cat, taken, sweep)
            if not new:
                continue
            # The old name is NOT released. In the ordinary case it's a shared
            # name and members[0] is still wearing it, so handing it back out
            # would recreate the very duplicate we're here to undo.
            taken.add(_name_key(new))
            rename_creature(state, cat["id"], new)
            renamed.append((old, new))
            fixed += 1
            if clashes_room:
                shadowed.append((old, new, rooms[key]))
        if len(members) > 1 and not clashes_room:
            shared.append((members[0].get("name"), len(members), fixed))

    # A species' name pool runs dry in a big park -- 286 tribbles drink it dry
    # long before everyone has their own. _fresh_name_for gives up rather than
    # hand out a fresh collision, so a group can come back only PARTLY sorted.
    # Report what actually happened: saying "the rest have their own now" over
    # thirty still-identical Wilburs is a lie the player can see through, and
    # it sends them round the same command again and again.
    left = sum(count - 1 - fixed for _n, count, fixed in shared)
    if not renamed:
        if left or shared:
            return _say("tidy_names_exhausted",
                        "I couldn't find spare names for the {n} still sharing "
                        "one — their species has run out. Adding more names to "
                        "their names file would give me something to hand out.",
                        n=left)
        return _say("tidy_names_none",
                    "Everyone already answers to their own name — nothing to "
                    "tidy.")
    _save(state)

    done = [(n, c) for n, c, f in shared if f >= c - 1]
    parts = []
    for name, count in sorted(done, key=lambda x: -x[1])[:_ROLL_CALL_MAX]:
        parts.append(_say("tidy_names_group",
                          "{count} were called {name} — one kept it, the rest "
                          "have their own now.", count=count, name=name))
    extra = len(done) - _ROLL_CALL_MAX
    if extra > 0:
        parts.append(_say("tidy_names_more",
                          "...and {n} more names that were being shared.",
                          n=extra))
    for old, new, room in shadowed[:_ROLL_CALL_MAX]:
        parts.append(_say("tidy_names_shadow",
                          "{old} shared a name with the room {room}, so "
                          "commands couldn't tell them apart — they're {new} "
                          "now.", old=old, new=new, room=room))
    shadow_extra = len(shadowed) - _ROLL_CALL_MAX
    if shadow_extra > 0:
        parts.append(_say("tidy_names_shadow_more",
                          "...and {n} more who were wearing a room's name.",
                          n=shadow_extra))
    if left:
        parts.append(_say("tidy_names_left",
                          "{n} are still sharing a name — their species has "
                          "run out of spare names to give.", n=left))
    head = _say("tidy_names_done" if not left else "tidy_names_done_partial",
                "Tidied {n} {word}. Everyone answers to their own name again."
                if not left else
                "Tidied {n} {word} — as far as their names files reached.",
                n=len(renamed),
                word="name" if len(renamed) == 1 else "names")
    return head + "\n" + "\n".join("  - " + p for p in parts)


def _parse_count_suffix(text):
    """Split a trailing 'by N' / 'to N' off a room phrase: 'indoor 1 by 8' ->
    ('indoor 1', 8, None); 'indoor 1 to 16' -> ('indoor 1', 1, 16). No suffix
    -> (text, 1, None). Only matches a NUMBER after by/to, so it never eats a
    room name."""
    m = re.search(r"\s+by\s+(\d+)\s*$", text, re.I)
    if m:
        return text[:m.start()].strip(), int(m.group(1)), None
    m = re.search(r"\s+to\s+(\d+)\s*$", text, re.I)
    if m:
        return text[:m.start()].strip(), 1, int(m.group(1))
    return text.strip(), 1, None






def _load_paying_words():
    """The words that introduce what you're paying with, longest first.

    Longest first because 'paying with' has to be tried before 'with' would
    match inside it and leave 'paying' stuck on the end of the room name."""
    path = _vocab_paying_path()
    _seed_file(path, _PAYING_TEMPLATE)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        raw = _PAYING_TEMPLATE
    words = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" in line:
            continue
        words.append(line.lower())
    words.sort(key=len, reverse=True)
    return words or ["with"]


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
    parts = ["%s %s" % (counts[n], pluralize(n, counts[n])) for n in order]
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
        consumed = (consume_treasure(state, pick) if section == "treasures"
                    else consume_object(state, pick))
        if consumed is None:
            break
        new_total = expand_room_slots(state, target["id"], 1)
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


def shrink(save_path, room, by=1, to=None):
    """Take spaces back out of a room. 'shrink the fish tank to 100'.

    The counterpart to expand, which for a long time had none: rooms could only
    ever get bigger. That was liveable while size meant nothing but capacity,
    and stopped being liveable once how often a room needs tending started
    depending on how full it is.

    No cost and no refund. Giving space back isn't something to charge for, and
    paying for it would make an expand/shrink loop worth farming.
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
    _save(state)
    if new_count == living and new_count < before:
        return _say("shrink_done_snug",
                    "{room} is down to {count} - just enough for everyone "
                    "living there.", room=target["name"], count=new_count)
    return _say("shrink_done",
                "{room} is down to {count} spaces.",
                room=target["name"], count=new_count)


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
    _m_with = re.search(
        r"^(.*?)\s+(?:%s)\s+(.+)$"
        % "|".join(re.escape(w) for w in _load_paying_words()),
        (room or "").strip(), flags=re.I)
    if pay_with_override is not None:
        pay_with = pay_with_override
    if _m_with:
        room, pay_with = _m_with.group(1).strip(), _m_with.group(2).strip()
        # 'expand Indoor 2 BY 6 with treasure' -- the amount sits between the
        # room and the payment, so it has to be peeled here. The generic
        # trailing-number peel further down never sees it: after the 'with'
        # split the tail is 'by 6', which ends in a digit but leaves 'Indoor 2
        # by' as the room, and that only resolved at all because room matching
        # is forgiving. The amount was then silently dropped and exactly one
        # slot was added, which is how 'by 6 with treasure' bought one slot
        # while 'by 100' in commons bought twenty-four.
        _m_by = re.search(r"^(.*?)\s+(?:by\s+(\d+)|to\s+(\d+))\s*$",
                          room, flags=re.I)
        if _m_by:
            room = _m_by.group(1).strip()
            if _m_by.group(2):
                by = int(_m_by.group(2))
            else:
                to = int(_m_by.group(3))
    # 'expand by 30' / 'expand to 16' -- an amount and no room at all. The
    # count parser only peels a TRAILING 'by N', so with nothing in front of it
    # the whole phrase stayed on as the room name and came back "There's no
    # room called 'by 30'". Read as the amount, and taken to mean the room
    # you're standing in: naming a number but no room is only ambiguous if you
    # are nowhere, and then the ask-which prompt below still catches it.
    # Bare 'expand' deliberately does NOT do this -- it keeps asking which,
    # because no amount and no room is a question, not an instruction.
    _m_only = re.match(r"^(?:by\s+(\d+)|to\s+(\d+))$", (room or "").strip(),
                       flags=re.I)
    if _m_only:
        if _m_only.group(1):
            by = int(_m_only.group(1))
        else:
            to = int(_m_only.group(2))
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
    if to is None and by == 1:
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
    by = max(1, by)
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
        if recipe_shortfall(state, {"_any_common": cost}):
            break
        deduct_recipe(state, {"_any_common": cost})
        new_count = expand_room_slots(state, target["id"])
        added += 1
    if added == 0:
        # Name the other two ways to pay. Someone out of commons but holding a
        # dozen treasures used to be told only to go and dig.
        _t = total_collectible_count(
            (state.get("inventory") or {}).get("treasures") or {})
        _o = total_collectible_count(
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
        # would quietly stop working the day she edited one.
        before = _slots(name)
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
    attention_total = 0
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
                attention_total += 1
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
    expecting = state.get("expecting", [])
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
                remaining=format_age_for_list(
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
    house = sorted(_species_word(s) for s in room_type_compatible_species(tid))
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


def _setting_words():
    return tff_vocab.setting_words(_vocab_dir())


def _setting_label(key):
    """What the park calls a dial back to you.

    Reads settings.txt the same way the typing side does, so renaming a dial in
    that file moves the settings list with it. Printing SETTING_LABELS here was
    the last one-way word file: your word went in, ours came out."""
    return tff_vocab.setting_labels(_vocab_dir()).get(
        key, tff_vocab.SETTING_LABELS.get(key, key))


def _setting_value_words(key, value):
    """A dial's value in words that mean something.

    'lifecycle_pace: 4.0' says nothing about a park. 'how fast life goes: 4x
    slower than the numbers say' does. This is the whole reason the settings
    were unreachable in practice as well as in fact -- you cannot decide to
    change a number you can't read.
    """
    kind = tff_vocab.SETTING_KINDS.get(key, "scale")
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if kind == "onoff":
        return _say("setting_value_on", "on") if v else _say("setting_value_off", "off")
    if kind == "duration":
        return tff_engine.format_duration_human(int(v))
    if kind == "chance":
        pct = v * 100
        return ("%g%%" % round(pct, 2)) if pct < 100 else "%g%%" % pct
    if kind == "count":
        return str(int(v))
    if v == 1:
        return "1x — life runs at the speed the numbers say"
    if v > 1:
        return "%gx — %g times SLOWER than the numbers say" % (v, v)
    return "%gx — %g times faster than the numbers say" % (v, 1 / v)


def _settings_overview(everything=False, save_path=None, who=""):
    """The park's dials, in plain words, with what they're set to.

    Everyday ones only unless asked for all of them: thirty dials read aloud at
    once is the wall of text the roll-call cap exists to prevent, and most of
    them are things nobody touches twice in a park's life.

    'settings all' goes through the same pager every other long list uses --
    'next', 'back a page', 'all' -- because the full list is thirty-three lines
    and only grows. Moss, handed it whole: "We should make them pages, if
    they're gonna be this huge. It's only gonna grow from here." The everyday
    list is short by design and is never paged.
    """
    keys = ([k for k, _kd, _l, _c in tff_vocab.SETTING_SPECS] if everything
            else list(tff_vocab.SETTING_EVERYDAY))
    rows = []
    for key in keys:
        value = tff_engine.SETTINGS.get(key, tff_engine.DEFAULT_SETTINGS.get(key))
        rows.append("  " + _say("settings_row", "- {dial}: {value}.",
                                dial=_setting_label(key),
                                value=_setting_value_words(key, value)))
    # Two KEYS, not one key with two defaults. _say looks the key up in the
    # words file first, so a single key meant the file's one wording won in
    # both cases -- and the full list told you to say 'settings all' to see
    # the rest of what you were already looking at.
    footer = "  " + (
        _say("settings_how_to_change_all",
             "Say 'change <the one you mean>' -- like 'change how fast life "
             "goes' -- and I'll ask what it should be.") if everything else
        _say("settings_how_to_change",
             "Say 'settings all' for the rest, or 'change "
             "<the one you mean>'."))
    if everything and save_path is not None:
        return _paginate(save_path, who,
                         _say("settings_header_all", "The park's settings"),
                         rows, footer=footer)
    lines = [_say("settings_header", "The park's settings:")] + rows + [footer]
    return "\n".join(lines)


def _strip_lead_to(text):
    """Drop a leading 'to' / '=' / ':' joining a dial to its new value.

    Was `.strip(" to=:")`, which strips those CHARACTERS from both ends, not
    the word. So 'off' arrived as 'ff', 'on' as 'n', and -- the part that was
    already breaking before any of this -- 'ten minutes' as 'en minutes' and
    'two days' as 'wo days'. Only digits came through intact, in the one place
    whose own refusal message invites you to type a length of time in words.
    """
    # The word boundary on "to" is load-bearing: without it this strips the
    # "to" off the front of "two days" and reintroduces the bug it replaced.
    out = re.sub(r"^\s*(?:to\b|=|:)\s*", "", text or "", flags=re.I)
    return out.strip()


def _digits_for_words(text):
    """'ten minutes' -> '10 minutes', using the player's own numbers.txt.

    The park has spelled-out numbers in a word file and has had all along; the
    part that reads a length of time simply never consulted them, so a dial
    could only be set in digits. Typing a number as a word is the ordinary way
    to write one, and being made to convert it first is exactly the barrier
    this park is built to not have.
    """
    words = tff_vocab.number_words(_vocab_dir())
    toks = (text or "").replace("-", " ").split()
    out, i = [], 0
    while i < len(toks):
        bare = toks[i].strip(" .,!?").lower()
        hit = words.get(bare)
        if hit is None:
            out.append(toks[i])
            i += 1
            continue
        # 'twenty five' is one number, not two. Only tens-plus-units, which is
        # how English writes them; anything grander can be typed in digits.
        if 20 <= hit <= 90 and hit % 10 == 0 and i + 1 < len(toks):
            nxt = words.get(toks[i + 1].strip(" .,!?").lower())
            if nxt is not None and 1 <= nxt <= 9:
                out.append(str(hit + nxt))
                i += 2
                continue
        out.append(str(hit))
        i += 1
    return " ".join(out)


def _parse_setting_value(key, text):
    """A typed value for a dial -> the number to store, or (None, reason).

    Plain language in every kind: '3 days' for a duration, '5%' or '0.05' for a
    chance, 'twice as slow' meaning 2 for a scale. Refuses rather than guesses,
    because a mistyped dial is silent -- the park just behaves differently and
    nothing says why."""
    kind = tff_vocab.SETTING_KINDS.get(key, "scale")
    raw = (text or "").strip().strip(".!?")
    if not raw:
        return None, _say("settings_need_value", "Tell me what it should be.")
    if kind == "onoff":
        low = raw.lower()
        if low in tff_vocab.OFF_TARGETS:
            return 0, None
        if low == "1" or low in tff_vocab.on_words(_vocab_dir()):
            return 1, None
        return None, _say("settings_bad_onoff", "Say 'on' or 'off'.")
    if kind == "duration":
        # 'off' and 'on', because a dial measured in time is switched off by
        # setting it to 0 -- and knowing that is exactly the kind of arithmetic
        # a person should never have to do to reach a feature. 'on' puts it
        # back to the timing the game ships with rather than remembering a
        # previous one: predictable, and nothing hidden to go stale.
        low = raw.lower()
        if low in tff_vocab.OFF_TARGETS:
            return 0, None
        if low in tff_vocab.on_words(_vocab_dir()):
            return int(tff_engine.DEFAULT_SETTINGS.get(key, 0) or 0), None
        try:
            return int(tff_engine.parse_duration(_digits_for_words(low))), None
        except (ValueError, TypeError):
            return None, _say(
                "settings_bad_duration",
                "Try a length of time, like '3 days' or '20 minutes'.")
    m = re.search(r"-?\d+(?:\.\d+)?", raw)
    if not m:
        return None, _say("settings_bad_number",
                          "Try a number -- like '5%' for a chance, or '2'.")
    n = float(m.group())
    if kind == "chance":
        if "%" in raw or n > 1:
            n = n / 100.0
        if not 0 <= n <= 1:
            return None, _say(
                "settings_bad_chance",
                "A chance goes from 0% to 100% -- try something in between.")
        return n, None
    if kind == "count":
        if n < 0:
            return None, _say("settings_bad_count", "That can't be less than 0.")
        return int(n), None
    if n <= 0:
        return None, _say(
            "settings_bad_scale",
            "That has to be more than 0. Bigger is slower: 2 is twice as slow "
            "as 1, and 0.5 is twice as fast.")
    return n, None


# A species' life stages, in the order a life happens. Editable at last: the
# growth-pace answer is NOT stored -- it multiplies these once when the species
# is made and the word is thrown away -- so without these a species made
# "normal" was stuck normal, and nothing could tell you what it was.
_LIFE_STAGE_KEYS = ("breeding_age_seconds", "elder_age_seconds",
                    "breed_cooldown_seconds", "gestation_seconds",
                    "mother_dependency_seconds")

_LIFE_STAGE_LABELS = {
    "breeding_age_seconds": "grown up at",
    "elder_age_seconds": "an elder at",
    "breed_cooldown_seconds": "rest between litters",
    "gestation_seconds": "expecting for",
    "mother_dependency_seconds": "babies need their mother for",
}


def _life_stage_words(spec):
    """A species' life, in plain time. What "however you set it" should have
    said. Global pace is named too, because it multiplies all of this and is
    the commonest reason a number doesn't match what the park feels like."""
    parts = []
    for key in _LIFE_STAGE_KEYS:
        secs = spec.get(key)
        if secs:
            parts.append("%s %s" % (_LIFE_STAGE_LABELS[key],
                                    tff_engine.format_duration_human(int(secs))))
    if not parts:
        return "not set yet"
    pace = tff_engine.lifecycle_pace()
    tail = ("" if pace == 1 else
            _say("critter_life_pace_note",
                 " (and the park's own pace makes all of it {pace}x "
                 "{direction})", pace=("%g" % (pace if pace > 1 else 1 / pace)),
                 direction="slower" if pace > 1 else "faster"))
    return _join_readable(parts) + tail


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


# ----- catalogs: what KINDS of things exist (reference, not current state) -- #
# The rule of thumb: `look <x>` tells you the state of things NOW; `list <x>`
# is the catalog/reference. So `look meters` is the fill-status readout above,
# and `list meters` (below) is "what meter kinds even exist".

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


# How many entries a catalog lists before it caps and says "…and N more". Keeps
# `list room types` / `list species` / `list meters` bounded when a player (or
# a fumbling fuzz test) has made a great many custom kinds.
_CATALOG_MAX = 25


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
        house = room_type_compatible_species(tid)
        who = (_join_readable([_species_word(s) for s in house]) if house
               else _say("room_types_no_animals", "no animals yet"))
        cost = format_recipe(get_room_recipe(spec), type_spec=spec)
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
        return _expecting_view(state)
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
            return _describe_room(room)         # the '(empty)' + care line is fine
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
            return _describe_room(room)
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
            return f"You don't have any {bare or label} right now."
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
    plan = plan_room_retype(state, target["id"], new_type=tid)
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
    moved = apply_room_retype(state, target["id"], plan)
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
# So from the live play log, 13:09 today, standing in the mouse house she had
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
# it is the most natural phrasing of the very thing Moss was fighting --
# standing in the room she built and telling the game to put them here.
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
            # Moss's park -- for one bug.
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


def _here_place_name(state, who=""):
    """What 'here' NAMES for this player -- a room's name, or the village's or
    den's, or '' when they're out in the park.

    The village and the den are places you can stand in ('go to the village'
    works and says so), but they aren't rows in state['rooms'], so the room
    lookup came back empty for them. The result was a park that agreed you
    were in the village when you asked plainly, and denied it the moment you
    said 'here': a bare 'here' listed the village, while 'look here' and 'pet
    everyone here' both answered "you're out in the park, so 'here' isn't
    anywhere yet." Two different ideas of where you were standing.
    """
    rid = _here_from_state(state, who)
    if not rid:
        return ""
    if rid == "village":
        return _village_name(state)
    if rid == "den":
        return _den_name(state)
    room = find_room(state, rid)
    return room.get("name", "") if room else ""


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


def _lines(parts):
    """Join a multi-line reply, dropping any line the player has silenced.

    Emptying a message in announcements.txt means "don't say this to me",
    and each line of this reply is its own entry -- so dropping the blanks
    is what honours that. Without it, silencing one line would leave a
    hole in the middle of the reply instead of removing it."""
    return "\n".join(p for p in parts if p and p.strip())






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
        raw = path.read_text(encoding="utf-8")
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


def _match_area_making(text):
    """True when someone is trying to create an area as a thing in itself.

    There is nowhere to put one: areas.txt maps rooms to areas, so an area with
    no rooms in it cannot be written down -- an area exists exactly as soon as a
    room is in it. That makes this a phrasing to redirect, not a feature to add,
    and certainly not the 'I don't know the word make' dead end it was.
    """
    low = (text or "").strip().lower().rstrip(".!?")
    _j, _h, _f, makers = _load_area_phrasings()
    for m in makers:
        if low == m or low.startswith(m + " "):
            return True
    return False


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
        raw = _AREAS_TEMPLATE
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
        # the keeper writes in, which is the one thing this function must not do.
        out.append("%s = %s" % (room_name, area))
    text = "\n".join(out).rstrip("\n") + "\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        return False
    return True


def _match_area_phrase(text):
    """Split 'the owl roost is in the aviaries' into ('the owl roost',
    'the aviaries'), or (None, None) when this isn't that kind of line.

    Matches on the joiner word, not on a verb, because the natural forms here
    are sentence-shaped rather than command-shaped. 'put X in Y' is handled
    separately at dispatch -- 'put' already belongs to the move verb, and
    stealing it here would break moving a creature."""
    raw = (text or "").strip()
    low = raw.lower()
    joiners, _here, _f, _m = _load_area_phrasings()
    for j in joiners:
        needle = " %s " % j
        at = low.find(needle)
        if at > 0:
            room_ref = raw[:at].strip()
            area = raw[at + len(needle):].strip()
            if room_ref and area:
                return room_ref, area
    return None, None


def _match_put_room_in_area(save_path, text):
    """The 'put the owl roost in the aviaries' form.

    Kept apart from the joiner forms because 'put' already belongs to the move
    verb, and a bare ' in ' is far too common to treat as an area joiner. So the
    ONLY thing that routes this here is the first argument resolving to a real
    room -- a creature never will, and there is nothing else you could put a
    room inside. Anything that doesn't resolve falls straight through to move,
    unchanged, including its own error messages."""
    raw = (text or "").strip()
    parts = raw.split(None, 1)
    if len(parts) != 2:
        return None, None
    verb, rest = parts[0].lower().strip(".,!?"), parts[1]
    if verb not in _MOVE_VERBS:
        return None, None
    at = rest.lower().find(" in ")
    if at <= 0:
        return None, None
    room_ref, area = rest[:at].strip(), rest[at + 4:].strip()
    if not room_ref or not area:
        return None, None
    # ' to ' is the move syntax; if it's in there, they meant to move something.
    if " to " in rest.lower():
        return None, None
    state = _load(save_path)
    if not isinstance(_resolve_room(state, room_ref), dict):
        return None, None
    return room_ref, area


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


def _species_roll_call(creatures):
    """'2 brownies, 2 dogs' -- who lives somewhere, by kind, not by count.

    Pulled out of _rooms_overview on 2026-08-22 so the areas reply could say
    the same thing. It was inline there, and the areas reply grew its own
    bare-number version instead -- which is how one rule ends up living in two
    places that drift. Moss, on the areas reply: *"you do need to be told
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


def _room_with_count(room):
    """'the bird house — 12 owls, 4 finches', for a room worth naming as a row.

    It used to say '28 creatures'. A bare number tells you a room is worth
    visiting and not what is in it, and this was the ONE place in the game
    that did that -- `rooms` has always named the species. Changed 2026-08-22
    on Moss's correction; see docs/design/areas-and-neighbours.md.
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
    set_auto_breeding(state, on)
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


def _backup_before_reset(save_path):
    """Copy the park aside before a wipe. Returns the copy's filename, or "" if
    there was nothing to copy.

    Best-effort on purpose: a backup that fails must never stop a player doing
    what they asked, so a copy problem costs the copy, not the reset. Stamped
    with the time rather than one fixed name because a second reset would
    otherwise overwrite the first copy -- and the OLDER one is usually the park
    worth having back."""
    src = Path(save_path)
    try:
        if not src.exists():
            return ""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dst = src.with_name("%s.before-reset-%s.bak" % (src.name, stamp))
        shutil.copy2(str(src), str(dst))
        return dst.name
    except OSError:
        return ""


def reset(save_path, confirmed):
    """Wipe the park and start over empty. Requires confirmation, and keeps a
    copy of what it wiped.

    Reset is the one command in the game that playing on can't undo. Everything
    else is additive or reversible, and the whole design promises that nothing
    is lost by not being perfect -- a wipe with no copy breaks that promise in
    the place it would hurt most. It's reachable in a single line ('reset
    confirm'), including by a kin, and on a shared park the creatures it takes
    aren't that kin's own."""
    if not confirmed:
        return _say(
            "reset_confirm",
            "This will WIPE your whole park - every creature, room, and item - "
            "and start over empty. I'll keep a copy of the old park first, so "
            "it isn't gone for good. If you're sure, say: reset confirm.")
    _ensure_content()
    tff_engine.STATE_FILE = Path(save_path)
    kept = _backup_before_reset(save_path)
    save_state(new_state())
    # This one writes past _save, so the cache would still be holding the park
    # we just wiped -- drop it, or the rest of this turn reads a world that no
    # longer exists.
    _LOADED.clear()
    if kept:
        return _say(
            "reset_done_kept",
            "Your park has been reset - it's empty now. The old park is saved "
            "next to it as '{backup}', so nothing is lost. Say "
            "'adopt <species>' to begin again.", backup=kept)
    return _say(
        "reset_done",
        "Your park has been reset - it's empty now. Say 'adopt <species>' "
        "to begin again.")


# ----- the text-adventure front door ------------------------------------ #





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


# ----- "describe a critter": make a new species by answering questions --- #
#
# A tff species file is a strict config -- a dozen fields, ages in raw seconds.
# The human play mode has a wizard for this (SpeciesEditorDialog); the AI side
# never did, so a kin that wanted to invent an owl had to hand-write JSON it
# can't produce. This is that wizard for the text layer: the kin says "let's
# make an owl", the game asks a few plain questions one at a time, and when
# it's done tff_species_author.build_and_write_species lays the species down --
# identical in shape to a human-made one. The half-finished species lives in
# the save between turns (each kin turn is one command() call), so the
# back-and-forth survives across turns exactly like real play.


# Verbs / markers that mark "bring a NEW one into being" (vs care/adopt). 'build'
# is deliberately NOT a lead -- it's the plain build-a-room verb; a room type is
# only INVENTED when a 'new / kind of / type of' marker is present, so
# 'build aquatic' stays plain building while 'build a new room' opens the wizard.
# The words that BEGIN a make live in tff_vocab.CREATION_LEAD_WORDS and are
# seeded into park_words/create.txt as 'word = start' lines (that file already
# holds the NOUN of what you're making, so one file covers the whole idea).
# Everything reads them live through _creation_leads() below.
def _creation_leads():
    """The live set of words that BEGIN making something ('make', 'invent',
    "let's create"), built-ins merged with any 'word = start' lines the player
    added to park_words/create.txt. Read fresh so a hand-edit lands next turn."""
    out = set(tff_vocab.CREATION_LEAD_WORDS)
    for word, tgt in _load_create_words(include_starts=True).items():
        if tgt == "start":
            out.add(word)
    return out - _create_off_words()


def _creation_lead_alt(*extra):
    """The live creation leads as a regex alternation, longest first (so
    "let's make" is peeled before "make"). Used everywhere a lead is stripped
    off the front of a line, so a lead the player added is peeled too -- three
    places used to carry their own hard-coded copy of this list."""
    words = _creation_leads() | set(extra)
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


def _peel_creation_lead(text, *extra):
    """(did a make-word start this line?, what's left after it).

    The separator must be `\\s+|$` and never `\\s*`. 'invent' is a shipped make
    word and 'inventory' is a shipped catalog word, so a stripper that accepts
    ZERO characters as a separator peels 'invent' off the front of 'inventory'
    and leaves 'ory' -- and the game then offers to teach you what an 'ory' is,
    which is the reply a player actually got. Exactly the shape of the
    politeness stripper that quietly ate the end of 'Verity'. An optional
    separator is not a boundary.

    The `startswith` gates that decided "is this a make at all" had the same
    hole, so the check and the strip are one thing now: they can't disagree
    about where the word ends, because there's only one answer.
    """
    low = (text or "").strip().lower()
    m = re.match(r"^\s*(?:please\s+)?(?:" + _creation_lead_alt(*extra)
                 + r")(?:\s+|$)", low)
    if not m:
        return False, low
    return True, low[m.end():]
# The markers now live in park_words/create.txt as 'word = marker' lines,
# seeded from _DEFAULT_KIND_MARKERS. Read through _creation_markers(), padded
# with spaces at match time -- see that function for why the padding is not
# stored in the file.





# Deliberately NOT here: a bare 'back'. It means "undo my last answer" inside
# the make-a-critter walkthrough, and a word that means two things depending on
# invisible state is how you lose work. 'back a page' is unambiguous.
def _paging_intent(text):
    """'next' / 'more' / 'back a page' -> 'next'|'previous'|'all', else None."""
    if not text:
        return None
    key = re.sub(r"\s+", " ", text.strip().lower()).strip(" .,!?")
    key = _strip_lead(key, ("please", "ok", "okay", "and", "then", "yes"))
    return _load_paging_words().get(key.strip())




def _get_page_session(save_path, who=""):
    return get_player_state(save_path, "_pending_page", who)


def _set_page_session(save_path, session, who=""):
    set_player_state(save_path, "_pending_page", session, who)




def _paginate(save_path, who, title, rows, footer=""):
    """Show the first page of `rows` and remember the rest for 'next'.

    Long lists used to end one of two ways, both of which lost you creatures:
    a roll-call capped at 15 with '...and 23 more' (those 23 unreachable
    unless you could invent a filter that isolated them), or -- for the
    village -- no cap at all, dumping 59 lines in one breath. Neither is
    usable in a park that's actually been played for a while.

    `footer` is a block of summary/nudge lines shown ONCE, under the rows on
    the first page (and on a single-page or 'all' view) -- not repeated on every
    page turn, so a screen reader hears it once, not on every 'next'.
    """
    if len(rows) <= _PAGE_SIZE:
        _set_page_session(save_path, None, who)
        if not rows:
            base = "%s: nobody yet." % title
            return base + ("\n\n" + footer if footer else "")
        body = "\n".join(["%s (%d):" % (title, len(rows))] + list(rows))
        return body + ("\n\n" + footer if footer else "")
    session = {"title": title, "rows": list(rows), "page": 0, "footer": footer}
    _set_page_session(save_path, session, who)
    return _render_page(session, 0)


def _advance_page(save_path, session, direction, who=""):
    """Handle 'next' / 'back a page' / 'all' against the stored list."""
    rows = session.get("rows") or []
    if direction == "all":
        _set_page_session(save_path, None, who)
        title = session.get("title") or "The list"
        body = "\n".join(["%s (%d), all of them:" % (title, len(rows))]
                         + list(rows))
        footer = session.get("footer")
        return body + ("\n\n" + footer if footer else "")
    page = int(session.get("page", 0) or 0)
    pages = max(1, (len(rows) + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = page + 1 if direction == "next" else page - 1
    if page >= pages:
        return ("That's the end of the list -- say 'back a page' to go back, "
                "or 'all' to see the whole thing at once.")
    if page < 0:
        return ("You're on the first page already -- say 'next' for more.")
    session["page"] = page
    _set_page_session(save_path, session, who)
    return _render_page(session, page)






def _load_create_words(include_starts=False):
    """Read park_words/create.txt (seed on first access): 'word = animal|room'
    per line. Extends/overrides the built-in creation nouns. Read fresh.
    `include_starts` also returns the 'word = start' lines (the words that BEGIN
    a make) -- kept out of the default result so the noun lookup stays nouns."""
    path = _vocab_create_path()
    _seed_file(path, _CREATE_TEMPLATE)
    out = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return out
    removed = set()
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, tgt = line.split("=", 1)
        word, tgt = word.strip().lower(), tgt.strip().lower()
        if not word:
            continue
        # This file's own header has always said "Turn one off with:
        # design = off". It never worked: 'off' is not one of the targets
        # below, so the line was skipped and the shipped word stayed. A file
        # that documents a feature it does not have is worse than one that
        # says nothing.
        if tgt in tff_vocab.off_words(_vocab_dir()):
            removed.add(word)
            continue
        _ok = (("animal", "room", "start", "marker") if include_starts
               else ("animal", "room"))
        if tgt in _ok:
            out[word] = tgt
    for word in removed:
        out.pop(word, None)
    return out


def _create_off_words():
    """Words a player has turned OFF in create.txt.

    Separate from _load_create_words because removals also have to apply to
    the SHIPPED words, which never appear in that map -- _creation_leads
    starts from tff_vocab.CREATION_LEAD_WORDS and merges the file on top, so
    without this a 'design = off' line could only remove a word the player had
    added themselves, which is not what anyone means by turning one off.
    """
    off = set()
    try:
        raw = _vocab_create_path().read_text(encoding="utf-8")
    except OSError:
        return off
    live = tff_vocab.off_words(_vocab_dir())
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, tgt = (x.strip().lower() for x in line.split("=", 1))
        if word and tgt in live:
            off.add(word)
    return off


def _creation_words():
    words = dict(_DEFAULT_CREATION_WORDS)
    words.update(_load_create_words())
    for word in _create_off_words():
        words.pop(word, None)
    return words


def _creation_markers():
    """The live 'a KIND of thing' markers -- 'new', 'kind of', 'type of' --
    built-ins merged with any 'word = marker' lines in create.txt.

    Returned BARE. Callers pad with a space either side, which is the whole
    boundary rule: ' new ' matches 'a new cat' and cannot match the middle of
    a word. Storing the padding in the file would put the guarantee in
    invisible whitespace a hand-edit would lose.
    """
    out = set(_DEFAULT_KIND_MARKERS)
    for word, tgt in _load_create_words(include_starts=True).items():
        if tgt == "marker":
            out.add(word)
    return out - _create_off_words()


def _creation_intent(text):
    """Return ('animal'|'room', seed_name) when the player is asking to invent a
    new KIND of thing, else None. Needs a creation noun (critter / room / a
    taught word) plus either a make-verb lead or a 'new / kind of' marker -- so
    ordinary play ('care for the creatures', 'build aquatic') never trips it."""
    low = " " + re.sub(r"\s+", " ", text.strip().lower()) + " "
    words = _creation_words()
    target = None
    for noun in sorted(words, key=len, reverse=True):   # 'room type' before 'room'
        if re.search(r"\b" + re.escape(noun) + r"\b", low):
            target = words[noun]
            break
    has_lead = any(low.lstrip().startswith(v) or (" " + v + " ") in low
                   for v in _creation_leads())
    has_kind = any((" %s " % k) in low for k in _creation_markers())
    if not target:
        # 'invent/design an owl' -- a make-verb + a bare noun that isn't one of
        # our creation words still means a new ANIMAL (the historical shorthand).
        if re.match(r"\s*(invent|design)\s+(a|an|the)\s+\w+", low):
            return "animal", _extract_creation_seed(text)
        return None
    if not (has_lead or has_kind):
        return None
    return target, _extract_creation_seed(text)


def _is_bare_make(text):
    """True for 'make' / 'create' / 'make a new one' -- a creation lead with NO
    noun saying WHAT to make. We answer with a guiding question instead of the
    unknown-word dump. Guarded so 'make everyone happy' (lead + real content)
    isn't hijacked -- only fires when nothing but filler follows the lead."""
    # Peel whichever lead was actually used -- built from the live word list, so
    # a lead the player added ('dream up = start') is peeled too.
    found, rest = _peel_creation_lead(text)
    if not found:
        return False
    rest = re.sub(r"\b(?:a|an|the|some|new|another|one|something|me|kind of|"
                  r"type of|sort of)\b", " ", rest)
    return not rest.strip()


def _unknown_creation_noun(text):
    """The thing they asked to make, when it isn't a word the game knows yet.

    `make a pond` used to answer "I don't know the word 'make' yet ... teach
    make = ..." -- which is false twice over. `make` IS known; it's shipped in
    park_words/create.txt and reaches every park through the top-up. The word it
    didn't recognise was 'pond'. So the reply pointed at the wrong word AND
    invited the player to teach the game a word it already had, which would have
    written a pointless line into her own vocabulary file.

    Returns the unknown noun, or None when this isn't that situation: no
    creation lead at all, a bare 'make' (handled by _is_bare_make), or a noun
    the game does know.
    """
    low = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not low:
        return None
    found, rest = _peel_creation_lead(low)
    if not found:
        return None
    if _creation_intent(text) or _is_bare_make(text):
        return None
    rest = re.sub(r"\b(?:a|an|the|some|new|another|one|me|kind of|type of|"
                  r"sort of)\b", " ", rest)
    rest = re.sub(r"\s+", " ", rest).strip(" .,!?")
    if not rest:
        return None
    # Only a NAME-shaped leftover. 'make everyone happy' is a sentence, not a
    # thing to build, and answering it with "add `everyone happy = room` to
    # create.txt" is worse than the bug being fixed. So: at most two words, and
    # none of them a word the game already uses for something else.
    parts = rest.split(" ")
    if len(parts) > 2:
        return None
    # Verbs and everyone-words, NOT species: an earlier version rejected any
    # phrase containing a species name, which threw out 'make a glimmer pool' --
    # naming a new room after the animals who'll live in it is the most natural
    # thing in the world. What marks a sentence is a verb or a collective
    # pronoun ('make everyone happy'), never a creature's name.
    try:
        known = set(tff_vocab.verb_word_map())
        # The describing/collective half of the group vocabulary -- everything
        # _group_vocabulary() knows EXCEPT the species names, which is exactly
        # the distinction that matters here.
        for group in (_sexw(), _stagew(), _moodw(), _bondw()):
            known |= {w for w in group if w}
        known |= {"everyone", "everybody", "all", "every", "each"}
    except Exception:
        known = set()
    if any(p in known for p in parts):
        return None
    return rest


def _bare_make_help():
    return ("Make what — a new animal or a new room? Say 'make a new critter' "
            "to invent an animal, or 'make a new room' to invent a room for "
            "them to live in. I'll ask a few plain questions from there.")


def _extract_creation_seed(text):
    """Pull a bare name out of the trigger ('invent an owl' -> 'owl', 'make a
    glimmer room' -> 'glimmer'). Strips make-leads, articles, kind-markers, and
    every creation noun. Empty when the player only said 'make a new room'."""
    _, low = _peel_creation_lead(text, "build")
    low = re.sub(r"\b(a|an|the|some|new|another|me|kind of|type of|sort of)\b",
                 " ", low)
    for noun in _creation_words():
        low = re.sub(r"\b" + re.escape(noun) + r"\b", " ", low)
    name = " ".join(low.split()).strip(" .,!?")
    return name if 0 < len(name) <= 30 else ""


def _extract_seed_name(text):
    """Pull a name out of the trigger line if the player named the animal up
    front ('invent an owl' -> 'owl'). Empty when they only said 'make a new
    species' -- then we just ask. Guards against obvious non-names."""
    _, low = _peel_creation_lead(text)
    low = re.sub(r"\b(a|an|the|some|new|another|kind of|type of)\b", " ", low)
    for noun in ("critters", "creatures", "species", "animals",
                 "critter", "creature", "animal"):
        low = low.replace(noun, " ")
    name = " ".join(low.split()).strip(" .,!?")
    return name if 0 < len(name) <= 30 else ""


# The questions, in order. Each is (field_key, announcement_key). The prompt
# TEXT lives in the announcements store (tff_announcements DEFAULT_ANNOUNCEMENTS,
# overridable in announcements.txt) so a player can reword every question in
# plain text -- same as any other line the game speaks. `_ask_prompt` fetches
# the current wording; field_key is what the answer maps to internally.
# Anything you can change about a critter, the walkthrough must ASK about --
# otherwise a text-only player (or a kin, which has no other way in at all) is
# handed a critter with a dozen settings it was never told exist. It asked 12
# of the 24; the other 12 could only be reached afterwards by someone who
# already knew to go looking, which is nobody.
#
# Straight through, every one, rather than a short path with an optional
# "finer details" half. That was the first shape proposed and Moss rejected
# it for the reason that matters here: a kin hearing "that's everything I need"
# takes it literally and stops, and its critters keep the defaults forever.
# `skip` and 'you pick' work on every step, so a person can still move fast --
# the difference is that nothing ever implies there is nothing more to say.
#
# Grouped one idea at a time. Reordering is SAFE: `_heal_species_step` re-points
# an in-flight session by question NAME, not by its number.
_SPECIES_QUESTIONS = [
    # --- who they are ---
    ("name", "make_species_ask_name"),
    ("about", "make_species_ask_about"),
    ("colors", "make_species_ask_colors"),
    ("description", "make_species_ask_description"),
    ("names", "make_species_ask_names"),
    ("name_style", "make_species_ask_name_style"),
    ("sex_words", "make_species_ask_sex_words"),
    # --- where they live, and what they need ---
    ("room_type", "make_species_ask_room"),
    ("care_action", "make_species_ask_care"),
    ("needs", "make_species_ask_needs"),
    ("meter_draw", "make_species_ask_meter_draw"),
    # --- growing up ---
    ("growth_pace", "make_species_ask_growth"),
    ("breeding_age", "make_species_ask_breeding_age"),
    ("elder_age", "make_species_ask_elder_age"),
    ("mother_dependency", "make_species_ask_mother_dependency"),
    # --- babies ---
    ("litter", "make_species_ask_litter"),
    ("babies_word", "make_species_ask_babies_word"),
    ("gestation", "make_species_ask_gestation"),
    ("breed_cooldown", "make_species_ask_breed_cooldown"),
    ("twins", "make_species_ask_twins"),
    ("affection_bonus", "make_species_ask_affection_bonus"),
    ("condition_bonus", "make_species_ask_condition_bonus"),
    # --- themselves ---
    ("reactions", "make_species_ask_reactions"),
    ("disabilities", "make_species_ask_disabilities"),
    ("disability_chance", "make_species_ask_disability_chance"),
]

# The twelve questions added on 2026-08-09, and the edit-field each one fills.
# They deliberately reuse `_edit_values_for` -- the parser the `edit <critter>
# <thing>` flow already uses -- rather than growing a second copy that reads
# the same answers slightly differently. Making a critter and changing one
# afterwards now understand the same words, which is the convergence this
# project keeps asking for, and it means these arrived already tested.
_SPECIES_FINE_DETAIL_FIELDS = {
    "name_style": "name_generation",
    "sex_words": "sex_words",
    "needs": "needs",
    "meter_draw": "meter_draw",
    "breeding_age": "breeding_age_seconds",
    "elder_age": "elder_age_seconds",
    "mother_dependency": "mother_dependency_seconds",
    "gestation": "gestation_seconds",
    "breed_cooldown": "breed_cooldown_seconds",
    "twins": "twin_chance",
    "affection_bonus": "affection_litter_bonus",
    "condition_bonus": "condition_litter_bonus",
    "disability_chance": "disability_chance",
}

def _species_step_field(session):
    """Which question the walkthrough is on, as its field key -- so the
    breakout check knows whether a bare verb is an answer here."""
    try:
        return _SPECIES_QUESTIONS[int((session or {}).get("step", 0))][0]
    except Exception:
        return None


# When the player lists disabilities but never says how often, the list would
# sit dead: disability_chance defaults to 0.0 and nothing ever rolls it. Pick a
# gentle default so what they wrote actually shows up, and SAY so afterwards.
_DEFAULT_DISABILITY_CHANCE = 0.08

# Question key -> the answer key(s) it fills, so 'back' can clear the right one.
_SPECIES_ANSWER_KEYS = {
    "name": "name", "about": "description", "about": "description",
    "colors": "colors", "description": "descriptions",
    "room_type": "room_type", "care_action": "care_action_label",
    "growth_pace": "growth_pace", "names": "names_female",
    "litter": "min_babies", "babies_word": "litter_label",
    "reactions": "pet_responses", "disabilities": "disabilities",
    # The twelve added later. `sex_words` fills two keys; naming the female one
    # is enough for 'back' to see that the question was answered.
    "name_style": "name_generation", "sex_words": "sex_label_female",
    "needs": "needs",
    "meter_draw": "meter_draw", "breeding_age": "breeding_age_seconds",
    "elder_age": "elder_age_seconds",
    "mother_dependency": "mother_dependency_seconds",
    "gestation": "gestation_seconds", "breed_cooldown": "breed_cooldown_seconds",
    "twins": "twin_chance", "affection_bonus": "affection_litter_bonus",
    "condition_bonus": "condition_litter_bonus",
    "disability_chance": "disability_chance",
}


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
    where = spec.get("compatible_room_types") or []
    lines = ["%s%s" % (name[:1].upper(), name[1:]), "", blurb]
    if where:
        lines.append("")
        lines.append(_say("species_lives_in", "They live in: {places}.",
                          places=_join_readable(sorted(where))))
    lines.append("Say 'adopt %s' to welcome a pair, or 'edit %s' to change "
                 "how they're written." % (name, name))
    return "\n".join(lines)


def _room_type_menu():
    """Friendly list of the habitats that actually exist right now."""
    try:
        names = sorted((rt.get("name") or sid).lower()
                       for sid, rt in ROOM_TYPES.items())
    except Exception:
        names = []
    if not names:
        return "nowhere yet -- make a room type first"
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def _species_answers_so_far(answers):
    """Plain-words recap of what the walkthrough has captured. Without this
    there was no way to SEE a wrong answer -- you found out when the critter
    came out wrong."""
    if not answers:
        return _say("blurb_nothing_yet",
                    "Nothing yet -- we're just getting started.")
    show = [
        ("name", "Called"), ("description", "What they are"),
        ("colors", "Colours"),
        ("descriptions", "They're like"), ("room_type", "They live in"),
        ("care_action_label", "You"), ("growth_pace", "They grow"),
        ("names_female", "Girl names"), ("names_male", "Boy names"),
        ("litter_label", "Babies come in a"), ("pet_responses", "Reactions"),
        ("disabilities", "Some are born with"),
        # The later twelve, so the recap shows everything the walkthrough asked
        # rather than only the half it used to. A recap that quietly omits a
        # field is how a wrong answer survives to the finished critter.
        ("name_generation", "Names are"), ("sex_label_female", "Females are"),
        ("sex_label_male", "Males are"), ("meter_draw", "Care they use"),
        ("breeding_age_seconds", "Grown up at"),
        ("elder_age_seconds", "An elder at"),
        ("mother_dependency_seconds", "Babies stay with mum for"),
        ("gestation_seconds", "Expecting for"),
        ("breed_cooldown_seconds", "Rest between litters"),
        ("twin_chance", "Chance of twins"),
        ("affection_litter_bonus", "Extra babies from love"),
        ("condition_litter_bonus", "Extra babies from good care"),
        ("disability_chance", "How often that happens"),
    ]
    lines = []
    for key, label in show:
        v = answers.get(key)
        if not v:
            continue
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        v = str(v)
        if len(v) > 90:
            v = v[:90] + "..."
        lines.append(f"  {label}: {v}")
    if not lines:
        return _say("blurb_nothing_yet",
                    "Nothing yet -- we're just getting started.")
    return _say("walkthrough_recap",
                "Here's what we have so far:\n{answers}\n(Say 'back' to redo "
                "the last one, or 'cancel' to drop it.)",
                answers="\n".join(lines))


def _split_gendered_names(answer):
    """('Luna, Athena ... for girls; Barnaby ... for boys') -> (female, male).

    Returns None when the answer isn't split by gender, so the caller keeps
    the ordinary shared-pool behaviour. Handles the phrasings people (and kin)
    actually use: 'for girls'/'for females'/'girls:' on either side.
    """
    if not answer:
        return None
    # Word boundaries are load-bearing: 'females' CONTAINS 'males', and 'she'
    # contains 'he'. Without \b every half matches both genders, nothing can
    # be tagged, and the split silently gives up.
    fem = r"\b(?:girls?|females?|hens?|does|she|her)\b"
    male = r"\b(?:boys?|males?|cocks?|bucks?|he|him)\b"
    # Split into two halves on ';' or ' and ' or a newline, then work out
    # which half is which by the gender word it carries.
    parts = [p for p in re.split(r"[;\n]|(?<=[a-z])\s+and\s+(?=[A-Z])", answer)
             if p and p.strip()]
    if len(parts) != 2:
        return None
    tagged = {}
    for part in parts:
        low = part.lower()
        is_f = re.search(fem, low) is not None
        is_m = re.search(male, low) is not None
        if is_f and not is_m:
            tagged["f"] = part
        elif is_m and not is_f:
            tagged["m"] = part
    if "f" not in tagged or "m" not in tagged:
        return None

    def _names(chunk):
        # Drop the trailing/leading gender clause, then split on commas.
        chunk = re.sub(r"\b(?:for|are|:)\s*" + fem + r"\b.*$", "", chunk,
                       flags=re.I)
        chunk = re.sub(r"\b(?:for|are|:)\s*" + male + r"\b.*$", "", chunk,
                       flags=re.I)
        chunk = re.sub(r"^\s*" + fem + r"\s*[:,-]\s*", "", chunk, flags=re.I)
        chunk = re.sub(r"^\s*" + male + r"\s*[:,-]\s*", "", chunk, flags=re.I)
        out = []
        for n in re.split(r"[,\n/]| and ", chunk):
            n = n.strip(" .,!?;:")
            if n and not re.fullmatch(fem + r"|" + male, n, flags=re.I):
                out.append(n)
        return out

    f, m = _names(tagged["f"]), _names(tagged["m"])
    if not f or not m:
        return None
    return f, m
_SPECIES_QUESTION_BY_KEY = {key: ann for key, ann in _SPECIES_QUESTIONS}


def _ask_prompt(ann_key):
    """The current wording for a walkthrough question, from the announcements
    store (so it's player-editable in announcements.txt). Falls back to the
    shipped default if the line was blanked out, so a prompt is never empty."""
    return format_announcement(ann_key) or DEFAULT_ANNOUNCEMENTS.get(ann_key, "")


def _get_species_session(save_path, who=""):
    return get_player_state(save_path, "_pending_species", who)


def _set_species_session(save_path, session, who=""):
    set_player_state(save_path, "_pending_species", session, who)


def _is_skip(answer):
    return answer.strip().lower().strip(" .,!?") in _session_words('skip')


def _unquote(answer):
    """Take the quote marks off a walkthrough answer someone put in quotes.

    Tamsin, helping Larch name a room: `> make a new room called "roost"`. It
    worked -- and the room was called '"roost"', quote marks and all, in every
    line the park would ever print about it. Quoting the thing you're naming
    is what a person does when they're being careful to mark where the name
    starts and stops; taking them at their word here means keeping punctuation
    nobody wanted.

    Only a MATCHED pair around the whole answer, so an apostrophe inside a
    name ("Larch's roost") is left alone."""
    a = (answer or "").strip()
    for q in ('"', "'", "“”", "‘’"):
        lo, hi = (q, q) if len(q) == 1 else (q[0], q[1])
        if len(a) >= 2 and a[0] == lo and a[-1] == hi:
            return a[1:-1].strip()
    return a


def _parse_litter(answer):
    """A number ('3'), a range ('1 to 4', '1-4'), or nothing. Returns
    (min_babies, max_babies) or None if unreadable."""
    nums = [int(n) for n in re.findall(r"\d+", answer)]
    if not nums:
        return None
    if len(nums) == 1:
        return max(1, nums[0]), max(1, nums[0])
    lo, hi = max(1, min(nums)), max(1, max(nums))
    return lo, hi


def _start_species_session(save_path, trigger_text="", seed=None, who=""):
    """Begin the walkthrough. If the trigger already named the animal ('invent
    an owl'), record it and jump straight to the colours question. `seed` may be
    passed directly (the caller already parsed the name off the trigger, knowing
    the full creation-noun vocabulary); otherwise it's extracted from the text."""
    if seed is None:
        seed = _extract_seed_name(trigger_text)
    if seed:
        sid = _species_author_id(seed)
        if sid and sid in SPECIES_DATA:
            return (f"There's already a {seed} in the game. Pick a different "
                    "name -- what should this new animal be called?")
        session = {"answers": {"name": seed, "name_plural": ""}, "step": 1}
        _set_species_session(save_path, session, who)
        plural = seed + "s"
        colors_q = _ask_prompt(_SPECIES_QUESTION_BY_KEY["colors"])
        return (f"A {seed}! Making a new kind of animal. "
                f"{colors_q.replace('they come', plural + ' come')}")
    _set_species_session(save_path, {"answers": {}, "step": 0,
                                 "keys": [k for k, _ in _SPECIES_QUESTIONS]}, who)
    return _ask_prompt(_SPECIES_QUESTIONS[0][1])


def _species_author_id(name):
    from tff_species_author import slugify_species_id
    return slugify_species_id(name)


# ----- "edit a critter": change something about an animal you already made --- #
#
# The counterpart to make-a-critter, for CHANGING one. Started by 'edit
# <critter>' and held on the save as _pending_edit {sid, field}. First you pick
# WHAT to change (a friendly menu), then give the new value; it goes through
# tff_species_author.update_species -- the SAME one writer the maker uses -- so
# an edited critter stays byte-identical in shape to a made one. Browser-style:
# stays open so you can change several things, until you say 'done'.
# The words for WHICH part you're editing -- both what you may type and what
# the game calls it back to you -- come from park_words/critter_fields.txt (and
# room_fields.txt). Read fresh each turn so a hand-edit lands next turn, exactly
# like every other word file. These used to be two hand-kept lists, 56 typed
# phrases in tff_species_author and 18 printed labels here, which had to agree
# with each other by luck.
def _critter_field_words():
    return tff_vocab.field_words(_vocab_dir(), "critter")


def _room_field_words():
    return tff_vocab.field_words(_vocab_dir(), "room")


def _edit_field_labels():
    """[(printed label, field key)] -- the menu of things you can change."""
    _, labels = _critter_field_words()
    return [(lbl, key) for key, lbl in labels.items()]


def _room_edit_field_labels():
    _, labels = _room_field_words()
    return [(lbl, key) for key, lbl in labels.items()]


def _pluralize_word(word):
    try:
        return tff_engine.pluralize(word, 2)
    except Exception:
        return word + "s"


def _session_key(who):
    """Whose session this is. Every half-finished interaction is keyed per
    player (MUD rule: the mode lives on the connection, not on the world).
    Blank/solo callers share the "" slot, which is exactly the old behaviour."""
    return (who or "").strip().lower()


def get_player_state(save_path, field, who=""):
    """Read THIS player's half-finished interaction stored under `field`.

    Every one of these -- the editor, both authoring walkthroughs, the
    did-you-mean retry -- used to be a single value on the SAVE, so on a
    shared park whoever spoke next answered whatever question was open. A
    kin's cron `> care for everyone` could answer "what should the name be?",
    and another player's unrelated "yes" could confirm someone else's
    did-you-mean and teach the game a wrong word permanently.

    Old saves hold a bare value from before this was per-player; it's handed
    to whoever asks next rather than stranded."""
    try:
        pending = _load(save_path).get(field)
    except Exception:
        return None
    if not pending:
        return None
    if isinstance(pending, dict) and "_by_player" in pending:
        return (pending.get("_by_player") or {}).get(_session_key(who))
    return pending


# The pending states that mean "the game asked this player something and is
# waiting for the answer". `_pending_page` is deliberately NOT one of them: it
# is a bookmark saying which page of a long list you last read, not a question.
# Counting it would make every paged `look` look like an open form, and the
# thing this exists to inform -- a kin's per-turn move ceiling -- would stop
# applying to anyone who had ever read a second page.
_QUESTION_FIELDS = ("_pending_species", "_pending_room", "_pending_edit",
                    "_pending_room_offer", "_pending_learn")


def awaiting_answer(save_path, who=""):
    """Is the game holding an open question for this player?

    A kin part-way through the twelve-question make-a-creature walkthrough is
    not wandering around the park -- it is filling in a form the game asked it
    to fill in. The harness that limits how many moves a kin may take per turn
    had no way to tell those apart, so a species could never be finished in one
    turn: the allowance ran out halfway, every time, and the half-made animal
    was lost when the kin was prompted back in and started over.

    Per-player, so one player's open question never makes another player's turn
    look like an answer. Best-effort: an unreadable save answers False, because
    the cost of guessing wrong here is a kin that never stops, and the cost of
    guessing wrong the other way is only the ceiling it already had."""
    try:
        return any(get_player_state(save_path, f, who=who)
                   for f in _QUESTION_FIELDS)
    except Exception:
        return False


def set_player_state(save_path, field, value, who=""):
    """Open/close THIS player's interaction under `field`, leaving everyone
    else's untouched."""
    state = _load(save_path)
    pending = state.get(field)
    if not (isinstance(pending, dict) and "_by_player" in pending):
        by = {}
        if pending:
            by[""] = pending          # migrate a pre-per-player value
        pending = {"_by_player": by}
    by = pending.setdefault("_by_player", {})
    key = _session_key(who)
    if value:
        by[key] = value
    else:
        by.pop(key, None)
    if by:
        state[field] = pending
    else:
        state.pop(field, None)
    _save_later(state)


def _get_edit_session(save_path, who=""):
    return get_player_state(save_path, "_pending_edit", who)


def _set_edit_session(save_path, session, who=""):
    set_player_state(save_path, "_pending_edit", session, who)


def _edit_field_key(phrase):
    """Map a friendly phrase ('colours', 'their colour', 'babies word') to a
    field key, or None. Words come from park_words/critter_fields.txt."""
    typed, labels = _critter_field_words()
    raw = (phrase or "").strip().lower().strip(" .,!?")
    # Whatever the menu prints must be typeable verbatim -- match the display
    # labels first, before any lead-word stripping mangles them. Exact only:
    # see the note in tff_vocab.resolve_field.
    hit = tff_vocab.resolve_field(raw, typed, labels, exact_only=True)
    if hit:
        return hit
    p = _strip_lead(raw,
                    ("their", "the", "a", "an", "its", "her", "his", "our")).strip()
    return tff_vocab.resolve_field(p, typed, labels)


def _resolve_species_in_phrase(text):
    """Find the species named at the START of `text`; return (sid, remainder)."""
    words = (text or "").split()
    for i in range(len(words), 0, -1):
        sid = _resolve_species(" ".join(words[:i]))
        if sid:
            return sid, " ".join(words[i:]).strip()
    return None, (text or "").strip()


def _edit_field_current(sid, field_key):
    """A short 'right now: ...' string for the field being changed."""
    data = SPECIES_DATA.get(sid, {})
    spec = data.get("spec", {})
    if field_key == "colors":
        return ", ".join(data.get("colors") or []) or "not set yet"
    if field_key == "descriptions":
        return (data.get("descriptions") or ["not set yet"])[0]
    if field_key == "names":
        return ", ".join((data.get("name_pool_f") or [])[:6]) or "not set yet"
    if field_key == "pet_responses":
        return (data.get("pet_responses") or ["not set yet"])[0]
    if field_key == "babies_word":
        return spec.get("litter_label", "litter")
    if field_key == "care_action_label":
        return spec.get("care_action_label", "Pet")
    if field_key == "growth_pace":
        # Was literally "however you set it", which answers nothing. The pace
        # word is not stored -- it multiplies the stages once and is discarded
        # -- so the honest answer is the stages themselves.
        return _life_stage_words(spec)
    if field_key in _LIFE_STAGE_KEYS:
        secs = spec.get(field_key)
        return (tff_engine.format_duration_human(int(secs)) if secs
                else "not set yet")
    if field_key == "name_generation":
        return "whole names" if spec.get("name_generation") == "pool" else "blended names"
    if field_key == "litter_size":
        return f"{spec.get('min_babies', 1)} to {spec.get('max_babies', 1)}"
    if field_key == "affection_litter_bonus":
        n = spec.get("affection_litter_bonus", 0)
        return f"+{n} bigger heaps the more they're loved (0 = off)"
    if field_key == "condition_litter_bonus":
        n = spec.get("condition_litter_bonus", 0)
        return f"+{n} bigger heaps in a well-kept home (0 = off)"
    if field_key == "compatible_room_types":
        rooms = spec.get("compatible_room_types") or []
        names = [tff_engine.ROOM_TYPES.get(r, {}).get("name", r) for r in rooms]
        return ", ".join(names) or "nowhere yet"
    if field_key == "meter_draw":
        raw = spec.get("meter_draw", 1.0)
        if isinstance(raw, dict):                 # hand-written, one per meter
            return ", ".join("%s %g" % (k, v) for k, v in sorted(raw.items()))
        try:
            n = float(raw)
        except (TypeError, ValueError):
            n = 1.0
        if n == 1:
            return "an ordinary appetite (1)"
        return ("%g -- %s than usual" % (n, "hungrier" if n > 1 else "easier"))
    if field_key == "twin_chance":
        return f"{int(round(spec.get('twin_chance', 0.0) * 100))}% chance of twins"
    if field_key == "disability_chance":
        return f"{int(round(spec.get('disability_chance', 0.0) * 100))}%"
    if field_key == "disabilities":
        n = len(data.get("disabilities") or [])
        return f"{n} written" if n else "none written yet"
    if field_key == "sex_words":
        return (f"{spec.get('sex_label_female', 'female')} / "
                f"{spec.get('sex_label_male', 'male')}")
    if field_key == "name":
        return spec.get("name", sid)
    return "not set yet"


def _edit_menu(sid):
    opts = ", ".join(lbl for lbl, _ in _edit_field_labels())
    return _say("edit_menu", "Editing {critter}. What would you like to change? "
                "You can change their: {options}. Say one -- like 'colours' -- "
                "or 'done' when you're finished.",
                critter=_species_word_plural(sid), options=opts)


def _edit_ask_value(sid, field_key):
    label = _critter_field_words()[1].get(field_key, field_key)
    return _say("edit_ask", "Okay -- {critter}'s {thing}. What should it be now? "
                "(right now: {current})", critter=_species_word(sid), thing=label,
                current=_edit_field_current(sid, field_key))


def _room_list_of(save_path):
    """The player's actual rooms, for a message that has to tell them apart
    from room TYPES."""
    try:
        rooms = [r.get("name", "?") for r in _load(save_path).get("rooms", [])]
    except Exception:
        rooms = []
    return ", ".join(rooms) if rooms else "none yet"


def _start_edit_session(save_path, rest, who=""):
    text = (rest or "").strip()
    if not text:
        return _say("edit_which", "What shall we change -- a critter or a room? "
                    "Say it like 'edit chinchilla' or 'edit the grain bin'.")
    low = text.lower()
    # A park dial, if the phrase names one. Tried first because the names are
    # distinctive sentences ('how fast life goes'), so it cannot shadow a
    # critter or a room -- and returns None when it isn't one, falling straight
    # through to everything below.
    _dial = _begin_setting_edit(save_path, text, who)
    if _dial is not None:
        return _dial
    # Explicit kind wins, so 'edit room X' / 'edit critter X' never has to guess.
    if low.startswith("room "):
        return _begin_room_edit(save_path, text[5:].strip(), who)
    if low.startswith(("critter ", "animal ", "creature ")):
        return _begin_critter_edit(save_path, text.split(None, 1)[1], who)
    # A ROOM YOU OWN is not the same thing as the room TYPE it was built from.
    # `edit Indoor 1` used to resolve straight to the indoor TYPE and announce
    # "Editing the Indoor room" -- wording that reads like the room you just
    # named. A player renaming their room that way writes the room's name into
    # the template, and every room built from it afterwards comes out
    # "Indoor 1 1", "Indoor 1 2". That is exactly how this park's indoor type
    # ended up called "Indoor 1". So: if the phrase names a real room, say so,
    # and offer both roads instead of picking one silently.
    state_for_rooms = _load(save_path)
    room_hit = _resolve_room(state_for_rooms, text)
    if room_hit is not None:
        return _say(
            "edit_room_or_type",
            "'{token}' is your room. Renaming just that one: 'rename {token} "
            "to <new name>' -- or 'remember {token} as <name>' for a name only "
            "you use. If you meant the {kind} room TYPE (the template -- it "
            "changes every {kind} room you build from now on), say 'edit type "
            "{kind}'.",
            token=room_hit["name"],
            kind=tff_engine.ROOM_TYPES.get(
                room_hit.get("type", ""), {}).get(
                    "name", room_hit.get("type", "room")))
    if low.startswith("type "):
        return _begin_room_edit(save_path, text[5:].strip(), who)
    sid, _sr = _resolve_species_in_phrase(text)
    rid, _rr = _resolve_room_type_in_phrase(text)
    if sid and rid:
        # The same name is BOTH a critter and a room -- ask, exactly like bare
        # 'make' asks "a critter or a room?". No guessing.
        _set_edit_session(save_path, {"disambig": text, "sid": sid, "rid": rid}, who)
        return _say("edit_which_kind", "Did you mean the {name} room, or the "
                    "{name} critter? Just say 'room' or 'critter'.", name=text)
    if sid:
        return _begin_critter_edit(save_path, text, who)
    if rid:
        # `edit aquatic` -- a bare TYPE name -- is the documented way to edit a
        # template, and stays. But a room INSTANCE is named after its type plus
        # a number ("Indoor 1"), so that phrase reads as "edit my room" and used
        # to fall through to the template the moment no room by that name
        # existed (say, because it had been renamed). That is how this park's
        # indoor type ended up called "Indoor 1": a room's name written into the
        # thing every future room is built from.
        #
        # The tell is the leftover: nothing after the type name (edit aquatic),
        # or a field name (edit aquatic name), means the template was meant. Any
        # OTHER leftover -- a number, a word -- means they were naming a room.
        leftover = (_rr or "").strip()
        if leftover and _edit_room_field_key(leftover) is None:
            kind = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
            return _say(
                "edit_type_confirm",
                "There's no room called '{token}' in your park. There IS a "
                "{kind} room TYPE -- the template every {kind} room is built "
                "from, so changing it affects every one you build from now on. "
                "If that's what you meant, say 'edit type {kind}'. Your rooms "
                "right now: {rooms}.",
                token=text, kind=kind, rooms=_room_list_of(save_path))
        return _begin_room_edit(save_path, text, who)
    # 'turn ambient off' -- the switch named, with the direction on the END.
    # `turn` belongs to the settings verb, so the whole tail arrived here as
    # one token, 'ambient off', and matched nothing: no critter, no room, no
    # dial by that name. The play log has this refusal five separate times over
    # four days, each followed by giving up and typing 'mute ambient'.
    _swap = _onoff_target(text)
    if _swap:
        return mute(save_path, _swap[0], who, quiet=_swap[1])
    return _say("edit_no_target", "I couldn't find a critter, a room or a "
                                  "park setting called '{token}'. Your "
                                  "critters: {crit}. Your rooms: {rooms}. "
                                  "Say 'settings' to hear the park's dials.",
                token=text, crit=_loaded_species_list(), rooms=_loaded_room_list())


def _edit_values_for(field_key, value):
    """Turn a field + a plain answer into the values dict update_species wants.
    Returns (values, None) or (None, hint) when the answer can't be read."""
    v = (value or "").strip()
    if field_key == "description":
        # The species-level write-up. Prose, taken verbatim -- the only edit
        # field that is one piece of writing rather than a pool to split.
        if not v:
            return None, _say(
                "edit_hint_description",
                "Tell me what they are, in as many words as you like -- the "
                "shape of them, how they move.")
        return {"description": v}, None
    if field_key == "needs":
        # What this species needs looking after, beyond petting. One per line:
        #     grooming, brush, 12 hours
        #     sitting, practise, never
        # Shared with the make-a-critter walkthrough on purpose, so making one
        # and changing one afterwards understand the same words.
        # "nothing" is a real answer here and the one most people will give.
        # The words come from park_words/answers.txt like every other yes/no
        # in the game -- a hard-coded triple here was caught by
        # vocab_surfacing_smoke, correctly: these are words a player types.
        try:
            import tff_vocab
            _no = tff_vocab.answer_words(tff_engine.TEXT_DIR / "park_words")["no"]
        except Exception:                       # pragma: no cover
            import tff_vocab
            _no = set(tff_vocab.DENY_WORDS)
        if not v or v.strip().lower().strip(" .,!?") in _no or _is_skip(v):
            return {"needs": []}, None
        needs, bad = tff_engine.parse_needs_answer(v)
        if bad is not None:
            return None, _say(
                "edit_hint_needs",
                "I couldn't read \"{line}\". Each one is three things, comma "
                "separated -- what it is, what you call doing it, and how long "
                "until it empties. Like 'grooming, brush, 12 hours' -- or "
                "'sitting, practise, never' for something you teach them.",
                line=bad)
        return {"needs": needs}, None
    if field_key == "colors":
        return {"colors": v}, None
    if field_key == "descriptions":
        return {"descriptions": v}, None
    if field_key == "names":
        return {"names": v}, None
    if field_key == "pet_responses":
        return {"pet_responses": v}, None
    if field_key == "care_action_label":
        word = v.split()[0].strip(" .,!?") if v.split() else ""
        if not word:
            return None, _say("edit_hint_care_word", "Try a word like 'feed', 'pet', or 'greet'.")
        return {"care_action_label": word.capitalize()}, None
    if field_key == "babies_word":
        parts = [p.strip() for p in re.split(r"[,/]| or ", v) if p.strip()]
        parts = [_strip_lead(p.lower(), ("a", "an", "the")).strip() for p in parts]
        if not parts:
            return None, _say("edit_hint_litter_word", "Try a word like 'litter', 'clutch', or 'brood'.")
        sing = parts[0]
        plur = parts[1] if len(parts) > 1 else _pluralize_word(sing)
        return {"litter_label": sing, "litter_label_plural": plur}, None
    if field_key in _LIFE_STAGE_KEYS:
        try:
            return {field_key: int(tff_engine.parse_duration(v))}, None
        except (ValueError, TypeError):
            return None, _say(
                "critter_bad_duration",
                "Try a length of time, like '2 hours' or '3 days'.")
    if field_key == "growth_pace":
        low = v.lower()
        pace = ("fast" if any(w in low for w in ("fast", "quick", "speedy", "rapid"))
                else "slow" if "slow" in low
                else "normal" if any(w in low for w in ("normal", "medium", "average", "middl"))
                else None)
        if pace is None:
            return None, _say("edit_hint_pace", "Say 'fast', 'normal', or 'slow'.")
        return {"growth_pace": pace}, None
    if field_key == "name_generation":
        low = v.lower()
        if any(w in low for w in ("whole", "real", "pool", "gave", "kept", "keep", "plain")):
            return {"name_generation": "pool"}, None
        if any(w in low for w in ("blend", "mash", "mix", "made", "make up", "made-up", "markov", "new", "random")):
            return {"name_generation": "markov"}, None
        return None, _say("edit_hint_name_style", "Say 'whole names' or 'blended names'.")
    if field_key == "litter_size":
        got = _parse_litter(v)
        if not got:
            return None, _say("edit_hint_litter_size", "Try a number like '3', or a range like '1 to 4'.")
        lo, hi = got
        return {"min_babies": lo, "max_babies": hi}, None
    if field_key in ("affection_litter_bonus", "condition_litter_bonus"):
        m = re.search(r"-?\d+", v)
        if not m:
            return None, _say(
                "edit_hint_litter_bonus",
                "Try a number -- '0' turns it off, or '6' means up to 6 extra "
                "babies.")
        return {field_key: max(0, int(m.group()))}, None
    if field_key == "compatible_room_types":
        if not v:
            return None, _say("edit_hint_room", "Say a room, like 'indoor' or the name of one you made.")
        # A room you BUILT counts as the kind of room it is. This field stores
        # room TYPES, and until 2026-08-19 it would only take a type word -- so
        # naming an actual room of yours was refused, by a message that then
        # suggested "or the name of one you made". Which is what had just been
        # typed. Larch, pointing owls at a room called 'the night sky':
        #
        #   > the night sky
        #     I couldn't tell which room that is. Try a room type like
        #     'indoor', or the name of one you made.
        #
        # and concluded, reasonably, that the sky was not a room type at all --
        # when it is one, and had a room standing in it. The park calls that
        # place 'the night sky'; that is the word a person will reach for, and
        # the type id underneath is the game's bookkeeping, not theirs.
        return {"compatible_room_types": _rooms_to_types(v)}, None
    if field_key == "meter_draw":
        m = re.search(r"\d+(\.\d+)?", v)
        if not m:
            return None, _say(
                "edit_hint_meter_draw",
                "Try a number. 1 is an ordinary appetite, 0.5 is half as "
                "much, 3 is three times as much.")
        return {"meter_draw": max(0.0, float(m.group()))}, None
    if field_key in ("twin_chance", "disability_chance"):
        m = re.search(r"\d+(\.\d+)?", v)
        if not m:
            return None, _say("edit_hint_chance", "Try a percent like '10', or a chance like '0.1' (0 = never).")
        num = float(m.group())
        if num > 1:                       # a percent like 10 -> 0.10
            num = num / 100.0
        return {field_key: max(0.0, min(1.0, num))}, None
    if field_key == "disabilities":
        return {"disabilities": v}, None
    if field_key == "sex_words":
        parts = [p.strip() for p in re.split(r"[,/]| and | & ", v) if p.strip()]
        if len(parts) < 2:
            return None, _say("edit_hint_sex_words", "Give two words -- female first, like 'hen, rooster'.")
        return {"sex_label_female": parts[0], "sex_label_male": parts[1]}, None
    if field_key == "name":
        nm = v.strip(" .,!?")
        if not nm:
            return None, _say("edit_hint_name", "Give them a name, like 'chinchilla'.")
        return {"name": nm}, None
    return None, _say("edit_hint_unknown_field", "I'm not sure how to change that.")


def _advance_edit_session(save_path, session, text, who=""):
    # Waiting to be told room-or-critter (an ambiguous 'edit <name>')?
    if session.get("disambig"):
        return _resolve_edit_disambig(save_path, session, text, who)
    # A settings session likewise.
    if session.get("setting"):
        return _advance_setting_session(save_path, session, text, who)
    # A room-edit session runs its own parallel handler.
    if session.get("rid"):
        return _advance_room_edit_session(save_path, session, text, who)
    sid = session.get("sid")
    raw = (text or "").strip()
    low = raw.lower().strip(" .,!?")
    if low in _session_words('done'):
        _set_edit_session(save_path, None, who)
        return _say("edit_done", "All done editing {critter}. They're all set.",
                    critter=_species_word_plural(sid))
    field = session.get("field")
    if not field:
        fk = _edit_field_key(raw)
        if fk is None:
            # Not a field -- but plainly a command? Then they've moved on, and
            # holding them here is the "locked in" experience. Checked AFTER
            # the field lookup, so a real answer ('care word') always wins.
            if _walkthrough_escape(raw):
                _set_edit_session(save_path, None, who)
                return _left_walkthrough(save_path, raw, who)
            opts = ", ".join(lbl for lbl, _ in _edit_field_labels())
            return _say("edit_unknown_field", "I can change their: {options}. "
                        "Which one? (Or say 'done'.)", options=opts)
        session["field"] = fk
        _set_edit_session(save_path, session, who)
        return _edit_ask_value(sid, fk)
    values, hint = _edit_values_for(field, raw)
    label = _critter_field_words()[1].get(field, field)
    if values is None:
        return _say("edit_bad_value", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=hint)
    from tff_species_author import update_species
    ok, err = update_species(sid, values)
    if err:
        return _say("edit_bad_value", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=err)
    session["field"] = None
    _set_edit_session(save_path, session, who)
    return _say("edit_saved", "Lovely -- changed {critter}'s {thing}. Anything "
                "else? (Say another, or 'done'.)",
                critter=_species_word(sid), thing=label)


# ----- edit a ROOM (the twin of edit-a-critter, with room-or-critter asking) - #

def _begin_critter_edit(save_path, phrase, who=""):
    sid, remainder = _resolve_species_in_phrase(phrase)
    if sid is None:
        return _say("edit_no_critter", "I couldn't find a critter called "
                    "'{token}' to change. Your critters are: {options}.",
                    token=phrase, options=_loaded_species_list())
    field = _edit_field_key(remainder) if remainder else None
    _set_edit_session(save_path, {"sid": sid, "field": field}, who)
    return _edit_ask_value(sid, field) if field else _edit_menu(sid)


def _begin_setting_edit(save_path, phrase, who=""):
    """'change how fast life goes' -> ask what it should be.

    Uses the same edit-session shape as a critter or a room type, so there is
    one way to change a thing in this game rather than three."""
    words = _setting_words()
    raw = _strip_lead((phrase or "").strip().lower().strip(" .,!?"),
                      ("the", "a", "an", "its", "our", "park's", "parks")).strip()
    key = words.get(raw)
    if key is None:
        for word, k in words.items():          # 'change life pace to 2'
            if raw.startswith(word):
                key, raw = k, _strip_lead_to(raw[len(word):])
                break
    if key is None and raw:
        # Partial names. The settings list ends by telling you to say
        # "change <the one you mean>", and then only accepted the label
        # verbatim -- so 'change life pace', which is what the dial is
        # actually called, fell all the way through to "I couldn't find a
        # critter or a room called 'life pace'". An instruction the game
        # gives you and then doesn't understand is worse than no instruction.
        #
        # Longest name-portion first, so whatever is left over is the value
        # ('change life pace to 2'). Candidates are collected as KEYS, not
        # labels, because a dial answers to both its sentence and its raw
        # name -- 'life' hits "how fast life goes" and "lifecycle_pace", and
        # those are one dial, not an ambiguity.
        # Whole words, never substrings -- 'pace' lives inside 'space', so a
        # substring test matched 'life pace' against "what one more space
        # costs" and called it ambiguous. Raw keys are split on underscore too,
        # so 'pace' reaches lifecycle_pace by its own name as well as by its
        # sentence.
        def _toks_of(phrase):
            return {t for t in phrase.replace("_", " ").split() if t}

        # No joiner word list here on purpose: 'to' is not a word any dial's
        # name uses, so the `probe <= known` test below already refuses to
        # swallow it, and the remainder gets stripped of it downstream. A
        # three-word tuple written here would be three more player words
        # trapped in code -- which dev/vocab_surfacing_smoke.py caught.
        toks = raw.split()
        # Every word of a dial's name is a word some dial actually uses. A
        # token that matches nothing anywhere is the VALUE, so a cut that
        # swallows it is too long -- without this, 'change life pace to 2'
        # ate the 2 into the name and then stopped to ask what the value
        # should be, having just been told.
        known = set()
        for word in words:
            known |= _toks_of(word)
        for cut in range(len(toks), 0, -1):
            probe = set(toks[:cut])
            if not probe <= known:
                continue
            scored = {}
            for word, k in words.items():
                hit = len(probe & _toks_of(word))
                if hit:
                    scored[k] = max(scored.get(k, 0), hit)
            if not scored:
                continue
            # Best match wins outright when it matches more of what they typed
            # than anything else. 'breeding chance' hits two words of "chance a
            # breeding tries succeeds" and one of every other dial with the
            # word 'chance' in it -- that is an answer, not an ambiguity.
            best = max(scored.values())
            winners = [k for k, v in scored.items() if v == best]
            if len(winners) == 1:
                key = winners[0]
                raw = _strip_lead_to(" ".join(toks[cut:]))
                break
            if cut == len(toks):
                labels = sorted({_setting_label(k) for k in winners})
                return _say("settings_which",
                            "Which one do you mean — {options}?",
                            options=_join_readable(labels[:_ROLL_CALL_MAX]))
    if key is None:
        return None
    # 'change X to Y' in one line, or ask.
    if raw and raw not in words:
        value, err = _parse_setting_value(key, raw)
        if err:
            return err
        return _apply_setting(save_path, key, value, who)
    _set_edit_session(save_path, {"setting": key}, who)
    cur = tff_engine.SETTINGS.get(key, tff_engine.DEFAULT_SETTINGS.get(key))
    return _say("settings_ask", "The {thing}. What should it be now? "
                "(right now: {current})",
                thing=_setting_label(key),
                current=_setting_value_words(key, cur))


def _onoff_target(text):
    """('ambient', False) from 'ambient off' / 'off ambient' / 'turn ambient
    off'; None when the line isn't one of the noise switches with a direction
    on it.

    Kept apart from `mute` itself so the same reading serves both doors: a bare
    'ambient off' typed on its own, and a tail that fell out of the settings
    verb. The target has to be a real one from mute_targets.txt, so an ordinary
    sentence that happens to end in 'off' can't be mistaken for a switch."""
    words = (text or "").strip().lower().strip(" .,!?").split()
    if len(words) < 2:
        return None
    on_words = tff_vocab.on_words(_vocab_dir())
    off_words = tff_vocab.off_words(_vocab_dir())
    direction = None
    if words[-1] in on_words or words[-1] in off_words:
        direction, words = words[-1], words[:-1]
    elif words[0] in on_words or words[0] in off_words:
        direction, words = words[0], words[1:]
    if direction is None or not words:
        return None
    phrase = _strip_lead(" ".join(words), ("the", "all", "my", "turn", "switch",
                                           "set", "change", "make"))
    if not phrase or phrase not in tff_vocab.mute_targets(_vocab_dir()):
        return None
    # Returns "should this be QUIET?", which is what `mute` takes -- so 'off'
    # is True. Reading it the other way round makes 'ambient off' turn the
    # ambient observations ON, which is a bug that tests fine on the sentence
    # and backwards in the park.
    return phrase, direction in off_words


def mute(save_path, target, who="", quiet=True):
    """Quiet (or unquiet) ONE kind of noise: the chimes, the park talking to
    itself, or what other keepers are doing.

    Three switches rather than one, because they are three different
    experiences and a shared park can make any one of them too much on its own.
    Moss, having shut a whole server down to stop it: "Those should be 3
    distinct things."

    Nothing is dropped silently -- what other keepers do still appears in the
    transcript when it is muted, it simply isn't spoken or chimed at you.
    """
    raw = (target or "").strip().lower().strip(" .,!?")
    raw = _strip_lead(raw, ("the", "all", "my"))
    # _join_or, not _join_readable: this offers alternatives, and "a, b and c"
    # read as a list of things it was about to quiet all of.
    options = _join_or(tff_vocab.mutable_names())
    if not raw:
        # Asked the other way round for the other direction. A bare 'turn on'
        # answered "which would you like to QUIET", which is the opposite of
        # what was typed -- the shared prompt had only ever been written from
        # the muting side.
        if not quiet:
            return _say("unmute_which",
                        "Which would you like to hear again -- {options}?",
                        options=options)
        return _say("mute_which",
                    "Which would you like to quiet -- {options}?",
                    options=options)
    key = tff_vocab.mute_targets(_vocab_dir()).get(raw)
    if not key:
        # 'turn off autobreeding' / 'disable autobreed for the sky'. `turn off`
        # and `disable` are switching words, and a person reaching for one
        # doesn't sort the park's switches into "noise" and "not noise" first.
        # Hand it to whichever verb actually owns the switch instead of
        # refusing with a list that doesn't contain it.
        _lead = raw.split()[0] if raw.split() else ""
        if tff_vocab.verb_word_map().get(_lead) == "autobreed":
            _tail = _strip_lead(" ".join(raw.split()[1:]), ("for", "in", "the"))
            return autobreed(save_path, not quiet, _tail or None)
        return _say("mute_unknown",
                    "I can quiet {options} -- not '{what}'.",
                    options=options, what=raw)
    # How a thing is switched comes off the table, not off its name.
    spec = tff_vocab.MUTABLE.get(key, {})
    if spec.get("kind") == "clock":
        value = 0 if quiet else int(
            tff_engine.DEFAULT_SETTINGS.get(key, 0) or 0)
    else:
        value = 0 if quiet else 1
    return _apply_setting(save_path, key, value, who)


def _apply_setting(save_path, key, value, who=""):
    state = _load(save_path)
    try:
        before = float(tff_engine.SETTINGS.get(key, 0) or 0)
    except (TypeError, ValueError):
        before = 0.0
    tff_engine.apply_settings(state, {key: value})
    _save(state)
    _set_edit_session(save_path, None, who)
    # The park speaking on its own has its own two messages, written for the
    # old window and stranded when that went. Switching it is not "now 0
    # seconds" to anybody -- it is off.
    if key == "ambient_interval_seconds":
        if not value:
            return _say("ambient_off", "Ambient observations off.")
        if not before:
            return _say("ambient_on", "Ambient observations on.")
    if key == "sounds_on":
        return (_say("sounds_unmuted", "Sounds unmuted.") if value
                else _say("sounds_muted", "Sounds muted."))
    if key == "others_announced":
        return (_say("others_unmuted",
                     "You'll hear what other keepers do again.") if value
                else _say("others_muted",
                          "Quiet on what other keepers do -- it still shows in "
                          "the transcript, it just won't speak or chime."))
    return _say("settings_changed", "Right -- {thing} is now {value}.",
                thing=_setting_label(key),
                value=_setting_value_words(key, value))


def _begin_room_edit(save_path, phrase, who=""):
    rid, remainder = _resolve_room_type_in_phrase(phrase)
    if rid is None:
        return _say("edit_no_room", "I couldn't find a room called '{token}' to "
                    "change. Your rooms are: {options}.",
                    token=phrase, options=_loaded_room_list())
    field = _edit_room_field_key(remainder) if remainder else None
    _set_edit_session(save_path, {"rid": rid, "field": field}, who)
    return _room_edit_ask_value(rid, field) if field else _room_edit_menu(rid)


def _advance_setting_session(save_path, session, text, who=""):
    key = session.get("setting")
    low = (text or "").strip().lower().strip(" .,!?")
    if low in _session_words('done') or low in _session_words('abort'):
        _set_edit_session(save_path, None, who)
        return _say("settings_left", "Left it as it was.")
    value, err = _parse_setting_value(key, text)
    if err:
        return err                      # ask again, session still open
    return _apply_setting(save_path, key, value, who)


def _resolve_edit_disambig(save_path, session, text, who=""):
    low = (text or "").strip().lower().strip(" .,!?")
    if low in _session_words('done'):
        _set_edit_session(save_path, None, who)
        return _say("edit_no_changes", "Okay -- no changes made.")
    if "room" in low:
        return _begin_room_edit(save_path, session.get("disambig", ""), who)
    if any(w in low for w in ("critter", "animal", "creature", "beast")):
        return _begin_critter_edit(save_path, session.get("disambig", ""), who)
    name = session.get("disambig", "that")
    return _say("edit_which_kind", "Did you mean the {name} room, or the {name} "
                "critter? Just say 'room' or 'critter'.", name=name)


def _resolve_room_type_in_phrase(text):
    """Find a room TYPE named at the START of `text`; return (rid, remainder)."""
    words = (text or "").split()
    for i in range(len(words), 0, -1):
        rid = _resolve_room_type(" ".join(words[:i]), synonyms=False)
        if rid:
            return rid, " ".join(words[i:]).strip()
    return None, (text or "").strip()


def _loaded_room_list():
    names = [d.get("name", rid) for rid, d in tff_engine.ROOM_TYPES.items()]
    return ", ".join(names) if names else "none yet"


# (the room field labels come from park_words/room_fields.txt -- see
# _room_edit_field_labels() up with its critter twin)


def _edit_room_field_key(phrase):
    """Words come from park_words/room_fields.txt."""
    typed, labels = _room_field_words()
    raw = (phrase or "").strip().lower().strip(" .,!?")
    hit = tff_vocab.resolve_field(raw, typed, labels, exact_only=True)
    if hit:
        return hit
    p = _strip_lead(raw, ("their", "the", "a", "an", "its", "our")).strip()
    return tff_vocab.resolve_field(p, typed, labels)


def _room_edit_field_current(rid, key):
    spec = tff_engine.ROOM_TYPES.get(rid, {})
    if key == "name":
        return spec.get("name", rid)
    if key == "description":
        return spec.get("description", "not set yet")
    if key == "meters":
        return (", ".join(m.get("label", m.get("key", "?"))
                          for m in spec.get("meters", [])) or "nothing yet")
    if key == "default_slots":
        return str(spec.get("default_slots", 4))
    if key == "treasure_cost":
        return str(spec.get("treasure_cost", 0))
    if key == "build_recipe":
        return _recipe_words(spec.get("build_recipe"))
    if key == "species":
        living = [_species_word_plural(s)
                  for s in room_type_compatible_species(rid)]
        # "anybody" is the truth for an unclaimed type, not a gap: an empty
        # allowed_species means OPEN. Saying "not set yet" invited the reading
        # that nothing could live there, when in fact everything could.
        return _join_readable(sorted(living)) if living else "anybody at all"
    return "not set yet"


def _room_edit_menu(rid):
    opts = ", ".join(lbl for lbl, _ in _room_edit_field_labels())
    name = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
    # Some type names already end in "room" ("server room"), and the template
    # said "Editing the server room room".
    label = name if name.strip().lower().endswith("room") else name + " room"
    return _say("room_edit_menu", "Editing the {room} template. You can change "
                "its: {options}. Say one -- like 'name' -- or 'done'.",
                room=label, options=opts)


def _room_edit_ask_value(rid, key):
    label = _room_field_words()[1].get(key, key)
    name = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
    return _say("room_edit_ask", "Okay -- the {room}'s {thing}. What should it be "
                "now? (right now: {current})", room=name, thing=label,
                current=_room_edit_field_current(rid, key))


def _room_edit_values_for(field_key, value):
    v = (value or "").strip()
    if field_key == "name":
        nm = v.strip(" .,!?")
        return ({"name": nm}, None) if nm else (None, "Give the room a name.")
    if field_key == "description":
        return {"description": v}, None
    if field_key == "meters":
        return {"meters": v}, None
    if field_key == "species":
        return ({"species": v}, None) if v else (
            None, "Name at least one animal, like 'glimmer' or 'fish, snail'.")
    if field_key == "build_recipe":
        # Wrapped under the field name: the updater looks for
        # values["build_recipe"], so handing back the bare recipe made it find
        # nothing, change nothing, and still say "changed".
        parsed, err = _parse_build_recipe(v)
        return (None, err) if err else ({"build_recipe": parsed}, None)
    if field_key in ("default_slots", "treasure_cost"):
        m = re.search(r"\d+", v)
        if not m:
            return None, "Try a number, like '6'."
        return {field_key: int(m.group())}, None
    return None, "I'm not sure how to change that."


def _advance_room_edit_session(save_path, session, text, who=""):
    rid = session.get("rid")
    raw = (text or "").strip()
    low = raw.lower().strip(" .,!?")
    name = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
    if low in _session_words('done'):
        _set_edit_session(save_path, None, who)
        return _say("room_edit_done", "All done with the {room} room. Set.",
                    room=name)
    field = session.get("field")
    if not field:
        fk = _edit_room_field_key(raw)
        if fk is None:
            if _walkthrough_escape(raw):
                _set_edit_session(save_path, None, who)
                return _left_walkthrough(save_path, raw, who)
            opts = ", ".join(lbl for lbl, _ in _room_edit_field_labels())
            return _say("room_edit_unknown", "I can change the room's: {options}. "
                        "Which one? (Or say 'done'.)", options=opts)
        session["field"] = fk
        _set_edit_session(save_path, session, who)
        return _room_edit_ask_value(rid, fk)
    values, hint = _room_edit_values_for(field, raw)
    label = _room_field_words()[1].get(field, field)
    if values is None:
        return _say("room_edit_bad", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=hint)
    from tff_room_author import update_room_type
    ok, err = update_room_type(rid, values)
    if err:
        return _say("room_edit_bad", "I didn't quite catch that for {thing}. "
                    "{hint}", thing=label, hint=err)
    session["field"] = None
    _set_edit_session(save_path, session, who)
    # room name may have changed; re-read for the reply.
    name = tff_engine.ROOM_TYPES.get(rid, {}).get("name", rid)
    # What happened to the ROOMS goes first and the prompt goes last: the
    # last thing a screen reader says is the thing you have to answer, and
    # "Anything else?" landing in the middle of the news reads like a stumble.
    return (_rooms_caught_up(save_path, rid)
            + _say("room_edit_saved", "Lovely -- changed the {room}'s {thing}. "
                   "Anything else? (Say another, or 'done'.)",
                   room=name, thing=label))


def _rooms_caught_up(save_path, rid):
    """Say what the rooms ALREADY BUILT from this type just gained or lost, or
    ''. Appended to the confirmation of a room-type edit.

    The rooms have caught up by themselves since 2026-08-19 -- a room carries
    its own copy of its meters, and reconcile_room_meters brings them back in
    line every load. What was still missing was SAYING so. Moss edited the
    Sunbeam Nook, was told "Lovely -- changed", and spent a morning on a room
    that appeared to be ignoring it; that half is fixed, and answering only
    about the invisible template is the same silence with a smaller radius.
    Nothing here is new behaviour -- reconcile_room_meters has always handed
    back exactly this, and nobody was reading it.

    Reconciled HERE rather than left to the next load, because the sentence has
    to be true when it is said. update_room_type has already re-read the types
    off disk, so ROOM_TYPES is current by the time we get here.
    """
    try:
        state = _load(save_path)
        gained, lost = {}, {}
        for room in state.get("rooms", []):
            if room.get("type") != rid:
                continue
            added, removed = tff_engine.reconcile_room_meters(room)
            for key in added:
                gained.setdefault(key, []).append(room.get("name", "a room"))
            for key in removed:
                lost.setdefault(key, []).append(room.get("name", "a room"))
        if not gained and not lost:
            return ""
        _save(state)
    except Exception:                       # pragma: no cover
        return ""                           # a reply that can't be embellished

    def _named(bag, key):
        # Rooms grouped by WHAT changed, so a park where every room gained the
        # same meter says it once. _cap_and_tally keeps a big park from
        # rebuilding the wall the roll-call caps exist to prevent.
        return _cap_and_tally(sorted(bag[key]), "room"), _meter_label(rid, key)

    # Each wording sits at its own _say call rather than being handed to a
    # helper as an argument. dev/hardcoded_sentences_smoke.py only exempts a
    # string it can SEE going into _say, and a default passed through a
    # parameter reads to it -- correctly -- as a sentence nobody can reword.
    lines = []
    for key in gained:
        rooms, things = _named(gained, key)
        if len(gained[key]) == 1:
            lines.append(_say("room_edit_rooms_gained_one",
                              "{rooms} now looks after {things} too, "
                              "starting full.", rooms=rooms, things=things))
        else:
            lines.append(_say("room_edit_rooms_gained_many",
                              "{rooms} now look after {things} too, "
                              "starting full.", rooms=rooms, things=things))
    for key in lost:
        rooms, things = _named(lost, key)
        if len(lost[key]) == 1:
            lines.append(_say("room_edit_rooms_lost_one",
                              "{rooms} no longer looks after {things}.",
                              rooms=rooms, things=things))
        else:
            lines.append(_say("room_edit_rooms_lost_many",
                              "{rooms} no longer look after {things}.",
                              rooms=rooms, things=things))
    # One per line: NVDA reads a run-on of near-identical sentences as one
    # blur, and these are exactly the kind that differ by a word.
    lines = [ln for ln in lines if ln]
    return (NEWS_SEP.join(lines) + NEWS_SEP) if lines else ""


# ----- "make a room": invent a new ROOM TYPE by answering questions --------- #
#
# The room-type counterpart to the species walkthrough above. Same shape: a few
# plain questions, one at a time, held on the save between turns; on the last
# answer tff_room_author.build_and_write_room_type lays the room type down --
# identical to a GUI-made one -- and, for each animal named, adds this room to
# that species' compatible_room_types so they can actually live there. This is
# what lets a custom species (a glimmer) get a home of its own instead of
# sharing the generic aquatic room.
# (field_key, announcement_key) -- prompt text lives in the announcements store,
# player-editable, exactly like the species questions above.
_ROOM_QUESTIONS = [
    ("name", "make_room_ask_name"),
    ("species", "make_room_ask_species"),
    ("meters", "make_room_ask_meters"),
    # Appended, never inserted: the step is an INDEX, so a question added in
    # the middle re-points every session already in flight -- the exact silent
    # mis-filing _heal_species_step exists to undo next door.
    ("build_recipe", "make_room_ask_recipe"),
]
_ROOM_QUESTION_BY_KEY = {key: ann for key, ann in _ROOM_QUESTIONS}


def _known_build_items():
    """Every item a recipe may name, lowercased -> the pool's own spelling.
    Both dig pools, because a recipe may ask for either."""
    out = {}
    for pool in (getattr(tff_engine, "ITEMS_COMMON", []) or [],
                 getattr(tff_engine, "ITEMS_UNCOMMON", []) or []):
        for item in pool:
            name = str(item).strip()
            if name:
                out.setdefault(name.lower(), name)
    return out


def _parse_build_recipe(text):
    """'moss 5, dewdrop 4, pinecone 2' -> ({'moss': 5, ...}, None).

    Returns (None, plain-English reason) if it can't. Deliberately forgiving in
    the ways someone actually types: the number may come first ('5 moss'), a
    part with no number means one of it, and the items are matched against the
    real dig pools so a typo is caught HERE, with a suggestion, rather than
    written into a room type nobody can ever build.

    Multi-word items are the reason this isn't a one-line split: 'fabric scrap'
    and 'mushroom cap' are both real, so the count is peeled off each part and
    whatever is left is the item's name.
    """
    known = _known_build_items()
    recipe, misses = {}, []
    for part in re.split(r"[,;]+|\band\b", str(text or "")):
        part = part.strip().strip(".!?")
        if not part:
            continue
        count = 1
        m = re.match(r"^(\d+)\s+(.*)$", part) or re.match(r"^(.*?)\s+(\d+)$", part)
        if m:
            a, b = m.group(1), m.group(2)
            count = int(a) if a.isdigit() else int(b)
            part = (b if a.isdigit() else a).strip()
        part = _strip_lead(part.lower(), ("a", "an", "the", "some")).strip()
        if not part:
            continue
        name = known.get(part) or known.get(part.rstrip("s"))
        if not name:
            # difflib rather than _partial_matches: a typo ('dewdrp') is a
            # near-MISS, not a partial of anything, so prefix matching finds
            # nothing. Items are short and the pool is small, so this is cheap.
            close = difflib.get_close_matches(part, list(known), n=1, cutoff=0.7)
            misses.append((part, known[close[0]] if close else ""))
            continue
        recipe[name] = max(1, min(99, count))
    if misses:
        first, near = misses[0]
        if near:
            return None, _say(
                "make_room_recipe_unknown_near",
                "I don't know of '{item}' to build with. Did you mean "
                "'{near}'? You can dig for it in the park.",
                item=first, near=near)
        return None, _say(
            "make_room_recipe_unknown",
            "I don't know of '{item}' to build with. Say 'items' to see what "
            "there is to dig up.", item=first)
    if not recipe:
        return None, _say(
            "make_room_recipe_empty",
            "Tell me what it takes, like 'moss 5, dewdrop 4' -- or say 'skip' "
            "to use the usual sticks and leaves.")
    return recipe, None


def _recipe_words(recipe):
    """A recipe as the game says it back: 'moss 5, dewdrop 4'."""
    if not isinstance(recipe, dict) or not recipe:
        return "nothing yet"
    return _join_readable(["%s %d" % (k, v) for k, v in recipe.items()])


def _room_author_id(name):
    from tff_room_author import slugify_room_type_id
    return slugify_room_type_id(name)


def _get_room_session(save_path, who=""):
    return get_player_state(save_path, "_pending_room", who)


def _set_room_session(save_path, session, who=""):
    set_player_state(save_path, "_pending_room", session, who)


def _get_room_offer(save_path, who=""):
    return get_player_state(save_path, "_pending_room_offer", who)


def _set_room_offer(save_path, offer, who=""):
    set_player_state(save_path, "_pending_room_offer", offer, who)


def _start_room_session(save_path, trigger_text="", preset_species=None, who=""):
    """Begin the make-a-room walkthrough. A leftover word in the trigger is used
    the natural way: if it NAMES A KNOWN ANIMAL ('make a glimmer room') it presets
    who lives there; otherwise it's taken as the ROOM'S NAME ('make room shadow'
    -> a room called Shadow). Either way that question is then skipped, so the
    word the player already typed isn't asked for again."""
    answers = {}
    house = list(preset_species or [])
    seed = (trigger_text or "").strip()
    seed = re.sub(r"^(?:called|named)\s+", "", seed, flags=re.I).strip()
    seed = _unquote(seed)          # 'make a new room called "roost"' -- see _unquote
    lead = ""
    if not house and seed:
        sid = _resolve_species(seed)  # a known animal word in the trigger?
        if sid:
            house = [sid]
    if house:
        answers["species"] = house
        # NOT `who` -- that's the PLAYER now (sessions are per-player).
        dwellers = _join_readable(
            [_species_word_plural(s) for s in house])
        lead = f"A home just for {dwellers}. "
    elif seed:
        # Not an animal -> it's the room's name. Only preset it if it makes a
        # valid, not-already-taken room type; otherwise fall back to asking.
        rid = _room_author_id(seed)
        if rid and rid not in ROOM_TYPES:
            answers["name"] = seed[:1].upper() + seed[1:]
            lead = f"'{answers['name']}' it is. "
    # Ask the first question that ISN'T already answered by the trigger.
    step = 0
    while step < len(_ROOM_QUESTIONS) and _ROOM_QUESTIONS[step][0] in answers:
        step += 1
    step = min(step, len(_ROOM_QUESTIONS) - 1)
    _set_room_session(save_path, {"answers": answers, "step": step}, who)
    return lead + _ask_prompt(_ROOM_QUESTIONS[step][1])


def _advance_room_session(save_path, session, text, who=""):
    """Handle one answer inside an in-progress 'make a room' walkthrough: store
    it, ask the next question (skipping any preset answer), or build the room
    type. 'cancel' anywhere abandons it."""
    answer = (text or "").strip()
    if answer.lower().strip(" .,!?") in _session_words('cancel'):
        _set_room_session(save_path, None, who)
        return _say("make_room_dropped",
                    "No worries -- I've dropped the new room. Nothing was "
                    "saved.")

    answers = session.get("answers", {})
    step = session.get("step", 0)
    key = _ROOM_QUESTIONS[step][0]

    answer = _unquote(answer)
    if key == "name":
        if not answer or _is_skip(answer):
            return _say("make_room_need_name",
                        "I do need a name for the room. What should this kind "
                        "of room be called? (Or say 'cancel'.)")
        rid = _room_author_id(answer)
        if not rid:
            return _say("make_room_bad_name",
                        "I couldn't make a name out of that -- try letters, "
                        "like 'grotto' or 'sky nest'.")
        if rid in ROOM_TYPES:
            return _say("make_room_name_taken",
                        "There's already a room called '{name}'. Pick a "
                        "different name.", name=answer)
        answers["name"] = answer
    elif key == "species":
        if not _is_skip(answer) and answer:
            answers["species"] = answer  # resolved to real ids at build time
    elif key == "meters":
        if not _is_skip(answer) and answer:
            answers["meters"] = answer
    elif key == "build_recipe":
        # Same skip test the other three use -- one way to say "you pick".
        if not answer or _is_skip(answer):
            answers["build_recipe"] = {}      # {} -> the author's usual default
        else:
            parsed, err = _parse_build_recipe(answer)
            if err:
                return err                    # ask again, same step
            answers["build_recipe"] = parsed

    # Advance, skipping any question already answered (e.g. a preset species).
    step += 1
    while step < len(_ROOM_QUESTIONS) and _ROOM_QUESTIONS[step][0] in answers:
        step += 1
    if step < len(_ROOM_QUESTIONS):
        session["answers"], session["step"] = answers, step
        _set_room_session(save_path, session, who)
        return _ask_prompt(_ROOM_QUESTION_BY_KEY[_ROOM_QUESTIONS[step][0]])

    # All questions answered -- build it.
    from tff_room_author import build_and_write_room_type
    rid, err = build_and_write_room_type(answers)
    _set_room_session(save_path, None, who)
    if err:
        return _say("make_room_failed",
                    "Hmm, I couldn't finish making it: {why} You can try "
                    "again.", why=err)
    spec = ROOM_TYPES.get(rid, {})
    name = spec.get("name", rid)
    house = room_type_compatible_species(rid)
    # NOT `who` -- that's the PLAYER now (sessions are per-player).
    dwellers = (_join_readable([_species_word_plural(s) for s in house])
                if house else "any animal you'd like to add later")
    return _say("room_type_added",
                "Done -- the {kind} is a room you can build now, a home "
                "for {species}. Say 'build {kind_lower}' to raise one "
                "(dig for materials first if you're short).",
                kind=name, species=dwellers, kind_lower=name.lower())


def _heal_species_step(session):
    """Re-point a walkthrough that was saved under a DIFFERENT question list.

    The step is an INDEX, so inserting a question renumbers every one after
    it: a session paused at the last question came back pointing at the
    second-to-last, and the player's next answer was filed under the wrong
    field with the whole tail shifted behind it. Nothing warned anyone --
    the answers just landed in the wrong places, which is the same class of
    silent mis-filing that made a re-sent line become the growth pace.

    Sessions now carry the question KEYS they were started with, so a stale
    one is re-pointed by NAME. For a session saved before that (no keys),
    fall back to the first question whose answer is missing. Returns the
    healed session; writes the current keys in so this only ever runs once.
    """
    keys = [k for k, _ in _SPECIES_QUESTIONS]
    saved = session.get("keys")
    if saved == keys:
        return session
    step = int(session.get("step", 0) or 0)
    answers = session.get("answers") or {}
    new_step = None
    if saved and 0 <= step < len(saved):
        want = saved[step]
        if want in keys:
            new_step = keys.index(want)
    if new_step is None:
        for i, k in enumerate(keys):
            if not answers.get(_SPECIES_ANSWER_KEYS.get(k, k)):
                new_step = i
                break
    session["step"] = min(len(keys) - 1,
                          new_step if new_step is not None else step)
    session["keys"] = keys
    return session


def _advance_species_session(save_path, session, text, who=""):
    """Handle one answer inside an in-progress 'make a critter' walkthrough:
    store it, then either ask the next question or build the species. Returns
    the reply for this turn. 'cancel' anywhere abandons it."""
    answer = (text or "").strip()
    # A kin marks its commands with '> ', and that marker rode into the
    # answers. The care question keeps only the FIRST WORD of what you say, so
    # "> pet" produced a species whose care word is literally ">", and whose
    # babies are called ">" and ">s" -- see the owl made on 2026-07-23.
    # tff_engine.tidy_pool_line has stripped this from pool files for exactly
    # the same reason; the walkthrough's own answers never did.
    while answer[:1] == ">":
        answer = answer[1:].lstrip()
    # Same story one step along: a name given in quote marks kept them.
    answer = _unquote(answer)
    if answer.lower().strip(" .,!?") in _session_words('cancel'):
        _set_species_session(save_path, None, who)
        return _say("make_animal_dropped",
                    "No worries -- I've dropped the new animal. Nothing "
                    "was saved.")

    session = _heal_species_step(session)
    answers = session.get("answers", {})
    step = session.get("step", 0)
    key = _SPECIES_QUESTIONS[step][0]

    # --- Ways OUT of a walkthrough that has gone wrong -------------------
    # Every one of these used to be swallowed as an answer to the current
    # question. Observed live: a player who'd lost track re-sent 'invent an
    # owl' to start over, and the walkthrough stored "invent an owl" as how
    # fast owls grow up and moved on. A flow you can't back out of turns one
    # slip into a ruined critter, and a shaky connection makes slips normal.
    _plain = answer.lower().strip(" .,!?")

    if _plain in _session_words('review'):
        return (_species_answers_so_far(answers) + "\n\n"
                + _ask_prompt(_SPECIES_QUESTIONS[step][1]))

    # Looking around is not an answer. A walkthrough captures every line raw,
    # so a kin that sent a bare 'look' to orient itself had that word stored
    # as its species' write-up and the question marked answered -- the work
    # was gone and nothing said so. These are the only commands allowed
    # through mid-walkthrough: they change nothing, and no one has ever meant
    # a bare 'look' as a description. Everything else is still taken raw, so
    # prose answers are untouched.
    if _breaks_out_of_walkthrough(_plain, key):
        try:
            aside = look(save_path) if _plain != "help" else _help_text()
        except Exception:
            aside = ""
        nl = chr(10)
        again = _ask_prompt(_SPECIES_QUESTIONS[step][1])
        lead = "(Still making your %s -- that question again:)" % (
            answers.get("name") or "animal")
        return ((aside + nl + nl if aside else "") + lead + nl + again)

    if _plain in _session_words('back'):
        if step <= 0:
            return ("We're at the very first question, so there's nothing to go "
                    "back to.\n\n" + _ask_prompt(_SPECIES_QUESTIONS[0][1]))
        step -= 1
        answers.pop(_SPECIES_ANSWER_KEYS.get(_SPECIES_QUESTIONS[step][0], ""), None)
        session["answers"], session["step"] = answers, step
        _set_species_session(save_path, session, who)
        return (_say("walkthrough_step_back",
                     "Alright, one step back -- forget what you said there.")
                + "\n\n" + _ask_prompt(_SPECIES_QUESTIONS[step][1]))

    # Re-issuing the make command mid-walkthrough means "let me start over",
    # never "that's my answer".
    if step > 0 and _creation_intent(answer):
        seed = (_creation_intent(answer) or (None, None))[1]
        _set_species_session(save_path, {"answers": {}, "step": 0,
                                 "keys": [k for k, _ in _SPECIES_QUESTIONS]}, who)
        again = _ask_prompt(_SPECIES_QUESTIONS[0][1])
        if seed:
            fresh = {"answers": {}, "step": 0}
            reply = _advance_species_session(save_path, fresh, seed, who)
            return (_say("make_animal_restart",
                         "Starting the new animal over from the top.")
                    + "\n\n" + reply)
        return (_say("make_animal_restart_hint",
                     "Starting the new animal over from the top. (Say "
                     "'cancel' if you'd rather stop altogether.)")
                + "\n\n" + again)

    if key == "name":
        if not answer or _is_skip(answer):
            return _say("make_animal_need_name",
                        "I do need a name to get started. What should this "
                        "animal be called? (Or say 'cancel'.)")
        singular, plural = answer, ""
        for sep in ("/", " or ", ","):
            if sep in answer:
                a, b = answer.split(sep, 1)
                singular, plural = a.strip(), b.strip()
                break
        sid = _species_author_id(singular)
        if not sid:
            return _say("make_animal_bad_name",
                        "I couldn't make a name out of that -- try letters, "
                        "like 'owl' or 'sea dragon'.")
        if sid in SPECIES_DATA:
            return _say("make_animal_name_taken",
                        "There's already a {name} in the game. Pick a "
                        "different name.", name=singular)
        answers["name"] = singular
        answers["name_plural"] = plural
        # Somebody already living here answers to this name. Not a refusal --
        # you may well want both, and the park keeps them apart: the bare name
        # is the animal, the plural and 'the ...' forms are the kind. But it
        # should never be a surprise, and the reverse is already refused
        # outright ("that's a kind of animal, pick something else"), so the
        # silence on this side was just an asymmetry nobody had noticed.
        _sharing = sorted({c.get("name") for c in all_creatures(_load(save_path))
                           if (c.get("name") or "").strip().lower()
                           == singular.strip().lower()})
        if _sharing:
            answers["_name_shared_with"] = _sharing[0]
    elif key == "about":
        if not _is_skip(answer) and answer:
            # MUD-style prose: what this KIND of creature is. Kept verbatim,
            # never split -- unlike every other pool answer, this is one piece
            # of writing and its commas and sentences are the author's.
            answers["description"] = answer.strip()
    elif key == "colors":
        if not _is_skip(answer) and answer:
            answers["colors"] = answer
    elif key == "description":
        if not _is_skip(answer) and answer:
            # SEVERAL lines, not one. The shipped critters carry 20-odd
            # profile lines and the pool is drawn from at random, but this
            # captured exactly one -- so every text-made critter described
            # itself identically forever, and a player who'd written a real
            # description had nowhere to put it. Split on newlines and
            # semicolons ONLY, never commas: 'soft and quick, with big dark
            # eyes' is one description, not two halves.
            lines = [ln.strip() for ln in re.split(r"[\n;]", answer)
                     if ln.strip()]
            if lines:
                answers["descriptions"] = lines
    elif key == "room_type":
        if not _is_skip(answer) and answer:
            # Check it actually names somewhere to live before storing it.
            # Unvalidated, this quietly accepted a re-sent list of COLOURS as
            # the habitat, and the critter ended up living wherever the
            # fallback put it. Re-asking costs one turn; a wrong home is
            # baked in until someone notices.
            from tff_species_author import resolve_room_type
            picks = [p.strip() for p in re.split(r"[,\n]| and ", answer)
                     if p.strip()]
            good = [r for r in (resolve_room_type(p) for p in picks) if r]
            if good:
                answers["room_type"] = answer
                answers["compatible_room_types"] = sorted(set(good))
            else:
                return ("I don't know anywhere called that -- I've got "
                        + _room_type_menu() + ". Where should they live? "
                        "(Or 'you pick', or 'back'.)")
    elif key == "care_action":
        if not _is_skip(answer) and answer:
            # 'feed them' / 'a gentle greeting' -> the one care VERB, Title-cased
            # ('Feed'). Strip a leading article and a trailing 'them/it/us'.
            verb = _strip_lead(answer.strip().lower(),
                               ("a", "an", "the", "to", "you")).strip()
            verb = re.sub(r"\s+(them|it|us|him|her)\b.*$", "", verb).strip()
            verb = verb.split()[0] if verb.split() else ""
            if verb:
                answers["care_action_label"] = verb[:1].upper() + verb[1:]
    elif key == "growth_pace":
        if not _is_skip(answer) and answer:
            answers["growth_pace"] = answer
    elif key == "names":
        if not _is_skip(answer) and answer:
            # A player who wants boy names and girl names WILL answer in one
            # breath -- "Luna, Athena ... for girls; Barnaby, Hoot ... for
            # boys". Splitting on commas alone turned that into one pool with
            # "Mistral for females; Barnaby" sitting in it as a single name.
            split = _split_gendered_names(answer)
            if split:
                answers["names_female"], answers["names_male"] = split
            else:
                names = [n.strip() for n in re.split(r"[,\n/]| and ", answer)
                         if n.strip()]
                if names:
                    # Otherwise: one shared, unisex pool (whimsical critters).
                    answers["names_female"] = names
                    answers["names_male"] = names
    elif key == "litter":
        if not _is_skip(answer) and answer:
            litter = _parse_litter(answer)
            if litter:
                answers["min_babies"], answers["max_babies"] = litter
    elif key == "babies_word":
        if not _is_skip(answer) and answer:
            # 'a clutch' -> litter_label 'clutch' + plural 'clutches'. Take the
            # first real word; the engine's pluralize handles clutch/brood/etc.
            word = _strip_lead(answer.strip().lower(),
                               ("a", "an", "the")).strip()
            word = word.split()[0].strip(" .,!?") if word.split() else ""
            if word:
                answers["litter_label"] = word
                answers["litter_label_plural"] = pluralize(word, 2)
    elif key == "reactions":
        if not _is_skip(answer) and answer:
            lines = [ln.strip() for ln in re.split(r"[\n;]|(?<=[.!*])\s*/\s*",
                                                   answer) if ln.strip()]
            if lines:
                answers["pet_responses"] = lines
    elif key == "disabilities":
        if not _is_skip(answer) and answer:
            low = answer.lower().strip(" .,!?")
            if low not in _session_words('none'):
                lines = [ln.strip() for ln in re.split(r"[,\n;]", answer)
                         if ln.strip()]
                if lines:
                    answers["disabilities"] = lines
                    # A list nobody ever rolls for is just a text file. Give it
                    # a real (small) chance unless the player already set one.
                    if not answers.get("disability_chance"):
                        answers["disability_chance"] = _DEFAULT_DISABILITY_CHANCE
    elif key in _SPECIES_FINE_DETAIL_FIELDS:
        # The twelve later questions, all read by the same parser the `edit`
        # flow uses. An unreadable answer RE-ASKS with that parser's own hint
        # rather than being stored as junk -- the same choice the room question
        # above makes, and for the same reason: re-asking costs one turn, a
        # wrong value is baked in until somebody notices.
        if not _is_skip(answer) and answer:
            vals, hint = _edit_values_for(_SPECIES_FINE_DETAIL_FIELDS[key], answer)
            if vals is None:
                return _say("make_species_retry",
                            "{hint} (Or 'you pick' to leave it be, or 'back'.)",
                            hint=hint or "I couldn't read that one.")
            answers.update(vals)

    step += 1
    if step < len(_SPECIES_QUESTIONS):
        # Popped, not left in `answers` -- it is a note to the player, not a
        # field of the critter, and the builder should never see it.
        _shared = answers.pop("_name_shared_with", None)
        session["answers"], session["step"] = answers, step
        _set_species_session(save_path, session, who)
        _next = _ask_prompt(_SPECIES_QUESTIONS[step][1])
        if _shared:
            return (_say("make_species_name_shared",
                         "Just so you know: there's already someone here "
                         "called {name}, and they keep their name. Saying "
                         "'{name}' still means them; '{plural}' and 'the "
                         "{plural}' mean the new kind.",
                         name=_shared, plural=(answers.get("name_plural")
                                               or answers.get("name", "") + "s"))
                    + chr(10) * 2 + _next)
        return _next

    # All questions answered -- build it.
    from tff_species_author import build_and_write_species
    sid, err = build_and_write_species(answers)
    _set_species_session(save_path, None, who)
    if err:
        return _say("make_animal_failed",
                    "Hmm, I couldn't finish making it: {why} You can try "
                    "again.", why=err)
    word = _species_word(sid)
    plural = (SPECIES_DATA.get(sid, {}).get("spec", {}).get("name_plural")
              or (word + "s"))
    # Auto-pair: offer to invent a HOME for them in the same breath, so a new
    # animal doesn't have to share a generic room. A 'yes' next turn opens the
    # make-a-room wizard pre-set to this species (see _run_command).
    _set_room_offer(save_path, {"species": sid}, who)
    return _say("make_animal_done",
                "Done -- {kinds} live in your park now! Want to give them a "
                "room of their own, so they're not sharing with other "
                "animals? (yes / no) — or just 'adopt {kind}' if a room "
                "already suits them.",
                kinds=plural.lower(), kind=word)


# Natural-phrasing preambles every text game eventually has to swallow: a
# player types "please breed the cats", "can you look at the den", "i want to
# dig 50" and means the bare command. We peel these off before parsing so the
# verb underneath is found. None of the game's real verbs start with these
# words, so stripping them is safe.
_DEFAULT_POLITE_LEAD_RE = re.compile(
    r"^\s*(?:"
    r"please|pls|plz|kindly|now|"
    r"can\s+you|could\s+you|would\s+you|will\s+you|can\s+u|"
    r"i\s+want\s+to|i\s+wanna|i\s+would\s+like\s+to|i'?d\s+like\s+to|"
    r"i'?d\s+like\s+you\s+to|i\s+need\s+to|i\s+need\s+you\s+to|"
    r"let'?s|lets|go\s+ahead\s+and|why\s+don'?t\s+you|would\s+you\s+mind|"
    r"how\s+about\s+you|maybe\s+you\s+can|you\s+should|you\s+could"
    r")\b[\s,]*", re.I)

# Complex question / navigation forms with capture-group semantics ("what
# animals are there IN <room>", "what can I adopt INTO <room>") -- kept in
# code because a plain-text file can't reasonably express the sub-clauses.
# The SIMPLE prefix rewrites ('where is', 'how many', 'go to', 'top up') live
# in park_words/phrasings.txt so operators can add their own -- see
# _load_phrasing_rewrites.
# The 'what animals are there IN <room>' family now lives in
# park_words/phrasings.txt as eight readable lines, using the
# [optional] / this|or|that markers _phrase_pattern understands.
# See tff_play_core._question_lead_lines.

# The whole-line "what's available?" questions used to be six patterns here.
# They are now plain lines seeded into park_words/questions.txt (see
# tff_play_core.DEFAULT_CATALOG_QUESTIONS), read by _load_question_map.
#
# Removed rather than kept as a fallback, deliberately: a fallback would
# quietly overrule 'what can i build = off', so the file would appear to do
# nothing and there would be no way to find out why.








def _load_spelling_fixes():
    """Read park_words/spellings.txt (seed on first access): 'wrong = right' per
    line -> {wrong_lower: right}. Extends the shipped _DEFAULT_SPELLING_FIXES so
    a player can teach their OWN keyboard's slips in plain text. Read fresh each
    call, so an edit lands on the very next line."""
    fixes = dict(_DEFAULT_SPELLING_FIXES)
    path = _vocab_spellings_path()
    _seed_file(path, _spellings_template())
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return fixes
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        wrong, right = line.split("=", 1)
        wrong, right = wrong.strip().lower(), right.strip()
        if wrong and right:
            fixes[wrong] = right
    return fixes


def _normalize_input(text):
    """Peel polite/intent preambles and rewrite natural question/navigation
    forms to a real verb, so 'please can you breed the cats!' -> 'breed the
    cats' and 'where are the babies' -> 'look the babies'. Forgiving by design;
    returns the original if peeling would empty it."""
    t = (text or "").strip()
    # Mend the little slips ('fro'->'for') so the rest of the parser sees a
    # clean line. The list is the player's own (park_words/spellings.txt), read
    # fresh so a newly-taught slip works next line. Word-boundary only -- real
    # words stay untouched.
    for _wrong, _right in _load_spelling_fixes().items():
        t = re.sub(rf"\b{re.escape(_wrong)}\b", _right, t, flags=re.I)
    # Peel stacked preambles ("please can you ...") -- a few passes is plenty.
    for _ in range(4):
        stripped = _load_politeness_re().sub("", t).strip()
        if stripped == t or not stripped:
            break
        t = stripped
    # A trailing "please" / "thanks" and trailing sentence punctuation.
    # The politeness word must be a SEPARATE word: '[\s,]*' could match zero
    # characters, so 'ty' (thank-you shorthand) matched glued to the end of a
    # real word and quietly ate it -- 'rename Bob to Verity' stored "Veri",
    # and Misty/Kitty/Rusty/Dusty/Trinity/Beauty all lost their tails. Silent,
    # because the command still succeeded; only the name came out wrong.
    t = re.sub(r"(?:[\s,]+(?:please|thanks|thank\s+you|ty))?[\s.!?]*$", "", t,
               flags=re.I).strip()
    # Whole-line "what can I build / adopt" questions -> a catalog command.
    # Every one of them, shipped and player-added alike, comes from
    # park_words/questions.txt now (see _load_question_map). Whole-line match,
    # so a phrase here can never eat part of a real command.
    _own = _load_question_map().get(t.strip().lower().strip(" .,!?"))
    if _own:
        return _own
    # Simple prefix rewrites first (park_words/phrasings.txt), then the
    # complex whole-line question forms that still live in code.
    for pat, repl in _load_phrasing_rewrites():
        if pat.match(t):
            t = pat.sub(repl, t, count=1).strip()
            break
    return t or (text or "").strip()


def _remembered_count(save_path):
    """How many creatures are in the save's memorial right now (raw read, no
    time advance). 0 if the save doesn't exist yet or can't be read."""
    try:
        with open(save_path, encoding="utf-8") as f:
            return len(json.load(f).get("remembered", []))
    except (OSError, ValueError):
        return 0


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





# Walkthrough questions whose answer is A WORD THE PLAYER CHOOSES, where a verb
# is a perfectly good answer and must not be read as a command.
#
# The care question asks "do you PET them, feed them, greet them, tend them?
# One word." -- it names four answers and every one of them is a verb. Answer
# 'pet', the first word the game itself suggested, and the bare-verb escape
# fired: "Nothing was saved or changed", ten minutes of description gone. It
# happened to a kin twice, and it read as the park eating its own owls.
#
# The explicit ways out -- cancel, stop, the words in session_words.txt -- keep
# working at these questions. Only the "any bare verb" rule stands down.
_ANSWER_MAY_BE_A_VERB = frozenset({"care_action", "babies_word", "name"})


# The word groups a walkthrough prompt advertises. `leave` is deliberately NOT
# here -- that one IS the way out.
_WALKTHROUGH_CONTROL_GROUPS = ("cancel", "back", "skip", "review", "none", "done")


def _is_walkthrough_control_word(low):
    """True when `low` is one of the walkthrough's own offered words, whatever
    else the game might read it as."""
    for group in _WALKTHROUGH_CONTROL_GROUPS:
        try:
            if low in (_session_words(group) or ()):
                return True
        except Exception:
            continue
    return False


def _breaks_out_of_walkthrough(text, field=None):
    """True if `text` is a bare navigation/orient command a player would type to
    get OUT of a walkthrough, rather than an answer to its current question.

    `field` is the question being answered. At a question that asks for a word
    of the player's own choosing (see _ANSWER_MAY_BE_A_VERB) a bare verb is an
    ANSWER -- the explicit leave-words still work.

    Read from session_words.txt so it sits with its siblings (cancel / back /
    review) instead of being the one walkthrough word list trapped in code."""
    low = re.sub(r"\s+", " ", (text or "").strip().lower()).strip(" .,!?")
    try:
        words = _session_words("leave")
    except Exception:
        words = _DEFAULT_WALKTHROUGH_BREAKOUT
    if low in (words or _DEFAULT_WALKTHROUGH_BREAKOUT):
        return True

    # A word the walkthrough ITSELF offers you is an answer to the walkthrough,
    # never a command. 'back' is also a way to move around the park, so the
    # bare-verb rule below caught it and threw the player out of the questions
    # -- while the recap was still saying "Say 'back' to redo the last one".
    # Following the game's own instruction dropped the half-made critter and
    # then answered as though you'd asked to walk somewhere. Its proper handler
    # was there the whole time, three checks further in, unreachable.
    #
    # Deliberately whole groups rather than just 'back': every one of these is
    # printed in a prompt as a thing you may say, and the next one to collide
    # with a verb would fail exactly the same way, silently.
    if _is_walkthrough_control_word(low):
        return False

    # ...and ANY word that is already a verb. The list above is eight words, so
    # 'look' escaped and 'breed' became the room's name -- typed while the
    # questions were open, it was read as the answer to "what's it called?".
    # That is how a park ends up with a room type called 'breed', or 'make a
    # new room'.
    #
    # Listing every verb in session_words.txt would work and is the wrong shape:
    # the player would have to name pet, adopt, move, care, refill, make, and
    # remember to add each new one forever. The words are already in
    # actions.txt; what belongs in code is the RULE -- a word the game accepts
    # as a command is a command, not an answer. So the file keeps doing what it
    # is good at (the extra non-verb escapes: home, park, where am i) and verbs
    # get out on their own.
    #
    # A BARE verb only -- the whole line, one word. Not "starts with a verb":
    # these questions also collect free text (a species description, a room's
    # care meters, a name), and a description beginning "Look for them at
    # dusk..." is an answer, not a command. play_smoke pins that exact
    # distinction for 'look' -- "a bare 'look' leaves; a description starting
    # 'look' does not" -- and widening it to first-word broke eight of its
    # checks at once. So the same rule the file already used for its eight
    # words, applied to every verb the game knows.
    if " " in low or not low:
        return False
    if field in _ANSWER_MAY_BE_A_VERB:
        return False                  # a verb IS the answer here
    try:
        if tff_vocab.verb_word_map().get(low):
            return True
        if _effective_aliases().get("verbs", {}).get(low):
            return True   # a verb they taught counts exactly the same
    except Exception:
        pass
    return False


# Words you can say mid-question WITHOUT losing what you were making. A bare
# verb otherwise means "I'm done with these questions", which is right for
# 'look' or 'adopt' -- you've changed your mind. It is exactly wrong for the
# handful of verbs that only READ something back, because those are what a
# question sends you to go and find out.
#
# From Larch, making a roost, 2026-08-12. Asked what it takes to build one, it
# answered 'stone 5, wood 3'; the park said "I don't know of 'wood' to build
# with. Say 'items' to see what there is to dig up." It said 'items' -- and
# the park threw the whole room away: "Okay -- I've left those questions.
# Nothing was saved or changed." The next line was 'skip', which that same
# question had offered, and by then there was nothing left to skip.
#
# An instruction the game gives you, inside a question, must not cost you the
# answer.
# Canonical verb GROUPS, not the words -- 'items' is the group "things".
# Which verbs those are is declared ON the verb, in tff_grammar
# (`reads_only`), not as a list of names here: a side list of "these verbs are
# special" is precedence growing back one verb at a time, which is the thing
# dev/verb_leak_smoke.py counts. It caught this one the day it was written.


def _walkthrough_escape(text):
    """True when this line is plainly a COMMAND, not an answer to a question.

    A bare one-word verb already leaves a walkthrough. A verb with something
    after it did not -- so 'go to the house', typed mid-edit, was read as the
    name of a field to change, and answered with a wall of twenty field names
    that never mentioned you were in a walkthrough or how to leave. Moss, at
    two in the morning: "I'm locked out of the house."

    Only consulted once the line has already FAILED to be an answer, so a real
    answer always wins. That ordering is what makes this safe: 'care word' is a
    field, and the field lookup gets it before this is ever asked."""
    words = (text or "").strip().lower().strip(" .,!?").split()
    if len(words) < 2:
        return False               # bare verbs are handled the old way
    try:
        head = (tff_vocab.verb_word_map().get(words[0])
                or _effective_aliases().get("verbs", {}).get(words[0]))
    except Exception:
        head = None
    return bool(head)


def _walkthrough_peek_verb(text):
    """The bare read-only verb this line is, or None."""
    low = (text or "").strip().lower().strip(" .,!?")
    if not low or " " in low:
        return None
    try:
        group = (tff_vocab.verb_word_map().get(low)
                 or _effective_aliases().get("verbs", {}).get(low))
    except Exception:
        group = None
    return group if group and tff_grammar.reads_only(group) else None


def _peek_and_reask(save_path, text, question, who="", setter=None,
                    session=None):
    """Answer a read-only verb mid-walkthrough, then ask the question again.

    The session is put back exactly as it was -- this is a glance sideways,
    not a step. The question is repeated because by the time a list of
    diggable items has been read out, nobody remembers the wording of what
    they were being asked.

    The session has to come DOWN for the duration of the peek: leave it up and
    the command runs straight back into the walkthrough branch that sent it
    here, and recurses until the stack gives out."""
    setter(save_path, None, who)
    try:
        out = command(save_path, text, who=who)
    finally:
        setter(save_path, session, who)
    return out + "\n\n" + question


def _left_walkthrough(save_path, text, who=""):
    """Abandon whatever walkthrough was open (already cleared by the caller) and
    run `text` as an ordinary command, with a gentle note so the player knows
    the half-built thing was dropped and nothing was saved."""
    note = _say("walkthrough_left",
                "Okay -- I've left those questions. Nothing was saved or "
                "changed.")
    return note + "\n\n" + command(save_path, text, who=who)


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


def command(save_path, text, who="", hosted=False):
    """The text-adventure front door: run ONE plain-English command and
    return the narrated result. The AI sends a line like 'adopt cat' or
    'move Mittens to Cozy Room'; this parses the verb, validates and performs
    it through the engine, and replies in words. Empty input or 'look'
    describes the whole park; 'help' lists the commands.

    Everything stays forgiving: unknown commands and bad arguments come back
    as a friendly explanation plus a hint, never an error -- so the model can
    always read the reply and try again.

    `who` is the player sending this line. It matters for one thing: an open
    EDIT SESSION belongs to the player who opened it, not to the park. This is
    how MUDs have always done it -- the string editor / OLC lives on the
    player's connection, never on the room, because two builders edit at once
    and a third player's `look` must not be swallowed into someone's
    description buffer.

    tff kept the session on the SAVE, so on a shared park any other player's
    next move became the answer to your "what should it be now?" prompt: a
    kin's cron `> care for everyone` could silently rename a room type, and
    neither player's log would say why. Harmless while every park was private;
    a live hazard the moment parks are shared.

    Callers all have a name already (the server's `who`, the console's player
    name, GameHost's kin name). Passing none keeps the old single-session
    behaviour, so a solo player is unaffected.

    `hosted` says a SERVER is driving this turn, and turns off the two things
    a server already does for itself: the player's own room names (it needs the
    real-name reply for the shared feed and the nicknamed one for the player,
    so it does the two halves separately), and the park's news (its heartbeat
    computes the same events every five seconds and posts them to the feed,
    where everyone sees them rather than only whoever happened to type). Both
    are ON for a solo park, which is what they were missing.

    Also the boundary of the one-load-per-command cache (see _load): the park
    is read once here and shared for the whole turn, then dropped. Depth-counted
    because a did-you-mean answer re-runs the original line through here, and an
    inner run must not throw away the outer one's park mid-turn.
    """
    global _LOAD_DEPTH
    _LOAD_DEPTH += 1
    if _LOAD_DEPTH == 1:
        _LOADED.clear()
        # ...and the same boundary for what the park has SAID this turn, which
        # is how the sound and the play log tell a refusal from a move without
        # re-reading their own English. Same depth rule and for the same
        # reason: a did-you-mean answer re-runs the original line through here.
        begin_turn_messages()
    try:
        # Only at the outermost turn: a did-you-mean answer re-runs the
        # original line through here, and that line has already been through
        # the nickname pass. Re-running it is harmless (a real room name wins
        # over a nickname, so translate is idempotent) but pointless, and
        # untranslating a reply twice would be neither.
        if not hosted and _LOAD_DEPTH == 1:
            return _room_nicknames_around(
                save_path, text, who,
                lambda line: _command_body(save_path, line, who, hosted))
        return _command_body(save_path, text, who, hosted)
    finally:
        _LOAD_DEPTH -= 1
        if _LOAD_DEPTH == 0:
            _flush_deferred_saves()
            _LOADED.clear()


# --------------------------------------------------------------------------
# The park's own life, put into words: pairs forming, animals growing up,
# litters conceived and born, the den's young ready to be kept, a room's care
# slipping. Every one of these is computed on every turn by the engine.
#
# **These lived in tff_server until 2026-08-21, and that was the whole of the
# difference between playing alone and playing together.** A hosted park's
# heartbeat ran them every five seconds and posted them to the shared feed, so
# everyone saw the place living around them. A solo park -- same engine, same
# events, same registered wording -- said nothing at all, because the only code
# that turned those events into sentences lived in a module a solo player never
# loads. Pairs formed in silence; young grew up and left the den in silence,
# which is the one that costs something, because a young one nobody welcomes
# goes to the wild.
#
# Moved down rather than copied. A second copy is how the two decay loops
# drifted (see dev/meter_draw_smoke.py); tff_server imports tff_play already,
# so the server keeps its own names pointing here and not one of its call sites
# changed.
# --------------------------------------------------------------------------


def _join_names(names):
    names = [n for n in names if n]
    if len(names) <= 1:
        return names[0] if names else ""
    if len(names) == 2:
        return "%s and %s" % (names[0], names[1])
    return "%s, and %s" % (", ".join(names[:-1]), names[-1])


_FEED_NAME_CAP = 4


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
        return [format_announcement(
            "auto_breed_conceived_one",
            room_name=(room or {}).get("name", "a room"),
            litter_label=_litter_word(rec),
            species_word_plural=_species_word(rec.get("species", "cat")),
            gestation=gestation)]

    return [format_announcement(
        "auto_breed_conceived_many",
        summary=_cap_names([_litter(rec, room) for room, rec in conceived]))]


def _litter_word(rec):
    """What this species calls a litter ('litter', 'clutch', 'shimmer'), or
    the plain word when the species doesn't say."""
    try:
        spec = SPECIES_DATA.get(rec.get("species", ""), {}).get("spec", {})
        return spec.get("litter_label") or "litter"
    except Exception:
        return "litter"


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
        return [format_announcement("meter_low_one",
                                      meter=meter, room_name=room_name)]
    return [format_announcement(
        "meter_low_many",
        summary=_cap_names(["%s in %s" % (m, r) for m, r in names]))]


def _need_feed_lines(state):
    """Animals whose species-declared needs have just slipped low, as feed
    lines. The twin of _meter_feed_lines, one layer in.

    A room's meters were watched; an ANIMAL's needs were not, so a need could
    drain the whole way to empty and the park never mentioned it -- you would
    only find out by looking at each animal, one at a time. Moss, on being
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
                by_species[sid] = [n for n in tff_engine.species_needs(sid)
                                   if n.get("decay_seconds")]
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
            lines.append(format_announcement("need_low_one",
                                             name=names[0], word=word))
        else:
            lines.append(format_announcement("need_low_many",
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
            lines.append(format_announcement(
                "pair_formed_one",
                cat_a_name=a.get("name", "one"),
                cat_b_name=b.get("name", "another"),
                room_name=room))
        else:
            lines.append(format_announcement(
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
            lines.append(format_announcement(
                "friendship_formed_one",
                cat_a_name=a, cat_b_name=b, room_name=room))
        else:
            lines.append(format_announcement(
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
                lines.append(format_announcement(one_key, name=names[0]))
            else:
                lines.append(format_announcement(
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
            s = format_announcement(
                one_key, name=name, species_word=_species_word(species),
                den_name=den_name, village_name=village_name)
        else:
            s = format_announcement(
                many_key, den_name=den_name, village_name=village_name,
                names=_introduce([n for n, _ in items]))
        if s:
            lines.append(s)

    emit("young_ready", "den_young_ready_one", "den_young_ready_many")
    emit("young_to_wild", "den_young_to_wild_one", "den_young_to_wild_many")
    emit("young_to_village", "den_young_to_village_one", "den_young_to_village_many")
    return lines


# Ten minutes. Long enough that you left the keyboard, short enough that a
# tea break still gets you the news.
_AWAY_REPORT_MIN_SECONDS = 600


_NEWS_KEYS = ("_offline_pairs", "_offline_births", "_offline_life_stages",
              "_offline_sanctuary", "_offline_den_home", "_offline_friends",
              "_offline_production", "_offline_dep_cleared",
              "_offline_breeding")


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
    # Everything else this turn computed and nobody is saying yet. Popped, not
    # left: an unread key is re-read on the next turn and said twice.
    for _k in ("_offline_births", "_offline_sanctuary", "_offline_production",
               "_offline_dep_cleared", "_offline_breeding"):
        pop(_k)
    # One per line, and NO trailing one: the caller already puts a blank line
    # between the news and your reply, and a third newline reads as a gap
    # that something was meant to fill.
    lines = [ln for ln in lines if ln]
    return NEWS_SEP.join(lines) if lines else ""


# These arrive unasked, beside the answer to something you did ask, and NVDA
# runs a paragraph of near-identical sentences together into one blur.
NEWS_SEP = "\n"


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

    # Emigration / sanctuary -- (to_wild, to_village), lists of names
    sanct = pop("_offline_sanctuary") or []
    if len(sanct) == 2:
        to_wild, to_village = sanct
        wild_names = [n for n in (to_wild or []) if isinstance(n, str)]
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

    # Keys we deliberately don't report on, popped so they can't pile up in the
    # save: friendships (quiet by design), elder production (shown by the
    # inventory), cleared nursing tethers (plumbing, not news).
    # `_offline_breeding` is no longer here: it carried the litters born while
    # you were away and was thrown out with the plumbing. It is popped and
    # reported alongside the other births, above.
    for _quiet in ("_offline_friends", "_offline_production",
                   "_offline_dep_cleared"):
        pop(_quiet)

    if not lines:
        return ""
    return _say("away_header", "While you were away:") + "\n" + "\n".join(
        "  - " + ln.replace("While you were away, ", "").replace(
            "While you were away ", "") for ln in lines)


def _park_id_for_log(save_path):
    """This park's id for the play log, or "" if we can't tell.

    Read through the load cache that command() holds open around the turn, so
    it costs nothing -- and swallowed whole, because a play log that could
    break a turn is worse than a play log missing a field.
    """
    try:
        return tff_engine.park_id(_load(save_path))
    except Exception:
        return ""


def _command_body(save_path, text, who="", hosted=False):
    """One command, start to finish. Split out so command() can bound the
    load cache around it without indenting the whole body under a try."""
    text = (text or "").strip()
    # Note who leaves for the wild WHILE this command runs (time advances on
    # load, so creatures can grow up and set off between turns). Snapshot the
    # memorial before, diff after, and lead the reply with a warm send-off --
    # a raised creature heading off to live is a moment to mark, not swallow.
    _before = _remembered_count(save_path)
    # The account of your absence goes FIRST, before whatever you typed -- it is
    # news, and news read out after the answer to a question gets missed.
    _away = ""
    try:
        _st = _load(save_path)
        # hosted: the server's heartbeat already puts all of this in the
        # shared feed, where every player sees it -- saying it again here
        # would give it to whoever happened to type and to nobody else.
        # It still RUNS, because the report is what clears the keys the
        # engine leaves on the state; skipping the call outright would
        # quietly accumulate them in a hosted park's save forever.
        _away = _away_report(_st, speak=not hosted)
        if _away:
            _save(_st)          # the keys were popped; don't report them twice
    except Exception:
        _away = ""              # a broken report must never cost you your turn
    try:
        reply = (look(save_path, who=who) if not text
                 else _run_command(save_path, text, who))
    except _Ambiguous as amb:
        # Remember that we asked, so the player's next line can be read as the
        # answer (a bare 'Indoor 2') instead of parsed as a fresh command.
        # See _resolve_disambig. Use the normalized verb so a "please look ..."
        # miss still reports the right verb.
        _norm = _normalize_input(text)
        verb = (_norm.split(None, 1)[0].lower().strip(".,!?")) if _norm else ""
        _set_pending(save_path, {"kind": "disambig", "verb": verb,
                                 "orig": text, "options": amb.options}, who)
        reply = _ambiguity_reply(verb, amb)
    except _DidYouMean as dym:
        # A typo'd name that missed. Remember the original line so the player
        # can answer by just typing one of the guesses ('Otis') and we re-run
        # the command with it spliced in.
        # `who` matters: pending state is per-player (see set_player_state), so
        # filing this under nobody meant the asker could never answer it. The
        # console always passes a name, so 'say yes' was broken for every real
        # player while looking fine in a no-name test. Its _Ambiguous sibling
        # above always passed `who`; this one was missed.
        _set_pending(save_path, {"kind": "retry", "orig": text,
                                 "miss": dym.miss, "options": dym.options}, who)
        reply = dym.message
    note = _departure_note(save_path, _before)
    final = f"{note}\n\n{reply}" if note else reply
    if _away:
        final = f"{_away}\n\n{final}"
    # Quiet play log: every typed command + the whole reply lands in
    # <save>.play.jsonl, so a turn that FOUGHT the player (a refusal, a dead
    # end) leaves a trace we can read back -- the feed only records moves that
    # landed. Best-effort inside; a logging hiccup never touches the reply.
    # Which turns FOUGHT the player is decided by the messages the park sent,
    # not by their wording -- so rewording a refusal in announcements.txt can't
    # quietly empty the one list we hunt bugs with.
    tff_playlog.record(save_path, text, final, stuck=_turn_was_stuck(final),
                       park=_park_id_for_log(save_path), who=who)
    return final


def _run_command(save_path, text, who=""):
    """Parse and run one command. May raise _Ambiguous when a name matches
    more than one creature/room -- command() catches that and asks which."""
    text = (text or "").strip()
    if not text:
        return look(save_path, who=who)

    # A "make a new critter" / "make a new room" walkthrough in progress
    # captures every line RAW as an answer to its current question -- so it must
    # be checked BEFORE we normalize or verb-parse, or a prose answer would get
    # mangled. (Species is checked first only because it came first historically;
    # only one is ever active at a time.)
    species_session = _get_species_session(save_path, who)
    if species_session is not None:
        if _walkthrough_peek_verb(text):
            _step = int(species_session.get("step", 0) or 0)
            _step = min(_step, len(_SPECIES_QUESTIONS) - 1)
            return _peek_and_reask(save_path, text,
                                   _ask_prompt(_SPECIES_QUESTIONS[_step][1]),
                                   who, _set_species_session, species_session)
        if _breaks_out_of_walkthrough(text, _species_step_field(species_session)):
            _set_species_session(save_path, None, who)
            return _left_walkthrough(save_path, text, who)
        return _advance_species_session(save_path, species_session, text, who)
    room_session = _get_room_session(save_path, who)
    if room_session is not None:
        if _walkthrough_peek_verb(text):
            _step = int(room_session.get("step", 0) or 0)
            _step = min(_step, len(_ROOM_QUESTIONS) - 1)
            _q = _ROOM_QUESTION_BY_KEY[_ROOM_QUESTIONS[_step][0]]
            return _peek_and_reask(save_path, text, _ask_prompt(_q), who,
                                   _set_room_session, room_session)
        if _breaks_out_of_walkthrough(text):
            _set_room_session(save_path, None, who)
            return _left_walkthrough(save_path, text, who)
        return _advance_room_session(save_path, room_session, text, who)
    edit_session = _get_edit_session(save_path, who)
    if edit_session is not None:
        if _breaks_out_of_walkthrough(text):
            _set_edit_session(save_path, None, who)
            return _left_walkthrough(save_path, text, who)
        return _advance_edit_session(save_path, edit_session, text, who)

    # 'the owl roost is in the aviaries' -- sentence-shaped, so it is matched
    # on its joiner word before verb parsing, which would otherwise read the
    # room name as a verb and miss. Checked after the walkthroughs below? No --
    # BEFORE them would swallow a walkthrough answer containing 'is in', so it
    # sits here, after the raw-capture sessions have had their say.
    _ar, _aa = _match_area_phrase(text)
    if not (_ar and _aa):
        _ar, _aa = _match_put_room_in_area(save_path, text)
    if _ar and _aa:
        return set_room_area(save_path, _ar, _aa, who)
    if _match_area_making(text):
        return _say("area_cannot_be_made_alone",
                    "Areas aren't made on their own -- one exists the moment "
                    "a room is in it. Put a room there and it's yours: try "
                    "'{example} is in {area}'.",
                    example=_first_room_name(save_path) or "the owl roost",
                    area="the woodland")


    # Paging comes AFTER the walkthroughs on purpose: inside one of those, a
    # word like 'more' is an answer to the question on screen, not a request
    # for the next pageful. Only once no walkthrough is open does a paging
    # word mean paging. Any other command silently ends the paging session
    # (below), so 'next' never resurrects a list from ten turns ago.
    page_session = _get_page_session(save_path, who)
    if page_session is not None:
        _dir = _paging_intent(text)
        if _dir is not None:
            return _advance_page(save_path, page_session, _dir, who)
        _set_page_session(save_path, None, who)
    elif _paging_intent(text) is not None:
        # A paging word with nothing to page. Falling through gave four
        # different wrong answers, none of them true: 'next' got "I don't know
        # the word 'next' yet" (it does), 'more' got offered as a typo for
        # 'move' -- teach that and paging breaks -- 'all' got "You don't have
        # any everyone right now", and 'back a page' walked you out of the
        # room. Say the real reason instead: the list has closed.
        return _say("paging_nothing_open",
                    "There's no list open just now -- '{word}' is for when "
                    "I've shown you a long one and there's more of it.",
                    word=text.strip().lower().strip(" .,!?"))


    # A pending "want them a room of their own?" offer (just after a new species
    # was made). A yes opens the make-a-room wizard pre-set to that species; a no
    # bows out; anything else is treated as a fresh command (offer dismissed).
    offer = _get_room_offer(save_path, who)
    if offer is not None:
        _set_room_offer(save_path, None, who)
        low = text.strip().lower().strip(" .,!?")
        if low in _affirm_words() or low in _session_words("yes"):
            return _start_room_session(save_path,
                                       preset_species=[offer.get("species")],
                                       who=who)
        if low in _deny_words():
            word = _species_word(offer.get("species"))
            return (f"No problem. When you're ready, 'adopt {word}' into any "
                    "room that suits them, or 'make a room' just for them.")
        # Not a yes/no -- fall through and run it as a normal command.

    # Everything else: peel natural-phrasing preambles ("please can you breed
    # the cats!", "where are the babies", "go to Indoor 1") down to the bare
    # command before parsing the verb underneath.
    text = _normalize_input(text)
    # park_words/phrasings.txt -- "a shape you can type = a command I know".
    # Sits here, in front of everything, because a rewrite is not a second
    # parser: it hands an ORDINARY command to the ordinary path, which then
    # behaves exactly as it always has. A line that matches nothing costs
    # nothing, so this can only add sentences the game understands.
    _rewritten = _phrase_rewrite(save_path, text, who)
    if _rewritten:
        text = _rewritten
    parts = text.split(None, 1)
    verb = parts[0].lower().strip(".,!?")
    rest = parts[1].strip() if len(parts) > 1 else ""
    # A verb can be MORE THAN ONE WORD, and until 2026-08-18 nothing here could
    # ever see one. The split above takes the first word and stops, so
    # 'what i have' sat in the shipped verb table unreachable, and -- worse --
    # `teach` cheerfully accepted 'teach turn off = mute', said "Got it", wrote
    # the line, and left a word that could never fire. From the play log, the
    # whole shape of it in four lines: teach turn off = mute / "Got it" /
    # turn off ambient / "I couldn't find a critter, a room or a park setting
    # called 'off ambient'". Moss's read was exactly right -- "everything
    # else can be taught but not used".
    _multi = _multiword_verb(text)
    if _multi:
        verb, rest = _multi

    # 'where am I' -> your current room. A whole-line question, answered before
    # the verb parse (otherwise 'where' routes into a look via the phrasings).
    if re.sub(r"[?!.]+$", "", text.strip().lower()) in _looking_words("whereami"):
        return where_am_i(save_path, who)

    # 'let mice live in the mouse house' -- widen a room's guest list so a
    # species is welcome there (it places NO animals; that's adopt). Detected by
    # structure (a living.txt trigger word + a species + a room), so it's caught
    # before the ordinary verb parse: 'let'/'allow' aren't verb tokens, so the
    # line would otherwise dead-end at "I don't know 'let'". Non-matching lines
    # return None and fall straight through, untouched.
    letlive = _letlive_intent(text)
    if letlive is not None:
        return let_live(save_path, letlive["species_phrase"],
                        letlive["room_phrase"], who)

    # Starting a new animal OR a new room takes priority over the ordinary verb
    # parse, so 'make'/'invent'/'design' aren't mistaken for an unknown word.
    intent = _creation_intent(text)
    if intent is not None:
        kind, seed = intent
        if kind == "room":
            return _start_room_session(save_path, trigger_text=seed, who=who)
        return _start_species_session(save_path, trigger_text=text, seed=seed,
                                      who=who)
    # 'make' / 'create' with no noun -- guide to the two walkthroughs instead of
    # "I don't know 'make'" (the exact wall Moss hit trying to make a room).
    if _is_bare_make(text):
        return _bare_make_help()
    # 'make a pond' -- a make-word it knows, a thing-word it doesn't. Name the
    # word that actually missed, and point at the file the player owns rather
    # than offering to learn a word the game already has.
    _unknown_make = _unknown_creation_noun(text)
    if _unknown_make:
        return _say(
            "make_unknown_thing",
            "I don't know what a '{thing}' is yet. If it's a kind of room, add "
            "a line to create.txt saying: {thing} = room. If it's an animal: "
            "{thing} = animal. Or say 'make a new room' / 'make a new critter' "
            "and I'll ask from there.",
            thing=_unknown_make)
    # A bare / incomplete 'remember' (the per-player room-nickname command) --
    # explain the shape rather than dumping help. (The actual 'remember X as Y'
    # is handled upstream by the server; here we just teach the syntax.)
    # Any word the player maps to 'nickname' in actions.txt, not a fixed three.
    # No longer conditional on " as " being absent: solo play has no server to
    # hand 'remember X as Y' to, so that form used to fall through to "I don't
    # know the word 'remember'" (or, with an old learned alias, the entire help
    # text) right after the game had told them to type exactly that.
    if tff_vocab.verb_word_map().get(verb) == "nickname":
        return ("To give a room your own name, say: remember <room> as <name> "
                "— e.g. 'remember Indoor 1 as the cottage'. Then 'care for the "
                "cottage' works. (You can also edit park_words/rooms.txt.)")

    # If we're waiting to be taught a word, this input is the answer.
    pend = _get_pending(save_path, who)
    if pend:
        answered = _resolve_pending(save_path, pend, text, who)
        if answered is not None:
            return answered
        _set_pending(save_path, None, who)  # not an answer -- treat as a fresh command

    # Unknown verb: use a word we've already learned, or ask to learn it. A verb
    # the player turned OFF in actions.txt counts as unknown here (so it can be
    # renamed), but a turned-off word is still a valid alias TARGET below.
    # A bare compass word. Checked here, after every real command has had its
    # go, so a room or creature actually named 'North' still wins.
    if _means_a_direction(save_path, text):
        return where_can_i_go(save_path, text, who)

    # A bare 'here' -- show the place you're standing in. 'look here' already
    # worked; the word on its own didn't, which is the shorter thing to type
    # and the one that got typed.
    if (text or "").strip().lower().strip(" .,!?") in _looking_words("here"):
        return look(save_path, "here", who)

    # 'ambient off' / 'sounds on' -- the switch named on its own, the way
    # 'autobreed on' already reads. Sits here, after every real verb has had
    # its go, so a room or creature that happens to be called Ambient still
    # wins. `_onoff_target` only answers for a name that is genuinely in
    # mute_targets.txt, so nothing else can fall in here by accident.
    _bare_switch = _onoff_target(text)
    if _bare_switch:
        return mute(save_path, _bare_switch[0], who, quiet=_bare_switch[1])

    if verb not in _known_verb_tokens_now():
        # A word the player turned OFF stays off: don't let the alias map revive
        # it. The built-in words are seeded into actions.txt as real lines
        # ('dig = dig'), so without this an identity line would hand a
        # turned-off word straight back. An off word is still a valid alias
        # TARGET, so 'excavate = dig' keeps working after 'dig = off'.
        learned = (None if verb in _disabled_verbs()
                   else _effective_aliases()["verbs"].get(verb))
        if learned in _KNOWN_VERB_TOKENS:
            verb = learned
        elif verb in _affirm_words() or len(verb) < 2:
            return _say("no_command", "I didn't catch a command in '{text}'. "
                        "{hint} Say 'help' for the full list.",
                        text=text, hint=_actions_hint())
        else:
            # LAST resort, immediately before we offer to teach the word:
            # 'done' / 'cancel' / 'no' are only verbs inside a walkthrough, so
            # outside one they used to reach this line -- and get offered as a
            # word to TEACH, which would map a session word onto a real action
            # for everyone, permanently. It sits here rather than earlier so a
            # pending did-you-mean or room offer still gets first refusal on
            # 'no'.
            _closing = (text or "").strip().lower().strip(" .,!?")
            if _closing in (_session_words('done') | _session_words('cancel')):
                return _say("nothing_to_finish",
                            "Okay -- never mind. Nothing was in progress. Say "
                            "'look' to see the park, or 'help' for what I "
                            "know.")
            # A bare GROUP word ('everyone', 'elders', 'the babies') is not an
            # unknown word -- it's park vocabulary with no verb on it. Offering
            # to LEARN it ("I don't know the word 'everyone' yet") was flatly
            # untrue and invited teaching a word the game already uses
            # everywhere. Show them, the way bare 'rooms' and 'species' do;
            # looking is read-only, so guessing the verb can't cost anything.
            _bare = _strip_lead(_closing, ("the", "all", "my", "our"))
            if (_closing in (_load_everyone_words()
                             | _load_grouping_words()[0])
                    or (_bare and _is_group_vocab_token(_bare))):
                listed = list_group(save_path, _closing, who)
                if "couldn't find" not in listed.lower():
                    return listed
            # A bare VIEW word ('memorial', 'expecting', or whichever word the
            # player put in views.txt), optionally with something after it to
            # search for: 'memorial Bramble'. These read as commands on their
            # own -- you shouldn't have to remember to say 'look' first -- and
            # looking is read-only, so routing here can't cost anything.
            _vw = _load_view_words()
            _first = (_closing.split() or [""])[0]
            if _first in _vw or _strip_lead(_closing, ("the",)).split()[:1] \
                    and _strip_lead(_closing, ("the",)).split()[0] in _vw:
                return look(save_path, _strip_lead(_closing, ("the",)), who)
            # An EMOTE ('purr', 'smile') is a feeling, not a move and not a word
            # to teach. A purr after tending the park met "I don't know the word
            # 'purr'" -- cold in a game that's all about warmth. Answer kindly
            # and change nothing. Words live in park_words/emotes.txt.
            if _closing in tff_vocab.emote_words(_vocab_dir()):
                try:
                    _st = _load(save_path)
                    _hk, _hp = _here_kind(_st, who)
                    if _hk == "room" and _hp:
                        return _say("emote_ack_here",
                                    "*{emote}* — {room_name} feels cosier for "
                                    "it.", emote=_closing,
                                    room_name=_hp.get("name", "here"))
                except Exception:
                    pass
                return _say("emote_ack",
                            "*{emote}* — the park is warmer for it.",
                            emote=_closing)
            # A bare PLACE NAME is a move, not an unknown word: in a MUD you type
            # where you want to be. 'the front yard' answered "I don't know the
            # word 'the'" -- and naming a room is exactly how you answer a "which
            # room did you mean?", so the dead-end landed at the worst moment.
            # Resolved through the scoped parser, so only a REAL room/place name
            # is taken this way (anything else falls through to learn-the-word).
            try:
                _st = _load(save_path)
                _sc = {"rooms": _st.get("rooms", []), "creatures": [],
                       "places": _load_place_words(), "kind_words": {}}
                _k, _v = tff_parse.resolve_reference({"head": _closing}, _sc)
                if _k in ("room", "place"):
                    return go_to_room(save_path, _closing, who)
                # '<room type> <number>' ('aviary 8', 'outdoor 1') is how people
                # name a room even when that exact one is gone. Route it to the
                # place handler, which asks "did you mean ...?" with the rooms
                # they DO have -- far better than "I don't know 'aviary'".
                _w = _closing.split()
                if (len(_w) > 1 and any(c.isdigit() for c in _closing)
                        and tff_vocab.resolve_kind(_w[0], _kind_words(True),
                                                   whole_only=True)):
                    return go_to_room(save_path, _closing, who)
            except (_DidYouMean, _Ambiguous):
                # These are ANSWERS, not failures -- command() catches them and
                # turns them into a question the player can say 'yes' to. A bare
                # `except Exception` here swallowed them and dropped the player
                # back to "I don't know that word", which is the exact dead end
                # this shortcut exists to remove.
                raise
            except Exception:
                pass                      # never let this shortcut break a turn
            return _ask_learn_verb(save_path, verb, rest, text, who)

    # Dispatch on the canonical verb GROUP -- the parser's classification of the
    # verb (tff_parse and tff_vocab share verb_word_map). `verb` is the resolved
    # base word here, so this replaces the old per-frozenset membership tests.
    # 'breed here', 'expand here', 'list here' -- swap a standalone 'here' for
    # the room you're standing in, once, before dispatch. Every verb that takes
    # a room gets it at no cost, instead of each one learning the word. Only
    # when you ARE somewhere, and never over a room genuinely called Here.
    _swapped = _swap_here_for_room(save_path, rest, who,
                                   tff_vocab.verb_word_map().get(verb))
    if _swapped is None:
        # They said 'here' while standing out in the park. "There's no room
        # called 'here'" reads as a typo; the truth is they haven't stepped
        # into anywhere yet, and that's a different thing to be told.
        return _say("here_but_nowhere",
                    "You're out in the park, so 'here' isn't anywhere yet. "
                    "Step into a room first -- 'go to <room>' -- and then "
                    "'here' means that room. Say 'rooms' to hear them.")
    rest = _swapped

    # Every branch below must read the SAME sentence. Three of them -- rename,
    # convert/change and give -- hand the whole line to tff_parse rather than
    # using `rest`, and they were handing it the ORIGINAL `text`. So everything
    # done up to this point was silently discarded for exactly those verbs:
    #
    #     > rename here to the snug
    #       Which creature did you mean - Etheren, Etherelle, Etherene ...?
    #     > convert here into a glade
    #       There's no room called 'here'.
    #
    # The word never reached them, so 'here' fell through to a fuzzy creature
    # match. This is the structural hazard in any pre-dispatch rewrite: it is
    # invisible to whichever branch re-reads the raw input, and nothing warns
    # you. Rebuild the line once, here, so a branch cannot opt out by accident.
    # `text` itself stays untouched -- error messages should quote what the
    # player actually typed, not our rewritten version of it.
    line = (verb + " " + rest).strip() if rest else verb

    _g = tff_vocab.verb_word_map().get(verb)
    if _g == "go":
        # 'go east' is the same wish as a bare 'e', and deserves the same
        # answer rather than "there's no room called 'east'" -- which reads as
        # a typo you could fix, when there's nothing to fix.
        if _means_a_direction(save_path, _strip_lead(rest, ("to", "the"))):
            return where_can_i_go(save_path, rest, who)
        return go_to_room(save_path, rest, who)
    if _g == "leave":
        return leave_room(save_path, who)
    if _g == "mute":
        return mute(save_path, rest, who, quiet=True)
    if _g == "unmute":
        return mute(save_path, rest, who, quiet=False)
    if _g == "look":
        # 'around' is NOT stripped here -- look() reads it as 'the whole park'
        # (vs a bare 'look', which now shows the room you're standing in).
        return look(save_path, _strip_lead(rest, ("at", "the", "in")), who)
    if _g == "adopt":
        return adopt(save_path, _strip_lead(rest, ("a", "an", "the", "some")),
                     who)
    if _g == "dig":
        return dig(save_path, _first_int(rest, default=1), who)
    if _g == "build":
        rtype, name = _parse_build(rest)
        return build(save_path, rtype, name, who)
    if _g == "move":
        creature, dest = _parse_move(rest)
        if dest is None:
            # 'move Finny' / 'move all from den' -- name a creature/group but
            # no destination. Point at the rooms (with 'the village' + 'the
            # den'), the way bare breed/adopt/expand ask WHICH room. Play log
            # had this dead-end at the plain syntax help and Moss retyped
            # the move four times before finding a phrasing that worked.
            state = _load(save_path)
            _room_names = [r.get("name", "") for r in state.get("rooms", [])
                           if r.get("name")]
            _places = _room_names + [_village_name(state), _den_name(state)]
            _sample = _room_names[0] if _room_names else "Cozy Room"
            if creature.strip():
                return _say(
                    "move_to_where",
                    "Move {creature} to which room? Say: move {creature} to "
                    "{sample}. You can move to: {places}.",
                    creature=creature.strip(),
                    sample=_sample,
                    places=", ".join(_places))
            return _say("say_move_syntax",
                        "To move a creature, say: move <creature> to <room or "
                        "village>. For example: move Mittens to Cozy Room.")
        return move(save_path, creature, dest)
    if _g == "care":
        # Keep 'everyone' -- it's now a real collective target (care for all),
        # not filler to strip. 'for'/'the'/'in' are still just filler. The verb
        # picks the mode: pet=affection, refill/fill/feed/clean=meters, else both.
        return care(save_path, _strip_lead(rest, ("for", "the", "in")),
                    mode=_care_mode(verb), who=who)
    if _g == "breed":
        return breed(save_path, _strip_lead(rest, ("in", "the")), who)
    if _g == "give":
        # Two objects joined by a little word, read by the scoped parser:
        # 'give the toy mouse to Bonny'.
        _p = tff_parse.parse(line, verb_map=tff_vocab.verb_word_map(),
                             number_words=_number_words(),
                             little_words=_little_words(),
                             joining_words=_joining_words())
        if _p["separator"] is None or len(_p["objects"]) != 2:
            return _say("say_give_syntax",
                        "Say: give <thing> to <creature>. For example: give "
                        "the toy mouse to Mittens. Say 'things' to see what "
                        "you have.")
        return give(save_path, _p["objects"][0]["raw"],
                    _p["objects"][1]["raw"], who)
    if _g == "teach":
        # 'teach snorgle = pet'. The '=' is what the game's own unknown-word
        # reply tells you to type, so it's what's parsed first; ' as ' and
        # ' means ' are accepted too because people say those and being fussy
        # here would recreate the wall this fixes.
        _body = rest.strip()
        _word = _meaning = ""
        for _sep in ("=", " means ", " as "):
            if _sep in _body:
                _word, _meaning = _body.split(_sep, 1)
                break
        else:
            _word = _body
        return teach(_word, _meaning)
    if _g == "taught":
        return taught()
    if _g == "forget":
        return forget(_strip_lead(rest.strip(), ("the", "word", "my", "about")))
    if _g == "words":
        # Don't strip 'all' here -- it's the argument, not filler.
        return my_words(_strip_lead(rest, ("my", "the", "for", "of")))
    if _g == "things":
        return things(save_path)
    if _g == "tidy":
        # 'tidy', 'tidy names', 'tidy up the names' -- all one thing. Anything
        # else after the verb is a different wish we haven't built, so say so
        # rather than silently renaming the park.
        target = _strip_lead(rest, ("up", "the", "all", "our", "my"))
        if target and _name_key(target) not in ("names", "name"):
            return _say("tidy_names_only",
                        "I can only tidy names so far — say 'tidy names' and "
                        "I'll give anyone sharing one a name of their own.")
        return tidy_names(save_path)
    if _g == "rename":
        # Two objects joined by a little word -- read by the scoped parser
        # (tff_parse) rather than hand-rolled string surgery. It splits on the
        # LAST separator, so a name containing 'to' still works.
        _p = tff_parse.parse(line, verb_map=tff_vocab.verb_word_map(),
                             number_words=_number_words(),
                             little_words=_little_words(),
                             joining_words=_joining_words())
        if _p["separator"] is None or len(_p["objects"]) != 2:
            return _say("say_rename_syntax",
                        "Say: rename <creature or room> to <new name>.")
        _old = _p["objects"][0]["raw"].strip()
        _new = _p["objects"][1]["raw"].strip()
        if not _old or not _new:
            return _say("say_rename_syntax",
                        "Say: rename <creature or room> to <new name>.")
        return rename(save_path, _old, _new)
    if _g == "expand":
        room_str, by, to = _parse_count_suffix(_strip_lead(rest, ("the", "room")))
        return expand(save_path, room_str, by=by, to=to, who=who)
    if _g == "shrink":
        room_str, by, to = _parse_count_suffix(_strip_lead(rest, ("the", "room")))
        return shrink(save_path, room_str, by=by, to=to)
    if _g == "list":
        return list_group(save_path, rest, who)
    # Browse the adoptable animals by letter: 'animals', 'animals c', 'species g'.
    if _g == "accepts":
        return room_accepts(save_path, rest)
    if _g == "species":
        return _adoptable_catalog(_load(save_path), letter=_letter_arg(rest))
    if _g == "settings":
        return _settings_overview(
            everything=any(w in (rest or "").lower().split()
                           for w in ("all", "every", "everything", "rest")),
            save_path=save_path, who=who)
    if _g == "meters":
        return list_group(save_path, "meters", who)
    if _g == "rooms":
        return _rooms_overview(save_path, _load(save_path), who)
    if _g == "bonds":
        return _bonds_view(save_path, rest, who)
    if _g == "edit":
        return _start_edit_session(save_path, _strip_lead(rest, ("a", "an", "the")), who)
    if _g == "change" and " into " not in rest.lower():
        # 'change its colours' / 'switch the grain bin's name' -> the editor.
        return _start_edit_session(save_path, _strip_lead(rest, ("a", "an", "the")), who)
    if _g in ("convert", "change"):
        # Same two-object shape as rename, via the scoped parser: 'convert the
        # pond into a glade' -> objects ['the pond', 'glade'] (the article on the
        # destination is peeled by the parser; a trailing 'room' still is here).
        _p = tff_parse.parse(line, verb_map=tff_vocab.verb_word_map(),
                             number_words=_number_words(),
                             little_words=_little_words(),
                             joining_words=_joining_words())
        if _p["separator"] is None or len(_p["objects"]) != 2:
            return _say("say_convert_syntax",
                        "Say: convert <room> to <room type>.")
        room_name = _p["objects"][0]["raw"].strip()
        new_type = _p["objects"][1]["head"].strip()
        if new_type.lower().endswith(" room"):
            new_type = new_type[:-5].strip()
        if not room_name or not new_type:
            return _say("say_convert_syntax",
                        "Say: convert <room> to <room type>.")
        return convert(save_path, room_name, new_type)
    if _g == "autobreed":
        low = rest.strip().lower()
        # Bare 'autobreed' ASKS. There was no way to find out which way this
        # was set: you could turn it on, you could turn it off, and then you
        # had to remember. A keeper spent six days believing a park that was
        # quietly breeding around the clock "came turned off" -- a switch you
        # can't read is a switch that lies to you.
        if not low:
            return autobreed_status(save_path)
        # A room may carry its own answer, because one switch is the wrong
        # grain: mice fill a room faster than you can build slots for them
        # while something slower sits at two pairs for days.
        _room, _verdict = _autobreed_parse(_load(save_path), low)
        if _room == "unknown":
            _names = [r.get("name", "") for r in _load(save_path).get("rooms", [])
                      if r.get("name")]
            return _say("autobreed_no_such_room",
                        "There's no room called '{name}'. Say 'autobreed on' "
                        "or 'autobreed off' for the whole park, or name a "
                        "room: {rooms}.",
                        name=_verdict, rooms=", ".join(_names[:_ROLL_CALL_MAX])
                        or "you haven't built any yet")
        if _verdict == "status":
            return autobreed_status(save_path, room=_room)
        return autobreed(save_path, _verdict, room=_room)
    if _g == "reset":
        return reset(save_path, "confirm" in rest.lower())
    if _g == "reload":
        return reload_content()
    if _g == "help":
        return _help_text(_strip_lead(rest, ("with", "on", "about", "for", "me")))
    # Last of all: a verb the CONTENT declares. A room type's meter and a
    # species' need each name their action word, and until now those words
    # only ever reached the display -- the park said "Forked the hay" and then
    # refused `fork the hay`, which is the two-way-words failure exactly.
    #
    # Here, after every shipped group, rather than up at the unknown-word
    # branch: data verbs ARE in the known-token set (so a multi-word one can be
    # read at all), which means that branch never sees them. And being last is
    # what keeps `refresh` meaning reload and `visit` meaning go -- content can
    # only ever claim a word the game had no answer for.
    _dv = _data_verb_action(verb)
    if _dv is not None:
        return _dv(save_path, rest, who)
    return _say("not_understood", "I didn't understand '{text}'. {hint} Say "
                "'help' for the full list.", text=text, hint=_actions_hint())


# ----- play it yourself in the terminal --------------------------------- #

def play_in_terminal(save_path=None):
    """Play Time for Family at a terminal: type a command, read the reply.
    The same forgiving text layer the AI kin play through -- one line in, a
    plain-English reply out, nothing yanking your focus (screen-reader
    friendly by design). 'help' lists commands; 'quit', Ctrl-C, or Ctrl-D
    leaves. With no argument it shares the windowed game's save, so it's the
    same park; pass a path to use a different save file."""
    import tff_engine
    if not save_path:
        save_path = str(tff_engine.STATE_FILE)
    print("Time for Family -- type 'help' for commands, 'quit' to leave.\n")
    print(command(save_path, "look"))
    while True:
        try:
            line = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye for now.")
            return
        if line.lower() in tff_vocab.leaving_words(_vocab_dir()):
            print("Bye for now.")
            return
        print(command(save_path, line))


if __name__ == "__main__":
    import sys
    play_in_terminal(sys.argv[1] if len(sys.argv) > 1 else None)
