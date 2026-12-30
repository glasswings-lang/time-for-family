"""Saying something's wrong, from any copy of the game, to the people who fix it.

A player types "report". They're asked what went wrong, shown everything that
would be sent, and nothing leaves their computer until they say yes. It goes to
the game's own server, which keeps it and opens a GitHub issue. No key is in
the game, and the player needs no account. Anybody can read the issues, so the
player is told that first, and their name is left out.

Two halves, both here:
    Talk                 the questions, on the player's side.
    receive, file_them   the server's side.

A report that can't get through is kept and sent with the next one.
"""

import json
import os
import platform
import threading
import time
import urllib.request
import uuid
from pathlib import Path

import tff_engine as E
import tff_vocab
from tff_announcements import format_announcement as _line

HOME = "https://voicesofdepth.com/park"
GITHUB = "https://api.github.com"
# What one report may hold, how many of the last lines typed go with it, and how
# much of each reply.
MOST_LETTERS, LINES, REPLY_LETTERS = 16000, 8, 600
AN_HOUR_FROM_ONE, A_DAY_FROM_ALL = 6, 100


def _post(url, payload, headers=None):
    ask = urllib.request.Request(
        url, json.dumps(payload).encode("utf-8"),
        dict({"Content-Type": "application/json",
              "User-Agent": "time-for-family"}, **(headers or {})))
    with urllib.request.urlopen(ask, timeout=15) as answer:
        return json.loads(answer.read() or b"{}")


def _waiting():
    return E.USER_DATA_DIR / "reports-waiting"


def _keep(folder, text):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("%s-%s.txt" % (time.strftime("%Y%m%d-%H%M%S"),
                                    uuid.uuid4().hex[:6]))
    path.write_text(text, encoding="utf-8")


def send(text):
    """Send this one, and any still waiting. True if this one got there."""
    home = os.environ.get("TFF_REPORT_TO", HOME) + "/report"
    _keep(_waiting(), text)
    if (E.USER_DATA_DIR / "github.txt").exists():
        # This IS the game's own server, with somebody typing straight into its
        # park. It's shut off from the internet, so its helper picks this up.
        return True
    left = 0
    for path in sorted(_waiting().glob("*.txt")):
        try:
            _post(home, {"report": path.read_text(encoding="utf-8")})
            path.unlink()
        except (OSError, ValueError):
            left += 1
            break                   # no way through: the rest can wait too
    return not left


def _about():
    """The version of the game and the kind of computer. Nothing about whose."""
    try:
        version = (Path(__file__).parent / "VERSION").read_text(
            encoding="utf-8").strip()
    except OSError:
        version = "unknown"
    return "Time for Family %s on %s %s" % (version, platform.system(),
                                            platform.release())


class Talk:
    def __init__(self):
        self.lately, self.asking = {}, {}

    def heard(self, name, text, reply):
        """Remember a turn, in case the next thing is a report about it."""
        self.lately[name] = (self.lately.get(name, []) + [
            "> %s\n%s" % (text, reply[:REPLY_LETTERS])])[-LINES:]

    def take(self, name, text):
        """The answer, if this line was part of reporting. Otherwise None, and
        it's an ordinary thing to do in the park."""
        said = text.strip()
        low = said.lower().strip(" .!?")
        state = self.asking.get(name)
        if state is None:
            first, _, rest = said.partition(" ")
            if first.lower().strip(".!?:") != "report":
                return None
            state = self.asking[name] = []
            said, low = rest.strip(), rest.strip().lower()
            if not said:
                return _line("report_ask")
        if low in tff_vocab.REPORT_STOP_WORDS:
            del self.asking[name]
            return _line("report_dropped")
        if state and low in tff_vocab.REPORT_YES_WORDS:
            report = self._written(name, state)
            del self.asking[name]
            return _line("report_sent" if send(report) else "report_kept")
        state.append(said)
        return _line("report_show", report=self._written(name, state))

    def _written(self, name, wrong):
        return "\n".join([_about(), "", "What went wrong:"]
                         + wrong + ["", "What happened just before:"]
                         + self.lately.get(name, []))[:MOST_LETTERS]


# ----- the server's side ------------------------------------------------- #

_arrivals, _one_at_a_time = [], threading.Lock()


def receive(text, who_from):
    """Keep a report that's come in. (what to answer, its number)."""
    now = time.time()
    _arrivals[:] = [a for a in _arrivals if now - a[0] < 86400]
    lately = [a for a in _arrivals if a[1] == who_from and now - a[0] < 3600]
    if not isinstance(text, str) or not 0 < len(text) <= MOST_LETTERS:
        return 400, {"error": "that isn't a report"}
    if len(lately) >= AN_HOUR_FROM_ONE or len(_arrivals) >= A_DAY_FROM_ALL:
        return 429, {"error": "too many reports just now"}
    _arrivals.append((now, who_from))
    _keep(E.USER_DATA_DIR / "reports", text)
    threading.Thread(target=file_them, daemon=True).start()
    return 200, {"ok": True}


def file_them():
    """Open an issue for every report that hasn't got one. Without a key, or
    without GitHub, they stay where they are and are tried again."""
    keys = E.USER_DATA_DIR / "github.txt"
    if not keys.exists():
        return
    said = dict(tff_vocab.word_pairs(str(keys)))
    with _one_at_a_time:
        for path in _waiting().glob("*.txt"):       # typed into this very park
            (E.USER_DATA_DIR / "reports").mkdir(exist_ok=True)
            path.rename(E.USER_DATA_DIR / "reports" / path.name)
        for path in sorted((E.USER_DATA_DIR / "reports").glob("*.txt")):
            text = path.read_text(encoding="utf-8")
            wrong = text.split("What went wrong:\n", 1)[-1].split("\n")[0]
            try:
                # Inside a code block, so nobody's @name calls anybody.
                _post("%s/repos/%s/issues" % (
                    os.environ.get("TFF_GITHUB_API", GITHUB), said["repo"]), {
                    "title": wrong[:80].replace("@", " at ") or "A report",
                    "body": "```\n%s\n```" % text.replace("```", "'''")},
                    {"Authorization": "Bearer " + said["token"],
                     "Accept": "application/vnd.github+json"})
            except (OSError, ValueError, KeyError) as why:
                print("A report is waiting; GitHub didn't take it: %s" % why)
                return
            path.rename(path.with_suffix(".filed"))
