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
import re
from pathlib import Path

# What the park told somebody about themselves, made to be about them: their own
# reply says "You step into the pond", and to everybody else it's Willow who did.
# Tried in this order, each on what the one before left.
# (Not straight after a quote mark: "say 'you pick'" is words to type.)
_YOU = r"(?<!')\b[Yy]ou\b"
_ABOUT_THEM = (
    (r"\b[Yy]ou're\b", "{who} is"), (r"\b[Yy]ou've\b", "{who} has"),
    (r"\b[Yy]ourself\b", "themself"), (r"\b[Yy]ours?\b", "{who}'s"),
    # A question already has its verb: "did you mean", "would you like".
    (r"\b([Dd])o you\b", r"\1oes {who}"),
    (r"(?<=[Dd]id |uld |[Cc]an )" + _YOU, "{who}"),
    (_YOU + r"( already| only)? have\b", r"{who}\1 has"),
    (_YOU + r" haven't\b", "{who} hasn't"), (_YOU + r" don't\b", "{who} doesn't"),
    (_YOU + r" are\b", "{who} is"), (_YOU + r" were\b", "{who} was"),
    (_YOU + r" (do|reach|brush)\b", r"{who} \1es"),
    (_YOU + r"( already| only)? (step|give|head|put|get|need|pick|look|dig|say|"
     r"call|want|build|make|change|know|see|find|name|open|share|move|pet|use|"
     r"tilt|keep|blink|stroke|hear|stop|hold|sit|mean|care)\b", r"{who}\1 \2s"),
    (_YOU, "{who}"),
)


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


def as_news(who, text):
    """One entry, the way anybody but `who` should hear it.

    The feed keeps a move as it was typed and answered: "> go pond", then "You
    step into the pond". Shown like that, somebody else's move reads as one of
    your own. (The keeper, 29 Dec 2026: "they show in the transcript like you've
    done them".) So the typed line goes, and "you" becomes them. Only on the way
    to a person: the feed itself stays exact, for the logs and for the sounds.

    The park's own news has no typed line, and is left as it is: it says "you"
    to everybody, and means it."""
    typed = re.search(r"(?m)^> .*\n?", text)
    if not typed:
        return text
    after = text[typed.end():]
    # "you" is also the name of anybody who never gave one.
    name = "Somebody" if who.lower() == "you" else who.replace("\\", "")
    for said, told in _ABOUT_THEM:
        after = re.sub(said, told.replace("{who}", name), after)
    return text[:typed.start()] + after


def count(save_path):
    """How many lines the feed currently has (so a fresh reader can start at
    'now' and not replay the whole history)."""
    return read_new(save_path, 0)[1]
