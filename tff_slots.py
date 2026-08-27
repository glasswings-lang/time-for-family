"""tff_slots.py -- the dumb reader that fills in an action's blanks.

The keeper, 2026-08-18, having gone and looked at Hearthkeep beside this:

    "I feel like the engine is trying to do way too much of the decision
     making here."

They're right, and this is the first piece of doing something about it.

THE DIFFERENCE, IN ONE PARAGRAPH
--------------------------------
Hearthkeep's engine does not know what feeding is. An action DECLARES what it
takes, and a small dumb reader fills the blanks in. TFF's verbs each read their
own words, in their own order, with their own private handling of 'to' and
'into' and sex words and articles -- seventeen of them, six different orders,
which is measured by dev/raw_phrase_smoke.py and is why the same word gets two
different answers depending which verb you put in front of it.

The shapes are already written down: tff_grammar.VERBS says `adopt` takes an
<animal> and optionally a <room> after 'into'. That table has always DESCRIBED
the code. This module is what lets it DRIVE the code instead.

WHAT THIS IS
------------
`read(shape, phrase, resolve)` takes a verb's declared shape and the words the
player typed after the verb, and hands back the slots filled in -- resolved
into real things, not text. It does the peeling every verb used to do for
itself: prepositions, articles, the little words.

It has no opinions. It does not know what an animal is; it asks `resolve`,
which is the game's own single lookup. A verb that reads its slots from here
cannot invent a private precedence, because it never sees the raw words.

    slots = read(GRAMMAR["adopt"]["slots"], "mossling into the glade", resolve)
    slots.value("animal")   -> "mossling"
    slots.value("room")     -> {the glade room dict}
    slots.missed()          -> [] , or [(kind, the words that didn't resolve)]

WHAT IT DELIBERATELY DOESN'T DO
-------------------------------
It does not write the refusal. A verb's messages are the good part of this
codebase -- the ones that say what to do next -- and they stay where they are.
This only removes the guessing underneath them.
"""


class Slot:
    """One blank in an action's shape, and what went into it."""

    __slots__ = ("index", "prep", "kinds", "required", "text", "kind", "value")

    def __init__(self, index, prep, kinds, required):
        self.index = index
        self.prep = prep
        self.kinds = tuple(kinds)
        self.required = required
        self.text = ""          # the words that landed here, as typed
        self.kind = None        # which of `kinds` they turned out to be
        self.value = None       # the resolved thing itself

    @property
    def name(self):
        """What to call this slot: its first kind. 'creature|group' -> creature."""
        return self.kinds[0]

    def __repr__(self):
        return "<Slot %s=%r -> %r>" % (self.name, self.text, self.kind)


class Slots:
    """The filled-in blanks of one command."""

    def __init__(self, slots):
        self._slots = list(slots)

    def __iter__(self):
        return iter(self._slots)

    def by_kind(self, kind):
        """The slot that WANTED this kind, filled or not. None if the shape
        has no such blank -- which is a question about the action, not about
        what was typed."""
        for s in self._slots:
            if kind in s.kinds:
                return s
        return None

    def value(self, kind):
        """What came out AS that kind -- or None.

        Asking a blank that could hold several kinds "what's the group?" must
        answer nothing when a creature is what landed there. Returning
        whatever won regardless of what was asked is the same confusion this
        whole refactor is removing, one level down."""
        s = self.by_kind(kind)
        return s.value if s is not None and s.kind == kind else None

    def text(self, kind):
        s = self.by_kind(kind)
        return s.text if s is not None else ""

    def got(self, kind):
        """Did something real land in this blank?"""
        return self.value(kind) is not None

    def missed(self):
        """[(kind, the words)] for every blank that had words in it that
        didn't resolve. An EMPTY blank is not a miss -- saying nothing is not
        the same as saying something wrong, and the two want different
        answers ('adopt which animal?' vs 'I don't know a mosling')."""
        return [(s.name, s.text) for s in self._slots
                if s.text and s.value is None]

    def empty(self, kind):
        """Nothing was typed for this blank at all."""
        s = self.by_kind(kind)
        return s is None or not s.text


def _prep_positions(words, preps):
    """Where each preposition sits in `words`, as {lowered word: index}.

    First occurrence wins: 'move Salt to the room to the left' splits at the
    first 'to', which is the one doing the grammatical work."""
    seen = {}
    for i, w in enumerate(words):
        low = w.lower().strip(".,!?")
        if low in preps and low not in seen:
            seen[low] = i
    return seen


def read(shape, phrase, resolve, synonyms=None, strip_lead=None,
         normalise=None):
    """Fill in an action's blanks from the words after its verb.

    `shape`    -- [(preposition or None, "kind" or "kind|kind", required)],
                  straight out of tff_grammar.VERBS[verb]["slots"].
    `phrase`   -- everything the player typed after the verb.
    `resolve`  -- resolve(kind, text) -> the real thing, or None.
    `synonyms` -- {declared preposition: (other words that mean it)}, so the
                  table can say 'into' while a player says 'to'. Prepositions
                  are WORDS, and words are the player's; the table only names
                  one of them.
    `strip_lead` -- strip_lead(text) -> text with articles and little words
                  peeled off the front. The game already owns that; this
                  module must not grow a second opinion about what 'the' is.
    `normalise` -- normalise(kind, text) -> text, run before resolving and
                  written back, so what a slot HOLDS is what it was understood
                  as. Peeling belongs to the KIND, not to the verb that
                  happened to need it first: 'adopt female dog' and 'move the
                  female dog' want the same peel, and only one of them used to
                  get it. A slot that normalises away to nothing is EMPTY --
                  which is why "adopt someone new" asks which animal instead
                  of trying to learn 'someone new' as a species.

    Returns a `Slots`. Never raises for a miss -- a miss is an answer the verb
    has a much better sentence for than this module ever could. Resolvers that
    raise (a did-you-mean, an ambiguity) are let through untouched: those are
    questions for the player, not failures.
    """
    synonyms = synonyms or {}
    strip_lead = strip_lead or (lambda t: t)
    normalise = normalise or (lambda kind, text: text)

    slots = [Slot(i, prep, str(kinds).split("|"), req)
             for i, (prep, kinds, req) in enumerate(shape)]
    words = (phrase or "").strip().split()

    # Which words could split the phrase: every declared preposition plus the
    # player's own words for it.
    wanted = {}
    for s in slots:
        if not s.prep:
            continue
        for w in (s.prep,) + tuple(synonyms.get(s.prep, ())):
            wanted[w.lower()] = s

    found = _prep_positions(words, set(wanted))
    # Cut the phrase at each preposition that actually turned up, left to
    # right, so the words in front of the first one belong to the bare slot.
    cuts = sorted((i, w) for w, i in found.items())
    bare = words[:cuts[0][0]] if cuts else list(words)
    for n, (at, word) in enumerate(cuts):
        end = cuts[n + 1][0] if n + 1 < len(cuts) else len(words)
        wanted[word].text = strip_lead(" ".join(words[at + 1:end]))

    for s in slots:
        if not s.prep and not s.text:
            s.text = strip_lead(" ".join(bare))
            break

    for s in slots:
        if not s.text:
            continue
        s.text = normalise(s.kinds[0], s.text)
        if not s.text:
            continue
        for kind in s.kinds:
            got = resolve(kind, s.text)
            if got is not None:
                s.kind, s.value = kind, got
                break

    return Slots(slots)
