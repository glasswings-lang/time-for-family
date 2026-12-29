"""Per-player room name-lists -- the "translation layer."

Each player teaches the game their OWN names for rooms, and those names are
private to them, so two players never collide over what a room is "really"
called (the keeper's "the cat cottage" and a friend's "kitty room" both point at
Indoor 1, each only for the player who taught it). Stored next to the park as
<park>.aliases.json:

    { "<player>": { "<nickname, lowercased>": "<real room name>" } }

A front end (the server, or the local console) calls two things per command,
in order:

    handle_remember(save_path, store_path, player, text)
        -> a reply string if this WAS a "remember <room> as <name>" (it's now
           stored), else None -- meaning "not a remember, run it normally".

    translate(store_path, player, text)
        -> the text with THIS player's nicknames rewritten to real room names,
           so "care for the cat cottage" becomes "care for Indoor 1" before the
           game ever sees it. The game engine stays blissfully name-agnostic.
"""

import json
import re
from pathlib import Path


def _line(key, default, **kw):
    """A player-visible line from announcements, with the code as fallback.

    Room nicknames are a per-player thing the server owns, so this module is
    neither the text layer nor the GUI -- same position tff_carer is in, and
    the same answer. tff_announcements imports nothing, so this adds no
    dependency to a module that deliberately has almost none."""
    try:
        import tff_announcements as _A
        out = _A.format_announcement(key, **kw)
        if out:
            return out
    except Exception:
        pass
    try:
        return default.format(**kw)
    except Exception:
        return default

# "remember Indoor 1 as the cat cottage" / "call Indoor 1 as the cottage"
_REMEMBER = re.compile(r"^\s*(?:remember|call|name)\s+(.+?)\s+as\s+(.+?)\s*$", re.I)


def _store_path(save_path):
    return str(save_path) + ".aliases.json"


def _load(store_path):
    try:
        return json.loads(Path(store_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(store_path, data):
    try:
        Path(store_path).write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass


def _room_names(save_path, creatures=False):
    try:
        data = save_path if isinstance(save_path, dict) else json.loads(
            Path(save_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    there = data.get("rooms", [])
    if creatures:
        there = [c for r in there for c in r.get("creatures", [])] + data.get(
            "village", []) + data.get("den", [])
    return [r.get("name", "") for r in there if r.get("name")]


def _resolve_room_name(save_path, ref):
    """Match a player's room reference to a real room name: exact
    (case-insensitive) first, then a unique substring either way. Returns
    (canonical_name, None) or (None, friendly_error)."""
    ref = ref.strip()
    names = _room_names(save_path)
    low = ref.lower()
    for n in names:
        if n.lower() == low:
            return n, None
    subs = [n for n in names if low in n.lower() or n.lower() in low]
    if len(subs) == 1:
        return subs[0], None
    if len(subs) > 1:
        return None, _line("nickname_many_rooms",
                           "A few rooms match '{ref}' ({rooms}) -- name just "
                           "one.", ref=ref, rooms=", ".join(subs))
    if names:
        return None, _line("nickname_no_such_room",
                           "I don't see a room called '{ref}'. Your rooms "
                           "are: {rooms}.", ref=ref, rooms=", ".join(names))
    return None, _line("nickname_no_rooms_yet",
                       "There aren't any rooms yet to name.")


# Asking to SEE your own room names. Bare 'remember' used to explain the
# syntax and nothing else, so there was no way to find out what you had
# already taught it -- and a name you can't list is a name you can't audit.
_LIST_NAMES = re.compile(
    r"^\s*(?:remember|nicknames?|my (?:room )?names?|"
    r"what do i call (?:things|rooms|them)?)\s*[?.!]?\s*$", re.I)


def handle_remember(save_path, store_path, player, text):
    if _LIST_NAMES.match(text or ""):
        return my_nicknames(save_path, store_path, player)
    m = _REMEMBER.match(text or "")
    if not m:
        # The list says 'forget <name>', and nothing did it.
        drop = re.match(r"\s*forget\s+(.+?)[\s.!?]*$", text or "", re.I)
        data = _load(store_path)
        key = _LEAD_ARTICLE.sub("", drop.group(1).lower()) if drop else ""
        for nick in list(data.get(player) or ()):
            if key and _LEAD_ARTICLE.sub("", nick) == key:
                room = data[player].pop(nick)
                _save(store_path, data)
                return _line("nickname_forgotten",
                             'Forgotten. "{nickname}" doesn\'t mean {room} any '
                             "more.", nickname=nick, room=room)
        return None
    room_ref, nickname = m.group(1).strip(), m.group(2).strip()
    canonical, err = _resolve_room_name(save_path, room_ref)
    if err:
        return err
    data = _load(store_path)
    data.setdefault(player, {})[nickname.lower()] = canonical
    _save(store_path, data)
    return _line("nickname_saved",
                 "Got it -- from now on \"{nickname}\" means {room}, just "
                 "for you.", nickname=nickname, room=canonical)


_LEAD_ARTICLE = re.compile(r"^(?:the|a|an)\s+", re.I)


def translate(store_path, player, text, save_path=None):
    """Rewrite THIS player's nicknames into real room names, before the game
    sees the line.

    `save_path` (or the park itself, already read) is what keeps a nickname in its place, and it matters more than
    it looks. Two rules, both learned the hard way on a real park:

      * A nickname NEVER beats a real room. 'the house' is a room. It was also
        a fragment of the nickname 'the cat house', so `go to the house` was
        rewritten to `go Indoor 1` -- a room that had been renamed months
        earlier -- and the park truthfully answered "there's no room called
        'Indoor 1'" about a command the player never typed. Worse, the play log
        records the line AFTER rewriting, so the evidence said they'd typed
        something they hadn't.
      * A nickname pointing at a room that no longer exists is DEAD and is
        skipped. Renaming a room used to strand every nickname for it, and a
        dead nickname doesn't merely stop working -- it actively eats the
        sentence and hands the game a room that isn't there.

    Without `save_path` neither check can run, and the old behaviour stands --
    so a caller that hasn't got the park is no worse off than before."""
    data = _load(store_path)
    mine = data.get(player, {})
    if not mine or not text:
        return text
    if save_path is not None:
        real = {n.lower() for n in _room_names(save_path)}
        # Dead nicknames first: they can only do harm.
        mine = {k: v for k, v in mine.items() if str(v).lower() in real}
        if not mine:
            return text
        # A real room named anywhere in the line means the player is using the
        # park's own words. Leave them alone.
        low = (text or "").lower()
        # Whole words only -- a room called "the yard" must not be
        # found inside "the yardstick".
        edge = chr(92) + "b"
        if any(re.search(edge + re.escape(n) + edge, low) for n in real):
            return text
    out = text
    # Longest nicknames first, so "the cat cottage" wins over "the cat".
    for nick in sorted(mine, key=len, reverse=True):
        # Article-agnostic: a nickname stored as "the cat house" also matches
        # "cat house" (and vice versa). People drop the "the" constantly, and a
        # nickname that only works with the exact article is a trap.
        core = _LEAD_ARTICLE.sub("", nick.strip())
        if not core:
            continue
        # Whole words: 'the pen' isn't the start of Penny.
        pat = r"(?:\b(?:the|a|an)\s+)?(?<!\w)%s(?!\w)" % re.escape(core)
        out = re.sub(pat, lambda _m, nick=nick: mine[nick], out, flags=re.I)
    if out != text:
        return out
    # Nothing matched in full. If this is 'go <something>' and that something is
    # a fragment of exactly one nickname, take it -- the argument has to be a
    # place, and matching the WHOLE argument (not a piece of it) is what keeps
    # this from firing on 'go and pet the cats'.
    parts = out.strip().split(None, 1)
    if len(parts) == 2 and parts[0].lower().strip(".,!?") in _PLACE_VERBS:
        arg = parts[1].strip()
        low = arg.lower()
        if low.startswith("to "):       # 'go TO browny'
            arg = arg[3:].strip()
        nick = _fragment_nickname(mine, arg)
        if nick:
            return "%s %s" % (parts[0], mine[nick])
    return out


# Words that unambiguously want a PLACE next. A fragment of a nickname is only
# accepted after one of these, and that restriction is the whole safety margin:
# 'the cat house' shortens to 'cat', and a blind fragment pass would rewrite
# 'pet all cats' into 'pet all Indoor 1s'. After 'go', a bare word can only be
# somewhere you are trying to stand.
try:                                    # tff_vocab is dependency-free by design
    import tff_vocab as _vocab
    _PLACE_VERBS = frozenset(_vocab.VERB_GROUPS.get("go", ()))
except Exception:                       # never let a vocab problem break aliases
    _PLACE_VERBS = frozenset(("go", "goto", "enter", "visit"))


def _fragment_nickname(mine, arg):
    """The one nickname whose words `arg` is a fragment of, or None.

    Real room names have always matched on a fragment -- 'go mossling' finds
    'mossling forest' -- while a NICKNAME had to be typed almost in full. That
    is backwards: the names a person chose themselves are the ones they shorten,
    so the strict matching landed exactly where it was least wanted. Someone
    whose room answers to 'the browny place' types 'go browny' and is told there
    is no such room, by a park that had just called it that.

    Whole words only, so 'brown' doesn't reach 'the browny place' by half a
    word and 'own' doesn't reach it from the middle. Ambiguous fragments return
    None and are left alone, so the game's own "which one did you mean?" gets
    its turn rather than us guessing between two of someone's own names.
    """
    want = _LEAD_ARTICLE.sub("", (arg or "").strip().lower()).strip()
    if not want:
        return None
    hits = []
    for nick in mine:
        core = _LEAD_ARTICLE.sub("", nick.strip().lower()).strip()
        if not core:
            continue
        if want == core:
            return nick                 # exact -- the normal path handles it
        words = core.split()
        if want in words or want in [" ".join(words[i:j])
                                     for i in range(len(words))
                                     for j in range(i + 1, len(words) + 1)]:
            hits.append(nick)
    if len(hits) == 1:
        return hits[0]
    return None


def untranslate(store_path, player, text):
    """The mirror of translate(): rewrite the REAL room names in the game's
    reply back into THIS player's own nicknames, so the park answers in the
    words they taught it -- 'Cared for everyone in Indoor 1' becomes '... in
    the cat cottage'. Per-player, so a friend still reads the reply in their
    own names (or the real ones). This is the missing half of the rename: the
    input side already hears their nickname; this makes the game say it back.

    Longest real names first (and a word boundary) so 'Indoor 1' is never
    half-matched inside 'Indoor 10'. If a player taught several nicknames for
    one room, the most recently taught wins -- their latest intent."""
    data = _load(store_path)
    mine = data.get(player, {})
    if not mine or not text:
        return text
    # real room name -> the nickname to show (later entries overwrite earlier,
    # so the newest nickname for a room is the one that displays).
    display = {}
    for nick, canonical in mine.items():
        display[canonical] = nick
    out = text
    for canonical in sorted(display, key=len, reverse=True):
        out = re.sub(r"\b" + re.escape(canonical) + r"\b", display[canonical], out)
    return out


def rename_room(save_path, old_name, new_name):
    """Carry every player's nicknames across a room rename.

    Without this a rename strands them, and a stranded nickname is not merely
    useless -- `translate` used to rewrite the line INTO the vanished name, so
    the park answered "there's no room called 'Indoor 1'" about a command
    nobody typed. Silent for months, because the play log records the line
    AFTER rewriting.

    Best effort and never raises: a nickname is a convenience, and no rename
    should fail because of one."""
    if not old_name or not new_name or old_name == new_name:
        return 0
    store = _store_path(save_path)
    data = _load(store)
    moved = 0
    for player, mine in list(data.items()):
        if not isinstance(mine, dict):
            continue
        for nick, target in list(mine.items()):
            if str(target).lower() == str(old_name).lower():
                mine[nick] = new_name
                moved += 1
    if moved:
        _save(store, data)
    return moved


def my_nicknames(save_path, store_path, player):
    """'the cottage -> Indoor 1' for this player, as a plain readable line.

    The keeper asked for it: "it would be nice to have a way to see the connection
    between a nickname and the room it's talking about -- for administrative
    purposes and also just to get oriented if it's been six months."

    Dead ones are shown too, and SAID to be dead. A name pointing nowhere is
    the single most useful thing this list can tell you, and hiding it is how
    one sat unnoticed since the day rooms became renameable."""
    mine = _load(store_path).get(player) or {}
    if not mine:
        return _line("nicknames_none",
                     "You haven't given any room a name of your own yet. Say: "
                     "remember <room> as <your name for it>.")
    real = {n.lower(): n for n in _room_names(save_path)}
    live, dead = [], []
    for nick in sorted(mine):
        target = str(mine[nick])
        if target.lower() in real:
            live.append('"%s" means %s' % (nick, real[target.lower()]))
        else:
            dead.append('"%s" (it pointed at %s, which is gone)'
                        % (nick, target))
    out = _line("nicknames_yours", "Your own names for rooms: {names}.",
                names="; ".join(live)) if live else _line(
        "nicknames_none_live", "None of your room names point anywhere just now.")
    if dead:
        out += " " + _line(
            "nicknames_dead",
            "These don't point anywhere any more: {names}. Say 'forget <name>' "
            "to drop one, or 'remember <room> as <name>' to point it "
            "somewhere.", names="; ".join(dead))
    return out

