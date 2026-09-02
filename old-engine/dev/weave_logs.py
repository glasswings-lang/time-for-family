"""Weave the park logs into one readable transcript.

The two logs each know half the story:

  <save>.feed.jsonl   who said it, but no timestamp
  <save>.play.jsonl   when it happened (and whether it got stuck), but no name

They record the same commands in the same order, so this lines them up and
writes a single plain-text transcript with the name AND the time on each turn.

    python dev/weave_logs.py                   # -> park_transcript.txt
    python dev/weave_logs.py --out mine.txt
    python dev/weave_logs.py --stuck-only      # only turns flagged stuck

Nothing is modified. It only reads the logs and writes the one text file.
"""

import argparse
import json
import os

# How far ahead in the play log to look for a feed row's match. The two logs
# stay in step, so this only needs to absorb the occasional dropped row.
LOOKAHEAD = 80


def _read_rows(path):
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue  # a half-written line at the tail; skip it
    return rows


def _split_feed_text(text):
    """Feed rows store '> command\\nreply'. Pull the two apart."""
    if text.startswith("> "):
        command, _, reply = text[2:].partition("\n")
        return command, reply
    if " -> " in text.split("\n")[0]:
        head, _, rest = text.partition(" -> ")
        return head, rest
    return None, text


def align(feed, play):
    """Match feed rows to play rows, walking both forward only.

    Returns a list of entries: {"who", "t", "cmd", "reply", "stuck"}.
    Anything unmatched still comes through, just missing whichever half
    the other log would have supplied.
    """
    used_play = set()
    entries = []
    cursor = 0

    for row in feed:
        command, reply = _split_feed_text(row.get("text", ""))
        match = None
        if command is not None:
            for j in range(cursor, min(cursor + LOOKAHEAD, len(play))):
                if j in used_play:
                    continue
                if play[j].get("cmd") == command and play[j].get("reply", "").strip() == reply.strip():
                    match = j
                    cursor = j + 1
                    break
        if match is None:
            entries.append({"who": row.get("who"), "t": None, "cmd": command,
                            "reply": reply, "stuck": None})
        else:
            used_play.add(match)
            entries.append({"who": row.get("who"), "t": play[match].get("t"),
                            "cmd": command, "reply": reply,
                            "stuck": play[match].get("stuck")})

    # Play rows the feed never recorded still belong in the timeline.
    for j, row in enumerate(play):
        if j not in used_play:
            entries.append({"who": None, "t": row.get("t"), "cmd": row.get("cmd"),
                            "reply": row.get("reply", ""), "stuck": row.get("stuck")})

    # Timestamped turns sort by time. Untimed ones are older than the whole
    # timestamped record, so they keep their file order and go first.
    timed = sorted([e for e in entries if e["t"]], key=lambda e: e["t"])
    untimed = [e for e in entries if not e["t"]]
    return untimed + timed


def find_parks(directory):
    """Every save that has a feed and/or play log, newest-looking last."""
    names = set()
    for filename in os.listdir(directory):
        for suffix in (".feed.jsonl", ".play.jsonl"):
            if filename.endswith(suffix):
                names.add(filename[: -len(suffix)])
    return sorted(names)


def _pretty_day(stamp):
    """'2026-07-17T17:23:23' -> 'Friday, 17 July 2026' (no imports needed)."""
    import datetime
    try:
        return datetime.datetime.strptime(stamp[:10], "%Y-%m-%d").strftime("%A, %d %B %Y")
    except ValueError:
        return stamp[:10]


def render(entries, stuck_only=False):
    lines = []
    day = None
    said_untimed = False

    for entry in entries:
        if stuck_only and not entry["stuck"]:
            continue

        if entry["t"]:
            this_day = entry["t"][:10]
            if this_day != day:
                day = this_day
                lines.append("")
                lines.append("=" * 60)
                lines.append(_pretty_day(entry["t"]))
                lines.append("=" * 60)
                lines.append("")
            when = entry["t"][11:19]
        else:
            if not said_untimed:
                said_untimed = True
                lines.append("")
                lines.append("=" * 60)
                lines.append("Before the timestamped record begins")
                lines.append("(these turns were only ever logged without a time,")
                lines.append(" so they are in the order they happened, not by clock)")
                lines.append("=" * 60)
                lines.append("")
            when = "--:--:--"

        who = entry["who"] or "someone"
        flag = "   [stuck]" if entry["stuck"] else ""
        lines.append("%s  %s%s" % (when, who, flag))
        if entry["cmd"]:
            lines.append("> %s" % entry["cmd"])
        reply = (entry["reply"] or "").rstrip()
        if reply:
            lines.extend(reply.split("\n"))
        lines.append("")

    return "\n".join(lines)


def main():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", default=os.path.join(here, "user_data"),
                        help="where the .jsonl logs live (default: user_data)")
    parser.add_argument("--out", default=os.path.join(here, "park_transcript.txt"),
                        help="the text file to write (default: park_transcript.txt)")
    parser.add_argument("--stuck-only", action="store_true",
                        help="only include turns the game flagged as stuck")
    args = parser.parse_args()

    parks = find_parks(args.dir)
    if not parks:
        print("No .jsonl logs found in %s" % args.dir)
        return

    chunks = []
    for park in parks:
        feed = _read_rows(os.path.join(args.dir, park + ".feed.jsonl"))
        play = _read_rows(os.path.join(args.dir, park + ".play.jsonl"))
        entries = align(feed, play)
        timed = sum(1 for e in entries if e["t"])
        print("%-28s %5d turns  (%d with a time, %d without)"
              % (park, len(entries), timed, len(entries) - timed))
        body = render(entries, stuck_only=args.stuck_only)
        if body.strip():
            chunks.append("\n\n" + "#" * 60 + "\n# %s\n" % park + "#" * 60 + "\n" + body)

    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write("".join(chunks).lstrip("\n"))

    print("\nWrote %s (%.0f KB)" % (args.out, os.path.getsize(args.out) / 1024.0))


if __name__ == "__main__":
    main()
