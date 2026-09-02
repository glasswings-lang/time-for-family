"""tff_parse.py -- the scoped parser core. Reads a line by its SHAPE.

A MUD reads a line by its SHAPE and looks every word up in editable tables:
verb, then object(s) joined by little words, with a name winning over a type
word. This module is that reader, built as pure functions so it can be proven
in isolation (dev/parser_smoke.py).

**WIRED IN, and this header said otherwise for a long time.** It used to open
"ISOLATED / NOT YET WIRED IN", describing the wiring as a later careful step.
That stopped being true and nothing said so. It is live in six places today:
`tff_play` calls `parse()` three times and `resolve_reference()` once, and
`tff_play_core` calls `resolve_reference()` for the rule that a room's own NAME
beats a type word buried inside it -- which is why "the front yard" is one room
and not every outdoor room. Corrected 2026-08-26, found by the keeper asking to be
walked through what every file actually does: reading the file disagreed with
the file's own first line.

What it has NOT done is replace the verb-dispatch and resolver cascade in
`tff_play` -- that was the old plan, and those resolvers now live in
`tff_play_who`. Whether they should fold into this module is an open question,
not a pending step.

Dependency-light on purpose: imports only tff_vocab, and takes the live world as
a plain `scope` dict, so it stays headless and testable. See
docs/design/every-word-in-a-file.md (read the resume ledger first).

--- The shape of a parse -------------------------------------------------------

parse(text) -> {
    "verb":       canonical action group ("move", "look", ...) or None,
    "verb_word":  the raw first word if it was a verb, else None,
    "rest":       everything after the verb, verbatim (for handlers that still
                  want the raw tail during the gradual cutover),
    "objects":    [ Phrase, ... ]  -- one for a single-object verb, two for a
                  "<verb> A <sep> B" verb, in order,
    "separator":  the joining word used to split two objects, or None,
}
Phrase = {
    "raw":        the object text as typed (original case; for names),
    "head":       raw with a leading article/preposition/possessive peeled,
    "quantifier": an int if the phrase led with a count word/digit, else None,
}

Resolution of a Phrase against the world (name > kind > group) is
resolve_reference() below -- it embodies the same precedence that fixed the
front yard: a real name always wins over a type word buried in it.
"""

import re

import tff_vocab

_WORD_RE = re.compile(r"[A-Za-z0-9']+")


def tokenize(text):
    """Split a line into word tokens, keeping original case (names need it) and
    apostrophes ("it's"), dropping punctuation. Classification lowercases as it
    compares, so case is preserved for display/names without affecting matching."""
    return _WORD_RE.findall(text or "")


def classify(token, *, verb_map=None, kind_map=None, number_words=None):
    """The word-classes a token belongs to, as a set of strings. A word can be
    several things at once ('wild' is a kind-word AND a possible name); the
    parser and the scope decide which wins. Classes: 'verb', 'number', 'kind',
    'separator', 'noise'. (No class means it's a plain content word -- most
    likely part of a name.)"""
    verb_map = verb_map if verb_map is not None else tff_vocab.verb_word_map()
    number_words = (number_words if number_words is not None
                    else tff_vocab.NUMBER_WORDS)
    low = (token or "").lower().strip(".,!?")
    out = set()
    if low in verb_map:
        out.add("verb")
    if low.isdigit() or low in number_words:
        out.add("number")
    if kind_map and low in kind_map:
        out.add("kind")
    if low in tff_vocab.OBJECT_SEPARATORS:
        out.add("separator")
    if low in tff_vocab.LEADING_NOISE:
        out.add("noise")
    return out


def _peel_leading_noise(tokens, little_words=None):
    """Drop leading article/preposition/possessive words from a token list.

    `little_words` is the player's file-backed set when a caller passes one;
    the built-in is only the fallback, so a park playing in another language
    peels its own articles rather than English ones."""
    little_words = (little_words if little_words is not None
                    else tff_vocab.LEADING_NOISE)
    i = 0
    while i < len(tokens) and tokens[i].lower().strip(".,!?") in little_words:
        i += 1
    return tokens[i:]


def _peel_quantifier(tokens, number_words):
    """If `tokens` leads with a count (a digit, a number word, or 'a couple of'),
    return (count, remaining_tokens); else (None, tokens)."""
    if not tokens:
        return None, tokens
    first = tokens[0].lower().strip(".,!?")
    if first.isdigit():
        return max(1, int(first)), tokens[1:]
    if first in number_words:
        return number_words[first], tokens[1:]
    if first == "couple" and len(tokens) > 1 and tokens[1].lower() == "of":
        return 2, tokens[2:]
    return None, tokens


def _make_phrase(tokens, number_words, little_words=None):
    """Build a Phrase from a run of object tokens: peel a leading article/prep,
    then a leading quantifier; keep both the raw and the article-stripped head."""
    raw = " ".join(tokens).strip()
    body = _peel_leading_noise(tokens, little_words)
    quant, body = _peel_quantifier(body, number_words)
    return {"raw": raw, "head": " ".join(body).strip(), "quantifier": quant}


def _split_two_objects(tokens, joining_words=None):
    """Split "A <sep> B" on the LAST separator (matching how rename/convert use
    rfind(' to ') so a name containing a little word survives). Returns
    (left_tokens, sep_word, right_tokens), or (tokens, None, None) if no sep."""
    joining_words = (joining_words if joining_words is not None
                     else tff_vocab.OBJECT_SEPARATORS)
    last = None
    for i, tok in enumerate(tokens):
        if tok.lower().strip(".,!?") in joining_words:
            last = i
    if last is None:
        return tokens, None, None
    return tokens[:last], tokens[last].lower().strip(".,!?"), tokens[last + 1:]


def parse(text, *, verb_map=None, kind_map=None, number_words=None,
          little_words=None, joining_words=None):
    """Read one line into the structured command described in the module
    docstring. Pure: pass merged, file-aware maps in (verb_map, kind_map,
    number_words) at wire-in time; they default to the built-ins here."""
    verb_map = verb_map if verb_map is not None else tff_vocab.verb_word_map()
    number_words = (number_words if number_words is not None
                    else tff_vocab.NUMBER_WORDS)
    little_words = (little_words if little_words is not None
                    else tff_vocab.LEADING_NOISE)
    joining_words = (joining_words if joining_words is not None
                     else tff_vocab.OBJECT_SEPARATORS)
    raw_tokens = tokenize(text)
    result = {"verb": None, "verb_word": None, "rest": "",
              "objects": [], "separator": None}
    if not raw_tokens:
        return result

    first = raw_tokens[0].lower().strip(".,!?")
    if first in verb_map:
        result["verb"] = verb_map[first]
        result["verb_word"] = raw_tokens[0]
        rest_tokens = raw_tokens[1:]
    else:
        rest_tokens = raw_tokens          # unknown/absent verb: all is object
    result["rest"] = " ".join(rest_tokens).strip()

    if not rest_tokens:
        return result

    if result["verb"] in tff_vocab.TWO_OBJECT_VERBS:
        left, sep, right = _split_two_objects(rest_tokens, joining_words)
        if sep is not None:
            result["separator"] = sep
            result["objects"] = [
                _make_phrase(left, number_words, little_words),
                _make_phrase(right, number_words, little_words)]
            return result
        # No separator typed yet (e.g. bare 'move Mittens'): one object so far.
    result["objects"] = [_make_phrase(rest_tokens, number_words,
                                      little_words)]
    return result


# --- scoped reference resolution (name > kind > group) --------------------

def _name_key(name):
    """Article-agnostic match form: 'the front yard' and 'front yard' share a
    key, so a real name resolves whichever way it's typed."""
    return re.sub(r"^(?:the|a|an)\s+", "", (name or "").strip().lower()).strip()


def resolve_reference(phrase, scope):
    """Resolve an object phrase (its 'head' or 'raw') against the things in
    `scope`, with ONE explicit precedence -- the rule that fixed the front yard:

      1. a room whose NAME matches (article-agnostic, whole-name)   -> ("room", room)
      2. a PLACE word (village / den / park + synonyms)             -> ("place", id)
      3. a CREATURE whose name matches                              -> ("creature", name)
      4. a bare KIND word (the whole phrase IS a type word)         -> ("room_type", tid)
      5. nothing        -> ("none", None)

    A real name always wins over a type word buried inside it, because names are
    tried first and the kind test is whole-phrase only. `scope` is plain data:
      {"rooms": [{"name","type","id"}], "creatures": [name,...],
       "places": {word: id}, "kind_words": {word: type_id}}
    Ambiguity/did-you-mean are the caller's to layer on; this returns the first,
    highest-precedence hit (and, for rooms, flags multiple same-key names)."""
    text = phrase.get("head") if isinstance(phrase, dict) else phrase
    text = (text or "").strip()
    if not text:
        return ("none", None)
    key = _name_key(text)
    low = text.lower()

    rooms = scope.get("rooms", [])
    hits = [r for r in rooms
            if _name_key(r.get("name", "")) == key or r.get("id") == text]
    if len(hits) == 1:
        return ("room", hits[0])
    if len(hits) > 1:
        return ("ambiguous", [r.get("name", "") for r in hits])

    places = scope.get("places", {})
    if low in places or key in places:
        return ("place", places.get(low, places.get(key)))

    for name in scope.get("creatures", []):
        if _name_key(name) == key or name.lower() == low:
            return ("creature", name)

    kind_words = scope.get("kind_words", {})
    tid = tff_vocab.resolve_kind(text, kind_words, whole_only=True)
    if tid:
        return ("room_type", tid)

    return ("none", None)
