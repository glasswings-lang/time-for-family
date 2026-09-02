# SPDX-License-Identifier: CC0-1.0

"""Cross-process lock for a park save.

A park file can be written from several directions at once: the multiplayer
server, the console (local backend), the standalone GUI, and — when a park is
shared with Hearthkin — a kin's tool call plus its cron wake-ups, which run in
separate processes entirely. Every one of those ends in a load-act-save against
the same JSON file, so two overlapping turns can lose one of the writes
(last-writer-wins). A threading.Lock cannot help: the other writers are other
processes.

The care belongs with the SAVE, not with any one player. Whoever opens a park
takes this lock, and then it doesn't matter who else is playing — a server, a
console, a kin, a cron subprocess. Previously the only file lock lived on the
Hearthkin side, which meant every other way into a park walked straight past
it; the only reason it hadn't bitten was that nobody had pointed two of them at
one file yet.

Protocol note: the sidecar path and locking calls match Hearthkin's
tools/_game_host.py byte for byte ON PURPOSE — both take an exclusive OS lock
on byte 0 of `<save>.lock`. If you change one, change the other, or a kin and a
server will each believe they hold the park.

Fail-soft by design: if OS locking is unavailable, or the lock can't be had
within the timeout, we proceed anyway. A rare theoretical race on a sub-second
write is a smaller harm than refusing a player their turn.
"""

import contextlib
import time

try:  # Windows
    import msvcrt

    def _try_lock(fh):
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _unlock(fh):
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
except ImportError:
    try:  # POSIX
        import fcntl

        def _try_lock(fh):
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except OSError:
                return False

        def _unlock(fh):
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
    except ImportError:  # no locking primitive — degrade to no-op
        def _try_lock(fh):
            return False

        def _unlock(fh):
            pass


@contextlib.contextmanager
def save_lock(save_path, timeout=20.0):
    """Serialize a load-act-save on `save_path` across threads AND processes.

    Yields once the lock is held (or the timeout lapses / locking is
    unavailable — see the module note on fail-soft). Always releases and closes
    the sidecar handle on the way out.
    """
    lock_path = str(save_path) + ".lock"
    fh = None
    held = False
    try:
        fh = open(lock_path, "a+")
    except OSError:
        fh = None
    if fh is not None:
        deadline = time.monotonic() + timeout
        while True:
            if _try_lock(fh):
                held = True
                break
            if time.monotonic() >= deadline:
                break
            time.sleep(0.1)
    try:
        yield
    finally:
        if fh is not None:
            if held:
                _unlock(fh)
            try:
                fh.close()
            except OSError:
                pass
