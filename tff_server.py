r"""A tiny password-gated multiplayer server for Time for Family.

Holds ONE shared park. Players -- consoles, kins, hand-drivers -- connect over
HTTP, send commands, and read a shared feed of everyone's moves. Because the
server is the ONLY process that touches the save, turns serialize behind one
lock: no file-locking dance, no clobbering. Python standard library only.

    python tff_server.py <park.json> --password SECRET [--host 0.0.0.0] [--port 8765]

Every request must carry the password (query param on GET, JSON field on POST):
    POST /command  {"name","password","text"}  -> {"reply": "..."}
    GET  /feed?since=N&password=SECRET          -> {"entries":[{who,text}...], "count":N}
    GET  /ping?password=SECRET                  -> {"ok": true}

The feed lives in memory (it resets if the server restarts); the PARK itself is
saved to disk by the game engine as usual, so the world persists.
"""

import hmac
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, r"C:\git-src\tff")
import tff_play as P
import tff_aliases


class Park:
    """The shared world: one save file, one lock, one in-memory feed. All
    mutation goes through run_command under the lock, so concurrent players
    can never half-apply over each other."""

    _LOOK = {"look", "l", "examine", "inspect", "x", "see", "status"}

    def __init__(self, save_path):
        self.save_path = str(save_path)
        self.store_path = tff_aliases._store_path(save_path)
        self.lock = threading.Lock()
        self.feed = []           # list of {"who": ..., "text": ...}

    def run_command(self, who, text):
        with self.lock:
            # "remember Indoor 1 as the cat cottage" is personal bookkeeping,
            # not a park move -- store it for this player and don't broadcast.
            remembered = tff_aliases.handle_remember(
                self.save_path, self.store_path, who, text)
            if remembered is not None:
                return remembered
            # Rewrite this player's own room nicknames to real names before the
            # game sees them. Their private names never reach the engine.
            text = tff_aliases.translate(self.store_path, who, text)
            reply = P.command(self.save_path, text)
            parts = text.strip().split()
            # A pure 'look' is a player reading the room, not a move -- don't
            # broadcast it, or the feed drowns in everyone's looking.
            if parts and parts[0].lower().strip(".,!?") not in self._LOOK:
                self.feed.append({"who": who, "text": "> %s\n%s" % (text, reply)})
            return reply

    def feed_since(self, since):
        with self.lock:
            since = max(0, min(since, len(self.feed)))
            return self.feed[since:], len(self.feed)


def make_handler(park, password):
    pw_bytes = password.encode("utf-8")

    def _ok(pw):
        return pw is not None and hmac.compare_digest(
            pw.encode("utf-8"), pw_bytes)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass                                   # keep the console quiet

        def _send(self, code, obj):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            pw = (q.get("password") or [None])[0]
            if not _ok(pw):
                return self._send(401, {"error": "bad or missing password"})
            if u.path == "/ping":
                return self._send(200, {"ok": True})
            if u.path == "/feed":
                since = int((q.get("since") or ["0"])[0])
                entries, count = park.feed_since(since)
                return self._send(200, {"entries": entries, "count": count})
            return self._send(404, {"error": "no such path"})

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return self._send(400, {"error": "bad json"})
            if not _ok(data.get("password")):
                return self._send(401, {"error": "bad or missing password"})
            if urlparse(self.path).path == "/command":
                who = (data.get("name") or "someone").strip() or "someone"
                text = data.get("text") or ""
                reply = park.run_command(who, text)
                return self._send(200, {"reply": reply})
            return self._send(404, {"error": "no such path"})

    return Handler


def build_server(save_path, password, host="127.0.0.1", port=8765):
    """Construct (but don't start) the server. Returns (httpd, park) so callers
    -- including tests -- can serve_forever() in a thread and inspect state."""
    park = Park(save_path)
    httpd = ThreadingHTTPServer((host, port), make_handler(park, password))
    return httpd, park


def main(argv):
    if not argv or argv[0].startswith("--"):
        print("usage: python tff_server.py <park.json> --password SECRET "
              "[--host H] [--port P]")
        return 2
    save_path = argv[0]
    host, port, password = "127.0.0.1", 8765, None
    for i, a in enumerate(argv):
        if a == "--host" and i + 1 < len(argv):
            host = argv[i + 1]
        elif a == "--port" and i + 1 < len(argv):
            port = int(argv[i + 1])
        elif a == "--password" and i + 1 < len(argv):
            password = argv[i + 1]
    if not password:
        print("refusing to start without --password (the door needs a lock)")
        return 2
    httpd, _ = build_server(save_path, password, host, port)
    print("Time for Family server on http://%s:%d  (park: %s)" %
          (host, port, save_path))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nserver stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
