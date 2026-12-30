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

Request bodies are capped at MAX_BODY_BYTES and the cap is enforced before the
password is looked at -- it has to be, since the password arrives inside the
body. See dev/server_body_limit_smoke.py for what that prevents.
"""

import io
import json
import os
import signal
import sys
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

# This file's own folder, so the sibling game modules import no matter where
# the server is started from or who checked it out. It used to be one
# machine's absolute path, which meant the line did nothing on any other
# computer -- and worse than nothing on a computer that happened to have a
# folder by that name, where it would quietly load somebody else's copy of the
# game ahead of the one being run.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tff_play as P
import tff_aliases
import tff_announcements as A
import tff_feed
import tff_lock
import tff_people
import tff_report
import tff_vocab
import tff_engine as E


class Park:
    """The shared world: one save file, one lock, one in-memory feed. All
    mutation goes through run_command under the lock, so concurrent players
    can never half-apply over each other."""

    @staticmethod
    def _look_words():
        """The words that mean "I'm just reading the room" -- taken from the
        LIVE look vocabulary, so a word the player added in actions.txt counts
        and one they turned off doesn't.

        This used to be a private frozenset here, and it had already drifted:
        it carried 'status', which the game itself has never understood. A
        second copy of a word list is a second thing to go stale, and this one
        decides whether a move is broadcast to everyone else's feed -- so when
        it drifts, other players either miss moves or drown in each other's
        looking."""
        import tff_vocab
        off = P._disabled_verbs()
        words = {w for w in tff_vocab.VERB_GROUPS["look"] if w not in off}
        # ...and anything the player taught that MEANS look ('peek = look'),
        # so their own word for reading a room is as quiet as the shipped one.
        try:
            words |= {w for w, target in P._effective_aliases()["verbs"].items()
                      if target in tff_vocab.VERB_GROUPS["look"] and w not in off}
        except Exception:
            pass
        return words

    def __init__(self, save_path):
        self.save_path = str(save_path)
        self.store_path = tff_aliases._store_path(save_path)
        self.lock = threading.Lock()
        self.reports = tff_report.Talk()
        self.feed = []           # list of {"who": ..., "text": ...}

    def hint(self):
        """One concrete thing worth doing in this park right now, or None.

        Read under the lock so it can never see a half-written save mid-move
        (the heartbeat takes the same lock every few seconds to tick the
        world). The carer import is deferred and swallowed: a park that can't
        produce a hint is a park with no suggestion, never a broken request.
        """
        with self.lock:
            try:
                with io.open(self.save_path, encoding="utf-8") as f:
                    state = json.load(f)
            except Exception:
                return None
        try:
            import tff_carer
            return tff_carer.top_hint(state)
        except Exception:
            return None

    def run_command(self, who, text, say=None, owner=False, may=None):
        """`owner` and `may` say who tff_people let in: whether the park is
        theirs, and what they may do in it (None: anything)."""
        told = self.reports.take(who, text)     # outside the lock: it may wait
        if told is not None:
            return told
        reply = self._run(who, text, say, owner, may)
        self.reports.heard(who, text, reply)
        return reply

    def _run(self, who, text, say, owner, may):
        with self.lock:
            told = tff_people.handle(self.save_path, who, owner, text)
            if told is not None:        # theirs alone: never in the feed
                return told
            tff_people.turn(may)
            # "remember Indoor 1 as the cat cottage" is personal bookkeeping,
            # not a park move -- store it for this player and don't broadcast.
            remembered = tff_aliases.handle_remember(
                self.save_path, self.store_path, who, text)
            if remembered is not None:
                return remembered
            # Rewrite this player's own room nicknames to real names before the
            # game sees them. Their private names never reach the engine.
            text = P.real_room_names(self.save_path, self.store_path, who, text)
            # Cross-PROCESS lock. self.lock above only serializes this
            # server's own threads; a Hearthkin kin, its cron subprocess,
            # the console or the standalone GUI can all be pointed at this
            # same file and none of them can see a threading.Lock. The
            # sidecar lock is the one thing every player shares.
            with tff_lock.save_lock(self.save_path):
                # hosted=True: this server does both of the things that flag
                # turns off. The nickname pass happens here in two halves,
                # because the FEED needs the real room names and only this
                # player's reply gets theirs; and the park's news goes to the
                # feed on every heartbeat, where everyone sees it.
                reply = P.command(self.save_path, text, who=who, hosted=True)
            while P.FOR_THE_FEED:
                self.feed.append({
                    "who": A.format_announcement("world_voice_name"),
                    "text": P.FOR_THE_FEED.pop(0)})
            parts = text.strip().split()
            # A pure 'look' is a player reading the room, not a move -- don't
            # broadcast it, or the feed drowns in everyone's looking.
            if parts and parts[0].lower().strip(".,!?") not in self._look_words():
                # A carer can send a `say` (its warm sentence) to ride along, so
                # the feed shows character, not just the mechanical move.
                body = ("%s\n> %s\n%s" % (say, text, reply)) if say else (
                    "> %s\n%s" % (text, reply))
                self.feed.append({"who": who, "text": body})
                # Also persist to <save>.feed.jsonl so the record survives a
                # server restart (the in-memory feed above does not) -- this is
                # the durable log of everyone's moves AND their misses, for
                # spotting parser gaps later. Best-effort; never break a command.
                try:
                    tff_feed.append(self.save_path, who, body)
                except Exception:
                    pass
            # The shared feed keeps the REAL room names (everyone's common
            # ground); the reply this player gets speaks in THEIR nicknames.
            return tff_aliases.untranslate(self.store_path, who, reply)

    def feed_since(self, since):
        with self.lock:
            since = max(0, min(since, len(self.feed)))
            return self.feed[since:], len(self.feed)


def _safe(fn):
    try:
        return fn()
    except Exception:
        return None


def _species_word(species):
    spec = E.SPECIES_DATA.get(species, {}).get("spec", {})
    return spec.get("name", "creature").lower()


# These moved into tff_play on 2026-08-21 so a SOLO park can say the same
# things a hosted one does -- see the block above _away_report there. The names
# stay bound here so every call site in this file, and every test that reaches
# for one, goes on working.
_autobreed_feed_lines = P._autobreed_feed_lines
_meter_feed_lines = P._meter_feed_lines
_life_feed_lines = P._life_feed_lines


def tick_world(state, now, timescale=1.0):
    """One beat of a shared park: the same clock and the same news as a park
    played alone (E.apply_elapsed_time, P._away_report), so the two can't drift
    apart. Mutates state in place. Returns what there is to tell, for the feed.

    None for who: the feed is everybody's, so anybody's bond counts for a moment
    about how close somebody is."""
    left = len(state.get("remembered", []))
    retired = len(state.get("sanctuary_log", []))
    E.apply_elapsed_time(state, now, timescale)
    return [line for line in (P._away_report(state, None),
                              P._departure_note("", left, state),
                              P._sanctuary_note("", retired, state)) if line]


class Heartbeat(threading.Thread):
    """The world's pulse. Every `period` seconds it advances the park through
    tick_world under the park lock (so it never races a player's command) and
    posts any births/departures to the feed as 'the sanctuary', so players SEE
    the place living around them."""

    def __init__(self, park, period=5.0, timescale=1.0):
        super().__init__(daemon=True)
        self.park = park
        self.period = period
        self.timescale = timescale
        self._stop = threading.Event()

    def stop(self):
        self._stop.set()

    def run(self):
        while not self._stop.wait(self.period):
            _safe(self.beat)

    def beat(self):
        park = self.park
        # Both locks, like a command: the park's own threads, and any other
        # program (a kin, a console) that has the same park open. Without the
        # second, a room a kin had just built was written over and gone.
        with park.lock, tff_lock.save_lock(park.save_path):
            E.STATE_FILE = Path(park.save_path)
            state = E.load_state()
            events = tick_world(state, time.time(), self.timescale)
            E.save_state(state)
            # The park's own scheduled copy. A hosted park can run for days
            # without anybody typing, so the turn-driven call in tff_play
            # would never fire on the very parks most worth protecting --
            # the one lost on 2026-09-02 was hosted and idle.
            _safe(lambda: P.maybe_auto_backup(park.save_path))
            # The world's own voice, reworded in announcements.txt.
            _voice = A.format_announcement("world_voice_name")
            for line in events:
                park.feed.append({"who": _voice, "text": line})
            # A quiet observation, on its own, without being asked. This is
            # what an ambient moment was always meant to be: hanging it off a
            # `look` made it something you had to go and fetch. The console
            # already paints, chimes and speaks anything that lands here, so
            # the whole delivery problem was solved before this line existed.
            # Rate-limited by ambient_interval_seconds, shared with the `look`
            # path so a park can't say the same thing twice.
            moment = _safe(lambda: P._ambient_moment(park.save_path))
            if moment:
                park.feed.append({"who": _voice, "text": moment})


# The largest request body we will read. A real command is a short line of
# text ("breed Chinchilla Nook 7"); 64 KB is enormous next to that and small
# next to anything that could trouble the machine.
#
# It exists because the size was previously whatever the CLIENT claimed, and
# both checks below happen before the password is looked at -- so anyone able
# to reach the port could hang a handler thread forever by promising bytes
# that never arrived. See dev/server_body_limit_smoke.py.
MAX_BODY_BYTES = 64 * 1024



def make_handler(park, password, owner_key=""):
    def _who(pw, name=None):
        with park.lock:             # the owner may be changing the list
            return tff_people.come_in(park.save_path, pw, password, owner_key,
                                      name)

    def _turned_away(self, pw):
        """Nobody by that password: say so, and count it if it was a guess."""
        tff_people.guessing(self._from(), pw)
        return self._send(401, {"error": "bad or missing password"})

    class Handler(BaseHTTPRequestHandler):
        timeout = 15        # somebody who never finishes asking is let go

        def log_message(self, *a):
            pass                                   # keep the console quiet

        def _send(self, code, obj):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _from(self):
            """Who's knocking. Behind a web server on this machine everybody
            looks like the web server, which says who they really are."""
            here = self.client_address[0].replace("::ffff:", "")
            told = self.headers.get("X-Forwarded-For", "").split(",")[-1].strip()
            return told if told and here in ("127.0.0.1", "::1") else here

        def do_GET(self):
            if tff_people.guessing(self._from()):
                return self._send(429, {"error": "too many wrong passwords"})
            u = urlparse(self.path)
            q = parse_qs(u.query)
            pw = (q.get("password") or [None])[0]
            if not _who(pw):
                return _turned_away(self, pw)
            if u.path == "/ping":
                return self._send(200, {"ok": True})
            if u.path == "/feed":
                # A client that sends nonsense here used to take the handler
                # thread down with it: int() raised and nothing caught it, so
                # the caller got a dropped socket instead of an answer.
                try:
                    since = int((q.get("since") or ["0"])[0])
                except (TypeError, ValueError):
                    return self._send(400, {"error": "since must be a number"})
                entries, count = park.feed_since(max(0, since))
                return self._send(200, {"entries": entries, "count": count})
            if u.path == "/hint":
                return self._send(200, {"hint": park.hint()})
            return self._send(404, {"error": "no such path"})

        def do_POST(self):
            if tff_people.guessing(self._from()):
                self.close_connection = True
                return self._send(429, {"error": "too many wrong passwords"})
            # Everything in this block runs BEFORE the password is checked,
            # because it has to: we cannot read the password out of a body we
            # are refusing to read. So it is all written to be safe from an
            # unauthenticated stranger.
            try:
                length = int(self.headers.get("Content-Length", 0))
            except (TypeError, ValueError):
                self.close_connection = True
                return self._send(400, {"error": "bad content-length"})
            if length < 0 or length > MAX_BODY_BYTES:
                # Answered without reading a byte of it. The connection is
                # closed rather than kept alive: we are deliberately leaving
                # an unread body on the wire, and a reused connection would
                # then start parsing it as the next request.
                self.close_connection = True
                return self._send(413, {"error": "body too large"})
            try:
                raw_body = self.rfile.read(length)
            except OSError:
                self.close_connection = True
                return self._send(400, {"error": "could not read body"})
            try:
                data = json.loads(raw_body or b"{}")
            except ValueError:
                return self._send(400, {"error": "bad json"})
            if not isinstance(data, dict):
                return self._send(400, {"error": "expected a json object"})
            if urlparse(self.path).path == "/report":
                return self._send(*tff_report.receive(data.get("report"),
                                                      self._from()))
            who = (str(data.get("name") or "")).strip() or "someone"
            them = _who(str(data.get("password") or ""), who)
            if not them:
                return _turned_away(self, str(data.get("password") or ""))
            if urlparse(self.path).path == "/command":
                who = them["name"]
                text = data.get("text") or ""
                reply = park.run_command(who, text, data.get("say"),
                                         them["owner"], them["may"])
                # `awaiting` says the game is holding an open question for this
                # player -- mid-walkthrough, mid-edit, or asked something it
                # wants a yes to. A harness that limits how many moves a kin
                # may take per turn needs this to tell "still filling in the
                # form I asked for" from "wandering the park", and the reply
                # text alone can't say it. Extra key, so an older client that
                # only reads "reply" is unaffected.
                return self._send(200, {
                    "reply": reply,
                    "awaiting": bool(_safe(
                        lambda: P.awaiting_answer(park.save_path, who))),
                })
            return self._send(404, {"error": "no such path"})

    return Handler


class _OneServer(ThreadingHTTPServer):
    """On Windows, "reuse the address" lets a second park open on the same door,
    and the two write over each other. Elsewhere it only means a quick restart."""

    allow_reuse_address = os.name != "nt"


class _DualStackServer(_OneServer):
    """A server reachable at BOTH kinds of address a machine has.

    A computer has two families of address -- IPv4 (127.0.0.1) and IPv6 (::1)
    -- and "localhost" names both. Windows tries the IPv6 one FIRST. Bound to
    0.0.0.0 the park only answers on IPv4, so a client typing `localhost` opens
    a connection to ::1, waits for it to time out, and only then falls back to
    the address that works.

    Measured on a real park: `localhost` 2013 ms a command, `127.0.0.1` 1 ms.
    Two thousand times, for one word, with nothing on screen to say why -- and
    it lands on whoever typed the more natural of the two names. Hearthkin's
    park settings accept `localhost` quite happily, so a kin could pay that on
    every single turn forever without anybody knowing where it went.

    Binding IPv6 with V6ONLY switched off accepts both families on one socket.
    Callers get an IPv4-mapped address for IPv4 clients, which the code above
    never inspects, so nothing downstream changes.
    """

    address_family = socket.AF_INET6

    def server_bind(self):
        # Off, not merely absent: some systems default this ON, and there the
        # dual-stack socket would silently answer IPv6 only -- turning a slow
        # IPv4 client into a broken one, which is a worse trade than the delay
        # this exists to remove.
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except (AttributeError, OSError):
            pass
        super().server_bind()


def _make_httpd(host, port, handler):
    """The listening socket: both address families where that is possible,
    plain IPv4 where it is not.

    A machine with IPv6 switched off must still be able to run a park, so the
    fallback is exactly the behaviour this had before -- never an error, never
    a refusal to start. The worst case is what everybody had yesterday.
    """
    wildcard = host in ("", "0.0.0.0", "::", "*")
    if wildcard and socket.has_ipv6:
        try:
            return _DualStackServer(("::", port), handler)
        except OSError:
            pass                     # no usable IPv6 here -- fall through
    return _OneServer((host, port), handler)


def build_server(save_path, password, host="127.0.0.1", port=8765,
                 heartbeat_seconds=5.0, timescale=1.0, owner_key=""):
    """Construct (but don't start) the server and its heartbeat. Returns
    (httpd, park, heartbeat) -- the heartbeat is created but NOT started, so
    callers/tests decide when the world's clock begins. heartbeat is None if
    heartbeat_seconds <= 0."""
    E.ensure_user_data_dir(); E.load_types(); E.load_text_assets()
    park = Park(save_path)
    tff_report.file_them()      # any that couldn't be opened last time
    httpd = _make_httpd(host, port, make_handler(park, password, owner_key))
    hb = None
    if heartbeat_seconds and heartbeat_seconds > 0:
        hb = Heartbeat(park, heartbeat_seconds, timescale)
    return httpd, park, hb


def _stop(*_):
    """Linux stops a service by asking it to; that's the same as Ctrl+C."""
    raise KeyboardInterrupt


def main(argv):
    """`python tff_server.py server.txt` (a line for each: 'port = 8765'), or the
    park and then the same things as --port 8765. deploy/ has the first kind."""
    said = {"host": "127.0.0.1", "port": 8765, "password": "", "owner": "",
            "heartbeat-seconds": 5.0, "timescale": 1.0, "park": ""}
    if argv and argv[0].endswith(".txt"):
        said.update(tff_vocab.word_pairs(argv[0]))
    elif argv and not argv[0].startswith("--"):
        said.update({a[2:]: b for a, b in zip(argv[1:], argv[2:])
                     if a.startswith("--")}, park=argv[0])
    if not said["park"]:
        print("usage: python tff_server.py server.txt, or: python tff_server.py "
              "<park.json> --password SECRET [--host H] [--port P] [--owner NAME]")
        return 2
    if not (said["password"] or said["owner"]):
        print("refusing to start without --password or --owner (the door needs "
              "a lock)")
        return 2
    httpd, park, hb = build_server(
        said["park"], said["password"], said["host"], int(said["port"]),
        float(said["heartbeat-seconds"]), float(said["timescale"]))
    password = said["owner"] and tff_people.make_owner(said["park"], said["owner"])
    signal.signal(signal.SIGTERM, _stop)
    if hb:
        hb.start()
    print("Time for Family is open at %(host)s, port %(port)s. The park: %(park)s"
          % said, flush=True)
    if password:
        print("%s owns this park. Their password: %s\nOnce they're in, they can "
              "say 'new password for me', so this one isn't in a log."
              % (said["owner"], password), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nserver stopped.", flush=True)
        if hb:
            hb.stop()
        # A park being LOOKED at holds its bookkeeping in memory for a few
        # seconds rather than writing the whole thing out per look. On the way
        # down there is no later turn to carry it, so write it now, once
        # whoever is mid-move has finished.
        with park.lock:
            _safe(lambda: P.flush_park(park.save_path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
