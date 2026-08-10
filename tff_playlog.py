"""A quiet play log: every command typed, and exactly what the park said back.

The feed (tff_feed) records moves that LANDED. This records *everything* -- every
line typed and the whole reply -- including the turns where the park refused, or
asked a question, or dead-ended. That's the half that matters when something
FIGHTS a player: a command that fails produces no move, so without this log it
left no trace anywhere, and we were stuck relying on memory to catch it.

Lives next to the save as <save>.play.jsonl, one JSON object per line:

    {"t": "2026-07-17T16:40:00", "cmd": "Breed.",
     "reply": "Breed which room? ...", "stuck": false}

`stuck` flags a reply that looks like friction (a refusal, an "I couldn't find",
an "I don't know the word") so the rough turns are one grep away:

    grep '"stuck": true' <save>.play.jsonl

Append-only and best-effort -- a logging hiccup must NEVER break play, so every
failure is swallowed. The reply is stored whole (it's short), but capped hard so
a runaway can't bloat the file.
"""

import json
from datetime import datetime

# Phrases that mean the turn was friction, not a clean move -- the park refused,
# couldn't resolve a name, or didn't recognise the word. Matched case-folded
# against the reply so a `stuck: true` scan surfaces exactly the turns where a
# player (or a kin) hit a wall. A "which did you mean?" prompt counts: it's
# recoverable, but it's still a turn that didn't just work.
#
# NOT the whole answer any more, and not the first one asked. Most of these
# sentences live in announcements.txt, which the player is invited to rewrite,
# and a reworded refusal used to stop being logged as stuck -- the stuck list
# simply got shorter, which looks exactly like the game getting better. The
# caller now works it out by message NAME and hands the verdict to `record`;
# this list is the second pass, covering the refusals that are still plain
# strings in the code. A string in the code can't be reworded, so reading it
# is safe. `looks_stuck` is also what the after-the-fact log readers
# (dev/replay_log.py, dev/play_episodes.py) have to use, since a written line
# no longer remembers which message made it.
STUCK_MARKERS = (
    "called ''",
    "i couldn't find",
    "i couldn't tell",
    "i couldn't make",
    "i don't know the word",
    "i didn't understand",
    "i don't understand",
    "did you mean",
    "there's no room",
    "there's no room type",
    "i don't have",
    "i don't see",
    "i can't point",
    "which room did you",
    "which one did you",
)

_REPLY_CAP = 4000   # a single logged reply can't exceed this many chars


def log_path(save_path):
    return str(save_path) + ".play.jsonl"


def looks_stuck(reply):
    low = (reply or "").lower()
    return any(m in low for m in STUCK_MARKERS)


def record(save_path, cmd, reply, stuck=None):
    """Append one command/reply turn to the play log. Best-effort: any failure
    (including a clock or filesystem hiccup) is swallowed so play never breaks.

    An empty command (a bare 'look' the console runs on open) is skipped -- the
    log is for what a player actually typed, not the automatic opening glance.

    `stuck` is the caller's verdict, reached by asking which messages the park
    sent rather than by reading their English. Left out, we fall back to
    reading the reply -- right for anything replaying an old log, and wrong the
    moment somebody rewords a refusal, which is the whole reason the caller
    now decides."""
    cmd = (cmd or "").strip()
    if not cmd:
        return
    reply = (reply or "").strip()
    if len(reply) > _REPLY_CAP:
        reply = reply[:_REPLY_CAP].rstrip() + " …[truncated]"
    try:
        stamp = datetime.now().isoformat(timespec="seconds")
    except Exception:
        stamp = ""
    try:
        with open(log_path(save_path), "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "t": stamp,
                "cmd": cmd,
                "reply": reply,
                "stuck": looks_stuck(reply) if stuck is None else bool(stuck),
            }, ensure_ascii=False) + "\n")
    except OSError:
        pass
