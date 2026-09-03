"""tff_grammar.py -- what each verb takes, in one place.

THE POINT OF THIS FILE
----------------------
Every well-built text game has a table like this. Inform writes it as

    Understand "put [something] in [a container]" as inserting-it-into.

TADS declares object roles per action; a MUD keeps a command table. TFF's is
scattered through eleven thousand lines instead: each verb pulls the words apart
its own way, tries resolvers in its own order, and keeps its own private list of
little words to ignore. Six different orders across eight verbs is why
"care for the cats here" filters to the cats and "look cats here" used to
describe the whole room and drop the filter.

So: one table, and -- because the only person who needs to check this game
cannot read code -- it prints as a plain sheet anyone can read. The keeper:

    "The counter also lets through patches. It doesn't check *how* we got here.
     it checks *if we got there*."

A sheet you can read is the answer to that. Change how a verb works and a line
they can read changes with it.

WHAT IT IS AND ISN'T, TODAY
---------------------------
Right now this table DESCRIBES the code. It does not yet DRIVE it -- the verbs
still take raw text and resolve it themselves (dev/raw_phrase_smoke.py counts
them; it was 41 when this was written and is 10 now, across 4 verbs, with 13
converted -- read the smoke for the live figure rather than this sentence).
A description can drift out of true, so dev/grammar_sheet_smoke.py holds it
honest in the two ways it can:

  * every verb the game dispatches has a row here, and every row names a real
    verb -- so a new verb cannot be added without appearing on the sheet;
  * every row's EXAMPLE is run against a real park and must not come back
    "I don't understand" -- so a shape that stops being true is caught.

Neither proves a slot's TYPE is right. That arrives with the refactor, when the
verbs start reading their slots from here instead of parsing for themselves.
When that lands, this docstring should lose this section.

The WORDS stay the keeper's -- verb synonyms live in park_words/actions.txt, room
words in room_types.txt, and the NOTE under each verb in what_each_does.txt.
The sheet shows whatever they have set. The SHAPE is a rule, so it lives here: a
typo in a word file gives you a funny synonym, a typo in a shape breaks a verb.

Read narrowly. The headings on the sheet, the slot meanings in SLOT_TYPES and
the wording of this table's shapes are still English in code -- an earlier
version of this paragraph read as a general claim that everything here was
theirs, and it wasn't. What is theirs: the verb synonyms, and the notes.
"""

# What a slot can hold. The refactor turns these into the resolvers themselves,
# one per type -- which is the point of naming them now.
# id -> (short name used in the shapes, what it means)
#
# Two names on purpose. Spelling the meaning out inside every shape produced
# lines like "care [<one animal, by name or several animals ('all the cats',
# 'the elder ones') or a room, by name or something a room needs>]" -- unreadable
# on the page and considerably worse read aloud, which is how this sheet will
# mostly be met. So the shapes stay short and the meanings are explained once.
# Actions reached by the SHAPE of a sentence rather than by a verb word --
# 'let mice live in the mouse house' is triggered by living.txt, not by a verb
# called 'let'. They declare their blanks exactly like a verb does, and read
# them through the same reader; they simply have no row on the player's sheet,
# because there is no word to look up.
SHAPES = {
    "letlive": {"slots": [(None, "animal", True), ("in", "room", False)]},
    # 'teach boops = pet' -- is the MEANING an animal? One blank, one kind.
    "teach_meaning": {"slots": [(None, "animal", True)]},
    # 'put the owl roost in the aviaries' -- which room is being filed.
    "set_area": {"slots": [(None, "room", True)]},
}


SLOT_TYPES = {
    "creature":  ("creature", "one animal, by name"),
    "group":     ("group", "several animals -- 'all the cats', 'the elder ones'"),
    "room":      ("room", "a room, by name"),
    "place":     ("place", "the village, the den, or the park"),
    "animal":    ("kind of animal", "'cat', 'glimmer' -- a species, not one animal"),
    "roomtype":  ("kind of room", "'indoor', 'aviary' -- the template rooms are built from"),
    "meter":     ("meter", "something a room needs -- 'water', 'food'"),
    # Its own kind, not a meter: 'fill water everywhere' is one meter across
    # every room, which is a different act from filling the water in here.
    "allmeter":  ("meter everywhere", "one thing a room needs, in every room "
                                      "-- 'all water', 'water everywhere'"),
    "thing":     ("thing", "something from your pockets"),
    "number":    ("number", "a number"),
    "text":      ("your own words", "a name or a description, whatever you like"),
    "direction": ("direction", "north, south, east, west, in, out"),
    "onoff":     ("on or off", "which way to set it"),
    "letter":    ("letter", "a single letter, to page through a long list"),
    "known":     ("word I know", "a verb or a kind of animal already in the game"),
}

# One row per verb GROUP (the canonical id in tff_vocab.verb_word_map()).
#   slots  -- (preposition_or_None, slot_type, required?)
#   example-- a REAL command; dev/grammar_sheet_smoke.py runs every one against
#             a throwaway park and fails if it stops being understood.
#             {room} {creature} {animal} are filled in from that park.
#
# The examples were placeholders at first -- 'rooms' stood in for rename,
# expand, convert, accepts and nickname, because a real one would change the
# park. That checked nothing about those five verbs while looking like it did.
# The park is a sandbox copy; it can be renamed and converted freely.
VERBS = {
    "look":   {"slots": [(None, "creature|group|room|meter|animal", False),
                         ("in", "room", False)],
               "example": "look",
               "note": "with nothing after it, the room you're standing in"},
    # Nothing after it: it reads ALL your rule files. No slots, because
    # "which one is wrong" is the question it exists to answer for you.
    "checkrules": {"slots": [], "word": "check my rules",
                   "example": "check my rules",
                   "note": "reads your own needs and family files back and "
                           "says what it couldn't use"},
    # Shipped in 43bdc24 without a row here, so the verb worked and the sheet
    # never mentioned it -- which for a word somebody has to GUESS is most of
    # the value gone. grammar_sheet_smoke had been red since. It caught the
    # SAME omission for 'checkrules' two days later, one commit after being
    # fixed, which is a fair account of how easy this is to forget.
    "needs":  {"slots": [(None, "creature|animal", False)],
               "example": "needs",
               "note": "with nothing after it, only what's running low where "
                       "you're standing -- not everything"},
    # Place before room, so 'go to the village' is the village and not a hunt
    # for a room by that name. A direction is answered before the verb ever
    # runs, but it stays declared: it is a thing you can say to 'go'.
    "go":     {"slots": [(None, "place|room|direction", True)],
               "example": "go to the village"},
    "leave":  {"slots": [], "example": "leave",
               "note": "step back out to the park"},
    "mute":   {"slots": [(None, "text", False)], "example": "mute sounds",
               "note": "mute sounds, ambient, or others -- ask with a bare 'mute'"},
    "unmute": {"slots": [(None, "text", False)], "example": "unmute sounds",
               "note": "the other way round"},
    "adopt":  {"slots": [(None, "animal", True), ("into", "room", False)],
               "example": "adopt cats",
               "note": "without a room, the one you're standing in"},
    # Order matters and is the declaration: a GROUP before one creature (or
    # 'all the cats' would be hunted for as a name), and a PLACE before a room
    # (or 'to the village' would be hunted for as a room).
    "move":   {"slots": [(None, "group|creature", True),
                         ("to", "place|room", True)],
               "example": "move all the cats to the village"},
    # ONE blank, several kinds, tried in THIS order. The order is the whole
    # declaration: 'fill water' has to be read as a meter before it is read as
    # anything else, and 'pet the cats' as a group before a room. It used to
    # live as six lookups in a row inside care() -- the single worst offender
    # in dev/raw_phrase_smoke.py.
    #
    # 'in <room>' is not a second blank here: a group phrase carries its own
    # 'in the front yard', and splitting it off would take the scoping away
    # from the one thing that understands it.
    "care":   {"slots": [(None, "allmeter|meter|group|room|creature|animal",
                          False)],
               "example": "pet",
               "note": "reaches only where you're standing; the meter kinds "
                       "are skipped for a bare 'pet'"},
    # A group before a room: 'breed all' and 'breed the birds' must not be
    # hunted for as rooms first.
    "breed":  {"slots": [(None, "group|room", False)],
               "example": "breed",
               "note": "the room you're standing in"},
    "build":  {"slots": [(None, "roomtype", True), (None, "text", False)],
               "example": "build indoor",
               "note": "out in the park, and you need materials"},
    "dig":    {"slots": [(None, "number", False)], "example": "dig 10"},
    "give":   {"slots": [(None, "thing", True), ("to", "creature", True)],
               "example": "give a pebble to {creature}",
               "note": "give <thing> to <creature>"},
    "keep":   {"slots": [(None, "thing", True), ("in", "room", True)],
               "example": "keep the toy mouse in {room}",
               "note": "put something in a room. 'take <thing> from <room>' picks it up again"},
    "take":   {"slots": [(None, "thing", True), ("from", "room", True)],
               "example": "take the toy mouse from {room}",
               "note": "take <thing> from <room>"},
    "rename": {"slots": [(None, "creature|room", True), ("to", "text", True)],
               "example": "rename {room} to Cosy Corner",
               "note": "rename <creature or room> to <new name>"},
    "nickname": {"slots": [(None, "room", True), ("as", "text", True)],
                 "example": "remember {room} as my little place",
                 # tff_play only ever TEACHES this shape -- the real
                 # 'remember X as Y' is done by the multiplayer server, so
                 # solo play answers with the help text and always will.
                 "prompts": "the server does this one; here it just explains it",
                 "note": "a name only you see: remember <room> as <name>"},
    "expand": {"slots": [(None, "room", True), ("by", "number", False),
                         ("with", "thing", False)],
               "example": "expand {room} by 2",
               "note": "expand <room> by <number>, or "
                       "expand <room> with <a treasure or object>"},
    "shrink": {"slots": [(None, "room", True), ("to", "number", False),
                         ("by", "number", False)],
               "example": "shrink {room} to 8",
               "note": "shrink <room> to <number>, or shrink <room> by "
                       "<number>. Never goes below what lives there."},
    # Shipped in f7dec29 with no rows here -- the THIRD time (see 'needs' and
    # 'checkrules' above), and three verbs at once. These are words a player
    # has to guess at, so a sheet that doesn't list them is most of the value
    # gone: pause and resume in particular are unguessable if you don't
    # already know the park has a clock you can stop.
    "remove_room": {"slots": [(None, "room", True)],
                    "word": "remove",
                    "example": "remove {room}",
                    "note": "gives back what the room cost to build and to "
                            "grow. Only an empty room -- move everyone "
                            "somewhere else first"},
    "pause_time": {"slots": [], "word": "pause", "example": "pause",
                   "note": "stops the clock -- nothing ages, nothing runs "
                           "down -- until you say resume"},
    "resume_time": {"slots": [], "word": "resume", "example": "resume",
                    "note": "starts it again, and the paused stretch does "
                            "not arrive all at once when it does"},
    "convert": {"slots": [(None, "room", True), ("to", "roomtype", True)],
                "example": "convert {room} to outdoor",
                "note": "convert <room> to <kind of room>"},
    "change": {"slots": [(None, "room|animal", True),
                         ("to", "roomtype", False)],
               "example": "change {room} into indoor",
               "note": "either converts a room, or opens the editor"},
    "edit":   {"slots": [(None, "animal|roomtype", True)],
               "example": "edit {animal}",
               "note": "edit <animal or kind of room>"},
    "list":   {"slots": [(None, "group|room", False), ("in", "room", False)],
               "example": "list"},
    "accepts": {"slots": [(None, "room", True)],
                "example": "accepts {room}",
                "note": "which animals a room will take"},
    "autobreed": {"slots": [(None, "room", False), (None, "onoff", False)],
                  "example": "autobreed",
                  "note": "with nothing after it, tells you which way it's "
                          "set. Name a room to set just that one; add 'follow "
                          "the park' to hand it back"},
    "species": {"slots": [(None, "letter", False)], "example": "species"},
    "rooms":  {"slots": [], "example": "rooms"},
    "bonds":  {"slots": [(None, "room|place", False)],
               "example": "bonds",
               "note": "who is with whom. Out in the park: who is on their "
                       "own, and where their people are"},
    "settings": {"slots": [(None, "text", False)], "example": "settings",
                 "note": "the park's own dials; 'settings all' for every one"},
    "meters": {"slots": [], "example": "meters"},
    "things": {"slots": [], "example": "things", "reads_only": True},
    "teach":  {"slots": [(None, "text", True), ("=", "known", True)],
               "example": "teach fuss = pet",
               "note": "your word for something the game already does"},
    "restore_park": {"slots": [(None, "text", False)],
                     "word": "bring back", "example": "bring back",
                     # Same shape as `forget`: the answer depends on which
                     # copies exist, so any probe word can only ever come back
                     # "no copy from that". Honest, not a stale shape -- and
                     # refusing to guess at a half-matched date is the point,
                     # since guessing wrong here overwrites a park.
                     "prompts": "says so when no copy matches what you asked",
                     "note": "put a copy back. With nothing after it, lists them; name a date to choose one. Keeps what was there first"},
    "backups": {"slots": [], "example": "backups", "reads_only": True,
                "note": "what copies of this park exist, and what is "
                        "in each one"},
    "taught": {"slots": [], "example": "taught", "reads_only": True,
               "note": "the words you've taught me, and what they point at"},
    "forget": {"slots": [(None, "text", True)], "example": "forget fuss",
               # The answer depends on what you have taught, and a fresh park
               # has taught nothing -- so the example can only ever come back
               # "nothing to forget". Honest, and not a stale shape.
               "prompts": "says so when there is no such taught word",
               "note": "forget <word> -- take back one you taught"},
    "words":  {"slots": [(None, "text", False)], "example": "words",
               "reads_only": True},
    "tidy":   {"slots": [(None, "text", False)], "example": "tidy names",
               "note": "tidy names -- gives anyone sharing a name their own"},
    "help":   {"slots": [], "example": "help", "reads_only": True},
    "reload": {"slots": [], "example": "reload",
               "note": "re-read your word and species files"},
    "reset":  {"slots": [(None, "text", False)], "example": "reset",
               "prompts": "asks you to confirm first, on purpose",
               "note": "reset confirm -- starts the park over"},
}


def _slot_text(slot):
    prep, kind, required = slot
    names = " or ".join(SLOT_TYPES.get(k, (k, ""))[0] for k in kind.split("|"))
    body = "<%s>" % names
    if prep:
        body = "%s %s" % (prep, body)
    return body if required else "[%s]" % body


def _wrap(words, indent, width):
    """Wrap a comma list so a long synonym row doesn't become one huge line."""
    lines, cur = [], indent
    for i, word in enumerate(words):
        piece = word + ("," if i < len(words) - 1 else "")
        if len(cur) + len(piece) + 1 > width and cur.strip():
            lines.append(cur.rstrip())
            cur = indent
        cur += piece + " "
    if cur.strip():
        lines.append(cur.rstrip())
    return lines


def shape(group):
    """The shape of one verb, as plain text ('adopt <a kind of animal> ...').

    Headed by a word somebody can TYPE, which is not always the group id. Most
    ids are also words ('adopt', 'shrink') and read fine; 'remove_room' and
    'pause_time' are not, and headed a sheet written for someone who cannot
    read code with an internal key and an underscore. `word` says the typed
    one where they differ; dev/grammar_sheet_smoke.py checks every heading is
    really typeable, so this cannot quietly come back.
    """
    row = VERBS.get(group)
    if row is None:
        return None
    head = row.get("word") or group
    return " ".join([head] + [_slot_text(s) for s in row["slots"]]).strip()


def default_verb_notes():
    """{verb: the note the game ships with}. What seeds
    park_words/what_each_does.txt, and the fallback when it can't be read."""
    return {group: (row.get("note") or "") for group, row in VERBS.items()}


def _note_for(group, notes):
    """The note to print for `group` -- the player's if they have one, ours
    otherwise. An empty string means print none, which is how a note is
    turned off."""
    if notes is not None and group in notes:
        return notes[group]
    return VERBS.get(group, {}).get("note") or ""


def render_sheet(verb_words=None, width=78, notes=None):
    """The whole table as a plain-text sheet, for reading or hearing.

    `verb_words` is {word: group} (tff_vocab.verb_word_map(), or the player's
    live one). Each row shows the words that reach that verb, so the sheet
    reflects whatever is in park_words/actions.txt rather than a fixed list.
    """
    by_group = {}
    for word, group in (verb_words or {}).items():
        by_group.setdefault(group, []).append(word)

    out = [
        "WHAT YOU CAN SAY",
        "=" * width,
        "",
        "One line per thing the game does. <angle brackets> are for you to fill",
        "in; [square brackets] mean you can leave it out.",
        "",
        "The WORDS are yours -- they live in park_words/actions.txt and you can",
        "add, reword or turn off any of them. The SHAPES are the game's rules.",
        "",
        "This sheet is written by the game from its own table, so it can't drift",
        "out of date. If a verb changes, the line here changes with it.",
        "",
        "THE WORDS IN ANGLE BRACKETS",
        "-" * width,
    ]
    used = set()
    for row in VERBS.values():
        for _prep, kind, _req in row["slots"]:
            used.update(kind.split("|"))
    for key in sorted(used):
        short, meaning = SLOT_TYPES.get(key, (key, ""))
        out.append("  %-16s %s" % ("<%s>" % short, meaning))
    out += ["", "WHAT EACH ONE TAKES", "-" * width]

    for group in sorted(VERBS):
        out.append(shape(group))
        _n = _note_for(group, notes)
        if _n:
            out.append("    " + _n)
        others = sorted(w for w in by_group.get(group, []) if w != group)
        if others:
            out.append("    also: ")
            out[-1] = out[-1].rstrip()
            out += _wrap(others, "      ", width)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


if __name__ == "__main__":            # regenerate the sheet:
    import tff_vocab                  #   python tff_grammar.py > docs/grammar.txt
    print(render_sheet(tff_vocab.verb_word_map()), end="")


def reads_only(group):
    """Does this verb only READ something back, changing nothing?

    Declared here, on the verb, rather than as a list of verb names somewhere
    else -- a side list of "these verbs are special" is precedence growing
    back one verb at a time, which is what dev/verb_leak_smoke.py counts.

    Used mid-walkthrough: a bare verb normally means "I am done with these
    questions", which is right for 'look' or 'adopt' and exactly wrong for the
    few verbs a question sends you to go and consult.
    """
    row = VERBS.get(group) or {}
    return bool(row.get("reads_only"))


def render_help(verb_words=None, topic="", width=76, intro=None, notes=None):
    """The in-game 'help' text, built from the same table as the sheet.

    Hand-maintained help drifts. The block this replaced still advertised
    "breed all - every room at once" hours after that was deliberately retired,
    and listed fifteen verbs when the game had twenty-eight. The keeper, on the
    short list the game offers when it doesn't know a word: "Surely it should
    point you to help, the commands list is huge".

    With `topic`, answer about ONE verb instead of listing everything -- a
    twenty-eight line wall is the opposite of helpful when you wanted one thing.
    """
    by_group = {}
    for word, group in (verb_words or {}).items():
        by_group.setdefault(group, []).append(word)

    if topic:
        key = (topic or "").strip().lower()
        group = (verb_words or {}).get(key, key if key in VERBS else None)
        if group not in VERBS:
            return None
        out = [shape(group)]
        _n = _note_for(group, notes)
        if _n:
            out.append("  " + _n)
        others = sorted(w for w in by_group.get(group, []) if w != group)
        if others:
            out.append("  you can also say: " + ", ".join(others))
        return "\n".join(out)

    # `intro` lets the caller hand in the player's own wording (tff_play passes
    # the help_table_intro message). The sentence stays here as the fallback so
    # the sheet still has a first line when nothing is passed.
    lines = [intro or
             "Type a command in plain words. <angle brackets> are yours to fill "
             "in; [square brackets] can be left out.", ""]
    for group in sorted(VERBS):
        text = shape(group)
        note = _note_for(group, notes)
        if note and len(text) < 42:
            lines.append("  %-42s - %s" % (text, note))
        elif note:
            lines.append("  " + text)
            lines.append("      " + note)
        else:
            lines.append("  " + text)
    return "\n".join(lines)
