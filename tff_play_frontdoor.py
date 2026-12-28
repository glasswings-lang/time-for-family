"""The front door -- turning what was typed into something the parser can read.

WHAT KIND OF MARBLE THIS IS
---------------------------
Everything that happens to a line BEFORE any verb sees it: mending the little
spelling slips the keeper has taught, peeling "please can you" off the front,
whole-line question forms, the natural-phrasing rewrites from
`park_words/phrasings.txt`, spotting a verb that is more than one word, and the
gate that decides whether the words in a rule's `<slot>` really are that kind
of thing.

Nothing in here decides what a command DOES. It decides what the command IS.

THE GATE IS THE LOAD-BEARING PART
----------------------------------
`_phrase_check` is what makes a broad rewrite rule safe. Without it a line like
`<switch> off` would swallow real commands, and the failure would look like the
parser going mad again. Every answer it gives comes from the game's OWN
resolver for that kind -- one kind, one answer, one place -- which is the
opposite of the disease `dev/raw_phrase_smoke.py` measures elsewhere.

It is also where a real bug lived, from the day it was written until
2026-08-31: the `<thing>` branch called `_resolve_gift_item(state, p)` when the
resolver takes `(phrase, stock)`. Arguments the wrong way round, the resulting
AttributeError swallowed by this function's own `except Exception: return
False`, and so the gate answered a calm confident NO to every thing a player
owned -- meaning any rule written with `<thing>` never fired, silently, while
the seed text in `phrasings.txt` offers `<thing>` as a slot you may write.
Guarded now by `dev/thing_slot_smoke.py`. **A broad `except` around a resolver
turns a crash into a wrong answer, and a wrong answer here is invisible.**

TWO READERS, STILL
------------------
`phrasings.txt` is read twice: `tff_phrases` matches a whole line and
understands slots; `_load_phrasing_rewrites` here matches only the FRONT of a
line and cannot see them. The prefix one runs first, so
`_whole_line_phrasings` exists to keep it off any line that is itself a whole
rule. That is a guard, not a fix -- the duplication is recorded as a loose end
in docs/design/the-next-big-pieces.md.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import re

import tff_engine
import tff_phrases
import tff_vocab
from tff_play_core import *          # noqa: F401,F403
import tff_play_core
from tff_play_turn import _load
from tff_play_where import *         # noqa: F401,F403
from tff_play_who import *           # noqa: F401,F403
# The gate asks the settings bucket what counts as a dial, because
# "turn that off" can mean a kind of noise OR one of the park's numbers.
from tff_play_settings import _setting_words

# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import giftable_items`. A bound import takes a private copy
# at import time, so anything that later swaps the engine's function is
# invisible here and this module quietly calls the old one.

__all__ = [
    "_normalize_input", "_phrase_rewrite", "_phrase_check",
    "_load_phrasing_rewrites", "_phrase_pattern", "_whole_line_phrasings",
    "_raw_phrasing_pairs", "_multiword_verb", "_starts_with_a_move", "_load_question_map",
    "_load_politeness_re", "_load_spelling_fixes", "_strip_front_tokens",
    "_parse_count_suffix",
    "_POLITENESS_CACHE", "_QUESTIONS_CACHE",
]


_POLITENESS_CACHE = {"mtime": None, "data": None}


_QUESTIONS_CACHE = {"mtime": None, "data": None}


def _load_spelling_fixes():
    """Read park_words/spellings.txt (seed on first access): 'wrong = right' per
    line -> {wrong_lower: right}. Extends the shipped _DEFAULT_SPELLING_FIXES so
    a player can teach their OWN keyboard's slips in plain text. Read fresh each
    call, so an edit lands on the very next line."""
    fixes = dict(_DEFAULT_SPELLING_FIXES)
    path = _vocab_spellings_path()
    _seed_file(path, _spellings_template())
    try:
        raw = tff_vocab.word_text(path)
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
        raw = tff_vocab.word_text(path)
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


def _raw_phrasing_pairs():
    """(phrase, verb) straight out of phrasings.txt, uncompiled. The shipped
    list if the file can't be read -- same fallback as the prefix loader."""
    path = _vocab_phrasings_path()
    _seed_file(path, _phrasings_template())
    try:
        raw = tff_vocab.word_text(path)
    except OSError:
        return list(tff_play_core.shipped_phrasings())
    pairs = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        phrase, verb = line.split("=", 1)
        phrase, verb = phrase.strip().lower(), verb.strip().lower()
        if phrase and verb:
            pairs.append((phrase, verb))
    return pairs or list(tff_play_core.shipped_phrasings())


def _whole_line_phrasings():
    """The left-hand sides in phrasings.txt that are a COMPLETE sentence.

    `phrasings.txt` has two readers. `tff_phrases.rewrite` matches a whole line
    and understands `<creature>`; `_load_phrasing_rewrites` above matches only
    the FRONT of a line, knows nothing about slots, and runs FIRST -- so a short
    rule bites the head off a longer sentence. Shipping `how is everyone` turned
    `how is everyone doing` into `look doing`, and the park then answered "I
    couldn't tell what 'doing' means. Did you mean dog?".

    The whole-line reader already handles all of these correctly. The only thing
    that stopped it was that the line never arrived intact. So this is not a
    third parser -- it is a list of lines the prefix pass must keep its hands
    off, and nothing else. Same precedent as `_load_question_map`, which is
    whole-line for exactly this reason and sits ten lines above the call site.

    Multi-word literals only. A one-word rule (`visit = go`) is SUPPOSED to
    rewrite the head of `visit the house`, and rules carrying `<slot>` or
    `[a|b]` markers are patterns rather than sentences.
    """
    out = set()
    for phrase, _verb in _raw_phrasing_pairs():
        if "<" in phrase or "[" in phrase or "|" in phrase:
            continue
        if len(phrase.split()) > 1:
            out.add(phrase)
    return out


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


def _starts_with_a_move(text):
    """Is this line somebody doing something? Shipped words, taught ones and
    the ones more than a word long. An answer to a question isn't."""
    first = ((text or "").split() or [""])[0].lower().strip(".,!?;")
    return (first in _known_verb_tokens_now()
            or first in _effective_aliases().get("verbs", {})
            or _multiword_verb(text) is not None)


def _strip_front_tokens(phrase, tokens):
    """Peel leading whitespace-split tokens off `phrase` while they're in
    `tokens` (a lowercase set/tuple). Returns the remainder, stripped."""
    words = phrase.split()
    i = 0
    while i < len(words) and words[i].lower().strip(".,!?") in tokens:
        i += 1
    return " ".join(words[i:]).strip()


def _parse_count_suffix(text):
    """Split a trailing amount off a room phrase: 'indoor 1 by 8' ->
    ('indoor 1', 8, None); 'indoor 1 to 16' -> ('indoor 1', 1, 16). No suffix
    -> (text, 1, None). Only matches a NUMBER after the word, so it never eats
    a room name.

    The words come from park_words/amounts.txt, not from this pattern. They
    were 'by' and 'to' written into two regexes here, which is the SECOND place
    they lived -- expand() had its own pair -- so a keeper who added a word to
    the file got it working in one phrasing and not the other. One rule, one
    place to read it from."""
    amounts = _load_amount_words()
    numbers = _number_words()
    m = re.search(r"\s+(%s)\s+(\d+|%s)\s*$"
                  % tuple("|".join(map(re.escape, ws)) for ws in (amounts, numbers)),
                  text, re.I)
    if m:
        n = m.group(2).lower()
        n = numbers[n] if n in numbers else int(n)
        head = text[:m.start()].strip()
        if amounts.get(m.group(1).lower()) == "total":
            return head, 1, n
        return head, n, None
    return text.strip(), 1, None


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
            # `_resolve_creature` returns a PAIR -- (creature, where) -- and
            # says "not found" as `(None, None)`. A tuple is never None, so
            # `is not None` was True for every phrase ever passed here, and
            # this gate said yes to a beeswax candle stub. Any rule whose slot
            # is a <creature> therefore matched anything at all: `put <x> in
            # <room>`, `send <x> to <room>`, `take <x> to <room>`.
            #
            # Found 2026-09-01, the same day and the same function as the
            # `<thing>` bug, and the same shape of mistake: **a gate that
            # cannot say no is not a gate.** The check is the first element,
            # which is the creature; `where` is allowed to be None, because a
            # creature in the village has no room.
            return _resolve_creature(state, p)[0] is not None
        if kind == "room":
            return _resolve_room(state, p) is not None
        if kind == "roomtype":
            return _resolve_room_type(p) is not None
        if kind == "animal":
            return _resolve_species(p) is not None
        if kind == "place":
            # Same pair-shaped answer, same fault: ('room', room) on a hit and
            # (None, None) on a miss, so the tuple was always truthy-not-None.
            return _resolve_place(state, p)[0] is not None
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
            # `_resolve_gift_item(phrase, stock)` -- and it was called
            # `(state, p)`, which is those two arguments the wrong way round.
            # The park state is not a phrase, so the first line of the resolver
            # raised AttributeError, the `try` above swallowed it, and this
            # check answered False for EVERY thing -- including things the
            # player was holding. A rule using `<thing>` therefore never fired,
            # silently, while phrasings.txt's own seed text offers `<thing>` as
            # one of the slots you may write. Fixed 2026-08-31; found while
            # moving the front door into its own bucket, by asking what a
            # `_resolve_gift_item` reach was doing in the parser at all.
            #
            # The `if "_resolve_gift_item" in globals()` guard that used to sit
            # here went with it. It could only ever be False if this module had
            # been half-imported, and what it actually did was make a broken
            # call look like a defensive one.
            # `low` is the phrase with articles peeled, and it must be
            # non-empty: the slot matcher probes SHORT spans first, so it asks
            # this gate about "the" -- which the resolver's substring fallback
            # found inside "weathered postcard" and "clothes peg" and raised an
            # ambiguity on, killing the whole command.
            if not low:
                return False
            try:
                return _resolve_gift_item(
                    low, tff_engine.giftable_items(state)) is not None
            except (_DidYouMean, _Ambiguous):
                # AMBIGUITY MUST NOT ESCAPE FROM A PROBE, but it is still a
                # YES. The matcher tries short spans first, so it asks about
                # "the bell" before "bell on a string", and "bell" really is
                # ambiguous between two things you own. Letting the exception
                # escape killed the whole sentence at the first guess, when the
                # next guess was exact.
                #
                # Answering False instead was the first fix and it was too
                # blunt: a genuinely ambiguous name then matched nothing at
                # all, and the player got "I don't know the word 'bestow'" --
                # blaming the verb for a question about the noun.
                #
                # True is right. Those words ARE a thing; which one is a
                # question, and the matcher can still backtrack past this span
                # if the rest of the rule does not fit. The VERB resolves the
                # phrase again and raises there, where the whole sentence is
                # known to have been understood.
                return True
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
    #
    # And 'ty' can be a whole NAME: 'pet Ty' petted everybody, and 'rename Otis
    # to Miss Ty' made him Miss.
    _ty = ("" if len(t.split()) < 3 or tff_vocab.verb_word_map().get(
        t.split()[0].lower()) == "rename" else "|ty")
    t = re.sub(r"(?:[\s,]+(?:please|thanks|thank\s+you%s))?[\s.!?]*$" % _ty,
               "", t, flags=re.I).strip()
    # Whole-line "what can I build / adopt" questions -> a catalog command.
    # Every one of them, shipped and player-added alike, comes from
    # park_words/questions.txt now (see _load_question_map). Whole-line match,
    # so a phrase here can never eat part of a real command.
    _own = _load_question_map().get(t.strip().lower().strip(" .,!?"))
    if _own:
        return _own
    # A line that IS a whole rule goes through untouched, so the whole-line
    # reader (tff_phrases.rewrite, later in _run_command) gets it intact. The
    # prefix pass below would otherwise eat its front -- see
    # _whole_line_phrasings for the sentence that caught this.
    if t.strip().lower().strip(" .,!?") in _whole_line_phrasings():
        return t
    # So does a line that starts with something they taught: 'visit with' means
    # what they said it means, not 'go'.
    _said = _multiword_verb(t)
    if _said and _said[0] in _effective_aliases().get("verbs", {}):
        return t
    # Simple prefix rewrites first (park_words/phrasings.txt), then the
    # complex whole-line question forms that still live in code.
    for pat, repl in _load_phrasing_rewrites():
        if pat.match(t):
            t = pat.sub(repl, t, count=1).strip()
            break
    return t or (text or "").strip()
