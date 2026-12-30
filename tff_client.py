"""Two interchangeable backends for the console, so the same UI can play a
LOCAL park file or a REMOTE server without caring which.

Both expose the same three calls:
    command(text)      -> reply string (and records the move to the feed,
                          except pure 'look's, which would just be noise)
    read_new(seen)     -> (new_feed_entries, total_count)
    feed_count()       -> current feed length (so a fresh reader starts at 'now')

LocalBackend talks to tff_play + tff_feed on disk. ServerBackend talks HTTP to
tff_server. The console picks one at startup and uses it everywhere.
"""

import http.client
import json
import re
import time
import urllib.error
from urllib.parse import quote, urlsplit

import tff_people
import tff_play
import tff_feed
import tff_aliases
import tff_lock
import tff_report

def _is_look(text):
    """Delegates to the text layer — same answer for every co-op player.

    Was a local copy of the verb set, which had already drifted from
    tff_play's (this one carried "status"; that one didn't). One list now, in
    the layer both a console and a kin run their commands through."""
    return tff_play.is_look(text)


class LocalBackend:
    kind = "local"

    def __init__(self, save_path, name):
        self.save_path = str(save_path)
        self.name = name
        self._store = tff_aliases._store_path(save_path)
        self._report = tff_report.Talk()

    def command(self, text, say=None):
        told = self._report.take(self.name, text)
        if told is not None:            # before the park, and never in its news
            return told
        reply = self._in_the_park(text, say)
        self._report.heard(self.name, text, reply)
        return reply

    def _in_the_park(self, text, say):
        remembered = tff_aliases.handle_remember(
            self.save_path, self._store, self.name, text)
        if remembered is not None:
            return remembered
        # Playing it from its own file: this is whoever's park it is.
        told = tff_people.handle(self.save_path, self.name, True, text)
        if told is not None:
            return told
        text = tff_play.real_room_names(self.save_path, self._store, self.name,
                                        text)
        with tff_lock.save_lock(self.save_path):
            reply = tff_play.command(self.save_path, text, who=self.name)
        if not _is_look(text):
            body = ("%s\n> %s\n%s" % (say, text, reply)) if say else (
                "> %s\n%s" % (text, reply))
            tff_feed.append(self.save_path, self.name, body)
        # Feed keeps the real room names (shared ground); the reply shown to
        # this player speaks in their own nicknames.
        return tff_aliases.untranslate(self._store, self.name, reply)

    def read_new(self, seen):
        return tff_feed.read_new(self.save_path, seen)

    def feed_count(self):
        return tff_feed.count(self.save_path)


DEFAULT_PARK_PORT = "8765"


def normalize_server_address(raw, default_port=DEFAULT_PARK_PORT):
    """Turn whatever someone typed into an address the client can use.

    Joining a park meant typing scheme, colon, two slashes, host, colon, port,
    in that order, with no mistakes. That is a poor thing to ask of anybody and
    a worse thing to ask by ear -- "aitch tee tee pee colon slash slash" is six
    pieces of punctuation before the part that carries any meaning, and getting
    one wrong fails in a way that looks like the server being down.

    So all of these mean the same thing:

        127.0.0.1              127.0.0.1:8765
        127.0.0.1:8765         http://127.0.0.1:8765/
        box:9000               https://box:9000

    A secure address with no port means the secure door, 443, and a name off the
    internet with nothing else is a secure address: 'park.example.com'. A park can
    share a website, too, so what's after a slash is kept: 'example.com/park'.

    Scheme optional (http assumed), port optional (the park's usual one),
    trailing slash and stray spaces ignored, an https address left alone, and
    a bracketed IPv6 literal kept in one piece. Empty in, empty out.

    Deliberately does NOT rewrite the host itself. 'localhost' stays
    'localhost' even though it costs a couple of seconds a turn on a Windows
    box talking to an IPv4-only server -- silently sending somebody to a
    different machine than the one they named is a worse bug than a slow one,
    and that delay belongs to the server's binding, not to this.
    """
    raw = (raw or "").strip().rstrip("/")
    if not raw:
        return ""
    # A name off the internet ('park.example.com') and nothing else is the secure
    # door every website has. A number, a machine at home, or anything that says
    # which door, is taken at its word.
    scheme = "https" if re.fullmatch(
        r"(?!.*\.(local|lan|home)$)([\w-]+\.)+[a-z]{2,}(/.*)?", raw, re.I) else "http"
    if "://" in raw:
        scheme, raw = raw.split("://", 1)
    default_port = "443" if scheme.lower() == "https" else default_port
    raw, _, path = raw.partition("?")[0].partition("/")
    if raw.startswith("["):                     # [::1]:8765 -- bracketed IPv6
        host, _, rest = raw.partition("]")
        host += "]"
        port = rest.lstrip(":") or default_port
    elif raw.count(":") > 1:                    # bare IPv6, no brackets
        host, port = "[" + raw + "]", default_port
    elif ":" in raw:
        host, _, port = raw.partition(":")
        port = port or default_port
    else:
        host, port = raw, default_port
    if not host:
        return ""
    return ("%s://%s:%s/%s" % (scheme, host, port, path)).rstrip("/")


class ServerBackend:
    kind = "server"

    def __init__(self, base_url, password, name):
        # Forgiving on the way in -- see normalize_server_address.
        self.base = normalize_server_address(base_url) or base_url.rstrip("/")
        self.password = password or ""
        self.name = name
        self._line, self._used = None, 0.0
        self._report = tff_report.Talk()

    def _ask(self, path, payload=None):
        """One question to the park, and its answer.

        The line is kept open between them. A new one for each meant shaking hands
        with a park on the internet all over again, every time: more than half of
        the wait for a command, and the news is asked for every second too. (The
        keeper, 29 Dec 2026: "the linode game lags".) One that's been quiet for
        half a minute isn't trusted, because the other end may have hung up."""
        at = urlsplit(self.base)
        if self._line and time.monotonic() - self._used > 30:
            self._line = None
        if not self._line:
            self._line = (http.client.HTTPSConnection if at.scheme == "https"
                          else http.client.HTTPConnection)(at.netloc, timeout=20)
        try:
            self._line.request(
                "POST" if payload else "GET", at.path + path,
                json.dumps(payload).encode("utf-8") if payload else None,
                {"Content-Type": "application/json"})
            r = self._line.getresponse()
            said = r.read()
        except BaseException:
            self._line = None
            raise
        self._used = time.monotonic()
        if r.status >= 400:
            raise urllib.error.HTTPError(self.base + path.split("?")[0], r.status,
                                         r.reason, r.headers, None)
        return json.loads(said)

    def command(self, text, say=None):
        told = self._report.take(self.name, text)
        if told is not None:            # from this computer, to where it's fixed
            return told
        payload = {"name": self.name, "password": self.password, "text": text}
        if say:
            payload["say"] = say
        reply = self._ask("/command", payload)["reply"]
        self._report.heard(self.name, text, reply)
        return reply

    def _feed(self, since):
        return self._ask("/feed?since=%d&password=%s" % (
            since, quote(self.password, safe="")))

    def read_new(self, seen):
        d = self._feed(seen)
        return d["entries"], d["count"]

    def feed_count(self):
        return self._feed(0)["count"]

    def ping(self):
        return self._ask("/ping?password=%s" % quote(self.password, safe="")).get("ok", False)
