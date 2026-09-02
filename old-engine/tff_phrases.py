"""tff_phrases.py -- what you can SAY, as lines in a file.

The keeper, 2026-08-18, after an evening of the game refusing sentences it had
just printed at them:

    "There are infinite ways of saying things. There are a finite number of
     things the game can do. [...] just telling the game consult this file to
     see if this phrasing works is a hell of a better alternative."

They're right, and this is that file's reader.

HOW IT WORKS
------------
`park_words/phrasings.txt` holds one rule per line:

    turn off <switch> = mute <switch>
    put <creature> in <room> = move <creature> to <room>

The LEFT is a shape you're allowed to type. The RIGHT is a command the game
already understands. Say the left, and the game runs the right. That's the
whole mechanism -- a rewrite, not a second parser. Everything downstream is
untouched, so a rule can't break a verb; at worst it doesn't fire.

Adding a way to say something is now a LINE, not a branch in 12,000 lines of
Python. Translating the game is adding lines. A kidlet who says "put the cat
in the yard" gets a line, not a bug report.

WHY THE ANGLE BRACKETS ARE THE WHOLE TRICK
------------------------------------------
The thing the game has to know is small and finite -- is this word a creature,
a group of them, a room, a kind of room, a kind of animal, a place, a meter, a
number, a switch? That's the list. It doesn't grow when you name a cat Bramble
or invent a room called the Sunbeam Nook, because those are all still creatures
and rooms.

So a slot is CHECKED before a rule is allowed to fire. `<creature>` only
matches if the words there are actually one of your animals. This is what stops
a rule like `<switch> off` from eating `look at the cats off` -- 'look at the
cats' is not a switch, so the rule simply doesn't apply and the sentence carries
on to the ordinary path exactly as before.

Without that check a rewrite file would be a foot-gun: broad rules would quietly
swallow real commands, and the failure would look like the parser being mad
again. With it, an unmatched rule costs nothing.

WHAT THIS IS NOT, YET
---------------------
It sits IN FRONT of the existing parser rather than replacing it. Nothing is
removed. A line that doesn't match any rule goes exactly where it went before,
so this can only add sentences the game understands, never take one away.
"""

import re

import tff_vocab

PHRASES_FILE = "phrasings.txt"

# The finite list of things the game keeps track of. A slot name that isn't
# here is not a slot -- it's just a word in angle brackets, and the rule
# containing it never fires (rather than firing wrongly).
#
# Deliberately the same names as tff_grammar.SLOT_TYPES, because that table is
# the one that already describes what each verb takes.
SLOT_KINDS = (
    "creature", "group", "room", "roomtype", "animal", "place", "meter",
    "thing", "number", "switch", "onoff", "letter", "text",
)

# Shapes the game ships knowing. Every one of these was either dead before
# 2026-08-18 or reachable by exactly one sentence -- they are the phrasings a
# real park tried and was refused. Seeded as REAL LINES so they can be read,
# copied, translated, or turned off like anything else in park_words/.
SHIPPED_RULES = [
    ("turn off <switch>", "mute <switch>"),
    ("turn <switch> off", "mute <switch>"),
    ("<switch> off", "mute <switch>"),
    ("turn on <switch>", "unmute <switch>"),
    ("turn <switch> on", "unmute <switch>"),
    ("<switch> on", "unmute <switch>"),
    ("put <creature> in <room>", "move <creature> to <room>"),
    ("put <creature> into <room>", "move <creature> to <room>"),
    ("send <creature> to <room>", "move <creature> to <room>"),
    ("take <creature> to <room>", "move <creature> to <room>"),
    ("who lives in <room>", "list <room>"),
    ("who is in <room>", "list <room>"),
    ("what lives in <room>", "list <room>"),
    ("how big is <room>", "look <room>"),
    ("what is <room> for", "accepts <room>"),
    ("who can live in <room>", "accepts <room>"),
    ("<animal> live in <room>", "let <animal> live in <room>"),
    # The same sentence from the room's end. `let mice live in the grain bin`
    # has always worked; `let grain bin accept mice` answered "I don't know the
    # word 'let'" -- about a word it plainly knows, one line after obeying it.
    # Found in a real play log, and it is the shape a keeper reaches for when
    # they are thinking about the ROOM rather than the animal.
    #
    # `accepts <room>` (the read-only "what can live here?") is untouched: that
    # shape is verb-first, and these need a real ROOM in front, which the word
    # "accepts" is not. The slot check is what keeps them apart.
    ("let <room> accept <animal>", "let <animal> live in <room>"),
    ("let <room> accepts <animal>", "let <animal> live in <room>"),
    # NOT shipped, and this is why: a rule starting with a bare <room> slot has
    # no literal word anchoring it, so it competes for every line that begins
    # with something room-shaped. `<room> accepts <animal>` fired inside the
    # make-a-critter walkthrough and ate the answer to "where do they live",
    # which broke three checks in play_smoke that had nothing to do with it.
    #   ("<room> accepts <animal>", "let <animal> live in <room>"),
    #   ("<room> accept <animal>", "let <animal> live in <room>"),
    # The `let ...` forms above are safe because the literal 'let' anchors
    # them. A keeper who wants the bare form can still add it -- it is a line
    # in their own file -- and they will find out at once, which is not the
    # same as the game shipping it on by default.
    ("let <room> take <animal>", "let <animal> live in <room>"),
    ("make <room> bigger", "expand <room>"),
    # Areas are only visible by typing a COMPASS DIRECTION -- in a park that
    # has no compass, and says so in its own directions.txt. A direction is
    # what the park answers with "you're in X, in the woodland; nearby: ...",
    # which is exactly the question these ask, and nobody would guess to type
    # 'north' to ask it. `where can i go` answered "I don't know the word
    # 'where'" while a bare `where` worked perfectly well.
    ("where can i go", "north"),
    ("where can we go", "north"),
    ("where else can i go", "north"),
    ("what is nearby", "north"),
    ("what's nearby", "north"),
    # ...and the plain NOUN, which is what actually got typed. Added
    # 2026-08-26: the keeper asked `areas` twice in the play log and got "I
    # don't know the word 'areas'" both times, while the feature underneath it
    # worked perfectly -- `put the night sky in the upstairs` does what it says
    # and a compass word lists them. The rules above were written to fix
    # exactly this and stopped one word short of the obvious one. Asked, on
    # being shown it: "is there a text file already there I could add the word
    # to?" There is -- park_words/phrasings.txt, and `areas = north` works --
    # but nobody should have to learn that the target is `north`.
    #
    # `my areas` is here, and a comment saying it was broken was here first.
    # It said the rule "was written, tested, and did not fire -- something
    # upstream claims a leading `my`". None of that was true. The rule always
    # worked. What happened was that the reply is 314 characters long and opens
    # with the while-you-were-away news, and the scratch script being used to
    # replay it truncated at 400 while the grep only read the front. The answer
    # was in the reply the whole time, below the fold.
    #
    # Kept in full because it is the fifth measuring error of that same shape in
    # one session, and the only one that was ACTED on -- a working rule was
    # deleted on the strength of it. dev/recorded_session_smoke.py prints whole
    # replies, never fragments, for exactly this reason; a scratch instrument
    # written an hour later reintroduced the bug the smoke exists to avoid.
    # Restored when the keeper read the claim and said: "Why? go look, that's
    # weird."
    ("areas", "north"),
    ("my areas", "north"),
    ("list areas", "north"),
    ("what areas do i have", "north"),
    ("what areas are there", "north"),
    # The keeper typed this first and got "I couldn't find a room called 'type
    # sunbeam nook'" -- the natural phrasing dead-ended while the shorter one
    # worked, with nothing to say which it wanted. A line, not a branch.
    ("edit room type <roomtype>", "edit type <roomtype>"),
    ("edit the room type <roomtype>", "edit type <roomtype>"),
    ("make <room> bigger by <number>", "expand <room> by <number>"),
    ("give <room> <number> more slots", "expand <room> by <number>"),
    ("tell me about <animal>", "look <animal>"),
    # ...and the same sentence about ONE OF YOURS, which is what actually gets
    # typed. `tell me about <animal>` has shipped for a while, but <animal> is a
    # SPECIES slot -- so `tell me about cat` worked and `tell me about Cinders`
    # answered "I don't know the word 'tell'". Asking after a creature by name
    # is the commonest thing there is to ask, and every plain way of asking it
    # bounced off the front door while `look Cinders` -- the one phrasing nobody
    # reaches for first -- gave the whole warm paragraph.
    #
    # Safe to ship broad because a slot only fills if the words in it really
    # are that kind of thing (see `check` in _match): `describe Cinders` fires,
    # `describe` on its own does not, and neither does `describe the weather`.
    ("tell me about <creature>", "look <creature>"),
    ("describe <creature>", "look <creature>"),
    ("describe <room>", "look <room>"),
    # The plain sentence FIRST. A rule with more literal words is tried before
    # one with fewer (see the sort in `load`), and it has to be, because
    # <creature> is a trailing slot: it takes every word that is left. In
    # `how is everyone doing` it swallowed "everyone doing" whole, the resolver
    # was fuzzy enough to say yes, and the park answered "I couldn't tell what
    # 'doing' means in that group. Did you mean dog?" -- which is a worse reply
    # than the honest "I don't know the word 'how'" it replaced.
    #
    # Caught by dev/recorded_session_smoke.py, which is the only reason this is
    # written down and not shipped. The 87-turn session had typed exactly that
    # sentence, and nothing else in 120 smokes noticed.
    # The full sentences, because this file is consumed TWICE: by the
    # whole-line, slot-checked matcher in tff_phrases, and by the older PREFIX
    # rewriter in tff_play._load_phrasing_rewrites, which runs FIRST and knows
    # nothing about slots. A short literal rule used to eat the head of a
    # longer sentence -- `how is everyone` turned `how is everyone doing` into
    # `look doing`, and the park answered "Did you mean dog?".
    #
    # GUARDED since 2026-08-31: tff_play._whole_line_phrasings() keeps the
    # prefix pass off any line that is itself a whole rule, so the whole-line
    # reader gets it intact. dev/whole_sentence_phrasing_smoke.py holds it, and
    # was verified failing on the pre-fix code.
    #
    # Shipping the full sentences anyway, for two reasons that outlive the fix:
    # they are what actually gets typed, and the two readers are still two.
    # `how is everyone` on its own falls to `how is <creature>` below, where
    # "everyone" is a group the resolver knows.
    ("how is everyone doing", "look"),
    ("how is everybody doing", "look"),
    ("how are they doing", "look"),
    ("how are they all doing", "look"),
    ("how is <creature>", "look <creature>"),
    ("how are <creature>", "look <creature>"),
    ("what is <creature> like", "look <creature>"),
    ("what are <creature> like", "look <creature>"),
    ("what is a <animal>", "look <animal>"),
    ("call <creature> <text>", "rename <creature> to <text>"),
    # A room can keep a thing now (2026-09-01). The natural word for it is
    # `put` -- and `put` belongs to `move`, because `put Mittens in the nook`
    # and `put the night sky in the upstairs` both already work.
    #
    # These rules are how all three coexist without any of them being broken:
    # a slot only fills if the words in it really ARE that kind of thing, so
    # `put <thing> in <room>` cannot fire on a creature and the creature rule
    # cannot fire on a toy mouse. The gate decides, not the word order.
    #
    # This is also the first feature that DEPENDS on the `<thing>` slot
    # working. It did not, from the day it was written until 2026-08-31 -- the
    # gate called its resolver with the arguments the wrong way round and
    # answered no to everything. Any of these lines would have looked ignored.
    # See dev/thing_slot_smoke.py.
    # `put` belongs to `move` -- `put Mittens in the nook` and `put the night
    # sky in the upstairs` both already work -- so these do not steal the word.
    # The <thing> slot does the discriminating: it only fills for something you
    # actually own, so a creature or a room can never match here, and `keep`
    # re-reads the whole sentence itself to find the relation and the holder.
    #
    # The holder is <text> rather than <room> because it can be a room OR a
    # thing already in one ("put the mouse on the mat"). `keep` resolves it,
    # room first. One rule per relation word is verbose, but they are DATA --
    # a keeper who wants "put X atop Y" adds a line and it works.
    ("put <thing> in <text>", "keep <thing> in <text>"),
    ("leave <thing> in <text>", "keep <thing> in <text>"),
    ("place <thing> in <text>", "keep <thing> in <text>"),
    ("put <thing> into <text>", "keep <thing> into <text>"),
    ("leave <thing> into <text>", "keep <thing> into <text>"),
    ("place <thing> into <text>", "keep <thing> into <text>"),
    ("put <thing> on <text>", "keep <thing> on <text>"),
    ("leave <thing> on <text>", "keep <thing> on <text>"),
    ("place <thing> on <text>", "keep <thing> on <text>"),
    ("put <thing> on top of <text>", "keep <thing> on top of <text>"),
    ("leave <thing> on top of <text>", "keep <thing> on top of <text>"),
    ("place <thing> on top of <text>", "keep <thing> on top of <text>"),
    ("put <thing> under <text>", "keep <thing> under <text>"),
    ("leave <thing> under <text>", "keep <thing> under <text>"),
    ("place <thing> under <text>", "keep <thing> under <text>"),
    ("put <thing> underneath <text>", "keep <thing> underneath <text>"),
    ("leave <thing> underneath <text>", "keep <thing> underneath <text>"),
    ("place <thing> underneath <text>", "keep <thing> underneath <text>"),
    ("put <thing> behind <text>", "keep <thing> behind <text>"),
    ("leave <thing> behind <text>", "keep <thing> behind <text>"),
    ("place <thing> behind <text>", "keep <thing> behind <text>"),
    ("put <thing> beside <text>", "keep <thing> beside <text>"),
    ("leave <thing> beside <text>", "keep <thing> beside <text>"),
    ("place <thing> beside <text>", "keep <thing> beside <text>"),
    ("put <thing> next to <text>", "keep <thing> next to <text>"),
    ("leave <thing> next to <text>", "keep <thing> next to <text>"),
    ("place <thing> next to <text>", "keep <thing> next to <text>"),
    ("put <thing> above <text>", "keep <thing> above <text>"),
    ("leave <thing> above <text>", "keep <thing> above <text>"),
    ("place <thing> above <text>", "keep <thing> above <text>"),
    ("put <thing> below <text>", "keep <thing> below <text>"),
    ("leave <thing> below <text>", "keep <thing> below <text>"),
    ("place <thing> below <text>", "keep <thing> below <text>"),
    ("put <thing> in front of <text>", "keep <thing> in front of <text>"),
    ("leave <thing> in front of <text>", "keep <thing> in front of <text>"),
    ("place <thing> in front of <text>", "keep <thing> in front of <text>"),
    ("put <thing> inside <text>", "keep <thing> inside <text>"),
    ("leave <thing> inside <text>", "keep <thing> inside <text>"),
    ("place <thing> inside <text>", "keep <thing> inside <text>"),

    ("take <thing> out of <room>", "take <thing> from <room>"),
    ("get <thing> from <room>", "take <thing> from <room>"),
    ("what is in <room>", "look <room>"),
    ("what's in <room>", "look <room>"),
]


def _seed_text():
    L = [
        "# What you can SAY, and what it does.",
        "#",
        "# Each line is:   a shape you can type = a command the game knows",
        "#",
        "#   put <creature> in <room> = move <creature> to <room>",
        "#   turn off <switch> = mute <switch>",
        "#",
        "# Say the left, and the game runs the right. That's all it is. If a",
        "# line here is wrong, nothing breaks -- the sentence just carries on",
        "# to the ordinary way of understanding it.",
        "#",
        "# The words in <angle brackets> are the finite kinds of thing the",
        "# game keeps track of. They are CHECKED, so a rule only fires when",
        "# the words really are that kind of thing:",
        "#",
        "#   <creature>  one of your animals, by name",
        "#   <group>     several of them -- 'all the cats', 'the elder ones'",
        "#   <room>      a room of yours, by name",
        "#   <roomtype>  a kind of room -- 'indoor', 'aviary'",
        "#   <animal>    a kind of animal -- 'cat', 'glimmer'",
        "#   <place>     the village, the den, the park",
        "#   <meter>     something a room needs -- 'water', 'food'",
        "#   <thing>     something from your pockets",
        "#   <number>    a number",
        "#   <switch>    something that can be quieted or switched",
        "#   <onoff>     on, or off",
        "#   <text>      your own words -- a name, a description",
        "#",
        "# A slot may only be used on the right if it appears on the left.",
        "#",
        "# Turn a shipped line off by repeating its left side:",
        "#   <switch> off = off",
        "#",
        "# Lines starting with # are ignored. Works next turn.",
        "#",
        "# --- The ones the game ships with ---",
    ]
    for left, right in SHIPPED_RULES:
        L.append("%s = %s" % (left, right))
    L += ["#", "# --- Your own go below ---", ""]
    return "\n".join(L)


_TOKEN = re.compile(r"<([a-z_]+)>")
_CACHE = {"key": None, "data": None}


def _parse_side(text):
    """'put <creature> in <room>' -> ['put', ('creature',), 'in', ('room',)].

    A slot is a 1-tuple so it can never be confused with a literal word, no
    matter what somebody types between the brackets."""
    out = []
    for word in (text or "").split():
        m = _TOKEN.fullmatch(word)
        out.append((m.group(1),) if m else word.lower())
    return out


def load(vocab_dir, seed=True):
    """[(left_tokens, right_tokens), ...] from park_words/phrasings.txt.

    Sorted so the most SPECIFIC rule is tried first -- most literal words wins,
    then longest. 'turn off <switch>' has to beat '<switch> off' when both
    could match, or a rule with one literal word decides a sentence that a
    rule with two was written for."""
    from pathlib import Path
    path = Path(vocab_dir) / PHRASES_FILE
    if seed:
        tff_vocab.seed_file(path, _seed_text())
    try:
        st = path.stat()
        # Size as well as the clock. Keying on the modified time ALONE means
        # two edits inside the same tick of it look like no edit at all -- and
        # the person most likely to save this file twice in a row is somebody
        # trying a line, not liking it, and fixing it. They'd conclude the file
        # doesn't work.
        key = (str(path), st.st_mtime_ns, st.st_size)
    except OSError:
        key = (str(path), None, None)
    if _CACHE["key"] == key and _CACHE["data"] is not None:
        return _CACHE["data"]
    rules, off = [], set()
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        raw = _seed_text()
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        left, right = line.split("=", 1)
        left, right = left.strip(), right.strip()
        if not left:
            continue
        if right.lower() in tff_vocab.OFF_TARGETS:
            off.add(left.lower())
            continue
        lt, rt = _parse_side(left), _parse_side(right)
        # A slot on the right that isn't on the left can never be filled, and
        # would put a literal "<room>" into the command. Drop the rule rather
        # than run it: a half-filled rewrite is worse than none.
        have = {t[0] for t in lt if isinstance(t, tuple)}
        if any(t[0] not in have for t in rt if isinstance(t, tuple)):
            continue
        if any(t[0] not in SLOT_KINDS for t in lt if isinstance(t, tuple)):
            continue
        rules.append((left.lower(), lt, rt))
    rules = [(lt, rt) for left, lt, rt in rules if left not in off]
    rules.sort(key=lambda r: (-sum(1 for t in r[0] if not isinstance(t, tuple)),
                              -len(r[0])))
    _CACHE["key"], _CACHE["data"] = key, rules
    return rules


def _match(tokens, words, check):
    """Fit `words` to `tokens`, returning {slot: phrase} or None.

    Slots take as FEW words as they can, so the literal words after them get
    their chance -- 'put <creature> in <room>' must not let <creature> swallow
    the 'in'. A trailing slot takes whatever is left.

    `check(kind, phrase)` is what makes a broad rule safe: a slot only fills if
    the words in it really are that kind of thing."""
    def go(ti, wi, bound):
        if ti == len(tokens):
            return dict(bound) if wi == len(words) else None
        tok = tokens[ti]
        if not isinstance(tok, tuple):
            if wi < len(words) and words[wi].lower() == tok:
                return go(ti + 1, wi + 1, bound)
            return None
        kind = tok[0]
        last = ti == len(tokens) - 1
        for take in range(1, len(words) - wi + 1):
            if last and wi + take != len(words):
                continue
            phrase = " ".join(words[wi:wi + take])
            if not check(kind, phrase):
                continue
            got = go(ti + 1, wi + take, dict(bound, **{kind: phrase}))
            if got is not None:
                return got
        return None
    return go(0, 0, {})


def rewrite(text, check, vocab_dir):
    """The command `text` really means, or None if no rule applies.

    `check(kind, phrase)` answers "are those words really a <kind>?" -- see
    tff_play._phrase_check, which asks the game's own resolvers. Returns None
    for anything unmatched, and the caller carries on exactly as before, so
    this can only ever ADD sentences the game understands.
    """
    words = (text or "").strip().split()
    if not words:
        return None
    for left, right in load(vocab_dir):
        bound = _match(left, words, check)
        if bound is None:
            continue
        out = " ".join(bound[t[0]] if isinstance(t, tuple) else t
                       for t in right)
        if out.strip().lower() == text.strip().lower():
            return None          # a rule that rewrites to itself is a no-op
        return out
    return None
