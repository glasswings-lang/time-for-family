"""Settings -- the handful of numbers the park runs on, and editing them by name.

WHAT KIND OF MARBLE THIS IS
---------------------------
Showing the park's settings, walking you through changing one, turning the
words you type ("four times slower", "5%", "sixty") into a value, and letting
you teach the park your own name for a setting.

WHY IT IS A BUCKET AT ALL
-------------------------
Because `_settings_overview` refused to go anywhere else. It was drafted into
`tff_play_looking` on 2026-08-31 -- it renders a view, and its siblings
`_meters_overview` and `_rooms_overview` are looking. But it dragged
`_setting_label` and `_setting_value_words` behind it, and that is the same
signal `_room_types_catalog` gave an hour earlier when it dragged
`_CATALOG_MAX` towards the building bucket.

**Twice in one session, a marble that would not come cleanly turned out to be
the handle of a bucket nobody had named.** It is worth treating as a rule: if
lifting one function pulls two strangers with it, stop and ask what the three
of them are.

Measured after the shared machinery went down, and it came out at **zero**
reaches back up into `tff_play`.

WHAT CAME WITH IT AND WHAT DID NOT
----------------------------------
`_digits_for_words` and `_strip_lead_to` came: each has exactly one caller and
that caller is in here. `_session_words` did NOT -- `_run_command` wants it too,
so it went down into `tff_play_core`. `_paginate` did not either: five callers
across two buckets, so it went down into `tff_play_where`, which is where
"a list you were mid-way through" belongs anyway.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import pathlib
import re

import tff_engine
# The content shelf, bound by NAME -- the SAME dict every module holds, so a
# `reload` that refills it in place is visible here too. Binding a shelf is
# safe; REBINDING one with `=` is what this codebase forbids.
import tff_vocab
from tff_engine import ROOM_TYPES, SPECIES_DATA
from tff_play_core import *          # noqa: F401,F403
from tff_play_turn import _load, _save
from tff_play_where import _get_edit_session, _set_edit_session, _paginate

# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import save_state`. A bound import takes a private copy at
# import time, so anything that later swaps the engine's function is invisible
# here and this module quietly calls the old one.

__all__ = [
    "_settings_overview", "_begin_setting_edit", "_advance_setting_session",
    "_apply_setting", "_parse_setting_value", "_setting_value_words",
    "_learn_setting_word", "_setting_label", "_setting_words",
    "_digits_for_words", "_strip_lead_to", "_nobody_uses_it",
]


def _setting_words():
    return tff_vocab.setting_words(_vocab_dir())


def _setting_label(key):
    """What the park calls a dial back to you.

    Reads settings.txt the same way the typing side does, so renaming a dial in
    that file moves the settings list with it. Printing SETTING_LABELS here was
    the last one-way word file: your word went in, ours came out."""
    return tff_vocab.setting_labels(_vocab_dir()).get(
        key, tff_vocab.SETTING_LABELS.get(key, key))


def _setting_value_words(key, value):
    """A dial's value in words that mean something.

    'lifecycle_pace: 4.0' says nothing about a park. 'how fast life goes: 4x
    slower than the numbers say' does. This is the whole reason the settings
    were unreachable in practice as well as in fact -- you cannot decide to
    change a number you can't read.
    """
    kind = tff_vocab.SETTING_KINDS.get(key, "scale")
    # A folder is the one dial that is not a number, so it has to answer
    # before the float below -- and empty has to READ as something, or the
    # settings list shows a dial with nothing after it and no way to tell
    # whether that means "unset" or "broken".
    if kind == "folder":
        text = str(value or "").strip()
        return text or _say("setting_value_beside_park", "beside your park")
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if kind == "onoff":
        return _say("setting_value_on", "on") if v else _say("setting_value_off", "off")
    if kind == "duration":
        return tff_engine.format_duration_human(int(v)) if v else _say(
            "setting_value_off", "off")
    if kind == "chance":
        pct = v * 100
        return ("%g%%" % round(pct, 2)) if pct < 100 else "%g%%" % pct
    if kind == "count":
        return str(int(v))
    if v == 1:
        return "1x — life runs at the speed the numbers say"
    if v > 1:
        return "%gx — %g times SLOWER than the numbers say" % (v, v)
    return "%gx — %g times faster than the numbers say" % (v, 1 / v)


def _digits_for_words(text):
    """'ten minutes' -> '10 minutes', using the player's own numbers.txt.

    The park has spelled-out numbers in a word file and has had all along; the
    part that reads a length of time simply never consulted them, so a dial
    could only be set in digits. Typing a number as a word is the ordinary way
    to write one, and being made to convert it first is exactly the barrier
    this park is built to not have.
    """
    words = tff_vocab.number_words(_vocab_dir())
    toks = (text or "").replace("-", " ").split()
    out, i = [], 0
    while i < len(toks):
        bare = toks[i].strip(" .,!?").lower()
        hit = words.get(bare)
        if hit is None:
            out.append(toks[i])
            i += 1
            continue
        # 'twenty five' is one number, not two. Only tens-plus-units, which is
        # how English writes them; anything grander can be typed in digits.
        if 20 <= hit <= 90 and hit % 10 == 0 and i + 1 < len(toks):
            nxt = words.get(toks[i + 1].strip(" .,!?").lower())
            if nxt is not None and 1 <= nxt <= 9:
                out.append(str(hit + nxt))
                i += 2
                continue
        out.append(str(hit))
        i += 1
    return " ".join(out)


def _strip_lead_to(text):
    """Drop a leading 'to' / '=' / ':' joining a dial to its new value.

    Was `.strip(" to=:")`, which strips those CHARACTERS from both ends, not
    the word. So 'off' arrived as 'ff', 'on' as 'n', and -- the part that was
    already breaking before any of this -- 'ten minutes' as 'en minutes' and
    'two days' as 'wo days'. Only digits came through intact, in the one place
    whose own refusal message invites you to type a length of time in words.
    """
    # The word boundary on "to" is load-bearing: without it this strips the
    # "to" off the front of "two days" and reintroduces the bug it replaced.
    out = re.sub(r"^\s*(?:to\b|=|:)\s*", "", text or "", flags=re.I)
    return out.strip()


def _parse_setting_value(key, text):
    """A typed value for a dial -> the number to store, or (None, reason).

    Plain language in every kind: '3 days' for a duration, '5%' or '0.05' for a
    chance, 'twice as slow' meaning 2 for a scale. Refuses rather than guesses,
    because a mistyped dial is silent -- the park just behaves differently and
    nothing says why."""
    kind = tff_vocab.SETTING_KINDS.get(key, "scale")
    raw = (text or "").strip().strip(".!?")
    if not raw:
        return None, _say("settings_need_value", "Tell me what it should be.")
    if kind == "onoff":
        low = raw.lower()
        if low in tff_vocab.OFF_TARGETS:
            return 0, None
        if low == "1" or low in tff_vocab.on_words(_vocab_dir()):
            return 1, None
        return None, _say("settings_bad_onoff", "Say 'on' or 'off'.")
    if kind == "duration":
        # 'off' and 'on', because a dial measured in time is switched off by
        # setting it to 0 -- and knowing that is exactly the kind of arithmetic
        # a person should never have to do to reach a feature. 'on' puts it
        # back to the timing the game ships with rather than remembering a
        # previous one: predictable, and nothing hidden to go stale.
        low = raw.lower()
        if low in tff_vocab.OFF_TARGETS:
            return 0, None
        if low in tff_vocab.on_words(_vocab_dir()):
            return int(tff_engine.DEFAULT_SETTINGS.get(key, 0) or 0), None
        try:
            return int(tff_engine.parse_duration(_digits_for_words(low))), None
        except (ValueError, TypeError):
            return None, _say(
                "settings_bad_duration",
                "Try a length of time, like '3 days' or '20 minutes'.")
    if kind == "folder":
        # Emptying it is a real answer, and the words for it are the ones
        # somebody would actually reach for.
        low = raw.lower()
        if (low in tff_vocab.OFF_TARGETS
                or low in tff_vocab.beside_words(_vocab_dir())):
            return "", None
        # Checked by USING it, not by inspecting it: a folder that exists but
        # cannot be written to is the failure that matters, and only a write
        # finds it. Made if missing, because "the folder must already exist"
        # is a rule nobody should have to discover from a refusal.
        try:
            folder = pathlib.Path(raw).expanduser()
            folder.mkdir(parents=True, exist_ok=True)
            probe = folder / ".tff-can-write"
            probe.write_text("", encoding="utf-8")
            probe.unlink()
        except (OSError, ValueError) as exc:
            return None, _say(
                "settings_bad_folder",
                "I couldn't use that folder: {reason}. The copies are still "
                "going beside your park.", reason=exc)
        return str(folder), None
    m = re.search(r"-?\d+(?:\.\d+)?", raw)
    if not m:
        return None, _say("settings_bad_number",
                          "Try a number -- like '5%' for a chance, or '2'.")
    n = float(m.group())
    if kind == "chance":
        if "%" in raw or n > 1 or "." not in m.group():     # '1' is 1 percent
            n = n / 100.0
        if not 0 <= n <= 1:
            return None, _say(
                "settings_bad_chance",
                "A chance goes from 0% to 100% -- try something in between.")
        return n, None
    if kind == "count":
        if n < 0:
            return None, _say("settings_bad_count", "That can't be less than 0.")
        return int(n), None
    if n <= 0:
        return None, _say(
            "settings_bad_scale",
            "That has to be more than 0. Bigger is slower: 2 is twice as slow "
            "as 1, and 0.5 is twice as fast.")
    return n, None


# {the park's dial: where each kind keeps its own answer}
_OWN_ANSWERS = {"min_babies": "min_babies", "max_babies": "max_babies",
                "breed_cooldown_seconds": "breed_cooldown_seconds",
                "full_decay_seconds": "decay_seconds"}


def _nobody_uses_it(key):
    """What to add when a dial changes nothing, because every kind already says
    its own. It used to answer "is now 3 days" and nothing was ever different."""
    if key == "full_decay_seconds":
        have = [m for t in ROOM_TYPES.values() for m in t.get("meters", [])]
        how = "edit type indoor"
    else:
        have = [d.get("spec") or {} for d in SPECIES_DATA.values()]
        how = "edit cat"
    if key not in _OWN_ANSWERS or any(x.get(_OWN_ANSWERS[key]) is None for x in have):
        return ""
    return " " + _say("setting_nobody_uses", "Every kind you have has its own "
                      "answer for that, though, so nothing changes yet. Say "
                      "'{how}' to change one kind.", how=how)


@_needs("settings")
def _apply_setting(save_path, key, value, who=""):
    state = _load(save_path)
    try:
        before = float(tff_engine.SETTINGS.get(key, 0) or 0)
    except (TypeError, ValueError):
        before = 0.0
    tff_engine.apply_settings(state, {key: value})
    _save(state)
    _set_edit_session(save_path, None, who)
    # The park speaking on its own has its own two messages, written for the
    # old window and stranded when that went. Switching it is not "now 0
    # seconds" to anybody -- it is off.
    if key == "ambient_interval_seconds":
        if not value:
            return _say("ambient_off", "Ambient observations off.")
        if not before:
            return _say("ambient_on", "Ambient observations on.")
    if key == "sounds_on":
        return (_say("sounds_unmuted", "Sounds unmuted.") if value
                else _say("sounds_muted", "Sounds muted."))
    if key == "others_announced":
        return (_say("others_unmuted",
                     "You'll hear what other keepers do again.") if value
                else _say("others_muted",
                          "Quiet on what other keepers do -- it still shows in "
                          "the transcript, it just won't speak or chime."))
    return _say("settings_changed", "Right -- {thing} is now {value}.",
                thing=_setting_label(key),
                value=_setting_value_words(key, value)) + _nobody_uses_it(key)


def _settings_overview(everything=False, save_path=None, who=""):
    """The park's dials, in plain words, with what they're set to.

    Everyday ones only unless asked for all of them: thirty dials read aloud at
    once is the wall of text the roll-call cap exists to prevent, and most of
    them are things nobody touches twice in a park's life.

    'settings all' goes through the same pager every other long list uses --
    'next', 'back a page', 'all' -- because the full list is thirty-three lines
    and only grows. The keeper, handed it whole: "We should make them pages, if
    they're gonna be this huge. It's only gonna grow from here." The everyday
    list is short by design and is never paged.
    """
    keys = ([k for k, _kd, _l, _c in tff_vocab.SETTING_SPECS] if everything
            else list(tff_vocab.SETTING_EVERYDAY))
    rows = []
    for key in keys:
        value = tff_engine.SETTINGS.get(key, tff_engine.DEFAULT_SETTINGS.get(key))
        rows.append("  " + _say("settings_row", "- {dial}: {value}.",
                                dial=_setting_label(key),
                                value=_setting_value_words(key, value)))
    # Two KEYS, not one key with two defaults. _say looks the key up in the
    # words file first, so a single key meant the file's one wording won in
    # both cases -- and the full list told you to say 'settings all' to see
    # the rest of what you were already looking at.
    footer = "  " + (
        _say("settings_how_to_change_all",
             "Say 'change <the one you mean>' -- like 'change how fast life "
             "goes' -- and I'll ask what it should be.") if everything else
        _say("settings_how_to_change",
             "Say 'settings all' for the rest, or 'change "
             "<the one you mean>'."))
    if everything and save_path is not None:
        return _paginate(save_path, who,
                         _say("settings_header_all", "The park's settings"),
                         rows, footer=footer)
    lines = [_say("settings_header", "The park's settings:")] + rows + [footer]
    return "\n".join(lines)


def _begin_setting_edit(save_path, phrase, who=""):
    """'change how fast life goes' -> ask what it should be.

    Uses the same edit-session shape as a critter or a room type, so there is
    one way to change a thing in this game rather than three."""
    words = _setting_words()
    raw = _strip_lead((phrase or "").strip().lower().strip(" .,!?"),
                      ("the", "a", "an", "its", "our", "park's", "parks")).strip()
    key = words.get(raw)
    if key is None:
        for word, k in words.items():          # 'change life pace to 2'
            if raw.startswith(word):
                key, raw = k, _strip_lead_to(raw[len(word):])
                break
    if key is None and raw:
        # Partial names. The settings list ends by telling you to say
        # "change <the one you mean>", and then only accepted the label
        # verbatim -- so 'change life pace', which is what the dial is
        # actually called, fell all the way through to "I couldn't find a
        # critter or a room called 'life pace'". An instruction the game
        # gives you and then doesn't understand is worse than no instruction.
        #
        # Longest name-portion first, so whatever is left over is the value
        # ('change life pace to 2'). Candidates are collected as KEYS, not
        # labels, because a dial answers to both its sentence and its raw
        # name -- 'life' hits "how fast life goes" and "lifecycle_pace", and
        # those are one dial, not an ambiguity.
        # Whole words, never substrings -- 'pace' lives inside 'space', so a
        # substring test matched 'life pace' against "what one more space
        # costs" and called it ambiguous. Raw keys are split on underscore too,
        # so 'pace' reaches lifecycle_pace by its own name as well as by its
        # sentence.
        def _toks_of(phrase):
            return {t for t in phrase.replace("_", " ").split() if t}

        # No joiner word list here on purpose: 'to' is not a word any dial's
        # name uses, so the `probe <= known` test below already refuses to
        # swallow it, and the remainder gets stripped of it downstream. A
        # three-word tuple written here would be three more player words
        # trapped in code -- which dev/vocab_surfacing_smoke.py caught.
        toks = raw.split()
        # Every word of a dial's name is a word some dial actually uses. A
        # token that matches nothing anywhere is the VALUE, so a cut that
        # swallows it is too long -- without this, 'change life pace to 2'
        # ate the 2 into the name and then stopped to ask what the value
        # should be, having just been told.
        known = set()
        for word in words:
            known |= _toks_of(word)
        for cut in range(len(toks), 0, -1):
            probe = set(toks[:cut])
            if not probe <= known:
                continue
            scored = {}
            for word, k in words.items():
                hit = len(probe & _toks_of(word))
                if hit:
                    scored[k] = max(scored.get(k, 0), hit)
            if not scored:
                continue
            # Best match wins outright when it matches more of what they typed
            # than anything else. 'breeding chance' hits two words of "chance a
            # breeding tries succeeds" and one of every other dial with the
            # word 'chance' in it -- that is an answer, not an ambiguity.
            best = max(scored.values())
            winners = [k for k, v in scored.items() if v == best]
            if len(winners) == 1:
                key = winners[0]
                raw = _strip_lead_to(" ".join(toks[cut:]))
                break
            if cut == len(toks):
                labels = sorted({_setting_label(k) for k in winners})
                return _say("settings_which",
                            "Which one do you mean — {options}?",
                            options=_join_readable(labels[:_ROLL_CALL_MAX]))
    if key is None:
        return None
    # 'change X to Y' in one line, or ask.
    if raw and raw not in words:
        value, err = _parse_setting_value(key, raw)
        if err:
            return err
        return _apply_setting(save_path, key, value, who)
    _set_edit_session(save_path, {"setting": key}, who)
    cur = tff_engine.SETTINGS.get(key, tff_engine.DEFAULT_SETTINGS.get(key))
    return _say("settings_ask", "{thing}: right now it's {current}. What should "
                "it be?", thing=_cap(_setting_label(key)),
                current=_setting_value_words(key, cur))


def _advance_setting_session(save_path, session, text, who=""):
    key = session.get("setting")
    low = (text or "").strip().lower().strip(" .,!?")
    if low in _session_words('done') or low in _session_words('abort'):
        _set_edit_session(save_path, None, who)
        return _say("settings_left", "Left it as it was.")
    value, err = _parse_setting_value(key, text)
    if err:
        return err                      # ask again, session still open
    return _apply_setting(save_path, key, value, who)


def _learn_setting_word(word, dial):
    """Write 'word = dial' into settings.txt. False if it's already there.

    Appended, never inserted, and the shipped lines are left exactly as they
    are -- this ADDS a name for a dial rather than renaming it, so the park
    answers to both. Renaming outright is still editing the shipped line by
    hand, which is the documented way and stays true.
    """
    path = _vocab_dir() / "settings.txt"
    try:
        existing = path.read_text(encoding="utf-8")
    except OSError:
        # Not seeded any more (words back in code, 7 Dec 2026): the first word
        # taught makes the file.
        existing = ""
    for line in existing.splitlines():
        if tff_engine.entry_key(line) == word:
            return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)   # first word taught
        with open(path, "a", encoding="utf-8") as f:
            if existing and not existing.endswith("\n"):
                f.write("\n")
            f.write("%s = %s\n" % (word, dial))
    except OSError:
        return False
    return True
