"""A quiet play log: every command typed, and exactly what the park said back.

The feed (tff_feed) records moves that LANDED. This records *everything* -- every
line typed and the whole reply -- including the turns where the park refused, or
asked a question, or dead-ended. That's the half that matters when something
FIGHTS a player: a command that fails produces no move, so without this log it
left no trace anywhere, and we were stuck relying on memory to catch it.

Lives next to the save as <save>.play.jsonl, one JSON object per line:

    {"t": "2026-07-17T16:40:00", "park": "9f2c1ab40e77", "who": "the keeper",
     "cmd": "Breed.", "reply": "Breed which room? ...", "stuck": false}

`who` says who typed it. A park can have several people and kin in it -- one
real one has had seven -- and without this the log is all of them interleaved
with no way to tell them apart. That is not a small thing when the log is the
main bug-finding instrument: a kin's leaked tool call reads exactly like a
person struggling, and a fix aimed at the wrong one of those helps nobody.
Solo play leaves it empty, and an empty `who` is omitted rather than guessed.

`park` says WHICH park the line was typed into. Without it a log is a list of
commands with no world attached, and replaying one against a park rebuilt since
fails on every room that no longer exists -- output shaped exactly like a bug
list, and read as one. Lines written before ids existed carry no `park` key;
readers must treat that as "unknown", never as a mismatch.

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


def park_of(row):
    """The park id on one log row, or "" if that line predates ids.

    A reader comparing logs treats "" as UNKNOWN and carries on. Every line
    written before today has no id, and refusing to read the history back would
    throw away the only record there is of it.
    """
    if not isinstance(row, dict):
        return ""
    return str(row.get("park") or "")


def parks_in(rows):
    """Every distinct park id across a log, in first-seen order.

    More than one means the file covers more than one world, which happens
    honestly: a save can be replaced under the same name and the log beside it
    just keeps appending. A replay treating such a file as one park fails
    everything from the older world for reasons that are not bugs.
    """
    out = []
    for r in rows or ():
        pid = park_of(r)
        if pid and pid not in out:
            out.append(pid)
    return out


def who_of(row):
    """Who typed one log row, or "" when the line does not say.

    "" means UNKNOWN, never "nobody" and never "the keeper". Every line
    written before 2026-08-21 looks like that, and so does every solo turn.
    """
    if not isinstance(row, dict):
        return ""
    return str(row.get("who") or "")


def players_in(rows):
    """Every distinct player across a log, in first-seen order.

    Worth looking at before drawing any conclusion from a log: a park with
    several tenants produces one file containing all of them, and the turns
    that read as somebody fighting the parser may belong to a kin whose tool
    call leaked into the park instead.
    """
    out = []
    for r in rows or ():
        w = who_of(r)
        if w and w not in out:
            out.append(w)
    return out


def rows_by(rows, who):
    """Just this player's rows. Case-insensitive; "" gives back the lines that
    do not say, which is a real question to ask of an old log rather than an
    empty answer."""
    key = (who or "").strip().lower()
    return [r for r in rows or () if who_of(r).strip().lower() == key]


def record(save_path, cmd, reply, stuck=None, park="", who=""):
    """Append one command/reply turn to the play log. Best-effort: any failure
    (including a clock or filesystem hiccup) is swallowed so play never breaks.

    An empty command (a bare 'look' the console runs on open) is skipped -- the
    log is for what a player actually typed, not the automatic opening glance.

    `stuck` is the caller's verdict, reached by asking which messages the park
    sent rather than by reading their English. Left out, we fall back to
    reading the reply -- right for anything replaying an old log, and wrong the
    moment somebody rewords a refusal, which is the whole reason the caller
    now decides.

    `park` is the id of the world this line was typed into (see park_of), and
    `who` is the player who typed it. Left empty either is omitted entirely, so
    a caller that doesn't know stays honest rather than writing down a guess."""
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
            row = {"t": stamp}
            # Only when known. An absent key reads as "we don't know", which is
            # true; an empty string would read as a park whose id is empty.
            if park:
                row["park"] = str(park)
            if who:
                row["who"] = str(who)
            row["cmd"] = cmd
            row["reply"] = reply
            row["stuck"] = looks_stuck(reply) if stuck is None else bool(stuck)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass
