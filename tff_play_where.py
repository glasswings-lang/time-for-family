"""Where you are standing, and what you were in the middle of.

The second bucket, after `tff_play_turn`. The keeper's picture of the problem, and
the one this whole refactor answers:

    "instead of having marbles of a specific type sorted into each bucket so
     that they're easier to find, and then we can just pull from whatever
     bucket, they're all just kinda mixed up in one... But why not go out to
     the store and get other containers for each type of marble?"

WHAT KIND OF MARBLE THIS IS
---------------------------
Everything here belongs to the PLAYER rather than to the park. Two halves of
one idea:

  * **where you're standing** -- a room, the village, the den, or out in the
    park -- and the words a player may use for those places
    (`park_words/places.txt`, surfaced not hard-coded);
  * **what the game last asked you** -- the half-finished walkthrough, the
    open did-you-mean, the editor session.

Both are per-player, both are keyed by `_session_key`, and both are read at the
start of a turn and written at the end of it. On a shared park they are the
only state that is yours alone; the park itself belongs to everybody.

WHY IT HAD TO COME OUT BEFORE THE VERBS
---------------------------------------
Measured before it was written, not guessed. `care` alone reached up into this
group four times (`_here_from_state`, `_here_kind`, `_here_room`,
`_place_kind_only`), and so do looking, going and building. Lifting `care` out
first would have left those reaches pointing back UP into `tff_play` -- which
is the mistake both earlier splits made, and the reason that file is tangled
rather than merely large.

Measured the other way too: this group reaches back up into `tff_play` **not at
all**. It stands entirely on `tff_play_core`, `tff_play_turn` and the engine,
so it can sit underneath every verb with nothing above it.

Two names came down with it because they are the same kind of thing and were
sitting in the wrong place:

  * `_session_key` ("whose turn is this") lived in `tff_play_authoring`, which
    is a module of WALKTHROUGHS -- and was reached from `tff_play` only because
    the injection at the bottom of that file happens to put it back. Now in
    `tff_play_core`, below both.
  * `_cap` (capitalise the first letter) is word-shaping, which is what
    `tff_play_core` is for. Four callers across three different buckets.

Depends only on `tff_engine`, `tff_play_core` and `tff_play_turn`. Reaches back
into nothing.
"""

import difflib

import tff_engine
import tff_vocab
from tff_play_core import (_den_name, _known_species_names, _resolve_room,
                           _say, _seed_file, _session_key, _strip_lead,
                           _village_name, _vocab_places_path,
                           _PLACES_TEMPLATE,
                           # the paging machinery's own floor-level parts
                           _PAGE_SIZE, _load_view_words, _render_page,
                           _view_lead_noise)
from tff_play_turn import _load, _save_later

# The engine is reached through the MODULE (`tff_engine.find_room(...)`), never
# bound in with `from tff_engine import find_room`. Same rule as
# `tff_play_turn`: a bound import takes a private copy at import time, so
# anything that later swaps the engine's function is invisible here and this
# module quietly goes on calling the old one. `play_smoke` caught exactly that
# shape within an hour of `tff_play_turn` existing -- the park saved correctly
# every time, and nothing watching could see that it had stopped going through
# the door everyone else watches.

__all__ = [
    "_here_from_state", "_here_room", "_set_here", "_here_kind",
    "_here_place_label", "_here_place_name",
    "_load_place_words", "_resolve_place", "_place_kind_only",
    "_PLACE_KINDS",
    "get_player_state", "set_player_state", "awaiting_answer",
    "_QUESTION_FIELDS",
    "_get_pending", "_set_pending", "_ask_learn_species",
    "_paginate", "_advance_page", "_view_remainder",
    "_set_page_session", "_get_page_session", "_some_of_help",
    "_get_edit_session", "_set_edit_session",
]


# ----- where you're standing -------------------------------------------- #

def _here_from_state(state, who=""):
    """The room id this player is standing in, read straight from the state
    dict we already hold (no extra load). Per-player, like every other pending
    interaction, so two people on a shared park keep their own spot."""
    pending = state.get("_here")
    if isinstance(pending, dict) and "_by_player" in pending:
        return (pending.get("_by_player") or {}).get(_session_key(who))
    return pending


def _here_room(state, who=""):
    """The room dict this player is standing in, or None (they're 'in the park',
    or their room was deleted since -- either way, no current room)."""
    rid = _here_from_state(state, who)
    if not rid:
        return None
    return tff_engine.find_room(state, rid)


def _set_here(save_path, where, who=""):
    """Move this player's standing spot to `where` -- a room id, or the string
    'village' / 'den', or None to step out to the park. Persists per-player."""
    set_player_state(save_path, "_here", where, who)


# Place words -- what the player calls the village, the den, and the park --
# are SURFACED, not hard-coded, exactly like room nicknames: they live in
# park_words/places.txt so a non-coder can add their own ("the safe place =
# village") without opening a .py file. An earlier version of this block called
# these "core, not modder content" and froze them in sets -- that WAS the bug.
# Player-facing words belong in a file. dev/vocab_surfacing_smoke.py now guards
# against re-freezing them.
_PLACE_KINDS = ("village", "den", "park")




def _load_place_words():
    """Read park_words/places.txt: 'word = place' per line -> {word_lower: kind}
    where kind is village / den / park. Seeded on first access; the file wins;
    read fresh each call; blank/comment/unknown-kind lines skipped. On a read
    error, falls back to the built-in words so play never breaks."""
    path = _vocab_places_path()
    _seed_file(path, _PLACES_TEMPLATE)
    out = {}
    try:
        raw = tff_vocab.word_text(path)
    except OSError:
        return {"village": "village", "sanctuary": "village", "den": "den",
                "nursery": "den", "park": "park", "grounds": "park",
                "outside": "park"}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        word, kind = line.split("=", 1)
        word = _strip_lead(word.strip().lower(), ("the", "a", "an")).strip()
        kind = kind.strip().lower()
        if word and kind in _PLACE_KINDS:
            out[word] = kind
    return out


def _here_kind(state, who=""):
    """Where this player is standing, as (kind, place):
      ('room', room_dict)          -- in a room
      ('village', None) / ('den', None) -- in the village / the den
      ('park', None)               -- out in the park (or their room is gone).
    The park is never None here: 'not in a chosen room' IS a place (the park),
    and a since-deleted room drops you back to it. Callers switch on the kind
    string; nothing should read the park as 'nowhere'."""
    ref = _here_from_state(state, who)
    if ref in ("village", "den"):
        return ref, None
    if ref:
        room = tff_engine.find_room(state, ref)
        if room is not None:
            return "room", room
    return "park", None


def _here_place_label(state, kind, place):
    """A plain-English name for where you're standing, for a message."""
    if kind == "room":
        return place["name"]
    if kind == "village":
        return _village_name(state)
    if kind == "den":
        return _den_name(state)
    return "the park"


def _resolve_place(state, phrase):
    """Resolve a 'go' target to a place: ('room', room) | ('village', None) |
    ('den', None) | ('park', None) | (None, None). The village / den match their
    built-in words OR the player's custom name (the built-in words never stop
    working, so you can't lock yourself out); 'the park' / 'grounds' / 'outside'
    resolve to the park; otherwise it's a room (via _resolve_room, which may
    raise _Ambiguous). (None, None) means genuinely-not-found."""
    kind = _place_kind_only(state, phrase)
    if kind:
        return kind, None
    room = _resolve_room(state, phrase)   # may raise _Ambiguous
    if room is not None:
        return "room", room
    return None, None


def _place_kind_only(state, phrase):
    """The place a phrase names -- 'village' / 'den' / 'park' -- via the surfaced
    place words (park_words/places.txt) or a custom place name, WITHOUT resolving
    rooms. None if it isn't a place word. Callers that must not trip room
    did-you-mean (care(), so 'pet <typo-room>' still asks about the room) use
    this instead of the full _resolve_place."""
    low = _strip_lead((phrase or "").strip().lower(), ("the", "a", "an")).strip()

    def _named(name):
        return _strip_lead((name or "").strip().lower(), ("the", "a", "an")).strip()
    kind = _load_place_words().get(low)
    if kind == "village" or low == _named(_village_name(state)):
        return "village"
    if kind == "den" or low == _named(_den_name(state)):
        return "den"
    if kind == "park":
        return "park"
    return None


def _here_place_name(state, who=""):
    """What 'here' NAMES for this player -- a room's name, or the village's or
    den's, or '' when they're out in the park.

    The village and the den are places you can stand in ('go to the village'
    works and says so), but they aren't rows in state['rooms'], so the room
    lookup came back empty for them. The result was a park that agreed you
    were in the village when you asked plainly, and denied it the moment you
    said 'here': a bare 'here' listed the village, while 'look here' and 'pet
    everyone here' both answered "you're out in the park, so 'here' isn't
    anywhere yet." Two different ideas of where you were standing.
    """
    rid = _here_from_state(state, who)
    if not rid:
        return ""
    if rid == "village":
        return _village_name(state)
    if rid == "den":
        return _den_name(state)
    room = tff_engine.find_room(state, rid)
    return room.get("name", "") if room else ""


# ----- what the game last asked you ------------------------------------- #

def get_player_state(save_path, field, who=""):
    """Read THIS player's half-finished interaction stored under `field`.

    Every one of these -- the editor, both authoring walkthroughs, the
    did-you-mean retry -- used to be a single value on the SAVE, so on a
    shared park whoever spoke next answered whatever question was open. A
    kin's cron `> care for everyone` could answer "what should the name be?",
    and another player's unrelated "yes" could confirm someone else's
    did-you-mean and teach the game a wrong word permanently.

    Old saves hold a bare value from before this was per-player; it's handed
    to whoever asks next rather than stranded."""
    try:
        pending = _load(save_path).get(field)
    except Exception:
        return None
    if not pending:
        return None
    if isinstance(pending, dict) and "_by_player" in pending:
        return (pending.get("_by_player") or {}).get(_session_key(who))
    return pending


# The pending states that mean "the game asked this player something and is
# waiting for the answer". `_pending_page` is deliberately NOT one of them: it
# is a bookmark saying which page of a long list you last read, not a question.
# Counting it would make every paged `look` look like an open form, and the
# thing this exists to inform -- a kin's per-turn move ceiling -- would stop
# applying to anyone who had ever read a second page.
_QUESTION_FIELDS = ("_pending_species", "_pending_room", "_pending_edit",
                    "_pending_room_offer", "_pending_learn")


def awaiting_answer(save_path, who=""):
    """Is the game holding an open question for this player?

    A kin part-way through the twelve-question make-a-creature walkthrough is
    not wandering around the park -- it is filling in a form the game asked it
    to fill in. The harness that limits how many moves a kin may take per turn
    had no way to tell those apart, so a species could never be finished in one
    turn: the allowance ran out halfway, every time, and the half-made animal
    was lost when the kin was prompted back in and started over.

    Per-player, so one player's open question never makes another player's turn
    look like an answer. Best-effort: an unreadable save answers False, because
    the cost of guessing wrong here is a kin that never stops, and the cost of
    guessing wrong the other way is only the ceiling it already had."""
    try:
        return any(get_player_state(save_path, f, who=who)
                   for f in _QUESTION_FIELDS)
    except Exception:
        return False


def set_player_state(save_path, field, value, who=""):
    """Open/close THIS player's interaction under `field`, leaving everyone
    else's untouched."""
    state = _load(save_path)
    pending = state.get(field)
    if not (isinstance(pending, dict) and "_by_player" in pending):
        by = {}
        if pending:
            by[""] = pending          # migrate a pre-per-player value
        pending = {"_by_player": by}
    by = pending.setdefault("_by_player", {})
    key = _session_key(who)
    if value:
        by[key] = value
    else:
        by.pop(key, None)
    if by:
        state[field] = pending
    else:
        state.pop(field, None)
    _save_later(state)


# ----- the question the park is holding for you ------------------------- #
# Thin named wrappers over the player-state above, plus the one question that
# more than one verb needs to ask: "I don't know that word -- which animal is
# it?" `adopt`, `care` and `let live` all ask it, so it belongs under all three
# rather than inside whichever one you happened to type. And it IS this
# module's second half: a question the park asked and is waiting on.

def _get_pending(save_path, who=""):
    return get_player_state(save_path, "_pending_learn", who)


def _set_pending(save_path, pending, who=""):
    set_player_state(save_path, "_pending_learn", pending, who)


def _ask_learn_species(save_path, token, orig_text, who=""):
    names = _known_species_names()
    guess = difflib.get_close_matches(token, names, n=1, cutoff=0.72)
    suggest = guess[0] if guess else None
    _set_pending(save_path, {"kind": "species", "token": token,
                             "orig": orig_text, "suggest": suggest}, who)
    if suggest:
        return _say("dym_species",
                    "I don't know '{token}' yet -- did you mean '{suggest}'? Say "
                    "yes (or the right animal) and I'll remember it.",
                    token=token, suggest=suggest)
    return _say("dym_species_list",
                "I don't know '{token}' yet. My animals are: {options}. Tell me "
                "which one '{token}' is and I'll remember it.",
                token=token, options=", ".join(names))


# ----- what you were mid-way through: a page ---------------------------- #
# Paging moved here 2026-08-31. It reads and writes per-player session state
# (`get_player_state`), which lives in this module, so it cannot go further
# down than this -- and it does not want to. This module is 'where you're
# standing, and what you were mid-way through', and a list you are halfway
# down is exactly the second half of that sentence.
#
# Five callers wanted it and they were not all one bucket: `_look`,
# `list_group`, `_rooms_overview` and `_memorial_view` are looking, but
# `_settings_overview` is settings. A mechanism two buckets need belongs
# underneath both.

def _set_page_session(save_path, session, who=""):
    set_player_state(save_path, "_pending_page", session, who)


def _get_page_session(save_path, who=""):
    return get_player_state(save_path, "_pending_page", who)


def _paginate(save_path, who, title, rows, footer=""):
    """Show the first page of `rows` and remember the rest for 'next'.

    Long lists used to end one of two ways, both of which lost you creatures:
    a roll-call capped at 15 with '...and 23 more' (those 23 unreachable
    unless you could invent a filter that isolated them), or -- for the
    village -- no cap at all, dumping 59 lines in one breath. Neither is
    usable in a park that's actually been played for a while.

    `footer` is a block of summary/nudge lines shown ONCE, under the rows on
    the first page (and on a single-page or 'all' view) -- not repeated on every
    page turn, so a screen reader hears it once, not on every 'next'.
    """
    if len(rows) <= _PAGE_SIZE:
        _set_page_session(save_path, None, who)
        if not rows:
            base = "%s: nobody yet." % title
            return base + ("\n\n" + footer if footer else "")
        body = "\n".join(["%s (%d):" % (title, len(rows))] + list(rows))
        return body + ("\n\n" + footer if footer else "")
    session = {"title": title, "rows": list(rows), "page": 0, "footer": footer}
    _set_page_session(save_path, session, who)
    return _render_page(session, 0)


def _some_of_help(session, page):
    """A few whole help pages at a time, never cut in the middle."""
    rows, n = session["rows"], session["help_pages"]
    last = (page + 1) * n >= len(rows)
    return "\n\n".join(rows[page * n:(page + 1) * n] + [
        _say("help_no_more", "That's all of the help.") if last else
        _say("help_more", "Say next for more.")])


def _advance_page(save_path, session, direction, who=""):
    """Handle 'next' / 'back a page' / 'all' against the stored list."""
    rows = session.get("rows") or []
    if session.get("help_pages"):
        step = {"next": 1, "all": 0}.get(direction, -1)
        page = max(0, int(session.get("page", 0) or 0) + step)
        if page * session["help_pages"] >= len(rows):
            return _say("help_no_more", "That's all of the help.")
        session["page"] = page
        _set_page_session(save_path, session, who)
        return ("\n\n".join(rows) if direction == "all"
                else _some_of_help(session, page))
    if direction == "all":
        _set_page_session(save_path, None, who)
        title = session.get("title") or "The list"
        body = "\n".join(["%s (%d), all of them:" % (title, len(rows))]
                         + list(rows))
        footer = session.get("footer")
        return body + ("\n\n" + footer if footer else "")
    page = int(session.get("page", 0) or 0)
    pages = max(1, (len(rows) + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = page + 1 if direction == "next" else page - 1
    if page >= pages:
        return ("That's the end of the list -- say 'back a page' to go back, "
                "or 'all' to see the whole thing at once.")
    if page < 0:
        return ("You're on the first page already -- say 'next' for more.")
    session["page"] = page
    _set_page_session(save_path, session, who)
    return _render_page(session, page)


def _view_remainder(phrase):
    """Whatever follows a view word, as a search term: 'memorial Bramble' ->
    'Bramble'. The view word itself may be any of the player's own words for
    that view (park_words/views.txt), so it's matched rather than assumed."""
    words = (phrase or "").strip().split()
    if not words:
        return ""
    views = _load_view_words()
    # Drop leading words for as long as they're view words / filler.
    i = 0
    while i < len(words):
        w = words[i].lower().strip(".,!?")
        if w in views or w in _view_lead_noise():
            i += 1
            continue
        break
    return " ".join(words[i:]).strip(" .,!?")


# ----- a walkthrough you were mid-way through --------------------------- #
# Moved down from tff_play_authoring 2026-08-31. Two consumers, not one: the
# authoring walkthroughs AND the settings editor, which is a different bucket.
# A wrapper two buckets need belongs under both -- and this module already owns
# the same shape of thing in _get_pending / _set_pending.
def _get_edit_session(save_path, who=""):
    return get_player_state(save_path, "_pending_edit", who)


def _set_edit_session(save_path, session, who=""):
    set_player_state(save_path, "_pending_edit", session, who)

