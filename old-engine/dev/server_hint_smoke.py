"""Smoke test: a served park can say what's worth doing right now.

The park has always known -- `tff_carer.opportunities` reads the state and
returns concrete moves ("Nimbus and Biscuit are grown and bonded... `breed
Chinchilla Nook 7`"). A player reading the save file locally could ask it.
Over the network there was no way to ask at all: the server exposed /ping,
/feed and /command, so anyone playing a SERVED park got no salience whatever.

That gap matters more than a missing convenience. An open field, plus one
command that never fails, is exactly the shape that teaches a player to
retreat to `care for everyone` and narrate contentment instead of engaging --
already observed in this park's own logs, where six near-miss commands in a
row trained exactly that. The hint is the documented antidote: recognition
over recall, one concrete thing.

Pinned here:
  1. /hint returns a real, actionable command for a park with something to do
  2. it is NOT a care-everyone suggestion when better things exist
  3. it needs the password, like every other route
  4. a park it can't read yields no hint rather than an error
  5. it never mutates the park -- asking is not playing

Run from the project root:   python dev/server_hint_smoke.py
Builds its own park and server on a spare port. Exit 0 = clean.
"""

import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play  # noqa: E402
import tff_server  # noqa: E402

PORT = 8791
PW = "smoke-password"
_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def build_park(save):
    """A park with something worth doing: a room, a pair, and space."""
    for _ in range(14):
        tff_play.command(save, "dig 100")
    tff_play.command(save, "build indoor")
    tff_play.command(save, "adopt cat")
    tff_play.command(save, "expand Indoor 1 to 8")


def get(path, password=PW, **q):
    q["password"] = password
    url = "http://127.0.0.1:%d%s?%s" % (PORT, path, urllib.parse.urlencode(q))
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.load(r)


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    save = str(tmp / "park.json")
    build_park(save)
    before = io.open(save, encoding="utf-8").read()

    # heartbeat off: this test is about the hint, not the world's clock, and a
    # ticking park would make "did asking change anything?" unanswerable.
    httpd, park, hb = tff_server.build_server(save, PW, port=PORT,
                                              heartbeat_seconds=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        check(get("/ping").get("ok") is True, "server is up")

        hint = get("/hint").get("hint")
        print("      hint:", (hint or {}).get("command"))
        check(isinstance(hint, dict) and hint.get("command"),
              "a park with something to do returns a concrete command")
        check(bool((hint or {}).get("text")),
              "the hint explains itself in words, not just a command")

        # The whole point: something specific, not the reflex that never fails.
        check((hint or {}).get("kind") != "care",
              "it suggests something better than care-everyone when there is one")

        # The command it names must actually be one the game accepts.
        reply = tff_play.command(save, (hint or {}).get("command", ""))
        check("didn't understand" not in reply.lower()
              and "i don't know" not in reply.lower(),
              "the suggested command is one the park actually understands")

        print("\n  the password guards it like every other route:")
        try:
            get("/hint", password="wrong")
            check(False, "a bad password is refused")
        except urllib.error.HTTPError as e:
            check(e.code == 401, "a bad password is refused (401)")

        print("\n  asking is not playing:")
        # (re-read AFTER the suggested command above, so compare to a fresh mark)
        mark = io.open(save, encoding="utf-8").read()
        get("/hint")
        get("/hint")
        check(io.open(save, encoding="utf-8").read() == mark,
              "asking for a hint twice leaves the park untouched")

        print("\n  an unreadable park degrades quietly:")
        broken = tff_server.Park(str(tmp / "does-not-exist.json"))
        check(isinstance(broken, tff_server.Park) and broken.hint() is None,
              "a park it cannot read yields no hint rather than raising")
    finally:
        httpd.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 56)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s):")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- a served park can say what's worth doing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
