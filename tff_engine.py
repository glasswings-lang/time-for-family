"""
Time for Family -- game engine (the "brain").

Pure game logic: world state, creatures, breeding, aging, rooms, time,
save/load, content loading, and the text / name / announcement helpers.
No wxPython, no sound, no screen -- this module runs headless and is
imported both by the windowed game (time_for_family.pyw) and by any
headless driver (e.g. an AI player).

Split out of the original single-file time_for_family.pyw (June 2026).
The shared mutable shelves (SETTINGS, SPECIES_DATA, ROOM_TYPES,
ANNOUNCEMENTS, the item / name pools) are refilled IN PLACE by the
loaders so the importing module always sees live data -- never rebind
them with `=`; mutate with .clear()/.update()/[:]= instead.
"""

import ctypes
import heapq
import json
import math
import os
import random
import re

# The shared rule-file reader. Pure text-in / blocks-out: no filesystem, no
# park_words lookup, nothing to import back this way. It sits BELOW the
# engine in the import order, which is what lets both the engine (needs) and
# the text layer (family) use the one reader.
import tff_rules
import shutil
import struct
import sys
import time
import uuid
import wave
from datetime import date
from pathlib import Path


PROJECT_DIR = Path(__file__).parent
STATE_FILE = PROJECT_DIR / "state.json"
SOUNDS_DIR = PROJECT_DIR / "assets" / "sounds"
CRASH_LOG = PROJECT_DIR / "crash.log"

# Shipped factory templates — read-only after first launch. The species
# editor / room-type editor / text-pool editors NEVER write here; instead,
# they write to user_data/ below. assets/ exists as the "factory reset"
# reference: copy a file from here back into user_data/ to revert.
ASSETS_TEXT_DIR = PROJECT_DIR / "assets" / "text"
ASSETS_TYPES_DIR = PROJECT_DIR / "assets" / "types"

# Player-editable game data lives under user_data/, populated on first
# launch by copying from assets/. Everything the in-game editors can
# modify (species specs, room-type specs, name pools, descriptions, pet
# responses, disabilities, announcements.txt, ambient.txt, items lists,
# objects + treasures pools) lives here. Hand-editing is fine — the
# editors round-trip through the same files.
# TFF_USER_DATA moves the whole lot somewhere else. There is one caller: a
# smoke that has to start a REAL server as a child process, and a child process
# can't inherit an in-process redirect -- it works this out from its own
# __file__ and finds the keeper's live park, which is how a test suite that
# looked sandboxed reached in and rewrote 158 of their files. An environment
# variable is the one redirect a child does inherit. (It also means a second
# park can be run side by side, if anyone ever wants one.)
USER_DATA_DIR = Path(os.environ.get("TFF_USER_DATA")
                     or PROJECT_DIR / "user_data")
TEXT_DIR = USER_DATA_DIR / "text"
TYPES_DIR = USER_DATA_DIR / "types"
SPECIES_DIR = TYPES_DIR / "species"
ROOM_TYPES_DIR = TYPES_DIR / "room_types"

TICK_INTERVAL_MS = 1000  # engine internal — not user-tunable

# All gameplay-relevant tunables live here as a single source of truth.
# DEFAULT_SETTINGS is read-only; SETTINGS is the live mutable copy that the
# settings dialog and game logic both read from. State persistence lives in
# state["settings"]; load_state() syncs SETTINGS from there on launch.
DEFAULT_SETTINGS = {
    # Time. Defaults are tuned toward "feels like real life" pacing —
    # slow enough that a quiet two-hour session doesn't yield 35 litters
    # and three rooms full of empty meters. Players who want faster
    # turnaround can shrink any of these in Settings.
    "full_decay_seconds": 21600,       # default rate: 6 hours full→empty.
                                       # Room-type meters override per-meter
                                       # via decay_seconds in the room-type JSON.
    "affection_decay_seconds": 21600,  # 6 hours full→empty without petting
    # `mature_seconds` was the global "how long a basket waits before
    # you can open it" setting. Removed in late May 2026 alongside the
    # gestation/mother-dependency rework: the wait was an artificial
    # delay with no biological referent. Gestation is now the
    # pre-birth phase, and mother-dependency is the post-acceptance
    # tethering phase — both per-species. Baskets are openable as
    # soon as they arrive. Kept as a comment here as a tombstone in
    # case a save still has the key (load_state ignores unknown
    # SETTINGS keys, so old saves don't break).
    "pair_formation_seconds": 1800,    # 30 minutes together before bonding
    # Friendship — the bond that ISN'T breeding. Any two creatures sharing a
    # room grow a friendship just by being together: any age, any sex, related
    # or not, already partnered or not. A creature can have several, unlike the
    # one partner. Friends are why a park feels like a community rather than a
    # pedigree, and they're what makes "lonely" mean alone rather than merely
    # unpetted.
    "friendship_formation_seconds": 5400,  # 1.5h together before it's a friendship
    # How many friends one creature can hold. Small on purpose: you don't
    # befriend a whole room, you have a few. (Three knots tied tight.)
    "max_friends": 3,
    # How many candidate pairings each room considers per tick. Friendship is
    # open to everyone, so checking every possible pair would be O(n^2) — a
    # 996-creature room is ~495,000 combinations per tick, which would melt the
    # save and the server. Instead each tick samples a handful of hopefuls, so
    # the cost stays flat however big the room grows. Bonds still form steadily;
    # they just aren't computed exhaustively.
    "friendship_samples_per_room": 12,
    # Global fallback for the per-species "rest between litters" duration.
    # The active value is read from spec["breed_cooldown_seconds"] in the
    # species editor's Advanced section; this is what species_breed_cooldown_seconds
    # falls back to when a species hasn't set its own. Not editable in the
    # Settings dialog any more — kept here so old saves and unedited
    # modder specs keep working without forcing a re-edit.
    "breed_cooldown_seconds": 86400,   # 1 day rest between litters
    # Breeding
    "breed_success_chance": 0.6,       # 0–1, probability of a breed attempt yielding a litter
    "breed_min_care": 0.3,             # all meters must be at least this to breed
    # How many pairs one `breed` settles on the spot. Any beyond this are
    # nesting, and the world delivers them a batch at a time while the player
    # carries on. A room of 828 pairs took two and a half minutes to breed in
    # one go, and even after that was made twenty times faster it was still
    # seven seconds of the park answering nobody. Nothing is capped or lost by
    # this -- the same litters happen, just not all inside the one command
    # somebody is sitting waiting on.
    "breed_batch_size": 25,
    "min_babies": 1,
    "max_babies": 4,
    # When parents are related (full siblings, half-siblings, or one is the
    # other's parent), the species' disability_chance is multiplied by this
    # factor for each baby's roll. Reflects real-world inbreeding depression.
    # Disability framing in TFF is unchanged — this only affects how often
    # the existing roll succeeds, not what disability means or does.
    "inbreeding_disability_mult": 3.0,
    # Per-color chance that a baby gets a fresh roll from the species'
    # color pool instead of inheriting that slot from a parent. Models
    # recessive ancestor traits popping up. 0 = strict inheritance
    # (always one color from each parent); 1 = always fresh roll
    # (parents irrelevant to color). Default 0.05 = ~5% per color slot.
    "color_mutation_chance": 0.05,
    # Care
    "low_meter_threshold": 0.5,        # 0–1, meter drop below this fires the warning sound
    # Legacy time-scale knob. Pre-redesign, this controlled how fast
    # creatures aged by mapping real seconds to "game days." The
    # redesign drops the game-days abstraction in favor of pure real
    # time — `lifecycle_pace` is now the user-facing speed knob. The
    # value is kept here ONLY so old `state.json` saves with `age_days`
    # creatures can be migrated on load (load_state multiplies the old
    # age_days by this to get age_seconds). Don't remove without a
    # migration plan for old saves.
    "seconds_per_game_day": 3600,
    # Single multiplier applied to every life-stage timing — baby maturity
    # AND continuous aging (the latter via seconds_per_game_day). Values
    # below 1 make the whole lifecycle faster; above 1 makes it slower.
    # 1.0 = no change. 0.5 = babies grow up and age toward elder twice as
    # fast. 2.0 = twice as slow. Lets a player tune the pace once instead
    # of editing each species' breeding_age_seconds in Mods → Manage
    # species and seconds_per_game_day separately. Clamped to a small
    # positive minimum at read time so 0 never zeros out aging math.
    "lifecycle_pace": 4.0,
    # The wild — auto-emigration for retired healthy creatures. Every
    # `wild_emigration_check_seconds` of real time, every creature past
    # their species' elder age (the merged "they're old now" milestone
    # — same threshold that gates breeding retirement) rolls a `wild_emigration_chance`
    # to leave the save for "the wild" (a soft permadeath: gone but
    # loved). Disabled creatures are exempt — the village is their
    # sanctuary, see disability_blocks_emigration. Set chance to 0 to
    # turn the mechanic off; raise it to push retired creatures out
    # faster. Healthy retirees in rooms emigrate from the room directly.
    "wild_emigration_chance": 0.05,
    "wild_emigration_check_seconds": 3600,
    # (Removed 2026-07: den_homecoming_grace_seconds. The den now holds only
    # overflow young, and the keep-window is simply their childhood — a
    # youngster waits in the den until it grows up, then heads to the wild
    # unless you welcomed it into a room. No separate grace timer.)
    # Park / crafting
    "digs_per_day": 0,                  # how many times you can dig per real day; 0 = unlimited
    "slot_expansion_common_cost": 5,    # common items to add one slot to a room
    # Auto-breeding (Tools menu toggle) checks every this many real seconds.
    # When auto-breeding is on, every interval tries one breed in each room
    # and rolls a low village-wide chance of an offscreen birth.
    "auto_breed_interval_seconds": 3600,
    # Elder lifecycle: each elder in a room produces one item every this
    # many real seconds, drawn at random from the room-type's build_recipe
    # (so cats in an Indoor room produce sticks/leaves/acorns; aquatic
    # elders produce stones/pebbles/etc.). Default 3 hours — a player
    # who pops in once or twice a day sees a small but steady trickle.
    "elder_production_seconds": 10800,
    # Ambient announcements — short flavour lines from
    # assets/text/ambient.txt, fired during quiet stretches when nothing
    # else has happened. Default: at most one every 20 minutes, and
    # only if the last real announcement was 5+ minutes ago. Set
    # ambient_interval_seconds to 0 (or toggle Tools → Ambient
    # observations off) to disable.
    # How often to keep a copy of the park, and how many of those copies to
    # keep. ON by default, and deliberately: on 2026-09-02 a park was lost
    # and the newest copy of it was two weeks old, because the only thing
    # that ever made one was the `reset` command. A default of "off" would
    # mean the safety net exists for whoever reads the settings list, which
    # is not who needs it. 6 hours, 8 kept -- one extra file per six hours,
    # capped, and never touching the copies made by reset or restore.
    "backup_every_seconds": 21600,
    "backup_keep": 8,
    # Empty means beside the park, which is where every other copy
    # already lives. A folder on another drive is the version that
    # survives the drive, so it is offered -- but not assumed, since
    # a path this game invented could be anywhere.
    "backup_folder": "",
    "ambient_interval_seconds": 1200,
    "ambient_quiet_seconds": 300,
    # Sound cues on or off. Lived only in the old window's Tools menu, so
    # when that went there was no way to quiet the park at all -- while the
    # console kept right on playing them.
    "sounds_on": 1,
    # Whether another keeper's move is announced out loud. Separate from
    # sounds and from the park's own ambient lines on purpose: in a shared
    # park these are three different kinds of noise, and being unable to
    # quiet one without losing the others is what made a busy park
    # unusable rather than merely lively.
    "others_announced": 1,
    # Note: per-room-type cost and slot count live in assets/types/room_types/<type>.json
    # (default_cost, default_slots) so they're moddable per type. Edit those JSON files
    # to change them. The settings dialog stays focused on global tunables.
    # Dig outcome weights — get normalized at runtime, so they don't have to sum to 1.0.
    # Default mix: ~10% nothing, the rest distributed across the four good outcomes.
    "dig_chance_nothing":  0.10,
    "dig_chance_common":   0.45,
    "dig_chance_uncommon": 0.25,
    "dig_chance_object":   0.13,
    "dig_chance_treasure": 0.07,
}

SETTINGS = dict(DEFAULT_SETTINGS)

# Per-species text pools (names, descriptions, pet responses) live entirely
# in assets/text/species/<id>/*.txt. New species created via Mods → Manage
# species start with empty pools that the user fills in via the editor.
# Park dig pools. Common/uncommon items are stackable counts; objects and
# treasures are individuals (each has its own description). The "name |
# description" format in objects/treasures files lets users add flavour.
DEFAULT_ITEMS_COMMON = [
    "stick", "stone", "acorn", "leaf", "pebble", "twig",
    # Glade-themed commons. Diggable in the Park alongside everything
    # else; gathered in quantity to build a Glade room (which also
    # requires one treasure).
    "moss", "dewdrop", "mushroom cap", "pinecone",
]
DEFAULT_ITEMS_UNCOMMON = [
    "ribbon", "feather", "twine", "fabric scrap", "small bell", "bottle cap",
]
# WHAT A THING OFFERS, AND HOW MUCH OF IT.
#
# There is deliberately NO list of valid relations in this file, or anywhere in
# the code. The keeper, 2026-09-01, on an earlier draft that had one:
#
#     "What if slightly behind is different from behind? The only thing the
#      code'd have to track is, 1, is something in this relation to this other
#      thing already, and 2, what other relations are free, so I can surface
#      them. The directionality here is locked in code which isn't great."
#
# They are right, and it makes this smaller rather than bigger. A relation is
# whatever string `park_words/relations.txt` says it is. "slightly behind" is a
# different spot from "behind" if the keeper writes it as one, and the code
# never has to know why -- it only ever asks whether that spot on that thing is
# taken, and which spots are still free.
#
# Capacity defaults to ONE thing per relation per holder, which is the lamps
# rule: you cannot stack two things in the same place. A thing can offer more
# ("in 2" for a basket). Running out is never a dead end because the FILE holds
# as many relations as the keeper cares to write -- the room to put things is
# made by vocabulary, not by an exemption in code.


def parse_affordances(raw):
    """'on 1, in 2, in front of 3' -> {'on': 1, 'in': 2, 'in front of': 3}.

    The count is optional and defaults to 1 ('on' means 'on 1'). The relation
    may be several words, so the count is read off the END rather than by
    splitting on whitespace. Any relation name is accepted: this file has no
    opinion about which ones exist, and that is the point.
    """
    out = {}
    for chunk in (raw or "").replace(";", ",").split(","):
        bits = chunk.split()
        if not bits:
            continue
        count = 1
        if len(bits) > 1 and bits[-1].isdigit():
            count = max(0, int(bits[-1]))
            bits = bits[:-1]
        rel = " ".join(bits).strip().lower()
        if rel:
            out[rel] = count
    return out


DEFAULT_OBJECTS = [
    ("cozy basket", "A woven basket lined with soft fabric.", "in 2"),
    ("scratching post", "Sisal-wrapped, well-loved.", "on 1"),
    ("sun-warmed mat", "A square of warmth in any room.", "on 1"),
    ("ceramic bowl", "A wide ceramic bowl with chipped edges.", "in 1"),
    ("toy mouse", "A felt mouse, slightly nibbled."),
    ("rope tassel", "Just begging to be batted at."),
    ("bell on a string", "Tinkles softly at the slightest breath."),
    ("padded cushion", "Sized for one curled-up cat.", "on 1"),
]
DEFAULT_TREASURES = [
    ("tarnished silver locket", "A small clasp marks where a photo once lived."),
    ("sea glass marble", "Frosted green, smooth as a worry stone."),
    ("antique brass button", "Edges worn round by decades of fingertips."),
    ("tiny porcelain cat", "Three inches tall, clearly loved."),
    ("weathered postcard", "The address has faded; the wishes are still there."),
    ("silver thimble", "Just the size for a sparrow's hat."),
    ("woven friendship bracelet", "Faded threads, three knots tied tight."),
    ("wooden bird whistle", "Plays one clear note, a little out of tune."),
    ("moss-covered stone", "Heavier than it looks, soft to the touch."),
    ("old key", "Doesn't seem to fit anything around here."),
    # A treasure's line isn't a description of what it looks like -- it's the
    # one small fact that implies the person who lost it. That's why "doesn't
    # seem to fit anything around here" carries further than "frosted green".
    ("jar of buttons", "Sounds like rain when you tilt it."),
    ("beeswax candle stub", "Still smells faintly of honey."),
    ("bundle of letters", "Tied with garden twine. Nobody ever untied it."),
    ("wind-up key", "There's no clock anywhere near here, and it still turns."),
    ("child's spinning top", "Wobbles for a moment, then remembers how."),
    ("wooden clothes peg", "Worn to the shape of a line it hung on for years."),
    ("small horseshoe", "A pony's, not a horse's."),
    ("carved wooden fox", "Someone sanded the tail smooth just by carrying it."),
    ("pebble with a hole through it",
     "The kind you keep, and never quite say why."),
    ("clay bird ocarina", "One low note, like a wood pigeon two gardens over."),
    ("pressed flower in wax paper", "Whatever it was, it was picked on purpose."),
    ("rusted bicycle bell", "Still rings. Half a ring."),
    ("empty seed packet",
     "The corner's folded down, like it might be needed again."),
    ("tarnished teaspoon", "Bent a little, from stirring something too thick."),
]

# Default ambient lines shipped if assets/text/ambient.txt doesn't
# exist. Neutral, calm, generic — modders will replace these with
# voice that fits their save.
# Closeness lines -- how the park notices two creatures who belong together.
# {name} and {other} are filled in with the pair. These are the words that make
# a friendship visible; without them the bond exists but is never mentioned.
# Written to be true of ANY two close creatures, since the same pool covers
# partners, friends and family.
DEFAULT_CLOSENESS = [
    "{name} and {other} have found the same sunny spot.",
    "{name} is curled up next to {other}.",
    "{name} and {other} keep close.",
    "{other} settles down beside {name}.",
    "{name} and {other} are dozing near each other.",
    "Wherever {name} is, {other} isn't far.",
    "{name} and {other} have their heads together over something.",
    "{other} shuffles over to sit with {name}.",
    "{name} and {other} share a quiet moment.",
    "{name} leans against {other}.",
]

DEFAULT_AMBIENT = [
    "A quiet [time].",
    "Soft sounds from the rooms.",
    "The world is calm for now.",
    "A breeze drifts through.",
    "The day passes gently.",
    "Light shifts across the floor.",
    "Everyone seems content.",
    "A small, ordinary moment.",
]

# Live, runtime-loaded versions; populated by load_text_assets() on startup.
# NAMES_F/M, DESCRIPTIONS, PET_RESPONSES are legacy globals — they mirror
# whichever species first loads (typically cat) so any unmigrated call site
# still finds something. Park-wide pools are seeded from defaults if the
# corresponding text files don't exist yet.
NAMES_COMMON_F = []
NAMES_COMMON_M = []
NAMES_F = []
NAMES_M = []
DESCRIPTIONS = []
PET_RESPONSES = []
ITEMS_COMMON = list(DEFAULT_ITEMS_COMMON)
ITEMS_UNCOMMON = list(DEFAULT_ITEMS_UNCOMMON)
# 2- or 3-tuples: the third field is what the thing affords (see
# parse_affordances). A two-field line -- which is every line written
# before 2026-09-01 -- keeps working untouched.
OBJECTS = [{"name": e[0], "description": e[1],
            **({"affords": parse_affordances(e[2])} if len(e) > 2 else {})}
           for e in DEFAULT_OBJECTS]
TREASURES = [{"name": n, "description": d} for n, d in DEFAULT_TREASURES]
# Ambient flavour pool — short observation lines played during quiet
# stretches when nothing else is happening. Populated from
# assets/text/ambient.txt by load_text_assets().
AMBIENT_MOMENTS = list(DEFAULT_AMBIENT)
# Closeness pool -- lines that notice two creatures who belong together.
# Populated from assets/text/closeness.txt by load_text_assets().
CLOSENESS_LINES = list(DEFAULT_CLOSENESS)

# Loaded from user_data/types/species/*.json on startup (seeded from the
# shipped assets/types/species/ on first run). Each entry holds the
# species spec plus its loaded text pools (names, descriptions, pet responses).
SPECIES_DATA = {}

# Loaded from user_data/types/room_types/*.json on startup. Each entry is the
# JSON body verbatim (id, name, meters list, default_cost, default_slots, etc.).
ROOM_TYPES = {}

# Species and room types are user-data: they live entirely as JSON files
# in user_data/types/species/ and user_data/types/room_types/. Species
# are managed via File → Species (the SpeciesDialog — pick a starter
# pair, edit, delete, or design a new one), and room types via Mods →
# Manage room types. The factory copies in assets/types/ are read-only
# and never touched after first launch — copy a file from there back
# into user_data/ to revert any species or room type to its shipped
# default.


def random_cat_name(sex):
    """Legacy alias — pick a name from the cat species pool."""
    return random_creature_name("cat", sex)


# Trained Markov chains, keyed by the corpus CONTENT. Keying on the words
# themselves means an edited names file trains a fresh chain all by itself --
# there's no reload hook that can forget to clear this, and no stale chain can
# outlive the pool it came from. Bounded so a park with many species can't grow
# it without end.
_MARKOV_CACHE = {}
_MARKOV_CACHE_MAX = 64
# id(corpus) -> (the corpus itself, its trained chain). The tuple key below is
# correct but not cheap: building and hashing a tuple of the whole name pool
# costs the length of the pool on EVERY lookup, and a busy litter asks for a
# chain dozens of times per baby. Keeping the corpus object in the value is
# what makes keying on id() safe -- it can't be collected while we hold it, so
# its id can't be handed to a different list underneath us.
_MARKOV_BY_ID = {}


def _markov_chain_for(corpus):
    """The trained chain for `corpus` -- (transitions, starts, corpus_set).

    Training is O(every character in the pool) and used to run on every single
    name minted. That was fine at the birth of one kitten and ruinous the
    moment something asked for names in bulk: 'tidy names' on a 2,273-creature
    park trained the chain 750,000 times and took 38 seconds, past the 20s the
    console waits before it says it couldn't reach the park. Train once, reuse.
    """
    fast = _MARKOV_BY_ID.get(id(corpus))
    if fast is not None and fast[0] is corpus:
        return fast[1]
    try:
        key = tuple(corpus)
    except TypeError:
        key = None
    if key is not None:
        hit = _MARKOV_CACHE.get(key)
        if hit is not None:
            if len(_MARKOV_BY_ID) >= _MARKOV_CACHE_MAX:
                _MARKOV_BY_ID.clear()
            _MARKOV_BY_ID[id(corpus)] = (corpus, hit)
            return hit
    transitions = {}
    starts = []
    for raw in corpus:
        name = (raw or "").strip()
        # Two-char minimum so the second-order chain has at least one
        # seed pair to work from. Single-letter or empty entries skipped.
        if len(name) < 2:
            continue
        starts.append(name[:2])
        padded = name + " "
        for i in range(len(padded) - 2):
            k = padded[i:i + 2]
            nxt = padded[i + 2]
            transitions.setdefault(k, []).append(nxt)
    entry = (transitions, starts, frozenset(corpus))
    if key is not None:
        if len(_MARKOV_CACHE) >= _MARKOV_CACHE_MAX:
            _MARKOV_CACHE.clear()
        _MARKOV_CACHE[key] = entry
    if len(_MARKOV_BY_ID) >= _MARKOV_CACHE_MAX:
        _MARKOV_BY_ID.clear()
    _MARKOV_BY_ID[id(corpus)] = (corpus, entry)
    return entry


def _name_never():
    """Words a generated name must never be.

    The articles and joining words the parser is built out of -- taken from
    tff_vocab so there is one list, not a copy here to drift out of step with
    it. Imported lazily, the way the engine reaches tff_vocab everywhere else.

    AND every species' SEX LABELS, which is the half this used to miss. A
    species can rename its sexes: sprites have no males and females, they have
    wisps. That word then means "this group of sprites" to the parser -- and
    "Wisp" is also in the shared name pool, so the game would now and then
    name a mouse Wisp and quietly make it unreachable. Typing
    'move Wisp to the barn' selected every wisp-sexed sprite instead, and
    answered "no one to move".

    Found because dev/play_smoke.py failed about one run in ten and looked
    like a flaky test. It was not flaky about anything; it was catching this,
    and the rate was just the odds of that name coming up.

    Species NAMES are excluded on the same grounds -- 'Mouse' as a creature's
    name is the same collision one step along -- and it costs the pool almost
    nothing, since a name pool has little use for the word 'mouse'.
    """
    words = set()
    try:
        import tff_vocab
        words |= set(tff_vocab.LEADING_NOISE)
    except Exception:                       # pragma: no cover
        words |= {"the", "a", "an", "to", "in", "of"}
    try:
        for sid, entry in (SPECIES_DATA or {}).items():
            # A loaded species keeps its JSON body under "spec"; the rest of
            # the entry is text pools. Reading the entry directly finds the
            # id and nothing else, which is how a first version of this
            # blocked 'sprite' and still let 'Wisp' through.
            spec = (entry or {}).get("spec") or entry or {}
            for key in ("sex_label_male", "sex_label_female", "name"):
                val = (spec.get(key) or "").strip().lower()
                if val:
                    words.add(val)
                    # 'wisps' is as much a group word as 'wisp'.
                    words.add(val + "s")
            if sid:
                words.add(str(sid).strip().lower())
    except Exception:                       # pragma: no cover
        pass
    return frozenset(words)


def _markov_name_from_corpus(corpus, min_len=3, max_len=12, max_tries=12):
    """Generate a single creature name in the style of `corpus` using a
    second-order character Markov chain. The chain itself is trained once per
    corpus and kept (see _markov_chain_for).

    Returns a generated name on success, or None if the corpus is too
    thin / the chain wandered into a dead end. Caller is expected to
    fall back to plain pool-pick when None comes back.

    Why second-order: first-order produces incoherent gibberish, third-
    order tends to regurgitate the input verbatim. Second-order hits
    the sweet spot where output sounds like the source pool without
    being a copy of it.
    """
    if not corpus:
        return None
    transitions, starts, corpus_set = _markov_chain_for(corpus)
    if not starts or not transitions:
        return None
    for _ in range(max_tries):
        seed = random.choice(starts)
        out = list(seed)
        state = seed
        while len(out) < max_len:
            choices = transitions.get(state)
            if not choices:
                break
            nxt = random.choice(choices)
            if nxt == " ":
                break  # natural end of word
            out.append(nxt)
            state = state[1] + nxt
        # Title-case the first letter (corpus may include lowercase
        # noise) and trim. Reject too-short fragments and any that
        # accidentally exactly match a corpus entry — generated names
        # should feel different from the pool.
        candidate = "".join(out).strip()
        if not candidate:
            continue
        candidate = candidate[0].upper() + candidate[1:]
        if len(candidate) < min_len:
            continue
        if candidate in corpus_set:
            continue
        # Never hand out a name that's a structural word. A short pool of short
        # names makes short fragments, and one roll produced a creature called
        # "The" -- which in a game you play by TYPING is not a cosmetic problem:
        # 'pet The', 'move The to the nook', and every other line that begins
        # with an article become ambiguous with a real animal. Same family of
        # hazard as a park that had 'the' taught as a verb. Cheap to refuse.
        if candidate.lower() in _name_never():
            continue
        return candidate
    return None


def taken_names(state):
    """Every name already in use in this park -- everyone living, plus those
    remembered after heading off to the wild, so a newborn never arrives
    wearing a name the household already knows."""
    names = set()
    try:
        for c in all_creatures(state):
            n = str(c.get("name", "")).strip().lower()
            if n:
                names.add(n)
        for r in state.get("remembered", []):
            n = str(r.get("name", "")).strip().lower()
            if n:
                names.add(n)
    except Exception:
        pass
    return names


# How hard to try for a name nobody has yet, before widening to the shared
# common pool and finally accepting a repeat.
_NAME_TRIES = 24
# Random picks from the shared common pool to try before filtering all of it.
_COMMON_TRIES = 12


def _species_name_pool(species_id, sex):
    """The names a species carries for `sex`, or [] if it has none."""
    species = SPECIES_DATA.get(species_id) or {}
    return species.get("name_pool_f" if sex == "F" else "name_pool_m") or []


def random_creature_name(species_id, sex, avoid=()):
    """A name for a new creature. `avoid` is the names already in use (see
    `taken_names`): we re-roll rather than hand out a duplicate.

    This is what stops a small name list producing the same creature over and
    over. Markov blends a species' own names, but on a thin pool the chain keeps
    landing on the same few high-probability blends -- one real park had eight
    creatures called Willover and six called Clow. Re-rolling spreads it across
    the whole space the chain can reach. If the species' own names genuinely
    can't yield a fresh one, we widen to the shared common pool rather than
    repeat; only if THAT is exhausted do we allow a duplicate (better a repeat
    than no name)."""
    avoid = {str(a).strip().lower() for a in (avoid or ()) if str(a).strip()}
    # Words the parser is built from are never available as names, whatever
    # they came from. The Markov path guards itself, but that isn't enough:
    # "An", "Her", "In", "My" and "The" are all real entries in the shared
    # given-name pool, so a plain pick could hand out a creature called The.
    # In a game you play by typing, 'pet The' and 'move In to the yard' stop
    # being readable, with a real animal behind the ambiguity. Folding them
    # into `avoid` covers every route out of this function at once.
    avoid = avoid | _name_never()
    if avoid:
        # A species' OWN written names come FIRST, even when it blends.
        #
        # In "markov" mode _mint_creature_name always returns a blend if it can
        # make one, so the pool was only ever a fallback that never came up:
        # 0 of 500 AI names were one of the 108 the keeper wrote, and a kin would
        # never have met a Vesper or a Syzygy among its own Stellar-Owls. The
        # names people write are the good ones -- blending exists to carry on
        # AFTER them, not instead of them.
        own = _species_name_pool(species_id, sex)
        fresh_own = [n for n in own if n.strip().lower() not in avoid]
        if fresh_own:
            return random.choice(fresh_own)
        for _ in range(_NAME_TRIES):
            name = _mint_creature_name(species_id, sex)
            if name and name.strip().lower() not in avoid:
                return name
        pool = NAMES_COMMON_F if sex == "F" else NAMES_COMMON_M
        # Try a handful of plain random picks before filtering the whole pool.
        # A big common list is mostly unused -- with 63,000 names and 2,300
        # creatures a random pick is free about 96% of the time, so one name
        # costs one or two comparisons instead of sixty-three thousand. The
        # full filter still runs when those picks collide, which is what
        # happens as the pool genuinely fills up, so the answer never changes.
        for _ in range(_COMMON_TRIES):
            name = random.choice(pool) if pool else None
            if name and name.strip().lower() not in avoid:
                return name
        fresh = [n for n in pool if n.strip().lower() not in avoid]
        if fresh:
            return random.choice(fresh)
    # Last resort, with every pool exhausted: better a repeat than no name --
    # but never a structural word, which is worse than a repeat.
    last = _mint_creature_name(species_id, sex)
    if last and last.strip().lower() in _name_never():
        return "Newcomer"
    return last


def _mint_creature_name(species_id, sex):
    """One roll of a name for `species_id` -- the species' own pool (blended by
    Markov when it's set to that), falling back to the shared common names and
    finally a placeholder. No uniqueness logic here; see random_creature_name."""
    species = SPECIES_DATA.get(species_id)
    if species:
        pool = species.get("name_pool_f" if sex == "F" else "name_pool_m", [])
        # Per-species opt-in: when `name_generation` is "markov", roll a
        # generated name first and fall back to a plain pool pick if the
        # chain didn't produce anything usable. Default ("pool" or
        # missing) preserves the original behaviour for modder species
        # that haven't opted in.
        spec = species.get("spec", {})
        mode = (spec.get("name_generation") or "pool").lower()
        if mode == "markov":
            generated = _markov_name_from_corpus(pool)
            if generated:
                return generated
        if pool:
            return random.choice(pool)
    # Species pool is empty — return a species-neutral placeholder
    # rather than the cat-default NAMES_F/M pool. Falling back to cat
    # names silently bled "Smokey", "Daisy", etc. into any species
    # whose name pool happened to be empty at creature-creation time
    # (e.g. a brand-new species saved before its pools were filled
    # in). The placeholder makes it obvious the creature needs a name.
    # Before the placeholder, try the shared common names -- a real name beats
    # "Visitor", and this is exactly what that pool is for.
    pool = NAMES_COMMON_F if sex == "F" else NAMES_COMMON_M
    if pool:
        return random.choice(pool)
    generic = (
        "Newcomer", "Visitor", "Wanderer", "Stranger", "Friend",
        "Guest", "Drifter", "Pilgrim", "Traveler", "Sojourner",
        "Roamer", "Rambler", "Foundling", "Arrival", "Newbie",
    )
    return random.choice(generic)


def random_description(species_id="cat", colors=None):
    """Pick a description from the species' pool, with optional
    color substitution. If `colors` is a list of strings (typically
    the creature's two colors), `{color}` and `{color2}` placeholders
    in the chosen template get filled in. Templates without
    placeholders pass through unchanged. Empty colors list = the
    placeholders are left as empty strings, with double-spaces and
    leading articles tidied up afterward so the prose still reads.
    """
    species = SPECIES_DATA.get(species_id)
    if species:
        descs = species.get("descriptions", [])
    else:
        descs = []
    # No species-side cat fallback — silently substituting cat
    # descriptions ("A sleepy tabby…") for any species with an empty
    # description pool was the same class of bug as the names
    # fallback. Empty pool = empty description; the player can fill
    # the pool in and re-create or accept the blank.
    if not descs:
        return ""
    template = random.choice(descs)
    if "{" not in template:
        return template
    color_kwargs = {"color": "", "color2": "", "color3": ""}
    if colors:
        # Cycle through the available colors so {color2} differs from
        # {color} when the creature has two; {color3} reuses if there's
        # only one. Pads with empty strings so missing placeholders
        # vanish gracefully.
        for i, c in enumerate(colors[:3]):
            color_kwargs[f"color{i+1}" if i else "color"] = c
        if not color_kwargs["color2"] and colors:
            color_kwargs["color2"] = colors[0]
        if not color_kwargs["color3"] and colors:
            color_kwargs["color3"] = colors[-1]
    try:
        out = _accept_any_placeholder_brackets(template).format(**color_kwargs)
    except (KeyError, IndexError):
        # Template uses placeholders we don't pass — fall back to
        # raw template rather than crash. Modder typo guard.
        return template
    # Tidy up artifacts from empty substitutions: collapse double
    # spaces and "a  cat" / "the  rabbit" patterns into something
    # readable.
    out = re.sub(r"\s{2,}", " ", out).replace(" ,", ",").replace(" .", ".")
    return out.strip()


def species_color_pool(species_id):
    """Return the list of colors for a species, or an empty list if
    none configured. Reads from SPECIES_DATA so the species editor's
    in-session edits are picked up immediately.
    """
    species = SPECIES_DATA.get(species_id)
    if not species:
        return []
    return list(species.get("colors") or [])


def roll_creature_colors(species_id, parents=None):
    """Pick the two colors for a new creature. With no parents, both
    colors come from the species' pool (or empty if the pool is empty).
    With parents, the baby gets one color from each parent slot —
    each slot has `color_mutation_chance` of a fresh pool roll
    instead, modelling a recessive ancestor.

    `parents` is an iterable of creature dicts; we look at each
    parent's `colors` field. Missing-colors parents fall back to
    pool rolls for that slot. Returns a list of two strings (or
    fewer if the pool is empty AND no parents have colors).
    """
    pool = species_color_pool(species_id)
    if parents is None or not parents:
        if not pool:
            return []
        if len(pool) == 1:
            return [pool[0], pool[0]]
        return [random.choice(pool), random.choice(pool)]

    mutation_chance = float(SETTINGS.get("color_mutation_chance", 0.05) or 0)
    parent_color_lists = [list(p.get("colors") or []) for p in parents]

    def _slot_color(parent_idx):
        # 1. Mutation roll: fresh pool pick (only if pool has any).
        if pool and random.random() < mutation_chance:
            return random.choice(pool)
        # 2. Try the matching parent's color list.
        if parent_idx < len(parent_color_lists):
            pc = parent_color_lists[parent_idx]
            if pc:
                return random.choice(pc)
        # 3. Fall back to any parent's colors.
        all_parent_colors = [c for pc in parent_color_lists for c in pc]
        if all_parent_colors:
            return random.choice(all_parent_colors)
        # 4. Last-ditch: species pool.
        if pool:
            return random.choice(pool)
        return None

    out = [_slot_color(0), _slot_color(1)]
    return [c for c in out if c]


def format_creature_colors(creature):
    """Render a creature's two colors as a friendly phrase for UI:
    'ginger and white', or 'ginger' if only one is set, or '' if
    none. The detail panel hides the Colour line when this returns
    empty so we don't show a blank label.
    """
    colors = creature.get("colors") or []
    colors = [c for c in colors if c]
    if not colors:
        return ""
    if len(colors) == 1:
        return colors[0]
    if len(colors) == 2 and colors[0] == colors[1]:
        return colors[0]
    return " and ".join(colors)


def parse_disability_entry(raw):
    """Parse one line from `disabilities.txt` into (description, flags).

    Lines look like:
        Born blind.                       → ("Born blind.", set())
        Three legs. | ok                  → ("Three legs.", {"ok"})
        Heart condition. | no_produce     → ("Heart condition.", {"no_produce"})
        Combined. | ok | no_produce       → ("Combined.", {"ok", "no_produce"})

    Recognized flags (default behaviour applies when the flag is absent):
      * ``ok`` — this disability does NOT block emigration to the wild
        (default: it does — disability is the reason the village/sanctuary
        exists; modders mark exceptions with ``| ok``).
      * ``no_produce`` — this disability blocks elder production
        (default: it doesn't — modders mark blockers with
        ``| no_produce``).

    Unrecognized flags are dropped silently so future flags can be
    introduced without crashing older saves' parsing. Lower-cased on
    parse so the user's casing doesn't matter.
    """
    parts = [p.strip() for p in (raw or "").split("|")]
    description = parts[0]
    recognized = {"ok", "no_produce"}
    flags = {p.lower() for p in parts[1:] if p.lower() in recognized}
    return description, flags


def _species_disabilities_parsed(species_id):
    """Return the species' disabilities pool as a list of (desc, flags)
    tuples, computed lazily and cached on the species record. Falls back
    to an empty list if the species or its pool is missing.
    """
    species = SPECIES_DATA.get(species_id)
    if not species:
        return []
    cached = species.get("disabilities_parsed")
    if cached is not None:
        return cached
    pool = species.get("disabilities") or []
    parsed = [parse_disability_entry(line) for line in pool if line]
    species["disabilities_parsed"] = parsed
    return parsed


def disability_blocks_emigration(species_id, description):
    """True if a creature with this disability description should stay
    in the village (the sanctuary) rather than auto-emigrate to the
    wild. Default behaviour: yes — disability is the design's stated
    reason for the village to exist. Modders flip this per disability
    line by appending ``| ok`` in the species' disabilities.txt.

    A description that isn't found in the pool (e.g. modder removed
    the line after a creature already had it) defaults to "stays" —
    the creature still has the disability on their record.
    """
    if not description:
        return False
    for desc, flags in _species_disabilities_parsed(species_id):
        if desc == description:
            return "ok" not in flags
    return True  # unknown description: keep them safe in the village


def disability_blocks_production(species_id, description):
    """True if this disability prevents the elder-production roll from
    succeeding for this creature. Default: doesn't block. Modders mark
    blockers per-line with ``| no_produce``.
    """
    if not description:
        return False
    for desc, flags in _species_disabilities_parsed(species_id):
        if desc == description:
            return "no_produce" in flags
    return False


def maybe_disability(species_id, chance_mult=1.0):
    """Roll the species' `disability_chance` and return one description
    from its disabilities pool if it hits — else None.

    `chance_mult` is applied to the per-species rate at roll time. It's
    used to model inbreeding depression — when parents are related, the
    breeding code passes a >1 multiplier so the same disability pool just
    gets sampled more often. This does NOT change what disability means
    in the game; the design intent below is unchanged.

    Design intent (read this before tweaking the call sites or adding
    "balance" logic that gates anything by disability):

      Disability is a respectful representation feature, not a debuff.
      A creature with a disability can pair, breed, raise babies, take
      affection, age, and be adopted exactly like any other creature.
      No mechanical penalty applies — not to fertility, not to care
      meters, not to affection decay, not to anything. The only place
      `cat["disability"]` will be consulted (once the wild ships in a
      future round) is auto-emigration: disabled creatures stay in the
      village rather than auto-leaving for the wild, because some folks
      need a home that knows them. That's the entire mechanical effect.

      The CONTENT of disability descriptions is written by the
      user/modder in `assets/text/species/<id>/disabilities.txt`.
      Shipped species default to `disability_chance: 0` and an empty
      pool — modders opt in per-species when they're ready to write
      respectful, factual descriptions for that species.
    """
    species_spec = SPECIES_DATA.get(species_id, {}).get("spec", {})
    chance = float(species_spec.get("disability_chance", 0) or 0) * chance_mult
    chance = min(max(chance, 0.0), 1.0)
    if chance <= 0:
        return None
    if random.random() >= chance:
        return None
    parsed = _species_disabilities_parsed(species_id)
    if not parsed:
        return None
    # Pick a parsed entry and store only the description text on the
    # creature — flags are looked up from the pool at runtime via the
    # disability_blocks_* helpers, so the cat's record stays clean.
    description, _flags = random.choice(parsed)
    return description if description else None


def random_pet_response(species_id, cat_name):
    # No species-side cat fallback — third member of the cat-leak
    # family (after random_creature_name and random_description). When
    # the species id is missing from SPECIES_DATA (stale id on a
    # creature, etc.) we used to fall through to the module-level
    # PET_RESPONSES, which is mirrored from cat at startup. That
    # silently bled "{name} purrs softly" into other species. Empty
    # pool now returns "" — silent rather than wrong.
    species = SPECIES_DATA.get(species_id)
    pool = species.get("pet_responses", []) if species else []
    if not pool:
        return ""
    template = random.choice(pool)
    return _fill_name(template, cat_name)


def _fill_name(template, cat_name):
    """Put the creature's name into a written line.

    Accepts [name] as well as {name}. The files say {name} and every shipped
    pool uses it, but square brackets are what a person reaches for when
    they're writing a fill-in-the-blank by hand -- the keeper wrote a whole set of
    star responses as "[name] pulses a little brighter", and every one of them
    would have printed those five characters at them, forever, with nothing to
    say why. Nothing else in these pools uses square brackets, so accepting
    both costs nothing and saves a silent disappointment.
    """
    text = _accept_any_placeholder_brackets(str(template))
    try:
        return text.format(name=cat_name)
    except (KeyError, IndexError):
        return text


# ===== User-editable text assets =====
# TEXT_DIR moved up top with the other path constants; see USER_DATA_DIR
# block. This stub kept here for orientation when scrolling the file.

# ===== Announcements live in tff_announcements.py =====
# The templates + formatter were lifted into their own file so a wording bug
# is one small file to look at. Pull every name across (including the
# _underscore helpers a plain star-import skips) so the unqualified
# references here and in the UI keep resolving. ANNOUNCEMENTS comes across as
# a reference to the SAME dict tff_announcements mutates in place -- never
# rebind it.
import tff_announcements
globals().update({_k: _v for _k, _v in vars(tff_announcements).items()
                  if not _k.startswith("__")})


_TEXT_FILE_HEADERS = {
    # Species-specific headers — resolved through _resolve_text_file_header
    # at write time. Available substitutions: {species_name} (lowercase,
    # e.g. "cat"), {species_name_cap} (capitalised, e.g. "Cat"),
    # {sex_label_female_paren} / {sex_label_male_paren} (a parenthetical
    # like " (sow)" or " (doe)" when the species uses a non-default sex
    # label, empty string when the species just uses "female" / "male").
    # The literal token {{name}} renders as `{name}` in the output — that
    # one is a *runtime* placeholder for the creature's name, not a
    # write-time substitution.
    "names_female.txt": (
        "Female {species_name}{sex_label_female_paren} names. One per line.\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
    "names_male.txt": (
        "Male {species_name}{sex_label_male_paren} names. One per line.\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
    "descriptions.txt": (
        "{species_name_cap} descriptions. One per line.\n"
        "Each new {species_name} is given a random description from this pool when born.\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
    "pet_responses.txt": (
        "Pet responses. One per line. {{name}} is replaced with the {species_name}'s name.\n"
        "Picked at random each time you pet a {species_name}.\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
    "colors.txt": (
        "Colors for {species_name_cap}s. One per line.\n"
        "\n"
        "Each new {species_name} is born with two colors — one inherited\n"
        "from each parent. If both parents are present in the save, the\n"
        "baby gets one color from each; otherwise both come from this\n"
        "pool. There's a small chance per color (Settings: Color\n"
        "mutation chance) that a baby gets a fresh roll from this pool\n"
        "instead of inheriting — like a recessive ancestor trait.\n"
        "\n"
        "Descriptions can reference {{color}} and {{color2}} — see\n"
        "descriptions.txt. Placeholders fill in at birth from the\n"
        "creature's two colors, so they stay stable forever after.\n"
        "Empty pool = no colors; the detail panel hides the Colour\n"
        "line rather than showing it blank.\n"
        "\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
    "disabilities.txt": (
        "Disabilities — physical or sensory differences this species can be\n"
        "born with. One per line.\n"
        "\n"
        "This is a respectful representation feature, not a debuff. Disabled\n"
        "creatures pair, breed, age, and are loved like any other. The\n"
        "only systemic effect (when the wild ships) is that disabled\n"
        "creatures stay in the village rather than auto-emigrating —\n"
        "some folks need a home that knows them.\n"
        "\n"
        "Write factual, neutral language — descriptions, not pity-trips.\n"
        "Examples to start from (delete or keep): 'Born blind.',\n"
        "'Three legs.', 'Doesn't see well in dim light.'\n"
        "\n"
        "Optional flags after a description, separated by ' | '. Default\n"
        "behaviour applies when the flag is absent:\n"
        "  '| ok'         = this disability does NOT keep the creature in\n"
        "                   the village. They can auto-emigrate to the\n"
        "                   wild like undisabled creatures.\n"
        "                   (Default: they stay in the village.)\n"
        "  '| no_produce' = elder production is blocked for creatures with\n"
        "                   this disability.\n"
        "                   (Default: they produce normally.)\n"
        "Combine flags freely. Example: 'Heart condition. | no_produce'\n"
        "\n"
        "The roll fires at every creature's creation; chance is the species'\n"
        "disability_chance (set in the species spec or via the Mods menu's\n"
        "species editor). Default is 0 — opt in per species when you've\n"
        "decided what to write.\n"
        "\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
    "items_common.txt": (
        "Common items found while digging in the park. One per line.\n"
        "Used as building materials for new rooms.\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
    "items_uncommon.txt": (
        "Uncommon items found while digging in the park. One per line.\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
    "objects.txt": (
        "Practical objects found while digging in the park.\n"
        "Format: name | description (one per line).\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
    "treasures.txt": (
        "Rare named treasures found while digging in the park.\n"
        "Format: name | description (one per line).\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
    "closeness.txt": (
        "Closeness — how the park notices two creatures who belong\n"
        "together. One line per entry.\n"
        "\n"
        "Use {name} and {other} where the two creatures go:\n"
        "    {name} is curled up next to {other}.\n"
        "\n"
        "The same lines cover partners, friends, parents, children and\n"
        "siblings, so write them so they'd be true of any two creatures\n"
        "who are close. A line with no {name} or {other} is fine too.\n"
        "\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Say 'reload' in the game (or restart) to pick up changes."
    ),
    # The per-species twin of closeness.txt. Kept as its own header key
    # because both files are called closeness.txt and only differ by which
    # folder they sit in — the lookup is by filename, so they'd collide.
    "closeness_species.txt": (
        "How {species_name_cap}s are close to each other. One line per\n"
        "entry.\n"
        "\n"
        "Use {{name}} and {{other}} where the two {species_name}s go:\n"
        "    {{name}} wheeks, and {{other}} answers from the next hutch.\n"
        "\n"
        "This file is for the things only a {species_name} does. The park's\n"
        "own closeness.txt has lines that fit any animal — curling up\n"
        "together, keeping close. Those are fine for most creatures, and\n"
        "wrong for some: a fish can't shuffle over to sit with anyone.\n"
        "\n"
        "LEAVE THIS EMPTY and {species_name_cap}s use the park's lines, the\n"
        "way they always have. Write even one line here and the park uses\n"
        "yours for this species instead. Nothing is lost either way.\n"
        "\n"
        "The same lines cover partners, friends, parents, children and\n"
        "siblings, so write them so they'd be true of any two {species_name}s\n"
        "who are close.\n"
        "\n"
        "Lines starting with # are ignored. Empty lines are skipped.\n"
        "Say 'reload' in the game (or restart) to pick up changes."
    ),
    "ambient.txt": (
        "Ambient observations — short, neutral one-liners the game says\n"
        "during quiet stretches when nothing else is happening. One per\n"
        "line.\n"
        "\n"
        "These fire on a slow timer (Settings: Ambient interval) and only\n"
        "if no other announcement has happened recently (Ambient quiet\n"
        "time). Toggle Tools → Ambient observations off to silence them\n"
        "entirely. Lines starting with # are ignored. Empty lines are\n"
        "skipped.\n"
        "\n"
        "Write whatever fits the tone of your save — short, gentle,\n"
        "noun-phrasey works best. The game doesn't substitute creature\n"
        "or room names into these (they're meant to be ambient — true\n"
        "of the world rather than tied to a particular character).\n"
        "\n"
        "Save the file and restart Time for Family to pick up changes."
    ),
}



def _accept_any_placeholder_brackets(text):
    """Let a hand-written pool line use {name}, [name] or <name> alike.

    The words themselves live in park_words/placeholders.txt, so this reads the
    park's own file rather than a second copy of the list. tff_vocab is imported
    lazily for the same reason the parser's noise words are -- the engine must
    not depend on it at import time. Best-effort: a missing or unreadable file
    falls back to the shipped words, because a line going out with its brackets
    showing is the failure this exists to stop.
    """
    try:
        import tff_vocab
        return tff_vocab.normalize_placeholders(
            text, tff_vocab.placeholder_words(TEXT_DIR / "park_words",
                                              seed=False))
    except Exception:
        try:
            import tff_vocab
            return tff_vocab.normalize_placeholders(text)
        except Exception:
            return text


def _resolve_text_file_header(fname, species_spec=None):
    """Look up the header for a text file and substitute species-aware
    placeholders. For park-wide files (items_common, treasures, ambient,
    etc.) the template has no placeholders and is returned unchanged. For
    per-species files the template is filled with the species' name and
    sex labels — so a hedgehog's auto-created names_female.txt reads
    'Female hedgehog (sow) names…' and a cat's reads 'Female cat names…'
    (no parenthetical when the sex label is just 'female' or 'male').
    """
    template = _TEXT_FILE_HEADERS.get(fname, "")
    if not template:
        return ""
    if species_spec is None or "{species_name}" not in template:
        # Park-wide file, or template has no species placeholders. Return
        # as-is — but if there's no spec, we can't safely call .format()
        # on a template that does have placeholders, so guard accordingly.
        return template
    species_name = (species_spec.get("name") or species_spec.get("id") or "creature").lower()
    species_name_cap = species_name.capitalize()
    fem_label = (species_spec.get("sex_label_female") or "female").strip().lower()
    mal_label = (species_spec.get("sex_label_male") or "male").strip().lower()
    fem_paren = "" if fem_label in ("female", "f", "") else f" ({fem_label})"
    mal_paren = "" if mal_label in ("male", "m", "") else f" ({mal_label})"
    return template.format(
        species_name=species_name,
        species_name_cap=species_name_cap,
        sex_label_female_paren=fem_paren,
        sex_label_male_paren=mal_paren,
    )


def tidy_pool_line(line):
    """Clean roleplay markup off one text-pool line.

    A kin writing a species' pet responses writes the way it talks: wrapped in
    asterisks (*nuzzles your cheek*) and sometimes with the '> ' it uses to
    mark a command. Read back verbatim, an owl's every response arrives with
    stray punctuation in it.

    Strips a leading '> ' and a matched pair of asterisks (or underscores)
    around the WHOLE line. Deliberately leaves anything mid-sentence alone --
    emphasis inside a line is the author's, and only the wrapper is noise.
    """
    s = (line or "").strip()
    while s[:1] == ">":
        s = s[1:].lstrip()
    for mark in ("**", "*", "_"):
        if len(s) > 2 * len(mark) and s.startswith(mark) and s.endswith(mark):
            inner = s[len(mark):-len(mark)]
            if mark not in inner:          # a matched WRAPPER, not two phrases
                s = inner.strip()
                break
    return s


def _read_lines(path, defaults):
    if not path.exists():
        return list(defaults)
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = [
                tidy_pool_line(line) for line in f
                if line.strip() and not line.strip().startswith("#")
            ]
            lines = [ln for ln in lines if ln]
    except OSError:
        return list(defaults)
    return lines if lines else list(defaults)


def affordances_of(item_name):
    """{relation: how many fit} for a named object, or {} if it offers none."""
    for entry in OBJECTS:
        if entry.get("name", "").lower() == (item_name or "").strip().lower():
            return dict(entry.get("affords") or {})
    return {}


def _read_named_lines(path, defaults_pairs):
    """Parse 'name | description' lines into a list of {name, description} dicts.
    `defaults_pairs` is a list of (name, description) tuples used as fallback.
    """
    # Tolerates 2- and 3-tuples: the third field is what a thing affords.
    fallback = [{"name": e[0], "description": e[1],
                 **({"affords": parse_affordances(e[2])} if len(e) > 2 else {})}
                for e in defaults_pairs]
    if not path.exists():
        return list(fallback)
    try:
        result = []
        with open(path, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                # name | description | what you can put on/in it
                #
                # The third field is OPTIONAL and new (2026-09-01). A
                # two-field line -- which is every line anybody has written so
                # far -- parses exactly as it always did and affords nothing.
                # `partition` would have folded a third field into the
                # description, so this splits properly and takes the first two.
                parts = [p.strip() for p in line.split("|")]
                name = parts[0]
                desc = parts[1] if len(parts) > 1 else ""
                affords = parse_affordances(parts[2] if len(parts) > 2 else "")
                if name:
                    entry = {"name": name, "description": desc}
                    if affords:
                        entry["affords"] = affords
                    result.append(entry)
    except OSError:
        return list(fallback)
    return result if result else list(fallback)


def _write_default_file(path, header, defaults):
    with open(path, "w", encoding="utf-8") as f:
        for header_line in header.splitlines():
            f.write(f"# {header_line}\n")
        f.write("\n")
        for entry in defaults:
            if isinstance(entry, tuple):
                # (name, description) or (name, description, affords).
                # The third field is optional everywhere: a 2-tuple writes
                # exactly the two-field line it always did.
                name, desc = entry[0], entry[1]
                affords = entry[2] if len(entry) > 2 else ""
                if affords:
                    f.write(f"{name} | {desc} | {affords}\n")
                elif desc:
                    f.write(f"{name} | {desc}\n")
                else:
                    f.write(f"{name}\n")
            else:
                f.write(entry + "\n")


def _handed_over_path():
    """Where we record what the game has already offered this park."""
    return USER_DATA_DIR / "_shipped_content.json"


def hand_over_new_shipped_content():
    """Give a park that already exists any species or room type the game has
    started shipping since. Returns {"species": [ids], "room_types": [ids]}
    for whatever actually arrived.

    **The gap this closes.** ensure_user_data_dir fills in whole missing
    subtrees and stops there: `user_data/types/species` exists, so it skips it
    and never looks inside. A species added to assets/ therefore reached
    nobody who had ever played -- not its spec, not its names, not the animal
    at all -- and the only route in was somebody copying files by hand. The keeper
    asked for the obvious thing: take whatever is in the folder.

    **Why the obvious thing needs a memory.** Deleting a species removes it
    from user_data. A pass that simply copies anything missing would put it
    back on the next launch, and the next, and the next. So this keeps a record
    of every id it has ever handed over: an id in the record and absent from
    the park was DELETED and stays deleted; an id in neither is genuinely new.

    **The cautious first run is load-bearing**, exactly as it is for
    announcements and for the text top-up. With no record yet we cannot tell a
    species you deleted from one you never had, so we write the record and
    hand over nothing. That makes this strictly better than what came before
    and never worse: a park that is missing something today goes on missing it
    (copy it in by hand, as always), and everything shipped from now on
    arrives by itself.

    Never overwrites. A file you already have is yours, untouched.
    """
    out = {"species": [], "room_types": []}
    record, first_run = {}, False
    path = _handed_over_path()
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            record, first_run = {}, True
    except (OSError, ValueError):
        first_run = True

    # (kind, shipped specs, live specs, shipped text dir, live text dir)
    kinds = [
        ("species", ASSETS_TYPES_DIR / "species", TYPES_DIR / "species",
         ASSETS_TEXT_DIR / "species", TEXT_DIR / "species"),
        ("room_types", ASSETS_TYPES_DIR / "room_types",
         TYPES_DIR / "room_types", None, None),
    ]
    for kind, src_dir, dest_dir, src_text, dest_text in kinds:
        known = set(record.get(kind) or [])
        if not src_dir.exists():
            record[kind] = sorted(known)
            continue
        for spec in sorted(src_dir.glob("*.json")):
            sid = spec.stem
            if first_run or sid in known:
                known.add(sid)          # already yours, or already refused
                continue
            known.add(sid)
            try:
                dest_dir.mkdir(parents=True, exist_ok=True)
                if not (dest_dir / spec.name).exists():
                    shutil.copy2(spec, dest_dir / spec.name)
                # Its words come with it. Without them a new animal arrives
                # with no names, no descriptions and no needs -- which reads
                # exactly like a broken install.
                if src_text is not None:
                    words = src_text / sid
                    if words.is_dir():
                        dest_words = dest_text / sid
                        dest_words.mkdir(parents=True, exist_ok=True)
                        for f in sorted(words.glob("*.txt")):
                            if not (dest_words / f.name).exists():
                                shutil.copy2(f, dest_words / f.name)
                out[kind].append(sid)
            except OSError:
                known.discard(sid)      # couldn't land it; offer again later
        record[kind] = sorted(known)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    except OSError:
        pass                            # a park that can't record just retries
    return out


def ensure_user_data_dir():
    """Populate user_data/ from shipped assets/ on first launch (or after
    a folder gets nuked). Idempotent — only fills what's missing.

    Layout after this runs:

        assets/text/, assets/types/   read-only "factory" copies
        user_data/text/, .../types/   live, editable, what the game
                                       actually reads and writes

    A first-time player ends up with both. A returning player who
    pre-dates this refactor gets a one-time migration: their existing
    assets/text/ + assets/types/ (which they may have edited via the
    in-game tools) get copied to user_data/ so nothing is lost; from
    then on the editors only touch user_data/.

    The shipped assets/ tree is never written to by the game after
    this. Players who want to revert a species or room type to its
    factory default can just copy the file back from assets/.
    """
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    pairs = [
        (ASSETS_TEXT_DIR, TEXT_DIR),
        (ASSETS_TYPES_DIR, TYPES_DIR),
    ]
    for src, dest in pairs:
        if not src.exists():
            # No shipped templates to copy. The game's auto-creation
            # paths (ensure_text_assets, the species editor's Save)
            # will populate dest from defaults as needed.
            dest.mkdir(parents=True, exist_ok=True)
            continue
        if not dest.exists():
            shutil.copytree(src, dest)
            continue
        # dest exists — fill in any subtrees the user is missing
        # without clobbering anything they have. shutil.copytree's
        # dirs_exist_ok needs Python 3.8+; TFF requires a newer
        # interpreter than that, so we can use it directly.
        for child in src.iterdir():
            target = dest / child.name
            if target.exists():
                continue
            if child.is_dir():
                shutil.copytree(child, target)
            else:
                shutil.copy2(child, target)
    # ...and one level further down, where the whole-subtree rule above can't
    # reach: a species or room type the game started shipping after this park
    # was made. That needs a memory of what has already been offered, so a
    # species somebody deleted doesn't climb back in every launch. See
    # hand_over_new_shipped_content.
    try:
        hand_over_new_shipped_content()
    except Exception:                   # pragma: no cover
        pass                            # never let this stop a park opening


def _migrate_flat_text_files():
    """Move pre-multi-species flat text files into assets/text/species/cat/.

    Older versions of Time for Family kept names_female.txt etc. directly in
    assets/text/. Now each species has its own subdirectory. If we see the
    old layout, move files into the cat subfolder once. Park-wide files
    (items_common, treasures, etc.) stay in assets/text/.
    """
    species_cat_dir = TEXT_DIR / "species" / "cat"
    species_cat_dir.mkdir(parents=True, exist_ok=True)
    for fname in ("names_female.txt", "names_male.txt", "descriptions.txt", "pet_responses.txt"):
        old_path = TEXT_DIR / fname
        new_path = species_cat_dir / fname
        if old_path.exists() and not new_path.exists():
            old_path.rename(new_path)


def _backfill_recipe_commons():
    """Un-break room recipes on EXISTING parks.

    Building materials come from user_data/text/items_common.txt, which is
    only seeded (from DEFAULT_ITEMS_COMMON) when it doesn't yet exist. So a
    common item added to the defaults AFTER a park was first played never
    reaches that park's pool -- and any room whose recipe needs it becomes
    unbuildable. That's exactly what happened to the Glade (moss / dewdrop /
    mushroom cap / pinecone): the room type, the species, and the recipe all
    shipped, but the materials weren't diggable on older saves.

    Fix: for an existing pool, append any DEFAULT_ITEMS_COMMON item that (a) a
    room recipe actually requires and (b) the file lacks. We touch ONLY
    recipe-required items, so a modder's cosmetic removals are left alone; we
    only ever append (never remove or reorder), so hand edits survive; and
    once added the item is present, so this is a no-op on every later launch.

    Relies on ROOM_TYPES already being loaded (load_types runs before
    load_text_assets in the real app); if it isn't, `needed` is empty and this
    safely does nothing.
    """
    path = TEXT_DIR / "items_common.txt"
    if not path.exists():
        return
    have = {c.lower() for c in _read_lines(path, [])}
    needed = set()
    for spec in ROOM_TYPES.values():
        for item in get_room_recipe(spec):
            if not item.startswith("_"):        # skip pseudo-keys (_any_common)
                needed.add(item.lower())
    missing = [it for it in DEFAULT_ITEMS_COMMON
               if it.lower() in needed and it.lower() not in have]
    if not missing:
        return
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n# Backfilled: these are required by a room recipe and were "
                "added to the game after this file was first written.\n")
        for it in missing:
            f.write(it + "\n")


# ---- keeping shipped word lists in step with parks that already exist ----
#
# A player's text file is THEIRS. The game seeds it once and never writes over
# it, because overwriting would eat their edits. The price of that rule is that
# a park made a year ago never hears about a word, a treasure or a name the
# game has started shipping since: the keeper's park had ten treasures while the
# game shipped twenty-four, and there was no way to find that out from inside
# the game.
#
# So we remember what we last SHIPPED -- a baseline, kept under text/_shipped/
# -- and top a file up with the entries that are new since then. An entry the
# player DELETED was in the baseline, so it is never "new" and never creeps
# back. An entry they REWORDED keeps their wording, because entries are matched
# by their key (the word or name on the left), not by the whole line.
#
# The cautious branch is load-bearing, exactly as it is for announcements: with
# no baseline -- the first run after this landed, or a player who deleted
# theirs -- NOTHING is added and the baseline is simply recorded. Without proof
# of what a file started from, staying out of the way beats being helpful.
SHIPPED_BASELINE_DIRNAME = "_shipped"

SHIPPED_TOP_UP_NOTE = ("Added to the game after this file was written. Yours "
                       "to keep, reword, or delete.")


def entry_key(line):
    """The identity of one line in a player-editable list.

        old key | Doesn't seem to fit anything    ->  'old key'
        welcome = adopt                           ->  'welcome'
        Marigold                                  ->  'marigold'

    Keying on the left-hand part is what lets someone reword a description, or
    switch a word off with 'word = off', without the game deciding their entry
    is missing and adding the shipped one back alongside it.
    """
    text = (line or "").strip()
    for sep in ("|", "="):
        if sep in text:
            text = text.split(sep, 1)[0]
            break
    return text.strip().lower()


def _entry_lines(text):
    """The real entries in a file's text -- comments and blank lines dropped."""
    return [ln.strip() for ln in (text or "").splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


def shipped_baseline_path(live_path):
    """Where the record of what-we-last-shipped for `live_path` lives."""
    live_path = Path(live_path)
    try:
        rel = live_path.relative_to(TEXT_DIR)
    except ValueError:
        return live_path.with_name(live_path.name + ".shipped")
    return TEXT_DIR / SHIPPED_BASELINE_DIRNAME / rel


def _refresh_untouched_entries(live_path, shipped, baseline_lines):
    """Bring lines the player never touched up to today's shipped wording.

    The twin of the announcements refresh, and it exists for the same reason:
    without it, a fix to clumsy or plain wrong wording never reaches a park
    that already exists. Adding can't do that job -- an entry the player
    already has is never "new", so a reworded description stayed stale forever.

    Same proof, and it has to be the same proof: the player's whole line still
    byte-for-byte what we last shipped -> ours to fix. Different by so much as
    a comma -> theirs, hands off, permanently. Their file's ORDER, comments and
    blank lines are untouched either way; only the text of a matching line
    changes, in place.

    Silent on purpose. A brand-new entry is announced with a comment because it
    is a thing they've gained; correcting our own wording is not news.

    Returns the keys refreshed.
    """
    baseline_by_key = {}
    for line in baseline_lines:
        key = entry_key(line)
        if key:
            baseline_by_key.setdefault(key, line)
    shipped_by_key = {}
    for line in shipped:
        key = entry_key(line)
        if key:
            shipped_by_key.setdefault(key, line)

    raw = live_path.read_text(encoding="utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.splitlines()
    refreshed = []
    for i, line in enumerate(lines):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        key = entry_key(text)
        if not key or key not in baseline_by_key or key not in shipped_by_key:
            continue
        now = shipped_by_key[key]
        if text == baseline_by_key[key] and text != now:
            lines[i] = now
            refreshed.append(key)
    if refreshed:
        trailing = newline if raw.endswith(("\n", "\r")) else ""
        live_path.write_text(newline.join(lines) + trailing, encoding="utf-8")
    return refreshed


def top_up_text_file(live_path, shipped_text, note=None):
    """Append entries the game has started shipping since `live_path` was
    written, bring untouched entries up to today's wording, and record what it
    ships now. Returns the lines ADDED -- empty when there's nothing new, and
    empty on the first run for a given file.

    Never reorders, never removes. It adds to the end under a comment saying
    why, and rewrites in place only those lines it can PROVE the player never
    touched (see `_refresh_untouched_entries`).
    """
    live_path = Path(live_path)
    if not live_path.exists():
        return []
    shipped = _entry_lines(shipped_text)
    base_path = shipped_baseline_path(live_path)
    added = []
    try:
        had_baseline = base_path.exists()
        if had_baseline:
            baseline_lines = _entry_lines(base_path.read_text(encoding="utf-8"))
            known = {entry_key(ln) for ln in baseline_lines}
            mine = {entry_key(ln) for ln
                    in _entry_lines(live_path.read_text(encoding="utf-8"))}
            seen = set()
            for line in shipped:
                key = entry_key(line)
                if key and key not in known and key not in mine \
                        and key not in seen:
                    seen.add(key)
                    added.append(line)
            # Refresh BEFORE appending, so a rewritten file can't clobber the
            # lines we are about to add.
            _refresh_untouched_entries(live_path, shipped, baseline_lines)
            if added:
                with open(live_path, "a", encoding="utf-8") as f:
                    f.write("\n# " + (note or SHIPPED_TOP_UP_NOTE) + "\n")
                    for line in added:
                        f.write(line + "\n")
    except OSError:
        return []
    try:
        base_path.parent.mkdir(parents=True, exist_ok=True)
        base_path.write_text("\n".join(shipped) + "\n", encoding="utf-8")
    except OSError:
        pass
    return added


def _shipped_text_targets():
    """Every park-wide pool and species pool the game ships, as paths relative
    to the text directory. Species pools are found by walking the shipped tree,
    so a species added later is covered without touching this list."""
    rels = ["items_common.txt", "items_uncommon.txt", "objects.txt",
            "treasures.txt", "ambient.txt", "closeness.txt",
            "names_common_female.txt", "names_common_male.txt"]
    species_dir = ASSETS_TEXT_DIR / "species"
    if species_dir.exists():
        for sp in sorted(p for p in species_dir.iterdir() if p.is_dir()):
            for pool in sorted(sp.glob("*.txt")):
                if pool.name in _NOT_A_LIST:
                    continue
                rels.append("species/%s/%s" % (sp.name, pool.name))
    return rels


# Files under a species that are NOT a list of entries, and so must never go
# through the top-up. It matches line by line, keyed on the part before the
# first `|` or `=`, and appends what it hasn't seen -- which is exactly right
# for a pool of names and exactly wrong for a needs.txt, where a need is a
# BLOCK of three labelled lines that only mean anything together.
#
# Both failure modes were run before this list existed, and both are the
# silent kind:
#
#   * a newly shipped need that shares a line with one already there arrives
#     with that line missing -- ship "Sitting / you say: practise / runs out
#     after: never" into a file that already says "runs out after: never" and
#     the rate is deduped away as already-present. The half-need that lands
#     has no readable duration, so _parse_needs_text drops it in silence: the
#     player can SEE "Sitting" in their file and the game does not have it.
#   * a shipped RATE change appends a bare "runs out after: 3 days" on its
#     own, an orphan line that names nothing and does nothing.
#
# The cost of leaving it out is the same one species JSON already has: a
# needs.txt added to a shipped species later reaches new parks only. That is a
# known gap somebody can be told about. A file that quietly loses a need is
# not.
_NOT_A_LIST = ("needs.txt",)


def top_up_shipped_text():
    """Let every shipped word list reach parks that already exist. The shipped
    copy is the read-only one under assets/; the player's is under user_data/.
    Returns {relative path: [lines added]} for whatever changed."""
    changed = {}
    if not ASSETS_TEXT_DIR.exists():
        return changed
    for rel in _shipped_text_targets():
        src, live = ASSETS_TEXT_DIR / rel, TEXT_DIR / rel
        if not src.exists() or not live.exists():
            continue
        try:
            added = top_up_text_file(live, src.read_text(encoding="utf-8"))
        except OSError:
            continue
        if added:
            changed[rel] = added
    return changed


MOMENTS_SEED = """\
# Moments -- things the park notices and says.
#
# This file is YOURS. Everything below is switched off (every line starts with
# a #) so your park says nothing new until you want it to. Delete the # from
# the start of a block's lines to turn that moment on, or write your own.
#
# A moment looks like this:
#
#     Sunbathing
#     when: sunning is full
#     say: [name] is stretched out in the warm, entirely done with the day.
#
# A name on its own line, then the lines under it. Leave a blank line between
# moments.
#
# HOW IT SPEAKS. The park says your line the moment it BECOMES true, and then
# stays quiet about it. If it stops being true it can be said again later. You
# never have to write "only once an hour" or any other number -- that is the
# park's job, not yours.
#
# TWO WHEN LINES MEAN BOTH. There is no "and" in this file. If you want two
# things to be true, write two lines.
#
# WHAT YOU CAN ASK ABOUT. Say 'look at' one of your animals to see what it has
# -- every one of those is askable here, in the words your park uses:
#
#     when: sunning is full            a need, at a level
#     when: how close is beloved       your bond with them
#     when: age is elder               their life stage
#     when: food is low                a meter in the room they are in
#     when: the cozy basket is on      a thing, and what it is
#     when: someone they know is here  a partner, friend, parent, child
#                                      or sibling in the room with them
#
# If you write a level that doesn't exist, say 'check my rules' and the park
# will tell you which ones it does have.
#
# WHEN SEVERAL ANIMALS DO THE SAME THING AT ONCE the park says ONE line, not
# one each. Write a 'say many' line and use [names] for it, or the park will
# join the names into your ordinary line, which works but may read oddly.
#
# Save the file and the park picks it up -- no restart needed.


# Sunbathing
# when: sunning is full
# say: [name] is stretched out in the warm, entirely done with the day.
# say many: [names] are all stretched out in the warm.


# Together
# when: someone they know is here
# when: how close is beloved
# say: [name] settles in beside someone they love.
# say many: [names] are settled in together.


# The long sleep of the old
# when: age is elder
# when: sunning is full
# say: [name] sleeps in the warm the way only the old know how to.
"""


def ensure_text_assets():
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    _migrate_flat_text_files()

    # Park-wide text files (not species-specific)
    park_files = [
        ("items_common.txt", DEFAULT_ITEMS_COMMON),
        ("items_uncommon.txt", DEFAULT_ITEMS_UNCOMMON),
        ("objects.txt", DEFAULT_OBJECTS),
        ("treasures.txt", DEFAULT_TREASURES),
        ("ambient.txt", DEFAULT_AMBIENT),
        ("closeness.txt", DEFAULT_CLOSENESS),
    ]
    for fname, defaults in park_files:
        path = TEXT_DIR / fname
        if not path.exists():
            _write_default_file(path, _resolve_text_file_header(fname), defaults)

    # moments.txt is block-shaped rather than one-per-line, so it gets written
    # whole rather than through _write_default_file. Every example in it ships
    # COMMENTED OUT on purpose: an existing park must not start saying new
    # things because it updated. Same rule closeness.txt follows -- nobody's
    # park changes until they write in it.
    moments_file = _moments_path()
    if not moments_file.exists():
        try:
            moments_file.write_text(MOMENTS_SEED, encoding="utf-8")
        except OSError:                     # pragma: no cover
            pass

    _backfill_recipe_commons()

    # Per-species text files. Each species defines its own text_directory.
    # Headers go through _resolve_text_file_header so a freshly-modded
    # species (e.g. dragon) gets "Female dragon (queen) names" rather
    # than the inherited "Female cat names" the original code produced.
    # (filename, defaults, header key). The header key is normally the
    # filename; closeness.txt needs its own because the park-wide file of the
    # same name would otherwise hand it the park-wide header.
    species_files = [
        ("names_female.txt", [], "names_female.txt"),
        ("names_male.txt", [], "names_male.txt"),
        ("descriptions.txt", [], "descriptions.txt"),
        ("pet_responses.txt", [], "pet_responses.txt"),
        ("disabilities.txt", [], "disabilities.txt"),
        ("colors.txt", [], "colors.txt"),
        # Ships EMPTY on purpose: an empty pool means "use the park's
        # closeness lines", which is exactly what every species did before
        # this file existed. Nobody's park changes until they write in it.
        ("closeness.txt", [], "closeness_species.txt"),
    ]
    for species in SPECIES_DATA.values():
        spec = species["spec"]
        text_dir_name = spec.get("text_directory", spec["id"])
        species_dir = TEXT_DIR / "species" / text_dir_name
        species_dir.mkdir(parents=True, exist_ok=True)
        for fname, defaults, header_key in species_files:
            path = species_dir / fname
            if not path.exists():
                _write_default_file(
                    path, _resolve_text_file_header(header_key, spec), defaults,
                )


def load_text_assets():
    """Refresh runtime pools from the text files.

    Files are seeded with defaults on first call (via ensure_text_assets).
    Per-species pools live in SPECIES_DATA[<species>]["name_pool_f"] etc.
    Park-wide pools live in module-level ITEMS_COMMON, OBJECTS, etc.
    """
    ensure_text_assets()
    # Anything the game has started shipping since these files were written
    # gets offered to them here, before they're read. See top_up_text_file:
    # additions only, never a rewrite, and never on the first run.
    try:
        top_up_shipped_text()
    except Exception:
        pass                      # a top-up must never stop the park loading

    # Per-species pools
    for species in SPECIES_DATA.values():
        text_dir_name = species["spec"].get("text_directory", species["spec"]["id"])
        species_dir = TEXT_DIR / "species" / text_dir_name
        species["name_pool_f"] = _read_lines(species_dir / "names_female.txt", [])
        species["name_pool_m"] = _read_lines(species_dir / "names_male.txt", [])
        species["descriptions"] = _read_lines(species_dir / "descriptions.txt", [])
        species["pet_responses"] = _read_lines(species_dir / "pet_responses.txt", [])
        species["disabilities"] = _read_lines(species_dir / "disabilities.txt", [])
        species["colors"] = _read_lines(species_dir / "colors.txt", [])
        # Empty is the normal case and means "fall back to the park-wide
        # closeness pool". Only a species someone has written words for
        # carries its own.
        species["closeness"] = _read_lines(species_dir / "closeness.txt", [])
        # Drop any cached parse so the next disability_blocks_* lookup
        # re-parses against the freshly-loaded pool. Cheap and avoids
        # stale flag data after a reload.
        species.pop("disabilities_parsed", None)

    # Mirror the cat species into the legacy module-level globals so any
    # code path that hasn't been migrated yet still finds something.
    cat = SPECIES_DATA.get("cat")
    if cat:
        NAMES_F[:] = cat.get("name_pool_f", [])
        NAMES_M[:] = cat.get("name_pool_m", [])
        DESCRIPTIONS[:] = cat.get("descriptions", [])
        PET_RESPONSES[:] = cat.get("pet_responses", [])

    # The shared common-name pool: what a brand-new species falls back on, and
    # the last resort when one animal's own list is too small to keep giving
    # every newborn a name nobody else has. An animal's OWN names are always
    # tried first, so this never waters down a species you've named yourself.
    NAMES_COMMON_F[:] = _read_lines(TEXT_DIR / "names_common_female.txt", [])
    NAMES_COMMON_M[:] = _read_lines(TEXT_DIR / "names_common_male.txt", [])

    # Park-wide pools
    ITEMS_COMMON[:] = _read_lines(TEXT_DIR / "items_common.txt", DEFAULT_ITEMS_COMMON)
    ITEMS_UNCOMMON[:] = _read_lines(TEXT_DIR / "items_uncommon.txt", DEFAULT_ITEMS_UNCOMMON)
    OBJECTS[:] = _read_named_lines(TEXT_DIR / "objects.txt", DEFAULT_OBJECTS)
    TREASURES[:] = _read_named_lines(TEXT_DIR / "treasures.txt", DEFAULT_TREASURES)
    AMBIENT_MOMENTS[:] = _read_lines(TEXT_DIR / "ambient.txt", DEFAULT_AMBIENT)
    CLOSENESS_LINES[:] = _read_lines(TEXT_DIR / "closeness.txt", DEFAULT_CLOSENESS)

    # Configurable announcement templates (assets/text/announcements.txt).
    # Loads after ensure_text_assets() seeds the file on first run.
    load_announcements(TEXT_DIR)


def load_types():
    """Read every JSON in user_data/types/species and user_data/types/
    room_types and re-populate SPECIES_DATA + ROOM_TYPES.

    **Always finishes by calling `load_text_assets()`** so per-species
    text pools (`name_pool_f`, `name_pool_m`, `descriptions`,
    `pet_responses`, `disabilities`, `colors`) get re-loaded into the
    fresh `SPECIES_DATA` entries. This pairing is non-negotiable: the
    species editor and the room-type editor both call `load_types()`
    after a save, and if the text-asset reload were ever skipped,
    every species in memory would have empty pools — name/description
    rolls would fall back to placeholders (or, before May 2026 session
    4, the cat-default lists). That bug bit AI: editing the "server"
    room type cleared SPECIES_DATA["ai"]["name_pool_m"], the next
    breeding pulled cat names from the fallback, and a whole litter
    of AI babies got stamped "Snowy / Coco / Otis / Daisy". Folding
    the call in here makes the foot-gun unreachable.
    """
    SPECIES_DIR.mkdir(parents=True, exist_ok=True)
    ROOM_TYPES_DIR.mkdir(parents=True, exist_ok=True)
    SPECIES_DATA.clear()
    for path in sorted(SPECIES_DIR.glob("*.json")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            sid = data.get("id")
            if sid:
                SPECIES_DATA[sid] = {"spec": data}
        except (OSError, json.JSONDecodeError):
            continue
    ROOM_TYPES.clear()
    for path in sorted(ROOM_TYPES_DIR.glob("*.json")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            rid = data.get("id")
            if rid:
                ROOM_TYPES[rid] = data
        except (OSError, json.JSONDecodeError):
            continue
    load_text_assets()


def append_name_to_file(name, sex, species_id="cat"):
    """Append `name` to the species' names_female.txt or names_male.txt if
    not already in the pool. Returns True on file change, False otherwise.
    """
    if not name:
        return False
    species = SPECIES_DATA.get(species_id, {})
    text_dir_name = species.get("spec", {}).get("text_directory", species_id)
    species_dir = TEXT_DIR / "species" / text_dir_name
    if sex == "F":
        path = species_dir / "names_female.txt"
        pool = species.get("name_pool_f", NAMES_F)
    else:
        path = species_dir / "names_male.txt"
        pool = species.get("name_pool_m", NAMES_M)
    if name in pool:
        return False
    needs_leading_newline = False
    try:
        if path.exists() and path.stat().st_size > 0:
            with open(path, "rb") as f:
                f.seek(-1, os.SEEK_END)
                if f.read(1) not in (b"\n", b"\r"):
                    needs_leading_newline = True
        with open(path, "a", encoding="utf-8") as f:
            if needs_leading_newline:
                f.write("\n")
            f.write(name + "\n")
    except OSError:
        return False
    pool.append(name)
    return True


# ===== Data model =====

def new_creature(species_id, sex, pair_id=None, name=None, age_seconds=None,
               avoid=(),
                 parent_pair_id=None, description=None, disability_chance_mult=1.0,
                 parents=None):
    """Build a fresh creature dict for the given species and sex.

    Pulls starter age range (in real seconds), name pool, and description
    pool from the species' loaded JSON spec / text files. Also rolls the
    species' `disability_chance` — if it hits, the creature gets a
    `disability` string describing a physical or sensory difference. See
    `maybe_disability()` for the design intent: disability is purely
    representational and never gates breeding, pairing, affection, or
    care. The hook for keeping disabled creatures in the village
    rather than emigrating to the wild lives in future code.

    `disability_chance_mult` is forwarded to the disability roll. Used
    by breeding code to apply inbreeding depression when parents are
    related (see `are_related`).
    """
    species = SPECIES_DATA.get(species_id, {})
    spec = species.get("spec", {})
    if age_seconds is None:
        lo, hi = species_starter_age_range_seconds(spec)
        # Respect specs that left the starter range zero by falling back
        # to a small fresh-creature default (~25-60 minutes of real time).
        if hi <= 0:
            lo, hi = 1500.0, 3600.0
        age_seconds = random.uniform(lo, hi)
    colors = roll_creature_colors(species_id, parents=parents)
    cat = {
        "id": str(uuid.uuid4())[:8],
        "name": name or random_creature_name(species_id, sex, avoid=avoid),
        "species": species_id,
        "sex": sex,
        "affection": 0.5,
        "age_seconds": float(age_seconds),
        "pair_id": pair_id,
        "parent_pair_id": parent_pair_id,
        "description": (
            description if description is not None
            else random_description(species_id, colors=colors)
        ),
    }
    if colors:
        cat["colors"] = colors
    disability = maybe_disability(species_id, chance_mult=disability_chance_mult)
    if disability:
        cat["disability"] = disability
    return cat


def new_cat(sex, pair_id=None, name=None, age_seconds=None, parent_pair_id=None,
            description=None, disability_chance_mult=1.0):
    """Legacy alias. Kept so existing call sites keep working."""
    return new_creature("cat", sex, pair_id=pair_id, name=name, age_seconds=age_seconds,
                        parent_pair_id=parent_pair_id, description=description,
                        disability_chance_mult=disability_chance_mult)


def are_related(a, b):
    """True if `a` and `b` are full siblings (same parent_pair_id), share
    any parent (half-siblings), or one is the other's direct parent.

    Catches first-degree relations only — doesn't walk further up the
    family tree, so cousins, grandparent-grandchild, and aunt-niece
    pairings read as unrelated. Good enough for inbreeding-depression
    modeling at the closeness levels that matter most biologically."""
    pa = a.get("parent_pair_id")
    pb = b.get("parent_pair_id")
    if pa is not None and pb is not None and pa == pb:
        return True  # full siblings (same parent pair)

    a_parents = set(a.get("parent_ids") or [])
    b_parents = set(b.get("parent_ids") or [])
    if a_parents & b_parents:
        return True  # half-siblings (share at least one parent)

    a_id = a.get("id")
    b_id = b.get("id")
    if a_id and a_id in b_parents:
        return True  # a is b's parent
    if b_id and b_id in a_parents:
        return True  # b is a's parent

    return False


def seed_village_pair(state, species_id):
    """Drop a single female + male pair of `species_id` into the village.

    Used by SpeciesDialog when the player picks a species to bring home,
    creates a new one, or auto-fires from the first-launch picker.
    Without this, the species exists as a spec but has no living
    creatures anywhere, so the player can't actually play with it.
    Each villager gets a random age within the species' starter
    range so they don't all hit life-stage transitions at the same
    instant.

    Returns True if the pair was added, False if `species_id` isn't a
    known species (caller probably hit a save error and we shouldn't
    quietly succeed).
    """
    species_spec = SPECIES_DATA.get(species_id, {}).get("spec")
    if not species_spec:
        return False
    # Mods → Add Species drops a baby pair into the village, matching the
    # new-game seed behavior (see new_state). Player adopts, waits for them
    # to mature (breeding_age_seconds, in real time), then breeds. The
    # asymmetry where mid-game additions used to spawn as breeding-ready
    # adults was a usability quirk, not a design intent.
    breeding_age = float(species_spec.get("breeding_age_seconds", 0) or 0)
    pace = lifecycle_pace()
    village = state.setdefault("village", [])
    now = time.time()
    for sex in ("F", "M"):
        # Spawn as truly newborn — they grow up in real time per the
        # species' breeding_age_seconds (scaled by lifecycle_pace), and
        # `mature_at` below is the authoritative grow-up time. The
        # previous random.uniform(0, 3600) age range overshot maturity
        # for fast-cycle species (mouse breeding_age_seconds = 600 meant
        # most "babies" arrived already past maturity) and was a tiny
        # fraction of life for slow species — inconsistent and at odds
        # with the babies-only watch-them-grow intent.
        villager = new_creature(species_id, sex, age_seconds=0.0,
                                avoid=taken_names(state))
        # Village creatures aren't half of any pair — they're free to be
        # adopted independently and re-paired in whichever room they end
        # up in.
        villager["pair_id"] = None
        villager["moved_to_village_at"] = now
        if breeding_age > 0:
            villager["mature_at"] = now + breeding_age * pace
        village.append(villager)
    return True


def seed_room_pair(state, species_id, room):
    """Welcome a fresh pair of `species_id` straight into `room` — the
    space-first adoption path (adopt now requires a prepared room instead
    of dropping arrivals into the village). Same newborn pair as
    `seed_village_pair`, just placed in a room the player built and cleared
    for them. Caller must have already checked the room allows the species
    and has at least two free slots. Returns the two new creatures, or None
    if `species_id` is unknown."""
    species_spec = SPECIES_DATA.get(species_id, {}).get("spec")
    if not species_spec:
        return None
    breeding_age = float(species_spec.get("breeding_age_seconds", 0) or 0)
    pace = lifecycle_pace()
    now = time.time()
    added = []
    for sex in ("F", "M"):
        cat = new_creature(species_id, sex, age_seconds=0.0,
                           avoid=taken_names(state))
        cat["pair_id"] = None
        if breeding_age > 0:
            cat["mature_at"] = now + breeding_age * pace
        room.setdefault("creatures", []).append(cat)
        added.append(cat)
    return added


def find_room_for_pair(state, species_id):
    """A room a starter pair of `species_id` can be welcomed into: one that
    allows the species AND has at least two free slots (a pair comes home
    together). Returns the room dict, or None if there's nowhere ready.

    Single source of truth for space-first adoption so the text layer
    (`tff_play.adopt`) and the desktop Species dialog stay consistent.

    **A room that NAMES the species beats an open one, always.** An empty
    `allowed_species` means OPEN (see `room_allows_species`) -- which is right,
    and which made the first such room a black hole: it matched every species
    on the way past, so one custom room type nobody had claimed yet swallowed
    every adoption in the park. From the keeper's log, in one sitting: a Sunbeam
    Nook built for glimmers took the fish, and then the ais, while the aquatic
    room and the server room built for them sat empty two lines further down
    the list. The room even said "It can house: no species yet" as it did it.
    So: one pass for the rooms that say this species by name, and only then a
    pass for the open ones."""
    def _with_space(room):
        return (room.get("slot_count", 0) - len(room.get("creatures", []))) >= 2

    open_rooms = []
    for room in state.get("rooms", []):
        if not room_allows_species(room, species_id) or not _with_space(room):
            continue
        if room.get("allowed_species"):
            return room                 # names them -- decided
        open_rooms.append(room)         # takes anyone -- only if nothing does
    return open_rooms[0] if open_rooms else None


def find_empty_room_of_suitable_type(state, species_id, prefer_type=None,
                                     sim_used=None):
    """An EMPTY room whose TYPE suits `species_id`, for young who would
    otherwise be sent to the den. Returns the room dict, or None.

    Why this exists, in the keeper's words: "i really, really hate that it spills
    creatures into the den as the first thing, when you could have them go into
    empty rooms that take them".

    They were right, and the reason is subtle. A room's `allowed_species` is fixed
    when the room is BUILT and can only ever shrink afterwards (see the
    reconciliation in load_state, which intersects). So a species invented later
    is invisible to every room that already existed. Measured on their park: owls
    were listed by exactly ONE room, the owl roost, which was 100/100 full --
    while two aviaries sat completely empty with 200 free perches between them,
    saying `bird` only because owls did not exist when they were raised. Every
    owlet born went to the den, and no amount of building helped, because from
    the outside that is indistinguishable from "the den always wins".

    Restricting this to EMPTY rooms is deliberate and keeps two promises at
    once. A room with nobody in it has no lived-in character to protect, so
    moving in cannot be a mistake -- but it also cannot mix species, which is a
    documented harm for this player ("Mixed-species rooms are bad UX for this
    user"). The room becomes theirs: the caller records the species in
    `allowed_species`, so the family stays together and grows there.

    The den remains the honest answer when there is genuinely nowhere -- it just
    stops being the FIRST answer.

    `prefer_type` is the room type the babies were BORN into, and it is tried
    first. Without it this picked whichever suitable room came first in the
    save, which on the keeper's park sent owlets to "the front yard" -- an empty
    outdoor room -- because owls list outdoor among the places they can live,
    and the front yard happened to sit earlier in the file than two empty
    aviaries. Technically allowed, and quite wrong: a family should move into a
    room like the one they were born in, not the first door that opens. It also
    would have quietly claimed a yard they may have wanted for the dogs.
    """
    def used(r):
        if sim_used is not None:
            return sim_used.get(r["id"], len(r.get("creatures") or []))
        return len(r.get("creatures") or [])

    def candidate(room):
        if used(room) > 0 or room.get("slot_count", 0) < 1:
            return False
        if room_allows_species(room, species_id):
            return False      # already allowed: the normal search handles it
        return species_id in room_type_compatible_species(room.get("type", ""))

    rooms = state.get("rooms", [])
    if prefer_type:
        for room in rooms:
            if room.get("type") == prefer_type and candidate(room):
                return room
    for room in rooms:
        if candidate(room):
            return room
    return None


def has_compatible_room(state, species_id):
    """True if any built room allows `species_id` (regardless of free
    space). Lets callers tell 'your rooms are full' from 'you have no
    room for this species at all' when adoption can't place a pair."""
    return any(
        room_allows_species(r, species_id)
        for r in state.get("rooms", [])
    )


def park_id(state):
    """This park's stable id, or "" if it has never been saved since ids
    existed. Read-only: it never mints one, so asking can't change the answer.

    A play log records what somebody TYPED, and until now nothing recorded
    which world they typed it into. Replay an old log against a park that has
    since been rebuilt and half the commands fail because the rooms are gone --
    which is indistinguishable, in the output, from the parser being broken.
    That is the worst shape a measurement can take: it looks like a bug list.
    """
    return str((state or {}).get("park_id") or "")


def ensure_park_id(state):
    """Mint an id for a park that has none, and return it.

    Called from `save_state` and nowhere else on purpose. Minting on READ
    would give a park that hasn't saved yet a fresh id every turn, and a log
    full of different ids for one park is worse than a log with none: it would
    read as several parks. So the id appears on the first save and never moves.
    A park saved before this existed gets one the next time it is written, and
    the handful of lines logged before that simply carry no id -- honest, and
    what every log written before today looks like anyway.
    """
    if not isinstance(state, dict):
        return ""
    pid = str(state.get("park_id") or "")
    if not pid:
        pid = uuid.uuid4().hex[:12]
        state["park_id"] = pid
    return pid


def new_state():
    """Returns an *empty* park: no rooms, no village creatures, no
    expecting pairs, no inventory. The first-launch SpeciesDialog
    (and the File → Species menu) is responsible for putting
    something in the village so the player has someone to adopt.

    Empty-by-default replaces the previous "every species pre-seeded
    with babies" behaviour. Pre-seeding pulled the player toward
    completionism and made every shared room type (e.g. outdoor)
    crowded with three or four species at once — both bad for
    accessibility and for the cozy intent of the game.
    """
    return {
        "version": 1,
        # Which park this is. Stamped on every play-log line so a log can say
        # what world it came from -- see park_id() above.
        "park_id": uuid.uuid4().hex[:12],
        "last_tick": time.time(),
        # Written down rather than left absent, so a new park SAYS it's off
        # instead of relying on anyone remembering what a missing key means.
        "auto_breeding": False,
        "rooms": [],
        # Expecting records — pairs whose breeding succeeded but whose
        # babies haven't been born yet. Each record is a dict with
        # from_pair, room_id, species, babies (pre-rolled at conception),
        # conceived_at, due_at, no_room_warned. process_expecting()
        # converts ripe records into placed creatures (in rooms or
        # village). For species with gestation_seconds=0 (the default),
        # due_at == conception time and the next tick places the
        # babies immediately.
        "expecting": [],
        "village": [],
        # The "village" is the sanctuary: a permanent HOME for creatures
        # who can't return to the wild (disability) or old ones who'd
        # rather stay. It is NOT a waiting room and NOT a breeding pool —
        # nothing breeds here. Its display name is renameable from the
        # Village tab — the dict key stays "village" as an internal id.
        "village_name": "Village",
        # The "den" is the temporary nursery. When a village pair has a
        # litter, the whole family slips off to the den to raise it, then
        # comes home once the young are grown (see auto_breed_village /
        # den_homecoming_pass). Keeps breeding OUT of the sanctuary so
        # the village never becomes a fertile pool again. Renameable
        # display name; "den" stays as the internal id.
        "den": [],
        "den_name": "the den",
        "last_breed_per_pair": {},
        "next_pair_num": 1,
        "settings": dict(DEFAULT_SETTINGS),
        "inventory": {"common": {}, "uncommon": {}, "objects": {}, "treasures": {}},
        "last_dig_date": "",
        "digs_used_today": 0,
        "next_room_num": 1,
        "seen_help": False,
    }


def state_is_fresh(state):
    """True when a state has no rooms, no village creatures, no expecting
    (gestating) pairs, and no remembered (wild-emigrated) creatures.
    Used to decide whether to auto-open the SpeciesDialog at launch /
    after Reset park. (The pre-redesign state["baskets"] key isn't
    checked because load_state migrates any entries it finds into
    expecting records and clears the legacy key.)
    """
    return (
        not state.get("rooms")
        and not state.get("village")
        and not state.get("expecting")
        and not state.get("remembered")
    )


# --------------------------------------------------------------------------
# What a species needs looking after -- the first rule that stopped being an
# if-chain in Python and became a file a person can open.
#
# The shape is the keeper's, chosen by looking at both options side by side. A
# sentence-per-need was a quarter of the navigation, and it turned it down:
# reading English back means a sentence typed slightly differently might not
# work, and duller-and-safer won. So: three labelled lines per need, blocks
# separated by TWO blank lines because NVDA runs single-spaced blocks together.
#
#     Grooming
#     you say: brush
#     runs out after: 12 hours
#
#
#     Sitting
#     you say: practise
#     runs out after: never
#
# `never` is training -- a track that only ever goes up. That single word is
# the whole of it, and it says what it means far better than a 0 would.
#
# The READER takes one-or-more blank lines as a separator even though the
# shipped files use two, so a hand-edit with a single gap still works. A file
# format whose failure mode is silence is the thing this project keeps having
# to undo.

_NEEDS_CACHE = {}

# The labels on the left of each line, and the field each fills. Plain words
# rather than keys, and matched loosely (case and spaces ignored) so "You say:"
# and "you  say :" both land.
def _need_line_fields():
    """{the words down the left of a needs.txt: the field they fill}.

    From park_words/needs_fields.txt, so the labels in the file are the
    player's like every other word -- a park playing in French turns the
    English ones off and adds its own, and its needs.txt reads in French. A
    hard-coded table here was caught by vocab_surfacing_smoke on the first run
    of this feature, which is exactly the mistake that ratchet exists for: the
    one feature whose whole point is that nothing is locked in code was about
    to ship with its own vocabulary locked in code.
    """
    try:
        import tff_vocab
        typed, _labels = tff_vocab.field_words(TEXT_DIR / "park_words", "need")
        return typed
    except Exception:                       # pragma: no cover
        import tff_vocab
        return {w: k for k, ws in tff_vocab.NEED_FIELD_WORDS.items() for w in ws}

_NEED_NEVER = "never"


def past_tense(verb):
    """'brush' -> 'brushed', 'pet' -> 'petted', 'chat with' -> 'chatted with'.

    So a species' needs.txt only has to say what you CALL doing something and
    the park can say it back afterwards. Three layers, in the order English
    actually works:

      1. The player's own list (park_words/past_tense.txt) -- the truly
         irregular ones. Same split as pluralize and plurals.txt: rules in
         code, words in a file.
      2. A phrasal verb conjugates its HEAD and keeps the rest. Real labels
         this matters for: 'chat with' -> 'chatted with', 'leave gifts'.
         Without it the shipped species read 'chat withed'.
      3. Doubling: a one-syllable verb ending consonant-vowel-consonant
         doubles it. 'pet' -> 'petted', which the plain rule made 'peted' --
         and 'Pet' is the shipped action for nine of the twenty-one species,
         so this was the commonest word in the game to get wrong.

    Deliberately does not try to be clever about stress in longer words
    ('visit' -> 'visited', not 'visitted'): a wrong guess there is what the
    file in layer 1 is for.
    """
    if not verb:
        return verb
    try:
        import tff_vocab
        irregular = tff_vocab.past_tense_words(TEXT_DIR / "park_words")
    except Exception:                       # pragma: no cover
        import tff_vocab
        irregular = dict(tff_vocab.IRREGULAR_PAST)

    def one_word(w):
        hit = irregular.get(w.lower())
        if hit:
            return hit.capitalize() if w[:1].isupper() else hit
        low = w.lower()
        if low.endswith("e"):
            return w + "d"
        # One syllable, ending consonant-vowel-consonant -> double it.
        # 'greet' has two vowels together, so it stays 'greeted'.
        vowels = "aeiou"
        if (len(low) >= 3 and sum(c in vowels for c in low) == 1
                and low[-1] not in vowels and low[-1] not in "wxy"
                and low[-2] in vowels and low[-3] not in vowels):
            return w + w[-1] + "ed"
        return w + "ed"

    parts = verb.split()
    if len(parts) > 1:
        return " ".join([one_word(parts[0])] + parts[1:])
    return one_word(verb)


def _parse_needs_text(text):
    """Read a needs.txt into the same shape a room type's meters have.

    The SHAPE of the file -- comments, blank-line blocks, a name, `label:
    value` lines under it, labels normalised and looked up -- is read by
    `tff_rules.read_blocks`, which family.txt uses too. What is left here is
    the only part that is genuinely about needs: what the values MEAN.

    That split is the whole point of tff_rules. The 70-line hand-written
    version this replaced was the same parser as the one in tff_play_core,
    written twice, and four more rule families are queued behind it.

    Still deliberately forgiving where a person is careless and strict where
    being wrong would corrupt a park: an unknown label is skipped rather than
    guessed at, and a duration it cannot read leaves the need out entirely
    rather than storing junk that would decay at some surprising rate.
    """
    fields = _need_line_fields()
    needs = []
    for block in tff_rules.read_blocks(text, fields):
        key = tff_rules.block_key(block.name)
        if not key:
            continue
        # No default for low_word / empty_word / full_word on purpose. A need
        # that doesn't say gets the park-wide word from
        # park_words/needs_words.txt at PRINT time -- see need_state_word. If
        # they were stamped in here they'd be baked into the mtime-cached
        # parse, and editing the park-wide file would do nothing until the
        # species' own needs.txt happened to be touched.
        need = {"key": key, "label": block.name,
                "verb_present": "Tend", "verb_past": "Tended",
                "decay_seconds": None}
        for field, value in block.lines.items():
            if field == "decay":
                if value.strip().lower() == _NEED_NEVER:
                    need["decay_seconds"] = 0      # a track that only goes up
                else:
                    try:
                        need["decay_seconds"] = int(parse_duration(value))
                    except (ValueError, TypeError):
                        need["decay_seconds"] = None
            else:
                need[field] = value
        if need["decay_seconds"] is None:
            # No readable "runs out after" -- skip it rather than invent a rate.
            continue
        if need["verb_past"] == "Tended" and need["verb_present"] != "Tend":
            need["verb_past"] = past_tense(need["verb_present"])
        needs.append(need)
    return needs


def render_needs_text(needs, species_label="them"):
    """Turn parsed needs back into the file a person reads. The twin of
    _parse_needs_text -- kept beside it so the round trip can be tested, and so
    a change to one is obviously a change to the other.

    TWO blank lines between blocks. The keeper's instruction, and the reason is
    NVDA: single-spaced blocks get run together when it reads them out. The
    parser takes one or more, so a hand-edit that uses a single gap still
    works; what we WRITE follows the rule.
    """
    out = [
        f"# What {species_label} need looking after, and what you call doing it.",
        "#",
        "# Each need is three lines:",
        "#",
        "#     Grooming",
        "#     you say: brush",
        "#     runs out after: 12 hours",
        "#",
        "# Leave TWO blank lines between one need and the next.",
        "#",
        "# 'runs out after: never' means it only ever goes up -- that is how",
        "# you write something you teach them, rather than something you keep",
        "# topped up.",
        "#",
        "# The park has its own words for how a need is doing -- see",
        "# park_words/needs_words.txt. To give ONE need its own instead, add",
        "# a line to it:",
        "#",
        "#     when it is full: gleaming",
        "#     when it is low: getting scruffy",
        "#     when it is empty: badly needs brushing",
        "#",
        "# Delete a need to remove it. Lines starting with # are ignored.",
        "# Works next turn.",
        "",
    ]
    blocks = []
    for need in needs or []:
        lines = [need.get("label") or need.get("key") or "",
                 "you say: %s" % (need.get("verb_present") or "tend")]
        rate = need.get("decay_seconds") or 0
        lines.append("runs out after: %s"
                     % ("never" if rate <= 0 else format_duration_human(int(rate))))
        # Only state the past tense when it isn't what we'd work out anyway,
        # so the common file never carries a line nobody needs to read.
        want = need.get("verb_past")
        if want and want != past_tense(need.get("verb_present") or ""):
            lines.insert(2, "they say: %s" % want)
        blocks.append("\n".join(lines))
    # THREE newlines between blocks is TWO blank lines. The keeper's instruction,
    # and it is easy to be off by one here: "\n\n" looks like a gap in the
    # source and renders as a single blank line, which is exactly the spacing
    # NVDA runs together. The smoke counts the blank lines rather than trusting
    # this comment.
    return "\n".join(out) + "\n" + "\n\n\n".join(blocks) + ("\n" if blocks else "")


def parse_needs_answer(text):
    """Read a typed answer into needs. Returns (needs, hint).

    One need per line, three parts: what it is, what you call doing it, and how
    long until it empties.

        grooming, brush, 12 hours
        sitting, practise, never

    The walkthrough and `edit <critter> what they need` both go through here,
    so making a critter and changing one afterwards understand the same words
    -- the convergence this project keeps asking for. A line it cannot read
    comes back as a hint rather than being stored wrong.
    """
    needs, bad = [], []
    for raw in re.split(r"[\n;]+", text or ""):
        line = raw.strip().strip(".")
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3 or not all(parts[:3]):
            bad.append(line)
            continue
        label, verb, when = parts[0], parts[1], parts[2]
        if when.lower() == _NEED_NEVER:
            rate = 0
        else:
            try:
                rate = int(parse_duration(when))
            except (ValueError, TypeError):
                bad.append(line)
                continue
        needs.append({
            "key": re.sub(r"[^a-z0-9_]+", "_", label.lower()).strip("_"),
            "label": label[:1].upper() + label[1:],
            "verb_present": verb, "verb_past": past_tense(verb),
            # Deliberately no state words -- the park-wide ones in
            # park_words/needs_words.txt are used unless this species says
            # otherwise. Same reason as _parse_needs_text.
            "decay_seconds": rate})
    if bad:
        return None, bad[0]
    return needs, None


AFFECTION_NEED = "affection"


def affection_need(species_id):
    """Petting, expressed in the same shape as everything else a species needs.

    Step 2 of docs/design/needs-actions-and-lookup-tables.md, and the one that
    document calls the part that decides whether the work succeeded. Petting is
    the oldest need in the game and was the last one still living in code -- two
    constants in tff_play and a decay loop written out twice. If it cannot be
    said in this format then the format is not finished, and shipping it would
    leave two ways to do everything, one of which silently doesn't work.

    It is SYNTHESISED rather than written into each needs.txt, for two reasons:

    * every species must have it, so a file is the wrong home -- a keeper who
      deleted the block would lose petting altogether, which is not an edit
      anybody means to make;
    * the answer to "where do I change it" is already in the species JSON, as
      `care_action_label`, and has been all along. Cats are Petted, snails are
      Misted, birds are Visited, mosslings are Tended, brownies are given
      gifts. That field is the word, so the word is findable today.

    A species' needs.txt MAY still declare its own `affection` block, and it
    wins -- same override rule a need already has for the topped-up state
    words. The default underneath just means nobody has to write one.

    The rate is the park's own `affection_decay_seconds` dial, so a keeper who
    has already tuned petting keeps exactly the setting they tuned.
    """
    # load_types stores each species as {"spec": <the JSON>}, so the fields are
    # a level down. The `or entry` tail matches the tolerant read at the top of
    # this module: a caller holding a bare spec dict gets the same answer as
    # one holding a loaded entry.
    entry = SPECIES_DATA.get(species_id) or {}
    spec = entry.get("spec") or entry or {}
    word = (spec.get("care_action_label") or "Pet").strip() or "Pet"
    # Its own three words, so every surface that prints a need reads properly.
    # It cannot fall through to the park-wide rungs in needs_words.txt: those
    # are STUBS meant to be completed by a label -- "low on water" -- and on
    # their own produce "Rosey and Smokey are low on." A need without state
    # words has always had that hole; petting is simply the first one shipped
    # without any, so it is the first to show it.
    return {
        "key": AFFECTION_NEED,
        "label": format_announcement("need_affection_label", action=word)
                 or word,
        "verb_present": word,
        "full_word": format_announcement("need_affection_full"),
        "low_word": format_announcement("need_affection_low"),
        "empty_word": format_announcement("need_affection_empty"),
        "decay_seconds": max(1, int(SETTINGS.get("affection_decay_seconds",
                                                 21600))),
    }


def declared_needs(species_id):
    """Exactly what a species' needs.txt says, and nothing else. [] if it has
    no file.

    The narrow question, for the layers that are about the FILE: the parser,
    the top-up, the authoring walkthrough, `edit <critter> what they need`.
    Those must not be shown petting, because petting is not in the file --
    offering to edit a block that isn't there, and writing it back as though it
    had been, is how a keeper ends up with a park that disagrees with its own
    content.

    mtime-cached like every other word file, so editing it works next turn
    without a restart.
    """
    path = TEXT_DIR / "species" / str(species_id) / "needs.txt"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return []
    hit = _NEEDS_CACHE.get(species_id)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        parsed = _parse_needs_text(path.read_text(encoding="utf-8"))
    except OSError:
        parsed = []
    _NEEDS_CACHE[species_id] = (mtime, parsed)
    return parsed


def species_needs(species_id):
    """Everything a creature of this species needs looking after -- petting
    first, then whatever its needs.txt declares. Never empty: every species can
    be petted.

    The broad question, for the layers that are about the GAME: decay, tending,
    what the detail view lists, which verbs the content declares. Use
    `declared_needs` instead wherever the file itself is the subject.

    Petting is rebuilt on each call rather than cached with the file, because
    it is read from the species JSON and the park's settings -- retuning
    `affection_decay_seconds` has to take effect without anyone touching a
    needs.txt to invalidate the cache it isn't in.
    """
    declared = declared_needs(species_id)
    # A file that declares its own affection block wins outright -- the same
    # override rule a need already has for its state words. Otherwise the
    # synthesised one goes FIRST, because a person scanning a creature for how
    # to look after them should not have to reach the end to find the oldest
    # thing they can do for it.
    if any(n.get("key") == AFFECTION_NEED for n in declared):
        return list(declared)
    return [affection_need(species_id)] + list(declared)


def tend_creature_need(cat, key, amount=0.34):
    """Raise one creature's need by `amount`, and say where it landed.

    The twin of pet_cat, for everything a species declares beyond petting. The
    default is a third, so three goes fill an empty one -- caring for a whole
    room shouldn't be one keystroke, and shouldn't be twenty either.

    Reads through creature_need_value, so a need nobody has touched starts from
    the right place: full if it drains, nothing if it's training. Without that,
    the first `brush` on a fresh cat would jump it from 0 to a third and read
    as though the animal had been neglected all along.
    """
    needs = [n for n in species_needs(cat.get("species", "cat"))
             if n.get("key") == key]
    if not needs:
        return None
    need = needs[0]
    was = creature_need_value(cat, need)
    landed = min(1.0, was + max(0.0, amount))
    # Petting writes back to the field the rest of the game reads, rather than
    # into the needs bag -- the other half of the read-through in
    # creature_need_value. Keeping one home for the value is what lets the
    # breeding gate and the beloved marker go on working untouched, and what
    # keeps a pre-existing save honest: there is no second copy to drift.
    if key == AFFECTION_NEED:
        cat["affection"] = landed
        return landed
    cat.setdefault("needs", {})[key] = landed
    return landed


def data_declared_verbs():
    """{the word: what it tends} for every verb the CONTENT declares.

    A room type's meters and a species' needs both name the action word for
    the thing they describe. Until now those words only ever reached the
    DISPLAY -- the park would say "Forked the hay" and then answer "I don't
    know the word 'fork' yet" when you typed it. A file that says a word the
    game won't hear is the two-way-words failure in its purest form.

    Values are {"kind": "meter"|"need", "key": ..., "sources": [...]}.

    **Shipped verbs are excluded here, by construction.** Seven of the
    eighteen words the current content declares are already verbs, and two of
    those are dangerous: `refresh` (a glade's water) is how you reload the
    game's definitions, and `visit` (a bird's care action) is how you walk to
    a room. Letting content capture them would change what an existing command
    does, in a park where somebody has been typing it for months. So the rule
    is: the shipped table always wins, and a data verb only exists for a word
    the game does not already know. `pet` / `feed` / `clean` / `tend` are
    already care verbs and keep doing exactly what they do.

    A multi-word phrase whose FIRST word is already a verb is dropped whole --
    'leave gifts' can never fire, because `leave` owns that line on its own.
    That is the rule in CLAUDE.md about multi-word verbs, applied to content.
    """
    try:
        import tff_vocab
        shipped = set(tff_vocab.verb_word_map())
    except Exception:                       # pragma: no cover
        shipped = set()
    out = {}

    def offer(word, kind, key, source, label=""):
        word = (word or "").strip().lower()
        if not word or word in shipped:
            return
        if " " in word and word.split()[0] in shipped:
            return                          # 'leave gifts' -- leave is taken
        slot = out.setdefault(word, {"kind": kind, "key": key,
                                     "label": label, "sources": []})
        if slot["kind"] == kind and slot["key"] == key:
            slot["sources"].append(source)

    for tid, spec in (ROOM_TYPES or {}).items():
        for meter in (spec or {}).get("meters", []) or []:
            offer(meter.get("verb_present"), "meter", meter.get("key"),
                  f"{tid}/{meter.get('key')}", meter.get("label"))
    for sid in (SPECIES_DATA or {}):
        for need in species_needs(sid):
            offer(need.get("verb_present"), "need", need.get("key"), sid,
                  need.get("label"))
    return out


def creature_need_value(cat, need):
    """Where this creature stands on one of its species' needs, 0..1.

    An absent value means never touched, and what that SHOULD read as depends
    on the need:

    * a need that DRAINS starts FULL. Inventing "grooming" for cats must not
      retroactively neglect every cat alive -- exactly the rule
      reconcile_room_meters follows for a new room meter, and the one the
      meter_draw scale was chosen for: no existing park may get harsher.
    * a need that never drains is TRAINING, and starts at nothing, because you
      have not taught them anything yet.

    So the same absent value means "fine" for grooming and "not started" for
    sitting, which is what a person would expect of each.
    """
    # Petting reads THROUGH to the field it has always lived in. The spec is
    # deliberate that purity costs more than it is worth here: cat["affection"]
    # is read by the breeding gate (breed_min_care), the mood words, the
    # settled/beloved threshold and the litter bonus, and every save on disk
    # already carries it. Reading through means no park migrates and no
    # consumer changes -- and it means the 0.5 an untouched creature starts on
    # is preserved, rather than a never-touched need's "starts full".
    if need.get("key") == AFFECTION_NEED:
        try:
            return max(0.0, min(1.0, float(cat.get("affection", 0.5))))
        except (TypeError, ValueError):
            return 0.5
    stored = (cat.get("needs") or {}).get(need.get("key"))
    if stored is not None:
        try:
            return max(0.0, min(1.0, float(stored)))
        except (TypeError, ValueError):
            pass
    return 0.0 if not need.get("decay_seconds") else 1.0


LADDERS = {
    # name in the file -> the rungs, highest first, and how it compares.
    #
    # WHERE A WORD BEGINS is the knob a keeper actually wants: "decide that
    # 'getting low' starts at 40 rather than 20, so the park worries sooner".
    # The rung SET stays here, because adding a rung needs a word for it too
    # (in meters.txt / needs_words.txt / how_close.txt / describing.txt) and
    # that is a bigger job than moving a number.
    #
    # `strict` is per-ladder on purpose and is NOT tidy-uppable. Meters, bonds
    # and moods ask `>=`; both need ladders ask `>`. One rule for all of them
    # would move every need's boundary at exactly 0.66, invisibly, for animals
    # somebody is already looking after.
    "room meters": {
        "rungs": (("full", "call a full one", False),
                  ("fine", "call a fine one", False),
                  ("low", "call a low one", False)),
        "floors": {"full": 0.95, "fine": 0.5, "low": 0.2},
        "rest": "call an empty one",
    },
    "bonds": {
        "rungs": (("beloved", "beloved", False),
                  ("connected", "connected", False),
                  ("warming", "warming", False), ("met", "met", False)),
        "floors": {"beloved": 0.9, "connected": 0.55, "warming": 0.2,
                   "met": 0.02},
        "rest": "stranger",
    },
    "needs that run out": {
        "rungs": (("full", "call a full one", True),
                  ("low", "call a low one", True)),
        "floors": {"full": 0.66, "low": 0.25},
        "rest": "call an empty one",
    },
    "needs you teach": {
        # NOT uniform, and this is the one the boundary sweep caught: the
        # top rung was written `at < 0.66 else learned`, so 0.66 IS learned
        # (>=), while 'coming along' starts strictly above 0.01. One flag for
        # the ladder gets that rung wrong in silence.
        "rungs": (("learned", "call a learned one", False),
                  ("coming along", "call one coming along", True)),
        "floors": {"learned": 0.66, "coming along": 0.01},
        "rest": "call an untaught one",
    },
    # Affection, and the reason this one earns its place: 0.9 was written out
    # THREE separate times -- SETTLED_AFFECTION, is_beloved's default, and the
    # top of _mood_word_for -- and nothing checked that they agreed. They are
    # one rung now, named once.
    "affection": {
        "rungs": (("beloved", "beloved", False), ("happy", "happy", False),
                  ("content", "content", False)),
        "floors": {"beloved": 0.9, "happy": 0.6, "content": 0.3},
        "rest": "lonely",
    },
}

_LADDER_CACHE = {}


def _ladders_path():
    return TEXT_DIR / "park_words" / "how_much.txt"


def ladder_template():
    """Seed body for how_much.txt, written OUT of LADDERS so the file and the
    code cannot disagree about what the park ships with.

    Amounts are shown out of 100, because "getting low starts at 20" is a
    sentence a person can hold and "0.2" is not.
    """
    out = [
        "# How much is enough -- where each word starts.",
        "#",
        "# The park has words for how full something is: a meter is 'fine' or",
        "# 'getting low', an animal is 'happy' or 'lonely', a bond is",
        "# 'warming' or 'beloved'. This file is where each of those words",
        "# BEGINS. The words themselves live elsewhere -- meters.txt,",
        "# describing.txt, needs_words.txt, how_close.txt -- and changing a",
        "# number here doesn't rename anything, it moves the line.",
        "#",
        "# Everything is out of 100. Read a line as 'from here upwards'.",
        "# So under Room meters, `low: 20` means anything from 20 up to the",
        "# next line is called low; below 20 it is empty. Raise it to 40 and",
        "# the park starts worrying sooner.",
        "#",
        "# Each block is a thing that has levels, then its words highest",
        "# first. TWO blank lines between blocks. The bottom rung has no line",
        "# of its own -- it is whatever is left underneath.",
        "",
    ]
    for name in ("room meters", "bonds", "needs that run out",
                 "needs you teach", "affection"):
        spec = LADDERS[name]
        out.append("")
        out.append(name[:1].upper() + name[1:])
        for word, _key, _st in spec["rungs"]:
            out.append("%s: %g" % (word, spec["floors"][word] * 100))
        out.append("")
    return "\n".join(out).strip() + "\n"


# Asking the disk "has this file changed?" costs about as much as reading it on
# Windows. The word files were asked once per CREATURE: 9,700 asks for one
# 'look' at a big park, 11,000 for the news on every move -- the whole cost of
# a turn (measured 7 Dec 2026: a move on a 13,564-creature park took 1.7 s, of
# which the park itself took 0.24). Now each file is asked once per MOVE, and
# once per heartbeat. An edit still lands on the very next move: that is when
# the next ask happens.
_TURN = [0]
_IN_MOVE = [0]
_STAMPS = {}


class one_move(object):
    """Wrap a move or a heartbeat: inside it, each word file is asked about
    once. Outside one -- a check calling the park directly, a tool -- every
    ask goes to the disk, exactly as before, so an edit is never missed.
    Nests: an inner run inside a move is part of the same move."""

    def __enter__(self):
        if not _IN_MOVE[0]:
            _TURN[0] += 1
        _IN_MOVE[0] += 1
        return self

    def __exit__(self, *exc):
        _IN_MOVE[0] -= 1
        return False


def move_key():
    """Which move is running, or None outside one."""
    return _TURN[0] if _IN_MOVE[0] else None


def file_stamp(path):
    """The file's modification time (None if it can't be read), asked of the
    disk at most once per move; outside a move, always asked."""
    key = str(path)
    turn = move_key()
    if turn:
        hit = _STAMPS.get(key)
        if hit is not None and hit[0] == turn:
            return hit[1]
    try:
        stamp = os.stat(key).st_mtime
    except OSError:
        stamp = None
    if turn:
        _STAMPS[key] = (turn, stamp)
    return stamp


def ladder_floors(name):
    """(floors, strict, fallback) for one ladder -- the file's numbers over the
    shipped ones.

    mtime-cached, and that is not politeness. `_meter_level_key` runs for every
    meter in every room on every heartbeat, five seconds apart, over a park with
    27 rooms; `need_level_key` runs per creature per need. Re-reading a file per
    call would be the whole cost of a turn. Compiled once into a flat tuple,
    highest first, so the lookup is a walk down at most four pairs.
    """
    spec = LADDERS.get(name)
    if not spec:
        return ((), "")
    path = _ladders_path()
    stamp = file_stamp(path)
    hit = _LADDER_CACHE.get(name)
    if hit and hit[0] == stamp:
        return hit[1]
    floors = dict(spec["floors"])
    if stamp is not None:
        try:
            for block in tff_rules.read_blocks(
                    path.read_text(encoding="utf-8")):
                if tff_rules.normalise_label(block.name) != name:
                    continue
                for word, raw in block.lines.items():
                    if word not in floors:
                        continue
                    try:
                        # Out of 100 in the file, 0..1 inside. A number the
                        # park cannot read leaves that rung where it was
                        # rather than moving it somewhere surprising.
                        floors[word] = max(0.0, min(1.0, float(raw) / 100.0))
                    except (TypeError, ValueError):
                        pass
        except OSError:
            pass
    compiled = (tuple((floors[w], k, st) for w, k, st in spec["rungs"]),
                spec["rest"])
    _LADDER_CACHE[name] = (stamp, compiled)
    return compiled


def ladder_rung(name, value):
    """Which rung `value` sits on, for the ladder called `name`."""
    floors, rest = ladder_floors(name)
    return tff_rules.ladder_key(value, floors, fallback=rest)


def ladder_floor(name, word):
    """The amount one named rung starts at, 0..1.

    This is what lets three places that all meant 0.9 stop writing 0.9.
    """
    floors, _rest = ladder_floors(name)
    spec = LADDERS.get(name) or {}
    want = dict((k, f) for f, k, _s in floors)
    for w, key, _s in spec.get("rungs", ()):
        if w == word:
            return want.get(key, spec.get("floors", {}).get(word, 0.0))
    return spec.get("floors", {}).get(word, 0.0)


def need_level_key(need, value):
    """Which rung of a need `value` sits on, as a stable key. Never a word.

    The bond_tier / bond_word split, applied to needs: compare the KEY, print
    the word. Reading the printed word instead is how the server's low-meter
    notice quietly stopped firing for anyone who renamed 'getting low' -- and
    the same trap in reverse is what stranded the taught rungs in code.

    Two ladders, because there are two kinds of need. A need that never runs
    out is something you TEACH, so "full" would be an odd word for it: it
    starts at nothing and climbs. One that runs out is kept topped up.
    """
    at = max(0.0, min(1.0, float(value or 0.0)))
    # Both ladders live in park_words/how_much.txt now, and BOTH are strict --
    # `> floor`, not `>=`. Meters and bonds are the other way round, and one
    # rule for all four would move every need's boundary at exactly 0.66 for
    # animals somebody is already looking after. See tff_rules.ladder_key.
    return ladder_rung("needs that run out" if need.get("decay_seconds")
                       else "needs you teach", at)


def need_state_word(need, value):
    """What the park SAYS for where a need stands. The printing half.

    Three layers, narrowest first, the same order as everything else here:

      1. what THIS need says about itself, in its species' own needs.txt
         ("when it is full: gleaming") -- so a species can be specific;
      2. the park-wide word for that rung, from park_words/needs_words.txt;
      3. the shipped word, if the file is missing or unreadable.

    Layer 2 did not exist for the taught rungs at all until now: "not started"
    / "coming along" / "got it" were an inline if-chain here, so a park could
    rename every word around them and those three stayed English forever.
    """
    key = need_level_key(need, value)
    own = need.get({"call a full one": "full_word",
                    "call a low one": "low_word",
                    "call an empty one": "empty_word"}.get(key, ""))
    if own:
        return own
    try:
        import tff_vocab
        return tff_vocab.need_words(TEXT_DIR / "park_words").get(key, key)
    except Exception:                       # pragma: no cover
        import tff_vocab
        return tff_vocab.NEED_LEVEL_WORDS.get(key, key)


# ===== One idea of a measure =====
#
# The park has six numbers that move, and until now it had six ways of asking
# about them: a room's meters, a need that runs out, a need you teach,
# affection, a bond with one keeper, and age. Every one of them is the same
# shape underneath -- a value, a direction, a speed (possibly *never*), and a
# ladder of named rungs -- and `LADDERS` above already holds five of the six
# ladders in one table. This is the other half of that: one way to ASK.
#
# Why it matters, and it is not tidiness. Sage, 2026-09-06:
#
#     "Ideally the code measures. That's it."
#
# The park is meant to become a game whose rules live in files a non-coder can
# write -- `when: sunning is empty`, `when: the pond is low`, `when: you are
# beloved to them`. Built on six separate features, that language grows six
# separate kinds of condition, and the seventh measure anyone adds needs
# Python before it can be asked about at all. Built on one, every measure
# added afterwards is askable for free. See
# `docs/design/what-kind-of-thing-is-it.md`.
#
# **This layer only READS.** It does not decay anything, tend anything, or own
# any value -- every number still lives exactly where it always did, and every
# existing caller is untouched. Unifying the *asking* is safe and provable;
# unifying the decay passes would change behaviour and is not this job.
#
# **It returns a rung KEY and never a word.** The words live in four different
# places (needs and bonds here, meters and life stages up in tff_play_core,
# because that is where their files are read) and moving them would be a
# different change. Compare the key, print the word -- the same rule
# bond_tier/bond_word and need_level_key/need_state_word already follow.
#
# One honest wrinkle, found while writing this and worth keeping: **age is not
# one clock.** Whether a creature is a baby is a `mature_at` TIMESTAMP; whether
# it is an elder is its age against a species threshold. So its rung is not a
# floor comparison over one value the way the other five are. That is exactly
# why a measure reports a `rung` rather than exposing its floors -- an
# interface built around floors would have had to special-case the one measure
# that does not have any.

# What a condition may name, and what kind of thing it turns out to be. The
# NAMES here are stable keys, not the words anyone reads.
MEASURE_METER = "meter"
MEASURE_NEED = "need"
MEASURE_BOND = "bond"
MEASURE_AGE = "age"

# The life-stage rungs, highest first. Stable keys; the words come from
# describing.txt via tff_play_core._stage_word.
LIFE_STAGES = ("elder", "adult", "baby")


def life_stage_rung(cat):
    """Which life stage a creature is on, as a stable key.

    The rule, unchanged and read straight off the two existing predicates:
    not mature yet -> baby; past the species' old-age threshold -> elder;
    otherwise adult. Lifted here so a condition can ask for it the same way it
    asks for anything else, and so the wording in tff_play_core keeps being
    the only place that turns it into English.
    """
    if not is_mature(cat):
        return "baby"
    if is_elder(cat):
        return "elder"
    return "adult"


def ladder_rungs(name):
    """Every rung key a ladder can report, highest first, or () if unknown.

    What a condition reader needs to tell `sunning is empty` (a rung that
    exists) from `sunning is sparkly` (a typo it must be able to complain
    about, by name, rather than silently never matching). Five ladders keep
    their rungs in LADDERS; life stages keep theirs in LIFE_STAGES, because
    they are not floors over one value -- see life_stage_rung.
    """
    if name == "life stages":
        return tuple(LIFE_STAGES)
    spec = LADDERS.get(name)
    if not spec:
        return ()
    return tuple([key for _word, key, _strict in spec["rungs"]] + [spec["rest"]])


def _measure(kind, key, name, value, rung, ladder="", rises=False,
             rate_seconds=0.0, scale="fraction", subject_note=""):
    """One measure, as every caller sees it. A plain dict on purpose: it is
    about to be handed to a condition reader that must not need to know any of
    our classes."""
    return {
        "kind": kind,
        "key": key,
        # What a person would write in a file to name this measure. Lower
        # case, spaces not underscores, because that is what a `when` line
        # looks like.
        "name": name,
        "value": float(value),
        "rung": rung,
        "ladder": ladder,
        # Whether it only ever goes up. A bond and a need you teach do; a
        # meter, a need that runs out and affection do not. Age does, and is
        # the only one with no ceiling.
        "rises": bool(rises),
        # How long from full to empty, or 0.0 for never. `never` is not a
        # missing value -- it is the whole meaning of a need you teach.
        "rate_seconds": float(rate_seconds or 0.0),
        # 'fraction' is 0..1. 'seconds' is age, and it is the only one.
        "scale": scale,
        "note": subject_note,
    }


def _room_measures(room):
    """Every measure a ROOM carries: one per meter it actually has."""
    out = []
    type_spec = ROOM_TYPES.get(room.get("type", "indoor"), {}) or {}
    by_key = {m.get("key"): m for m in (type_spec.get("meters") or [])
              if m.get("key")}
    for key, value in (room.get("meters") or {}).items():
        spec = by_key.get(key) or {}
        try:
            at = max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            at = 0.0
        out.append(_measure(
            MEASURE_METER, key,
            (spec.get("label") or key).strip().lower(),
            at, ladder_rung("room meters", at),
            ladder="room meters",
            rate_seconds=spec.get("decay_seconds") or 0.0))
    return out


def _creature_measures(cat, keeper=""):
    """Every measure a CREATURE carries: its species' needs (affection is one
    of them already), its bond with `keeper`, and its age."""
    out = []
    for need in species_needs(cat.get("species", "cat")):
        at = creature_need_value(cat, need)
        rate = need.get("decay_seconds") or 0.0
        out.append(_measure(
            MEASURE_NEED, need.get("key", ""),
            (need.get("label") or need.get("key") or "").strip().lower(),
            at, need_level_key(need, at),
            ladder=("needs that run out" if rate else "needs you teach"),
            rises=not rate, rate_seconds=rate))
    at = bond_with(cat, keeper)
    out.append(_measure(
        MEASURE_BOND, "bond", "how close",
        at, bond_tier(at), ladder="bonds", rises=True,
        subject_note=(keeper or "").strip()))
    seconds = cat_age_seconds(cat)
    out.append(_measure(
        MEASURE_AGE, "age", "age",
        seconds, life_stage_rung(cat),
        ladder="life stages", rises=True, scale="seconds"))
    return out


def measures_on(subject, keeper=""):
    """Every measure this subject carries, as a list of measure dicts.

    `subject` is a creature dict or a room dict. Anything else gets an empty
    list rather than a guess -- a condition that names a measure on the wrong
    kind of thing should read as "no such measure", not crash a tick.
    """
    if not isinstance(subject, dict):
        return []
    if subject.get("species") is not None:
        return _creature_measures(subject, keeper=keeper)
    if subject.get("meters") is not None or subject.get("slot_count") is not None:
        return _room_measures(subject)
    return []


def measure_on(subject, name, keeper=""):
    """One measure by the name a condition wrote, or None.

    Matched on the measure's `name` first (what a person types -- "water
    quality", "grooming", "how close") and its stable `key` second, both
    case- and space-insensitively, so a file that says `water_quality` and one
    that says "Water quality" both land. Nothing here guesses or
    near-matches: a condition that does not resolve must be reportable as a
    mistake in the file, and a fuzzy hit would hide it.

    **Needs are walked before the built-ins**, so a species whose needs.txt
    named a need "age" or "how close" would SHADOW the real one and every
    condition about life stage on that species would quietly answer about the
    need. No shipped species does, and `dev/measures_smoke.py` checks all of
    them so the day somebody writes it the suite says so -- rather than one
    species going subtly wrong in a way nobody could see from the outside.
    """
    want = " ".join((name or "").replace("_", " ").split()).lower()
    if not want:
        return None
    found = measures_on(subject, keeper=keeper)
    for m in found:
        if m["name"] == want:
            return m
    for m in found:
        if str(m["key"]).replace("_", " ").lower() == want:
            return m
    return None


def measure_names(subject, keeper=""):
    """Every name a condition may write for this subject, in the order the
    park would list them. For the "what can a `when` see?" question, and for
    telling somebody what they could have meant when a name does not resolve.
    """
    return [m["name"] for m in measures_on(subject, keeper=keeper)]


def decay_creature_needs(state, elapsed_seconds):
    """Run every ROOM creature's species-declared needs down by the elapsed
    window. Returns nothing; mutates in place.

    ONE function, called from both apply_elapsed_time and the server's
    heartbeat. Those are the two copies of the world's clock, and
    dev/meter_draw_smoke.py exists because a previous pair of them drifted --
    so this one is shared rather than mirrored, and the smoke pins that
    calling either route lands in the same place.

    Room creatures only, matching affection exactly: the village is a
    sanctuary with its meters frozen, and the den is a nursery. Decaying a
    need for an animal nobody can reach would be a chore you cannot do.

    A need whose decay is 0 is skipped entirely -- that is training, a track
    that only ever goes up.
    """
    if elapsed_seconds <= 0:
        return
    by_species = {}
    for room in state.get("rooms", []):
        for cat in room.get("creatures", []):
            sid = cat.get("species", "cat")
            if sid not in by_species:
                by_species[sid] = species_needs(sid)
            needs = by_species[sid]
            if not needs:
                continue
            for need in needs:
                rate = need.get("decay_seconds") or 0
                if rate <= 0:
                    continue            # never runs out; this is training
                now_at = creature_need_value(cat, need)
                landed = max(0.0, now_at - elapsed_seconds / rate)
                if need["key"] == AFFECTION_NEED:
                    # Petting drains here now, and ONLY here. It used to have
                    # its own loop in apply_elapsed_time and a hand-written
                    # mirror of that loop in the server's tick_world; folding
                    # it in deleted both. Two copies of a decay loop have
                    # drifted before -- dev/meter_draw_smoke.py exists because
                    # a previous pair did -- so the fix is one shared function
                    # rather than a comment asking the copies to agree.
                    cat["affection"] = landed
                else:
                    cat.setdefault("needs", {})[need["key"]] = landed


def reconcile_room_meters(room):
    """Make a room's meters match the meters its TYPE declares. Returns the
    (added, removed) meter keys, so a caller can SAY what happened.

    The keeper, 2026-08-19: edited the Sunbeam Nook type from a meter called
    "Glimmers" to Light / Warmth / Reflectivity, was told "Lovely -- changed",
    and `glimmer depths` went on saying `Care: Glimmers full.` for the rest of
    the morning. `reload` didn't help, because nothing was stale: the type on
    disk was correct and the ROOM carried its own copy of the meters, which
    nothing reconciled. The edit worked and the game looked broken.

    A room's allowed_species has been re-derived from the type on every load
    for a long time (see the block in load_state that calls this). Meters never
    were. This is that same rule, for the other half of a room type.

    **New meters arrive FULL.** That is not politeness, it is the difference
    between a fix and a disaster: an existing park whose rooms suddenly gained
    three empty meters would open to a wall of neglect and animals that can't
    breed, which is a worse bug than the one being fixed. Same reasoning as the
    meter_draw scale -- no existing park may get harsher.

    A meter the type no longer declares is dropped. It has nothing to refill it
    and nothing to explain it; leaving it is how "Glimmers" survived.
    """
    type_spec = ROOM_TYPES.get(room.get("type", "indoor"), {})
    declared = [m["key"] for m in type_spec.get("meters", []) if m.get("key")]
    if not declared:
        # A type with no meters of its own: leave the room exactly as it is.
        # Blanking it here would wipe a park whose types failed to load.
        return [], []
    meters = room.setdefault("meters", {})
    added = [k for k in declared if k not in meters]
    removed = [k for k in meters if k not in declared]
    for key in added:
        meters[key] = 1.0
    for key in removed:
        meters.pop(key, None)
    # Prune the refill clock for ANY meter the type no longer declares, not
    # just the ones dropped on this pass -- a timestamp can outlive its meter
    # across several edits, and a leftover nobody can see is the same shape of
    # bug as the one this function exists to fix.
    stamps = room.get("meter_last_refilled")
    if isinstance(stamps, dict):
        for key in [k for k in stamps if k not in declared]:
            stamps.pop(key, None)
    return added, removed


def _keep_unreadable_save(path):
    """Copy a save we could not PARSE somewhere safe, and hand back its name.

    Best-effort, and deliberately shaped like `_backup_before_reset`: a copy
    that fails must never stop the park opening, so a copy problem costs the
    copy, not the park. Stamped with the time, because a park that fails to
    load once usually fails again and a fixed name would overwrite the first
    copy -- and the FIRST one is the park worth having back.
    """
    try:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dst = path.with_name("%s.unreadable-%s.bak" % (path.name, stamp))
        shutil.copy2(str(path), str(dst))
        return dst.name
    except OSError:
        return ""


def load_state():
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, json.JSONDecodeError):
            # A park we cannot READ is not a park to throw away. This used to
            # fall straight through to new_state(), and the next save -- the
            # hosted heartbeat's, five seconds later -- wrote that empty park
            # over the original. It cost a real keeper twelve rooms and about
            # 145 animals on 2026-09-02, silently, with nobody typing.
            #
            # `reset` is the one command playing on cannot undo and it takes a
            # copy first; its docstring says why, and it applies with more
            # force here, because reset at least ASKS. Keep the bytes, then
            # carry on: a corrupt file must not brick the park either.
            kept = _keep_unreadable_save(STATE_FILE)
            state = new_state()
            if kept:
                # Carried on the state so a caller can SAY it happened rather
                # than leaving the player to notice an empty park by
                # themselves. dev/unreadable_save_smoke.py holds all of this.
                state["_unreadable_backup"] = kept
    else:
        state = new_state()
    state.setdefault("village", [])
    state.setdefault("village_name", "Village")
    state.setdefault("den", [])
    state.setdefault("den_name", "the den")
    # One-time migration of OLD-model den families to the new model.
    # The den used to hold whole VILLAGE-bred families (parents + young);
    # it now holds only overflow YOUNG from room litters. A den that still
    # has a `den_role == "parent"` is pre-redesign, and the new
    # den_homecoming_pass (which sends grown den residents to the wild)
    # would wrongly send those settled PARENTS off. So migrate once, safely:
    # parents and any already-grown residents go HOME to the village (never
    # the wild); still-growing young stay as overflow young with a fresh
    # keep-cue. Gated on a "parent" being present, so new-model dens (young
    # only, no parents) are never touched.
    _den = state.get("den", [])
    if any(c.get("den_role") == "parent" for c in _den):
        _now = time.time()
        _keep = []
        for _c in _den:
            _grown = _c.get("den_role") == "parent" or is_mature(_c)
            for _k in ("litter_id", "ready_since", "den_announced",
                       "dependent_on", "dependent_until"):
                _c.pop(_k, None)
            if _grown:
                _c.pop("den_role", None)
                _c.pop("in_den_since", None)
                _c["moved_to_village_at"] = _now
                state.setdefault("village", []).append(_c)
            else:
                _c["den_role"] = "young"
                _c["in_den_since"] = _now
                _keep.append(_c)
        state["den"] = _keep
    # Pairs whose breeding succeeded but whose babies haven't been born
    # yet (gestation phase, added late May 2026). Pre-feature saves
    # initialise this to an empty list; gestation_seconds defaults to 0
    # for shipped/legacy species so attempt_breed still produces an
    # immediate birth as before.
    state.setdefault("expecting", [])
    # Persistent list of creatures that left for the wild. Each entry is
    # a small dict (name, species, left_at, age_seconds_at_leaving). The
    # Stats section's "In memory" panel reads this; nothing else mutates
    # it except the wild-emigration pass when it removes a creature.
    state.setdefault("remembered", [])
    # Bonding is a clock on each creature now (see progress_pairing). The old
    # every-possible-couple timers are dropped on the way in -- they were the
    # bulk of a long-running save, and there's nothing in them worth keeping:
    # every entry held the same number, and each creature's own clock picks up
    # from zero on the next tick.
    state.pop("pair_progress", None)
    state.setdefault("last_breed_per_pair", {})
    state.setdefault("next_pair_num", 1)
    state.setdefault("settings", {})
    inventory = state.setdefault("inventory", {})
    inventory.setdefault("common", {})
    inventory.setdefault("uncommon", {})
    # Objects and treasures used to be stored as flat lists where every
    # find appended a new dict — so 3 cozy baskets meant 3 list entries
    # cluttering the inventory. They're now stored as
    # {name: {"count": N, "description": "..."}} dicts, the same shape
    # as the common/uncommon item buckets. Migrate older saves on load.
    inventory["objects"] = _migrate_collectibles(inventory.get("objects"))
    inventory["treasures"] = _migrate_collectibles(inventory.get("treasures"))
    state.setdefault("last_dig_date", "")
    state.setdefault("digs_used_today", 0)
    state.setdefault("next_room_num", len(state.get("rooms", [])) + 1)
    # Existing saves are treated as "already seen the how-to-play" — only
    # genuinely fresh new_state() launches with seen_help=False.
    state.setdefault("seen_help", True)
    for room in state.get("rooms", []):
        room.setdefault("meter_last_refilled", {})
        room.setdefault("type", "indoor")
        # Reconcile the room's allowed_species against the species-derived
        # compatible-species list for this room type. Two goals here, in
        # tension:
        #  1. Preserve any per-instance narrowing the player set (so if
        #     they said "this room only allows cats" out of a type that
        #     allows [cat, hamster], that narrowing survives reloads).
        #  2. Prune species whose specs no longer claim this room type
        #     (so a room can't allow species the species itself doesn't
        #     say it lives in).
        # Resolution: intersect existing allowed_species with type compat.
        # If allowed_species is missing entirely (pre-feature save, or new
        # migration), fall back to the full type compat list.
        #
        # An EMPTY allowed_species means OPEN -- any species may live here.
        # That is the deliberate meaning of a room type nobody claims yet:
        # you must be able to invent a room BEFORE you have animals for it
        # (that is how adoption works -- build the home, then adopt into it).
        # See `room_allows_species`. Previously this branch fell back to
        # ["cat"], which silently turned every speciesless room into a cat
        # room -- it is what happened to the kin-authored Threshold, whose
        # author had designed it for the dogs. No cat fallbacks here.
        type_compat = room_type_compatible_species(room["type"])
        existing = room.get("allowed_species")
        if existing is None:
            room["allowed_species"] = list(type_compat)
        else:
            intersected = [s for s in existing if s in type_compat]
            if intersected:
                room["allowed_species"] = intersected
            elif type_compat:
                # Empty intersection (e.g., type was edited and nothing
                # the user picked is still supported). Reset to full
                # compat rather than silently locking the room down.
                room["allowed_species"] = list(type_compat)
            else:
                # Nothing claims this room type -- leave it open rather than
                # inventing an occupant for it.
                room["allowed_species"] = []
        reconcile_room_meters(room)
        for cat in room.get("creatures", []):
            cat.setdefault("species", "cat")
            cat.setdefault("parent_pair_id", None)
            if not cat.get("description"):
                # random_description's species_id default is "cat", which
                # silently leaked cat descriptions ("A sleepy tabby…")
                # onto every non-cat creature missing a description in a
                # legacy save. Pass the creature's actual species so the
                # backfill draws from the right pool (or returns "" if
                # that species' pool is empty).
                cat["description"] = random_description(
                    cat.get("species", "cat"),
                )
    for cat in state.get("village", []):
        if not cat.get("description"):
            cat["description"] = random_description(
                cat.get("species", "cat"),
            )
    for cat in state.get("den", []):
        if not cat.get("description"):
            cat["description"] = random_description(
                cat.get("species", "cat"),
            )
    # Retire the old daily-dig ceiling. Parks created before digs_per_day
    # gained "0 = unlimited" semantics stored the old hardcoded default of
    # 500. Bump exactly that value to the new unlimited default, so an
    # existing park (which has no in-game way to reach the settings editor
    # if it's an AI's park) isn't stuck at a limit that no longer fits the
    # game's scale. A deliberately-chosen custom number is left untouched;
    # this persists on the next save.
    _pk_settings = state.get("settings")
    if isinstance(_pk_settings, dict) and _pk_settings.get("digs_per_day") == 500:
        _pk_settings["digs_per_day"] = 0
    sync_settings_from_state(state)
    # One-shot migration: pre-redesign saves stored creature ages in
    # game-days (`age_days`). The redesign uses `age_seconds` directly.
    # Convert and drop the old key so the rest of the code only sees one
    # field. Using SETTINGS["seconds_per_game_day"] (synced from state
    # above) preserves the original time scale a player was using.
    legacy_spgd = float(SETTINGS.get("seconds_per_game_day", 3600) or 3600)
    def _migrate_age(cat):
        if "age_days" in cat and "age_seconds" not in cat:
            try:
                cat["age_seconds"] = float(cat["age_days"]) * legacy_spgd
            except (TypeError, ValueError):
                cat["age_seconds"] = 0.0
        cat.pop("age_days", None)
        # Backfill life-stage announcement stamps so creatures that were
        # already elder/retired BEFORE the milestone-announcement feature
        # shipped don't all fire announcements on the first check after
        # upgrade. A player loading a save with 30 elders shouldn't hear
        # 30 "is now an elder" lines on launch — those transitions
        # happened before the feature existed.
        if is_too_old_to_breed(cat):
            cat.setdefault("elder_announced", True)
            cat.setdefault("retired_announced", True)
        elif is_elder(cat):
            cat.setdefault("elder_announced", True)

    def _migrate_colors(cat):
        # One-time roll for creatures that pre-date the colors feature.
        # Once stamped, this never re-rolls — the creature's colors are
        # part of who they are. Species with an empty colors.txt skip
        # the stamp entirely (the detail panel just hides the line).
        if "colors" in cat and cat["colors"]:
            return
        rolled = roll_creature_colors(cat.get("species", "cat"))
        if rolled:
            cat["colors"] = rolled

    for room in state.get("rooms", []):
        for cat in room.get("creatures", []):
            _migrate_age(cat)
            _migrate_colors(cat)
    for cat in state.get("village", []):
        _migrate_age(cat)
        _migrate_colors(cat)
    # Repair villagers whose age was frozen at 0 during an offline
    # catch-up birth. The catch-up loop used to set moved_to_village_at
    # to the simulated birth moment (potentially well in the past) while
    # baby_to_cat hard-coded age_seconds = 0 — so a baby born 30 minutes
    # into an away window showed "Age 0 / In village for 30m" forever
    # after. baby_to_cat is fixed prospectively, but creatures already
    # carrying the bad data need a one-shot snap. Anyone in the village
    # who's been there longer than their recorded age gets their age
    # snapped up to match the time they've been in the village — the
    # only way to land in that state is the catch-up bug.
    now = time.time()
    for cat in state.get("village", []):
        moved_at = cat.get("moved_to_village_at")
        if not moved_at:
            continue
        in_village = max(0.0, now - float(moved_at))
        if cat_age_seconds(cat) < in_village:
            cat["age_seconds"] = in_village
            cat.pop("age_days", None)
    # Migrate any pre-redesign basket records into expecting records
    # with due_at = now. The next process_expecting tick (which runs
    # immediately during apply_elapsed_time) places the babies as real
    # creatures. The old state["baskets"] key is the only place this
    # code knows "basket" — everything downstream is the new
    # expecting / birth model. Color-migration happens here too since
    # the babies might pre-date the colors feature.
    legacy_basket_records = state.get("baskets") or []
    if legacy_basket_records:
        now = time.time()
        for legacy in legacy_basket_records:
            for baby in legacy.get("babies", []):
                _migrate_colors(baby)
            babies = legacy.get("babies") or []
            species_id = (
                babies[0].get("species", "cat") if babies else "cat"
            )
            state.setdefault("expecting", []).append({
                "id": legacy.get("id") or str(uuid.uuid4())[:8],
                "from_pair": legacy.get("from_pair"),
                "room_id": legacy.get("room_id"),
                "species": species_id,
                "babies": babies,
                "conceived_at": legacy.get("created_at", now),
                "due_at": now,  # ripe immediately on next tick
                "no_room_warned": False,
            })
    state["baskets"] = []
    return state


def sync_settings_from_state(state):
    """Pull persisted settings from state into the live SETTINGS dict.

    Unknown keys in state["settings"] are ignored; missing keys keep
    their default values.
    """
    saved = state.get("settings", {})
    for key, default in DEFAULT_SETTINGS.items():
        value = saved.get(key, default)
        try:
            value = type(default)(value)
        except (TypeError, ValueError):
            value = default
        SETTINGS[key] = value


# A single post-save callback. The desktop GUI registers one (via
# set_save_observer) so it can tell its OWN saves apart from a save written
# by another player sharing the same park file — a text-layer or kin process.
# Only in-process saves fire this; an out-of-process write to the same file
# never does. That asymmetry is exactly the signal the GUI's file-watch uses
# to notice "someone else moved" and fold their turn in. Left None in a
# plain headless / single-player run, so this is a no-op unless a front end
# opts in. See time_for_family.pyw's _sync_shared_park.
_SAVE_OBSERVER = None


def set_save_observer(callback):
    """Register a callable invoked with STATE_FILE after every save_state.
    Pass None to clear. Kept deliberately single-slot — the one consumer is
    the GUI's shared-park watch."""
    global _SAVE_OBSERVER
    _SAVE_OBSERVER = callback


def save_state(state):
    # No indent. Writing the park back is by far the most expensive thing an
    # ordinary command does -- two thirds of a `pet` on a 5,864-creature park --
    # and indenting it costs a third of that again, for a file no one reads:
    # pretty-printing turned 2.8 MB of park into 4.1 MB and half a million
    # separate little writes. It's the game's own bookkeeping, not one of the
    # plain-text files a player edits (those are park_words/ and
    # announcements.txt, and they stay exactly as readable as they were).
    # Anything that needs to look inside a save can json.load it.
    # Build the whole text first, then write it in ONE go. json.dump(state, f)
    # pushes the park out through the file object piece by piece -- half a
    # million separate little writes for a park this size -- and that is four
    # fifths of what writing a save costs. Same bytes, same format, same
    # everything anyone can read; 113ms down to 28ms on a 5,900-creature park.
    # (json.dumps is ASCII by default, so the encode is safe.)
    # A park that predates ids gets one here, on the way out. Doing it at save
    # rather than at load means the id is written the moment it exists, so it
    # can never differ between one turn and the next.
    ensure_park_id(state)
    tmp = STATE_FILE.with_suffix(".json.tmp")
    with open(tmp, "wb") as f:
        f.write(json.dumps(state).encode("utf-8"))
    os.replace(tmp, STATE_FILE)
    if _SAVE_OBSERVER is not None:
        # A misbehaving observer must never break a save — persistence is
        # the important part; the notification is a courtesy.
        try:
            _SAVE_OBSERVER(STATE_FILE)
        except Exception:
            pass


def meter_decay_seconds_for(meter_spec):
    """Return the decay time (seconds, full->empty) for a meter spec.

    Per-meter decay_seconds overrides the global full_decay_seconds. Falls
    back to full_decay_seconds when the meter has no override or the value
    is invalid. Always returns at least 1 to prevent div-by-zero.
    """
    raw = meter_spec.get("decay_seconds") if isinstance(meter_spec, dict) else None
    if isinstance(raw, (int, float)) and raw > 0:
        return max(1, int(raw))
    return max(1, int(SETTINGS.get("full_decay_seconds", 3600)))


# ----- What the animals in a room actually use up ------------------------
#
# A room's meters used to drain at one fixed rate whatever was in it: four
# fish clouded the water at exactly the speed three thousand did, so the
# meters were a clock rather than a measurement, and a room's capacity had no
# relationship to what it could actually sustain.
#
# Now the rate follows the residents. Two things feed it -- HOW MANY are in
# there, and WHAT they are, because a snail and a shoal of fish don't ask the
# same of a room. The species says how hungry it is per meter; the room type
# still says how long a FULL room takes to run dry.
#
# The scale is chosen so nobody's park gets harsher: 1.0 means a full room of
# ordinary appetites, which is exactly the rate the room type has always
# described. Anything below capacity now drains SLOWER than it used to, and an
# empty room doesn't drain at all. No existing park wakes up to empty meters.


def species_meter_draw(species_id, meter_key):
    """How hard one creature of `species_id` pulls on the meter `meter_key`.

    1.0 is an ordinary appetite and the default, so a species that says
    nothing behaves exactly as it always did. Reads the species' `meter_draw`,
    which a modder writes either as one number for every meter:

        "meter_draw": 2.5

    or per meter, with an optional fallback for the ones not named:

        "meter_draw": {"power": 4, "heat": 2, "default": 1}
    """
    spec = SPECIES_DATA.get(species_id, {}).get("spec", {})
    raw = spec.get("meter_draw", 1.0)
    if isinstance(raw, dict):
        raw = raw.get(meter_key, raw.get("default", 1.0))
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return 1.0


def room_species_counts(room):
    """{species_id: how many of them are in this room}.

    Counted once per room per tick and handed to room_meter_load for each
    meter, rather than walking the room again for every meter -- a room of
    3,000 with four meters would otherwise be four walks where one will do.
    """
    counts = {}
    for c in room.get("creatures") or []:
        sid = c.get("species")
        counts[sid] = counts.get(sid, 0) + 1
    return counts


def room_meter_load(room, meter_key, counts=None):
    """How fast this room's `meter_key` is draining, as a multiple of the rate
    its room type describes. 0.0 for an empty room, 1.0 for a full room of
    ordinary appetites, higher for a roomful of hungry ones.
    """
    if counts is None:
        counts = room_species_counts(room)
    if not counts:
        return 0.0
    try:
        capacity = int(room.get("slot_count") or 0)
    except (TypeError, ValueError):
        capacity = 0
    if capacity <= 0:
        capacity = sum(counts.values())
    draw = sum(n * species_meter_draw(sid, meter_key)
               for sid, n in counts.items())
    return draw / max(1, capacity)


def apply_elapsed_time(state):
    now = time.time()
    if state.get("time_paused"):
        # The clock doesn't run while paused -- advance last_tick anyway so
        # the paused stretch is never replayed as a catch-up window on
        # resume. Same shape as tick_world's own delta<=0 early return;
        # this is the second of the two clocks (see decay_creature_needs)
        # and it has to agree with the first, not almost agree.
        state["last_tick"] = now
        state["_offline_elapsed"] = 0.0
        return
    elapsed = max(0.0, now - state.get("last_tick", now))
    # How long the player was actually gone, recorded so the catch-up report can
    # tell an absence from an ordinary tick. Pairs can ripen during a two-second
    # window (their timer was already full), and announcing that as "while you
    # were away" is both wrong and noisy.
    state["_offline_elapsed"] = elapsed
    # last_tick is advanced at the END of this function (not here at the
    # top) so that if any catch-up pass throws, the elapsed window still
    # gets applied on the next launch instead of being silently lost.
    # Each pass is wrapped in try/except below for the same reason — one
    # bad pass shouldn't poison the others.
    for room in state["rooms"]:
        type_spec = ROOM_TYPES.get(room.get("type", "indoor"), {})
        meter_lookup = {m["key"]: m for m in type_spec.get("meters", [])}
        counts = room_species_counts(room)
        for meter in list(room["meters"].keys()):
            # Each meter has its own decay rate (per-meter override falls
            # back to global full_decay_seconds when not set), scaled by what
            # is actually living in the room -- see room_meter_load.
            meter_decay = (elapsed
                           / meter_decay_seconds_for(meter_lookup.get(meter, {}))
                           * room_meter_load(room, meter, counts))
            room["meters"][meter] = max(0.0, room["meters"][meter] - meter_decay)
    # Everything a species needs looking after, PETTING INCLUDED. Affection
    # used to drain in a loop of its own right here, with a hand-written mirror
    # of that loop in the server's tick_world. It is a need now like any other,
    # so both of those are gone and this one shared call does the lot.
    #
    # The rule they enforced is unchanged and lives in decay_creature_needs:
    # room creatures only. The village is a sanctuary you cannot pet into, and
    # decaying affection there would steadily kill offscreen breeding chances.
    decay_creature_needs(state, elapsed)
    # Also age every creature by elapsed real time — village creatures
    # age too, they're living their lives just not in the player's home.
    # lifecycle_pace divides the elapsed wall-clock seconds so a value of
    # 0.5 means each real second counts as 2 seconds of aging (twice as
    # fast); 2.0 means each real second counts as 0.5 (twice as slow).
    age_delta = elapsed / lifecycle_pace()
    if age_delta > 0:
        for room in state["rooms"]:
            for cat in room["creatures"]:
                cat["age_seconds"] = cat_age_seconds(cat) + age_delta
                cat.pop("age_days", None)
        for cat in state.get("village", []):
            cat["age_seconds"] = cat_age_seconds(cat) + age_delta
            cat.pop("age_days", None)
        # Den young age too — that's the whole point, they grow up in the
        # den and disperse once mature (den_homecoming_pass).
        for cat in state.get("den", []):
            cat["age_seconds"] = cat_age_seconds(cat) + age_delta
            cat.pop("age_days", None)
    # Each catch-up pass is wrapped in its own try/except: a crash in
    # one (e.g., a corrupted creature record) shouldn't stop the others
    # from running, AND shouldn't prevent last_tick from being advanced
    # below — without that, the same crashing pass would re-replay the
    # same elapsed window every relaunch.
    def _safe(key, fn, *args, **kwargs):
        try:
            state[key] = fn(*args, **kwargs)
        except Exception:
            # Drop the key entirely. The MainFrame announcers all do
            # state.pop(key, None) and short-circuit on a falsy result,
            # so a missing key cleanly skips the announcement instead
            # of unpacking `[]` into a tuple expectation.
            state.pop(key, None)
    # Catch up elder production after aging so creatures who crossed the
    # elder threshold during the away period are correctly handled. The
    # helper pure-mutates state["inventory"] and creature timestamps;
    # caller can read state["_offline_production"] to surface what
    # happened in a "while you were away" announcement.
    _safe("_offline_production", elder_production_pass, state, now=now)
    # Pair formation accumulates during the away period too — without
    # this, the timer only ticks while the game window is foreground,
    # which (for someone who closes the game between sessions) makes
    # pairs effectively never form. progress_pairing returns newly
    # formed pairs so we can announce them on relaunch.
    _safe("_offline_pairs", progress_pairing, state, elapsed)
    # Friendships grow during the away period too, for the same reason pairs
    # do — a park you close between sessions should still have animals who
    # got to know each other while you were gone.
    _safe("_offline_friends", progress_friendships, state, elapsed)
    # Auto-breeding catch-up runs after pair formation so any newly
    # formed pair gets a chance to breed during the same offline
    # window. No-op when AUTO_BREEDING is off — matches live behaviour.
    _safe("_offline_breeding", auto_breed_offline_catchup, state, elapsed)
    # Settle a batch of anyone still nesting from an oversized `breed`. Here as
    # well as in the server's heartbeat so a SOLO park -- which has no
    # heartbeat at all -- still delivers them, a batch per turn, instead of
    # leaving a queue that nothing ever comes back for.
    _safe("_offline_nesting", deliver_nesting, state)
    # Independently mature any expecting records whose due_at has
    # passed. Covers the case where AUTO_BREEDING was off (the catchup
    # above early-returned and didn't process_expecting), so the
    # player who manually bred a pair, closed the game, and came back
    # after gestation completed still sees their babies arrive. When
    # AUTO_BREEDING is on, the catchup loop already matured records
    # during its iteration and this final pass usually finds nothing
    # — that's fine, returns an empty list.
    _safe("_offline_births", process_expecting, state)
    # Warn about any expecting pair whose baby just lost its room (someone
    # else moved in, a room shrank, etc.) -- after births above, so a record
    # that just delivered this same pass is never warned about space it no
    # longer needs. check_expecting_room_space existed, fully built, with a
    # docstring saying exactly this was its purpose, and had zero callers
    # anywhere until 2026-09-02.
    _safe("_offline_expecting_no_room", check_expecting_room_space, state)
    # Clear any mother-dependency tethers whose dependent_until passed
    # during the away period. No announcement (consistent with the
    # live tick): babies become independent quietly, and the player
    # discovers it the next time they try to move one solo.
    _safe("_offline_dep_cleared", clear_expired_dependencies, state)
    # Send home any den families whose young grew up while away — parents
    # back to the village, grown healthy young off to the wild, disabled
    # young to the sanctuary. Runs after breeding (which populates the
    # den) and aging (which grows the young toward maturity).
    _safe("_offline_den_home", den_homecoming_pass, state, now=now)
    # Life-stage transitions BEFORE wild emigration so a creature that
    # crossed max-breeding-age while away first gets the "retired"
    # announcement, then becomes eligible for wild emigration in the
    # same offline pass. Each list is one-shot per creature.
    _safe("_offline_life_stages", life_stage_transitions_pass, state)
    # Wild emigration, real elapsed time now (fixed 2026-09-02). It used to
    # be called with elapsed_seconds=0 always -- the comment here said that
    # was deliberate, to stop an offline gap compounding the per-check
    # chance into a near-certainty (closing the game for a day used to give
    # every elder a ~71% chance of being gone on return). It also said
    # emigration would still happen "during active play" instead, from a
    # separate call site -- but that call site never existed anywhere else
    # in the codebase. The net effect was that nobody ever emigrated to the
    # wild at all, live or offline: found 2026-09-02 by checking the real
    # vocabulary and grepping for every call site, not by guessing.
    #
    # The actual fix belongs in wild_emigration_pass itself, not here: it
    # now caps the compounding at one check's worth of chance, no matter how
    # long the elapsed window is (see its n_checks clamp). That's the real
    # protection against the offline-depopulation bug, and it means this
    # call can safely use the real elapsed time every time, restoring
    # ordinary live emigration along with it.
    _safe("_offline_sanctuary", wild_emigration_pass, state,
          elapsed_seconds=elapsed)
    # Advance last_tick LAST so that if any of the passes above raised
    # (and we caught it), the elapsed window is still consumed normally
    # — but if Python itself bails (KeyboardInterrupt, OOM, etc.) before
    # this line, the next launch replays the window instead of silently
    # losing it.
    state["last_tick"] = now


def find_room(state, room_id):
    # Returns None when no room matches (e.g. a stale UI panel still
    # holding the id of a room that was removed by a room-type delete).
    # Callers that pass a known-good id can index the result directly;
    # callers handling possibly-stale ids guard for None.
    return next((r for r in state["rooms"] if r["id"] == room_id), None)


# Reasons returned by find_room_for_species. Strings are stable-ish for
# message dispatch elsewhere — don't rename without updating callers.
PLACEMENT_PRIMARY               = "primary"
PLACEMENT_SPILL_PRIMARY_FULL    = "spilled_primary_full"
PLACEMENT_SPILL_PRIMARY_DENIES  = "spilled_primary_denies"
PLACEMENT_VILLAGE_NO_ROOM       = "village_no_room_allows"
PLACEMENT_VILLAGE_NO_SPACE      = "village_no_space"


def find_room_for_species(rooms, species_id, primary_room_id=None,
                          sim_used=None):
    """Pick the best room for a creature of `species_id`, following the
    same priority everywhere this question comes up:

      1. The primary room — if it allows the species AND has a free slot.
      2. Any other room that allows the species AND has a free slot.
      3. None — caller falls back to the village.

    Returns (room_dict_or_None, reason_string). The reason distinguishes
    between "primary is full" and "primary doesn't allow this species" so
    callers can show the player a message that matches what actually
    happened. Reasons are the PLACEMENT_* constants above.

    `sim_used` is an optional `{room_id: int}` of simulated occupancy —
    useful when planning to place several creatures in one pass (so the
    first baby filling a 4-slot room correctly bumps the second one
    elsewhere). When omitted, live `len(creatures)` is used.

    `primary_room_id` is optional. With None, every room is "other" and
    the spill reasons fall back to PRIMARY_FULL semantics; in practice
    callers always pass a primary (the mother's room, the source room
    being narrowed, etc.).
    """
    primary_room = None
    if primary_room_id is not None:
        primary_room = next(
            (r for r in rooms if r["id"] == primary_room_id), None,
        )

    def used(r):
        if sim_used is not None:
            return sim_used.get(r["id"], 0)
        return len(r["creatures"])

    primary_allows = (
        primary_room is not None
        and room_allows_species(primary_room, species_id)
    )
    primary_has_space = (
        primary_room is not None
        and used(primary_room) < primary_room["slot_count"]
    )

    if primary_allows and primary_has_space:
        return primary_room, PLACEMENT_PRIMARY

    # Search other rooms for one that allows the species and has space.
    other_allowing = [
        r for r in rooms
        if r is not primary_room
        and room_allows_species(r, species_id)
    ]
    for r in other_allowing:
        if used(r) < r["slot_count"]:
            if primary_room is not None and not primary_allows:
                return r, PLACEMENT_SPILL_PRIMARY_DENIES
            return r, PLACEMENT_SPILL_PRIMARY_FULL

    # Nothing fits → village. Distinguish "no room allows this species"
    # (educational — tells the player they need to allow it somewhere or
    # accept the village) vs "every room that allows is full" (capacity
    # problem — could be solved with a slot expansion or a new room).
    if not other_allowing and not primary_allows:
        return None, PLACEMENT_VILLAGE_NO_ROOM
    return None, PLACEMENT_VILLAGE_NO_SPACE


# ===== Game actions =====

def refill_meter(state, room_id, meter):
    room = find_room(state, room_id)
    room["meters"][meter] = 1.0
    room.setdefault("meter_last_refilled", {})[meter] = time.time()


def pet_cat(state, room_id, cat_id, amount=0.05):
    """Raise one creature's affection by `amount` (default 0.05 — a single
    pet's worth, as the GUI's per-creature / "pet everyone" buttons use). The
    play-layer's bundled `care` passes a larger amount so caring for a whole
    room is a real refresh, not a single incidental pet."""
    room = find_room(state, room_id)
    if room is None:
        return None
    for cat in room["creatures"]:
        if cat["id"] == cat_id:
            cat["affection"] = min(1.0, cat.get("affection", 0.5) + amount)
            return cat
    return None


def pet_village_cat(state, cat_id, amount=0.05):
    """Raise a village creature's affection by `amount`. Village creatures live
    in state['village'], not in any room, so they can't be reached through
    `pet_cat` -- but a creature waiting for a room still deserves comfort. Same
    clamp as `pet_cat`; returns the creature, or None if not in the village."""
    for cat in state.get("village", []):
        if cat["id"] == cat_id:
            cat["affection"] = min(1.0, cat.get("affection", 0.5) + amount)
            return cat
    return None


def pet_den_cat(state, cat_id, amount=0.05):
    """Raise a den creature's affection by `amount`. Den families (parents
    raising a litter) live in state['den'], not in any room; a family off
    raising young still deserves comfort. Same clamp as `pet_cat`; returns
    the creature, or None if not in the den."""
    for cat in state.get("den", []):
        if cat["id"] == cat_id:
            cat["affection"] = min(1.0, cat.get("affection", 0.5) + amount)
            return cat
    return None


def move_creature_to_room(state, source_room_id, dest_room_id, cat_id):
    """Move a creature from one room to another.

    Pairs SURVIVE the move: the moved creature keeps its `pair_id`, and
    the partner left behind keeps theirs too. They're a couple even
    while temporarily in different rooms — they just can't breed until
    they're reunited. Pairs only dissolve when one half dies — see
    `_release_partner` in `wild_emigration_pass`.

    Mother-dependency is enforced as a tethered group: when a creature
    being moved has babies whose `dependent_on` points at them and
    those babies are in the source room, the babies move with her and
    the destination must have room for everyone. Moving a *dependent*
    baby alone (whose mother is in the source room) is refused with
    `"is_dependent"` so the caller can show a friendly redirect
    message ("move {Mother} instead"). Once `dependent_until` has
    passed, the tick clears `dependent_on` and the baby moves freely.

    Returns `(moved_creature, reason)` where reason is None on success
    or one of the strings: `"no_source"`, `"no_dest"`, `"not_found"`,
    `"dest_full"`, `"is_dependent"`. Callers use the reason to choose
    the right message.
    """
    if source_room_id == dest_room_id:
        return None, "no_dest"
    # find_room raises StopIteration on miss (it uses next() over a
    # generator) — guard both lookups so a stale/invalid id from a
    # background tick doesn't crash the whole tick.
    try:
        source = find_room(state, source_room_id)
    except StopIteration:
        return None, "no_source"
    try:
        dest = find_room(state, dest_room_id)
    except StopIteration:
        return None, "no_dest"
    if source is None:
        return None, "no_source"
    if dest is None:
        return None, "no_dest"
    cat = next((c for c in source["creatures"] if c["id"] == cat_id), None)
    if cat is None:
        return None, "not_found"
    # Refuse moving a dependent baby alone — the mother stays in the
    # source room and we don't want to split them. The caller should
    # redirect the user to move the mother instead. If the mother
    # isn't in the source room (e.g., a birth-time spillover landed
    # the baby in a different room from mom), the tether is moot for
    # move purposes and the move is allowed.
    dep_on = cat.get("dependent_on")
    if dep_on:
        mother_in_source = any(
            c.get("id") == dep_on for c in source["creatures"]
        )
        if mother_in_source:
            return None, "is_dependent"
    # Find any dependents of this cat in the source room. They move
    # with the cat as a group. (Dependents in other rooms are out of
    # scope for this move — the move logic operates on what's in
    # source.)
    dependents = [
        c for c in source["creatures"]
        if c.get("dependent_on") == cat_id
    ]
    group_size = 1 + len(dependents)
    if len(dest["creatures"]) + group_size > dest["slot_count"]:
        return None, "dest_full"
    # Pop the cat + dependents from source, append to dest. Order
    # preserved so the cat itself remains the "primary" return.
    source["creatures"] = [
        c for c in source["creatures"]
        if c["id"] != cat_id and c.get("dependent_on") != cat_id
    ]
    dest["creatures"].append(cat)
    for dep in dependents:
        dest["creatures"].append(dep)
    return cat, None


def expand_room_slots(state, room_id, count=1):
    """Add `count` slots to a room. Returns the new slot_count."""
    room = find_room(state, room_id)
    room["slot_count"] = room.get("slot_count", 0) + count
    return room["slot_count"]


def shrink_room_slots(state, room_id, by=1, to=None):
    """Take spaces back out of a room. Returns (new_slot_count, reason).

    A room could only ever get bigger, which stopped being a small gap the
    moment how fast a room needs tending started depending on its size: a tank
    expanded to a thousand spaces for fifty-five fish now looks after itself
    for a fortnight, and there was no way back.

    Never below what's actually living there -- taking the floor out from under
    somebody is not a thing this game does. `reason` is 'occupied' when that's
    what stopped it, so the caller can say so kindly; None on success.
    """
    room = find_room(state, room_id)
    if room is None:
        return (None, "no_room")
    living = len(room.get("creatures") or [])
    current = int(room.get("slot_count") or 0)
    target = int(to) if to is not None else current - max(1, int(by))
    floor = max(1, living)
    if target >= current:
        return (current, "no_smaller")
    if target < floor:
        target = floor
        if target >= current:
            return (current, "occupied")
    room["slot_count"] = target
    return (target, None)


def _consume_collectible(state, section_key, name):
    """Decrement one count of `name` in inventory[section_key]. Removes
    the key entirely when the count hits zero. Returns a dict with the
    name + description on success, or None if the item isn't in stock.
    """
    section = state.get("inventory", {}).get(section_key, {})
    if not isinstance(section, dict):
        return None
    slot = section.get(name)
    if not slot:
        return None
    count, description, ones = _slot_parts(slot)
    if count <= 0 and not ones:
        return None
    if count > 0:
        slot["count"] = count - 1
    else:
        # All of them have become themselves, so one of those is spent. Before
        # 2026-09-07 this refused outright, which would have meant turning your
        # last one on quietly made it unspendable.
        slot["ones"].pop(0)
        if not slot["ones"]:
            slot.pop("ones", None)
    if _slot_parts(slot)[0] <= 0 and not _slot_parts(slot)[2]:
        del section[name]
    return {"name": name, "description": description}


def consume_treasure(state, name):
    """Remove one treasure of `name` from inventory. Returns a
    {name, description} dict on success, or None if none in stock.
    """
    return _consume_collectible(state, "treasures", name)


def consume_object(state, name):
    """Remove one object of `name` from inventory. Returns a
    {name, description} dict on success, or None if none in stock.
    """
    return _consume_collectible(state, "objects", name)


def move_creature_to_village(state, room_id, cat_id):
    """Move an adult creature from a room to the village.

    Pairs SURVIVE the move (same model as `move_creature_to_room`): the
    moved creature keeps its `pair_id`, the partner left in the room
    keeps theirs. They're still a couple — they just can't breed across
    locations (eligible_pairs is room-scoped, and the village doesn't
    breed via pair logic at all). When the player adopts the village
    half back into a room and the partner is also there, breeding
    resumes without a fresh bonding period. Pairs only dissolve on
    death / wild emigration — see `_release_partner` in
    `wild_emigration_pass`.

    Mother-dependency works the same way as in `move_creature_to_room`:
    moving a mother brings all her source-room dependents along, and
    moving a dependent baby alone is refused. The village has no slot
    cap, so dest_full never fires here.

    Returns `(moved_creature, reason)` where reason is None on success
    or `"no_source"` / `"not_found"` / `"is_dependent"`.
    """
    try:
        room = find_room(state, room_id)
    except StopIteration:
        return None, "no_source"
    if room is None:
        return None, "no_source"
    cat = next((c for c in room["creatures"] if c["id"] == cat_id), None)
    if cat is None:
        return None, "not_found"
    dep_on = cat.get("dependent_on")
    if dep_on:
        mother_in_source = any(
            c.get("id") == dep_on for c in room["creatures"]
        )
        if mother_in_source:
            return None, "is_dependent"
    dependents = [
        c for c in room["creatures"]
        if c.get("dependent_on") == cat_id
    ]
    room["creatures"] = [
        c for c in room["creatures"]
        if c["id"] != cat_id and c.get("dependent_on") != cat_id
    ]
    now = time.time()
    cat["moved_to_village_at"] = now
    state.setdefault("village", []).append(cat)
    for dep in dependents:
        dep["moved_to_village_at"] = now
        state.setdefault("village", []).append(dep)
    return cat, None


def eligible_pairs(state, room_id):
    """Return pair_ids that are M+F, both members mature and not retired."""
    pairs = {}
    for cat in find_room(state, room_id)["creatures"]:
        pid = cat.get("pair_id")
        if not pid:
            continue
        info = pairs.setdefault(pid, {"sexes": set(), "all_eligible": True})
        info["sexes"].add(cat["sex"])
        if not is_mature(cat) or is_too_old_to_breed(cat):
            info["all_eligible"] = False
    return [
        pid for pid, info in pairs.items()
        if "M" in info["sexes"] and "F" in info["sexes"] and info["all_eligible"]
    ]


def _members_by_pair(room):
    """{pair_id: one creature in that pair} for a room, in a single pass.

    Both breeding paths used to find a pair's member with
    `next(c for c in room["creatures"] if c.get("pair_id") == pid)`, once per
    pair -- the square of the room. Worse, attempt_breed_all called
    attempt_breed once for every ready pair, and each of those calls rebuilt
    the WHOLE room's readiness before using the one pair it had been handed.
    On a real 3,044-creature room with 828 pairs that was around two billion
    comparisons: a single `breed` took two and a half minutes, during which
    the park answered nobody.
    """
    out = {}
    for c in room.get("creatures", []):
        pid = c.get("pair_id")
        if pid is not None and pid not in out:
            out[pid] = c
    return out


def attempt_breed(state, room_id, now=None, target_pair=None, _room_ctx=None):
    """Returns (status, payload) where status is one of:
    'conceived' | 'fail' | 'no_pairs' | 'all_young' |
    'still_bonding' | 'still_growing' | 'all_resting' | 'low_care'.

    Breeds ONE ready pair. `target_pair`, when given and still ready, breeds
    that specific pair instead of a random one — this is how `attempt_breed_all`
    walks every ready pair in a room without re-rolling the same one. The
    automatic breeders (server tick, offline catch-up) pass no target and get
    the historical one-random-pair-per-tick pacing.

    On 'conceived', payload is the expecting record (added to
    state["expecting"]). process_expecting() places the babies as
    real creatures in rooms (or village if no compatible room has
    space) when due_at passes. For species with `gestation_seconds`
    of 0, due_at == now and the caller can call process_expecting
    inline to place the babies in the same call. For non-zero
    gestation, the player gets an "expecting" announcement first and
    placement happens later via the next process_expecting tick.

    'still_bonding' fires when the room has unpaired-but-eligible
    M and F of the same species who haven't yet crossed the
    pair_formation_seconds threshold. 'still_growing' fires when the
    only candidate couples in the room are too young to bond yet —
    so the announcement can name them and how long until they're
    old enough, instead of the misleading 'no breeding pairs'.

    `now` lets the offline-catchup loop pass a simulated timestamp so
    expecting records' due_at lines up with the moment the conception
    "happened" inside the away window, not the moment of relaunch.
    """
    if now is None:
        now = time.time()
    # `_room_ctx` is attempt_breed_all handing over what it already worked out
    # about this room, so walking 828 ready pairs doesn't re-derive the room
    # 828 times. Everything in it is stable for the length of that walk:
    # breeding doesn't repair anyone, and newborns go to `expecting` rather
    # than into the room. Absent (any other caller) we work it out ourselves,
    # exactly as before.
    ctx = _room_ctx if _room_ctx is not None else {}
    room = ctx.get("room") or find_room(state, room_id)
    pairs = ctx["pairs"] if "pairs" in ctx else eligible_pairs(state, room_id)
    # A caller that already knows which pair it wants -- attempt_breed_all,
    # walking every ready pair in the room -- shouldn't pay to re-derive the
    # whole room's readiness for each one. Only narrow when the target really
    # is eligible, so a stale target still falls through to the room-level
    # diagnosis ('all_young' / 'still_bonding' / ...) exactly as before.
    if target_pair is not None and target_pair in pairs:
        pairs = [target_pair]
    if not pairs:
        # Distinguish "no M+F pair structure exists" from "pairs exist but
        # at least one half is too young / too old", so the announcement
        # is truthful. The old code returned "all_young" for both cases,
        # which mis-announced elder pairs as "too young to breed."
        structural = {}
        structural_members = {}
        for cat in room["creatures"]:
            pid = cat.get("pair_id")
            if pid:
                structural.setdefault(pid, set()).add(cat["sex"])
                structural_members.setdefault(pid, []).append(cat)
        mf_pair_ids = [
            pid for pid, sexes in structural.items()
            if "M" in sexes and "F" in sexes
        ]
        if mf_pair_ids:
            # Pick the right "why can't they breed" reason. If any member
            # of any M+F pair is past elder age, report "all_old". The
            # too-old check takes priority because an elder creature is
            # never going to become eligible again, whereas "too young"
            # implies a wait that resolves on its own.
            mf_members = [
                c for pid in mf_pair_ids for c in structural_members[pid]
            ]
            if any(is_too_old_to_breed(c) for c in mf_members):
                return ("all_old", None)
            return ("all_young", None)
        # Check unpaired same-species M+F who could potentially form a
        # pair. If both are mature → still bonding (waiting on the
        # pair_formation_seconds timer). If at least one is still a
        # baby → still growing (waiting on maturity). The babies-only
        # village seed means the still_growing case is the common
        # first-room experience and absolutely cannot land on the
        # generic 'no pairs' message.
        unpaired_m = [
            c for c in room["creatures"]
            if c.get("pair_id") is None and c["sex"] == "M"
            and not is_too_old_to_breed(c)
        ]
        unpaired_f = [
            c for c in room["creatures"]
            if c.get("pair_id") is None and c["sex"] == "F"
            and not is_too_old_to_breed(c)
        ]
        saw_growing = False
        for m in unpaired_m:
            for f in unpaired_f:
                if m.get("species") != f.get("species"):
                    continue
                pa = m.get("parent_pair_id")
                pb = f.get("parent_pair_id")
                if pa is not None and pb is not None and pa == pb:
                    continue
                if is_mature(m) and is_mature(f):
                    return ("still_bonding", None)
                saw_growing = True
        if saw_growing:
            return ("still_growing", None)
        return ("no_pairs", None)
    # Cooldown is per-species (a cat pair's rest between litters is
    # not biologically the same as a chicken pair's between clutches).
    # eligible_pairs already filtered to same-species M+F pairs, so
    # any member of the pair carries the right species id.
    cooldown_table = state.setdefault("last_breed_per_pair", {})
    ready = []
    members = ctx.get("members")
    if members is None:
        members = _members_by_pair(room)
    for pid in pairs:
        pair_member = members.get(pid)
        if pair_member is None:
            continue
        sid = pair_member.get("species", "cat")
        pair_spec = SPECIES_DATA.get(sid, {}).get("spec", {})
        pair_cooldown = species_breed_cooldown_seconds(pair_spec)
        if now - cooldown_table.get(pid, 0) >= pair_cooldown:
            ready.append(pid)
    if not ready:
        return ("all_resting", None)
    if min(room["meters"].values()) < SETTINGS["breed_min_care"]:
        return ("low_care", None)

    # Pick the pair first so we can scale success by their affection.
    # A caller (attempt_breed_all) can name a specific ready pair so a room
    # with several ready pairs breeds each of them, not one at random.
    pair_id = target_pair if target_pair in ready else random.choice(ready)
    pair_creatures = [c for c in room["creatures"] if c.get("pair_id") == pair_id]
    # Derive species from any pair member that has one — silently
    # defaulting to "cat" used to be the fallback, which was the same
    # cat-leak pattern that bit AI babies (the birth record got stamped
    # as cat species in a non-cat room). If neither pair member has a
    # species field, the data is corrupted; fail the breed cleanly
    # rather than mint cat babies in defiance of physics.
    pair_species = next(
        (c.get("species") for c in pair_creatures if c.get("species")),
        None,
    )
    if pair_species is None:
        return ("no_pairs", None)
    # Stamp explicit parent IDs so the lineage view can link back even
    # after the parents have been re-paired or retired.
    parent_ids = [c["id"] for c in pair_creatures if c.get("id")]
    avg_affection = (
        sum(c.get("affection", 0.5) for c in pair_creatures) / max(1, len(pair_creatures))
    )
    # Affection scales success: 0 affection = 70% of base, 1 affection = 130%.
    # Beloved pairs (avg ≥ 0.9) breed noticeably more successfully.
    affection_mult = 0.7 + 0.6 * avg_affection
    effective_chance = min(1.0, SETTINGS["breed_success_chance"] * affection_mult)
    if random.random() > effective_chance:
        return ("fail", None)
    # If the pair is related, every baby's disability roll uses the
    # inbreeding multiplier (see `maybe_disability` — only the roll
    # rate shifts; framing is unchanged).
    pair_related = (
        len(pair_creatures) >= 2 and are_related(pair_creatures[0], pair_creatures[1])
    )
    inbreed_mult = float(SETTINGS.get("inbreeding_disability_mult", 1.0))
    chance_mult = inbreed_mult if pair_related else 1.0

    # Names already spoken for in this park, so a litter never arrives sharing
    # a name with someone already home (or with its own twin).
    # Shared across the whole walk when attempt_breed_all supplies it, and it
    # GROWS as babies are named. That isn't only cheaper -- it's more correct.
    # Newborns wait in `expecting`, not in the room, so taken_names() can't see
    # them: 828 litters conceived in one command were each named against a
    # park that knew about none of the others, and could hand out the same name
    # twice over.
    _taken = ctx.get("taken")
    if _taken is None:
        _taken = taken_names(state)

    def _make_baby(sex, twin_of=None):
        baby_colors = roll_creature_colors(pair_species, parents=pair_creatures)
        _name = random_creature_name(pair_species, sex, avoid=_taken)
        _taken.add(_name.strip().lower())
        baby = {
            "id": str(uuid.uuid4())[:8],
            "name": _name,
            "species": pair_species,
            "sex": sex,
            "parent_pair_id": pair_id,
            "parent_ids": list(parent_ids),
            # Both grandparent couples, one behind each parent. Stamped at
            # birth rather than worked out later, and that is the whole point:
            # a room in the real park holds 8,210 creatures and the "who is
            # here with them" line asks who everyone is to everyone, so a
            # grandparent that had to be FOUND by walking back up the family
            # would be quadratic in that room -- the bonding-clock mistake
            # (171,976 timers, a 10.3 MB save). Two ids on the newborn make it
            # a field compare forever after.
            #
            # Nothing shows this yet: `grandparent` is not a shipped row in
            # park_words/family.txt. Adding those four lines is what turns it
            # on, and this is what makes adding them work.
            "grandparent_pair_ids": [
                p for p in (c.get("parent_pair_id") for c in pair_creatures)
                if p],
            "description": random_description(pair_species, colors=baby_colors),
        }
        if baby_colors:
            baby["colors"] = baby_colors
        if twin_of is not None:
            baby["twin_of"] = twin_of
        disability = maybe_disability(pair_species, chance_mult=chance_mult)
        if disability:
            baby["disability"] = disability
        return baby

    species_spec = SPECIES_DATA.get(pair_species, {}).get("spec", {})
    # Per-species min_babies / max_babies override the global defaults
    # in SETTINGS; same fallback pattern as meter decay_seconds.
    # Litter size can be lifted by how LOVED the pair is and how GOOD their
    # conditions are, if this species opts in (affection_litter_bonus /
    # condition_litter_bonus). avg_affection was computed above; conditions is
    # the room's average care-meter fullness (poor care -> fewer young, even
    # when they do breed). Species without the flags are unaffected.
    avg_condition = (
        sum(room["meters"].values()) / len(room["meters"])
        if room.get("meters") else 1.0
    )
    min_babies, max_babies = adjusted_litter_range(
        species_spec, avg_affection, avg_condition)
    n_babies = random.randint(min_babies, max_babies)
    babies = []
    for _ in range(n_babies):
        babies.append(_make_baby(random.choice(["F", "M"])))
    # Twin roll: each baby has species twin_chance probability of producing a
    # twin (fraternal — fresh sex, name, and description).
    twin_chance = float(species_spec.get("twin_chance", 0.0))
    if twin_chance > 0:
        for original in list(babies):
            if random.random() < twin_chance:
                babies.append(_make_baby(random.choice(["F", "M"]), twin_of=original["id"]))
    cooldown_table[pair_id] = now

    # Conception always goes through an expecting record. Gestation > 0
    # means the babies aren't born yet (player gets the "expecting"
    # advance warning); gestation == 0 means due_at == now and the
    # caller can immediately call process_expecting to place the
    # babies. Babies are pre-rolled at conception so color
    # inheritance, disability rolls, etc. are locked to the parents
    # who actually conceived — even if the parents change rooms or
    # die before birth.
    gestation = float(species_spec.get("gestation_seconds", 0) or 0)
    record = {
        "id": str(uuid.uuid4())[:8],
        "from_pair": pair_id,
        "room_id": room_id,
        "species": pair_species,
        "babies": babies,
        "conceived_at": now,
        "due_at": now + gestation,
        "no_room_warned": False,
    }
    state.setdefault("expecting", []).append(record)
    return ("conceived", record)


def attempt_breed_all(state, room_id, now=None, limit=None):
    """Breed the ready pairs in one room — the manual 'breed all' contract.

    Returns (results, blocking, nesting):
      results  — list of (status, payload) from attempt_breed, one entry per
                 pair actually settled now (each 'conceived' or 'fail'). Empty
                 when nothing in the room could breed at all.
      blocking — None when at least one pair was ready; otherwise the single
                 room-level reason ('no_pairs' | 'all_young' | 'all_old' |
                 'still_bonding' | 'still_growing' | 'all_resting' |
                 'low_care') so the caller can explain why, exactly as
                 attempt_breed would for a one-pair call.
      nesting  — how many ready pairs were put on the queue instead of being
                 settled here. Zero for any ordinary room.

    `limit` caps how many are settled in this call; the rest go to
    state["nesting"] for deliver_nesting to work through a batch at a time.
    None means all of them, which is what the automatic breeders and every
    small room get. A room of 828 ready pairs is why the cap exists: doing
    them all in one command is seconds of the park answering nobody, and no
    one is owed every litter inside the turn that started them.

    Only the automatic breeders want one-pair-per-tick pacing; every manual
    command routes through here so a room full of ready pairs all breed.
    """
    if now is None:
        now = time.time()
    room = find_room(state, room_id)
    pairs = eligible_pairs(state, room_id)
    if not pairs:
        # No M+F pair structure to breed — reuse attempt_breed purely for its
        # room-level diagnosis. Safe: with no eligible pairs it never conceives,
        # it only reports why (no_pairs / all_young / still_bonding / …).
        status, _ = attempt_breed(state, room_id, now=now)
        return ([], status, 0)
    # Which pairs are off cooldown right now. Mirrors attempt_breed's own
    # per-species cooldown filter — kept in step with it deliberately.
    cooldown_table = state.setdefault("last_breed_per_pair", {})
    ready = []
    members = _members_by_pair(room)
    for pid in pairs:
        pair_member = members.get(pid)
        if pair_member is None:
            continue
        sid = pair_member.get("species", "cat")
        pair_spec = SPECIES_DATA.get(sid, {}).get("spec", {})
        if now - cooldown_table.get(pid, 0) >= species_breed_cooldown_seconds(pair_spec):
            ready.append(pid)
    if not ready:
        return ([], "all_resting", 0)
    if min(room["meters"].values()) < SETTINGS["breed_min_care"]:
        return ([], "low_care", 0)
    # More than one command's worth? Settle the first `limit` and let the rest
    # nest. They keep their place in the queue, so nobody is skipped.
    nesting = 0
    if limit is not None and len(ready) > max(1, int(limit)):
        limit = max(1, int(limit))
        queue = state.setdefault("nesting", [])
        queue.extend({"room": room_id, "pair": pid} for pid in ready[limit:])
        nesting = len(ready) - limit
        ready = ready[:limit]
    # Breed each ready pair exactly once, handing over what we already know
    # about the room so the walk stays linear in the number of pairs. Without
    # this each call re-found the room, re-derived every eligible pair and
    # re-read every name in the park -- 828 times over, for a room where all of
    # that is the same answer every time. `taken` is shared and grows as babies
    # are named, so no two litters in one command can pick the same name.
    ctx = {"room": room, "pairs": pairs, "members": members,
           "taken": taken_names(state)}
    results = []
    for pid in ready:
        results.append(attempt_breed(state, room_id, now=now, target_pair=pid,
                                     _room_ctx=ctx))
    return (results, None, nesting)


def deliver_nesting(state, now=None, limit=None):
    """Settle a batch of the pairs left nesting by an oversized `breed`.

    Called from the world's own tick (the server heartbeat, and the catch-up a
    command runs on load), so the litters keep arriving while the player gets
    on with things. Returns the (status, payload) results for this batch.

    A queued pair is re-checked, not trusted: it may have been moved, lost its
    partner, or already bred by the time its turn comes. attempt_breed handles
    all of that on its own -- an entry that no longer applies simply doesn't
    conceive, and leaves the queue either way.
    """
    queue = state.get("nesting") or []
    if not queue:
        return []
    if now is None:
        now = time.time()
    if limit is None:
        limit = SETTINGS.get("breed_batch_size", 25)
    limit = max(1, int(limit))
    batch, state["nesting"] = queue[:limit], queue[limit:]
    by_room = {}
    for rec in batch:
        if isinstance(rec, dict) and rec.get("room") and rec.get("pair"):
            by_room.setdefault(rec["room"], []).append(rec["pair"])
    results = []
    for room_id, pids in by_room.items():
        room = find_room(state, room_id)
        if room is None:                  # room was deleted while they nested
            continue
        ctx = {"room": room, "pairs": eligible_pairs(state, room_id),
               "members": _members_by_pair(room), "taken": taken_names(state)}
        for pid in pids:
            results.append(attempt_breed(state, room_id, now=now,
                                         target_pair=pid, _room_ctx=ctx))
    return results


def nesting_count(state):
    """How many pairs are still waiting to be settled, across the whole park."""
    return len(state.get("nesting") or [])


def auto_breed_village(state):
    """The village is a pure sanctuary now: NOTHING breeds here.

    It's a permanent home for those who can't return to the wild (disability)
    or old ones who'd rather stay -- not a fertile pool and not a nursery. All
    breeding happens in ROOMS (a bonded pair a player set up); the den catches
    only the ROOM litters that have no space (see process_expecting). So this
    is a no-op, kept as a stable seam for the callers that still invoke it
    (offline catch-up, the GUI tick, the server heartbeat) -- they get an empty
    list and simply have no village births to announce.
    """
    return []


def _species_mother_dependency_seconds(species_id):
    """How long a newborn nurses (mother + baby can't be split). Reads the
    species' `mother_dependency_seconds`; 0/absent means no nursing tether
    (the den still holds the family until the young matures)."""
    spec = SPECIES_DATA.get(species_id, {}).get("spec", {})
    try:
        return max(0.0, float(spec.get("mother_dependency_seconds", 0) or 0))
    except (TypeError, ValueError):
        return 0.0


def den_homecoming_pass(state, now=None):
    """The den's overflow-nursery pass.

    The den holds only YOUNG that had no room when they were born (see
    process_expecting). Parents never come here now that the village doesn't
    breed. Each youngster WAITS in the den through its childhood -- a keep-cue
    fires once when it arrives, so the player can build or expand a room and
    welcome it in. If it's still in the den when it GROWS UP, it heads off to
    the WILD to live its own life (a warm send-off, recorded in `remembered`
    with reason "grown") -- or, if a disability keeps it from the wild, to the
    village (the sanctuary is its home too). A youngster the player moves into a
    room simply leaves the den (see _leave_den) and is never dispersed.

    So a healthy fertile creature never ends up in the village: the only young
    that land in the sanctuary are disabled ones. And the player's window to
    keep an overflow youngster is exactly its childhood -- generous, and it
    matches the cue ("keep them before they grow up").

    Returns {"parents_home": [] (always -- kept for the announcers' shape),
             "young_to_village": [(name, species)],
             "young_to_wild": [(name, species)],
             "young_ready": [(name, species)]}   # the keep-cue, fired once
    Empty lists when nothing resolved this pass.
    """
    if now is None:
        now = time.time()
    den = state.get("den", [])
    result = {"parents_home": [], "young_to_village": [],
              "young_to_wild": [], "young_ready": []}
    if not den:
        return result
    village = state.setdefault("village", [])
    remembered = state.setdefault("remembered", [])

    staying = []
    for cat in den:
        # One-shot keep-cue the first time we see this youngster in the den.
        if not cat.get("den_announced"):
            cat["den_announced"] = True
            result["young_ready"].append(
                (cat.get("name", "?"), cat.get("species", "cat")))
        # Still a youngster -> it waits in the den for the player to make room.
        if not is_mature(cat):
            staying.append(cat)
            continue
        # Grown up and still here -> off to live. Disabled young can't go to
        # the wild, so the sanctuary (village) becomes their home instead.
        for k in ("litter_id", "den_role", "in_den_since", "ready_since",
                  "den_announced", "dependent_on", "dependent_until"):
            cat.pop(k, None)
        disability = cat.get("disability") or ""
        if disability and disability_blocks_emigration(
                cat.get("species", "cat"), disability):
            cat["moved_to_village_at"] = now
            village.append(cat)
            result["young_to_village"].append(
                (cat.get("name", "?"), cat.get("species", "cat")))
        else:
            remembered.append(memorial_entry(cat, now, reason="grown"))
            result["young_to_wild"].append(
                (cat.get("name", "?"), cat.get("species", "cat")))

    state["den"] = staying
    return result


def auto_breed_offline_catchup(state, elapsed_seconds):
    """Run auto-breeding catch-up rolls for time the player was away.

    Mirrors the on-tick cadence: one full pass per
    auto_breed_interval_seconds of elapsed real time, capped at one
    week of catch-up so a save left for years doesn't spawn thousands
    of babies in a single relaunch. No-ops when AUTO_BREEDING is off,
    matching live behaviour exactly.

    For each interval we attempt a breed in every room (per-pair
    cooldowns inside attempt_breed naturally limit this — a pair with
    a 24h cooldown won't double-up just because the loop iterates 24
    times) and roll village offscreen births. Returns
    (room_births, village_births) where room_births is the list of
    birth records from process_expecting (same shape as live births)
    and village_births is a list of new baby creature dicts. Caller
    surfaces these via "while you were away" announcements.
    """
    # Absent means OFF. A park is only allowed to grow on its own if someone
    # asked it to. This defaulted to True, and a park nobody had told either
    # way bred in every room, around the clock, whether or not anyone was
    # there -- one real park reached a thousand animals in a single room that
    # way, and its keeper believed the whole time that it "came turned off".
    # Nothing that fills a park behind someone's back gets to be the default.
    # A park switched off can still hold one room that was switched on, so the
    # gate asks about the park AND its rooms. The per-room check happens again
    # inside the loop below; this one only decides whether there's any work.
    if not any_auto_breeding(state) or elapsed_seconds <= 0:
        return [], []
    interval = max(60, int(SETTINGS.get("auto_breed_interval_seconds", 3600) or 3600))
    n_intervals = min(168, int(elapsed_seconds // interval))
    if n_intervals <= 0:
        return [], []
    room_births = []
    village_births = []
    # Track conceptions that started during this catchup window. We
    # filter them down at the end to only those still pending (i.e.,
    # gestation didn't complete during the window) — those need the
    # "started expecting" announcement on relaunch. Conceptions that
    # both started and matured within the window become births and
    # get the birth announcement instead.
    conceptions_during_catchup = []  # list of (room_name, record)
    # Walk the away window in `interval`-sized steps with a simulated
    # clock. attempt_breed and process_expecting both accept `now=` so
    # gestation timing lines up with when the conception "happened" —
    # a pair that conceives in iteration 0 with a gestation shorter
    # than the window will give birth in a later iteration, not stay
    # pending until live play resumes.
    sim_now = time.time() - elapsed_seconds
    for _ in range(n_intervals):
        sim_now += interval
        for room in state["rooms"]:
            if not room_auto_breeding(state, room):
                continue
            status, payload = attempt_breed(state, room["id"], now=sim_now)
            if status == "conceived" and payload is not None:
                conceptions_during_catchup.append((room["name"], payload))
        # The village isn't a room and has no switch of its own, so it follows
        # the park. Without this it would keep breeding while the park was off
        # merely because one room had been switched on.
        if state.get("auto_breeding", False):
            village_births.extend(auto_breed_village(state))
        # Mature any expecting records whose due_at has passed by this
        # iteration's simulated time. Each becomes a birth record.
        for birth in process_expecting(state, now=sim_now):
            room_births.append(birth)
    # Conceptions that matured during the window are already in
    # room_births. Drop their from_pair from the "still expecting"
    # list so the player sees one announcement per event. Match by
    # the expecting record's id (which equals the birth's
    # from_pair... wait no, by from_pair only).
    born_pair_ids = {b.get("from_pair") for b in room_births}
    conceptions_pending = [
        (rn, rec) for rn, rec in conceptions_during_catchup
        if rec.get("from_pair") not in born_pair_ids
    ]
    # Stash on state for the offline announcer to surface. Side-effect
    # rather than tuple-extension to avoid touching every caller of
    # auto_breed_offline_catchup; the announcer pops the key.
    state["_offline_conceptions"] = conceptions_pending
    return room_births, village_births


def check_expecting_room_space(state):
    """For each expecting (gestating) record, check if any compatible
    room has space for at least one baby. If none does, fire a
    one-shot warning (toggled via the record's `no_room_warned` flag)
    so the player has time to build / expand before the babies
    actually arrive.

    Returns the list of records that just transitioned from "ok" to
    "warned" so the caller can build an aggregated announcement. The
    flag also flips back to False when space reappears (e.g., player
    builds a room) so a second loss-of-space could re-warn — but the
    common case is one-shot.

    The check uses `find_room_for_species` with `sim_used` accounting
    for already-stamped expecting records, so if two pairs are both
    gestating the same species into a 1-slot-free room, only one of
    them gets the all-clear and the other gets warned.
    """
    expecting = state.get("expecting", [])
    if not expecting:
        return []
    rooms = state.get("rooms", [])
    # Simulate occupancy as if every pending expecting record has
    # already given birth. That way two pending records targeting the
    # same room don't both think there's space.
    sim_used = {r["id"]: len(r["creatures"]) for r in rooms}
    newly_warned = []
    for rec in expecting:
        species_id = rec.get("species") or "cat"
        n_babies = len(rec.get("babies") or []) or 1
        # Walk this record's babies through find_room_for_species,
        # decrementing sim_used as we "place" each one. If any baby
        # can't be placed in a compatible room (returns None), this
        # record is in trouble.
        any_blocked = False
        for _ in range(n_babies):
            target, _reason = find_room_for_species(
                rooms, species_id,
                primary_room_id=rec.get("room_id"),
                sim_used=sim_used,
            )
            if target is None:
                any_blocked = True
                break
            sim_used[target["id"]] += 1
        was_warned = bool(rec.get("no_room_warned"))
        if any_blocked and not was_warned:
            rec["no_room_warned"] = True
            newly_warned.append(rec)
        elif not any_blocked and was_warned:
            # Space reappeared (player built a room or moved someone
            # out) — clear the flag so a future loss can re-warn.
            rec["no_room_warned"] = False
    return newly_warned


def clear_expired_dependencies(state, now=None):
    """Sweep every creature; if their `dependent_until` has passed,
    drop the `dependent_on` and `dependent_until` fields. Cheap when
    there are no dependents (most ticks). Also tolerates the case
    where the mother no longer exists — `dependent_until` still
    expires the link cleanly even if `dependent_on` points at a dead
    id, so a baby orphaned mid-nursing isn't permanently stuck.
    """
    if now is None:
        now = time.time()
    cleared = 0
    for room in state.get("rooms", []):
        for cat in room.get("creatures", []):
            if "dependent_until" in cat and cat["dependent_until"] <= now:
                cat.pop("dependent_on", None)
                cat.pop("dependent_until", None)
                cleared += 1
    for cat in state.get("village", []):
        if "dependent_until" in cat and cat["dependent_until"] <= now:
            cat.pop("dependent_on", None)
            cat.pop("dependent_until", None)
            cleared += 1
    for cat in state.get("den", []):
        if "dependent_until" in cat and cat["dependent_until"] <= now:
            cat.pop("dependent_on", None)
            cat.pop("dependent_until", None)
            cleared += 1
    return cleared


def process_expecting(state, now=None):
    """Convert any expecting records whose due_at has passed into
    placed creatures. Babies become real residents of rooms (or the
    village, if no compatible room has space). Mother-dependency is
    stamped at placement time so the move-logic tethering kicks in
    immediately.

    Mutates state["expecting"] (drops matured records), and state's
    rooms / village (appends placed babies). Returns a list of birth
    records, one per matured expecting:

        {
            "from_pair": pair_id,
            "room_id": original room id from the expecting record,
            "species": species_id,
            "kept_by_room": {room_id: [name, ...]},
            "spill_full_by_room": {room_id: [name, ...]},
            "spill_denies_by_room": {room_id: [name, ...]},
            "village_no_space": [name, ...],
            "village_no_room": [name, ...],
        }

    The bucketing feeds the birth_kept_in_room / birth_spilled_full /
    birth_spilled_denies / birth_to_village_* announcement family in
    _announce_births — one composite per birth record.

    The "intentional release" bucket is gone: players don't choose to
    discard newborns at birth any more. Babies that don't fit in
    compatible rooms go to the village as a *consequence* (no slots
    available), not as a *choice*.
    """
    if now is None:
        now = time.time()
    expecting = state.get("expecting", [])
    if not expecting:
        return []
    rooms = state.get("rooms", [])
    births = []
    surviving = []
    for record in expecting:
        if record.get("due_at", 0) > now:
            surviving.append(record)
            continue
        # Find the mother for dependency stamping. parent_ids on each
        # baby is the canonical link; look up the female parent once
        # per litter and reuse for every baby. Tolerates a missing
        # mother (e.g., emigrated during gestation) — babies born
        # mother-less just skip the dependency stamp.
        species_id = record.get("species") or "cat"
        species_spec = SPECIES_DATA.get(species_id, {}).get("spec", {})
        mother_dependency = float(
            species_spec.get("mother_dependency_seconds", 0) or 0
        )
        mother_id = None
        babies = record.get("babies") or []
        if babies:
            parent_ids = babies[0].get("parent_ids") or []
            for pid in parent_ids:
                cat = find_creature_by_id(state, pid)
                if cat and cat.get("sex") == "F":
                    mother_id = cat.get("id")
                    break

        # Walk each baby through find_room_for_species with simulated
        # occupancy so a litter of 5 cats correctly fills a 4-slot
        # room and overflows the 5th somewhere else.
        sim_used = {r["id"]: len(r["creatures"]) for r in rooms}
        primary_room_id = record.get("room_id")
        kept_by_room = {}
        spill_full_by_room = {}
        spill_denies_by_room = {}
        to_den = []
        for baby in babies:
            cat = baby_to_cat(baby, now=now)
            target, reason = find_room_for_species(
                rooms, baby.get("species", species_id),
                primary_room_id=primary_room_id, sim_used=sim_used,
            )
            if target is None:
                # Before the den: an EMPTY room whose TYPE suits them. This is
                # the difference between "there is nowhere for you" and "there
                # is nowhere that happens to have your species written down" --
                # and only the first of those deserves the den. Moving in makes
                # the room theirs, so siblings born after them follow through
                # the ordinary search above rather than coming back here.
                born_in = next((r for r in rooms
                                if r["id"] == primary_room_id), None)
                spare = find_empty_room_of_suitable_type(
                    state, baby.get("species", species_id),
                    prefer_type=(born_in or {}).get("type"),
                    sim_used=sim_used)
                if spare is not None:
                    spare.setdefault("allowed_species", []).append(
                        baby.get("species", species_id))
                    target, reason = spare, PLACEMENT_SPILL_PRIMARY_FULL
                    sim_used.setdefault(spare["id"], 0)
            if target is None:
                # No room has space → the DEN (the overflow nursery). The
                # young wait there with a keep-cue; the player builds/expands
                # a room to keep them, else they head off to the wild after a
                # grace window (den_homecoming_pass). Parents never move --
                # only the overflow young go to the den. No dependency stamp:
                # mother is in a room, baby is in the den; tethering across
                # that gap doesn't help and would confuse move logic.
                cat["den_role"] = "young"
                cat["in_den_since"] = now
                state.setdefault("den", []).append(cat)
                to_den.append(baby["name"])
                continue
            sim_used[target["id"]] += 1
            # Stamp dependency only when mother+baby end up in the
            # same room. Spillover babies (placed in a non-mother
            # room) skip the stamp for the same reason as
            # village-bound babies.
            if (mother_dependency > 0 and mother_id
                    and any(c.get("id") == mother_id for c in target["creatures"])):
                cat["dependent_on"] = mother_id
                cat["dependent_until"] = now + mother_dependency
            target["creatures"].append(cat)
            if reason == PLACEMENT_PRIMARY:
                kept_by_room.setdefault(target["id"], []).append(baby["name"])
            elif reason == PLACEMENT_SPILL_PRIMARY_DENIES:
                spill_denies_by_room.setdefault(target["id"], []).append(baby["name"])
            else:
                spill_full_by_room.setdefault(target["id"], []).append(baby["name"])
        births.append({
            "from_pair": record.get("from_pair"),
            "room_id": primary_room_id,
            "species": species_id,
            "kept_by_room": kept_by_room,
            "spill_full_by_room": spill_full_by_room,
            "spill_denies_by_room": spill_denies_by_room,
            "to_den": to_den,
            # Legacy keys kept (empty) so any older consumer can't KeyError;
            # overflow now goes to the den, surfaced via `to_den`.
            "village_no_space": [],
            "village_no_room": [],
        })
    state["expecting"] = surviving
    return births


def wild_emigration_pass(state, elapsed_seconds=None):
    """Run a single auto-emigration check. Healthy retirees (creatures
    past their species' elder age — the merged stage where they retire
    from breeding — with no emigration-blocking disability) may
    auto-emigrate to the wild — removed from the save
    with an announcement. Disabled retirees never emigrate; if they're
    still in a room when this runs, they get moved into the village
    (the sanctuary) so they have a permanent home.

    Probabilistic: each eligible creature rolls one chance. The roll
    rate uses `wild_emigration_chance` per check. When `elapsed_seconds`
    is given (offline catch-up), the per-check chance is compounded
    over (elapsed / check_seconds) checks so a player who closes the
    game for hours doesn't come back to a frozen retirement queue.

    Returns (emigrants, sanctuary_arrivals) — both lists of (name,
    species_id) tuples — so the caller can build a single aggregated
    announcement instead of one per creature (NVDA flood prevention).
    """
    chance_per_check = float(SETTINGS.get("wild_emigration_chance", 0.0) or 0.0)
    if chance_per_check <= 0:
        chance = 0.0
    else:
        check_seconds = max(60, int(SETTINGS.get("wild_emigration_check_seconds", 3600) or 3600))
        if elapsed_seconds is None:
            chance = chance_per_check
        else:
            n_checks = max(0.0, float(elapsed_seconds) / float(check_seconds))
            # Capped at one check's worth, however long the gap was. This is
            # the actual fix for the offline-depopulation bug this function
            # used to be entirely disabled to avoid (see apply_elapsed_time's
            # call site) -- a day closed no longer compounds toward near-
            # certainty, it's the same one roll as a five-minute gap. That
            # means the caller never has to zero elapsed_seconds to be safe,
            # which is what let real live emigration go quiet for good.
            n_checks = min(n_checks, 1.0)
            chance = 1.0 - (1.0 - chance_per_check) ** n_checks
    chance = max(0.0, min(1.0, chance))

    emigrants = []           # (name, species_id) — left for the wild
    sanctuary_arrivals = []  # (name, species_id) — disabled, moved to village

    village = state.setdefault("village", [])
    remembered = state.setdefault("remembered", [])
    now = time.time()

    def _release_partner(leaving_cat):
        """When a creature dies (wild emigration), free the other half of
        any pair so the survivor can re-pair via progress_pairing. The
        partner could be anywhere — same room, another room, or the
        village — because pairs survive moves now. Scans everywhere
        rather than just the leaving cat's room.

        Death is the only event that dissolves a pair. Move and
        sanctuary-move keep pairs intact (the player might bring them
        back together later); only true loss clears the pair_id so the
        survivor isn't left committed to a ghost.
        """
        pair_id = leaving_cat.get("pair_id")
        if not pair_id:
            return
        for r in state.get("rooms", []):
            for c in r["creatures"]:
                if c.get("pair_id") == pair_id:
                    c["pair_id"] = None
        for c in state.get("village", []):
            if c.get("pair_id") == pair_id:
                c["pair_id"] = None
        # No bonding bookkeeping to prune: the survivor's clock is its own
        # (starting fresh, since it spent none of this waiting), and the one
        # that left took its clock with it.
        state.get("last_breed_per_pair", {}).pop(pair_id, None)

    # Which room each creature was in when they left, so the memorial can
    # record who they were close to at the end (the room list is mutated as
    # they go, so this has to be captured before the walk).
    _leaving_room = {}

    def remember(cat):
        """Append a memorial entry. Each emigrant gets a small permanent
        record so they're not just deleted — the cozy ethos requires
        that creatures who 'leave for the wild' read as having had a
        life worth noting, not as having been removed.
        """
        remembered.append(memorial_entry(cat, now, room=_leaving_room.get(id(cat))))

    # Walk room creatures first. Retirees with an emigration-blocking
    # disability get sanctuary-moved. Settled retirees stay where they
    # are — they decided this is home, no relocation needed. Everyone
    # else healthy rolls for the wild right from their room.
    for room in state["rooms"]:
        for cat in list(room["creatures"]):
            if not is_too_old_to_breed(cat):
                continue
            _leaving_room[id(cat)] = room
            if is_settled(cat):
                continue  # decided to stay; no roll, no move
            disability = cat.get("disability") or ""
            if disability and disability_blocks_emigration(cat.get("species", "cat"), disability):
                # Sanctuary move: same rules as a normal move-to-village
                # — pair survives. The retired disabled creature keeps
                # their pair_id; their partner (anywhere) keeps theirs.
                # Only death dissolves a pair.
                room["creatures"].remove(cat)
                cat["moved_to_village_at"] = now
                village.append(cat)
                sanctuary_arrivals.append((cat["name"], cat.get("species", "cat")))
                # Written down permanently, not just handed to the caller as
                # a list to maybe announce and possibly drop -- see
                # sanctuary_entry. This line existing is the actual fix;
                # everything downstream of it (the live and offline
                # announcements) was already the easy, visible half.
                state.setdefault("sanctuary_log", []).append(
                    sanctuary_entry(cat, now, room=room))
                continue
            if chance > 0 and random.random() < chance:
                # Wild emigration is the one event that ends a pair —
                # the leaving creature is gone for good, so release the
                # surviving partner (wherever they are) to re-pair.
                _release_partner(cat)
                room["creatures"].remove(cat)
                remember(cat)
                emigrants.append((cat["name"], cat.get("species", "cat")))

    # Then village creatures. Settled retirees stay (rare in the village
    # since affection doesn't grow there, but possible if they settled
    # in a room and were moved out). Disabled retirees in sanctuary
    # already; leave them. Healthy retirees roll for the wild.
    for cat in list(village):
        if not is_too_old_to_breed(cat):
            continue
        if is_settled(cat):
            continue
        disability = cat.get("disability") or ""
        if disability and disability_blocks_emigration(cat.get("species", "cat"), disability):
            continue
        if chance > 0 and random.random() < chance:
            # Same as the room-emigration branch above: death dissolves
            # the pair. The surviving partner could be in any room or
            # still in the village — _release_partner scans everywhere.
            _release_partner(cat)
            village.remove(cat)
            remember(cat)
            emigrants.append((cat["name"], cat.get("species", "cat")))

    return emigrants, sanctuary_arrivals


def elder_production_pass(state, now=None):
    """Run a single elder-production check across every room.

    Each elder creature in a room produces one item every
    ``elder_production_seconds`` of wall-clock time, drawn at random
    from the keys of the room-type's ``build_recipe``. So cats in an
    Indoor room produce sticks/leaves/acorns; aquatic elders produce
    stones/pebbles/fabric scraps; whatever the modder set as the type's
    recipe is what its elders make.

    The helper is pure-ish: mutates the state's inventory and stamps
    ``last_produced_at`` on each producing creature. Returns a list of
    ``(item_name, room_name)`` tuples for the items produced this pass
    so the caller can build a single aggregated announcement.

    Catches up multiple intervals if a long gap elapsed (mostly matters
    in apply_elapsed_time, where a player coming back after eight
    hours should find that their elders have been busy).
    """
    if now is None:
        now = time.time()
    interval = max(60, int(SETTINGS.get("elder_production_seconds", 10800)))
    produced = []
    for room in state.get("rooms", []):
        type_spec = ROOM_TYPES.get(room.get("type", "indoor"), {})
        recipe = type_spec.get("build_recipe") or {}
        recipe_items = list(recipe.keys())
        if not recipe_items:
            continue
        for cat in room.get("creatures", []):
            if not is_elder(cat):
                continue
            # If the modder marked this creature's disability with the
            # ``no_produce`` flag, they participate in everything else
            # but skip the production roll. They still bump
            # ``last_produced_at`` so resuming production (e.g. flag
            # removed later) starts fresh, not with a cycle backlog.
            if disability_blocks_production(
                cat.get("species", "cat"), cat.get("disability"),
            ):
                cat["last_produced_at"] = now
                continue
            last = float(cat.get("last_produced_at", 0) or 0)
            if last == 0:
                # First check after they became elder (or pre-feature
                # save). Bootstrap the timer so they wait one full
                # interval before their first contribution.
                cat["last_produced_at"] = now
                continue
            elapsed = now - last
            if elapsed < interval:
                continue
            cycles = int(elapsed / interval)
            for _ in range(cycles):
                item = random.choice(recipe_items)
                tier = "uncommon" if item in ITEMS_UNCOMMON else "common"
                inventory = state.setdefault("inventory", {})
                inventory.setdefault(tier, {})
                inventory[tier][item] = inventory[tier].get(item, 0) + 1
                produced.append((item, room["name"]))
            cat["last_produced_at"] = last + cycles * interval
    return produced


def summarize_production(produced):
    """Aggregate (item, room) pairs into 'N items (room), M items (room)'
    suitable for an announcement template. Returns "" for empty input.
    """
    if not produced:
        return ""
    from collections import Counter
    counts = Counter()
    for item, room_name in produced:
        counts[(item, room_name)] += 1
    parts = []
    for (item, room_name), n in sorted(counts.items()):
        parts.append(f"{n} {pluralize(item, n)} in {room_name}")
    return ", ".join(parts)


def _spec_litter_label(spec):
    """Read a spec's singular litter word ('litter', 'clutch', 'spawn',
    etc.). Prefers the current `litter_label` field; falls back to the
    historical `basket_label` so a modder's unmigrated species JSON
    keeps working. Defaults to 'litter' if neither is set.
    """
    if not spec:
        return "litter"
    return spec.get("litter_label") or spec.get("basket_label") or "litter"


def _spec_litter_label_plural(spec):
    """Plural form of _spec_litter_label. Same back-compat shim, plus
    auto-pluralization (singular + 's') if no explicit plural is set.
    """
    if not spec:
        return "litters"
    explicit = spec.get("litter_label_plural") or spec.get("basket_label_plural")
    if explicit:
        return explicit
    return _spec_litter_label(spec) + "s"


def litter_label_for(record):
    """Return the species-appropriate singular litter word for this
    birth record. Looks at the first baby's species. Defaults to
    'litter' if the record is empty.
    """
    babies = record.get("babies") if record else None
    if not babies:
        return "litter"
    species_id = babies[0].get("species", "cat")
    spec = SPECIES_DATA.get(species_id, {}).get("spec", {})
    return _spec_litter_label(spec)


def room_litter_label(room):
    """Pick the most-appropriate litter word for messages tied to a
    specific room — e.g. 'No litter this time' when a cat-room breed
    attempt fails. Looks at the first resident's species, then falls
    back to the room's allowed_species, then to 'litter'.
    """
    creatures = room.get("creatures") or []
    sid = creatures[0].get("species") if creatures else None
    if not sid:
        allowed = room.get("allowed_species") or []
        sid = allowed[0] if allowed else None
    if sid:
        return _spec_litter_label(SPECIES_DATA.get(sid, {}).get("spec", {}))
    return "litter"


def litter_summary_label(records, plural):
    """Return one word that describes a *collection* of births / litters
    across species. If every entry is the same species, use that species'
    label (singular or plural, per `plural`). Otherwise fall back to the
    generic 'litter' / 'litters' — a summary label has nowhere to put
    six different species words at once.
    """
    species_ids = set()
    for r in records:
        babies = r.get("babies") or []
        if babies:
            species_ids.add(babies[0].get("species"))
    species_ids.discard(None)
    if len(species_ids) == 1:
        sid = next(iter(species_ids))
        spec = SPECIES_DATA.get(sid, {}).get("spec", {})
        if plural:
            return _spec_litter_label_plural(spec)
        return _spec_litter_label(spec)
    return "litters" if plural else "litter"




def baby_to_cat(baby, now=None):
    """Materialize a basket-baby record into a real creature.

    `now` is the moment the baby is being born — defaults to real time
    for live births. Offline catch-up passes a `sim_now` from the past
    so a baby born during the away window correctly ages up by
    (real_now - sim_now) and has its maturity timer anchored to the
    birth moment, not the relaunch moment. Without this, a baby born
    30 minutes into a 60-minute away window would show "Age 0 / In
    village for 30m" on relaunch (visible contradiction) and would
    take 30 extra minutes to grow up.
    """
    real_now = time.time()
    if now is None:
        now = real_now
    elapsed_since_birth = max(0.0, real_now - now)
    species_id = baby.get("species", "cat")
    spec = SPECIES_DATA.get(species_id, {}).get("spec", {})
    cat = {
        "id": baby["id"],
        "name": baby["name"],
        "species": species_id,
        "sex": baby["sex"],
        "affection": 0.5,
        "age_seconds": elapsed_since_birth,
        "pair_id": None,
        "parent_pair_id": baby.get("parent_pair_id"),
        "description": baby.get("description") or random_description(species_id),
    }
    # Babies grow up before they can auto-pair or breed. Set a real-time
    # mature-at timestamp; species' breeding_age_seconds tunes how long it
    # takes, lifecycle_pace then scales the wait so a single setting moves
    # all life-stages together. 0 (or missing) breeding_age = mature
    # immediately, current behavior. Anchored to `now` (the birth moment),
    # so a baby born during offline catch-up matures on schedule from
    # its own birth, not from when the player relaunched.
    breeding_age = float(spec.get("breeding_age_seconds", 0) or 0)
    if breeding_age > 0:
        cat["mature_at"] = now + breeding_age * lifecycle_pace()
    return cat


def _legacy_days_to_seconds(days):
    """Convert a value stored in the legacy 'game days' unit to real
    seconds. Game days were a vestigial sim abstraction where 1 game day
    defaulted to seconds_per_game_day (3600) of real time. The redesign
    drops that abstraction; this helper exists only so old saves and
    pre-redesign species JSONs still work after upgrade.
    """
    spgd = float(SETTINGS.get("seconds_per_game_day", 3600) or 3600)
    return float(days) * spgd


def cat_age_seconds(cat):
    """Read a creature's age in real seconds. Prefers the new
    `age_seconds` field; falls back to converting an old `age_days`
    value with the saved (or default) seconds_per_game_day. Always
    returns a non-negative float.
    """
    if "age_seconds" in cat:
        try:
            return max(0.0, float(cat["age_seconds"]))
        except (TypeError, ValueError):
            return 0.0
    if "age_days" in cat:
        try:
            return max(0.0, _legacy_days_to_seconds(cat["age_days"]))
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def cat_age_real_seconds(cat):
    """A creature's age measured in the PLAYER'S seconds -- how long they have
    actually been alive by the clock on the wall.

    `age_seconds` runs on the creature's own clock, which `lifecycle_pace`
    divides down (see apply_elapsed_time): at the shipped pace of 4, a day of
    real time adds six hours to it. That scaled number is the right one to
    compare against the species' life-stage thresholds, which are written in
    the same units -- and the WRONG one to ever print, because every other
    duration the park says out loud ("ready again in about 2 hours", "about 3
    hours to give them a room") is real time. Printing the raw number puts the
    word 'hours' on two different lengths of hour in one sentence, with nothing
    to say which is which: a cat adopted yesterday read as '6 hours old'.

    So: comparisons use cat_age_seconds, display uses this. If the pace has
    been changed part-way through a park's life this is an estimate (the age
    was banked at whatever the pace was at the time), which is the right way to
    be wrong -- an approximate number in the player's own hours beats an exact
    one in units nobody can point at.
    """
    return cat_age_seconds(cat) * lifecycle_pace()


def _spec_seconds(spec, seconds_key, days_key):
    """Read a species-spec field that's now stored in seconds, falling
    back to the old _days-suffixed variant for backward compat. Used by
    elder_age, breeding_age, and starter_age min/max accessors.
    """
    if seconds_key in spec:
        try:
            return float(spec[seconds_key] or 0)
        except (TypeError, ValueError):
            return 0.0
    if days_key in spec:
        try:
            return _legacy_days_to_seconds(spec[days_key] or 0)
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def species_elder_age_seconds(spec):
    return _spec_seconds(spec, "elder_age_seconds", "elder_age_days")


def room_type_compatible_species(type_id):
    """Return a list of species ids whose specs claim this room type as
    compatible. **Species `compatible_room_types` is the single source
    of truth** for the species ↔ room-type relationship; the legacy
    `compatible_species` field on room-type JSONs is ignored at read
    time so the two can never disagree.

    The previous bidirectional storage allowed silent inconsistency:
    a species could be saved with no compatible room types, while a
    room type's `compatible_species` list happily included it (or
    vice versa). Closing the loop on one editor's save validation
    didn't help — the other editor was still writing to the other
    side. Computing on the fly removes the entire class of bug.
    """
    out = []
    for sid, data in SPECIES_DATA.items():
        spec = data.get("spec") or {}
        compat = spec.get("compatible_room_types") or []
        if type_id in compat:
            out.append(sid)
    return out


def room_allows_species(room, species_id):
    """True if `species_id` may live in `room`.

    **An empty (or missing) `allowed_species` means OPEN, not closed.** A room
    whose type no species claims yet accepts anyone -- because you must be able
    to invent a room before you have animals to put in it, which is exactly how
    adoption works: build the home, then adopt into it.

    This is the single place that decides the question, so the meaning of
    "empty" can never drift between the move path and the let-live-in path
    again. It used to: `move` consulted the room's `allowed_species` (which a
    ["cat"] fallback had quietly populated) while `let X live in` consulted
    `room_type_compatible_species` (which was empty), so the same room accepted
    cats through one door and refused every species at the other.
    """
    allowed = room.get("allowed_species")
    if not allowed:
        return True
    return species_id in allowed


def room_type_delete_impact(type_id):
    """Assess deleting room type `type_id`. Returns (would_strand, also_listed):

      would_strand -- list of species *names* whose ONLY compatible room type
                      is this one; deleting it would leave their creatures
                      stuck in the village forever, so the caller should
                      refuse the delete.
      also_listed  -- list of species *ids* that list this type alongside
                      other homes; safe to delete, but the dead id should be
                      stripped from their compatible_room_types so no species
                      is left referencing a room type that no longer exists.

    Pure (reads SPECIES_DATA). The UI's room-type delete uses this to refuse
    + tidy; a headless driver should honour the same guard.
    """
    would_strand, also_listed = [], []
    for sid, data in SPECIES_DATA.items():
        compat = list((data.get("spec") or {}).get("compatible_room_types") or [])
        if type_id not in compat:
            continue
        if compat == [type_id]:
            would_strand.append((data.get("spec") or {}).get("name", sid))
        else:
            also_listed.append(sid)
    return would_strand, also_listed


def species_old_age_seconds(spec):
    """Returns the 'they're old now' threshold — the single milestone at
    which a creature both becomes an elder (eligible for the production
    pass) AND retires from breeding (eligible for wild emigration).

    After the elder/retire merge, this is just elder_age_seconds. For
    legacy modder specs that only set max_breeding_age_seconds (the
    pre-merge retirement threshold), we fall back to that so the spec
    keeps working without a forced re-edit.
    """
    if "elder_age_seconds" in spec or "elder_age_days" in spec:
        return species_elder_age_seconds(spec)
    return _spec_seconds(spec, "max_breeding_age_seconds", "max_breeding_age_days")


def species_breed_cooldown_seconds(spec):
    """Returns this species' rest-between-litters duration, in seconds.

    Per-species value when set in the spec (different species have
    different biological cadences — a cat between litters is not a
    chicken between clutches). Falls back to the legacy global
    SETTINGS["breed_cooldown_seconds"] so existing saves and any spec
    that predates the per-species field keep working without a forced
    re-edit. A value of 0 (or negative) is treated as "no cooldown"
    — pairs can attempt breeding every tick.
    """
    if isinstance(spec, dict) and "breed_cooldown_seconds" in spec:
        try:
            v = float(spec["breed_cooldown_seconds"])
            return max(0.0, v)
        except (TypeError, ValueError):
            pass
    try:
        return max(0.0, float(SETTINGS.get("breed_cooldown_seconds", 86400) or 0))
    except (TypeError, ValueError):
        return 86400.0


def species_starter_age_range_seconds(spec):
    """Return (min_seconds, max_seconds) for a fresh creature of this
    species, with min/max swapped if the spec has them backwards.
    """
    lo = _spec_seconds(spec, "starter_age_min_seconds", "starter_age_min")
    hi = _spec_seconds(spec, "starter_age_max_seconds", "starter_age_max")
    if hi < lo:
        lo, hi = hi, lo
    return lo, hi


def species_litter_size_range(spec):
    """Return (min_babies, max_babies) for this species' breeding rolls.

    Per-species `min_babies` / `max_babies` in the spec override the
    global SETTINGS defaults; either or both can be omitted to fall
    back. Same convention as meter `decay_seconds` falling back to
    `full_decay_seconds`. Output is clamped to a sane range (min ≥ 1,
    max ≥ min) so a malformed spec can't produce zero or negative
    litters.
    """
    def _read(key):
        if not spec or key not in spec or spec[key] in (None, ""):
            return None
        try:
            return int(spec[key])
        except (TypeError, ValueError):
            return None
    lo = _read("min_babies")
    hi = _read("max_babies")
    if lo is None:
        lo = int(SETTINGS.get("min_babies", 1) or 1)
    if hi is None:
        hi = int(SETTINGS.get("max_babies", 4) or 4)
    lo = max(1, lo)
    hi = max(lo, hi)
    return lo, hi


def adjusted_litter_range(spec, avg_affection, avg_condition=1.0):
    """(min, max) litter size, lifted by how LOVED and how well-CARED-FOR a pair is.

    Two independent, opt-in dials on the species spec:

      affection_litter_bonus  -- extra babies a fully-loved pair adds, scaling
                                 with `avg_affection` (0..1).
      condition_litter_bonus  -- extra babies a pair in great conditions adds,
                                 scaling with `avg_condition` (the room's average
                                 care-meter fullness, 0..1). Poor conditions mean
                                 fewer young even when they do breed.

    Each bonus scales linearly with its input; the floor rises at half rate so a
    thriving/beloved pair reliably has bigger heaps, and the two stack. Species
    with neither flag are completely unaffected -- both are opt-in, so no
    existing creature changes unless its species asks. `avg_condition` defaults
    to 1.0 (perfect) so a caller that doesn't measure conditions gets the
    affection-only behaviour.
    """
    lo, hi = species_litter_size_range(spec)
    spec = spec or {}
    for bonus_key, factor in (("affection_litter_bonus", avg_affection),
                              ("condition_litter_bonus", avg_condition)):
        try:
            bonus = int(spec.get(bonus_key, 0) or 0)
        except (TypeError, ValueError):
            bonus = 0
        if bonus > 0:
            extra = int(round(bonus * max(0.0, min(1.0, float(factor)))))
            hi = hi + extra
            lo = min(hi, lo + extra // 2)
    return lo, hi


def lifecycle_pace():
    """Read the lifecycle pace multiplier and clamp it to a safe positive
    floor. Used to scale baby maturity and continuous aging together so a
    single setting controls how fast creatures move through their life
    stages. See the SETTINGS comment on `lifecycle_pace` for semantics.
    """
    try:
        pace = float(SETTINGS.get("lifecycle_pace", 1.0))
    except (TypeError, ValueError):
        pace = 1.0
    return max(0.01, pace)


def is_mature(cat):
    """A creature is mature if no mature_at timestamp is set (legacy / starter
    creatures) or if the current time has passed the timestamp.
    """
    mature_at = cat.get("mature_at")
    if mature_at is None:
        return True
    return time.time() >= mature_at


def time_until_mature(cat):
    """Seconds remaining until this creature is mature, or 0 if already mature."""
    mature_at = cat.get("mature_at")
    if mature_at is None:
        return 0
    return max(0, int(mature_at - time.time()))


def is_settled(cat):
    """A creature has decided to stay — once true, they're exempt from
    wild emigration forever. Set when affection crosses the beloved
    threshold (see SETTLED_AFFECTION below) on a life-stage check.
    """
    return bool(cat.get("settled"))


# Affection threshold at which a creature "decides this is home." Same
# value as is_beloved's 0.9 default — beloved creatures and settled
# creatures are essentially the same emotional bar, but settled is the
# one-shot stamp that gates wild-emigration exemption.
# The third copy of 0.9, now the same rung as is_beloved and the top of the
# mood ladder. Kept as a NAME rather than deleted because it reads well at
# its call sites; what has gone is the literal, and with it the chance of
# three numbers that must agree quietly drifting apart.
SETTLED_AFFECTION = ladder_floor("affection", "beloved")


# ----- a mark: the park's memory of having already said something --------- #
# Added 2026-09-07. Step 3 of docs/design/what-kind-of-thing-is-it.md, and the
# last of the three floors under a condition language.
#
# The park already does this seven times, by hand, in three different shapes:
#
#   said once, forever    elder_announced, retired_announced, den_announced
#   said once, re-arms    no_room_warned (cleared again when a room appears,
#                         so a future loss can warn afresh)
#   keyed, re-arms        needs_low_noticed (per need, on a creature),
#                         meters_low_noticed (per meter, on a room)
#
# Each was written out separately with its own field name, and the third shape
# -- the useful one -- was reinvented twice within a fortnight of itself.
#
# Why this has to stop being hand-rolled, and it is not tidiness: a moment
# written in a FILE needs exactly this and the person writing it must never
# have to think about it. "Cinders is stretched out in the warm" should be
# said when it becomes true, not forty times an hour while it stays true, and
# should be sayable again tomorrow. That is `speak_once` below, and it is the
# whole of the NVDA aggregation rule made into something a file can rely on
# rather than something every feature re-implements and one day forgets.
#
# **`settled` is deliberately NOT a mark and must not be folded in.** It looks
# like one -- a boolean, set once, never cleared -- but a settled creature
# stays in the park instead of drifting off to the wild. It is a fact about
# the animal, not a note about what has been mentioned, and turning it into
# bookkeeping would quietly demote a real thing.
#
# Marks live in one dict per subject so a new one costs no new field and no
# migration, and so `forget_marks` can re-arm a whole family at once. The
# hand-rolled seven are read THROUGH (see _MARK_ALIASES): an existing park
# must not wake up and re-announce every elder it has, which is precisely the
# kind of flood this project has caused before and should not cause again.

# The old hand-written field names, and what each means now. Read on the way
# in so no park re-announces anything; still WRITTEN by their own code until
# each site is moved over, so this commit changes no behaviour at all.
_MARK_ALIASES = {
    "elder_announced": ("became elder", ""),
    "retired_announced": ("retired", ""),
    "den_announced": ("went to the den", ""),
    "no_room_warned": ("no room for the litter", ""),
}

# The two keyed ones: an old dict of {key: True} becomes marks under one name.
_MARK_KEYED_ALIASES = {
    "needs_low_noticed": "need is low",
    "meters_low_noticed": "meter is low",
}


def _marks_of(subject):
    """The live marks dict on a subject, made if absent. Internal: everything
    public reads through marked() so the aliases are honoured."""
    at = subject.get("marks")
    if not isinstance(at, dict):
        at = {}
        subject["marks"] = at
    return at


def _mark_slot(name, key):
    """The one string a mark is stored under. A keyed mark is just a mark with
    a longer name -- one shape, not two, so nothing has to branch on whether a
    mark happens to be about a particular need."""
    name = " ".join(str(name or "").split()).lower()
    key = " ".join(str(key or "").split()).lower()
    return (name + "\\x1f" + key) if key else name


def marked(subject, name, key=""):
    """Has this already been said about this subject?

    Reads the hand-written field of the same meaning too, so a park saved
    before marks existed answers correctly and nothing it has already
    announced is announced again.
    """
    if not isinstance(subject, dict):
        return False
    slot = _mark_slot(name, key)
    at = subject.get("marks")
    if isinstance(at, dict) and slot in at:
        return bool(at[slot])
    want = " ".join(str(name or "").split()).lower()
    for old, (as_name, _k) in _MARK_ALIASES.items():
        if as_name == want and not key:
            return bool(subject.get(old))
    for old, as_name in _MARK_KEYED_ALIASES.items():
        if as_name == want and key:
            was = subject.get(old)
            if isinstance(was, dict):
                return bool(was.get(key)) or bool(
                    was.get(" ".join(str(key).split()).lower()))
    return False


def set_mark(subject, name, key=""):
    """Remember that this has been said. True if it is NEW -- i.e. if this is
    the moment to say it. False if it was already marked.

    The return value is the point: `if set_mark(cat, "became elder"): say(...)`
    is the whole one-shot pattern in one line, with no way to write the
    check and the remembering out of step with each other.
    """
    if not isinstance(subject, dict):
        return False
    slot = _mark_slot(name, key)
    if not slot.strip(""):
        # A mark with no name is a mark nobody could ever ask about again, and
        # storing it would leave a key of "" sitting in somebody's save
        # forever. Caught by this function's own control on the first run.
        return False
    if marked(subject, name, key):
        return False
    _marks_of(subject)[slot] = True
    return True


def clear_mark(subject, name, key=""):
    """Let it be said again. True if a mark was actually cleared.

    Clears the hand-written twin as well, or an old park would re-arm in the
    new store and stay armed in the old one -- the two halves disagreeing in
    silence, which is this codebase's oldest failure shape.
    """
    if not isinstance(subject, dict):
        return False
    had = marked(subject, name, key)
    at = subject.get("marks")
    if isinstance(at, dict):
        at.pop(_mark_slot(name, key), None)
        if not at:
            subject.pop("marks", None)
    want = " ".join(str(name or "").split()).lower()
    for old, (as_name, _k) in _MARK_ALIASES.items():
        if as_name == want and not key and old in subject:
            subject[old] = False
    for old, as_name in _MARK_KEYED_ALIASES.items():
        if as_name == want and key and isinstance(subject.get(old), dict):
            subject[old].pop(key, None)
            subject[old].pop(" ".join(str(key).split()).lower(), None)
    return had


def speak_once(subject, name, is_true, key=""):
    """The whole pattern: say it when it BECOMES true, and let it be sayable
    again once it stops.

    Returns True on exactly the tick where `is_true` first holds, and False
    every other time -- including every tick it goes on holding. When it stops
    holding, the mark is cleared so a later return of the same condition
    speaks afresh.

    This is what the seven hand-rolled ones each spell out, and what a moment
    written in a file gets for free without anybody writing a rate limit. It
    is also the NVDA rule with teeth: the way a line ends up said forty times
    an hour is somebody re-implementing this and getting the second half --
    the clearing -- subtly wrong.
    """
    if is_true:
        return set_mark(subject, name, key)
    clear_mark(subject, name, key)
    return False


def marks_on(subject):
    """Every mark set on this subject, as {name: key or ""}. For telling
    somebody what the park thinks it has already mentioned, and for a smoke to
    assert against without reaching into the storage shape."""
    out = []
    at = (subject or {}).get("marks")
    if isinstance(at, dict):
        for slot, on in at.items():
            if not on:
                continue
            name, _, key = str(slot).partition("\\x1f")
            out.append((name, key))
    for old, (as_name, _k) in _MARK_ALIASES.items():
        if (subject or {}).get(old):
            out.append((as_name, ""))
    for old, as_name in _MARK_KEYED_ALIASES.items():
        was = (subject or {}).get(old)
        if isinstance(was, dict):
            out.extend((as_name, k) for k, on in was.items() if on)
    return sorted(set(out))


def forget_marks(subject, name=""):
    """Re-arm everything, or everything under one name. Returns how many.

    Exists because add and remove stay symmetric (CLAUDE.md), and because
    "say that again" is a thing a person will eventually want and should not
    need a maintainer for.
    """
    gone = 0
    for got, key in marks_on(subject):
        if name and got != " ".join(str(name).split()).lower():
            continue
        if clear_mark(subject, got, key):
            gone += 1
    return gone


# ----- what part of the day it is ---------------------------------------- #
# Added 2026-09-07. Sage, noticing what was not there:
#
#     "The lack of day/night/afternoon is concerning, so is the total lack of
#      sleep"
#
# Both were true. Nothing in the park knew whether it was morning, and it had
# a live consequence sitting in ambient.txt: the shipped line "A quiet
# afternoon." is said at three in the morning, because it is a string in a
# pool and nothing ever checked. An earlier list of what a `when` could ask
# about promised `it is evening`, and that could not have worked.
#
# There is no clock to build. **All time in this park is real time** -- no
# game-days, by long-standing rule -- so morning simply means morning where
# the keeper is sitting. The park reads the same clock they do.
#
# The words are theirs (times_of_day.txt, the same shape as how_close.txt:
# stable key on the left, your word on the right). WHERE each stretch begins
# is a rule, exactly as how_close.txt says of its own thresholds. Compare the
# key, print the word.

# Highest first, and the last one wraps around midnight -- night runs from 22
# through to 5, which is one stretch and not two, however the numbers look.
TIMES_OF_DAY = (
    (22, "night"),
    (18, "evening"),
    (12, "afternoon"),
    (5, "morning"),
)

def time_of_day(now=None):
    """Which part of the day it is, as a stable key. Never a word.

    The bond_tier / bond_word split again: compare the key, print the word.
    Reading the printed word instead is how the server's low-meter notice
    quietly stopped firing for anyone who renamed 'getting low'.
    """
    hour = time.localtime(now if now is not None else time.time()).tm_hour
    for floor, key in TIMES_OF_DAY:
        if hour >= floor:
            return key
    return TIMES_OF_DAY[0][1]      # before the earliest floor: still night


def time_of_day_words():
    """{key: the word this park uses}, from park_words/times_of_day.txt."""
    try:
        import tff_vocab
        return tff_vocab.time_of_day_words(TEXT_DIR / "park_words")
    except Exception:                       # pragma: no cover
        import tff_vocab
        return dict(tff_vocab.TIME_OF_DAY_WORDS)


def time_of_day_word(now=None):
    """What the park CALLS the part of the day it is. Theirs to reword or
    translate, and the same word a `when` line can be written with."""
    key = time_of_day(now)
    return time_of_day_words().get(key, key)


# ===== Moments: a rule the keeper can write =====
#
# Added 2026-09-07. The thing the last three floors were for. A moment is a
# block in a text file that pairs a WHEN with a SAY:
#
#     Sunbathing
#     when: sunning is full
#     say: [name] is stretched out in the warm, entirely done with the day.
#
# Two `when` lines mean both must hold. There is no "and" in the file and
# there never will be -- Sage's rule, and the one that unstuck this whole arc:
#
#     "'And' is too a connecting, specifying word. It lives *in* Python."
#
# The joining is the engine's job. A person writes the second line.
#
# WHAT A `when` CAN ASK, and each of these is a promise to keep:
#
#   <measure> is <rung>     any of the park's moving numbers, on the creature
#                           or on the room they are standing in -- a need, a
#                           bond, a life stage, a room's meter. `measure_on`
#                           answers all of them the same way, which is exactly
#                           why it was built first.
#   <thing> is <state>      a thing they have been given, a thing in the room,
#                           or a thing in your pockets. "the laser pointer is
#                           on". Being somewhere does not stop anything.
#   someone they know is here
#                           a partner, friend, parent, child or sibling in the
#                           room with them.
#
# WHEN IT SPEAKS, and this is the part nobody should have to think about: on
# the tick the whole `when` first becomes true, and not again while it stays
# true. If it stops being true it can speak afresh later. That is `speak_once`
# and it means a moments file has no rate limit to write and no number to keep
# in step with a need's decay.
#
# IF SEVERAL CREATURES FIRE THE SAME MOMENT IN ONE CHECK, IT IS ONE LINE.
# CLAUDE.md requires it and NVDA's queue is the reason: per-creature
# announcements at scale freeze the screen reader. `say many:` is how a person
# writes that line themselves; without one the park joins the names into the
# single line rather than saying it twice, which never floods and may read a
# little oddly -- and the fix for the oddness is a line in their own file.
#
# THE ENGINE HAS NO OPINION ABOUT WHAT A MOMENT SAYS. Sage, on whether the
# mechanism should be limited so that cruelty cannot be written:
#
#     "opening the door to punishment is something to worry about on the
#      design side; the game itself, the engin, is neutral there"
#
# So there is no allow-list of nice conditions here. What the engine refuses
# is what would BREAK a park, which is a different category and not about
# values -- see MOMENTS_MAX_LINES.

def _moment_line_fields():
    """{the words down the left of a moments.txt: the field they fill}.

    From park_words/moment_fields.txt, so the labels in the file are the
    keeper's like every other word. A moment is the one feature whose whole
    point is that a non-coder can write a rule -- shipping its own vocabulary
    locked in Python would be the exact trap it exists to escape, and
    vocab_surfacing_smoke caught it hard-coded on the first run, exactly as it
    once caught the needs file's labels.
    """
    try:
        import tff_vocab
        typed, _labels = tff_vocab.field_words(TEXT_DIR / "park_words", "moment")
        return typed
    except Exception:                       # pragma: no cover
        import tff_vocab
        return {w: k for k, ws in tff_vocab.MOMENT_FIELD_WORDS.items()
                for w in ws}

# How many moment lines one check may produce, however many moments are in the
# file. Not a taste judgement: a hundred lines arriving at once is the NVDA
# flooding cascade, the same one that made per-chunk AppendText unusable. Well
# above any believable park and far below the number that hurts.
MOMENTS_MAX_LINES = 12

_MOMENTS_CACHE = {}


def _moments_path():
    return TEXT_DIR / "moments.txt"


def read_moments(text):
    """Parse a moments file into [{name, when: [...], say, say_many}].

    A block with no `say` is dropped -- a moment that cannot speak is not a
    moment, and keeping it would mean a silent no-op in a file whose whole
    point is that you can see what it does. A block with no `when` is kept
    and treated as always true, because "say this whenever you look" is a
    reasonable thing to want and refusing it would be inventing a rule.
    """
    out = []
    for block in tff_rules.read_blocks(text, _moment_line_fields(),
                                       repeatable={"when"}):
        say = (block.lines.get("say") or "").strip()
        if not say:
            continue
        whens = block.lines.get("when") or []
        if isinstance(whens, str):
            whens = [whens]
        out.append({
            "name": block.name,
            "when": [w.strip() for w in whens if w.strip()],
            "say": say,
            "say_many": (block.lines.get("say_many") or "").strip(),
            "line_no": block.line_no,
        })
    return out


def moments():
    """Every moment the park knows, from the keeper's own moments.txt.
    Cached on the file's mtime, like every other rule file."""
    path = _moments_path()
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        _MOMENTS_CACHE.clear()
        return []
    got = _MOMENTS_CACHE.get("all")
    if got and got[0] == stamp:
        return got[1]
    try:
        parsed = read_moments(path.read_text(encoding="utf-8"))
    except OSError:
        parsed = []
    _MOMENTS_CACHE["all"] = (stamp, parsed)
    return parsed


# ----- reading one `when` ------------------------------------------------- #

def _split_is(text):
    """'sunning is full' -> ('sunning', 'full'). The one shape a condition has.

    Splits on the LAST ' is ', so a thing whose name contains the word -- "the
    bell that is cracked is on" -- still reads. Names in this park really do
    contain their own small words ('bell on a string'), which is why nothing
    here guesses from words alone.
    """
    low = " ".join((text or "").split())
    cut = low.lower().rfind(" is ")
    if cut < 0:
        return "", ""
    return low[:cut].strip(), low[cut + 4:].strip()


def _strip_article(name):
    words = (name or "").split()
    while words and words[0].lower() in ("the", "a", "an", "their", "its"):
        words = words[1:]
    return " ".join(words)


def _things_around(state, cat, room):
    """Every thing this creature could be said to have near them: their own
    gifts, what is kept in their room, and what is in your pockets. Being
    somewhere does not stop anything, so pockets count."""
    found = list(placed_things(cat))
    if room is not None:
        found += placed_things(room)
    inv = (state or {}).get("inventory") or {}
    for section in ("objects", "treasures"):
        for _name, slot in (inv.get(section) or {}).items():
            found += _slot_parts(slot)[2]
    return found


def condition_holds(text, state, cat, room, keeper=""):
    """Does this one `when` line hold? Returns (True/False, problem).

    `problem` is a plain sentence when the line could not be understood at
    all, so `check my rules` can say which line and what it might have meant.
    A condition that is merely FALSE is not a problem -- that is the normal
    case and the whole point.

    Precedence, stated once here rather than guessed at each call site: a
    MEASURE first, then a THING, then the fixed phrases. Measures win because
    they are the park's own vocabulary and a person naming one means it; a
    thing has to be somewhere before it can be asked about, so a name that is
    both is far more likely to be the measure.
    """
    said = " ".join((text or "").split())
    if not said:
        return False, ""
    low = said.lower()

    if low in ("someone they know is here", "someone they know is with them"):
        return bool(has_company(cat, room)), ""

    left, right = _split_is(said)
    if not left or not right:
        return False, (
            "I couldn't read '%s'. A when line looks like "
            "'sunning is full'." % said)

    bare = _strip_article(left)
    want = right.lower()

    # 0. the time of day. 'it is evening' -- about the park rather than about
    # any one creature, which is why it is answered before anything is looked
    # up on a subject. Matched against the keeper's OWN words as well as the
    # stable keys, so a park that renamed evening to teatime writes
    # 'it is teatime' and it works.
    if bare.lower() in ("it", "time", "the time", "today"):
        words = time_of_day_words()
        now_key = time_of_day()
        for key, word in words.items():
            if want in (key.lower(), str(word).lower()):
                return now_key == key, ""
        return False, (
            "The day is %s -- not '%s'."
            % (_or_words([str(w) for w in words.values()]), right))

    # 1. a measure, on the creature or on the room they are standing in
    for subject in (cat, room):
        if subject is None:
            continue
        m = measure_on(subject, bare, keeper=keeper)
        if m is None:
            continue
        rungs = ladder_rungs(m["ladder"])
        match = _rung_named(want, rungs)
        if match is None:
            return False, (
                "'%s' can be %s -- not '%s'."
                % (bare, _or_words([_rung_label(r) for r in rungs]), right))
        return m["rung"] == match, ""

    # 2. a thing, wherever it is
    for thing in _things_around(state, cat, room):
        if (thing.get("item") or "").lower() != bare.lower():
            continue
        return thing_is(thing, want), ""

    # 3. a thing the park KNOWS but that is not here right now. Not a problem:
    # the rule is fine and simply is not true at the moment, which is the whole
    # normal case. Reporting it would tell somebody a working rule was broken
    # -- and a moment about a laser pointer is written BEFORE the pointer is
    # dug up, so this would have called every new rule an error.
    if a_giftable_kind(bare):
        return False, ""

    return False, (
        "I don't know anything called '%s'. It could be one of %s."
        % (bare, _or_words(sorted(set(measure_names(cat, keeper=keeper))))))


def _rung_label(rung):
    """A rung key as a person would recognise it. The need ladders' keys are
    phrases like 'call a full one', which is right in a needs file and wrong
    in a complaint about a when line."""
    got = str(rung or "")
    for lead in ("call a ", "call an ", "call one "):
        if got.startswith(lead):
            got = got[len(lead):]
            break
    if got.endswith(" one"):
        got = got[:-4]
    return got.strip() or str(rung or "")


def _rung_named(want, rungs):
    """Which rung key the player meant, or None. Matched on the friendly label
    as well as the key, so 'full' finds 'call a full one'."""
    want = " ".join((want or "").split()).lower()
    for rung in rungs:
        if str(rung).lower() == want or _rung_label(rung).lower() == want:
            return rung
    return None


def _or_words(words):
    words = [w for w in words if w]
    if not words:
        return "nothing yet"
    if len(words) == 1:
        return "'%s'" % words[0]
    return ", ".join("'%s'" % w for w in words[:-1]) + " or '%s'" % words[-1]


def moment_problems(state=None):
    """Every moment line the park could not use, as plain sentences.

    Checked against a real creature where there is one, because a condition
    naming a need only resolves against a species that HAS it -- reporting
    against nothing would call every line broken.
    """
    found = []
    cat = room = None
    for r in (state or {}).get("rooms", []):
        for c in r.get("creatures", []):
            cat, room = c, r
            break
        if cat:
            break
    if cat is None:
        for c in (state or {}).get("village", []):
            cat = c
            break
    if cat is None:
        return found
    for moment in moments():
        for line in moment["when"]:
            _held, problem = condition_holds(line, state, cat, room)
            if problem:
                found.append("%s: %s" % (moment["name"], problem))
    return found


# ----- firing them -------------------------------------------------------- #

def moments_pass(state, keeper=""):
    """Every moment that has just BECOME true, as finished lines.

    One line per moment however many creatures it fired for, because
    per-creature announcements at scale freeze NVDA. Capped at
    MOMENTS_MAX_LINES for the same reason -- that cap is about not breaking a
    park, not about what a moment is allowed to say.
    """
    all_moments = moments()
    if not all_moments:
        return []
    lines = []
    for moment in all_moments:
        fired = []
        for room in state.get("rooms", []):
            for cat in room.get("creatures", []):
                if _moment_fires(moment, state, cat, room, keeper):
                    fired.append(cat.get("name", "one"))
        for cat in state.get("village", []):
            if _moment_fires(moment, state, cat, None, keeper):
                fired.append(cat.get("name", "one"))
        if not fired:
            continue
        lines.append(_moment_line(moment, fired))
        if len(lines) >= MOMENTS_MAX_LINES:
            break
    return [l for l in lines if l]


def _moment_fires(moment, state, cat, room, keeper):
    """Whether this moment speaks about this creature on this tick. Holding
    the mark is the whole of the rate limiting, and it is why a moments file
    has no number in it."""
    holds = True
    for line in moment["when"]:
        ok, problem = condition_holds(line, state, cat, room, keeper=keeper)
        if problem or not ok:
            holds = False
            break
    return speak_once(cat, "moment: " + moment["name"].lower(), holds)


def _moment_line(moment, names):
    """The finished sentence. `say many` when the keeper wrote one, otherwise
    their single line with the names joined into it -- which never floods, and
    reads a little oddly for several, and the fix for that is a line in their
    own file rather than a maintainer's guess at grammar."""
    if len(names) == 1:
        return moment["say"].replace("[name]", names[0]).replace(
            "[names]", names[0])
    joined = _join_names(names)
    if moment["say_many"]:
        return moment["say_many"].replace("[names]", joined).replace(
            "[name]", joined)
    return moment["say"].replace("[name]", joined).replace("[names]", joined)


def _join_names(names):
    names = [n for n in names if n]
    if len(names) > 4:
        return ", ".join(names[:4]) + " and %d others" % (len(names) - 4)
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def life_stage_transitions_pass(state):
    """Detect creatures that have JUST crossed a life-stage threshold —
    became elder, retired from breeding, or decided this is home —
    since the last check. Stamps a one-shot flag on the creature so
    each transition fires exactly once per creature, even if the
    engine re-checks across many ticks. Returns
    (new_elders, new_retirees, new_settled) — all lists of
    (name, species_id).

    A creature can appear in BOTH new_elders/new_retirees and
    new_settled in the same pass (becoming an elder doesn't preclude
    deciding to stay). The elder/retired tracks de-dup against each
    other — retired implies elder, so a creature that crossed both at
    once goes in retired only.
    """
    new_elders = []
    new_retirees = []
    # Which room each creature is standing in, filled as we walk below, so the
    # settling check can ask whether anyone they know is here with them.
    _room_of = {}
    new_settled = []
    # One company index per room, shared by everyone standing in it. Settling
    # doesn't move anyone or change who's related to whom, so an index built
    # for the first creature is still true for the last.
    _company_index = {}

    def _company_index_for(room):
        if room is None:
            return None
        key = id(room)
        idx = _company_index.get(key)
        if idx is None:
            idx = room_company_index(room)
            _company_index[key] = idx
        return idx

    def check(cat):
        species = cat.get("species", "cat")
        if cat_age_seconds(cat) <= 0:
            return
        if is_too_old_to_breed(cat) and not cat.get("retired_announced"):
            cat["retired_announced"] = True
            cat["elder_announced"] = True  # implies elder, no double-fire
            new_retirees.append((cat.get("name", "?"), species))
        elif is_elder(cat) and not cat.get("elder_announced"):
            cat["elder_announced"] = True
            new_elders.append((cat.get("name", "?"), species))
        # Settling check is independent of elder/retired — a creature
        # can settle at any age once their affection is high enough.
        # Only room creatures gain affection (village affection doesn't
        # decay or grow), but a creature moved to the village while
        # already settled keeps the stamp; the check below silently
        # no-ops for already-settled cats.
        # Two ways to decide this is home, and settling is ONE-WAY: nothing
        # here ever un-settles a creature, so an existing park can gain this
        # without anyone who already belongs suddenly being up for the wild.
        #   1. Your keeper loves you (affection at the beloved bar) -- the
        #      original rule, unchanged.
        #   2. There is someone here for you: a partner, a friend, a parent,
        #      a child, a sibling, in the room with you. This is the honest
        #      one. A creature stays because it has people, not only because
        #      the player petted it enough times -- and it means caring for
        #      your animals no longer quietly commits them to the park for
        #      life as the only way they ever settle.
        if not cat.get("settled"):
            if float(cat.get("affection", 0.0)) >= SETTLED_AFFECTION:
                cat["settled"] = True
                new_settled.append((cat.get("name", "?"), species))
            elif has_company(cat, _room_of.get(id(cat)),
                             _company_index_for(_room_of.get(id(cat)))):
                cat["settled"] = True
                new_settled.append((cat.get("name", "?"), species))

    for room in state.get("rooms", []):
        for cat in room.get("creatures", []):
            _room_of[id(cat)] = room     # so check() can ask "anyone here?"
            check(cat)
    # Village creatures: no room, so company isn't consulted -- the village is
    # a permanent sanctuary and nobody there is up for the wild anyway.
    for cat in state.get("village", []):
        check(cat)

    return new_elders, new_retirees, new_settled


def is_elder(cat):
    """True if the creature has crossed their species' 'old enough'
    threshold — the same milestone as is_too_old_to_breed after the
    elder/retire merge. 0 (or missing) means this species never
    becomes elder. Uses species_old_age_seconds so legacy specs that
    only set max_breeding_age_seconds still flip both flags together.
    """
    sid = cat.get("species", "cat")
    spec = SPECIES_DATA.get(sid, {}).get("spec", {})
    threshold = species_old_age_seconds(spec)
    return threshold > 0 and cat_age_seconds(cat) >= threshold


def is_too_old_to_breed(cat):
    """True once the creature is old (= elder). After the elder/retire
    merge, the same threshold gates both becoming an elder and retiring
    from breeding — there is no in-between stage. Legacy specs with
    only max_breeding_age_seconds still work via species_old_age_seconds.
    """
    sid = cat.get("species", "cat")
    spec = SPECIES_DATA.get(sid, {}).get("spec", {})
    threshold = species_old_age_seconds(spec)
    return threshold > 0 and cat_age_seconds(cat) >= threshold


def is_beloved(cat, threshold=None):
    """High-affection creatures show a beloved tag and get small boosts.

    `threshold=None` means the 'beloved' rung of the affection ladder, from
    park_words/how_much.txt. It used to default to a literal 0.9 -- one of
    THREE copies of that number (this, SETTLED_AFFECTION, and the top of
    _mood_word_for), which had to agree by hand and which nothing checked.
    A caller may still pass its own.
    """
    if threshold is None:
        threshold = ladder_floor("affection", "beloved")
    return cat.get("affection", 0) >= threshold


def all_creatures(state):
    """Iterator over every creature, wherever it lives — rooms, the village
    (sanctuary), or the den (families raising a litter)."""
    for room in state.get("rooms", []):
        for cat in room.get("creatures", []):
            yield cat
    for cat in state.get("village", []):
        yield cat
    for cat in state.get("den", []):
        yield cat


def find_creature_by_id(state, cat_id):
    if not cat_id:
        return None
    for cat in all_creatures(state):
        if cat.get("id") == cat_id:
            return cat
    return None


def find_parents_of(state, cat):
    """Return (mother, father) for a creature, or (None, None) if unknowable.

    Prefers explicit `parent_ids` (set on births from this version forward).
    Falls back to a best-effort search by `parent_pair_id` against current
    pair memberships, which works as long as the parents are still paired.
    """
    pids = cat.get("parent_ids") or []
    found = [find_creature_by_id(state, pid) for pid in pids]
    found = [c for c in found if c is not None]
    if found:
        mother = next((c for c in found if c.get("sex") == "F"), None)
        father = next((c for c in found if c.get("sex") == "M"), None)
        return mother, father
    parent_pair = cat.get("parent_pair_id")
    if not parent_pair:
        return None, None
    candidates = [c for c in all_creatures(state) if c.get("pair_id") == parent_pair]
    mother = next((c for c in candidates if c.get("sex") == "F"), None)
    father = next((c for c in candidates if c.get("sex") == "M"), None)
    return mother, father


def find_partner_of(state, cat):
    pid = cat.get("pair_id")
    if not pid:
        return None
    for other in all_creatures(state):
        if other is cat:
            continue
        if other.get("pair_id") == pid:
            return other
    return None


def find_offspring_of(state, cat):
    """Every creature whose `parent_ids` includes this cat's id, plus
    (best-effort) creatures whose `parent_pair_id` matches the cat's
    current pair_id (covers older offspring without explicit parent ids).
    """
    cat_id = cat.get("id")
    pair_id = cat.get("pair_id")
    seen = set()
    children = []
    for other in all_creatures(state):
        if other.get("id") == cat_id:
            continue
        oid = other.get("id")
        if oid in seen:
            continue
        if cat_id and cat_id in (other.get("parent_ids") or []):
            children.append(other)
            seen.add(oid)
            continue
        if pair_id and other.get("parent_pair_id") == pair_id:
            children.append(other)
            seen.add(oid)
    return children


def find_siblings_of(state, cat):
    """Creatures sharing this cat's parent_pair_id, excluding self."""
    parent_pair = cat.get("parent_pair_id")
    cat_id = cat.get("id")
    if not parent_pair:
        return []
    return [
        other for other in all_creatures(state)
        if other.get("id") != cat_id
        and other.get("parent_pair_id") == parent_pair
    ]


def creature_location(state, cat_id):
    """Return a friendly string for where the creature lives — room name or 'the village'."""
    for room in state.get("rooms", []):
        for c in room.get("creatures", []):
            if c.get("id") == cat_id:
                return room.get("name", "a room")
    for c in state.get("village", []):
        if c.get("id") == cat_id:
            return state.get("village_name", "Village")
    return "(missing)"


def cat_full_description(cat):
    """Combine a creature's freeform description with its colour and
    disability (if any) into a sentence-fragment for the detail panels.

    Three fields are stored separately on the creature dict — the
    `description` is drawn from the species' descriptions.txt at
    creation, `colors` is rolled at birth (inherited from parents
    where possible), and `disability` is drawn from disabilities.txt
    only if the species' disability_chance roll hit. Joining them at
    display time means later code can still read `cat["disability"]`
    or `cat["colors"]` directly.

    The colour line reads as "Colour: ginger and white." and is
    omitted entirely when the creature has no colors stamped (e.g.
    a species with an empty colors.txt). NVDA reads each line on its
    own when these are joined with newlines.
    """
    desc = (cat.get("description") or "").strip()
    disability = (cat.get("disability") or "").strip()
    colour_phrase = format_creature_colors(cat)
    parts = []
    if colour_phrase:
        _c = format_announcement("personality_colour", colour=colour_phrase)
        if _c:
            parts.append(_c)
    if desc:
        parts.append(desc)
    if disability:
        parts.append(disability)
    if not parts:
        return format_announcement("personality_none") or "(no description set)"
    return "\n".join(parts)


def _status_line_for(cat):
    """Return any status suffix the cat description should append, with a
    leading newline so callers can do `text += _status_line_for(cat)`.

    Combines: precise current age (this is the live region — the cat
    list shows a coarse snapshot, the detail panel here is what
    actually ticks up), young countdown when immature, elder /
    retired age tags, and the beloved high-affection marker.
    """
    # Each piece is its own announcement key so an operator can blank any one
    # of them independently (blanked -> the piece is silently dropped, since
    # format_announcement returns "" for a blanked template). See the
    # 'status_*' block in tff_announcements.
    parts = []
    # What this species needs looking after, in its own words. Shown on the
    # single-creature view only: a room listing that carried every need for
    # every animal would be the wall the roll-call caps exist to prevent.
    for need in species_needs(cat.get("species", "cat")):
        at = creature_need_value(cat, need)
        # Which rung is a rule; the word for it is the player's. Both ladders
        # -- kept-topped-up and taught -- live in need_state_word.
        word = need_state_word(need, at)
        _p = format_announcement("status_need",
                                 label=need.get("label") or need.get("key"),
                                 state=word)
        if _p:
            parts.append(_p)
    # The player's own hours, not the creature's -- see cat_age_real_seconds.
    age = int(cat_age_real_seconds(cat))
    if age <= 0:
        _p = format_announcement("status_age_just_born")
    else:
        _p = format_announcement("status_age", age=format_duration_human(age))
    if _p:
        parts.append(_p)
    if not is_mature(cat):
        remaining = time_until_mature(cat)
        # Human-readable ("1 day 2 hours"), not "1560 minutes" -- avoids the
        # mental division that a dyscalculic reader shouldn't have to do.
        _p = format_announcement(
            "status_still_young",
            remaining=format_age_for_list(
                remaining, under_minute_label="under a minute"))
        if _p:
            parts.append(_p)
    elif is_too_old_to_breed(cat):
        _p = format_announcement("status_elder_retired")
        if _p:
            parts.append(_p)
    elif is_elder(cat):
        _p = format_announcement("status_elder")
        if _p:
            parts.append(_p)
    if is_beloved(cat):
        _p = format_announcement("status_beloved")
        if _p:
            parts.append(_p)
    return ("\n" + " ".join(parts)) if parts else ""


def format_duration(seconds):
    seconds = max(0, int(seconds))
    if seconds == 0:
        return "now"
    if seconds < 60:
        return f"{seconds} second{'s' if seconds != 1 else ''}"
    mins, secs = divmod(seconds, 60)
    if secs == 0:
        return f"{mins} minute{'s' if mins != 1 else ''}"
    return f"{mins}m {secs}s"


# Plain-language duration parsing for the settings dialog and room-type
# editor. Accepts forms like "1 hour", "30 min", "1h 30m", "an hour", etc.
# Digits only — word numbers like "one" / "two" are rejected with a friendly
# error so users get pointed at the digit form.
def _duration_units():
    """{word: seconds} from park_words/time_words.txt. How long an hour is
    stays a rule; what you CALL it is the player's."""
    try:
        import tff_vocab
        return tff_vocab.time_words(TEXT_DIR / "park_words")
    except Exception:
        import tff_vocab
        return {w: tff_vocab.UNIT_SECONDS[u]
                for w, u in tff_vocab.TIME_WORDS.items()}


def _duration_word_numbers():
    """The word-numbers we reject with a friendly "use digits" nudge -- taken
    from park_words/numbers.txt, so a player who teaches the game 'trois'
    gets the same helpful message for 'trois heures' as for 'three hours',
    instead of a puzzling parse error."""
    try:
        import tff_vocab
        return set(tff_vocab.number_words(TEXT_DIR / "park_words"))
    except Exception:
        import tff_vocab
        return set(tff_vocab.NUMBER_WORDS)


def parse_duration(text):
    """Parse a plain-language duration like '1 hour' or '1h 30m' into seconds.

    Treats 'a' / 'an' as 1 (so 'an hour' = 3600). Case-insensitive,
    whitespace-tolerant. Combined forms work: '1 hour 30 minutes', '1h30m'.

    Raises ValueError with a user-friendly message on bad input. Word
    numbers like 'one' or 'thirty' are explicitly rejected with a hint to
    use digits.
    """
    if text is None:
        raise ValueError("Please enter a duration like '1 hour' or '30 minutes'.")
    cleaned = text.strip().lower()
    if not cleaned:
        raise ValueError("Please enter a duration like '1 hour' or '30 minutes'.")

    # Catch word numbers up front so the error message points at the fix.
    tokens = re.findall(r"[a-z]+", cleaned)
    _word_numbers = _duration_word_numbers()
    for tok in tokens:
        if tok in _word_numbers:
            raise ValueError(
                f"'{tok}' isn't a digit. Use numbers, like '1 hour' "
                "instead of 'one hour'."
            )

    # Replace 'a'/'an' standalone with '1' so 'an hour' parses cleanly.
    normalized = re.sub(r"\b(?:a|an)\b", "1", cleaned)

    # Match every (number, unit) pair. Number is required; unit defaults
    # to seconds if the user just types a bare integer (so '60' = 60s).
    _units = _duration_units()
    pattern = re.compile(r"(\d+)\s*([a-z]*)")
    total = 0
    matched_any = False
    consumed = 0
    for m in pattern.finditer(normalized):
        n = int(m.group(1))
        unit = m.group(2)
        if unit == "":
            multiplier = 1  # bare integer = seconds
        elif unit in _units:
            multiplier = _units[unit]
        else:
            raise ValueError(
                f"'{unit}' isn't a unit I recognize. Try 'seconds', "
                "'minutes', 'hours', or 'days'."
            )
        total += n * multiplier
        matched_any = True
        consumed = m.end()

    if not matched_any:
        raise ValueError(
            f"'{text.strip()}' isn't a duration I can read. "
            "Try '1 hour' or '30 minutes'."
        )

    # Reject leftover gibberish after the last match (e.g., '1 hour banana').
    leftover = normalized[consumed:].strip()
    if leftover:
        raise ValueError(
            f"I read part of '{text.strip()}' but '{leftover}' didn't fit. "
            "Try '1 hour' or '1h 30m'."
        )

    return total


def format_duration_human(seconds):
    """Friendly version of a seconds count: '1 hour', '2 days', '1h 30m'.

    Used for helper text and round-tripping decay_seconds through the
    room-type editor. Differs from format_duration() in preferring whole
    larger units (1 hour vs 60 minutes) and supporting days.
    """
    seconds = max(0, int(seconds))
    if seconds == 0:
        return "0 seconds"
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    # The unit words are the player's -- time_words.txt has always said so in
    # its own header and only ever honoured the half you type.
    import tff_vocab          # lazily, the way the engine reaches it elsewhere
    try:
        labels = tff_vocab.time_labels(TEXT_DIR / "park_words")
    except Exception:
        labels = dict(tff_vocab.TIME_LABELS)

    def unit(n, name):
        one, many = labels.get(name, tff_vocab.TIME_LABELS[name])
        return f"{n} {one if n == 1 else many}"

    parts = []
    if days:
        parts.append(unit(days, "day"))
    if hours:
        parts.append(unit(hours, "hour"))
    if mins:
        parts.append(unit(mins, "minute"))
    if secs:
        parts.append(unit(secs, "second"))
    return " ".join(parts)


def format_age_for_list(seconds, under_minute_label="newborn"):
    """Coarser age format used on the cat list rows where the value
    updates every tick. format_duration_human shows seconds, which
    means a creature under a minute old rewrites its cell every
    second — NVDA gets interrupted on every update and can't read
    the row through. This bucket-rounds:

      - under 1 minute -> under_minute_label (default 'newborn')
      - 1-59 minutes   -> 'X minutes'
      - 1+ hours       -> 'X hours Y minutes' or just 'X hours' if mins=0
      - 1+ days        -> 'X days Y hours' or just 'X days' if hours=0

    The under_minute_label is overridable so the same formatter can be
    used for non-age durations. The village list's "In village for"
    column passes 'just arrived' instead of 'newborn' — 'newborn' is a
    life-stage word, wrong for a duration measurement.

    So the cell only flips on a real unit boundary (every 60 seconds
    at the worst, every hour after that, every day after that). The
    detail panel for a selected creature still uses
    format_duration_human for precision.
    """
    seconds = max(0, int(seconds))
    if seconds < 60:
        return under_minute_label
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    mins, _ = divmod(rem, 60)
    # The unit words are the player's, same as in format_duration_human. This
    # is the copy that matters most -- it is the one on every creature row.
    import tff_vocab
    try:
        _labels = tff_vocab.time_labels(TEXT_DIR / "park_words")
    except Exception:
        _labels = dict(tff_vocab.TIME_LABELS)

    def unit(n, name):
        one, many = _labels.get(name, tff_vocab.TIME_LABELS[name])
        return f"{n} {one if n == 1 else many}"

    if days:
        if hours:
            return "%s %s" % (unit(days, "day"), unit(hours, "hour"))
        return unit(days, "day")
    if hours:
        if mins:
            return "%s %s" % (unit(hours, "hour"), unit(mins, "minute"))
        return unit(hours, "hour")
    return unit(mins, "minute")


def join_names(names):
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f", and {names[-1]}"


# prompt_rename and RenameDialog live near the other UI dialogs further
# down — they need wx widgets, and grouping with the dialogs keeps the
# data-model section clean.


def pair_key(id_a, id_b):
    return "+".join(sorted([id_a, id_b]))


def can_pair(cat_a, cat_b):
    """True if these two creatures can become a breeding pair.

    Same species required, both must be mature, neither past breeding-age
    retirement, and they can't be siblings (same parent pair). We don't
    track multi-generation lineage in V1.
    """
    if cat_a.get("species") != cat_b.get("species"):
        return False
    if not is_mature(cat_a) or not is_mature(cat_b):
        return False
    if is_too_old_to_breed(cat_a) or is_too_old_to_breed(cat_b):
        return False
    pa = cat_a.get("parent_pair_id")
    pb = cat_b.get("parent_pair_id")
    if pa is None or pb is None:
        return True
    return pa != pb


# ----- Bonding: the clock belongs to the CREATURE, not to the couple -----
#
# The park used to keep a bonding timer for every couple who could
# theoretically form. A room of six kept nine of them; a room of 828 kept tens
# of thousands. A real park was carrying 96,156 -- 4.1 MB, well over half the
# save file -- and rebuilt that whole cross-product on every command and every
# heartbeat, which is where its lag came from.
#
# They all held the SAME number. Each couple's timer began when both halves
# became eligible and advanced by the same delta, so nine timers in a room of
# six were nine copies of "has it been half an hour yet", and the actual
# matchmaking happened at the end by list order -- not by anything the timers
# had distinguished. So this is not a redesign of courtship. There was no
# courtship in there to redesign, only one number written out n-squared times.
#
# Two player-visible glitches went with it, both consequences of rebuilding
# the timers per-room each tick rather than anything anyone chose:
#   * moving a creature to another room wiped its bonding progress -- and its
#     partner's too, since the clock belonged to the couple, not to either of
#     them;
#   * losing whoever you were waiting alongside sent you back to zero, however
#     long you'd already been waiting.
# A clock carried by the creature fixes both by construction: it travels with
# them, it survives the other one leaving, and it's gone when they are -- so
# none of the purge paths have to remember to prune it.
#
# (progress_friendships next door already works the sampled way; this brings
# bonding into line with it.)


def _bonding_seconds(cat):
    return float(cat.get("bonding_seconds", 0.0) or 0.0)


def _bonding_groups(room):
    """Split a room's unpaired-but-eligible creatures into
    {species: (males, females)}. Shared by the pairing pass and the "still
    bonding" message, so the two can't drift about who counts."""
    groups = {}
    for c in room.get("creatures", []):
        if c.get("pair_id") is not None:
            continue
        if not is_mature(c) or is_too_old_to_breed(c):
            continue
        males, females = groups.setdefault(c.get("species"), ([], []))
        (males if c.get("sex") == "M" else females).append(c)
    return groups


def _family_counts(cats):
    """{parent_pair_id: how many of these came from that litter}."""
    counts = {}
    for c in cats:
        key = c.get("parent_pair_id")
        counts[key] = counts.get(key, 0) + 1
    return counts


def _has_eligible_partner(cat, others, other_families):
    """True if `others` holds anyone `cat` could pair with, without scanning.

    The only bar between two mature, unretired, same-species creatures is
    being siblings, so "is there anybody for me" reduces to "are there more of
    them than there are of my own litter". Cheap on purpose: a park that has
    run for a long time grows rooms where nearly everyone is related, and a
    scan-per-creature-per-tick to conclude that nobody can pair is exactly the
    shape of cost this whole change exists to remove.
    """
    if not others:
        return False
    mine = cat.get("parent_pair_id")
    if mine is None:          # unknown parentage pairs with anyone
        return True
    return len(others) > other_families.get(mine, 0)


def _match_bonded(males, females):
    """Pair off longest-waiting first, skipping siblings. [(male, female)].

    Females are bucketed by litter and kept in a heap by how long they've
    waited, so a male can take the best one who isn't his sister without
    walking past all of them. Only one litter is ever excluded, so at most two
    buckets get inspected per male.
    """
    keys, lists, heads = [], [], []
    index_of = {}
    for f in sorted(females, key=lambda c: -_bonding_seconds(c)):
        key = f.get("parent_pair_id")
        if key not in index_of:
            index_of[key] = len(keys)
            keys.append(key)
            lists.append([])
            heads.append(0)
        lists[index_of[key]].append(f)
    heap = [(-_bonding_seconds(lst[0]), i) for i, lst in enumerate(lists)]
    heapq.heapify(heap)

    def _take(exclude):
        """Longest-waiting female left who isn't from litter `exclude`."""
        held, chosen = [], None
        while heap:
            entry = heapq.heappop(heap)
            i = entry[1]
            if exclude is not None and keys[i] == exclude:
                held.append(entry)
                continue
            chosen = lists[i][heads[i]]
            heads[i] += 1
            if heads[i] < len(lists[i]):
                heapq.heappush(heap, (-_bonding_seconds(lists[i][heads[i]]), i))
            break
        for entry in held:
            heapq.heappush(heap, entry)
        return chosen

    out = []
    for m in sorted(males, key=lambda c: -_bonding_seconds(c)):
        f = _take(m.get("parent_pair_id"))
        if f is not None:
            out.append((m, f))
    return out


def closest_bonding_pair(state, room_id):
    """Return (cat_a, cat_b, remaining_seconds) for the unpaired-but-eligible
    couple in `room_id` nearest to forming a pair, or None if there isn't one.

    A couple is ready when BOTH halves have waited out the bonding time, so
    what's left for them is measured from whichever has waited less. Mirrors
    the eligibility rules in progress_pairing, so the "still bonding" message
    names the couple the pairing pass would actually pick.
    """
    room = find_room(state, room_id)
    threshold = float(SETTINGS.get("pair_formation_seconds", 1800) or 1800)
    best = None  # (remaining, cat_a, cat_b)
    for males, females in _bonding_groups(room).values():
        if not males or not females:
            continue
        family = _family_counts(females)
        # Males longest-waiting first, so the first one with anybody available
        # is the nearest couple in this species -- no need to look past him.
        for m in sorted(males, key=lambda c: -_bonding_seconds(c)):
            if not _has_eligible_partner(m, females, family):
                continue
            match = _match_bonded([m], females)
            if not match:
                continue
            _, f = match[0]
            waited = min(_bonding_seconds(m), _bonding_seconds(f))
            remaining = max(0.0, threshold - waited)
            if best is None or remaining < best[0]:
                best = (remaining, m, f)
            break
    if best is None:
        return None
    remaining, cat_a, cat_b = best
    return (cat_a, cat_b, remaining)


def closest_growing_pair(state, room_id):
    """Return (cat_a, cat_b, remaining_seconds) for the unpaired same-
    species opposite-sex couple in `room_id` whose later-maturing half
    matures soonest, or None if no such couple exists.

    Mirrors the eligibility rules in can_pair except for the maturity
    check — by definition this is for couples too young to bond yet.
    Used to make the breed_still_growing message specific.
    """
    room = find_room(state, room_id)
    unpaired_m = [
        c for c in room["creatures"]
        if c.get("pair_id") is None and c["sex"] == "M"
        and not is_too_old_to_breed(c)
    ]
    unpaired_f = [
        c for c in room["creatures"]
        if c.get("pair_id") is None and c["sex"] == "F"
        and not is_too_old_to_breed(c)
    ]
    best = None
    for m in unpaired_m:
        for f in unpaired_f:
            if m.get("species") != f.get("species"):
                continue
            pa = m.get("parent_pair_id")
            pb = f.get("parent_pair_id")
            if pa is not None and pb is not None and pa == pb:
                continue
            remaining = max(time_until_mature(m), time_until_mature(f))
            if best is None or remaining < best[0]:
                best = (remaining, m, f)
    if best is None:
        return None
    remaining, cat_a, cat_b = best
    return (cat_a, cat_b, remaining)


def friends_of(cat):
    """The ids this creature counts as friends. Always a list; friendships are
    symmetric (both sides carry the other's id)."""
    f = cat.get("friends")
    return list(f) if isinstance(f, list) else []


def are_friends(a, b):
    return b.get("id") in friends_of(a)


def companions_present(cat, room):
    """Everyone in `room` this creature actually knows: their partner, their
    friends, their parents, their children, their siblings. This is what
    'company' means — the answer to "is there anyone here for me?" Family is
    included because it is genuinely someone, even before a friendship forms.
    Returns a list of creature dicts (never includes `cat` itself)."""
    if room is None:
        return []
    mine_pair = cat.get("pair_id")
    mine_parent = cat.get("parent_pair_id")
    friends = set(friends_of(cat))
    out = []
    for other in room.get("creatures", []):
        if other is cat or other.get("id") == cat.get("id"):
            continue
        oid = other.get("id")
        if oid in friends:
            out.append(other); continue
        # partner
        if mine_pair and other.get("pair_id") == mine_pair:
            out.append(other); continue
        # sibling (same parents)
        if mine_parent and other.get("parent_pair_id") == mine_parent:
            out.append(other); continue
        # parent of mine / child of mine
        if mine_parent and other.get("pair_id") == mine_parent:
            out.append(other); continue
        if cat.get("pair_id") and other.get("parent_pair_id") == cat.get("pair_id"):
            out.append(other); continue
    return out


def room_company_index(room):
    """The room grouped the way company is decided: who's here, which pairs
    are represented, and which parent-pairs. Built once for a room and asked
    many times -- see has_company."""
    ids, by_pair, by_parent = set(), {}, {}
    for other in (room or {}).get("creatures", []):
        oid = other.get("id")
        if oid:
            ids.add(oid)
        pair = other.get("pair_id")
        if pair:
            by_pair[pair] = by_pair.get(pair, 0) + 1
        parent = other.get("parent_pair_id")
        if parent:
            by_parent[parent] = by_parent.get(parent, 0) + 1
    return {"ids": ids, "pair": by_pair, "parent": by_parent}


def has_company(cat, room, index=None):
    """True when at least one creature they know is in the room with them.

    Same five relationships as companions_present, asked of a room-level index
    instead of by walking the room. The settling pass asks this for every
    creature in every room, so walking made it every-creature-times-every-
    creature: on a park with a 286-strong bin and a thousand glimmers in one
    glade it was two thirds of the cost of a plain 'look'. Pass `index` when
    asking about many creatures in the same room; leave it out for a one-off
    and it costs what the walk used to.

    The counts include `cat` itself, which is why the two "someone LIKE me"
    checks want more than one and the two "someone RELATED to me" checks want
    any at all -- a creature's own pair is never also its parents' pair.
    """
    if room is None:
        return False
    if index is None:
        index = room_company_index(room)
    my_id = cat.get("id")
    ids = index["ids"]
    for fid in friends_of(cat):
        if fid != my_id and fid in ids:
            return True
    by_pair, by_parent = index["pair"], index["parent"]
    mine_pair = cat.get("pair_id")
    mine_parent = cat.get("parent_pair_id")
    if mine_pair and by_pair.get(mine_pair, 0) > 1:
        return True                       # partner
    if mine_parent and by_parent.get(mine_parent, 0) > 1:
        return True                       # sibling
    if mine_parent and by_pair.get(mine_parent, 0) > 0:
        return True                       # a parent of mine
    if mine_pair and by_parent.get(mine_pair, 0) > 0:
        return True                       # a child of mine
    return False


def _befriend(a, b, limit):
    """Record a symmetric friendship, respecting the per-creature cap. Returns
    True if it was actually made."""
    fa, fb = friends_of(a), friends_of(b)
    if b.get("id") in fa or len(fa) >= limit or len(fb) >= limit:
        return False
    fa.append(b["id"]); fb.append(a["id"])
    a["friends"], b["friends"] = fa, fb
    return True


def progress_friendships(state, delta_seconds):
    """Grow friendships between creatures sharing a room.

    Deliberately unlike pairing: no sex rule, no maturity rule, no
    relatedness rule, and being partnered doesn't stop you. Anyone can befriend
    anyone they spend time with.

    SAMPLED rather than exhaustive — see friendship_samples_per_room. Every
    tick each room draws a few random hopefuls (creatures with room for another
    friend) and advances just those timers, so a 1000-creature room costs the
    same as a 10-creature one. Returns [(name_a, name_b, room_name), ...] for
    friendships formed this tick."""
    if delta_seconds <= 0:
        return []
    limit = max(0, int(SETTINGS.get("max_friends", 3) or 0))
    if limit <= 0:
        return []
    need = float(SETTINGS.get("friendship_formation_seconds", 5400) or 5400)
    samples = max(1, int(SETTINGS.get("friendship_samples_per_room", 12) or 12))
    progress = state.setdefault("friend_progress", {})
    formed = []
    seen_keys = set()

    for room in state.get("rooms", []):
        pool = [c for c in room.get("creatures", [])
                if len(friends_of(c)) < limit and c.get("id")]
        if len(pool) < 2:
            continue
        by_id = {c["id"]: c for c in pool}
        for _ in range(min(samples, len(pool))):
            a = random.choice(pool)
            b = random.choice(pool)
            if a is b or a["id"] == b["id"] or are_friends(a, b):
                continue
            key = pair_key(a["id"], b["id"])
            seen_keys.add(key)
            progress[key] = progress.get(key, 0.0) + delta_seconds
            if progress[key] >= need:
                # Re-read both from the room in case the cap filled this tick.
                ca, cb = by_id.get(a["id"]), by_id.get(b["id"])
                if ca is not None and cb is not None and _befriend(ca, cb, limit):
                    formed.append((ca.get("name", "?"), cb.get("name", "?"),
                                   room.get("name", "")))
                progress.pop(key, None)

    # Keep the save small: a half-grown friendship that stopped being sampled
    # (they moved apart, or one filled up) shouldn't linger forever.
    if len(progress) > 4000:
        for k in [k for k in progress if k not in seen_keys][:2000]:
            progress.pop(k, None)
    return formed


def progress_pairing(state, delta_seconds):
    """Advance every single's bonding clock and pair up whoever is ready.
    Returns [(male, female, room_name)] for the pairs formed this tick.

    A creature's clock runs while there's somebody in the room it could
    actually pair with, and holds where it is when there isn't. Holding rather
    than resetting is what lets it keep what it waited when it's moved, or when
    the one it was waiting alongside leaves; not running on while it's alone is
    what stops a long-lonely creature pairing the instant it meets anyone.

    Both halves must have waited out the bonding time -- the same bar as the
    couple-timers this replaced, where a couple's clock only started once both
    of them were eligible.
    """
    threshold = float(SETTINGS.get("pair_formation_seconds", 1800) or 1800)
    next_num = state.get("next_pair_num", 1)
    formed = []

    for room in state.get("rooms", []):
        for males, females in _bonding_groups(room).values():
            if not males or not females:
                continue
            male_families = _family_counts(males)
            female_families = _family_counts(females)
            for c in males:
                if _has_eligible_partner(c, females, female_families):
                    c["bonding_seconds"] = _bonding_seconds(c) + delta_seconds
            for c in females:
                if _has_eligible_partner(c, males, male_families):
                    c["bonding_seconds"] = _bonding_seconds(c) + delta_seconds

            ripe_m = [c for c in males if _bonding_seconds(c) >= threshold]
            ripe_f = [c for c in females if _bonding_seconds(c) >= threshold]
            if not ripe_m or not ripe_f:
                continue
            for cat_a, cat_b in _match_bonded(ripe_m, ripe_f):
                new_pid = f"p{next_num}"
                next_num += 1
                cat_a["pair_id"] = new_pid
                cat_b["pair_id"] = new_pid
                # The waiting is over; they don't carry it into the pairing.
                cat_a.pop("bonding_seconds", None)
                cat_b.pop("bonding_seconds", None)
                formed.append((cat_a, cat_b, room.get("name", "the room")))

    state["next_pair_num"] = next_num
    return formed


# ===== Player action cores =====
# Pure state-mutation cores for the player actions whose logic used to live
# tangled inside wx event handlers. The UI handlers now gather input from
# widgets, call these, and handle their own feedback (sound, announce,
# refresh); a headless driver (an AI player) calls them directly. Each
# returns enough for the caller to compose an announcement. None of them
# touch wx, sound, or the screen.


def rename_creature(state, cat_id, new_name):
    """Rename the creature with `cat_id` to `new_name`, wherever it lives (a
    room or the village). Returns the old name on success, or None if no
    creature has that id or the new name is blank.
    """
    new_name = (new_name or "").strip()
    if not new_name:
        return None
    cat = find_creature_by_id(state, cat_id)
    if cat is None:
        return None
    old_name = cat.get("name", "")
    cat["name"] = new_name
    return old_name


def add_villager(state, species_id, sex, now=None):
    """Create one newborn villager of `species_id`/`sex` and append it to the
    village. Matches the seed paths: age 0, with mature_at set from the
    species' breeding age so it grows up on the normal timeline. Returns the
    new creature dict, or None if the species isn't loaded.
    """
    if species_id not in SPECIES_DATA:
        return None
    if now is None:
        now = time.time()
    spec = SPECIES_DATA.get(species_id, {}).get("spec", {})
    breeding_age = float(spec.get("breeding_age_seconds", 0) or 0)
    villager = new_creature(species_id, sex, age_seconds=0.0,
                            avoid=taken_names(state))
    villager["pair_id"] = None
    villager["moved_to_village_at"] = now
    if breeding_age > 0:
        villager["mature_at"] = now + breeding_age * lifecycle_pace()
    state.setdefault("village", []).append(villager)
    return villager


def set_auto_breeding(state, on):
    """Persist the auto-breeding choice on the save. Returns the new bool.
    The engine's offline catch-up reads this value off `state`; the UI keeps
    its own menu-label mirror.
    """
    value = bool(on)
    state["auto_breeding"] = value
    return value


# --- per-room auto-breeding ------------------------------------------- #
#
# One park-wide switch is the wrong grain, because species aren't. Mice fill
# a room faster than you can build slots for them; something slower can sit
# at two pairs for days. With a single switch your only options are "the mice
# overrun everything" or "nothing grows at all", and the price of the first
# is paid in materials -- twenty minutes of digging to build enough slots for
# a population that grew while you weren't asking it to.
#
# So a room may carry its own answer. Absent means "follow the park", which is
# what every existing save has, so nothing changes for anyone who hasn't asked
# for it.

def room_auto_breeding(state, room):
    """Whether THIS room breeds on its own. The room's own setting wins when
    it has one; otherwise the park-wide setting applies."""
    own = (room or {}).get("auto_breeding")
    if own is None:
        return bool(state.get("auto_breeding", False))
    return bool(own)


def set_room_auto_breeding(state, room, on):
    """Give one room its own answer, or hand it back to the park.

    `on` True/False sets the room's own setting; None clears it so the room
    follows the park again. Returns the effective value afterwards.
    """
    if room is None:
        return bool(state.get("auto_breeding", False))
    if on is None:
        room.pop("auto_breeding", None)
    else:
        room["auto_breeding"] = bool(on)
    return room_auto_breeding(state, room)


def rooms_overriding_auto_breeding(state):
    """(room, effective_bool) for every room that has been given its own
    answer -- what the status readout has to name, because a switch you can't
    read is a switch that lies to you."""
    out = []
    for room in state.get("rooms", []) or []:
        if room.get("auto_breeding") is not None:
            out.append((room, bool(room["auto_breeding"])))
    return out


def any_auto_breeding(state):
    """True when the park or any single room breeds on its own. The gate for
    whether the catch-up pass has any work at all -- a park switched off can
    still have one room that was switched on."""
    if state.get("auto_breeding", False):
        return True
    return any(r.get("auto_breeding") for r in (state.get("rooms") or []))


def apply_settings(state, new_settings):
    """Write a dict of {setting_key: value} to the live SETTINGS shelf (in
    place -- it's shared across modules) and persist each on the save.
    Returns the list of keys applied. The caller is responsible for parsing
    / clamping the values before handing them over.
    """
    applied = []
    for key, value in new_settings.items():
        SETTINGS[key] = value
        state.setdefault("settings", {})[key] = value
        applied.append(key)
    return applied


def plan_room_retype(state, room_id, new_name=None, new_type=None,
                     allowed_species=None):
    """Work out what changing a room's name / type / allowed-species would do,
    WITHOUT mutating anything. Returns a plan dict whose "status" is one of:

      "no_room"            -- room_id matches no room
      "no_change"          -- nothing differs from the current room
      "no_allowed_species" -- the new type allows species but none were ticked
      "ok"                 -- the change is valid; the rest of the dict holds
                              name_changed / type_changed / allowed_changed
                              flags, old_name / new_name / old_type / new_type,
                              target_type, effective_allowed, and relocations.

    `relocations` is a list of (cat, target_room_or_None, reason) for the
    creatures that would no longer fit -- target None means the village, and
    `reason` is a find_room_for_species placement code. apply_room_retype
    consumes the plan. Computing it changes nothing, so the UI can show the
    plan and ask for confirmation first.
    """
    room = find_room(state, room_id)
    if room is None:
        return {"status": "no_room"}
    old_name = room["name"]
    old_type = room.get("type", "indoor")
    old_allowed = list(room.get("allowed_species") or [])
    name_changed = bool(new_name) and new_name != old_name
    type_changed = bool(new_type) and new_type != old_type
    # When the TYPE is changing and no explicit allowed_species list came in,
    # default to the new type's full compat set. Otherwise the plan starts
    # with old_allowed (species allowed under the OLD type), the effective
    # intersection with target_compat is often empty, and the "no allowed
    # species" refusal fires for a plain 'convert Indoor 3 to aviary' where
    # the room is empty and nobody could plausibly disagree with letting
    # aviary-compatible species live there. Log had 'convert indoor 3 to
    # aviary' refused with "would leave it with no species allowed" on a
    # room that had zero creatures. Explicit allowed_species=[] still fires
    # the refusal below (that's a UI unchecking every box, which IS the case
    # the check exists for).
    if type_changed and allowed_species is None:
        new_allowed = list(room_type_compatible_species(new_type))
    else:
        new_allowed = (list(allowed_species)
                       if allowed_species is not None else old_allowed)
    allowed_changed = set(new_allowed) != set(old_allowed)
    if not name_changed and not type_changed and not allowed_changed:
        return {"status": "no_change"}

    target_type = new_type if type_changed else old_type
    target_compat = room_type_compatible_species(target_type)
    effective_allowed = [s for s in new_allowed if s in target_compat]
    if not effective_allowed and target_compat:
        return {"status": "no_allowed_species"}

    incompatible = [
        c for c in room["creatures"]
        if c.get("species") not in effective_allowed
    ]
    relocations = []
    if incompatible:
        # Plan with simulated occupancy so several same-species evictees
        # don't all get assigned to one single-slot fallback room. Skip the
        # source room -- we're evicting from it.
        other_rooms = [r for r in state["rooms"] if r["id"] != room_id]
        sim_used = {r["id"]: len(r["creatures"]) for r in other_rooms}
        for cat in incompatible:
            target, reason = find_room_for_species(
                other_rooms, cat.get("species", "cat"),
                primary_room_id=None, sim_used=sim_used,
            )
            if target is not None:
                sim_used[target["id"]] += 1
            relocations.append((cat, target, reason))

    return {
        "status": "ok",
        "name_changed": name_changed,
        "type_changed": type_changed,
        "allowed_changed": allowed_changed,
        "old_name": old_name,
        "new_name": new_name,
        "old_type": old_type,
        "new_type": target_type,
        "target_type": target_type,
        "effective_allowed": effective_allowed,
        "relocations": relocations,
    }


def apply_room_retype(state, room_id, plan):
    """Execute a plan from plan_room_retype: relocate the incompatible
    creatures, then apply the name / type / allowed-species changes. Returns
    the list of moved creature names (empty if none moved). Safe no-op if the
    room vanished or the plan isn't "ok". Mutates state.
    """
    room = find_room(state, room_id)
    if room is None or plan.get("status") != "ok":
        return []
    moved_names = []
    for cat, target, _reason in plan.get("relocations", []):
        if target is not None:
            move_creature_to_room(state, room_id, target["id"], cat["id"])
        else:
            move_creature_to_village(state, room_id, cat["id"])
        moved_names.append(cat["name"])
    if plan["name_changed"]:
        room["name"] = plan["new_name"]
    if plan["type_changed"]:
        target_type_spec = ROOM_TYPES.get(plan["new_type"], {})
        room["type"] = plan["new_type"]
        room["meters"] = {m["key"]: 1.0
                          for m in target_type_spec.get("meters", [])}
        room["meter_last_refilled"] = {}
    room["allowed_species"] = plan["effective_allowed"]
    return moved_names


# ===== Park / inventory / room building =====

def reset_digs_if_new_day(state):
    today = date.today().isoformat()
    if state.get("last_dig_date") != today:
        state["last_dig_date"] = today
        state["digs_used_today"] = 0


def soonest_due_seconds(state):
    """Seconds until the FIRST expecting pair is due, or None if none are.

    The park survey has always said "going to have babies soon" with no number,
    on a line shown every single `look`. The number was right there in the
    expecting records' due_at all along. 0 means due now (the next tick places
    them), which reads as "any moment" rather than as an error.
    """
    now = time.time()
    best = None
    for rec in state.get("expecting") or []:
        if not isinstance(rec, dict):
            continue
        due = rec.get("due_at")
        if due is None:
            continue
        left = max(0.0, float(due) - now)
        if best is None or left < best:
            best = left
    return best


def soonest_pair_ready_seconds(state, room_id):
    """Seconds until the first resting pair in `room_id` can breed again, or
    None when no pair is on cooldown.

    "they'll be ready to try again after their cooldown" told the player there
    was a wait and named neither its length nor its end. The table it needs is
    state['last_breed_per_pair'], read the same way attempt_breed reads it, so
    the answer can never disagree with what the breeding pass will actually do.
    """
    room = find_room(state, room_id)
    if not room:
        return None
    now = time.time()
    table = state.get("last_breed_per_pair", {}) or {}
    best = None
    seen = set()
    for c in room.get("creatures") or []:
        pid = c.get("pair_id")
        if pid is None or pid in seen:
            continue
        seen.add(pid)
        last = table.get(pid)
        if last is None:
            continue
        # SPECIES_DATA[id] is the WRAPPER; the numbers live under its "spec".
        # Reading the wrapper gave an empty spec and therefore a default
        # cooldown, so `left` came out non-positive, this returned None, and the
        # caller quietly fell back to the very message being replaced -- exactly
        # the two-implementations-disagreeing failure the comment above claimed
        # to avoid. Both real call sites (attempt_breed, attempt_breed_all) do
        # `.get(sid, {}).get("spec", {})`; so does this now.
        spec = SPECIES_DATA.get(c.get("species"), {}).get("spec", {})
        left = species_breed_cooldown_seconds(spec) - (now - float(last))
        if left <= 0:
            continue                      # this pair is ready; not a wait
        if best is None or left < best:
            best = left
    return best


def get_dig_outcome_table():
    """Build the dig outcome probability table from current SETTINGS, normalized."""
    raw = [
        ("nothing", SETTINGS["dig_chance_nothing"]),
        ("common", SETTINGS["dig_chance_common"]),
        ("uncommon", SETTINGS["dig_chance_uncommon"]),
        ("object", SETTINGS["dig_chance_object"]),
        ("treasure", SETTINGS["dig_chance_treasure"]),
    ]
    total = sum(max(0.0, w) for _, w in raw)
    if total <= 0:
        return [("nothing", 1.0)]
    return [(cat, max(0.0, w) / total) for cat, w in raw]


def digs_remaining(state):
    reset_digs_if_new_day(state)
    # 0 (or any non-positive value) means no daily limit. Return None as the
    # "unlimited" sentinel so callers render it as such rather than a number.
    if SETTINGS.get("digs_per_day", 0) <= 0:
        return None
    return max(0, SETTINGS["digs_per_day"] - state.get("digs_used_today", 0))


def do_dig(state):
    """Run a single dig. Returns an event dict describing the outcome.

    {kind: 'no_digs_left'}
    {kind: 'nothing'}
    {kind: 'item', tier: 'common'|'uncommon', name: str}
    {kind: 'object'|'treasure', name: str, description: str}
    """
    reset_digs_if_new_day(state)
    per_day = SETTINGS.get("digs_per_day", 0)
    # per_day <= 0 means unlimited: never run out.
    if per_day > 0 and state.get("digs_used_today", 0) >= per_day:
        return {"kind": "no_digs_left"}
    state["digs_used_today"] = state.get("digs_used_today", 0) + 1
    inventory = state.setdefault("inventory", {})
    inventory.setdefault("common", {})
    inventory.setdefault("uncommon", {})
    inventory.setdefault("objects", {})
    inventory.setdefault("treasures", {})

    roll = random.random()
    cumulative = 0.0
    chosen = "nothing"
    for category, weight in get_dig_outcome_table():
        cumulative += weight
        if roll < cumulative:
            chosen = category
            break

    if chosen == "common" and ITEMS_COMMON:
        name = random.choice(ITEMS_COMMON)
        inventory["common"][name] = inventory["common"].get(name, 0) + 1
        return {"kind": "item", "tier": "common", "name": name}

    if chosen == "uncommon" and ITEMS_UNCOMMON:
        name = random.choice(ITEMS_UNCOMMON)
        inventory["uncommon"][name] = inventory["uncommon"].get(name, 0) + 1
        return {"kind": "item", "tier": "uncommon", "name": name}

    def _stack_collectible(section_key, entry):
        section = inventory.setdefault(section_key, {})
        slot = section.setdefault(
            entry["name"],
            {"count": 0, "description": entry.get("description", "")},
        )
        slot["count"] += 1
        # Refresh description in case the modder updated it; takes the
        # newest non-empty version.
        if entry.get("description"):
            slot["description"] = entry["description"]

    if chosen == "object" and OBJECTS:
        entry = random.choice(OBJECTS)
        _stack_collectible("objects", entry)
        return {"kind": "object", "name": entry["name"], "description": entry["description"]}

    if chosen == "treasure" and TREASURES:
        entry = random.choice(TREASURES)
        _stack_collectible("treasures", entry)
        return {"kind": "treasure", "name": entry["name"], "description": entry["description"]}

    return {"kind": "nothing"}


# ----- bonds: what a creature is to a particular keeper ------------------ #
# One number was doing two different jobs. "Has anyone tended this one lately?"
# should ebb -- it's about the present. "Am I someone to you?" should never ebb
# -- it's history. `affection` behaved like the first (empty in six hours) while
# being WORDED like the second ("beloved" / "lonely"), which is why a park you
# left overnight greeted you with a wall of neglect.
#
# So they're separate now:
#   affection  -- CARE. Shared by every keeper, ebbs, drives breeding. Upkeep,
#                 like a water bowl. Not an emotion.
#   bonds      -- the RELATIONSHIP, per keeper, PERMANENT. Only ever goes up.
#                 Built by giving, by tending, by time. Nothing you love ever
#                 un-loves you, and a kin who visited once has met that creature
#                 forever.
#
# Shown as words, never a percentage: a number invites completion, a word
# invites noticing.
# The thresholds are a RULE and stay in code. The KEYS below are stable
# identifiers, not the words anyone reads -- the words come from
# park_words/how_close.txt, so "beloved" can become "adored", or French, without
# touching this. Compare against a key with bond_tier(); print bond_word().
BOND_TIERS = (
    (0.90, "beloved"),
    (0.55, "connected"),
    (0.20, "warming"),
    (0.02, "met"),
)
BOND_STRANGER = "stranger"

# What each kind of moment is worth. Giving is the big one -- it's a deliberate
# act with a thing you went and found, and it's remembered forever.
BOND_PER_GIFT = 0.25
BOND_PER_CARE = 0.04


def bonds_of(cat):
    b = cat.get("bonds")
    return dict(b) if isinstance(b, dict) else {}


def bond_with(cat, keeper):
    """How much this creature knows `keeper`, 0..1. An unnamed keeper (solo
    play with no name passed) uses one shared slot, so nothing is lost."""
    return float(bonds_of(cat).get(_bond_key(keeper), 0.0))


def _bond_key(keeper):
    return (keeper or "").strip().lower() or "_you"


def bond_tier(value):
    """The stable KEY for a bond value ('beloved', 'stranger', ...). Use this
    for comparisons; it never changes when the player rewords the labels."""
    return ladder_rung("bonds", value)


def bond_word(value):
    """The tier WORD for a bond value -- what the player actually hears. Words,
    never numbers. Comes from park_words/how_close.txt, so it's theirs to
    reword or translate."""
    key = bond_tier(value)
    try:
        import tff_vocab
        return tff_vocab.closeness_words(TEXT_DIR / "park_words").get(key, key)
    except Exception:
        return key


def raise_bond(cat, keeper, amount):
    """Deepen a keeper's bond with this creature. Monotonic on purpose: there is
    no path in the game that lowers a bond, so being away can never undo one."""
    if amount <= 0:
        return bond_with(cat, keeper)
    bonds = cat.setdefault("bonds", {})
    key = _bond_key(keeper)
    bonds[key] = min(1.0, float(bonds.get(key, 0.0)) + float(amount))
    return bonds[key]


def memorial_entry(cat, now, reason=None, room=None):
    """The permanent record of someone who left for the wild.

    It used to keep a name, a species and an age -- so the moment a creature
    left, they fell out of the family tree entirely and the park could never
    say who they had been to anyone. A creature who was loved and then left is
    exactly the one worth remembering properly, so the record now carries who
    they belonged to: the gifts they were given (and who gave them), the
    keepers who had a bond with them, and who they were close to at the end.

    This is where loss belongs in a cozy game -- earned by having loved them,
    not inflicted for being asleep."""
    entry = {
        "name": cat.get("name", "?"),
        "species": cat.get("species", "cat"),
        "left_at": now,
        "age_seconds_at_leaving": cat_age_seconds(cat),
    }
    if reason:
        entry["reason"] = reason
    gifts = gifts_of(cat)
    if gifts:
        entry["gifts"] = [{"item": g.get("item", ""), "from": g.get("from", "")}
                          for g in gifts]
    bonds = {k: v for k, v in bonds_of(cat).items() if v > 0}
    if bonds:
        entry["bonds"] = bonds
    if room is not None:
        near = [c.get("name", "?") for c in companions_present(cat, room)]
        if near:
            entry["close_to"] = near[:6]
    return entry


def sanctuary_entry(cat, now, room=None):
    """The permanent record of someone who found a home in the village.

    Deliberately NOT memorial_entry with a different reason: that record is
    shaped for loss ("left_at", "age at leaving") and this isn't a loss --
    the creature is still here, safe, retired to the one place built for
    exactly this. Reusing the loss-shaped record for an arrival would read
    wrong even with different words wrapped around it. This is its own
    small record, added 2026-09-02 after the arrival itself turned out to
    be computed and then silently thrown away -- not written down anywhere,
    not just unannounced.
    """
    entry = {
        "name": cat.get("name", "?"),
        "species": cat.get("species", "cat"),
        "arrived_at": now,
    }
    if room is not None:
        near = [c.get("name", "?") for c in companions_present(cat, room)]
        if near:
            entry["close_to"] = near[:6]
    return entry


# ----- giving things to creatures ---------------------------------------- #
# The objects and treasures dug out of the park -- a scratching post, a felt
# mouse, a woven friendship bracelet -- were stacking up in the inventory and
# doing nothing at all; only the plain materials were ever spent, on building
# rooms. Every one of them is obviously a thing you'd give an animal, so now
# you can. A gift is PERMANENT: it doesn't decay, it belongs to that creature,
# and it remembers who it came from. That's the point -- it's the opposite of a
# meter draining overnight.

# ----- a thing in your pocket is still a thing ---------------------------- #
# Added 2026-09-07. Sage, correcting a question that had been put to them as a
# design choice and was really a mistake:
#
#     "you can turn lazer pointers on in your pockets, and play with them, and
#      plus, some stuff can be carried and some can't, or some stuff can be
#      carried a little and some can only be carried not at all so being in a
#      place doesn't stop nothin. you can hide a lazer pointer in your pocket
#      just fine and have it still be on."
#
# The pockets were a bare count, so "a carried thing cannot have a state" got
# mistaken for a fact about the world when it was a fact about a dict. Being
# somewhere does not stop anything.
#
# The fix is not a second storage shape for carried things. It is the rule a
# stack always meant and nobody had written down: **things stack while they
# are IDENTICAL.** Six pebbles are interchangeable and a count is exactly
# right for them. The moment one is different from its neighbours -- it is on,
# it is brass -- it stops being interchangeable and stands on its own.
#
# So a slot holds both: `count` for the plain ones, and `ones` for the ones
# that have become themselves. A slot with no `ones` is byte-identical in the
# save to what every park already has, and a thing whose last state is cleared
# goes back in the pile (see settle_carried) rather than leaving a permanent
# singleton behind that reads as a different object forever.


def _slot_parts(slot):
    """(count, description, ones) for one inventory slot, in any of the three
    shapes a park on disk can have it: a bare int, a plain stack, or a stack
    with individuals. Never returns the live `ones` list."""
    if isinstance(slot, dict):
        try:
            count = int(slot.get("count", 0) or 0)
        except (TypeError, ValueError):
            count = 0
        ones = slot.get("ones")
        ones = list(ones) if isinstance(ones, list) else []
        return count, str(slot.get("description", "") or ""), ones
    try:
        return int(slot or 0), "", []
    except (TypeError, ValueError):
        return 0, "", []


def _carried_key(state, name):
    """(section, the name as STORED) for a giftable thing you are carrying, or
    (None, None). Matched case-insensitively, because these names arrive from
    typed lines and the stored key is the park's own spelling."""
    inv = (state.get("inventory") or {})
    want = " ".join((name or "").split()).lower()
    for section in ("objects", "treasures"):
        for got in (inv.get(section) or {}):
            if got.lower() == want:
                return section, got
    return None, None


def _carried_slot(state, name):
    """(section, slot) for a giftable thing you are carrying, or (None, None)."""
    section, key = _carried_key(state, name)
    if section is None:
        return None, None
    return section, state["inventory"][section][key]


def carried_things(state, name):
    """The individual ones you are carrying of `name` -- the ones that have
    become themselves. Always a list, empty when they are all alike."""
    _section, slot = _carried_slot(state, name)
    if slot is None:
        return []
    return _slot_parts(slot)[2]


def carried_total(state, name):
    """How many of `name` you have altogether: the plain ones in the pile plus
    the ones that have become themselves. The number a person means."""
    _section, slot = _carried_slot(state, name)
    if slot is None:
        return 0
    count, _desc, ones = _slot_parts(slot)
    return count + len(ones)


def individuate_carried(state, name, now=None):
    """Take one of `name` out of the pile and let it be itself.

    Returns (record, None) -- the same record shape a placed thing has, so
    set_thing_state works on it unchanged -- or (None, reason). This is what
    `turn on the laser pointer` will need: you cannot turn on a count.

    Takes from the plain pile first, and hands back an existing individual
    rather than making a second one when the pile is empty -- asking twice
    must not turn one pointer into two.
    """
    section, key = _carried_key(state, name)
    if section is None:
        return None, "no_such_item"
    slot = state["inventory"][section][key]
    if not isinstance(slot, dict):
        # A legacy bare-int slot. Grow it into a stack in place, so the rest of
        # this function has somewhere to put an individual.
        slot = {"count": _slot_parts(slot)[0], "description": ""}
        state["inventory"][section][key] = slot
    count, desc, ones = _slot_parts(slot)
    if count <= 0 and not ones:
        return None, "none_left"
    if count <= 0:
        return slot["ones"][0], None
    slot["count"] = count - 1
    rec = _placed_record(key, desc, "", now)
    slot.setdefault("ones", []).append(rec)
    return rec, None


def restack_carried(state, name, thing):
    """Put one individual back in the pile, if it has stopped being different.

    The inverse of individuate_carried and the other half of the rule: a
    pointer you turned on and off again is an ordinary pointer, and leaving it
    a permanent singleton would make it read as a different object forever.
    Returns True when it was merged back.
    """
    if thing_state(thing):
        return False                      # still different from its neighbours
    _section, slot = _carried_slot(state, name)
    if not isinstance(slot, dict):
        return False
    ones = slot.get("ones")
    if not isinstance(ones, list) or thing not in ones:
        return False
    ones.remove(thing)
    slot["count"] = _slot_parts(slot)[0] + 1
    if not ones:
        slot.pop("ones", None)
    return True


def settle_carried(state):
    """Put every carried thing that has stopped being different back in its
    pile. Returns how many were merged.

    The rule applied everywhere at once rather than relying on each caller to
    remember it. Cheap: it only touches slots that actually have individuals.
    """
    merged = 0
    inv = (state.get("inventory") or {})
    for section in ("objects", "treasures"):
        for _name, slot in (inv.get(section) or {}).items():
            if not isinstance(slot, dict):
                continue
            ones = slot.get("ones")
            if not isinstance(ones, list) or not ones:
                continue
            plain = [t for t in ones if not thing_state(t)]
            if not plain:
                continue
            for t in plain:
                ones.remove(t)
            slot["count"] = _slot_parts(slot)[0] + len(plain)
            merged += len(plain)
            if not ones:
                slot.pop("ones", None)
    return merged


def giftable_items(state):
    """Every giftable thing in the inventory, as {name: (count, description)}.
    Objects and treasures only: the raw materials (sticks, moss) are what rooms
    are built from, and handing a creature a pebble isn't a gift.

    The count is everything you have of that name -- the plain ones in the pile
    AND the ones that have become themselves. Counting only the pile would mean
    turning your last pointer on made it vanish from your pockets."""
    inv = state.get("inventory", {}) or {}
    out = {}
    for section in ("objects", "treasures"):
        for name, slot in (inv.get(section) or {}).items():
            count, desc, ones = _slot_parts(slot)
            total = count + len(ones)
            if total > 0:
                if not desc:
                    desc = next((str(o.get("description", "") or "")
                                 for o in ones if o.get("description")), "")
                out[name] = (total, desc)
    return out


def a_giftable_kind(name):
    """The park's own name for a giftable thing called `name`, or "".

    Whether a shell is A THING IN THIS PARK, asked separately from whether you
    have one. Those are two different questions and the park could only ask
    the second, which is why `give_none_left` -- "You've no {thing} left to
    give." -- had been registered, documented and wired to a branch that
    nothing could reach: `giftable_items` drops a stack the moment it hits
    zero, so the last shell you gave away came back as *no such thing*, under
    a list of the twenty-two things you did not ask about.

    Deliberately reads the item POOLS (objects.txt / treasures.txt), not your
    history. The park does not need to remember that you once had a shell for
    "you've none left" to be both true and the kinder sentence -- and making
    it remember would have meant changing what three separate places do when
    a count reaches zero, which is a bigger and more surprising change than
    the reply is worth.
    """
    want = " ".join((name or "").split()).lower()
    if not want:
        return ""
    for pool in (OBJECTS, TREASURES):
        for entry in pool:
            got = (entry or {}).get("name", "")
            if got.lower() == want:
                return got
    return ""


def gifts_of(cat):
    """The gifts this creature has been given, oldest first. Always a list."""
    g = cat.get("gifts")
    return list(g) if isinstance(g, list) else []


def _take_one_from_inventory(state, item_name):
    """Take one `item_name` out of the pockets. Returns
    (key, description, section, None) or (None, None, None, reason).

    The half that give_item and keep_item had written out twice. `reason` is a
    short machine-readable string ('no_such_item' / 'none_left') the caller
    turns into words, so every sentence stays in the text layer.
    """
    stock = giftable_items(state)
    key = None
    for name in stock:
        if name.lower() == (item_name or "").strip().lower():
            key = name
            break
    if key is None:
        return None, None, None, "no_such_item", {}
    count, desc = stock[key]
    if count <= 0:
        return None, None, None, "none_left", {}
    inv = state.setdefault("inventory", {})
    came_from = ""
    carried_state = {}
    for section in ("objects", "treasures"):
        slot = (inv.get(section) or {}).get(key)
        if slot is None:
            continue
        came_from = section
        if isinstance(slot, dict):
            plain = _slot_parts(slot)[0]
            if plain > 0:
                slot["count"] = plain - 1
            else:
                # Every one you have has become itself, so one of THOSE is
                # what leaves -- and it takes what it is with it. Giving
                # someone a pointer that is on should hand them a pointer
                # that is on, not a fresh one that has forgotten.
                ones = slot.get("ones") or []
                if ones:
                    leaving = ones.pop(0)
                    carried_state = thing_state(leaving)
                    if not ones:
                        slot.pop("ones", None)
        else:
            inv[section][key] = max(0, int(slot or 0) - 1)
        break
    return key, desc, came_from, None, carried_state


def _placed_record(key, description, keeper, now, section=""):
    """The record a thing becomes once it is somewhere that is not your
    pockets. ONE shape for both halves, because a gift on a creature and a
    thing kept in a room were two near-identical records written out twice --
    the same "special case instead of one general rule" this project keeps
    undoing, one floor down from the object engine that will read them.

    A record has no `state` until something sets one (see set_thing_state).
    Stamping an empty dict on every gift ever given would grow every save on
    disk to say nothing.
    """
    rec = {"item": key, "from": (keeper or "").strip(),
           "at": float(now if now is not None else time.time()),
           "description": description}
    if section:
        rec["section"] = section
    return rec


def give_item(state, item_name, cat, keeper="", now=None):
    """Give one `item_name` from the inventory to `cat`.

    Returns (gift_dict, None) on success, or (None, reason) where reason is a
    short machine-readable string ('no_such_item' / 'none_left') the caller
    turns into words. Decrements the stack; records the gift on the creature
    with who gave it, so the park can always say where it came from."""
    key, desc, _section, err, was = _take_one_from_inventory(state, item_name)
    if err:
        return None, err
    gift = _placed_record(key, desc, keeper, now)
    if was:
        gift["state"] = dict(was)
    cat.setdefault("gifts", []).append(gift)
    # A gift is the strongest thing you can do for a bond, and unlike care it
    # never fades: they know it came from you, and they always will.
    raise_bond(cat, keeper, BOND_PER_GIFT)
    return gift, None


# ----- a room can KEEP a thing ------------------------------------------ #
# Added 2026-09-01. The first brick under the keeper's own description of what
# rooms should become:
#
#     "It was to build them from the ability to keep things, to use them to
#      decorate things, to, eventually, build objects. Right now, rooms are
#      concepts. There's huge levels of abstraction between this is a room and
#      this is a *space*."
#
# docs/design/rooms-that-are-places.md locates the gap precisely: materials
# already go IN to a room (a build recipe, an expand) and dissolve into an
# integer. The park has digging, materials, recipes and spending, and **no
# memory of what you made.** So the first brick is not decoration and not
# description -- it is somewhere for a thing to be that is not your pockets.
#
# Deliberately the SAME shape as give_item above: take one from the inventory,
# append a record with who put it there and when. A creature has always been
# able to hold something you gave it; a room could not. That asymmetry was the
# whole blocker, and it was one line wide.
#
# What this does NOT do, on purpose: a kept thing has no mechanical effect. It
# does not add slots, meet a need, or change any number. Whether an object
# should DO something is an open question in that design note and it is the
# keeper's to answer, not a maintainer's to quietly decide by implementing it.


def things_in(room):
    """The things kept in this room, oldest first. Always a list."""
    t = room.get("things")
    return list(t) if isinstance(t, list) else []


def keep_item(state, item_name, room, keeper="", now=None,
              relation="", holder="", as_typed=""):
    """Put one `item_name` from the inventory into `room`.

    Returns (thing_dict, None), or (None, reason) with reason one of
    'no_such_item' / 'none_left' -- a short machine-readable string the caller
    turns into words, so every sentence stays in the text layer.

    The section the item came from is recorded on the thing, so `unkeep_item`
    can put it back where it belongs rather than guessing."""
    key, desc, came_from, err, was = _take_one_from_inventory(state, item_name)
    if err:
        return None, err
    thing = _placed_record(key, desc, keeper, now, section=came_from)
    if was:
        thing["state"] = dict(was)
    # WHERE it is, if anywhere in particular. `relation` is one of the small
    # closed set the game reasons about; `holder` is the thing it is on/in/
    # under. `as_typed` is what the player actually wrote -- "slightly behind
    # and to the left of the basket" -- kept whole and said back whole, and
    # NEVER interpreted. See docs/design/placing-things.md: the moment anything
    # tries to reason about "slightly", that design has failed.
    if relation and holder:
        thing["relation"] = relation
        thing["holder"] = holder
        if as_typed:
            thing["as_typed"] = as_typed
    room.setdefault("things", []).append(thing)
    return thing, None


# ----- what a thing IS, as opposed to where it is ------------------------- #
# Added 2026-09-06, the second brick under `files all the way down`. Sage's
# own example, and the shape the whole idea rests on:
#
#     "Play with cinders with laser pointer (and friends) when the pointer's
#      not on gets, 'Looks like you haven't turned it on.' The turning it on
#      condition isn't in code. It's in its file. So, eventually, is the fact
#      that you can upgrade it to <arbitrary type> for <however many things
#      you dig in the park for>, which changes its conditions to <whatever>.
#      Files. Files all the way down."
#
# `docs/design/what-kind-of-thing-is-it.md` located the gap precisely: the park
# had four ways for an item to exist and **not one of them could hold a state**,
# so a pointer that is on had nowhere to be on. The proof-of-concept's five
# words (has, set, clear, is, change) had no floor to stand on.
#
# This is that floor, and it is deliberately small. One dict on a placed
# record. A bare flag is a name set to True (`set on` -> {"on": True}); a
# named value is the same dict with something other than True in it
# (`change type to brass` -> {"type": "brass"}), which is what the upgrade
# half of Sage's example needs and is the same shape, not a second mechanism.
#
# **A state means nothing on its own, on purpose.** Nothing in the engine reads
# these; no state adds a slot, meets a need or moves any number. What a state
# DOES is for the object files to say, and whether an object should change
# anything at all is an open question that belongs to the keeper -- see the
# design note. Building the floor is not the same as answering it.
#
# Only PLACED things can have one. An item in your pockets is a bare count in
# `state["inventory"]`, not a record, so there is nowhere to put it and no way
# to tell one of three pebbles from another. That is the honest consequence of
# the storage shape and it is written down as an open question rather than
# papered over: a thing may have to be put down somewhere before it can be
# turned on.


def placed_things(subject):
    """Every thing that is ON this subject, oldest first. Always a list.

    A creature carries gifts; a room keeps things. They are the same record in
    the same shape now, so this is the one call that reads either -- the same
    favour `measures_on` does for the numbers, and for the same reason: a
    condition in a file must not have to know which kind of subject it has.
    """
    if not isinstance(subject, dict):
        return []
    if subject.get("species") is not None:
        return gifts_of(subject)
    return things_in(subject)


def thing_state(thing):
    """What this thing IS, as a plain dict. Empty when it has never been set.

    A copy, so a caller reading a state cannot quietly rewrite one. Use
    set_thing_state / clear_thing_state to change it.
    """
    at = (thing or {}).get("state")
    return dict(at) if isinstance(at, dict) else {}


def thing_is(thing, name):
    """True when `name` is set on this thing to anything truthy.

    The reading half of `has` / `is`. A bare flag reads as True; a named value
    reads as True as well, because "the pointer has a type" and "the pointer is
    on" are the same question asked of the same dict.
    """
    return bool(thing_state(thing).get(str(name).strip().lower()))


def thing_value(thing, name, default=""):
    """What `name` is set TO on this thing -- 'brass', or True for a bare
    flag, or `default` when it is not set at all."""
    at = thing_state(thing).get(str(name).strip().lower())
    return default if at is None else at


def set_thing_state(thing, name, value=True):
    """Set `name` on this thing. The `set` and `change` of the five words.

    Mutates the record in place and returns it, so a caller that already has
    the thing does not have to go and find it again. An empty name is ignored
    rather than storing a state nobody could ever ask about.
    """
    key = str(name).strip().lower()
    if not key or thing is None:
        return thing
    thing.setdefault("state", {})[key] = value
    return thing


def clear_thing_state(thing, name):
    """Unset `name` on this thing. The `clear` of the five words.

    Drops the whole `state` dict once the last one goes, so a thing that has
    been turned on and off again is byte-identical in the save to one that
    never was -- a record that accumulates empty scaffolding is how a save
    file grows to say nothing.
    """
    key = str(name).strip().lower()
    at = (thing or {}).get("state")
    if not isinstance(at, dict) or key not in at:
        return thing
    at.pop(key, None)
    if not at:
        thing.pop("state", None)
    return thing


def spot_taken_by(room, relation, holder):
    """What is already occupying `relation` on `holder`, if it is full.

    Returns a list of item names filling that spot when it has no room left,
    or [] when there IS room. Only the relations in PLACEABLE_ON are ever
    limited -- beside/behind/in front of need no surface and are always free,
    which is what stops putting a thing down from ever hard-failing.
    """
    rel = (relation or "").strip().lower()
    if not rel:
        return []
    limit = affordances_of(holder).get(rel, 1)
    if limit <= 0:
        limit = 1
    there = things_on(room, holder, rel)
    return there if len(there) >= limit else []


def things_on(room, holder, relation):
    """The item names sitting in `relation` to `holder`, in this room."""
    rel = (relation or "").strip().lower()
    return [t.get("item", "") for t in things_in(room)
            if (t.get("relation") or "").lower() == rel
            and (t.get("holder") or "").lower() == (holder or "").lower()]


def free_spots(room, holder, relations):
    """Which of `relations` still have room on `holder`, in order.

    `relations` comes from the keeper's own relations.txt, so what the park
    offers when a spot is full is a list they wrote, not a list in the code.
    """
    out = []
    for rel in relations:
        if not spot_taken_by(room, rel, holder):
            out.append(rel)
    return out


def unkeep_item(state, item_name, room):
    """Take one `item_name` back out of `room` and into the inventory.

    The other half of keep_item, and it exists because CLAUDE.md requires add
    and remove to be symmetric: a room you can put things into and never take
    them out of is a trap, not a place.

    Returns (thing_dict, None) or (None, 'not_in_room')."""
    kept = things_in(room)
    hit = None
    for thing in kept:
        if thing.get("item", "").lower() == (item_name or "").strip().lower():
            hit = thing
            break
    if hit is None:
        return None, "not_in_room"
    room["things"] = [t for t in kept if t is not hit]
    section = hit.get("section") or "objects"
    inv = state.setdefault("inventory", {})
    bucket = inv.setdefault(section, {})
    slot = bucket.get(hit["item"])
    if not isinstance(slot, dict):
        slot = {"count": _slot_parts(slot)[0] if slot is not None else 0,
                "description": hit.get("description", "")}
        bucket[hit["item"]] = slot
    if thing_state(hit):
        # It is still itself, so it goes back in your pocket still itself --
        # a pointer you picked up off the shelf is the pointer that was on.
        # The record travels whole rather than dissolving into the pile, which
        # is the same rule in the other direction (see settle_carried).
        back = _placed_record(hit["item"], hit.get("description", ""), "",
                              hit.get("at"))
        back["state"] = thing_state(hit)
        slot.setdefault("ones", []).append(back)
    else:
        slot["count"] = _slot_parts(slot)[0] + 1
    return hit, None


def _migrate_collectibles(raw):
    """Coerce an objects/treasures inventory section to the dict-of-stacks
    shape: ``{name: {"count": N, "description": "..."}}``. Tolerant of:

    - missing / None     → returns empty dict
    - already-a-dict     → trusts the values; ensures count + description
                           are present
    - legacy list[{name, description, ...}]
                         → groups by name and counts entries

    Returns a fresh dict so the caller can `inventory["objects"] = ...`
    without aliasing concerns.
    """
    if raw is None:
        return {}
    if isinstance(raw, dict):
        out = {}
        for name, entry in raw.items():
            if not isinstance(entry, dict):
                continue
            count = max(0, int(entry.get("count", 0)))
            # The ones that have become themselves -- a pointer that is on --
            # are carried through, and they COUNT. This function rebuilds every
            # slot from scratch on the way in, so anything not named here is
            # dropped in silence: before 2026-09-07 that would have meant a
            # thing you turned on was gone by morning, which is worse than
            # never having been able to turn it on.
            ones = entry.get("ones")
            ones = [o for o in ones if isinstance(o, dict)] if isinstance(ones, list) else []
            if count == 0 and not ones:
                continue
            slot = {
                "count": count,
                "description": str(entry.get("description", "")),
            }
            if ones:
                slot["ones"] = ones
            out[name] = slot
        return out
    if isinstance(raw, list):
        out = {}
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name")
            if not name:
                continue
            slot = out.setdefault(
                name,
                {"count": 0, "description": entry.get("description", "")},
            )
            slot["count"] += 1
            # If the first occurrence had no description but a later one
            # does, take the later one — better than nothing.
            if not slot["description"] and entry.get("description"):
                slot["description"] = entry["description"]
        return out
    return {}


def total_collectible_count(section):
    """Sum the counts across a stacked inventory section. Tolerant of the
    legacy list shape for safety, though normalisation should have
    converted it to the dict shape on state load.
    """
    if isinstance(section, dict):
        return sum(int(e.get("count", 0)) for e in section.values())
    if isinstance(section, list):
        return len(section)
    return 0


def total_common_items(state):
    return sum(state.get("inventory", {}).get("common", {}).values())


def find_item_tier(state, item_name):
    """Return ('common'|'uncommon', count) for the given item, or (None, 0)."""
    inv = state.get("inventory", {})
    if item_name in inv.get("common", {}):
        return "common", inv["common"][item_name]
    if item_name in inv.get("uncommon", {}):
        return "uncommon", inv["uncommon"][item_name]
    return None, 0


def get_room_recipe(type_spec):
    """Return the build recipe dict, falling back to default_cost as a generic
    pile of common items if the type still uses the older flat-cost format.
    """
    recipe = type_spec.get("build_recipe")
    if recipe:
        return dict(recipe)
    cost = type_spec.get("default_cost")
    if cost:
        # Legacy fallback: any common items totalling `cost`. Rendered to
        # the user as a special pseudo-recipe key 'common items'.
        return {"_any_common": int(cost)}
    return {}


def get_treasure_cost(type_spec):
    """How many treasures (any kind) this room type costs to build, beyond
    its build_recipe items. 0 = none required (the common case). The
    player picks which treasure to spend at build time.
    """
    if not type_spec:
        return 0
    try:
        return max(0, int(type_spec.get("treasure_cost", 0) or 0))
    except (TypeError, ValueError):
        return 0


def list_treasures(state):
    """Return [(name, count, description), ...] for every treasure the
    player owns (count > 0). Stable ordering by name so UIs can render
    a consistent picker.
    """
    treasures = (state.get("inventory") or {}).get("treasures") or {}
    out = []
    for name in sorted(treasures.keys()):
        info = treasures[name]
        if isinstance(info, dict):
            count = int(info.get("count", 0) or 0)
            desc = str(info.get("description", "") or "")
        else:
            count = int(info or 0)
            desc = ""
        if count > 0:
            out.append((name, count, desc))
    return out


def total_treasures(state):
    return sum(c for _, c, _ in list_treasures(state))


def recipe_shortfall(state, recipe, type_spec=None):
    """Returns a dict of {item: missing_count} for items the recipe needs but
    the player doesn't have enough of. Empty dict means recipe is affordable.

    If `type_spec` is given AND it has a non-zero `treasure_cost`, the
    return dict will include a pseudo-key `_treasure` with the missing
    treasure count when the player is short. Existing callers without a
    type_spec keep the old behaviour (recipe-only check, no treasure).
    """
    missing = {}
    for item_name, needed in recipe.items():
        if item_name == "_any_common":
            available = total_common_items(state)
            if available < needed:
                missing[item_name] = needed - available
            continue
        _, available = find_item_tier(state, item_name)
        if available < needed:
            missing[item_name] = needed - available
    cost = get_treasure_cost(type_spec)
    if cost > 0:
        have = total_treasures(state)
        if have < cost:
            missing["_treasure"] = cost - have
    return missing


def deduct_recipe(state, recipe):
    """Spend the recipe from inventory.

    Returns dict {name: taken_count} on success, or None if any item is short.
    Names with a leading underscore are pseudo-keys (e.g., '_any_common'
    means 'this many common items, any kind').
    """
    if recipe_shortfall(state, recipe):
        return None
    taken = {}
    inv = state.get("inventory", {})
    for item_name, needed in recipe.items():
        if item_name == "_any_common":
            common = inv.setdefault("common", {})
            remaining = needed
            for name, _ in sorted(common.items(), key=lambda kv: -kv[1]):
                if remaining == 0:
                    break
                take = min(common[name], remaining)
                taken[name] = taken.get(name, 0) + take
                remaining -= take
            for name in list(common.keys()):
                if name in taken:
                    common[name] -= taken[name]
                    if common[name] == 0:
                        del common[name]
            continue
        tier, _ = find_item_tier(state, item_name)
        if tier:
            inv[tier][item_name] -= needed
            if inv[tier][item_name] == 0:
                del inv[tier][item_name]
        taken[item_name] = needed
    return taken


def _irregular_plurals():
    """The awkward plurals, from park_words/plurals.txt (mtime-cached).

    Used to be a hardcoded table here whose docstring said "modders can extend
    the irregular table" -- meaning: open the .py file. It's a plain-text list
    now, like every other word the game says out loud."""
    try:
        import tff_vocab
        return tff_vocab.plural_words(TEXT_DIR / "park_words")
    except Exception:
        import tff_vocab
        return dict(tff_vocab.IRREGULAR_PLURALS)


def _joining_little_words():
    """The little words that JOIN one thing to another -- from
    park_words/little_words.txt, the same list the parser steps over.

    Read from the file rather than hard-coded here so a park playing in
    another language gets the head-noun rule below for free: turn the English
    ones off, put your own in, and 'cloche sur une ficelle' pluralises its head
    exactly like 'bell on a string' does. A copy in Python would be one more
    list nobody can reach, which is the thing this project keeps having to undo.
    """
    try:
        import tff_vocab
        return set(tff_vocab.little_words(TEXT_DIR / "park_words"))
    except Exception:                       # pragma: no cover
        import tff_vocab
        return set(tff_vocab.LEADING_NOISE)


def pluralize(word, count):
    """Best-effort English pluralization for item names.

    Handles the player's irregular list (park_words/plurals.txt) plus the
    s/sh/ch/y endings; everything else gets a plain "+s".
    """
    if count == 1 or not word:
        return word
    low = word.lower()
    _irr = _irregular_plurals()
    if low in _irr:
        return _irr[low]
    # A name of several words whose LAST word is already plural is already
    # saying "more than one" -- "bundle of letters" became "bundle of
    # letterses". Single words are left exactly as they were, so "glass" still
    # becomes "glasses"; it is only the phrase case that was wrong. The
    # player's own plurals.txt is checked above and still overrides either way.
    if " " in low.strip() and low.rstrip().endswith("s"):
        return word
    parts = word.split()
    if len(parts) > 1:
        # A name joined by a little word pluralises its HEAD, not its tail:
        # "3 bell on a strings" was in the dig report for months. The head is
        # everything before the first joining word, and it goes back through
        # this function so an irregular head still works ("leaf on a branch"
        # -> "leaves on a branch"). Only from position 1 on, so a name that
        # opens with one of these keeps its shape.
        littles = _joining_little_words()
        for i in range(1, len(parts)):
            if parts[i].lower() in littles:
                return "%s %s" % (pluralize(" ".join(parts[:i]), count),
                                  " ".join(parts[i:]))
        # No joining word, so the last word is the head -- and the player's
        # own plurals.txt should get a say in it. It couldn't: the lookup
        # above only ever tried the WHOLE name, so `mouse = mice` (the very
        # example printed in that file's own header) did nothing for "toy
        # mouse", and the dig report said "3 toy mouses".
        tail = _irr.get(parts[-1].lower())
        if tail:
            return " ".join(parts[:-1] + [tail])
    if low.endswith(("s", "sh", "ch", "x", "z")):
        return word + "es"
    if low.endswith("y") and (len(word) < 2 or word[-2].lower() not in "aeiou"):
        return word[:-1] + "ies"
    return word + "s"


def format_recipe(recipe, type_spec=None):
    """Pretty-print a recipe for status text. Empty recipe -> 'free'.
    When a `type_spec` with a `treasure_cost` is given, appends "+ N
    treasure(s)" so the player sees the full build cost in one line.
    """
    parts = []
    for name, count in recipe.items():
        if name == "_any_common":
            parts.append(f"{count} {pluralize('common item', count)}")
        else:
            parts.append(f"{count} {pluralize(name, count)}")
    cost = get_treasure_cost(type_spec)
    if cost > 0:
        parts.append(f"{cost} {pluralize('treasure', cost)}")
    if not parts:
        return "free"
    return ", ".join(parts)


def format_shortfall(missing):
    if not missing:
        return "have all"
    parts = []
    for name, count in missing.items():
        if name == "_any_common":
            parts.append(f"{count} more {pluralize('common item', count)}")
        elif name == "_treasure":
            parts.append(f"{count} more {pluralize('treasure', count)}")
        else:
            parts.append(f"{count} more {pluralize(name, count)}")
    return "need " + ", ".join(parts)


def build_new_room(state, room_type_id, room_name, starter_species_id=None,
                   add_starters=True, allowed_species=None, treasure_name=None):
    """Spend the type's recipe from inventory and add a new room of that type.

    `starter_species_id` picks which compatible species to seed the room with
    (when a type has multiple). Falls back to the first compatible species.
    If `add_starters` is True (default) and the chosen species has
    starter_pairs > 0, the room is auto-populated. Pass False for an empty
    room.

    `allowed_species` (optional) lets the caller narrow the room's
    allowed-species list to a subset of `room_type_compatible_species`
    (the species whose specs claim this room type). Items in the
    supplied list that aren't compatible are silently dropped; an
    empty result falls back to the full compatible list (so a footgun
    mis-narrowing can't lock the room down). Pass None to default to
    the type's full compat list.

    `treasure_name` is required when the type has a non-zero treasure_cost
    (the Glade does). The named treasure is consumed before the rest of
    the recipe; if it doesn't exist or the player has none, the build
    fails before any inventory is spent.

    Returns (room_dict, taken_items) on success; (None, None) if the type
    doesn't exist or the player can't afford the recipe.
    """
    type_spec = ROOM_TYPES.get(room_type_id)
    if type_spec is None:
        return None, None
    treasure_needed = get_treasure_cost(type_spec)
    recipe = get_room_recipe(type_spec)
    # Affordability check FIRST — including the treasure availability —
    # so a partial-success state where items are spent but the treasure
    # is missing can't happen.
    if recipe_shortfall(state, recipe, type_spec=type_spec):
        return None, None
    if treasure_needed > 0:
        if not treasure_name:
            return None, None
        # Consume the named treasure first. If the named treasure isn't
        # present (race / stale picker), fail before spending the rest.
        consumed = consume_treasure(state, treasure_name)
        if consumed is None:
            return None, None
    taken = deduct_recipe(state, recipe)
    if taken is None:
        # Shouldn't happen given the shortfall check above, but if it
        # somehow does and we already consumed a treasure, we won't
        # rollback — this is a defensive return that mirrors prior
        # behaviour rather than risking a worse half-state.
        return None, None
    if treasure_needed > 0 and treasure_name:
        # Surface the spent treasure in the taken dict so the caller's
        # announcement reads "Used: ..., 1 cozy basket (treasure)."
        taken[f"{treasure_name} (treasure)"] = treasure_needed
    next_num = state.get("next_room_num", len(state.get("rooms", [])) + 1)
    meters = {m["key"]: 1.0 for m in type_spec.get("meters", [])}
    compatible = room_type_compatible_species(room_type_id)
    default_slots = type_spec.get("default_slots", 4)

    if allowed_species is not None:
        narrowed = [s for s in allowed_species if s in compatible]
        allowed = narrowed if narrowed else list(compatible)
    else:
        allowed = list(compatible)

    creatures = []
    if starter_species_id and starter_species_id in allowed:
        species_id = starter_species_id
    elif allowed:
        species_id = allowed[0]
    else:
        species_id = compatible[0] if compatible else None
    if add_starters and species_id and species_id in SPECIES_DATA:
        spec = SPECIES_DATA[species_id]["spec"]
        starter_pairs = spec.get("starter_pairs", 0)
        if starter_pairs > 0:
            next_pair = state.get("next_pair_num", 1)
            for _ in range(starter_pairs):
                pair_id = f"p{next_pair}"
                next_pair += 1
                creatures.append(new_creature(species_id, "F", pair_id=pair_id))
                creatures.append(new_creature(species_id, "M", pair_id=pair_id))
            state["next_pair_num"] = next_pair
            # Make sure the default slot count fits the starters comfortably.
            default_slots = max(default_slots, len(creatures))

    room = {
        "id": f"room_{next_num}",
        "name": room_name or f"{type_spec.get('name', 'Room')} {next_num}",
        "type": room_type_id,
        "slot_count": default_slots,
        "allowed_species": allowed,
        "meters": meters,
        "meter_last_refilled": {},
        "creatures": creatures,
    }
    state["rooms"].append(room)
    state["next_room_num"] = next_num + 1
    return room, taken


