"""Looking after them -- petting, refilling, and how it feels to be tended.

The first VERB bucket, and the one the whole reordering was for.

WHY THIS CAME LAST RATHER THAN FIRST
------------------------------------
The handoff of 2026-08-24 said do this one first, because it is the biggest
and the most touched by feature work. That was an argument from SIZE, and size
is not the ordering -- dependency is. Measured that morning, `care` reached up
into eighteen things scattered through `tff_play`. Lifting it out then would
have left eighteen threads dangling upward into the pile, which is exactly what
both earlier splits did and the reason that file is tangled rather than merely
large.

So the things underneath it came out first, in order: where you are standing,
then working out who you meant, then the one sentence that describes a
creature. After each one, `care` was re-measured:

    18  ->  4  ->  2  ->  0

Zero. Nothing in here reaches back up into `tff_play` at all. That number is
the whole argument for measuring before cutting, and it cost nothing to get.

WHAT IS IN HERE
---------------
Three verbs' worth of one idea -- attending to somebody.

  * **affection**: `pet` / `hold`. Creatures only.
  * **meters**: `refill` / `fill` / `top up` / `feed` / `clean` / `water`.
    The room's supplies only.
  * **both**: `care` / `tend`.

That fork is a RULE, not a mess, and a design note once predicted wrongly that
it would collapse into a lookup table. It cannot: room meters and creature
needs are deliberately separate systems, so a care verb has to declare which of
the two it touches. What WAS wrong beside it was five copies of one small
ternary, which is the shape this whole refactor exists to prevent -- nobody
wrote it five times on purpose; the file was too deep to see it was already
there.

Also here: how it FEELS. The reaction a creature gives you, the note when
their affection crosses a line, the callout when a whole room settles into
contentment. Those are care's own words and belong with it. What is NOT here
is the one-line description of a creature (`tff_play_describe`) or working out
which meter you meant (`tff_play_who`) -- both of those are asked BY care but
are not care, and they are wanted by other verbs too.

THE ONE RULE IN HERE THAT IS EASY TO BREAK
------------------------------------------
**You reach what is where you are.** Affection needs you in the room; you
cannot cuddle something two rooms away. Refilling water across the park from
anywhere is a different act and stays as it is -- doing the rounds with a
watering can is plausible. The split is on what the VERB IS, not on whether a
group was named.

Gating only the affection-only mode left the loudest case wide open once:
standing in Indoor 2, `care for everyone in the owl roost` cuddled 187 owls on
the far side of the park, while `pet everyone in the owl roost` correctly said
"go there first". The keeper, on finding it: *"that's disorienting. It makes you
think you're there when you're not."* Which is the real cost -- not the reach,
the way the reply reads as though you had walked over. `care`/`tend` is BOTH,
so it is gated exactly like `pet`.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import difflib
import random
import re

import tff_engine
# The content shelves, bound by NAME: the SAME dicts every module holds, so a
# `reload` that refills them in place is visible here too. Binding a shelf is
# safe; REBINDING one with `=` is what this codebase forbids, because that
# silently forks it and the halves drift with no error anywhere.
from tff_engine import ROOM_TYPES, SPECIES_DATA
import tff_vocab
from tff_play_core import *          # noqa: F401,F403
from tff_play_turn import _load, _save, _save_later
from tff_play_where import (_here_from_state, _here_kind, _here_room,
                            _place_kind_only, _ask_learn_species)
from tff_play_who import *           # noqa: F401,F403
from tff_play_describe import _describe_creature

# Engine FUNCTIONS are reached through the MODULE (`tff_engine.pet_cat(...)`),
# never bound in with `from tff_engine import pet_cat`. A bound import takes a
# private copy at import time, so anything that later swaps the engine's
# function is invisible here and this module quietly goes on calling the old
# one. `play_smoke` caught exactly that shape within an hour of `tff_play_turn`
# existing: the park saved correctly every time, and nothing watching could see
# that it had stopped going through the door everyone else watches.

# Affection granted per creature, split so a DELIBERATE one-on-one pet counts
# for more than a blanket mass-care. The hands-on gesture is the stronger
# bond-builder; keeping mass-care gentle stops a whole room settling into
# 'beloved' in a few commands (which would switch off wild-release and let the
# park balloon).
_PET_AFFECTION = 0.18        # one deliberate pet/care of a single named creature
_MASS_CARE_AFFECTION = 0.10  # per creature in a room / species / everyone care

# The "beloved" tier — matches _mood_word. Affection is clamped at 1.0, and it
# does NOT decay in the village/den, so a patient carer WILL get a sanctuary
# creature all the way there. The catch was that petting never SHOWED the
# climb, so it read as futile. These two helpers put the number back in the
# reply — recognition of progress, the same accommodation the parser got.
_BELOVED_AFFECTION = 0.9

__all__ = [
    "_need_group",
    "train", "care", "tend_need", "_need_word", "_need_called", "_needs_met_by", "needs_report",
    "_care_mode", "_care_verb_word", "_care_group", "_care_species_group",
    "_care_den", "_care_village", "_is_care_here_word", "_meter_hint",
    "_pet_any", "_pet_pool", "_pet_reaction", "_pet_reactions_for",
    "_pet_reactions_phrase", "_fill_pet_response", "_affection_note",
    "_crossing_callout", "_beloved_callout", "_content_callout",
    "_ensure_period",
    "_PET_AFFECTION", "_MASS_CARE_AFFECTION", "_BELOVED_AFFECTION",
]


def _ensure_period(text):
    """End a sentence cleanly -- add a '.' unless it already closes with
    terminal punctuation. So a hand-written pet response with no full stop
    ('{name} creaks contentedly against you') doesn't run straight into the
    next sentence ('...you Rockal is beloved')."""
    t = (text or "").rstrip()
    if t and t[-1] not in ".!?…":
        return t + "."
    return t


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


def _care_mode(verb):
    if verb in _AFFECTION_CARE_VERBS:
        return "affection"
    if verb in _METER_CARE_VERBS:
        return "meters"
    return "both"


def _care_verb_word(mode):
    """The care word to NAME back when a message has to tell you what to type.

    'Step into a room and a plain {verb} tends just that room' has to say a
    word, and which word depends on what the player used. This was written out
    FIVE times, identically, as a nested ternary inside a `_say` call -- one
    rule in five places, which is the measured disease of this file: a single
    name-matching fault lived in three copies on 2026-08-22 and fixing two
    looked exactly like fixing none.

    The three words are literals here, deliberately, and it is worth saying
    why rather than leaving the next person to wonder:

    * they cannot be sourced from `AFFECTION_CARE_WORDS[0]` /
      `METER_CARE_WORDS[0]`. The affection tuple does lead with 'pet', but the
      meter tuple leads with 'fill', and this message has always said
      'refill'. Reading position 0 would quietly reword a shipped sentence;
    * and they need no `park_words` file. `actions.txt` says it plainly in its
      own header -- "editing here only changes words; the core actions always
      work" -- so a keeper can add `cuddle = pet` but cannot remove `pet`.
      The word named here is therefore always one the park accepts.

    An earlier pass in this session assumed the opposite, and started writing a
    smoke pinning that the message follows a keeper who turned `pet = off`.
    That keeper cannot exist. The check would have been green forever against
    a promise the game never made.
    """
    return {"meters": "refill", "affection": "pet"}.get(mode, "care")


def _needs_met_by(cat, word, key=""):
    """The needs of this one that `word` looks after: every one whose file
    says that word, not just the first the park found.

    22 Dec 2026: an ai's petting and its Conversation both say 'chat with', so
    'chat with' did the first and Conversation could never be met. The same for
    a snail's Damp, a chinchilla's Dust, and two that are taught, a gryphon's
    Being allowed close and a star's Being watched, which could never be
    learned."""
    word = (word or "").strip().lower()
    return [n for n in tff_engine.needs_of(cat)
            if (n.get("verb_present") or "").strip().lower() == word
            or (not word and n.get("key") == key)]


def _need_word(need, declared):
    """What to type to look after `need`. Always something that works: a word
    the park keeps for itself ('visit', 'feed') isn't one, and for petting
    that leaves 'pet'."""
    word = (need.get("verb_present") or "").strip().lower()
    if (declared.get(word) or {}).get("kind") == "need":
        return word
    return "pet" if need.get("key") == tff_engine.AFFECTION_NEED else "care"


def _need_called(need):
    """What to call a need in a list. Petting is whatever the animal's file
    says for it ('chat with'), which reads as the command said twice."""
    if need.get("key") == tff_engine.AFFECTION_NEED:
        return _say("need_called_fuss", "A fuss")
    return need.get("label") or need.get("key")


def _need_group(state, loc, here, tail, key):
    """Who a need's word was said to: a name in the room, or a group of them.

    'beckon the cats', 'renew light for moths', 'sip them'. A name nobody here
    has used to fall through to EVERYBODY: 'beckon mini', for a cat called
    minny, beckoned the whole room (25 Dec 2026). Now it asks."""
    named = [c for c in here if _name_key(c.get("name", "")) == _name_key(tail)]
    if named:
        return named
    tail = _strip_lead(tail, ("for", "to", "with", "from", "at", "in", "the",
                              "all", "of"))
    if not tail or _is_care_here_word(tail) or tail in (
            "them", "it", "him", "her", "here", "everybody") or _name_key(
            tail) == _name_key(loc.get("name", "")):
        return here
    exact = [c for c in tff_engine.all_creatures(state)
             if _name_key(c.get("name", "")) == _name_key(tail)]
    group = None if exact else _resolve_collective(state, tail)
    if group and not group.get("error"):
        ids = {c.get("id") for c, _where in group["pairs"]}
        return [c for c in here if c.get("id") in ids]
    if key == tff_engine.AFFECTION_NEED:    # care() knows how to answer this
        return []
    near = [] if exact else difflib.get_close_matches(
        tail, [c.get("name", "").lower() for c in here], n=3, cutoff=0.6)
    if near:
        raise _DidYouMean(_say(
            "need_dym", "There's nobody called '{token}' in here. Did you mean "
            "{options}? Say yes, or name the one you mean.", token=tail,
            options=_join_or(near)), miss=tail, options=near)
    raise _DidYouMean(_say(
        "need_not_here", "There's nobody called '{token}' in {room}. Say 'list' "
        "to hear who's here.", token=tail, room=loc.get("name", "here")),
        miss=tail, options=[])


def tend_need(save_path, key, target_phrase="", who="", word=""):
    """Do one of the things a species declares it needs -- `brush the cats`.

    The need is named by the VERB, so what follows is WHO, never what. Empty
    means everyone here, matching a bare `pet`.
    """
    state = _load(save_path)
    loc = _here_room(state, who)
    if loc is None and key == tff_engine.AFFECTION_NEED:
        return care(save_path, target_phrase or "", mode="affection", who=who)
    if loc is None:
        return _say("need_nowhere",
                    "Go into a room first -- say 'go to <room>' and then try "
                    "again.")
    tail = _strip_lead((target_phrase or "").strip().lower(),
                       ("the", "a", "an", "some", "my", "all")).strip()
    here = [c for c in loc.get("creatures", [])
            if _needs_met_by(c, word, key)]
    if tail:
        here = _need_group(state, loc, here, tail, key)
    # An animal's own word for a fuss is a fuss for anybody: 'sit by' was
    # everyone's until the moths were made with it, and then in every other
    # room it was "no one needs that doing" (22 Dec 2026, the keeper: "they've
    # been reaching for it everywhere"). So it's 'pet', wherever you are and
    # whoever or wherever you name; any other need here that says the same word
    # is seen to first. A need's word, where nobody has that need, means
    # whatever it was taught to.
    if key == tff_engine.AFFECTION_NEED:
        for c in here:
            for n in _needs_met_by(c, word, key):
                if n["key"] != key:
                    tff_engine.tend_creature_need(c, n["key"])
        _save(state)
        return care(save_path, _strip_lead(target_phrase or "",
                                           ("for", "the", "in")),
                    mode="affection", who=who)
    means = _effective_aliases().get("verbs", {}).get(word)
    if not here and means in tff_vocab.VERB_GROUPS["care"]:
        return care(save_path, target_phrase or "", mode=_care_mode(means),
                    who=who)
    if not here:
        return _say("need_nobody",
                    "No one in {room} needs that doing.",
                    room=loc.get("name", "here"))
    met = _needs_met_by(here[0], word, key)
    need = next((n for n in met if n.get("verb_past")), met[0])
    for c in here:
        for n in _needs_met_by(c, word, key):
            tff_engine.tend_creature_need(c, n["key"])
    _save(state)
    # The park says it back in the file's own past-tense word -- the other half
    # of a two-way word file, and the whole reason data verbs exist.
    return _say("need_tended", "{done} {who}.",
                done=(need.get("verb_past") or "Tended").capitalize(),
                who=_join_readable([c.get("name", "?") for c in here[:6]])
                + ("" if len(here) <= 6 else _say("need_and_more",
                                                  " and {n} more",
                                                  n=len(here) - 6))) + (
        # Something they learn: say how it's coming along. Three beckons in a
        # row used to answer "Beckoned Coco." and leave you guessing.
        "" if len(here) > 1 or need.get("decay_seconds") else " " + _say(
            "need_learning", "{need}: {state}.", need=_need_called(need),
            state=tff_engine.need_state_word(
                need, tff_engine.creature_need_value(here[0], need))))


def train(save_path, phrase="", who=""):
    """'train', 'train Coco', 'train coming when called': the things an animal
    learns and keeps, by whatever word its own file has for each. The word
    people reach for first wasn't one the park knew (four tries, 22 to 24 Dec
    2026). Each lesson is given by tend_need; this only finds them."""
    state = _load(save_path)
    loc = _here_room(state, who)
    lessons, who_for = {}, _strip_lead((phrase or "").strip().lower(), ("the",))
    for c in (loc or {}).get("creatures", []):
        for n in tff_engine.needs_of(c):
            if not n.get("decay_seconds"):
                lessons.setdefault((n["key"], n["verb_present"].lower()), (
                    _need_called(n).lower(), set()))[1].add(c.get("species", "cat"))
    if loc is not None and not lessons:
        return _say("train_nothing", "Nobody in {room} has anything to learn.",
                    room=loc["name"])
    asked = [k for k, (label, _sid) in lessons.items() if label in who_for]
    for k in asked:
        who_for = who_for.replace(lessons[k][0], "").strip()
    if who_for and lessons:
        kinds = {c.get("species", "cat") for c in _need_group(
            state, loc, loc["creatures"], who_for, "")}
        lessons = {k: v for k, v in lessons.items() if v[1] & kinds}
    return "\n".join(tend_need(save_path, key, who_for, who, word)
                     for key, word in (asked or lessons or [("", "")]))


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
        return tff_engine.pet_village_cat(state, cat["id"], amount=amount)
    if where == "den":
        return tff_engine.pet_den_cat(state, cat["id"], amount=amount)
    return tff_engine.pet_cat(state, where["id"], cat["id"], amount=amount)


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


def _care_group(state, group, mode="both", who=""):
    """Care for a resolved collective group -- 'all the cats', 'everyone in
    Indoor 1', 'everyone'. `mode` follows the verb: "both" refills the spanned
    rooms' meters (when the group isn't species-filtered) AND pets everyone;
    "meters" refills only; "affection" pets only. Village and den creatures are
    petted too (everyone, wherever they live, deserves comfort)."""
    pairs = group["pairs"]
    rooms = group.get("rooms", [])
    # Food and water, everywhere it's asked for -- but 'care' is being with them
    # too, so it only does the room you're in. It used to say "they're not here
    # with you" having filled their bowls.
    standing = _here_from_state(state, who) or None
    if mode in ("both", "meters") and group.get("refill_meters"):
        for room in rooms:
            if mode == "both" and room.get("id") != standing:
                continue
            for m in list(room.get("meters", {}).keys()):
                tff_engine.refill_meter(state, room["id"], m)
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
    # everyone in the owl roost` correctly said "go there first". The keeper, on
    # finding that: "that's disorienting. It makes you think you're there when
    # you're not." Which is the real cost -- not the reach, the way the reply
    # reads as though you had walked over.
    if mode in ("affection", "both"):
        # WHERE YOU ARE, including the village and the den -- not just a room.
        # The keeper: "if I'm in a room, you can only reach the babies in the room".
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
        # Now one rule, the one they asked for: you reach what is where you are.
        # A room, the village, or the den. Out in the park you are with nobody,
        # so the reply below tells you where they all are instead of quietly
        # doing a fraction of what you asked.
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
    if far:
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
                verb=_care_verb_word(mode))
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
                verb=_care_verb_word(mode))
    # An egg can't be petted. It can have company, and whoever comes out of it
    # has a little of that already.
    lots = [] if mode == "meters" else _tucked_called(state, room)
    if lots:
        for lot in lots:
            lot["company"] = min(0.3, lot.get("company", 0.0) + 0.05)
        _save(state)
        return _say("tucked_company", "You stay close by for a while. {what}",
                    what=_tucked_said(state, lots))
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
    # Somebody's whole name beats a piece of a room's. 'sit by Per' found "per"
    # inside "vesper hollow 4" and sat by all twenty-two of them.
    _said = _name_key(_strip_lead((room or "").strip(), ("the",)))
    if any(_name_key(c.get("name", "")) == _said for c in
           tff_engine.all_creatures(state)) and not any(_name_key(r.get("name", "")) == _said
                         for r in state.get("rooms", [])):
        _kinds = tuple(k for k in _kinds if k != "room")
    slots = _read_slots("care", room, state, who, kinds=_kinds)
    picked = slots.by_kind("allmeter") or slots.by_kind("group")
    found_kind = picked.kind if picked is not None else None

    if found_kind == "allmeter":
        allword = picked.value
        if allword:
            # Standing somewhere means THIS room's water, not all 25 rooms'.
            # The keeper, on the chores: "I mean to refill in that room. If you
            # look at where I am when I refill, I'm usually in a room and, up
            # til now, thought I was just refilling from that room. Though I
            # thought it was a little odd that the meeters were full..."
            #
            # They were right about the plain forms -- across 43 refills in the
            # play log, every one typed from inside a room touched only that
            # room. But NAMING a meter escaped it: `fill all water` from inside
            # Indoor 2 topped up all 25 rooms, and the only symptom was meters
            # being full when they hadn't filled them. A command that quietly
            # does twenty-five times what you asked is the same failure as one
            # that quietly does a fraction of it.
            #
            # From the park this is unchanged -- doing the rounds with a
            # watering can is a real thing to want, and dev/meter_scope_smoke.py
            # exists because five phrasings for it used to dead-end. That smoke
            # asks from the park, which is exactly where it still works.
            # And from the PARK it doesn't sweep either. The keeper: "everything in
            # rooms stays in those rooms. Bulk care needs to *go*." A bare
            # 'refill' out in the park already answers "step into a room" (see
            # care_here_park above); only the named-meter form still swept all
            # 25, which is the inconsistency that let it surprise them.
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
                    verb=_care_verb_word(mode))
            hits = [(r, _room_meter_aliases(r).get(allword))
                    for r in [_standing]]
            hits = [(r, k) for r, k in hits if k]
            if hits:
                for r, k in hits:
                    tff_engine.refill_meter(state, r["id"], k)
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
            # room doesn't make you any more present. The keeper: "So is water-ing;
            # that's care and the same things apply."
            _standing_room = _here_room(state, who)
            if (_standing_room is None
                    or _standing_room.get("id") != mroom.get("id")):
                return _say(
                    "care_room_elsewhere",
                    "{room_name} is somewhere else -- go there first ('go to "
                    "{room_name}') and a plain '{verb}' tends it.",
                    room_name=mroom.get("name", "that room"),
                    verb=_care_verb_word(mode))
            tff_engine.refill_meter(state, mroom["id"], mkey)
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
    # Naming a room you are not standing in doesn't reach it. The keeper, on
    # `refill the owl roost` answering "In the owl roost: refilled all care
    # meters" while they stood in Indoor 2: "that's disorienting. It makes you
    # think you're there when you're not." The reach was never the real cost --
    # the reply saying "in the owl roost", and "here", while they were two rooms
    # away, is what breaks your sense of where you are. For someone navigating a
    # 27-room park by ear, that is the whole map going unreliable.
    #
    # Their rule: "everything in rooms stays in those rooms." Say where it is and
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
                verb=_care_verb_word(mode))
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
            tff_engine.refill_meter(state, target["id"], m)
    petted = all_creatures if do_pet else []
    before_map = {c.get("id"): c.get("affection", 0.5) for c in petted}
    for c in petted:
        # Everything this species needs, PETTING INCLUDED -- affection is the
        # first entry in species_needs now, so this one loop covers it. There
        # used to be a pet_cat call above this line as well; once petting
        # became a need that was raising it twice per `care`, which is the
        # exact hazard the format was meant to remove. A bundled `care` was
        # always "everything in this room", and a need that `care` skipped
        # would be a chore with no bulk way to do it, which is how you get a
        # room you stop visiting.
        tff_engine.raise_bond(c, who, tff_engine.BOND_PER_CARE)
        for _n in tff_engine.needs_of(c):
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


def needs_report(save_path, phrase="", who=""):
    """What wants looking after -- for one creature, one species, or here.

    `needs` was a word the park did not know, which is the odd part: needs
    themselves shipped and work. `look Sage` prints them. There was simply no
    way to ASK for them by name, so the word people reach for first dead-ended
    on "I don't know the word 'needs' yet".

    Named target -> that creature's or species' needs in full, which is the
    single-creature view the engine already builds. Nothing new is written
    here; a second renderer would drift from the first.

    Bare -> only what is actually RUNNING LOW where you're standing. Not
    everything. `describe_creature` shows every need on purpose and a room
    listing that carried every need for every animal is exactly the wall the
    roll-call caps exist to prevent -- so the bare form answers "what needs
    doing", which is what the word means when you type it on its own.
    """
    state = _load(save_path)
    phrase = (phrase or "").strip()
    here = _here_room(state, who)
    room = _resolve_room(state, phrase) if phrase else None
    if room is not None and _focus_is_the_room(phrase, room):
        here, phrase = room, ""         # 'needs here', 'needs the pond'
    if phrase:
        # A creature first, then a species -- the ordinary precedence, and it
        # keeps a creature called Sage from being answered about as a herb. Its
        # WHOLE name, though: 'needs cat' asked about twenty-one ais with "cat"
        # somewhere inside theirs.
        sid = _resolve_species(phrase)
        cat = _loc = None
        try:
            if not sid or any(_name_key(c.get("name", "")) == _name_key(phrase)
                              for c in tff_engine.all_creatures(state)):
                cat, _loc = _resolve_creature(state, phrase)
        except (_DidYouMean, _Ambiguous):
            raise
        except Exception:
            cat = None
        if cat is not None:
            # The creature line PLUS the status line, because the status line
            # is where needs live -- _describe_creature on its own is the
            # one-line summary and carries none of them, which made
            # `needs Thalia` answer everything except what it was asked.
            # Reused, not re-rendered: `look <creature>` builds its card from
            # these same two pieces, and a third renderer would drift.
            #
            # Until 22 Dec 2026 that was all it said, and nothing anywhere
            # said what to TYPE for one. Now it's a line each, opening with
            # the words that do it.
            declared = tff_engine.data_declared_verbs()
            name = cat.get("name", "one")
            return "\n".join(
                [_describe_creature(cat, tag=False, room=_loc
                                    if isinstance(_loc, dict) else None) + "."]
                + [_say("needs_one_row", "  {word} {name}: {need}, {state}.",
                        word=_need_word(n, declared), name=name,
                        need=_need_called(n),
                        state=tff_engine.need_state_word(
                            n, tff_engine.creature_need_value(cat, n)))
                   for n in tff_engine.needs_of(cat)])
        if sid:
            needs = tff_engine.species_needs(sid)
            if not needs:
                return _say("needs_species_none",
                            "{critter} don't need anything looking after "
                            "beyond your company.",
                            critter=_species_word_plural(sid))
            declared = tff_engine.data_declared_verbs()
            rows = []
            for n in needs:
                lasts = int(n.get("decay_seconds") or 0)
                rows.append(_say(
                    "needs_species_row" if lasts else "needs_species_taught",
                    "  {word}: {need}. It lasts {time}." if lasts else
                    "  {word}: {need}. Do this a few times and they've "
                    "learned it for good.",
                    word=_need_word(n, declared),
                    need=_need_called(n),
                    time=tff_engine.format_duration_human(lasts)))
            return _say("needs_species",
                        "{critter} need looking after like this. Go to them, "
                        "and type:\n{list}",
                        critter=_species_word_plural(sid),
                        list="\n".join(rows))
        return _did_you_mean_creature(state, phrase)

    if here is None:
        return _say("needs_nowhere",
                    "Step into a room first -- say 'go to <room>' -- and "
                    "'needs' will tell you what wants doing in there.")
    low_bands = ("call a low one", "call an empty one")
    declared = tff_engine.data_declared_verbs()
    wanted = {}             # what to type -> {how they are -> who}
    by_species = {}
    for cat in here.get("creatures", []) or []:
        kind = cat.get("species", "cat"), tff_engine.stage_of(cat)["key"]
        if kind not in by_species:
            by_species[kind] = tff_engine.needs_of(cat)
        for need in by_species[kind]:
            at = tff_engine.creature_need_value(cat, need)
            if tff_engine.need_level_key(need, at) in low_bands:
                wanted.setdefault(_need_word(need, declared), {}).setdefault(
                    tff_engine.need_phrase(need, at), []).append(
                        cat.get("name", "one"))

    def _are(state, names):
        """'Dew and Coco are hungry', and never 'Dew, and Dew'."""
        once = ["%s (%d of them)" % (n, names.count(n)) if names.count(n) > 1
                else n for n in dict.fromkeys(names)]
        return _say("needs_room_one" if len(names) == 1 else "needs_room_many",
                    "{names} is {state}" if len(names) == 1
                    else "{names} are {state}", state=state,
                    names=_cap_and_tally(once, "one"))
    rows = [_say("needs_room_row", "  {word}: {who}.", word=word, who="; ".join(
        _are(*said) for said in how.items())) for word, how in wanted.items()]
    if not rows:
        return _say("needs_room_none",
                    "Nothing's wanting in {room} just now.",
                    room=here.get("name", "here"))
    return _say("needs_room",
                "In {room}, you can type:\n{list}\n'care' does a little of "
                "all of these at once.",
                room=here.get("name", "here"), list="\n".join(rows))
