"""tff_vocab.py -- the words layer for TFF's text parser.

Every kind of player-typed word (room-type words today; verbs, joining words and
the rest as the parser rebuild lands) belongs in an editable file under
park_words/, seeded once from a code default and file-is-truth thereafter -- so
a new word-class is a data change, not new Python. This module is the ONE uniform
place that seeds, reads, and resolves those files.

Dependency-light on purpose: it imports nothing from the project (no cycle with
tff_play / tff_species_author, both of which use it). Callers pass the park_words
directory in -- the same shape tff_announcements.load_announcements takes the
text dir. See docs/design/every-word-in-a-file.md (the resume ledger lives there).
"""

import re
from pathlib import Path

# A file line 'word = off' (any of these on the right) REMOVES a built-in
# mapping, so a modder can turn off a shipped word that collides with a room
# name -- 'yard = off' when a room is called 'the front yard'. Removal is what
# makes the built-ins truly editable, not merely extendable.
OFF_TARGETS = frozenset(("off", "-", "none", "remove", "delete", "x", "no"))

# The twin of OFF_TARGETS, for dials that are simply on or off (sound cues) and
# for a dial measured in time that is switched off by being set to nothing
# (the park speaking on its own). These were written inline, twice, the day
# switching those on arrived -- player vocabulary in code, which is the one
# thing this file exists to stop.
ON_TARGETS = frozenset(("on", "yes", "yeah", "back on", "resume", "again"))


def _on_words_seed():
    lines = [
        "# The words that mean 'switch this on'.",
        "#",
        "# Used where a dial is simply on or off:",
        "#",
        "#   change sound cues to on",
        "#   change how often the park says something to on",
        "#",
        "# Any of these does the same job, so use whichever reads best. Add your",
        "# own, or turn one off with a word from turning_off.txt:",
        "#",
        "#   aye              (add your own)",
        "#   again = off      (stop 'again' meaning on)",
        "#",
        "# THE ONE RULE, same as its twin: you cannot remove the last one. If a",
        "# change here would leave no way of switching anything on, the game",
        "# keeps the words it ships with instead.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    lines += sorted(ON_TARGETS)
    lines += ["#", "# --- Your own go below ---", "#   e.g.   aye", ""]
    return "\n".join(lines)


BESIDE_TARGETS = frozenset(("here", "default", "beside the park",
                            "beside my park", "next to the park"))


def _beside_words_seed():
    lines = [
        "# The words that mean 'keep the copies beside the park'.",
        "#",
        "# Used for the one dial that holds a place rather than a number:",
        "#",
        "#   change where to keep the copies",
        "#   > here",
        "#",
        "# Any of these does the same job. Add your own, or turn one off with",
        "# a word from turning_off.txt:",
        "#",
        "#   at home          (add your own)",
        "#   here = off       (stop 'here' meaning beside the park)",
        "#",
        "# THE ONE RULE, same as the others: you cannot remove the last one. A",
        "# change that would leave no way of saying 'put them back beside the",
        "# park' keeps the words the game ships with instead.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    lines += sorted(BESIDE_TARGETS)
    lines += ["#", "# --- Your own go below ---", "#   e.g.   at home", ""]
    return chr(10).join(lines)


_BESIDE_WORDS_CACHE = {"key": None, "data": None}


def beside_words(vocab_dir, seed=True):
    """The words meaning "beside the park", merged with
    park_words/beside_the_park.txt.

    The same shape as on_words, and here for the same reason: these are words
    a person TYPES, and dev/vocab_surfacing_smoke.py caught them sitting in a
    tuple inside tff_play_settings where nobody could translate or reword
    them. A list of English in code is a list only English speakers have.
    """
    words = set(BESIDE_TARGETS)
    path = Path(vocab_dir) / "beside_the_park.txt"
    if seed:
        seed_file(path, _beside_words_seed())
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        key = (str(path), None)
    if _BESIDE_WORDS_CACHE["key"] == key and _BESIDE_WORDS_CACHE["data"] is not None:
        return _BESIDE_WORDS_CACHE["data"]
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        out = frozenset(words)
        _BESIDE_WORDS_CACHE["key"], _BESIDE_WORDS_CACHE["data"] = key, out
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            w, t = line.split("=", 1)
            w, t = w.strip().lower(), t.strip().lower()
            if w and t in OFF_TARGETS:
                words.discard(w)
            elif w:
                words.add(w)
        else:
            words.add(line.lower())
    out = frozenset(words or BESIDE_TARGETS)
    _BESIDE_WORDS_CACHE["key"], _BESIDE_WORDS_CACHE["data"] = key, out
    return out


_ON_WORDS_CACHE = {"key": None, "data": None}

# --------------------------------------------------------------------------
# What 'mute' can quiet. Three separate kinds of noise share a shared park's
# ears, and one switch for all of them is no switch at all: you end up closing
# the whole thing to make it stop.
# ONE table. A fourth kind of noise is a row here and nothing else: the words
# that reach it, how it is switched, and the name it is listed under all come
# from this, including the sentence a bare 'mute' answers with. Nothing that
# lists the choices is written out by hand, so a new row cannot leave a message
# quietly claiming there are three.
#
#   kind "onoff" -- 1 is heard, 0 is quiet
#   kind "clock" -- an interval in seconds, 0 means never (so: quiet)
MUTABLE = {
    "sounds_on": {
        "kind": "onoff",
        "name": "the sounds",
        "words": ("sounds", "sound", "chimes", "cues", "sound cues", "noises"),
    },
    "ambient_interval_seconds": {
        "kind": "clock",
        "name": "the ambient observations",
        "words": ("ambient", "ambience", "observations", "the park",
                  "ambient announcements", "announcements",
                  "ambient sounds", "ambient moments"),
    },
    "others_announced": {
        "kind": "onoff",
        "name": "what other keepers do",
        "words": ("others", "the others", "other keepers", "keepers", "kins",
                  "everyone else"),
    },
}

def _name_forms(name):
    """The printed NAME of a kind of noise, in the forms somebody would type it.

    A word file has to work both ways. Every message that offers the choice
    prints these names -- "I can quiet the sounds, the ambient observations, or
    what other keepers do" -- and then the park refused the very words it had
    just said: `mute the ambient observations` came back "not 'ambient
    observations'". Reading a menu aloud back at it is the most ordinary thing
    a person can do."""
    low = (name or "").strip().lower()
    forms = {low}
    for lead in ("the ", "what ", "a "):
        if low.startswith(lead):
            forms.add(low[len(lead):])
    return {f for f in forms if f}


MUTE_TARGETS = {w: key for key, spec in MUTABLE.items()
                for w in tuple(spec["words"]) + tuple(_name_forms(spec["name"]))}


def mutable_names():
    """The kinds of noise, in the order they are declared -- for any message
    that offers the choice, so no sentence has to know how many there are."""
    return [spec["name"] for spec in MUTABLE.values()]

_MUTE_WORDS_CACHE = {"key": None, "data": None}


def _mute_targets_seed():
    L = [
        "# What 'mute' and 'unmute' can quiet.",
        "#",
        "# Each line is:   your word = which kind of noise",
        "#",
        "# There are three kinds, and they are deliberately separate:",
        "#   sounds_on                -- the chimes",
        "#   ambient_interval_seconds -- the park saying things on its own",
        "#   others_announced         -- what other keepers are doing",
        "#",
        "#   chimes = sounds_on           (add your own word)",
        "#   hush = off                   (stop a word meaning one)",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    for w in sorted(MUTE_TARGETS):
        L.append("%s = %s" % (w, MUTE_TARGETS[w]))
    L += ["#", "# --- Your own go below ---", ""]
    return "\n".join(L)


def mute_targets(vocab_dir, seed=True):
    """{what you can say: which dial it quiets}."""
    path = Path(vocab_dir) / "mute_targets.txt"
    if seed:
        seed_file(path, _mute_targets_seed())
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        key = (str(path), None)
    if _MUTE_WORDS_CACHE["key"] == key and _MUTE_WORDS_CACHE["data"] is not None:
        return _MUTE_WORDS_CACHE["data"]
    merged = dict(MUTE_TARGETS)
    overrides, removed = parse_map_file(path)
    for w, t in overrides.items():
        merged[w] = t
    for w in removed:
        merged.pop(w, None)
    _MUTE_WORDS_CACHE["key"], _MUTE_WORDS_CACHE["data"] = key, merged
    return merged



def on_words(vocab_dir, seed=True):
    """The words meaning "switch this on", merged with park_words/turning_on.txt."""
    words = set(ON_TARGETS)
    path = Path(vocab_dir) / "turning_on.txt"
    if seed:
        seed_file(path, _on_words_seed())
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        key = (str(path), None)
    if _ON_WORDS_CACHE["key"] == key and _ON_WORDS_CACHE["data"] is not None:
        return _ON_WORDS_CACHE["data"]
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        out = frozenset(words)
        _ON_WORDS_CACHE["key"], _ON_WORDS_CACHE["data"] = key, out
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            w, t = line.split("=", 1)
            w, t = w.strip().lower(), t.strip().lower()
            if w and t in OFF_TARGETS:
                words.discard(w)
            elif w:
                words.add(w)
        else:
            words.add(line.lower())
    out = frozenset(words or ON_TARGETS)
    _ON_WORDS_CACHE["key"], _ON_WORDS_CACHE["data"] = key, out
    return out



def _off_words_seed():
    lines = [
        "# The words that mean 'take this one away'.",
        "#",
        "# Everywhere else in these files you can remove a word the game ships",
        "# with by writing:",
        "#",
        "#   yard = off",
        "#",
        "# This file is the list of words allowed on the right-hand side. Any",
        "# of them does the same job, so you can use whichever reads best:",
        "#",
        "#   yard = none      yard = remove      yard = -",
        "#",
        "# You can change this list too -- add your own word, or turn one of",
        "# these off using another one:",
        "#",
        "#   weg             (add your own)",
        "#   off = none      (stop 'off' meaning off, using 'none' to do it)",
        "#",
        "# THE ONE RULE: you cannot remove the last one. If a change here would",
        "# leave no way of turning anything off, the game keeps the words it",
        "# ships with instead -- otherwise you would have locked the door and",
        "# posted the key through it.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    lines += sorted(OFF_TARGETS)
    lines += ["#", "# --- Your own go below ---", "#   e.g.   weg", ""]
    return "\n".join(lines)


_OFF_WORDS_CACHE = {"key": None, "data": None}


def off_words(vocab_dir, seed=True):
    """The words that mean "remove this entry", merged with the editable
    park_words/turning_off.txt.

    Parsed here by hand rather than through _merged_set, for two reasons. It
    would be circular -- _merged_set asks THIS function what a removal looks
    like -- and the bootstrap has to be answerable: a line in this file is
    read using the words the game ships with, so 'off = none' can be
    understood before we know whether 'off' still counts.

    Never returns empty. Emptying it would remove the only way to remove
    anything, from every word file at once, with no way back except an editor
    -- the one edit a person cannot undo from inside the game.
    """
    words = set(OFF_TARGETS)
    path = Path(vocab_dir) / "turning_off.txt"
    if seed:
        seed_file(path, _off_words_seed())
    # Cached on (path, modified time). Every other word file asks this
    # function what a removal looks like, so without a cache one read of one
    # file became two -- which showed up as a timing failure on a path that
    # touches 900 creatures, not as anything a person would have called a bug.
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        key = (str(path), None)
    if _OFF_WORDS_CACHE["key"] == key and _OFF_WORDS_CACHE["data"] is not None:
        return _OFF_WORDS_CACHE["data"]
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        out = frozenset(words)
        _OFF_WORDS_CACHE["key"], _OFF_WORDS_CACHE["data"] = key, out
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            w, t = line.split("=", 1)
            w, t = w.strip().lower(), t.strip().lower()
            # The SHIPPED words decide what a removal looks like here.
            if w and t in OFF_TARGETS:
                words.discard(w)
            elif w:
                words.add(w)
        else:
            words.add(line.lower())
    out = frozenset(words or OFF_TARGETS)
    _OFF_WORDS_CACHE["key"], _OFF_WORDS_CACHE["data"] = key, out
    return out


def _off_set(path):
    """The live off-words for the file at `path` (its folder's word files).
    Seeding is off: whoever is reading a word file has already seeded."""
    try:
        return off_words(Path(path).parent, seed=False)
    except Exception:
        return OFF_TARGETS


# --------------------------------------------------------------------------
# Room-type ("kind") words: a friendly word -> a room-type id. These SEED
# park_words/room_types.txt as real, editable lines; the file wins thereafter.
# This dict is the first-run seed and the fallback when the file can't be read.
# (Was hard-coded as tff_species_author._ROOM_TYPE_SYNONYMS -- single-sourced
# here now, so making a room type and editing its words share one home.)
KIND_WORDS = {
    "indoor": "indoor", "indoors": "indoor", "inside": "indoor",
    "house": "indoor", "home": "indoor", "cozy": "indoor", "cosy": "indoor",
    "outdoor": "outdoor", "outdoors": "outdoor", "outside": "outdoor",
    "yard": "outdoor", "garden": "outdoor", "field": "outdoor",
    "aviary": "aviary", "cage": "aviary", "birds": "aviary",
    "bird": "aviary", "flying": "aviary", "fly": "aviary", "perch": "aviary",
    "aquatic": "aquatic", "water": "aquatic", "tank": "aquatic",
    "aquarium": "aquatic", "sea": "aquatic", "ocean": "aquatic",
    "swim": "aquatic", "pond": "aquatic",
    "glade": "glade", "forest": "glade", "woods": "glade", "wood": "glade",
    "meadow": "glade", "wild": "glade", "grove": "glade",
}


def _strip_articles(key):
    return re.sub(r"^(?:the|a|an|some)\s+", "", (key or "").strip().lower()).strip()


# Set by the text layer to tff_engine.top_up_text_file. Left None here so this
# module keeps its no-dependencies rule -- it owns the WORDS, not the file
# housekeeping. While it's None, seeding behaves exactly as it always did.
TOP_UP = None
_TOPPED_UP = set()


def forget_top_ups():
    """Let every file be offered shipped additions again -- called on reload."""
    _TOPPED_UP.clear()


def seed_file(path, content):
    """Write `content` to `path` only if it doesn't exist yet, then (once per
    run, if a top-up hook is set) offer an existing file any word the game has
    started shipping since it was written.

    Best-effort: a seed or top-up failure never breaks a turn (callers fall
    back to the code defaults)."""
    try:
        p = Path(path)
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
    except OSError:
        return
    if TOP_UP is None:
        return
    key = str(path)
    if key in _TOPPED_UP:
        return
    _TOPPED_UP.add(key)
    try:
        TOP_UP(p, content)
    except Exception:
        pass


def parse_map_file(path):
    """Read a 'word = target' file into (overrides, removed).

    overrides -- {word: target} for ordinary lines (both lowered; a leading
                 article on the word is stripped so 'the pond = aquatic' keys on
                 'pond').
    removed   -- {word} for 'word = off' lines (turn a built-in off).
    A missing or unreadable file yields ({}, set()). '#' lines are comments."""
    overrides, removed = {}, set()
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        return overrides, removed
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, target = line.split("=", 1)
        word = _strip_articles(word)
        target = target.strip().lower()
        if not word or not target:
            continue
        if target in _off_set(path):
            removed.add(word)
        else:
            overrides[word] = target
    return overrides, removed


def room_types_seed(kind_map=None):
    """The seed body for room_types.txt: the built-in kind words written as
    REAL, editable lines grouped by type -- so every shipped word can be
    changed, turned off ('yard = off'), or added to, all in plain text."""
    kw = kind_map or KIND_WORDS
    by_type = {}
    for word, tid in kw.items():
        by_type.setdefault(tid, []).append(word)
    L = [
        "# Room-type words -- YOUR names for KINDS of room. Hand-edit freely.",
        "#",
        "# Each line is:   your word = a room type the game knows",
        "#   hutch = outdoor      (adds 'hutch' as another word for outdoor)",
        "#   yard  = off          (turns OFF a shipped word that gets in the way)",
        "#",
        "# Lines starting with # are ignored. One pair per line. Works next turn.",
        "# A room's OWN name always wins over these: 'the front yard' is that one",
        "# room, even though 'yard' is an outdoor word here. A bare 'yard' on its",
        "# own is what means 'an outdoor room'.",
        "#",
        "# --- The words the game ships with (change / turn off / add below) ---",
    ]
    for tid in sorted(by_type):
        for word in sorted(by_type[tid]):
            L.append(f"{word} = {tid}")
    L += ["#", "# --- Your own room-type words go below ---",
          "#   e.g.   burrow = outdoor", ""]
    return "\n".join(L)


def kind_words(vocab_dir, seed=True):
    """The merged room-type word map: built-in KIND_WORDS overlaid with the
    player's park_words/room_types.txt, which may add, override, or turn OFF a
    word. Seeds the file (as real editable lines) on first read. Read fresh each
    call so a hand-edit takes on the next turn. Values are whatever the file/seed
    say (ids or display names); the caller validates against the live types."""
    path = Path(vocab_dir) / "room_types.txt"
    if seed:
        seed_file(path, room_types_seed())
    overrides, removed = parse_map_file(path)
    merged = dict(KIND_WORDS)
    merged.update(overrides)
    for w in removed:
        merged.pop(w, None)
    return merged


# --------------------------------------------------------------------------
# Verb words: the built-in words for each action the text layer performs,
# grouped by the canonical action tff_play dispatches on. This is the ONE home
# for what used to be ~18 scattered frozensets in tff_play -- the foundation the
# scoped parser (P4) resolves against. tff_play derives its `_*_VERBS` sets and
# `_KNOWN_VERB_TOKENS` from these, so the words live in one inspectable place.
# (Player-added SYNONYMS still layer on via park_words/actions.txt; making these
# built-in words themselves editable/removable in a file is a later step -- see
# the ledger in docs/design/every-word-in-a-file.md.)
VERB_GROUPS = {
    "look": ("look", "l", "examine", "inspect", "x", "see"),
    "move": ("move", "put", "send"),
    "go": ("go", "goto", "enter", "visit"),
    # 'out' / 'back' / 'outside' are what people actually type to step back out
    # to the park (they were only recognised as walkthrough-escape words, so
    # outside a walkthrough a bare 'out' dead-ended on "I don't know 'out'").
    "leave": ("leave", "exit", "out", "back", "outside"),
    "care": ("care", "cares", "caring", "feed", "feeds", "feeding",
             "tend", "tends", "tending", "clean", "cleans",
             "pet", "pets", "petting", "hold", "holds", "holding",
             "fill", "fills", "filling", "refill", "refills", "refilling",
             "topup", "water", "waters"),
    "adopt": ("adopt", "adopts", "adopting"),
    "dig": ("dig", "digs", "digging"),
    "build": ("build", "builds", "building"),
    "breed": ("breed", "breeds", "breeding"),
    "rename": ("rename", "renames"),
    "expand": ("expand", "enlarge", "grow"),
    "shrink": ("shrink", "shrinks", "shrinking", "downsize", "reduce"),
    # Taking a whole room apart and getting its materials back -- 'remove',
    # deliberately not 'delete': there's nothing to delete in this game,
    # only things to take apart. See tff_play_build.remove.
    "remove_room": ("remove", "removes", "removing", "dismantle",
                     "dismantles", "dismantling", "raze", "razes"),
    "list": ("list", "lists", "show", "shows", "showing"),
    "convert": ("convert", "converts", "retype", "retypes"),
    "change": ("change", "changes", "turn", "turns", "switch", "switches"),
    "edit": ("edit", "edits", "tweak", "tweaks", "adjust", "adjusts",
             "modify", "modifies", "alter", "alters", "update", "updates",
             "fix", "fixes", "revise", "revises", "redo"),
    "autobreed": ("autobreed", "auto-breed", "autobreeding"),
    "pause_time": ("pause", "pauses", "pausing", "freeze", "freezes",
                    "freezing"),
    "resume_time": ("resume", "resumes", "resuming", "unpause", "unpauses",
                     "unpausing", "unfreeze", "unfreezes", "unfreezing"),
    "tidy": ("tidy", "tidies", "tidied", "untangle", "untangles"),
    # Giving a dug-up thing to a creature. A gift is permanent and remembers
    # who it came from, so this is care that doesn't drain away.
    "give": ("give", "gives", "giving", "gift", "gifts", "hand", "hands",
             "offer", "offers"),
    # Putting a dug-up thing INTO A ROOM, and taking it back out. The first
    # brick under rooms-that-are-places: somewhere for a thing to be that is
    # not your pockets. See tff_engine.keep_item.
    #
    # `put` is deliberately NOT in here -- it belongs to `move`, and a room
    # already answers `put the night sky in the upstairs`. The natural
    # thing-shaped `put` arrives instead as a slot-checked phrasing rule
    # (`put <thing> in <room> = keep <thing> in <room>`), which can only fire
    # when the words really are a thing you own. Stealing the word outright
    # would have broken two commands to add one.
    "keep": ("keep", "keeps", "keeping", "place", "places", "placing",
             "stash", "stashes", "tuck", "tucks", "store", "stores"),
    "take": ("take", "takes", "taking", "retrieve", "retrieves"),
    "help": ("help", "commands", "?", "what"),
    # Giving a room your OWN name for it ('remember Indoor 1 as the cottage').
    # These have to be real verb tokens, not just words a branch tests for: an
    # unknown word gets run through the learned-alias map first, and a real
    # park had 'remember' taught as 'help' -- so the one command that says
    # "say: remember <room> as <name>" answered by dumping the whole help text.
    # A word the game names in its own instructions must be a word it knows.
    "nickname": ("remember", "call", "nickname"),
    # Teaching the game a word ('teach snorgle = pet'). Same rule as nickname
    # above, and broken for longer: tff_play.teach() was written and complete,
    # and no word ever reached it. Nobody typing could use it -- not a player,
    # not a kin.
    #
    # Meanwhile the unknown-word reply, the most-seen message in the game, ends
    # with "or say 'teach <word> = <the word I know>'". Following that literally
    # answered "I don't know the word 'teach' yet ... or say 'teach teach = ...'"
    # -- an instruction that loops forever.
    #
    # From the live play log, the night this was found, a kin trying to name
    # the thing it wanted to do:
    #     22:16  > teach fuss = pet    "I don't know the word 'teach' yet."
    #     23:20  > teach fuss = care   "I don't know the word 'teach' yet."
    # An hour apart, the same wall, on the one command the game had just told
    # it to use. The keeper: "It didn't work for a kin just now, which is how I
    # caught it."
    "teach": ("teach", "teaches", "teaching"),
    # Teaching a word had no undo and no way to look at what you'd taught --
    # the two functions existed and nothing dispatched them, so the only way
    # to see or remove a taught word was to hand-edit aliases.json. A word you
    # can add and cannot take back is a trap, and a park had 'the' learned as
    # a verb once (dormant until its target became a verb token).
    "taught": ("taught", "learned", "my words", "what have i taught you"),
    "forget": ("forget", "unlearn", "unteach"),
    # Reading only: what copies of this park exist. Added 2026-09-02,
    # the day one was lost and the folder turned out to be unreadable
    # by the only person who needed to read it.
    "backups": ("backups", "backup", "copies", "snapshots",
                "my backups", "what backups do i have"),
    # Putting one back. Deliberately NOT sharing a word with 'reset': one of
    # them wipes a park and the other rescues one, and a keeper reaching for
    # the rescue must never land on the wipe by a synonym.
    #
    # And deliberately NOT the bare word 'restore', which it claimed for
    # about an hour on 2026-09-02 before dev/data_verbs_smoke.py caught it.
    # The keeper's own server room declares `restore` as the verb for its
    # power meter -- so taking the word would have silently stopped `restore`
    # topping up her data centre and started offering her backups instead.
    # The shipped table always wins, which is exactly why a shipped verb must
    # not reach for a word content is already using. Multi-word forms keep
    # the natural phrasing without taking the word.
    "restore_park": ("bring back", "roll back", "restore a copy",
                     "restore a backup", "restore the park"),
}

# The care VERB decides WHAT you touch: 'pet'/'hold' = creatures only
# (affection); 'refill'/'fill'/'feed'/'clean'/'water' = room meters only;
# everything else in the care group ('care'/'tend') = both. These are the two
# cross-cutting subsets of VERB_GROUPS["care"].
AFFECTION_CARE_WORDS = ("pet", "pets", "petting", "hold", "holds", "holding")
METER_CARE_WORDS = ("fill", "fills", "filling", "refill", "refills",
                    "refilling", "topup", "water", "waters",
                    "feed", "feeds", "feeding", "clean", "cleans")

# The CATALOG + housekeeping verbs: 'show me what there is' and 'do a thing to
# the game itself'. Same shape as VERB_GROUPS (group -> the words that reach
# it), and seeded into park_words/actions.txt as real editable lines by the same
# helper -- so 'rooms', 'species', 'things', 'words' can be added to, turned off
# ('vocab = off') or translated exactly like 'look' and 'dig' can.
#
# These were a FLAT tuple until 2026-07-28, each word mapping to itself, with
# tff_play dispatching on four inline copies of the word lists. Adding a synonym
# already worked (the alias resolver accepts any known token as a target) and so
# did turning one off -- but the words were never WRITTEN into actions.txt, so
# there was no way to see them, and no way to translate one: translating means
# turning the English word off, and you can't turn off a word you can't find.
#
# The group name must always also be one of its own words (the alias resolver
# validates a right-hand side against the full token set).
CATALOG_VERB_GROUPS = {
    # what's in the park
    "rooms": ("rooms", "overview"),
    # Who is with whom. A question you ask, like 'rooms' -- and out in the park
    # it answers the one that actually matters: is anyone on their own, and who
    # would be company for them. Every creature card has always ended with
    # "Here with them: ...", so the park knew its own shape; it just never said
    # it anywhere but one creature at a time.
    "bonds": ("bonds", "family", "families", "ties", "together", "who"),
    "species": ("species", "animals", "adoptable"),
    "accepts": ("accepts",),
    "meters": ("meters",),
    # What wants looking after. The needs themselves shipped and work --
    # `look <creature>` has printed them since 2026-08-19 -- but the word
    # people reach for first was not a word the park knew, so `needs`
    # dead-ended on "I don't know the word 'needs' yet". A feature you
    # cannot ask for by name is one you have to already know about.
    "needs": ("needs", "what needs doing", "wants", "looking after"),
    # Read my own rule files back to me and say what is wrong with them.
    # Until now a mistake in one was SILENT: a duration the park cannot read
    # makes the need vanish -- _parse_needs_text drops it and says nothing,
    # anywhere -- and a keeper who cannot see the file has no way to find out
    # that the thing they wrote is not in the game. The whole point of moving
    # rules into files a person edits is defeated if the files can be wrong
    # without saying so.
    "checkrules": ("check my rules", "check my files", "check rules",
                   "check my words", "what is wrong"),
    # The park's own dials. A bare word, like 'rooms' and 'species', because
    # "what is this park set to?" is a question you ask, not a place you look.
    "settings": ("settings", "options", "dials", "preferences"),
    # Quiet one KIND of noise without losing the others. Three separate
    # things share a park's ears -- the chimes, the park talking to itself,
    # and what everyone else is doing -- and one switch for all three is no
    # switch at all.
    # 'turn off' / 'switch off' are TWO WORDS on purpose. They are the phrase a
    # person actually reaches for, and 'turn' alone already belongs to the
    # settings verb ('turn how fast life goes to 1x'), so it can't be stolen.
    # tff_play's `_multiword_verb` is what makes a phrase like this reachable.
    "mute": ("mute", "quiet", "hush", "silence", "turn off", "switch off",
             "shut off", "disable"),
    "unmute": ("unmute", "unquiet", "unhush", "unsilence", "turn on",
               "switch on", "enable"),
    # What you're carrying. 'treasures' belongs here: you go and DIG for
    # treasures, so it's the obvious word for "show me what I found", and it
    # dead-ended on "I don't know the word 'treasures'".
    "things": ("things", "inventory", "stuff", "treasures", "treasure",
               "items", "pockets", "bag", "what i have", "what i've got"),
    # 'words' -- where your own word files are, and how to add to them. Nearly
    # every word the game answers to is a line in a file the player owns; there
    # was just no way to ASK where, so getting stuck meant finding someone who
    # reads code.
    "words": ("words", "wordlist", "vocabulary", "vocab"),
    # housekeeping
    "reload": ("reload", "refresh"),
    "reset": ("reset",),
}


def all_verb_groups():
    """Every group -> its words: the doing verbs and the catalog verbs together.
    One place for anything that seeds or lists 'the verbs the game ships with'."""
    out = dict(VERB_GROUPS)
    out.update(CATALOG_VERB_GROUPS)
    return out


def all_verb_tokens():
    """Every verb token the game understands out of the box -- every word in
    every group, doing and catalog alike. tff_play's `_KNOWN_VERB_TOKENS`
    derives from this."""
    out = set()
    for words in all_verb_groups().values():
        out.update(words)
    return out


def verb_word_map():
    """word -> canonical action group (the tff_play dispatch key). Built from
    both group tables, so 'overview' resolves to 'rooms' and 'vocab' to 'words'
    the same way 'examine' resolves to 'look'. The scoped parser (tff_parse)
    classifies the first word against this."""
    out = {}
    for group, words in all_verb_groups().items():
        for w in words:
            out[w] = group
    return out


# --------------------------------------------------------------------------
# Emote words: things a player DOES that aren't moves -- a purr after tending
# the park, a smile, a yawn. They change nothing; they deserve a warm little
# reply rather than "I don't know the word 'purr'", which is what a park full of
# feeling got before. Seeds park_words/emotes.txt (add your own, turn one off).
EMOTE_WORDS = (
    "purr", "purrs", "purring", "smile", "smiles", "smiling",
    "laugh", "laughs", "laughing", "giggle", "giggles", "giggling",
    "sigh", "sighs", "sighing", "yawn", "yawns", "yawning",
    "hum", "hums", "humming", "sing", "sings", "singing",
    "dance", "dances", "dancing", "wave", "waves", "waving",
    "grin", "grins", "grinning", "blush", "blushes", "blushing",
    "stretch", "stretches", "stretching", "wiggle", "wiggles", "wiggling",
    "flop", "flops", "flopping", "snooze", "snoozes", "snoozing",
    "bounce", "bounces", "bouncing", "squeak", "squeaks", "squeaking",
    "chirp", "chirps", "chirping", "beam", "beams", "beaming",
)


def _emotes_seed():
    lines = [
        "# Emote words -- things you DO that aren't moves (a purr, a smile).",
        "# They change nothing in the park; they just get a warm little reply.",
        "#",
        "#   twirl           (add your own -- one word per line)",
        "#   yawn = off      (turn a shipped one off)",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    lines += list(EMOTE_WORDS)
    lines += ["#", "# --- Your own emotes go below ---", "#   e.g.   twirl", ""]
    return "\n".join(lines)


def emote_words(vocab_dir, seed=True):
    """The emote word set: built-ins plus any bare words added in
    park_words/emotes.txt, minus any turned off with 'word = off'. Bare lines
    (no '=') are additions; read fresh each call."""
    return _merged_set(EMOTE_WORDS, Path(vocab_dir) / "emotes.txt",
                       _emotes_seed(), seed)


# --------------------------------------------------------------------------
# Looking words: what a bare 'look' should SHOW. 'park' = the whole park even
# when you're standing in a room; 'here' = the room you're in; 'whereami' = the
# whole-line question "where am I". Seeds park_words/looking.txt.
LOOKING_WORDS = {
    "park": "park", "around": "park", "everywhere": "park",
    "everything": "park", "overview": "park", "about": "park",
    "the whole thing": "park",
    "here": "here", "this": "here", "current": "here", "my": "here",
    "where i am": "here", "this one": "here",
    "where am i": "whereami", "where are we": "whereami",
    "where do i stand": "whereami", "which room am i in": "whereami",
    "what room am i in": "whereami", "where's this": "whereami",
    "whereami": "whereami",
    # A bare "where" is the commonest way anyone asks, and it dead-ended --
    # straight from the play log, along with several near misses. These are
    # WHOLE-LINE matches only, so "where are the babies" is untouched.
    "where": "whereami", "where now": "whereami", "where am i now": "whereami",
    "where are we now": "whereami", "whereabouts": "whereami",
    "where is this": "whereami", "what room is this": "whereami",
    "which room is this": "whereami", "what room": "whereami",
    "am i anywhere": "whereami", "location": "whereami",
    "where am i again": "whereami", "remind me where i am": "whereami",
}

# Going phrases: the multi-word ways of saying you're moving between places.
# 'in' = stepping into somewhere, 'out' = back out to the park. Seeds
# park_words/going.txt. (The single-word verbs -- go / enter / leave -- live in
# VERB_GROUPS and actions.txt; these are the PHRASES built around them.)
GOING_PHRASES = {
    "go to": "in", "goto": "in", "go into": "in", "go in": "in",
    "enter": "in", "visit": "in", "head to": "in", "head into": "in",
    "walk to": "in", "step into": "in",
    "go out": "out", "step out": "out", "head out": "out",
    "back to the park": "out", "back out": "out",
}

# The words that BEGIN making something new ("make a pond", "let's invent an
# owl"). The noun that says WHAT you're making lives in create.txt already; these
# are seeded into the same file as 'word = start', so one file holds the whole
# idea of making things.
CREATION_LEAD_WORDS = (
    "make", "create", "add", "invent", "design",
    "let's make", "lets make", "let's create", "lets create",
    "let's add", "lets add",
)


def _looking_seed():
    lines = [
        "# Looking words -- what a plain 'look' SHOWS you, and how you ask",
        "# where you are. Hand-edit / translate freely.",
        "#",
        "# Each line is:   your word = park | here | whereami",
        "#   park      -- the whole park, even while you're stood in a room",
        "#   here      -- just the room you're standing in",
        "#   whereami  -- the whole question 'where am I?'",
        "#",
        "#   partout = park      (add your own, any language)",
        "#   about = off         (turn a shipped one off)",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The words the game ships with ---",
    ]
    for target in ("park", "here", "whereami"):
        for word in sorted(w for w, t in LOOKING_WORDS.items() if t == target):
            lines.append(f"{word} = {target}")
    lines += ["#", "# --- Your own looking words go below ---", ""]
    return "\n".join(lines)


def _going_seed():
    lines = [
        "# Going phrases -- the ways you say you're moving somewhere.",
        "# Hand-edit / translate freely.",
        "#",
        "# Each line is:   your phrase = in | out",
        "#   in   -- stepping INTO a room / the village / the den",
        "#   out  -- stepping back OUT to the park",
        "#",
        "#   wander to = in       (add your own, any length)",
        "#   visit = off          (turn a shipped one off)",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The phrases the game ships with ---",
    ]
    for target in ("in", "out"):
        for ph in sorted(p for p, t in GOING_PHRASES.items() if t == target):
            lines.append(f"{ph} = {target}")
    lines += ["#", "# --- Your own going phrases go below ---", ""]
    return "\n".join(lines)


def _merged_set(builtin, path, seed_text, seed=True):
    """A built-in word SET overlaid with an editable file: a bare line adds a
    word, 'word = off' removes one, anything else on the right adds it too.

    The set counterpart to _merged (which does word -> value maps). Extracted
    from emote_words when little_words needed the identical body -- a second
    copy of this loop is a second place for the 'word = off' contract to drift,
    and that contract is the only way a player can remove a shipped word.
    """
    if seed:
        seed_file(path, seed_text)
    _off_live = _off_set(path)
    words = set(builtin)
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        return words
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            w, t = line.split("=", 1)
            w, t = w.strip().lower(), t.strip().lower()
            if w and t in _off_live:
                words.discard(w)
            elif w:
                words.add(w)
        else:
            words.add(line.lower())
    return words


def _merged(builtin, path, valid, seed_text, seed=True):
    """Built-in map overlaid with an editable file: a line adds or changes a
    word, 'word = off' removes one, and only the listed target values count."""
    if seed:
        seed_file(path, seed_text)
    overrides, removed = parse_map_file(path)
    merged = dict(builtin)
    for w, t in overrides.items():
        if t in valid:
            merged[w] = t
    for w in removed:
        merged.pop(w, None)
    return merged


def looking_words(vocab_dir, seed=True):
    """Merged looking-word map (word -> park | here | whereami)."""
    return _merged(LOOKING_WORDS, Path(vocab_dir) / "looking.txt",
                   ("park", "here", "whereami"), _looking_seed(), seed)


def going_phrases(vocab_dir, seed=True):
    """Merged going-phrase map (phrase -> in | out)."""
    return _merged(GOING_PHRASES, Path(vocab_dir) / "going.txt",
                   ("in", "out"), _going_seed(), seed)


# --------------------------------------------------------------------------
# Parser grammar words (used by tff_parse -- the scoped parser core). Defaults
# in code for now; these are the "little words" the spine doc flagged as the
# missing MUD piece, and are the natural next thing to file-back.

# Verbs of the shape "<verb> A <sep> B" -- they take TWO objects joined by a
# separator (move Mittens TO Indoor 1; convert the pond INTO a glade; rename X
# TO Y). Every other verb takes a single object (or none).
TWO_OBJECT_VERBS = frozenset(("move", "convert", "change", "rename", "give",
                              "keep", "take"))

# The little words that JOIN two objects in a two-object command.
OBJECT_SEPARATORS = frozenset(("to", "into", "onto"))


def _joining_words_seed():
    lines = [
        "# The words that JOIN two things in one command.",
        "#",
        "#   move Mittens TO Indoor 1",
        "#   convert the pond INTO a glade",
        "#   rename Indoor 1 TO the cat cottage",
        "#",
        "# Without one of these the game only sees a single thing, so 'move",
        "# Mittens Indoor 1' can't tell what is being moved where.",
        "#",
        "# If you are playing in another language, put your own joining word",
        "# here -- this and little_words.txt are the two files that decide",
        "# whether a whole sentence can be read.",
        "#",
        "#   nach            (add your own -- one word per line)",
        "#   onto = off      (turn a shipped one off)",
        "#",
        "# Careful with names: the command is split on the LAST joining word,",
        "# so a room called 'the room to the left' still works, but adding a",
        "# very common word here will make names containing it harder to use.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    lines += sorted(OBJECT_SEPARATORS)
    lines += ["#", "# --- Your own joining words go below ---",
              "#   e.g.   nach", ""]
    return "\n".join(lines)


def joining_words(vocab_dir, seed=True):
    """The two-object separator set: built-ins plus anything added in
    park_words/joining_words.txt, minus anything turned off.

    Same reason as little_words: hard-coded, these three English prepositions
    were the only way to express "A goes to B", so no other language could say
    it at all.
    """
    return _merged_set(OBJECT_SEPARATORS,
                       Path(vocab_dir) / "joining_words.txt",
                       _joining_words_seed(), seed)

# Leading noise stripped from the front of an object phrase: articles,
# common leading prepositions, and possessives. ("the front yard" -> "front
# yard"; "for the cats" -> "cats"; "into a glade" -> "glade".) This is the union
# of the words the old ad-hoc _strip_lead sites peeled; the scoped parser uses
# one list, and a name always wins over these downstream (see resolve rules).
LEADING_NOISE = frozenset((
    "the", "a", "an", "some",
    "to", "into", "onto", "in", "on", "at", "of", "for", "with",
    "from", "over", "toward", "towards", "inside", "up",
    "my", "our", "their", "its", "his", "her",
))


def _little_words_seed():
    lines = [
        "# The little words the game steps over when it reads what you typed.",
        "#",
        "# 'pet the grey cat' and 'pet grey cat' mean the same thing, because",
        "# 'the' is on this list. So do 'move Mittens INTO the pond' and",
        "# 'look AT the memorial'.",
        "#",
        "# These are the words that make the game understand ENGLISH. If you",
        "# want it to understand another language, this is the file: turn the",
        "# English ones off and put your own in.",
        "#",
        "#   ze              (add your own -- one word per line)",
        "#   up = off        (turn a shipped one off)",
        "#",
        "# A room's own name always wins over anything here, so a room called",
        "# 'the front yard' stays findable whatever this file says.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    lines += sorted(LEADING_NOISE)
    lines += ["#", "# --- Your own little words go below ---",
              "#   e.g.   ze", ""]
    return "\n".join(lines)


def little_words(vocab_dir, seed=True):
    """The leading-noise word set: built-ins plus anything added in
    park_words/little_words.txt, minus anything turned off with 'word = off'.

    File-backed because these are the words that decide whether the parser can
    read a sentence at all -- and therefore the first thing anyone playing in
    another language has to be able to change. Hard-coded, they made the game
    permanently English.
    """
    return _merged_set(LEADING_NOISE, Path(vocab_dir) / "little_words.txt",
                       _little_words_seed(), seed)


# --------------------------------------------------------------------------
# Number words: a word -> the count it means. Seeds park_words/numbers.txt as
# editable lines so counts can be translated ('trois = 3'), added to ('dozen =
# 12'), or turned off. Was hard-coded as tff_play._WORD_NUMBERS.
NUMBER_WORDS = {
    "zero": 0,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    # Up to a hundred so the duration parser can tell a WORD number from a typo
    # off this one list, instead of keeping a second copy of the same words in
    # tff_engine.
    #
    # This list now does real work: a length of time may be typed in words
    # ('ten minutes'), and it is read through here. It used to stop at sixty
    # and skip the teens, so 'thirteen minutes' and 'ninety minutes' were the
    # only sizes of the same sentence that failed -- the arbitrary kind of gap
    # that reads as the whole feature being broken.
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
    "few": 3, "several": 4,
}


def _numbers_seed():
    lines = [
        "# Number words -- YOUR words for counts. Hand-edit / translate freely.",
        "#   trois = 3       (add your own word, another language, ...)",
        "#   ten = off       (turn a shipped one off)",
        "#",
        "# Lines starting with # are ignored. One 'word = number' per line.",
        "# (Plain digits like '3' always work; these are the WORDS for them.)",
        "#",
        "# --- The words the game ships with (change / translate / turn off) ---",
    ]
    for word, n in sorted(NUMBER_WORDS.items(), key=lambda kv: (kv[1], kv[0])):
        lines.append(f"{word} = {n}")
    lines += ["#", "# --- Your own number words go below ---",
              "#   e.g.   dozen = 12", ""]
    return "\n".join(lines)


def number_words(vocab_dir, seed=True):
    """Merged number-word map: built-in NUMBER_WORDS overlaid with the editable
    park_words/numbers.txt (add / translate / turn off). Non-integer overrides
    are skipped. Read fresh each call so a hand-edit lands next turn."""
    path = Path(vocab_dir) / "numbers.txt"
    if seed:
        seed_file(path, _numbers_seed())
    overrides, removed = parse_map_file(path)
    merged = dict(NUMBER_WORDS)
    for w, t in overrides.items():
        try:
            merged[w] = int(t)
        except (TypeError, ValueError):
            continue
    for w in removed:
        merged.pop(w, None)
    return merged


# --------------------------------------------------------------------------
# Closeness words: what the game CALLS a keeper's bond with a creature. Shown as
# words, never a percentage -- a number invites completion, a word invites
# noticing -- which makes the choice of word the whole feature, and it was in
# code. The thresholds stay a rule in tff_engine.BOND_TIERS; these are the
# labels, keyed by the stable tier name.
CLOSENESS_WORDS = {
    "beloved": "beloved",
    "connected": "connected",
    "warming": "warming",
    "met": "met",
    "stranger": "stranger",
}

_CLOSENESS_CACHE = {"mtime": None, "data": None}


def _closeness_seed():
    L = [
        "# Closeness words -- what the game CALLS how well an animal knows you.",
        "# Hand-edit / translate freely.",
        "#",
        "# Each line is:   stage = your word for it",
        "# The stages go from just-met to closest:",
        "#   stranger   -- hasn't met you yet",
        "#   met        -- knows who you are",
        "#   warming    -- getting comfortable with you",
        "#   connected  -- properly knows you",
        "#   beloved    -- the closest there is",
        "#",
        "#   beloved = adored        (change a word)",
        "#   beloved = bien-aime     (or another language)",
        "#",
        "# You can't add stages or move the thresholds -- how fast a bond grows",
        "# is a rule. What it's CALLED is yours.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The words the game ships with ---",
    ]
    for key, word in CLOSENESS_WORDS.items():
        L.append(f"{key} = {word}")
    L += ["#", ""]
    return "\n".join(L)


# What the park calls each part of the day. Same bargain as how_close.txt: a
# fixed set of stretches (a rule -- morning starts at five o'clock), and what
# each one is CALLED is yours. Added 2026-09-07 with time of day itself, which
# the park had never had at all.
TIME_OF_DAY_WORDS = {
    "morning": "morning",
    "afternoon": "afternoon",
    "evening": "evening",
    "night": "night",
}

_TIME_CACHE = {"mtime": None, "data": None}


def _time_seed():
    lines = [
        "# What you call each part of the day.",
        "#",
        "# Each line is:   stretch = your word for it",
        "#",
        "# The park runs on real time -- the same clock you do -- so these",
        "# follow your own day:",
        "#   morning     from 5 in the morning",
        "#   afternoon   from midday",
        "#   evening     from 6 in the evening",
        "#   night       from 10 at night, through to 5",
        "#",
        "#   evening = teatime          (change a word)",
        "#   night   = nuit             (or another language)",
        "#",
        "# You can't add stretches or move where they begin -- when the",
        "# evening starts is a rule. What it's CALLED is yours.",
        "#",
        "# Your moments can use these words too:  when: it is evening",
        "# And an ambient line can say [time] to mean whichever it is.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The words the game ships with ---",
    ]
    lines += ["%s = %s" % (k, w) for k, w in TIME_OF_DAY_WORDS.items()]
    return "\n".join(lines) + "\n"


def time_of_day_words(vocab_dir, seed=True):
    """{stretch key: the word to print}. Same shape and same reasoning as
    closeness_words -- a fixed set of stretches on the left, the keeper's word
    on the right, so no line can be unreachable."""
    path = Path(vocab_dir) / "times_of_day.txt"
    if seed:
        seed_file(path, _time_seed())
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return dict(TIME_OF_DAY_WORDS)
    if _TIME_CACHE["mtime"] == mtime and _TIME_CACHE["data"] is not None:
        return _TIME_CACHE["data"]
    overrides, _removed = parse_map_file(path)
    merged = dict(TIME_OF_DAY_WORDS)
    for key, word in overrides.items():
        if key in TIME_OF_DAY_WORDS and word:
            merged[key] = word
    _TIME_CACHE.update({"mtime": mtime, "data": merged})
    return merged


def closeness_words(vocab_dir, seed=True):
    """{tier key: the word to print}. Unlike most files here the LEFT side is
    the game's stage and the right is the player's word -- there's a fixed set
    of stages, so 'stage = your word' reads more naturally than the reverse and
    can't produce an unreachable line."""
    path = Path(vocab_dir) / "how_close.txt"
    if seed:
        seed_file(path, _closeness_seed())
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return dict(CLOSENESS_WORDS)
    if _CLOSENESS_CACHE["mtime"] == mtime and _CLOSENESS_CACHE["data"] is not None:
        return _CLOSENESS_CACHE["data"]
    overrides, _removed = parse_map_file(path)
    merged = dict(CLOSENESS_WORDS)
    for key, word in overrides.items():
        if key in CLOSENESS_WORDS and word:
            merged[key] = word
    _CLOSENESS_CACHE.update({"mtime": mtime, "data": merged})
    return merged


# --------------------------------------------------------------------------
# Need words: what the park CALLS how a need is doing. Two kinds, because
# there are two kinds of need -- the ones you keep topped up, and the ones you
# teach (a track that only ever goes up; see _NEED_NEVER in tff_engine).
#
# A need CAN carry its own words, per species, in its needs.txt ("when it is
# full: gleaming"). These are what the park says when it doesn't. Until now
# there was no "when it doesn't" for the taught kind at ALL: the three rungs
# were an inline if-chain in tff_engine.creature_status_line, so a park could
# rename every word around them and those three stayed English forever. That
# is the two-way-words failure in the newest code in the project -- the file
# says a word and the game won't hear it, with the sides swapped.
#
# Where each rung begins is a rule. What it is CALLED is the player's.
NEED_LEVEL_WORDS = {
    # taught -- a track that only goes up
    "call an untaught one": "not started",
    "call one coming along": "coming along",
    "call a learned one": "got it",
    # kept topped up
    "call a full one": "full",
    "call a low one": "low on",
    "call an empty one": "empty",
}

_NEED_WORDS_CACHE = {"mtime": None, "data": None}


def _need_words_seed():
    L = [
        "# Need words -- what the park CALLS how a need is doing.",
        "# Hand-edit / translate freely.",
        "#",
        "# Each line is:   the rung = your word for it",
        "#",
        "# There are two kinds of need, so there are two sets of words.",
        "#",
        "# Something you TEACH them only ever goes up. Its three rungs:",
        "#   call an untaught one     -- you haven't started",
        "#   call one coming along    -- they're getting it",
        "#   call a learned one       -- they know it",
        "#",
        "# Something you keep TOPPED UP runs back down again. Its three:",
        "#   call a full one          -- freshly done",
        "#   call a low one           -- due soon",
        "#   call an empty one        -- due now",
        "#",
        "#   call a learned one = knows it cold      (change a word)",
        "#   call an empty one = vide                (or another language)",
        "#",
        "# 'look at <one of them>' says these, as 'Grooming: gleaming'.",
        "#",
        "# One species can have its OWN words instead, which win over these --",
        "# write them into that critter's needs.txt:",
        "#     Grooming",
        "#     you say: brush",
        "#     runs out after: 12 hours",
        "#     when it is full: gleaming",
        "#",
        "# You can't add rungs or move where each one begins -- that's a rule.",
        "# What each one is CALLED is yours.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The words the game ships with ---",
    ]
    for key, word in NEED_LEVEL_WORDS.items():
        L.append(f"{key} = {word}")
    L += ["#", ""]
    return "\n".join(L)


def need_words(vocab_dir, seed=True):
    """{rung key: the word to print} for how a need is doing.

    Same shape as closeness_words: a fixed set of rungs on the LEFT, the
    player's word on the right, so no line can ever be unreachable. Compare
    against the rung KEY, print the word -- the bond_tier / bond_word rule.
    """
    path = Path(vocab_dir) / "needs_words.txt"
    if seed:
        seed_file(path, _need_words_seed())
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return dict(NEED_LEVEL_WORDS)
    if _NEED_WORDS_CACHE["mtime"] == mtime and _NEED_WORDS_CACHE["data"] is not None:
        return _NEED_WORDS_CACHE["data"]
    overrides, _removed = parse_map_file(path)
    merged = dict(NEED_LEVEL_WORDS)
    for key, word in overrides.items():
        if key in NEED_LEVEL_WORDS and word:
            merged[key] = word
    _NEED_WORDS_CACHE.update({"mtime": mtime, "data": merged})
    return merged


# --------------------------------------------------------------------------
# Verb notes: the aside printed under a line of `help` -- "with nothing after
# it, the room you're standing in". The SHAPE of a verb is a rule and stays in
# tff_grammar; these are the sentences ABOUT the shapes, and they were the last
# large block of help still written in code. Same bargain as how_close.txt: you
# can't add a verb or change what it takes, but what the game SAYS about it is
# yours.
#
# The defaults are passed in rather than imported, so this module stays below
# tff_grammar in the import order.
#
# Not parse_map_file: that lowercases both halves and strips a leading article,
# which is right for 'the pond = aquatic' and wrong for a sentence. A note is
# prose -- its capitals, commas and angle brackets have to survive.
_VERB_NOTES_CACHE = {"mtime": None, "data": None}


def _verb_notes_seed(defaults):
    L = [
        "# What the game SAYS about each thing you can do -- the little note",
        "# printed under it in 'help'.",
        "#",
        "# Each line is:   what you do = the note about it",
        "#",
        "#   look = with nothing after it, the room you're standing in",
        "#   look = whatever you'd rather it said",
        "#   look = off        (no note at all for that one)",
        "#",
        "# You can't add a new thing to do here, or change what it takes --",
        "# those are the game's rules and they live in the code. The words",
        "# ABOUT them are yours: reword them, translate them, turn them off.",
        "#",
        "# The words that REACH each one are in actions.txt, next door.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The notes the game ships with ---",
    ]
    for verb in sorted(defaults):
        note = defaults[verb]
        if note:
            L.append(f"{verb} = {note}")
    L += ["#", ""]
    return "\n".join(L)


def _read_verb_notes_file(path):
    """{verb: note} from the file, values kept exactly as written. A note of
    'off' (or an empty one) silences that verb's note rather than restoring
    the shipped one."""
    out = {}
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        verb, note = line.split("=", 1)
        verb = verb.strip().lower()
        note = note.strip()
        if not verb:
            continue
        out[verb] = "" if note.lower() == "off" else note
    return out


def verb_notes(vocab_dir, defaults, seed=True):
    """{verb: the note to print}. Shipped notes overlaid with the player's
    park_words/what_each_does.txt. An empty value means print no note."""
    path = Path(vocab_dir) / "what_each_does.txt"
    if seed:
        seed_file(path, _verb_notes_seed(defaults))
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return dict(defaults)
    cached = _VERB_NOTES_CACHE
    if cached["mtime"] == mtime and cached["data"] is not None:
        return cached["data"]
    merged = dict(defaults)
    for verb, note in _read_verb_notes_file(path).items():
        if verb in defaults:
            merged[verb] = note
    _VERB_NOTES_CACHE.update({"mtime": mtime, "data": merged})
    return merged


# --- fill-in words -------------------------------------------------------
#
# The one thing separating {name} from [name] is the thing a screen reader
# doesn't reliably say: at most punctuation levels both read as "bracket name
# bracket", or neither is spoken. Two species' reaction pools were written with
# square brackets and the game printed them out literally -- "[name] brushes
# your face so gently and chimes." Nothing was wrong with the writing. The
# format demanded a distinction its reader cannot hear.
#
# tff_engine already carried a one-line patch for exactly this at ONE of the
# four places a pool line gets filled in, which is the shape of a problem that
# wants a shared answer instead of another patch.
#
# Round brackets are deliberately not accepted: "(name)" is ordinary prose in a
# way the other three aren't, and rewriting it would eat someone's aside.
PLACEHOLDER_WORDS = ["name", "other", "color", "color2"]

PLACEHOLDER_BRACKETS = (("{", "}"), ("[", "]"), ("<", ">"))

_PLACEHOLDER_CACHE = {"mtime": None, "data": None}


def _placeholder_seed():
    L = [
        "# Fill-in words. Write one of these inside a line and the game puts",
        "# the real thing there when it speaks.",
        "#",
        "#   name    the creature being talked about",
        "#   other   the second creature, in a closeness line",
        "#   color   their colours, in a description",
        "#   color2",
        "#",
        "# Curly, square or angle brackets all work -- whichever is easiest for",
        "# you to type. {name} and [name] and <name> all mean the same thing.",
        "# Round brackets do NOT, so you can still write an aside like",
        "# (a small one) and have it stay exactly as you wrote it.",
        "#",
        "# To use another language, write:   yourword = name",
        "# To stop one being filled in:      yourword = off",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
    ]
    L += list(PLACEHOLDER_WORDS)
    L += ["#", ""]
    return "\n".join(L)


def placeholder_words(vocab_dir, seed=True):
    """{how it's written: the field the game fills in}. A bare line means the
    word is its own field ('name' -> 'name')."""
    path = Path(vocab_dir) / "placeholders.txt"
    if seed:
        seed_file(path, _placeholder_seed())
    base = {w: w for w in PLACEHOLDER_WORDS}
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return base
    if _PLACEHOLDER_CACHE["mtime"] == mtime and _PLACEHOLDER_CACHE["data"]:
        return _PLACEHOLDER_CACHE["data"]
    merged = dict(base)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return base
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            written, _, field = line.partition("=")
            written, field = written.strip().lower(), field.strip().lower()
            if field == "off":
                merged.pop(written, None)
            elif written and field:
                merged[written] = field
        else:
            merged[line.lower()] = line.lower()
    _PLACEHOLDER_CACHE.update({"mtime": mtime, "data": merged})
    return merged


def normalize_placeholders(text, words=None):
    """Rewrite every accepted way of writing a fill-in word into the one form
    str.format understands: '[name] sings' -> '{name} sings'.

    Anything that ISN'T a known fill-in word is left exactly as written, so a
    bracketed emote ('[laughs] yeah') and a stage direction survive untouched.
    A blind bracket rule would eat people's own words."""
    if not text:
        return text or ""
    if "{" not in text and "[" not in text and "<" not in text:
        return text
    if words is None:
        words = {w: w for w in PLACEHOLDER_WORDS}
    for open_b, close_b in PLACEHOLDER_BRACKETS:
        for written, field in words.items():
            canon = "{" + field + "}"
            for variant in (written, written.title(), written.upper()):
                got = open_b + variant + close_b
                if got in text:
                    text = text.replace(got, canon)
    return text


# --------------------------------------------------------------------------
# Plurals: the words that don't just take an '-s'. Purely words the game PRINTS
# BACK at you ("3 leaves", "all the baby cats"), which is exactly why they were
# easy to leave in code -- nobody types them, so they never showed up as a
# parser bug. They still get read aloud every turn.
#
# Two hardcoded tables used to cover this: tff_engine._IRREGULAR_PLURALS (item
# names) and tff_play._STAGE_PLURALS (baby/adult/elder). Same idea, one file.
IRREGULAR_PLURALS = {
    # things you dig up
    "leaf": "leaves", "fish": "fish", "moss": "moss",
    # 'toy mouse' is a shipped find, and 'mouse' a shipped species. The
    # header of plurals.txt has printed `mouse = mice` as its example since
    # the file existed; this makes the example true.
    "mouse": "mice",
    # life stages, as used in 'all the baby cats'
    "baby": "babies", "adult": "adults", "elder": "elders",
}

# Verbs whose past tense isn't just "+ed". Exactly the same idea as
# IRREGULAR_PLURALS above, and for the same reason: a species' needs.txt names
# the action ("you say: feed") and the park has to say it back ("Fed the
# chickens"). The mechanical rules -- doubling, and conjugating the head of a
# phrasal verb -- live in code because they are rules. These are words.
IRREGULAR_PAST = {
    "feed": "fed", "leave": "left", "sing": "sang", "sit": "sat",
    "give": "gave", "take": "took", "make": "made", "hold": "held",
    "feel": "felt", "keep": "kept", "sweep": "swept", "read": "read",
    "put": "put", "let": "let", "cut": "cut", "set": "set",
}

_PAST_CACHE = {"mtime": None, "data": None}


def _past_tense_seed():
    L = [
        "# Past tenses -- the action words that DON'T just take an '-ed'.",
        "#",
        "# A species' needs.txt says what you call doing something:",
        "#     you say: feed",
        "# and the park has to say it back afterwards -- 'Fed the chickens'.",
        "# Most work themselves out. These are the awkward ones.",
        "#",
        "# Each line is:   doing it = done it",
        "#   feed = fed",
        "#   sing = sang",
        "#   feed = off        (go back to the plain '-ed' rule)",
        "#",
        "# You don't need a line for 'pet' (petted) or 'chat with'",
        "# (chatted with) -- those follow rules the game already knows.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    for one, done in IRREGULAR_PAST.items():
        L.append(f"{one} = {done}")
    L += ["#", "# --- Your own go below ---", "#   e.g.   forage = foraged", ""]
    return "\n".join(L)


def past_tense_words(vocab_dir, seed=True):
    """{doing it: done it} from park_words/past_tense.txt (mtime-cached)."""
    path = Path(vocab_dir) / "past_tense.txt"
    if seed:
        seed_file(path, _past_tense_seed())
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return dict(IRREGULAR_PAST)
    if _PAST_CACHE["mtime"] == mtime and _PAST_CACHE["data"] is not None:
        return _PAST_CACHE["data"]
    overrides, removed = parse_map_file(path)
    merged = {k: v for k, v in IRREGULAR_PAST.items() if k not in removed}
    merged.update({k: v for k, v in overrides.items() if v})
    _PAST_CACHE.update({"mtime": mtime, "data": merged})
    return merged


_PLURALS_CACHE = {"mtime": None, "data": None}


def _plurals_seed():
    L = [
        "# Plurals -- the words that DON'T just take an '-s'. Hand-edit freely.",
        "#",
        "# Each line is:   one = more than one",
        "#   leaf = leaves",
        "#   fish = fish        (some words don't change at all)",
        "#   mouse = mice       (add your own)",
        "#   leaf = off         (go back to the plain '-s' rule)",
        "#",
        "# Anything not listed here gets the ordinary rule (+s, +es after s/sh/",
        "# ch/x, y -> ies), so you only need a line for the awkward ones.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    for one, many in IRREGULAR_PLURALS.items():
        L.append(f"{one} = {many}")
    L += ["#", "# --- Your own plurals go below ---",
          "#   e.g.   goose = geese", ""]
    return "\n".join(L)


def plural_words(vocab_dir, seed=True):
    """{singular: plural} -- built-ins merged with park_words/plurals.txt.

    mtime-cached, unlike most readers here: pluralize() runs once per item in
    every listing, so a fresh read per call would be dozens of file reads a
    turn. A hand-edit still lands as soon as the file's timestamp moves."""
    path = Path(vocab_dir) / "plurals.txt"
    if seed:
        seed_file(path, _plurals_seed())
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return dict(IRREGULAR_PLURALS)
    if _PLURALS_CACHE["mtime"] == mtime and _PLURALS_CACHE["data"] is not None:
        return _PLURALS_CACHE["data"]
    overrides, removed = parse_map_file(path)
    merged = dict(IRREGULAR_PLURALS)
    merged.update(overrides)
    for w in removed:
        merged.pop(w, None)
    _PLURALS_CACHE.update({"mtime": mtime, "data": merged})
    return merged


# --------------------------------------------------------------------------
# Answer words: how you say YES and NO to a "did you mean X?".
#
# These were the LAST word class that was add-only. answers.txt existed and its
# words worked, but the loader did `built_ins | your_file` -- a union -- so
# `no = off` silently did nothing, and there was no way to free up an English
# word to reuse it. Every other word file honours `off`; this one now does too.
AFFIRM_WORDS = ("yes", "yep", "yeah", "yup", "y", "correct", "right", "sure",
                "ok", "okay", "aye", "exactly")
DENY_WORDS = ("no", "nope", "nah", "naw", "nay", "wrong", "nevermind",
              "never mind", "not that", "not that one", "not it",
              "no thanks", "nuh uh", "no way", "nada",
              # How a person says no to a question shaped "does anything
              # else need doing for them?" -- added with the needs walkthrough.
              "nothing", "none")

# THE TRAP IN THIS FILE: 'no' is a legitimate right-hand side here ('nuh uh =
# no'), and it is ALSO in OFF_TARGETS. Reading this file with the generic
# off-list would read every single no-word line as "delete this word" and wipe
# the entire no-list. So 'no' is excluded from the off-words for this file
# only. 'no = off' still turns the word "no" off -- it's the TARGET 'no' that
# can't mean off, not the word.
ANSWER_OFF_TARGETS = frozenset(OFF_TARGETS - {"no"})


def _answers_seed():
    L = [
        "# Answer words -- YOUR ways of saying YES and NO. Hand-edit freely.",
        "#",
        "# When the game asks 'did you mean X?', these are the words it takes.",
        "#",
        "# Each line is:   yourword = yes   |   yourword = no   |   word = off",
        "#   mhm    = yes        (add your own)",
        "#   nuh uh = no         (add your own)",
        "#   aye    = off        (turn a shipped one off)",
        "#",
        "# To translate: turn the English word off and add yours --",
        "#   yes = off     then     oui = yes",
        "#",
        "# Lines starting with # are ignored. One pair per line. Works next turn.",
        "#",
        "# --- The words the game ships with ---",
    ]
    L += [f"{w} = yes" for w in AFFIRM_WORDS]
    L += [f"{w} = no" for w in DENY_WORDS]
    L += ["#", "# --- Your own yes/no words go below ---",
          "#   e.g.   totally = yes", "#          no chance = no", ""]
    return "\n".join(L)


def answer_words(vocab_dir, seed=True):
    """{'yes': {words}, 'no': {words}} -- built-ins merged with the player's
    park_words/answers.txt, which may add, repoint, or turn a word OFF. Read
    fresh each call so a hand-edit lands next turn."""
    path = Path(vocab_dir) / "answers.txt"
    if seed:
        seed_file(path, _answers_seed())
    out = {"yes": set(AFFIRM_WORDS), "no": set(DENY_WORDS)}
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, val = line.split("=", 1)
        word, val = word.strip().lower(), val.strip().lower()
        if not word:
            continue
        if val in (_off_set(path) - {'no'}):
            out["yes"].discard(word)
            out["no"].discard(word)
        elif val in ("yes", "no"):
            # Repointing is allowed too: a word can move sides.
            out["yes" if val == "no" else "no"].discard(word)
            out[val].add(word)
    return out


# --------------------------------------------------------------------------
# Field words: what you SAY to pick which part of a critter (or a room type) you
# want to change -- 'edit the cat's colours', 'change the pond's slots'.
#
# {field key: (label, other words...)}. The FIRST word is the one the game
# prints when it offers you the list; the rest are extra ways to say it. That
# ordering is the whole trick: it means one file covers both "what may I type"
# and "what do you call it back to me", instead of the two hand-kept lists that
# used to live in tff_species_author (56 phrases) and tff_play (18 labels) and
# had to agree with each other by luck.
#
# Seeded into park_words/critter_fields.txt and room_fields.txt.
CRITTER_FIELD_WORDS = {
    # 'description' is the species' own blurb; 'descriptions' is the pool of
    # lines an individual creature gets. Two different things, confusingly
    # close -- which is exactly why the words for them are worth owning.
    "description": ("what they are", "what they look like", "about them",
                    "about", "species description", "blurb"),
    "descriptions": ("description", "describe", "profile"),
    "colors": ("colours", "colors", "colour", "color", "colour list"),
    "names": ("names", "name pool"),
    "pet_responses": ("reactions", "cuddles", "reaction"),
    "babies_word": ("babies word", "babies", "baby word"),
    "care_action_label": ("care word", "care", "care action"),
    "growth_pace": ("how they grow", "growth", "grow"),
    # What this species needs looking after, beyond being petted. Registering
    # it here is what makes dev/species_questions_smoke go RED until the
    # make-a-critter walkthrough asks about it -- that guard only guards
    # fields listed here, so a field could otherwise hide from it by never
    # being registered. Guard first, then satisfy the guard.
    "needs": ("what they need", "needs", "looking after", "what needs doing"),
    # The individual life stages. Editable at last: the growth-pace answer is
    # NOT stored -- it multiplies these six once when the species is made and
    # the word is discarded -- so without these a species made "normal" was
    # stuck normal forever, with nothing able to tell you what it was.
    "breeding_age_seconds": ("when they can breed", "breeding age",
                             "when they grow up", "grown up at"),
    "elder_age_seconds": ("when they become an elder", "elder age",
                          "when they get old", "old at"),
    "breed_cooldown_seconds": ("rest between litters", "breeding rest",
                               "litter cooldown", "cooldown"),
    "gestation_seconds": ("how long a pregnancy lasts", "pregnancy",
                          "gestation", "expecting for"),
    "mother_dependency_seconds": ("how long babies need their mother",
                                  "baby dependency", "nursing"),
    "name_generation": ("name style", "names style"),
    "litter_size": ("litter size", "litter", "how many babies"),
    "affection_litter_bonus": ("love boost", "cuddle boost", "affection boost",
                               "pet boost"),
    "condition_litter_bonus": ("home boost", "comfort boost", "conditions",
                               "good home"),
    "compatible_room_types": ("where they live", "rooms", "which room",
                              "move them"),
    # How much of a room's care this creature uses up. The first word listed
    # is the one the game prints back, so translating this moves the menu too.
    "meter_draw": ("how much they use", "appetite", "upkeep", "how much care",
                   "draw"),
    "twin_chance": ("twins", "twin chance", "twin"),
    "disability_chance": ("disability chance",),
    "disabilities": ("disabilities", "disability"),
    "sex_words": ("boy/girl words", "sex words", "boy and girl words"),
    "name": ("their name", "critter name", "rename"),
}

ROOM_FIELD_WORDS = {
    "name": ("name", "room name", "rename"),
    "description": ("description", "describe"),
    "default_slots": ("slots", "size", "spaces", "how many"),
    "treasure_cost": ("cost", "treasure", "treasure cost"),
    "meters": ("what you look after", "care", "meters", "look after",
               "care for"),
    # Who the room is FOR. Missing until 2026-08-18, and its absence is the
    # whole of a real park's worst evening: a Sunbeam Nook built for glimmers
    # had no way to say so from the room's own side, so "what you look after"
    # -- the only offered field that sounds like it might mean who -- got
    # answered "glimmers", and the room's care meters became a meter called
    # glimmers. Meanwhile the unclaimed room went on swallowing every animal
    # adopted anywhere in the park.
    "species": ("which animals live here", "who lives here", "who lives there",
                "residents", "animals", "critters", "who"),
    # The first word listed is the one the game prints back, so this reads as
    # "what it takes to build" in the menu rather than as a jargon word.
    "build_recipe": ("what it takes to build", "recipe", "build recipe",
                     "materials", "ingredients", "what it costs to build",
                     "build cost"),
}

# --- the park's own dials -------------------------------------------------
#
# Every one of these could be turned in the retired wxPython Settings dialog.
# When that window went, nothing replaced it: there is no settings verb, and
# `apply_settings` is never called from the typing layer, so the only way to
# change any of them became hand-editing JSON inside a save file. Which is
# exactly the thing this project says nobody should have to do.
#
# Worse than unreachable, they were unREADABLE. "lifecycle_pace: 4.0" tells you
# nothing about your park, and a dial you can't read is worse than one you
# can't turn -- you can't even tell whether it's the thing that's wrong.
#
# (key, kind, plain label, everyday?)  kind decides how the value is shown and
# how a typed one is understood: a duration in plain time, a chance as a
# percentage, a scale as a plain number.
SETTING_SPECS = [
    ("lifecycle_pace", "scale", "how fast life goes", True),
    ("wild_emigration_chance", "chance", "chance an old one leaves for the wild", True),
    ("breed_success_chance", "chance", "chance a breeding tries succeeds", True),
    ("breed_cooldown_seconds", "duration", "rest between litters", True),
    ("breed_min_care", "chance", "how well kept a room must be to breed", True),
    ("pair_formation_seconds", "duration", "how long before two become a pair", True),
    ("friendship_formation_seconds", "duration", "how long before two become friends", True),
    ("low_meter_threshold", "chance", "when a meter counts as low", True),
    ("full_decay_seconds", "duration", "how long a full meter lasts", True),
    ("affection_decay_seconds", "duration", "how long affection lasts", True),
    ("ambient_interval_seconds", "duration", "how often the park says something", True),
    # Not everyday, deliberately. The everyday list is capped at what can be
    # heard in one go, and adding these two pushed it over -- dev/settings_smoke
    # caught it. They are not hidden: 'mute' reaches them directly and asks
    # which if you don't say, which is a better door than a longer list.
    ("sounds_on", "onoff", "sound cues", False),
    ("others_announced", "onoff", "what other keepers do", False),
    ("backup_every_seconds", "duration", "how often to keep a copy of the park", False),
    ("backup_keep", "count", "how many copies to keep", False),
    ("backup_folder", "folder", "where to keep the copies", False),
    ("auto_breed_interval_seconds", "duration", "how often auto-breeding tries", False),
    ("elder_production_seconds", "duration", "how often elders make something", False),
    ("wild_emigration_check_seconds", "duration", "how often leaving is rolled", False),
    ("color_mutation_chance", "chance", "chance of a surprise colour", False),
    ("inbreeding_disability_mult", "scale", "how much close kin raises the roll", False),
    ("min_babies", "count", "smallest litter", False),
    ("max_babies", "count", "biggest litter", False),
    ("max_friends", "count", "how many friends one creature keeps", False),
    # No '=' inside a label: the file's own lines are `label = dial`, so an
    # equals sign in the label split the line in the wrong place and the dial
    # lost its own name in the file that names it.
    ("digs_per_day", "count", "digs allowed per day (0 means no limit)", False),
    ("slot_expansion_common_cost", "count", "what one more space costs", False),
    ("dig_chance_nothing", "chance", "chance a dig finds nothing", False),
    ("dig_chance_common", "chance", "chance a dig finds something common", False),
    ("dig_chance_uncommon", "chance", "chance a dig finds something uncommon", False),
    ("dig_chance_object", "chance", "chance a dig finds an object", False),
    ("dig_chance_treasure", "chance", "chance a dig finds treasure", False),
    ("ambient_quiet_seconds", "duration", "quiet needed before the park speaks", False),
    ("breed_batch_size", "count", "pairs settled per breeding turn", False),
    ("friendship_samples_per_room", "count", "how many friendships are checked at once", False),
]

SETTING_KINDS = {k: kind for k, kind, _l, _c in SETTING_SPECS}
SETTING_LABELS = {k: label for k, _kind, label, _c in SETTING_SPECS}
SETTING_EVERYDAY = [k for k, _kind, _l, common in SETTING_SPECS if common]

_SETTING_CACHE = {"mtime": None, "data": None, "labels": None}


def _setting_seed():
    L = ["# What the park's dials are called. Each line is:",
         "#     your words = the dial",
         "#",
         "# Change a word, or add your own -- 'speed = lifecycle_pace' means you",
         "# can say 'change speed'. Turn one off with 'yourword = off'.",
         "#",
         "# The FIRST word listed for a dial is the one the game says BACK to",
         "# you in the settings list. Turn the shipped one off and yours takes",
         "# over -- so translating a dial moves the list too.",
         "#",
         "# Say 'settings' in the game to see them all with their values.",
         "#"]
    for key, _kind, label, _common in SETTING_SPECS:
        L.append("%s = %s" % (label, key))
    L += ["#", ""]
    return "\n".join(L)


def setting_vocab(vocab_dir, seed=True):
    """(typed, labels) for the park's dials -- the same both-ways shape as
    `field_words`.

    typed  -- {what you can call it: the dial}. Seeded from the plain labels
              above, so a park with no file still understands 'how fast life
              goes', and a dial always answers to its raw name too.
    labels -- {the dial: what to PRINT for it}, i.e. the first surviving word
              listed for it. This half was missing: the settings list printed
              the shipped English no matter what the file said, so you could
              rename a dial, be understood perfectly, and watch the park go on
              calling it something else forever.

    The FILE wins the printing, where it says anything about a dial at all.
    This file isn't like critter_fields.txt: it ships one line per dial, spelt
    out, so the obvious way to rename one is to edit that line -- and the
    obvious way has to be the way that works. A dial the file doesn't mention
    keeps the shipped label. Adding a second word for a dial that still has its
    shipped line doesn't move the printed name; the first line for it wins.

    Every word stays typeable either way, raw key included -- renaming a dial
    shouldn't make the park deaf to what it used to be called.
    """
    path = Path(vocab_dir) / "settings.txt"
    if seed:
        seed_file(path, _setting_seed())

    base = {}
    for key, _k, label, _c in SETTING_SPECS:
        base[label.lower()] = key
    shipped = dict(SETTING_LABELS)

    def _finish(typed, labels):
        for key in SETTING_KINDS:             # the raw name always works too
            typed.setdefault(key.lower(), key)
            labels.setdefault(key, shipped.get(key, key))
        return typed, labels

    try:
        mtime = path.stat().st_mtime
    except OSError:
        return _finish(dict(base), {})
    if _SETTING_CACHE["mtime"] == mtime and _SETTING_CACHE["data"]:
        return _SETTING_CACHE["data"], _SETTING_CACHE["labels"]
    overrides, removed = parse_map_file(path)
    removed = {w.lower() for w in removed}
    typed = {w: k for w, k in base.items() if w not in removed}
    labels = {}
    for word, key in overrides.items():
        if key not in SETTING_KINDS:
            continue
        word = word.lower()
        labels.setdefault(key, word)          # first line for a dial names it
        if word not in removed:
            typed[word] = key
    typed, labels = _finish(typed, labels)
    _SETTING_CACHE.update({"mtime": mtime, "data": typed, "labels": labels})
    return typed, labels


def setting_words(vocab_dir, seed=True):
    """{what you can call it: the dial}. The typing half of `setting_vocab`."""
    return setting_vocab(vocab_dir, seed)[0]


def setting_labels(vocab_dir, seed=True):
    """{the dial: what the park calls it back}. The printing half."""
    return setting_vocab(vocab_dir, seed)[1]


# The labels down the left of a species' needs.txt. Player-facing words: this
# is the file it opens to say what an animal needs looking after, so the words
# in it are its, like every other word in the game. Hard-coding them would have
# locked the ONE feature whose whole point is that nothing is locked in code --
# caught by vocab_surfacing_smoke on the first run, which is what it is for.
FAMILY_FIELD_WORDS = {
    # The two lines under a relation in park_words/family.txt. Surfaced for the
    # same reason NEED_FIELD_WORDS was: vocab_surfacing_smoke caught these
    # hard-coded, and the one feature whose whole point is that nothing is
    # locked in code must not ship with its own vocabulary locked in code. A
    # park playing in another language turns the English off and adds its own,
    # and family.txt reads in that language.
    "mine": ("this one", "this", "this animal"),
    "theirs": ("the other", "the other one", "other", "the other animal"),
}


NEED_FIELD_WORDS = {
    "verb_present": ("you say", "you call it", "the word for doing it"),
    "verb_past": ("they say", "the park says", "done word"),
    "decay": ("runs out after", "runs out", "empties after", "lasts"),
    "full_word": ("when it is full", "when full"),
    "empty_word": ("when it is empty", "when empty"),
    "low_word": ("when it is low", "when low"),
}


# The labels down the left of a moments.txt. A moment is the one feature whose
# whole point is that a non-coder can write a rule, so shipping its own
# vocabulary locked in Python would be the exact trap it exists to escape --
# vocab_surfacing_smoke caught them hard-coded on the first run, the same way
# it caught NEED_FIELD_WORDS. A park playing in another language turns these
# off and writes its own, and its moments.txt reads in that language.
MOMENT_FIELD_WORDS = {
    "when": ("when", "if", "whenever"),
    "say": ("say", "says", "then say"),
    "say_many": ("say many", "say for many", "when several"),
}

_FIELD_SETS = {
    "moment": ("moment_fields.txt", MOMENT_FIELD_WORDS,
               "a moment", "when: sunning is full"),
    "critter": ("critter_fields.txt", CRITTER_FIELD_WORDS,
                "a critter", "edit the cat's colours"),
    "room": ("room_fields.txt", ROOM_FIELD_WORDS,
             "a room type", "change the pond's slots"),
    "need": ("needs_fields.txt", NEED_FIELD_WORDS,
             "a need", "you say: brush"),
    "family": ("family_fields.txt", FAMILY_FIELD_WORDS,
               "a relation", "this one: parents"),
}


def _field_seed(groups, what, example):
    L = [
        f"# Field words -- what you SAY to pick which part of {what} you want",
        f"# to change ('{example}'). Hand-edit / translate freely.",
        "#",
        "# Each line is:   your words = the part of it you mean",
        "#   coat colours = colors     (add another way to say it)",
        "#   colour = off              (turn a shipped one off)",
        "#",
        "# The FIRST word listed for something is the one the game says back to",
        "# you when it offers the list. Turn that one off and the next takes",
        "# over -- so translating means turning the English words off and adding",
        "# yours, and the menu follows.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The words the game ships with ---",
    ]
    for key, words in groups.items():
        L.append(f"# -- {key.replace('_', ' ')} --")
        for w in words:
            L.append(f"{w} = {key}")
    L += ["#", "# --- Your own field words go below ---", ""]
    return "\n".join(L)


def field_words(vocab_dir, which, seed=True):
    """(typed, labels) for a field-word set.

    typed  -- ordered {phrase: field key}; built-ins first (minus any turned
              off), then whatever the file adds, so a longest-match caller gets
              a stable order.
    labels -- {field key: the phrase to PRINT}, i.e. the first surviving word
              listed for that key.
    """
    fname, builtin, what, example = _FIELD_SETS[which]
    path = Path(vocab_dir) / fname
    if seed:
        seed_file(path, _field_seed(builtin, what, example))
    overrides, removed = parse_map_file(path)

    typed = {}
    for key, words in builtin.items():
        for w in words:
            if w not in removed:
                typed[w] = key
    for w, target in overrides.items():
        if w not in removed:
            typed[w] = target

    labels = {}
    for phrase, key in typed.items():
        labels.setdefault(key, phrase)
    return typed, labels


def resolve_field(phrase, typed, labels, exact_only=False):
    """Resolve a typed phrase to a field key, or None.

    Exact label, then exact word, then (unless exact_only) the LONGEST word
    contained in the phrase. Longest-wins rather than first-wins because 'care
    words' must reach the care word, not the bare 'care' that happens to sit
    inside it -- a rule beats an accident of dictionary order.

    `exact_only` is for the FIRST pass, before the caller strips leading words.
    Whatever the menu prints has to be typeable verbatim, so an exact hit must
    win before stripping mangles it -- but substring matching that early is too
    greedy: 'their name pool' would match the phrase 'their name' and land on
    the critter's own name instead of its pool of names."""
    p = (phrase or "").strip().lower().strip(" .,!?")
    if not p:
        return None
    for key, lbl in labels.items():
        if p == lbl:
            return key
    if p in typed:
        return typed[p]
    if exact_only:
        return None
    best = None
    for word, key in typed.items():
        if word and word in p and (best is None or len(word) > len(best[0])):
            best = (word, key)
    return best[1] if best else None


# --------------------------------------------------------------------------
# Leaving words: how you say you're done for now. Two hardcoded copies used to
# disagree -- the console took 'bye' and the terminal took 'q', so which word
# worked depended on which way you'd opened the game. Seeds
# park_words/leaving.txt; both read the same file now.
LEAVING_WORDS = ("quit", "exit", "q", "bye", "goodbye", "bye for now",
                 "see you", "night", "done for now")


def _leaving_seed():
    L = [
        "# Leaving words -- how you say you're done for now.",
        "#",
        "#   ciao            (add your own -- one per line)",
        "#   q = off         (turn a shipped one off)",
        "#",
        "# Works in the console AND at a plain terminal -- they read this same",
        "# file, so a word you add works whichever way you opened the game.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    L += list(LEAVING_WORDS)
    L += ["#", "# --- Your own leaving words go below ---", ""]
    return "\n".join(L)


def leaving_words(vocab_dir, seed=True):
    """The words that mean 'I'm done for now'. Bare lines add; 'word = off'
    removes."""
    path = Path(vocab_dir) / "leaving.txt"
    if seed:
        seed_file(path, _leaving_seed())
    _off_live = _off_set(path)
    words = set(LEAVING_WORDS)
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        return words
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            w, t = (x.strip().lower() for x in line.split("=", 1))
            if w and t in _off_live:
                words.discard(w)
            elif w:
                words.add(w)
        else:
            words.add(line.lower())
    return words


# --------------------------------------------------------------------------
# Picking words: how you choose one of the guesses the game just offered.
# 1-BASED in the file on purpose -- 'first = 1' reads like a person talking;
# the 0-based index the code wants is arithmetic, and arithmetic is a rule.
PICKING_WORDS = {
    "first": 1, "1st": 1, "the first": 1, "first one": 1, "the first one": 1,
    "that one": 1, "that": 1, "this one": 1, "the one": 1, "top one": 1,
    "second": 2, "2nd": 2, "the second": 2, "second one": 2,
    "the second one": 2,
    "third": 3, "3rd": 3, "the third": 3, "third one": 3,
}


def _picking_seed():
    L = [
        "# Picking words -- how you choose one of the guesses the game offers.",
        "#",
        "# When it says 'did you mean Bramble, Bracken or Briar?', these let you",
        "# say 'the first one' instead of typing the name back.",
        "#",
        "# Each line is:   your words = which one (1, 2, 3 ...)",
        "#   le premier = 1      (add your own, any language)",
        "#   top one = off       (turn a shipped one off)",
        "#",
        "# Counting starts at 1 -- the first one offered is 1.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The words the game ships with ---",
    ]
    for word, n in sorted(PICKING_WORDS.items(), key=lambda kv: (kv[1], kv[0])):
        L.append(f"{word} = {n}")
    L += ["#", "# --- Your own picking words go below ---", ""]
    return "\n".join(L)


def picking_words(vocab_dir, seed=True):
    """{phrase: 0-based index} -- the file speaks 1-based, callers want 0."""
    path = Path(vocab_dir) / "picking.txt"
    if seed:
        seed_file(path, _picking_seed())
    overrides, removed = parse_map_file(path)
    merged = dict(PICKING_WORDS)
    for w, t in overrides.items():
        try:
            n = int(t)
        except (TypeError, ValueError):
            continue
        if n >= 1:
            merged[w] = n
    for w in removed:
        merged.pop(w, None)
    return {w: n - 1 for w, n in merged.items()}


# --------------------------------------------------------------------------
# Time-unit words: what you type for "how long should this take". The number of
# seconds each unit is worth is a rule; the words are not. Seeds
# park_words/time_words.txt as 'your word = second | minute | hour | day'.
UNIT_SECONDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}

TIME_WORDS = {
    "s": "second", "sec": "second", "secs": "second", "second": "second",
    "seconds": "second",
    "m": "minute", "min": "minute", "mins": "minute", "minute": "minute",
    "minutes": "minute",
    "h": "hour", "hr": "hour", "hrs": "hour", "hour": "hour", "hours": "hour",
    "d": "day", "day": "day", "days": "day",
}


# What the game SAYS for each unit, as against what you may type for it.
# time_words.txt promised "What you CALL it is yours" from the day it shipped
# and only ever honoured half of that: it read your words in and answered in
# its own. A file that makes a promise in its own header and breaks it is the
# worst of the one-way files, because it tells you to expect otherwise.
TIME_LABELS = {
    "second": ("second", "seconds"),
    "minute": ("minute", "minutes"),
    "hour": ("hour", "hours"),
    "day": ("day", "days"),
}
_TIME_LABEL_KEYS = {
    "call a second": "second", "call a minute": "minute",
    "call an hour": "hour", "call a day": "day",
}


def time_labels(vocab_dir):
    """{unit: (one, many)} from time_words.txt over the shipped words.

    A line may give both -- `call an hour = heure, heures` -- or just the one,
    in which case the plural is that word with an 's', the same guess English
    makes. Neither can be blank; an empty right-hand side keeps ours, because
    a duration with no unit on it is not a thing anyone meant to ask for."""
    labels = {k: v for k, v in TIME_LABELS.items()}
    overrides, _removed = parse_map_file(Path(vocab_dir) / "time_words.txt")
    for line_key, unit in _TIME_LABEL_KEYS.items():
        said = (overrides.get(line_key) or "").strip()
        if not said:
            continue
        parts = [p.strip() for p in said.split(",") if p.strip()]
        if not parts:
            continue
        one = parts[0]
        many = parts[1] if len(parts) > 1 else one + "s"
        labels[unit] = (one, many)
    return labels


def _time_words_seed():
    L = [
        "# Time words -- what you type for 'how long should this take'.",
        "# Hand-edit / translate freely.",
        "#",
        "# Each line is:   your word = second | minute | hour | day",
        "#   heure = hour        (add your own, any language)",
        "#   hrs = off           (turn a shipped one off)",
        "#",
        "# How long each unit IS stays fixed -- an hour is an hour. What you",
        "# CALL it is yours.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The words the game ships with ---",
    ]
    for unit in ("second", "minute", "hour", "day"):
        for w in [w for w, u in TIME_WORDS.items() if u == unit]:
            L.append(f"{w} = {unit}")
    L += [
        "#",
        "# --- and what the park CALLS them back ---",
        "# The lines above are words YOU may type. These four are the words",
        "# the park says to you: '2 hours', '30 minutes'. Give one word and",
        "# the game adds an 's' for more than one; give two, separated by a",
        "# comma, and it uses yours exactly.",
        "#   call an hour = heure, heures",
    ]
    for line_key, unit in _TIME_LABEL_KEYS.items():
        L.append("%s = %s, %s" % (line_key, TIME_LABELS[unit][0],
                                  TIME_LABELS[unit][1]))
    L += ["#", "# --- Your own time words go below ---", ""]
    return "\n".join(L)


def time_words(vocab_dir, seed=True):
    """{word: seconds} -- the merged time-unit map."""
    merged = _merged(TIME_WORDS, Path(vocab_dir) / "time_words.txt",
                     tuple(UNIT_SECONDS), _time_words_seed(), seed)
    return {w: UNIT_SECONDS[u] for w, u in merged.items() if u in UNIT_SECONDS}


def read_pool(path, default_lines, header=""):
    """A plain one-per-line pool file: seed it from `default_lines` if missing,
    then the file wins. '#' lines and blanks are skipped.

    The shape every species text pool already uses, lifted here so the
    starter pools a BRAND NEW critter or room gets are editable the same way
    the pools of an existing one are."""
    body = ""
    if header:
        body += "".join(f"# {ln}\n" for ln in header.splitlines())
    body += "".join(f"{ln}\n" for ln in default_lines)
    seed_file(path, body)
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        return list(default_lines)
    out = [ln.strip() for ln in raw.splitlines()
           if ln.strip() and not ln.strip().startswith("#")]
    return out or list(default_lines)


# --------------------------------------------------------------------------
# Growth-pace words: what you SAY when the game asks how fast a new critter
# grows up. The three speeds and what they do to the numbers are a rule; which
# words reach them is not. Seeds park_words/growing.txt.
PACE_WORDS = {
    "fast": "fast", "quick": "fast", "quickly": "fast", "rapid": "fast",
    "normal": "normal", "medium": "normal", "average": "normal",
    "standard": "normal",
    "slow": "slow", "slowly": "slow", "gradual": "slow",
}


def _growing_seed():
    L = [
        "# Growing-up words -- what you say when the game asks how fast a new",
        "# animal grows up. Hand-edit / translate freely.",
        "#",
        "# Each line is:   your word = fast | normal | slow",
        "#   speedy = fast       (add your own)",
        "#   rapid = off         (turn a shipped one off)",
        "#",
        "# There are only these three speeds -- how much each one changes the",
        "# numbers is a rule. What you CALL them is yours.",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The words the game ships with ---",
    ]
    for target in ("fast", "normal", "slow"):
        for w in [w for w, t in PACE_WORDS.items() if t == target]:
            L.append(f"{w} = {target}")
    L += ["#", "# --- Your own growing-up words go below ---", ""]
    return "\n".join(L)


def pace_words(vocab_dir, seed=True):
    """Merged growth-pace word map (word -> fast | normal | slow)."""
    return _merged(PACE_WORDS, Path(vocab_dir) / "growing.txt",
                   ("fast", "normal", "slow"), _growing_seed(), seed)


def resolve_kind(phrase, kind_map, whole_only=False):
    """Resolve `phrase` to a room-type via `kind_map` (from kind_words()).

    whole_only=False -- build / convert / 'a water animal': a kind word appearing
        ANYWHERE in the phrase wins (the loose, helpful match).
    whole_only=True  -- finding an existing ROOM by its kind: the phrase, minus a
        leading article and a trailing 'room(s)', must be EXACTLY a kind word. So
        'the front yard' is NOT read as outdoor -- only a bare 'yard'/'outdoor'
        is. This is the rule that stops a real room name being swallowed by a
        type word buried inside it.

    Returns the mapped value (an id or display name -- caller resolves to a real
    type), or None."""
    key = _strip_articles(phrase)
    key = re.sub(r"\s+rooms?$", "", key).strip()
    if not key:
        return None
    if key in kind_map:
        return kind_map[key]
    if whole_only:
        return None
    for token in re.findall(r"[a-z]+", key):
        if token in kind_map:
            return kind_map[token]
    return None
