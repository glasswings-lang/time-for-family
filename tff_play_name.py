"""Names -- giving one, checking it's free, and tidying up the ones nobody chose.

WHAT KIND OF MARBLE THIS IS
---------------------------
A creature's name and a room's name are the same problem wearing two hats: is
this name taken, is it really a name or did you just say a species, and what
should somebody be called when nobody has chosen for them. `rename`,
`tidy names`, and the machinery underneath both.

Measured at **zero** reaches back up into `tff_play` before it moved -- along
with breeding, the cleanest of the remaining buckets. One helper went DOWN
first because looking wanted it too: `_focus_is_the_room` (does this phrase
NAME that room, and nothing else) is a matching question, so it went to
`tff_play_who` rather than staying here.

THREE RULES IN HERE THAT ARE EASY TO BREAK
------------------------------------------
**A creature answers to their own name, even when it is also a species' name.**
Call a cat "Rabbit" and `pet Rabbit` must reach that cat, not every rabbit in
the park. Guarded by `dev/name_beats_species_smoke.py`.

**A name you invent must never shadow a room the park really has.** Guarded by
`dev/nickname_shadow_smoke.py`.

**A collision check has to be exactly as loose as the matcher it protects.**
Room lookup is article-agnostic -- `cat house` finds `the cat house`, through
`_name_key`. A `_name_taken` compare on raw strings is STRICTER than the
ambiguity it exists to prevent, so it refuses names that would have resolved
perfectly well. If you tighten one, tighten both.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import random
import re

import tff_engine
# The content shelf, bound by NAME -- the SAME dict every module holds, so a
# `reload` that refills it in place is visible here too.
from tff_engine import SPECIES_DATA
from tff_play_core import *          # noqa: F401,F403
from tff_play_turn import _load, _save, _save_later
from tff_play_where import _here_room, _load_place_words, _resolve_place

# tff_aliases is pure (json, re, pathlib -- nothing of ours), so it belongs at
# the top rather than deferred inside rename. It was written inside the
# function back when this lived among the verbs, which reads as dodging a
# cycle that does not exist.
import tff_aliases
from tff_play_who import *           # noqa: F401,F403

_NAME_MAX = 40

# How many rolls to spend looking for a name nobody's wearing before widening
# to the shared common pool. This used to wrap random_creature_name, which
# spends 24 rolls of its OWN inside every call -- so one creature could cost
# 960 minted names, and a species whose pool was already used up paid that
# price in full before admitting it had nothing.
_FRESH_NAME_TRIES = 24


__all__ = [
    "where_the_name_ends", "rename", "tidy_names", "clean_name",
    "_NAME_MAX", "_FRESH_NAME_TRIES",
    "_name_taken", "_reserved_name_keys", "_tidy_sweep", "_fresh_name_for",
    "_pluralize_word", "_rename_in_areas",
]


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
    for c in tff_engine.all_creatures(state):
        if c.get("id") == ignore_id:
            continue
        if _name_key(c.get("name")) == low:
            return _say("rename_creature_name_taken",
                        "There's already someone called {name} here. Pick "
                        "another so commands stay unambiguous.",
                        name=c.get("name"))
    if low in {_name_key(_village_name(state)), _name_key(_den_name(state)),
               *_load_place_words()}:
        return _say("name_is_a_place", "'{name}' is somewhere in the park "
                    "already. Pick something else.", name=name)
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


def _rename_in_areas(old, new):
    """The areas file knows rooms by name, so a renamed one fell out of its
    area without a word."""
    path = _vocab_area_phrasings_path().with_name("areas.txt")
    if path.exists():
        raw = path.read_text(encoding="utf-8")
        path.write_text(re.sub(r"(?mi)^(\s*)%s(\s*=)" % re.escape(old),
                               lambda m: m[1] + new + m[2], raw), encoding="utf-8")


def where_the_name_ends(save_path, old, joiner, new):
    """(the old name, the new one), when a name has little words of its own.

    'rename Marlow to Road to Nowhere' was cut at the last 'to' and made him
    Nowhere; 'call Salt and Pepper Pip' was cut after the first word. Whoever
    is really here settles it, longest name first."""
    state = _load(save_path)
    names = sorted({x.get("name", "") for x in [
        *tff_engine.all_creatures(state), *state.get("rooms", [])]} - {""}, key=len, reverse=True)
    if old.lower() not in {n.lower() for n in names}:
        for line, mid in (("%s %s %s" % (old, joiner, new), " " + joiner),
                          ("%s %s" % (old, new), "")):
            for n in names:
                if line.lower().startswith((n + mid + " ").lower()):
                    return n, line[len(n + mid):].strip()
    return old, new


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
            # rewriting -- the evidence said they'd typed it.
            try:
                _rename_in_areas(old, new_name)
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
        # A near-miss ROOM first, and answerably. `rename grane bin to the
        # seed store` listed "the grain bin" in its own reply and would not
        # offer it, while `go grane bin` asked "did you mean the grain bin?"
        # one line later -- the same typo, two different games. This is the
        # same fault as `autobreed sky`, in the verb the play log shows being
        # retried four times with four spellings.
        #
        # Only reached when NOTHING resolved, so it does not touch the
        # resolution ORDER this verb is careful about (raw_phrase_smoke names
        # rename as deliberately unconverted, because a room the player NAMED
        # must beat a fuzzy creature hit). This is about the reply when there
        # is no winner at all, which is a different question.
        #
        # Creature guesses still come first: _did_you_mean_creature is asked
        # below and wins whenever it has one, because a rename is far more
        # often about an animal.
        msg = _did_you_mean_creature(state, creature)
        if "did you mean" not in (msg or "").lower() and _near_rooms(state, creature):
            return _did_you_mean_room(state, creature)   # raises -> answerable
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
    sharing = sum(1 for c in tff_engine.all_creatures(state)
                  if _name_key(c.get("name")) == _name_key(cat.get("name")))
    old = tff_engine.rename_creature(state, cat["id"], new_name)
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
        "own": {},        # (species, sex) -> the species' own names still free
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

    # A species whose names come from a LIST: work out which ones are still
    # free, once, and take one. It used to guess -- up to 24 random picks from
    # the list, per animal, checking each -- which is the newborn path
    # (_mint_creature_name), where one guess is exactly right. `tidy names`
    # is the one place that runs it hundreds of times in a row, and it
    # inherited the newborn's habit.
    #
    # Two things this fixes, and the second is the one that shows:
    #   * speed -- once a list is nearly used up, almost all 24 guesses per
    #     animal are wasted before it gives up;
    #   * NAMES -- 24 unlucky picks in a row and an animal fell through to the
    #     plain common names while a perfectly good name for its species sat
    #     unused. Working out the list finds it every time there is one, so a
    #     glimmer stays glimmer-ish more often than it used to, not less.
    #
    # Shuffled once, then popped, so a big list isn't handed out alphabetically
    # -- same as the common bag below.
    _spec = SPECIES_DATA.get(species, {})
    if (_spec.get("spec", {}).get("name_generation") or "pool").lower() == "pool":
        _own = sweep.setdefault("own", {}).get((species, sex))
        if _own is None:
            _pool = _spec.get("name_pool_f" if sex == "F" else "name_pool_m") or []
            _own = [n for n in _pool if unclaimed(n)]
            random.shuffle(_own)
            sweep["own"][(species, sex)] = _own
        while _own:
            # Re-checked on the way out: the list was worked out before the
            # names handed out since then were taken. Same reason as the bag.
            _name = _own.pop()
            if free(_name):
                return _name
    else:
        # Names that are GENERATED rather than picked (markov). There is no
        # list to work out -- the space is open -- so guessing is the only
        # way, and it stays exactly as it was.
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
    taken = set(tff_engine.taken_names(state))

    groups = {}
    for cat in tff_engine.all_creatures(state):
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
            tff_engine.rename_creature(state, cat["id"], new)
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


def _pluralize_word(word):
    try:
        return tff_engine.pluralize(word, 2)
    except Exception:
        return word + "s"
