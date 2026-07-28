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
        if target in OFF_TARGETS:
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
    "list": ("list", "lists", "show", "shows", "showing"),
    "convert": ("convert", "converts", "retype", "retypes"),
    "change": ("change", "changes", "turn", "turns", "switch", "switches"),
    "edit": ("edit", "edits", "tweak", "tweaks", "adjust", "adjusts",
             "modify", "modifies", "alter", "alters", "update", "updates",
             "fix", "fixes", "revise", "revises", "redo"),
    "autobreed": ("autobreed", "auto-breed", "autobreeding"),
    "tidy": ("tidy", "tidies", "tidied", "untangle", "untangles"),
    # Giving a dug-up thing to a creature. A gift is permanent and remembers
    # who it came from, so this is care that doesn't drain away.
    "give": ("give", "gives", "giving", "gift", "gifts", "hand", "hands",
             "offer", "offers"),
    "help": ("help", "commands", "?", "what"),
}

# The care VERB decides WHAT you touch: 'pet'/'hold' = creatures only
# (affection); 'refill'/'fill'/'feed'/'clean'/'water' = room meters only;
# everything else in the care group ('care'/'tend') = both. These are the two
# cross-cutting subsets of VERB_GROUPS["care"].
AFFECTION_CARE_WORDS = ("pet", "pets", "petting", "hold", "holds", "holding")
METER_CARE_WORDS = ("fill", "fills", "filling", "refill", "refills",
                    "refilling", "topup", "water", "waters",
                    "feed", "feeds", "feeding", "clean", "cleans")

# Standalone verb tokens with no inflections/synonyms, recognised directly
# (they map to their own one-word command).
EXTRA_VERB_TOKENS = ("reset", "reload", "refresh", "rooms", "overview",
                     "species", "meters", "animals", "adoptable", "accepts",
                     "things", "inventory", "stuff",
                     # 'words' -- where your own word files are, and how to add
                     # to them. Nearly every word the game answers to is a line
                     # in a file the player owns; there was just no way to ASK
                     # where, so getting stuck meant finding someone who reads
                     # code.
                     "words", "wordlist", "vocabulary", "vocab")


def all_verb_tokens():
    """Every verb token the game understands out of the box -- every word in
    every group, plus the standalone tokens. tff_play's `_KNOWN_VERB_TOKENS`
    derives from this."""
    out = set(EXTRA_VERB_TOKENS)
    for words in VERB_GROUPS.values():
        out.update(words)
    return out


def verb_word_map():
    """word -> canonical action group (the tff_play dispatch key). Built from
    VERB_GROUPS; the standalone tokens map to themselves. The scoped parser
    (tff_parse) classifies the first word against this."""
    out = {}
    for group, words in VERB_GROUPS.items():
        for w in words:
            out[w] = group
    for w in EXTRA_VERB_TOKENS:
        out[w] = w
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
    path = Path(vocab_dir) / "emotes.txt"
    if seed:
        seed_file(path, _emotes_seed())
    words = set(EMOTE_WORDS)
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
            if w and t in OFF_TARGETS:
                words.discard(w)
            elif w:
                words.add(w)
        else:
            words.add(line.lower())
    return words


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
TWO_OBJECT_VERBS = frozenset(("move", "convert", "change", "rename", "give"))

# The little words that JOIN two objects in a two-object command.
OBJECT_SEPARATORS = frozenset(("to", "into", "onto"))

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


# --------------------------------------------------------------------------
# Number words: a word -> the count it means. Seeds park_words/numbers.txt as
# editable lines so counts can be translated ('trois = 3'), added to ('dozen =
# 12'), or turned off. Was hard-coded as tff_play._WORD_NUMBERS.
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "few": 3, "several": 4,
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
