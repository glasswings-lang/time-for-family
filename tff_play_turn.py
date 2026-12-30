"""The park, for the length of one turn -- and when to write it back.

The container-first cut. The keeper, 2026-08-24, describing the problem better than
any of the design notes had:

    "I feel like right now, we're dealing with a bunch of marble buckets. And
     instead of having marbles of a specific type sorted into each bucket so
     that they're easier to find... they're all just kinda mixed up in one, and
     it's a mess. And then we've got this other bucket simply because, oh,
     well, the first bucket we were using overflowed."

That is an exact description of what happened. `tff_play.py` grew, was split at
12,422 lines into `tff_play_core` -- "the plumbing tff_play stands on", which is
not a type of marble, it is the BOTTOM of every bucket tipped into one new
bucket -- and split again into `tff_play_authoring` when it overflowed a second
time. Neither split asked what KIND of thing anything was.

**Why this module had to come first.** A handful of marbles are needed by every
bucket: the park as loaded for the turn now running, and the bookkeeping about
when to write it back. Every verb touches them. So each earlier attempt to lift
verbs out left these behind, ABOVE the verbs -- and then every verb reached back
up, which is the tangle `tff_play_core`'s own header describes as impossible to
untie ("cannot be separated from each other without changing behaviour rather
than moving code").

That reading was backwards. These do not need separating from each other; they
are one kind of marble and they travel together, DOWNWARDS, underneath the
verbs. Read for real before this was written: `_load` and `_save` call
`tff_engine` and `_ensure_content` and nothing else. They never call a verb.
Nothing above them is needed, so they can sit below everything.

What is genuinely a change rather than a move: the front door and `reset` used
to poke `_LOAD_DEPTH` and `_LOADED` directly. They ask now --
`begin_turn()` / `end_turn()` / `forget_parks()` -- because a shared counter
across a module boundary is a marble in two buckets at once.

Depends only on `tff_engine` and `tff_play_core`. Reaches back into nothing.
"""

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

import tff_engine
from tff_play_core import _ensure_content

# Reached through the MODULE (`tff_engine.save_state(...)`), never bound in
# with `from tff_engine import save_state`. A bound import takes a copy at
# import time, so anything that later swaps the engine's function -- a reload,
# a test counting writes -- is invisible here and this module quietly goes on
# calling the old one. That is the same rule CLAUDE.md states for the shared
# shelves: never rebind, and let everyone see the one object.
#
# Caught by dev/play_smoke.py within an hour of this module existing: a `look`
# still saved exactly once, but the smoke counting saves saw zero, because it
# was counting a function this module no longer went through.

__all__ = [
    "begin_turn", "end_turn", "forget_parks", "forget_kept",
    "as_it_was", "gone_so_far", "_gone", "_wrote",
    "_file_stamp",
    "_load", "_save", "_save_later", "_save_time_later",
    "_flush_deferred_saves", "flush_park",
    "_LOADED", "_LOAD_DEPTH", "_DEFERRED", "_WORLD_MOVED", "_WORLD_MOVED_KEYS",
    "_DEFERRED_IDLE", "_IDLE_WRITE_SECONDS", "_LAST_WRITE",
]

# The park as loaded for the command currently running, and nothing longer.
# begin_turn/end_turn empty this on the way in and on the way out, so no turn
# can ever see a park older than itself, and a heartbeat's changes land on the
# next command exactly as they always did.
_LOADED = {}
_LOAD_DEPTH = 0

# Parks with bookkeeping still to write out, {path: state}.
_DEFERRED = {}

# The keys apply_elapsed_time stashes when a catch-up pass actually did
# something. Any of them truthy means the world moved and the turn owes a real
# write, however read-only the command itself was.
_WORLD_MOVED_KEYS = (
    "_offline_production", "_offline_pairs", "_offline_friends",
    "_offline_breeding", "_offline_nesting", "_offline_births",
    "_offline_dep_cleared", "_offline_den_home", "_offline_stages",
    "_offline_settled", "_offline_laid",
    "_offline_sanctuary", "_offline_expecting_no_room",
)
_WORLD_MOVED = set()

# Parks whose ONLY unwritten change is the clock: a plain `look` advanced time
# and nothing else happened. Separate from _DEFERRED on purpose.
_DEFERRED_IDLE = {}
# How often a park writes itself out for the clock alone.
_IDLE_WRITE_SECONDS = 5.0
_LAST_WRITE = {}

# The park KEPT between commands, {path: ((mtime_ns, size), state)} (7 Dec 2026).
#
# Every command used to read the whole save back off disk and parse it: on a
# 13,564-creature park that was about 0.4 s of a 0.5 s move, after the word
# files stopped costing anything. A server is the only thing writing its save,
# so the park it wrote last is the park on disk -- re-reading it told it nothing
# new. Kept, with one rule that makes it safe: it is only used if the file on
# disk is EXACTLY as it was left (same modified time to the nanosecond, same
# size). Anyone else writing the save -- a restore, another process, a reset, a
# hand edit -- changes that, and the next command reads the file fresh, as it
# always did. A command that fails partway throws the kept copy away
# (forget_kept), so a half-made change is never carried forward.
_KEPT = {}


def _file_stamp(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def forget_kept(path=None):
    """Stop keeping a park between commands (all of them, if no path)."""
    if path is None:
        _KEPT.clear()
    else:
        _KEPT.pop(str(Path(path)), None)


@contextmanager
def as_it_was(save_path):
    """The park as it was left, for looking at and nothing else: its clock isn't
    moved on, and nothing is written.

    For what has to be known before a command's own turn begins (is this player
    halfway through the editor?). Loading it the usual way there moved time on,
    and whatever happened in that moment was found, thrown away and never told.
    What's read here is kept, so the turn that follows doesn't read it again."""
    global _LOAD_DEPTH
    key = str(Path(save_path))
    if key not in _LOADED:
        _ensure_content()
        tff_engine.STATE_FILE = Path(save_path)
        stamp = _file_stamp(key)
        if key not in _KEPT or stamp is None or _KEPT[key][0] != stamp:
            _KEPT[key] = stamp, tff_engine.load_state()
        _LOADED[key] = _KEPT[key][1]
    _LOAD_DEPTH += 1
    try:
        yield _LOADED[key]
    finally:
        _LOAD_DEPTH -= 1
        if _LOAD_DEPTH == 0:
            _LOADED.clear()


# {path: (the file's stamp, (how many remembered, how many in the log))}.
_GONE = {}


def _wrote(path, state):
    """Remember what's now on disk, for gone_so_far."""
    _GONE[path] = _file_stamp(path), _gone(state)


def _gone(state):
    return len(state.get("remembered", [])), len(state.get("sanctuary_log", []))


def gone_so_far(save_path):
    """How many had left for the wild, and for the village, as of the FILE.

    Not the park in memory: its clock has already moved on by the time a command
    asks, and whoever left in that moment would never be told of. But the file
    was read whole, twice a command, for these two numbers; now only when
    somebody else has written it."""
    key = str(Path(save_path))
    if key not in _GONE or _GONE[key][0] != _file_stamp(key):
        try:
            _wrote(key, json.loads(Path(key).read_text(encoding="utf-8")))
        except (OSError, ValueError, AttributeError):
            return 0, 0
    return _GONE[key][1]


def begin_turn():
    """A turn is starting. Returns True if this is the outermost one.

    Was `global _LOAD_DEPTH; _LOAD_DEPTH += 1` written inline in the front
    door. It is a function now because the counter and the front door ended up
    in different files, and a global poked across a module boundary is the
    marble-in-two-buckets problem this whole cut exists to end.
    """
    global _LOAD_DEPTH
    _LOAD_DEPTH += 1
    if _LOAD_DEPTH == 1:
        _LOADED.clear()
        return True
    return False


def end_turn():
    """A turn is finishing. Flushes and forgets the park at the outermost one.

    Must be called in a `finally`, exactly as the inline version was: a turn
    that raises still has to let go of its park, or the next command sees a
    stale one.
    """
    global _LOAD_DEPTH
    _LOAD_DEPTH -= 1
    if _LOAD_DEPTH == 0:
        _flush_deferred_saves()
        # Keep each park this turn used, stamped with the file as it now is.
        # A clock-only change still waiting to be written is newer in memory
        # than on disk, which is the right way round: the stamp still matches,
        # so the next command carries on from the newer copy.
        for path, state in _LOADED.items():
            _KEPT[path] = (_file_stamp(path), state)
        _LOADED.clear()


def forget_parks():
    """Drop every cached park. `reset` needs this: it replaces the save on
    disk, so anything held from before is a park that no longer exists."""
    for held in (_LOADED, _KEPT, _DEFERRED, _DEFERRED_IDLE):
        held.clear()


def _load(save_path):
    """Load the save at `save_path`, advancing real time so the world stays
    alive between turns. Returns the state dict -- the SAME one for the rest of
    this command.

    This is the hot spot of the whole text layer: it parses the save and walks
    every creature in it. The six per-player pending-state checks (is this
    player mid-edit? mid-walkthrough? owed a did-you-mean?) each called it just
    to read one small field, so an ordinary command loaded the entire park six
    times. Measured on a real 2,271-creature park: about 92% of the time of a
    command that did nothing at all, which is why 'where am I' cost the same as
    tending every cat in the park.

    Sharing one object is also the more correct thing. Six loads meant six
    separate copies of the world, and any change made to one that didn't
    happen to be the copy that got saved was quietly dropped.

    Only ever caches INSIDE a command. Called from anywhere else -- a test, a
    helper reaching in, a caller that isn't taking a turn -- it reads fresh
    every time, exactly as it always did. A cache with no turn around it has
    nothing to bound it, and would hand back a park that stopped being true the
    moment someone else's move landed."""
    # The same spelling everywhere: written 'a/park.json' here and 'a\\park.json'
    # in _save_later, an old copy waiting to be written was never dropped, and
    # typing 'help' could put it over a newer park.
    key = str(Path(save_path))
    if _LOAD_DEPTH > 0:
        cached = _LOADED.get(key)
        if cached is not None:
            return cached
    _ensure_content()
    tff_engine.STATE_FILE = Path(save_path)
    kept = _KEPT.get(key) if _LOAD_DEPTH > 0 else None
    if kept is not None and kept[0] is not None and kept[0] == _file_stamp(key):
        state = kept[1]
    else:
        _KEPT.pop(key, None)
        state = tff_engine.load_state()
    tff_engine.apply_elapsed_time(state)
    # Did the catch-up actually MOVE anything -- babies born, litters settled,
    # someone grown into an elder -- or did it only advance the clock?
    #
    # This decides whether a turn that changes nothing itself (a `look`) may
    # defer its write. It has to: the nesting queue is popped by the catch-up,
    # and with the write deferred and the pending copy dropped below, a solo
    # park delivered a batch of litters into memory and threw them away, every
    # turn, forever. The queue sat at 1,082 and never moved.
    #
    # "Nothing happened" comes back as ([], []) or {"young_ready": []}, which
    # Python counts as something, so every look wrote the whole park.
    if any(any(v.values() if isinstance(v, dict) else v)
           if isinstance(v, (dict, tuple)) else v
           for v in map(state.get, _WORLD_MOVED_KEYS)):
        _WORLD_MOVED.add(key)
    # Anything still pending for this park is bookkeeping about a copy we have
    # just replaced. Writing it later would push a stale park over a fresh one
    # -- including over another process's move, since a shared park is played
    # by the server AND a kin. Dropping it costs a page marker.
    _DEFERRED.pop(key, None)
    _DEFERRED_IDLE.pop(key, None)
    if _LOAD_DEPTH > 0:
        _LOADED[key] = state
    return state
def _save(state):
    path = str(tff_engine.STATE_FILE)
    _WORLD_MOVED.discard(path)                        # it's on disk now
    _DEFERRED.pop(path, None)                         # a real save covers it
    tff_engine.save_state(state)
    _wrote(path, state)
    # The park just landed, so the bookkeeping clock starts again from here.
    _LAST_WRITE[path] = time.monotonic()
    # Point the cache at what's now on disk, so a later read in the same
    # command sees the save that just happened. Only inside a command, for the
    # same reason _load only reads it there.
    if _LOAD_DEPTH > 0:
        try:
            _LOADED[str(tff_engine.STATE_FILE)] = state
        except Exception:
            pass
def _save_later(state):
    """Write this at the END of the turn instead of right now.

    For bookkeeping only: the time that passed on load, and the per-player
    bookmarks (which page you're on, which walkthrough is open). Every one of
    those wrote the WHOLE park -- a plain 'look' at a 2,273-creature park wrote
    1.83 MB three times, and two of those were a page marker: one to drop the
    stale page, one to record the new one.

    Safe because inside a command the park is a single shared object (see
    _load), so one write at the end stores exactly what the separate writes
    stored -- and because a real _save clears the pending mark, a command that
    genuinely changes something still writes once, when it does it. Outside a
    command there's no turn to wait for, so it saves straight away as before."""
    if _LOAD_DEPTH > 0:
        _DEFERRED[str(tff_engine.STATE_FILE)] = state
    else:
        _save(state)
def _save_time_later(state):
    """For a turn that changed NOTHING but the clock.

    `look` was writing the whole park -- on a 5,864-creature park that is two
    thirds of the cost of the command -- purely to record that time had passed.
    Nobody is owed that on the exact turn it happens: real time is real time,
    and the next move (or the next look a few seconds later) writes it.

    Deliberately NOT the same thing as `_save_later`. That one carries the
    per-player pending state -- an open edit session, a walkthrough, an
    unanswered "did you mean" -- and every one of those has to be on disk
    before the player's NEXT line arrives, or their 'yes' answers a question
    the park has forgotten asking. Rate-limiting those broke `go to` inside
    five seconds while this change was being measured, which is how the two
    came to be separate.
    """
    path = str(tff_engine.STATE_FILE)
    # Only the clock may wait. If the catch-up settled litters or brought
    # babies in on the way past, this turn changed the world and owes a write.
    #
    # It goes in the must-land bucket rather than writing on the spot, so it
    # still coalesces with the page marker a paged `look` records a moment
    # later. Writing immediately made an ordinary look write the whole park
    # TWICE, which is the shape of the cost this whole change exists to remove.
    if _LOAD_DEPTH > 0:
        (_DEFERRED if path in _WORLD_MOVED else _DEFERRED_IDLE)[path] = state
    else:
        _save(state)
def _flush_deferred_saves(force=False):
    """Write anything left pending as the turn ends.

    Pending PLAYER state always lands now. The clock-only parks land at most
    once every few seconds, unless `force` (a server shutting down, with no
    later turn to carry it). A failure here must never swallow the reply the
    player is waiting on -- a lost page marker costs them one 'next'.
    """
    if not _DEFERRED and not _DEFERRED_IDLE:
        return
    was = tff_engine.STATE_FILE
    now = time.monotonic()

    def _write(path, state):
        try:
            tff_engine.STATE_FILE = Path(path)
            tff_engine.save_state(state)
            _wrote(path, state)
            _LAST_WRITE[path] = now
            _WORLD_MOVED.discard(path)
        except Exception:
            pass

    try:
        while _DEFERRED:                       # player state -- always
            path, state = _DEFERRED.popitem()
            _DEFERRED_IDLE.pop(path, None)     # same object; one write covers it
            _write(path, state)
        for path in list(_DEFERRED_IDLE):      # the clock -- when it's due
            last = _LAST_WRITE.get(path)
            if not force and last is not None and now - last < _IDLE_WRITE_SECONDS:
                continue
            _write(path, _DEFERRED_IDLE.pop(path))
    finally:
        tff_engine.STATE_FILE = was
def flush_park(save_path=None):
    """Write out any pending bookkeeping right now.

    For a host that knows when a quiet moment is -- the server calls this when
    it shuts down, so a park that has only been LOOKED at still lands on disk
    rather than waiting for a next turn that isn't coming.
    """
    key = str(Path(save_path)) if save_path is not None else None
    if key is not None and key not in _DEFERRED and key not in _DEFERRED_IDLE:
        return
    _flush_deferred_saves(force=True)
