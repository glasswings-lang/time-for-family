"""A tiny shared activity feed for co-op play.

Every player in a shared park (a console, a kin loop, a hand-driver) appends a
one-line record of what they just did, tagged with WHO did it. A console tails
the feed and shows everyone else's moves -- in their own words -- so co-op reads
like a MUD room ("a kin pets Bisker. Bisker rubs their cheek against your thumb.")
instead of a vague "someone tended the park."

The feed lives next to the save as <save>.feed.jsonl, one JSON object per line:
    {"who": "Willow", "text": "..."}

It's append-only and tiny; readers track how many lines they've already shown.
"""

import json
from pathlib import Path


def feed_path(save_path):
    return str(save_path) + ".feed.jsonl"


def append(save_path, who, text):
    """Record that `who` did `text`. Best-effort -- a feed hiccup must never
    break actual play, so failures are swallowed."""
    try:
        with open(feed_path(save_path), "a", encoding="utf-8") as f:
            f.write(json.dumps({"who": who, "text": text}) + "\n")
    except OSError:
        pass


def read_new(save_path, seen):
    """Return (new_entries, total_count). `seen` is how many lines the caller
    has already consumed; entries beyond that are returned. Pass the returned
    count back as `seen` next time. Re-reads the whole (small) file each call,
    which keeps it robust to truncation/rotation."""
    try:
        lines = [l for l in Path(feed_path(save_path)).read_text(
            encoding="utf-8").splitlines() if l.strip()]
    except (OSError, FileNotFoundError):
        return [], seen
    entries = []
    for line in lines[seen:]:
        try:
            entries.append(json.loads(line))
        except ValueError:
            pass
    return entries, len(lines)


def count(save_path):
    """How many lines the feed currently has (so a fresh reader can start at
    'now' and not replay the whole history)."""
    try:
        return sum(1 for l in Path(feed_path(save_path)).read_text(
            encoding="utf-8").splitlines() if l.strip())
    except (OSError, FileNotFoundError):
        return 0
