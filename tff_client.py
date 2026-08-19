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

import json
import urllib.request
from urllib.parse import quote

import tff_play
import tff_feed
import tff_aliases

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

    def command(self, text, say=None):
        remembered = tff_aliases.handle_remember(
            self.save_path, self._store, self.name, text)
        if remembered is not None:
            return remembered
        text = tff_aliases.translate(self._store, self.name, text,
                                     save_path=self._save)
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


class ServerBackend:
    kind = "server"

    def __init__(self, base_url, password, name):
        self.base = base_url.rstrip("/")
        self.password = password or ""
        self.name = name

    def command(self, text, say=None):
        payload = {"name": self.name, "password": self.password, "text": text}
        if say:
            payload["say"] = say
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base + "/command", data=body,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)["reply"]

    def _feed(self, since):
        url = self.base + "/feed?since=%d&password=%s" % (
            since, quote(self.password, safe=""))
        with urllib.request.urlopen(url, timeout=20) as r:
            return json.load(r)

    def read_new(self, seen):
        d = self._feed(seen)
        return d["entries"], d["count"]

    def feed_count(self):
        return self._feed(0)["count"]

    def ping(self):
        url = self.base + "/ping?password=%s" % quote(self.password, safe="")
        with urllib.request.urlopen(url, timeout=10) as r:
            return json.load(r).get("ok", False)
