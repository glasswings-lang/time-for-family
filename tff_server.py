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

import hmac
import io
import json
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

    def run_command(self, who, text, say=None):
        with self.lock:
            # "remember Indoor 1 as the cat cottage" is personal bookkeeping,
            # not a park move -- store it for this player and don't broadcast.
            remembered = tff_aliases.handle_remember(
                self.save_path, self.store_path, who, text)
            if remembered is not None:
                return remembered
            # Rewrite this player's own room nicknames to real names before the
            # game sees them. Their private names never reach the engine.
            text = tff_aliases.translate(self.store_path, who, text,
                                         save_path=self.save_path)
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


def _snapshot_ids(state):
    ids = {}
    for room in state.get("rooms", []):
        for c in room.get("creatures", []):
            ids[c.get("id")] = c.get("name", "a little one")
    for c in state.get("village", []):
        ids[c.get("id")] = c.get("name", "a little one")
    for c in state.get("den", []):
        ids[c.get("id")] = c.get("name", "a little one")
    return ids


def _snapshot_details(state):
    """Like _snapshot_ids, but carries each creature's species and where it
    lives too, so an arrival can be announced as WHO, WHAT, and WHERE -- not
    just a bare list of names."""
    out = {}
    for room in state.get("rooms", []):
        where = room.get("name", "a room")
        for c in room.get("creatures", []):
            out[c.get("id")] = (c.get("name", "a little one"),
                                c.get("species", ""), where)
    for c in state.get("village", []):
        out[c.get("id")] = (c.get("name", "a little one"),
                            c.get("species", ""), "the village")
    for c in state.get("den", []):
        out[c.get("id")] = (c.get("name", "a little one"),
                            c.get("species", ""), "the den")
    return out


def _species_word(species):
    spec = E.SPECIES_DATA.get(species, {}).get("spec", {})
    return spec.get("name", "creature").lower()


def _format_arrivals(records):
    """Turn (name, species, where) tuples into a feed-ready phrase grouped by
    room: 'Pepper (cat) and Sage (cat) in Cozy Room; Rue (rabbit) in the den'.
    Says what each newcomer is and where they landed, keeping the names."""
    by_where = {}
    for name, species, where in records:
        by_where.setdefault(where, []).append(
            "%s (%s)" % (name, _species_word(species)))
    return "; ".join("%s in %s" % (_join_names(who), where)
                     for where, who in by_where.items())


# These moved into tff_play on 2026-08-21 so a SOLO park can say the same
# things a hosted one does -- see the block above _away_report there. The names
# stay bound here so every call site in this file, and every test that reaches
# for one, goes on working.
_join_names = P._join_names
_FEED_NAME_CAP = P._FEED_NAME_CAP
_cap_names = P._cap_names
_autobreed_feed_lines = P._autobreed_feed_lines
_litter_word = P._litter_word
_meter_feed_lines = P._meter_feed_lines
_need_feed_lines = P._need_feed_lines
_life_feed_lines = P._life_feed_lines
_den_feed_lines = P._den_feed_lines
_expecting_no_room_lines = P._expecting_no_room_lines


def _tick_world_unwrapped(state, now, timescale=1.0):
    """Advance the shared world by the real time elapsed since state['last_tick']
    (x timescale): age everyone, bond pairs, auto-breed on the game's interval,
    deliver babies, move life stages, let elders produce. Mirrors the desktop
    game's on_tick, so a HOSTED park lives whether or not anyone is issuing
    commands -- the fix for 'no breeding, nobody's kept'. Mutates state in place
    and advances last_tick. Each engine pass is wrapped so one bad pass can't
    stop the clock. Returns a list of feed lines (den homecoming + the "ready to
    leave, keep one?" prompt) so world events that happen offscreen aren't SILENT
    -- the fix for 'everything happens outside the window and NVDA never hears
    it'."""
    if state.get("time_paused"):
        # Same rule as apply_elapsed_time: the clock doesn't run while
        # paused, and last_tick still moves so the paused stretch is never
        # replayed as a catch-up window on resume. Two clocks, one rule.
        state["last_tick"] = now
        return []
    last = state.get("last_tick", now)
    delta = max(0.0, now - last) * max(0.0, timescale)
    # Cap a single beat's advance (48 game-hours) so a stale last_tick -- the
    # server was off, or timescale multiplies a long real gap -- can't warp the
    # whole park in one jump. During a live run last_tick stays fresh, so this
    # only ever bites the first beat after a gap.
    delta = min(delta, 48 * 3600.0)
    if delta <= 0:
        state["last_tick"] = now
        return []
    pace = E.lifecycle_pace() or 1
    age_delta = delta / pace
    # Age every creature, wherever it lives.
    lists = [r.get("creatures", []) for r in state.get("rooms", [])]
    lists.append(state.get("village", []))
    lists.append(state.get("den", []))
    for clist in lists:
        for c in clist:
            c["age_seconds"] = E.cat_age_seconds(c) + age_delta
            c.pop("age_days", None)
    # Meter decay, so 'care for' keeps meaning.
    for room in state.get("rooms", []):
        spec = E.ROOM_TYPES.get(room.get("type", "indoor"), {})
        ml = {m["key"]: m for m in spec.get("meters", [])}
        # Scaled by who's actually in the room, exactly as apply_elapsed_time
        # does it -- two copies of this loop exist and they must not drift.
        counts = E.room_species_counts(room)
        for meter in list(room.get("meters", {}).keys()):
            dec = (delta / E.meter_decay_seconds_for(ml.get(meter, {}))
                   * E.room_meter_load(room, meter, counts))
            room["meters"][meter] = max(0.0, room["meters"][meter] - dec)
    # Everything each species needs looking after, PETTING INCLUDED.
    # Deliberately the SAME function apply_elapsed_time calls, not a mirror of
    # it: the meter loop above is a hand-copy and carries a comment begging it
    # not to drift, which is a rule a shared call enforces instead of asking
    # for.
    #
    # Affection used to be a hand-copy here too -- a second decay loop written
    # out beside apply_elapsed_time's, needed because the heartbeat ate the
    # elapsed window every few seconds and a command's own catch-up then saw
    # ~0. That reason still holds; what changed is that petting is a need now,
    # so this one call covers it and the copy is gone. Room creatures only,
    # unchanged: you cannot pet the village offscreen, and decaying it there
    # would quietly kill breeding.
    E.decay_creature_needs(state, delta)
    # Captured, not discarded: these are the park's own life and the feed is
    # how anyone hears it. Both passes already computed this on every beat.
    new_pairs = _safe(lambda: E.progress_pairing(state, delta)) or []
    new_friends = _safe(lambda: E.progress_friendships(state, delta)) or []
    # Auto-breed once per auto_breed_interval of GAME time accumulated (so the
    # rate is unchanged; the world just no longer needs the app open to advance).
    # Absent means OFF -- see the same rule in E.catch_up_auto_breeding. The
    # heartbeat is the one that ran day and night, so this default mattered
    # most here.
    #
    # The gate is `any_auto_breeding`, not the park-wide flag, and each room is
    # asked for its own answer. Both of those were wrong here, in opposite
    # directions, and only while the park was actually RUNNING: the park-wide
    # flag alone meant a room switched on by itself never bred unless the whole
    # park was on, and breeding every room regardless meant a room switched OFF
    # bred anyway. The offline catch-up has always done this correctly -- the
    # helpers exist for exactly this, and `any_auto_breeding`'s own note says
    # "a park switched off can still have one room that was switched on". So
    # the per-room switch worked while you were away and was ignored while you
    # were there, which is the hardest possible version to notice.
    conceived = []
    if _safe(lambda: E.any_auto_breeding(state)):
        interval = max(60, int(E.SETTINGS.get("auto_breed_interval_seconds", 3600) or 3600))
        acc = state.get("_hb_breed_acc", 0.0) + delta
        n = min(48, int(acc // interval))
        state["_hb_breed_acc"] = acc - n * interval
        for _ in range(n):
            for room in list(state.get("rooms", [])):
                if not _safe(lambda room=room: E.room_auto_breeding(state, room)):
                    continue
                res = _safe(lambda room=room:
                            E.attempt_breed(state, room["id"], now=now))
                # KEEP the result. Every other pass on this beat had its
                # results wired to the feed; this one still dropped them, so
                # auto-breeding bred in total silence -- babies appeared and
                # nothing ever said a pair was expecting. The words were
                # already written and registered (`auto_breed_conceived_*`),
                # and had simply never had a caller.
                if res and res[0] == "conceived" and res[1]:
                    conceived.append((room, res[1]))
            # A no-op by design: the village is a sanctuary and nothing breeds
            # there. Kept as the stable seam its own docstring describes.
            _safe(lambda: E.auto_breed_village(state))
    # Settle a batch of whatever is still nesting. This is what makes a big
    # `breed` stop being a wait: the command starts the litters, the world
    # brings them in while the player carries on.
    _safe(lambda: E.deliver_nesting(state, now=now))
    _safe(lambda: E.process_expecting(state, now=now))
    expecting_warned = _safe(
        lambda: E.check_expecting_room_space(state))
    new_stages = _safe(lambda: E.life_stage_transitions_pass(state))
    # Resolve the den: overflow young that just grew up leave the nursery for
    # the wild (or the village if a disability keeps them from the wild); the
    # ones still growing stay, and a keep-cue fires once when they arrive. (The
    # GUI runs it too; it's the den's exit door.) The result carries what
    # happened so the feed can SPEAK it (arrivals alone can't say "keep one").
    den_res = _safe(lambda: E.den_homecoming_pass(state, now=now))
    produced = _safe(lambda: E.elder_production_pass(state, now=now))
    _safe(lambda: E.clear_expired_dependencies(state, now=now))
    state["last_tick"] = now
    lines = _life_feed_lines(new_pairs, new_stages, new_friends)
    lines.extend(_safe(lambda: _autobreed_feed_lines(state, conceived, now)) or [])
    lines.extend(_safe(lambda: _meter_feed_lines(state)) or [])
    lines.extend(_safe(lambda: _need_feed_lines(state)) or [])
    if den_res:
        lines.extend(_den_feed_lines(state, den_res))
    if produced:
        summary = E.summarize_production(produced)
        if summary:
            lines.append(A.format_announcement(
                "elders_produced", summary=summary))
    lines.extend(_expecting_no_room_lines(state, expecting_warned) or [])
    return lines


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
        with park.lock:
            E.STATE_FILE = Path(park.save_path)
            state = E.load_state()
            before = _snapshot_ids(state)
            events = tick_world(state, time.time(), self.timescale)
            E.save_state(state)
            # The park's own scheduled copy. A hosted park can run for days
            # without anybody typing, so the turn-driven call in tff_play
            # would never fire on the very parks most worth protecting --
            # the one lost on 2026-09-02 was hosted and idle.
            _safe(lambda: P.maybe_auto_backup(park.save_path))
            after = _snapshot_details(state)
            arrived = [rec for i, rec in after.items() if i not in before]
            # The world's own voice in the feed. Both the AUTHOR name and the
            # arrival TEXT come from announcements.txt so an operator can
            # reword either without touching Python -- 'the sanctuary' was
            # hard-coded twice in the server before, and neither reached the
            # editable-text layer everything else uses. Keys: world_voice_name
            # (the who) and world_voice_arrival (the text).
            _voice = A.format_announcement("world_voice_name")
            if arrived:
                park.feed.append({
                    "who": _voice,
                    "text": A.format_announcement(
                        "world_voice_arrival",
                        arrivals=_format_arrivals(arrived),
                        names=", ".join(name for name, _, _ in arrived))})
            # The rich den lines (ready-to-leave / send-offs) are already
            # composed by the engine's own announcement calls, so they flow
            # verbatim -- only the author name needs the file-edit hook.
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



def tick_world(state, now, timescale=1.0):
    """One heartbeat (see _tick_world_unwrapped), counted as one move for the
    word files: each is asked about once (tff_engine.one_move)."""
    with E.one_move():
        return _tick_world_unwrapped(state, now, timescale)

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
            if not _ok(data.get("password")):
                return self._send(401, {"error": "bad or missing password"})
            if urlparse(self.path).path == "/command":
                who = (data.get("name") or "someone").strip() or "someone"
                text = data.get("text") or ""
                reply = park.run_command(who, text, data.get("say"))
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


class _DualStackServer(ThreadingHTTPServer):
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
    return ThreadingHTTPServer((host, port), handler)


def build_server(save_path, password, host="127.0.0.1", port=8765,
                 heartbeat_seconds=5.0, timescale=1.0):
    """Construct (but don't start) the server and its heartbeat. Returns
    (httpd, park, heartbeat) -- the heartbeat is created but NOT started, so
    callers/tests decide when the world's clock begins. heartbeat is None if
    heartbeat_seconds <= 0."""
    E.ensure_user_data_dir(); E.load_types(); E.load_text_assets()
    park = Park(save_path)
    httpd = _make_httpd(host, port, make_handler(park, password))
    hb = None
    if heartbeat_seconds and heartbeat_seconds > 0:
        hb = Heartbeat(park, heartbeat_seconds, timescale)
    return httpd, park, hb


def main(argv):
    if not argv or argv[0].startswith("--"):
        print("usage: python tff_server.py <park.json> --password SECRET "
              "[--host H] [--port P]")
        return 2
    save_path = argv[0]
    host, port, password = "127.0.0.1", 8765, None
    heartbeat_seconds, timescale = 5.0, 1.0
    for i, a in enumerate(argv):
        if a == "--host" and i + 1 < len(argv):
            host = argv[i + 1]
        elif a == "--port" and i + 1 < len(argv):
            port = int(argv[i + 1])
        elif a == "--password" and i + 1 < len(argv):
            password = argv[i + 1]
        elif a == "--heartbeat-seconds" and i + 1 < len(argv):
            heartbeat_seconds = float(argv[i + 1])
        elif a == "--timescale" and i + 1 < len(argv):
            timescale = float(argv[i + 1])
    if not password:
        print("refusing to start without --password (the door needs a lock)")
        return 2
    httpd, park, hb = build_server(save_path, password, host, port,
                                   heartbeat_seconds, timescale)
    if hb:
        hb.start()
    print("Time for Family server on http://%s:%d  (park: %s)" %
          (host, port, save_path))
    print("  heartbeat: every %gs, timescale x%g%s" %
          (heartbeat_seconds, timescale, "" if hb else "  (OFF)"))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nserver stopped.")
        if hb:
            hb.stop()
        # A park being LOOKED at holds its bookkeeping in memory for a few
        # seconds rather than writing the whole thing out per look. On the way
        # down there is no later turn to carry it, so write it now.
        try:
            P.flush_park(save_path)
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))