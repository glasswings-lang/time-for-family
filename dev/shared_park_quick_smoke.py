"""A command in a shared park reads things once, and backups still happen.

29 Dec 2026, the keeper's park on a small server: "the linode game lags". One
word typed opened 136 files, 83 of them the same one, read the whole park three
extra times, and made a new secure connection for itself. Counted here, not
timed: a count is the same on any computer.

Run from project root:   python dev/shared_park_quick_smoke.py    Exit 0 = clean.
"""

import builtins
import collections
import io
import pathlib
import sys
import tempfile
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

import tff_client                                      # noqa: E402
import tff_engine as E                                 # noqa: E402
import tff_play_core as core                           # noqa: E402
import tff_server                                      # noqa: E402

_failures = []


def check(cond, label, got=""):
    print(("  ok   " if cond else "  FAIL ") + label
          + ("" if cond else "\n       got: %r" % (got,)))
    if not cond:
        _failures.append(label)


SAVE = pathlib.Path(tempfile.mkdtemp()) / "park.json"
httpd, park, _hb = tff_server.build_server(str(SAVE), "latchkey", port=0,
                                           heartbeat_seconds=0)
lines = []
real_get = httpd.get_request
httpd.get_request = lambda: (lines.append(1), real_get())[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
for line in ("dig 300", "build indoor", "adopt cat", "look"):
    park.run_command("Quill", line)

opened, real = collections.Counter(), io.open


def spy(f, *a, **k):
    opened[pathlib.Path(str(f)).name] += 1
    return real(f, *a, **k)


core._aliases_path().write_text('{"verbs": {"zzfuss": "pet"}, "species": {}}',
                                encoding="utf-8")
park.run_command("Quill", "look")
io.open = builtins.open = spy
try:
    park.run_command("Quill", "look")
    park.run_command("Quill", "care for everyone")
finally:
    io.open = builtins.open = real
check(sum(opened.values()) > 0 and opened["aliases.json"] <= 2,
      "the taught words aren't opened over and over", opened.most_common(4))
check(sum(opened.values()) > 0 and opened["park.json"] == 0,
      "nor is the park, which is the one it just wrote", opened.most_common(4))
check("zzfuss" in core._load_aliases()["verbs"], "a word taught is still known")
core._aliases_path().write_text('{"verbs": {"zzfuss": "pet", "zzpat": "pet"}}',
                                encoding="utf-8")
import os                                              # noqa: E402
os.utime(core._aliases_path(), (1, 1))
check("zzpat" in core._load_aliases()["verbs"], "...and a new one at once")
core._load_aliases()["verbs"]["zzmine"] = "pet"
check(sorted(core._load_aliases()["verbs"]) == ["zzfuss", "zzpat"],
      "changing what's handed out doesn't change what's kept")

took = []
import tff_play                                        # noqa: E402
import tff_play_verbs                                  # noqa: E402
keep = tff_play_verbs.maybe_auto_backup
tff_play.maybe_auto_backup = tff_play_verbs.maybe_auto_backup = (
    lambda *a, **k: took.append(1))
park.run_command("Quill", "look")
tff_play.maybe_auto_backup = tff_play_verbs.maybe_auto_backup = keep
check(took == [1], "every command in a shared park still looks at whether a "
      "backup is due", took)

# Somebody who leaves in the moment between two commands is still told of. The
# park in memory has moved on by the time a command counts, so counting there
# (or moving the clock while looking at nicknames) loses them without a word.
import json                                            # noqa: E402
import tff_aliases                                     # noqa: E402
import tff_play_turn as turn                           # noqa: E402
park.run_command("Quill", "remember Indoor 1 as the nest")
for how in ("in memory", "from the file"):
    turn.flush_park(str(SAVE))
    if how == "from the file":
        turn.forget_parks()
        turn._GONE.clear()
    real_elapsed, once = E.apply_elapsed_time, []

    def leaves(state, *a, **k):
        real_elapsed(state, *a, **k)
        if not once:
            once.append(1)
            state.setdefault("remembered", []).append(
                {"name": "Zephyrine", "species": "cat", "reason": "grown"})
    E.apply_elapsed_time = leaves
    del park.feed[:]
    try:
        said = park.run_command("Quill", "look")
    finally:
        E.apply_elapsed_time = real_elapsed
    told = said + json.dumps(list(park.feed))
    check(told.count("Zephyrine") >= 1, "someone who leaves is told of (%s)" % how,
          told[:300])
    turn.flush_park(str(SAVE))
    check(any(r["name"] == "Zephyrine" for r in json.loads(
        SAVE.read_text(encoding="utf-8"))["remembered"]), "...and written down")
    del park.feed[:]
    said = park.run_command("Quill", "look") + json.dumps(list(park.feed))
    check(("nest" in said, said.count("Zephyrine")) == (True, 0),
          "the next look works, and doesn't tell it twice", said[:300])
check("the nest" in park.run_command("Quill", "go to the nest"),
      "their own name for a room still gets them there")

# ---- the player's side
back = tff_client.ServerBackend("127.0.0.1:%d" % httpd.server_address[1],
                                "latchkey", "Quill")
check(back.ping() is True, "a player gets in")
check("the nest" in back.command("look") and back.feed_count() >= 0,
      "and plays, on whatever kind of line the park has")
wrong = tff_client.ServerBackend(back.base, "nope", "Quill")
for _ in range(2):
    try:
        wrong.ping()
        check(False, "a wrong password is let in!")
    except Exception as exc:
        check(getattr(exc, "code", None) == 401, "a wrong password is still a 401",
              repr(exc))
httpd.shutdown()
httpd.server_close()
try:
    back.command("look")
    check(False, "a park that's gone answered")
except Exception as exc:
    check(back._line is None and isinstance(exc, OSError), "a park that's gone says so, and the next try "
          "starts afresh", repr(exc))


class Keeps(tff_server.BaseHTTPRequestHandler):
    """A web server in front of a park, which keeps the line open."""
    protocol_version = "HTTP/1.1"
    made = 0

    def setup(self):
        Keeps.made += 1
        super().setup()

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "12")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *_a):
        pass


front = tff_server.ThreadingHTTPServer(("127.0.0.1", 0), Keeps)
threading.Thread(target=front.serve_forever, daemon=True).start()
back = tff_client.ServerBackend("127.0.0.1:%d/park" % front.server_address[1], "x", "Q")
for _ in range(5):
    back.ping()
check(Keeps.made == 1, "five questions, one line", Keeps.made)
back._used -= 60
back.ping()
check(Keeps.made == 2, "one that's been quiet a while isn't trusted", Keeps.made)
front.shutdown()

print()
print("%d FAILED" % len(_failures) if _failures else "ALL PASS")
sys.exit(1 if _failures else 0)
