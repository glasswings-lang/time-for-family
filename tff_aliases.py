"""Per-player room name-lists -- the "translation layer."

Each player teaches the game their OWN names for rooms, and those names are
private to them, so two players never collide over what a room is "really"
called (Rozaya's "the cat cottage" and a friend's "kitty room" both point at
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


def _room_names(save_path):
    try:
        data = json.loads(Path(save_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [r.get("name", "") for r in data.get("rooms", []) if r.get("name")]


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
        return None, ("A few rooms match '%s' (%s) -- name just one."
                      % (ref, ", ".join(subs)))
    if names:
        return None, ("I don't see a room called '%s'. Your rooms are: %s."
                      % (ref, ", ".join(names)))
    return None, "There aren't any rooms yet to name."


def handle_remember(save_path, store_path, player, text):
    m = _REMEMBER.match(text or "")
    if not m:
        return None
    room_ref, nickname = m.group(1).strip(), m.group(2).strip()
    canonical, err = _resolve_room_name(save_path, room_ref)
    if err:
        return err
    data = _load(store_path)
    data.setdefault(player, {})[nickname.lower()] = canonical
    _save(store_path, data)
    return "Got it -- from now on \"%s\" means %s, just for you." % (
        nickname, canonical)


_LEAD_ARTICLE = re.compile(r"^(?:the|a|an)\s+", re.I)


def translate(store_path, player, text):
    data = _load(store_path)
    mine = data.get(player, {})
    if not mine or not text:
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
        pat = r"(?:\b(?:the|a|an)\s+)?" + re.escape(core)
        out = re.sub(pat, mine[nick], out, flags=re.I)
    return out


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
