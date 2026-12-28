"""Switches -- turning parts of the park on and off, in your own words.

WHAT KIND OF MARBLE THIS IS
---------------------------
`mute ambient`, `ambient off`, `autobreed on` -- naming a switchable thing and
saying which way you want it. Plus `teach quiet = ambient`, so the switch has
your name for it and not only the shipped one.

The smallest bucket in the project, and it earns being one anyway: it is a
complete idea with a clean edge. "Which thing did you mean, and which way?" is
not looking, not settings (those are NUMBERS you edit), and not the dispatcher.
Measured before it moved: **zero reaches up into `tff_play`.**

`autobreed` is a switch whose implementation lives with breeding, which is why
this module imports it from `tff_play_breed` rather than owning it. The switch
and the thing being switched are different marbles.

Depends only on the engine and the buckets below. Reaches back into nothing.
"""

import tff_engine
import tff_vocab
from tff_play_core import *          # noqa: F401,F403
from tff_play_turn import _load, _save
from tff_play_breed import _autobreed_parse, autobreed
from tff_play_who import _did_you_mean_room
# A switch that turns out to be a NUMBER is handed to the settings bucket --
# 'ambient off' is a switch, 'how fast life goes' is a dial, and the same
# sentence shape reaches both.
from tff_play_settings import _apply_setting

# Engine FUNCTIONS go through the MODULE, never bound in with
# `from tff_engine import save_state`. A bound import takes a private copy at
# import time, so anything that later swaps the engine's function is invisible
# here and this module quietly calls the old one.

__all__ = ["mute", "_onoff_target", "_simple_target_verbs", "_learn_mute_word",
           "pause_time", "resume_time"]


def _learn_mute_word(word, key):
    """Write 'word = key' into mute_targets.txt. False if it's already there.

    Same shape as `_learn_setting_word` next door, and here for the same
    reason: `teach` knew about verbs, animals and dials, and a kind of NOISE is
    none of those -- so `teach ambient = ambient observations` came back "I
    don't know 'ambient observations' myself" about a phrase the park had
    printed at their one line earlier. Appended, never inserted."""
    path = _vocab_dir() / "mute_targets.txt"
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
            if existing and not existing.endswith(chr(10)):
                f.write(chr(10))
            f.write("%s = %s%s" % (word, key, chr(10)))
    except OSError:
        return False
    return True


# Verbs where '<verb> <one name>' is a complete command on its own, so when we
# ask the model to pick one we can show it an exact example. (move / rename /
# convert take a second argument, so they get the question without an example.)
def _simple_target_verbs():
    """Verbs where '<verb> <one name>' is a complete command, so we can show an
    exact example when asking which one they meant.

    Derived from the live verb groups rather than a hand copy -- the copy went
    stale the moment anyone added a care word or turned 'examine' off, and then
    the example we printed used a word the game no longer answered to."""
    off = _disabled_verbs()
    out = set()
    for group in ("look", "care", "breed", "expand"):
        out |= {w for w in tff_vocab.VERB_GROUPS[group] if w not in off}
    return out


def _onoff_target(text):
    """('ambient', False) from 'ambient off' / 'off ambient' / 'turn ambient
    off'; None when the line isn't one of the noise switches with a direction
    on it.

    Kept apart from `mute` itself so the same reading serves both doors: a bare
    'ambient off' typed on its own, and a tail that fell out of the settings
    verb. The target has to be a real one from mute_targets.txt, so an ordinary
    sentence that happens to end in 'off' can't be mistaken for a switch."""
    words = (text or "").strip().lower().strip(" .,!?").split()
    if len(words) < 2:
        return None
    on_words = tff_vocab.on_words(_vocab_dir())
    off_words = tff_vocab.off_words(_vocab_dir())
    direction = None
    if words[-1] in on_words or words[-1] in off_words:
        direction, words = words[-1], words[:-1]
    elif words[0] in on_words or words[0] in off_words:
        direction, words = words[0], words[1:]
    if direction is None or not words:
        return None
    phrase = _strip_lead(" ".join(words), ("the", "all", "my", "turn", "switch",
                                           "set", "change", "make"))
    if not phrase or phrase not in tff_vocab.mute_targets(_vocab_dir()):
        return None
    # Returns "should this be QUIET?", which is what `mute` takes -- so 'off'
    # is True. Reading it the other way round makes 'ambient off' turn the
    # ambient observations ON, which is a bug that tests fine on the sentence
    # and backwards in the park.
    return phrase, direction in off_words


def mute(save_path, target, who="", quiet=True):
    """Quiet (or unquiet) ONE kind of noise: the chimes, the park talking to
    itself, or what other keepers are doing.

    Three switches rather than one, because they are three different
    experiences and a shared park can make any one of them too much on its own.
    The keeper, having shut a whole server down to stop it: "Those should be 3
    distinct things."

    Nothing is dropped silently -- what other keepers do still appears in the
    transcript when it is muted, it simply isn't spoken or chimed at you.
    """
    raw = (target or "").strip().lower().strip(" .,!?")
    raw = _strip_lead(raw, ("the", "all", "my"))
    # _join_or, not _join_readable: this offers alternatives, and "a, b and c"
    # read as a list of things it was about to quiet all of.
    options = _join_or(tff_vocab.mutable_names())
    if not raw:
        # Asked the other way round for the other direction. A bare 'turn on'
        # answered "which would you like to QUIET", which is the opposite of
        # what was typed -- the shared prompt had only ever been written from
        # the muting side.
        if not quiet:
            return _say("unmute_which",
                        "Which would you like to hear again -- {options}?",
                        options=options)
        return _say("mute_which",
                    "Which would you like to quiet -- {options}?",
                    options=options)
    key = tff_vocab.mute_targets(_vocab_dir()).get(raw)
    if not key:
        # 'turn off autobreeding' / 'disable autobreed for the sky'. `turn off`
        # and `disable` are switching words, and a person reaching for one
        # doesn't sort the park's switches into "noise" and "not noise" first.
        # Hand it to whichever verb actually owns the switch instead of
        # refusing with a list that doesn't contain it.
        _lead = raw.split()[0] if raw.split() else ""
        if tff_vocab.verb_word_map().get(_lead) == "autobreed":
            _state = _load(save_path)
            _room, _said = _autobreed_parse(_state, " ".join(raw.split()[1:]))
            if _room == "unknown":
                return _did_you_mean_room(_state, _said)
            return autobreed(save_path, not quiet, _room)
        return _say("mute_unknown",
                    "I can quiet {options} -- not '{what}'.",
                    options=options, what=raw)
    # How a thing is switched comes off the table, not off its name.
    spec = tff_vocab.MUTABLE.get(key, {})
    if spec.get("kind") == "clock":
        value = 0 if quiet else int(
            tff_engine.DEFAULT_SETTINGS.get(key, 0) or 0)
    else:
        value = 0 if quiet else 1
    return _apply_setting(save_path, key, value, who)


@_needs("settings")
def pause_time(save_path, who=""):
    """Stop the park's clock. Nobody ages, no meter drains, nobody breeds,
    autobreed and the away-report both go quiet, until 'resume'.

    A different shape from `mute`: those zero a SETTING (a dial, still
    ticking at 0). This flips one flag that both clocks -- tff_engine's
    apply_elapsed_time and the server's tick_world -- check and agree to
    skip, the same way decay_creature_needs is one shared function rather
    than two copies that could drift. See both for the actual mechanism.
    """
    state = _load(save_path)
    if state.get("time_paused"):
        return _say("time_already_paused", "Already paused.")
    state["time_paused"] = True
    _save(state)
    return _say("time_paused",
                "Time is paused. Nothing ages, drains, or breeds until "
                "you say 'resume'.")


@_needs("settings")
def resume_time(save_path, who=""):
    """Start the park's clock again. The paused stretch is never replayed
    as a catch-up window -- both tick functions advance last_tick to now
    the moment they see the pause, so there's nothing to catch up on."""
    state = _load(save_path)
    if not state.get("time_paused"):
        return _say("time_already_running", "Time's already running.")
    state["time_paused"] = False
    state["last_tick"] = tff_engine.time.time()
    _save(state)
    return _say("time_resumed", "Time is moving again.")
