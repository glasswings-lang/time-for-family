"""Smoke test: a malformed or enormous request can't take the server down.

The multiplayer server read the request body by trusting what the client SAID
the body was:

    length = int(self.headers.get("Content-Length", 0))
    data = json.loads(self.rfile.read(length) or b"{}")

Two ways that goes wrong, and neither needs the password -- both happen before
any password is checked, so anyone who can reach the port can do them:

  * Content-Length: abc        int() raises, nothing catches it, the handler
                               thread dies mid-request and the caller gets a
                               dropped connection instead of an answer.

  * Content-Length: 1e10       read() waits for ten billion bytes that are
                               never coming. The thread blocks forever holding
                               a connection, and if the bytes DO come the
                               server tries to hold all of them in memory.

Neither is exotic. The first is a typo in anything hand-writing a request; the
second is one line of netcat. On a park meant to be reachable by people who
aren't in the room, "a stranger can hang your server" is the difference
between a game and an outage nobody can tell you about.

Pinned here:
  1. a malformed Content-Length gets a real HTTP answer, not a dropped socket
  2. an enormous Content-Length is refused PROMPTLY, without waiting for a
     body that will never arrive
  3. an oversized real body is refused
  4. a malformed ?since= gets an answer rather than killing the handler
  5. ordinary play still works afterwards -- the server survived all of it

Checks 1-4 are assertions that something bad did NOT happen, so 5 is the
positive control: it proves the server was alive to be tested, rather than the
whole file passing because nothing was listening.

Run from the project root:   python dev/server_body_limit_smoke.py
Builds its own park and server on a spare port. Exit 0 = clean.
"""

import json
import pathlib
import socket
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

PORT = 8793
PW = "smoke-password"
# Generous next to a real command ("breed Chinchilla Nook 7") and still far
# below anything that threatens the box.
REPLY_WAIT = 5.0
_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def raw(request_bytes, wait=REPLY_WAIT):
    """Send bytes verbatim and return whatever comes back before `wait`.

    Deliberately not urllib: the whole point is to send requests urllib would
    refuse to build. Returns b"" when the server said nothing at all, which is
    what a died-mid-request handler looks like from a client.
    """
    s = socket.create_connection(("127.0.0.1", PORT), timeout=wait)
    try:
        s.sendall(request_bytes)
        s.settimeout(wait)
        out = b""
        while b"\r\n\r\n" not in out:
            try:
                chunk = s.recv(4096)
            except (socket.timeout, OSError):
                break
            if not chunk:
                break
            out += chunk
        return out
    finally:
        try:
            s.close()
        except OSError:
            pass


def status_of(response_bytes):
    if not response_bytes:
        return None
    first = response_bytes.split(b"\r\n", 1)[0].decode("latin-1", "replace")
    parts = first.split()
    if len(parts) >= 2 and parts[1].isdigit():
        return int(parts[1])
    return None


def post_raw(headers_extra, body=b""):
    req = (
        "POST /command HTTP/1.1\r\n"
        "Host: 127.0.0.1\r\n"
        "Content-Type: application/json\r\n"
        + headers_extra +
        "Connection: close\r\n"
        "\r\n"
    ).encode("latin-1") + body
    return raw(req)


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    save = str(tmp / "park.json")
    tff_play.command(save, "dig 10")          # enough to make a real park file

    httpd, park, hb = tff_server.build_server(save, PW, port=PORT,
                                              heartbeat_seconds=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        # Positive control up front too: if this fails, nothing below means
        # anything, because "no answer" would be the expected result of a
        # server that never started.
        url = "http://127.0.0.1:%d/ping?%s" % (
            PORT, urllib.parse.urlencode({"password": PW}))
        with urllib.request.urlopen(url, timeout=10) as r:
            check(json.load(r).get("ok") is True, "server is up (control)")

        print("\n  a request that lies about its size:")

        st = status_of(post_raw("Content-Length: abc\r\n"))
        check(st is not None,
              "a malformed Content-Length gets an answer, not a dropped socket")
        check(st == 400,
              "...and the answer is 400 (it says what was wrong)")

        st = status_of(post_raw("Content-Length: 10000000000\r\n"))
        check(st is not None,
              "an enormous Content-Length is answered without waiting for the body")
        check(st == 413,
              "...and the answer is 413 (too large)")

        big = b'{"password":"%s","name":"x","text":"%s"}' % (
            PW.encode(), b"a" * 200000)
        st = status_of(post_raw("Content-Length: %d\r\n" % len(big), big))
        check(st == 413, "an oversized real body is refused")

        print("\n  a request that lies about its query:")

        bad = ("GET /feed?since=abc&password=%s HTTP/1.1\r\n"
               "Host: 127.0.0.1\r\nConnection: close\r\n\r\n" % PW)
        st = status_of(raw(bad.encode("latin-1")))
        check(st is not None,
              "a malformed ?since= gets an answer, not a dropped socket")
        check(st == 400, "...and the answer is 400")

        print("\n  and the server lived through all of it:")

        payload = json.dumps({"password": PW, "name": "smoke",
                              "text": "look"}).encode("utf-8")
        req = urllib.request.Request(
            "http://127.0.0.1:%d/command" % PORT, data=payload,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            reply = json.load(r).get("reply") or ""
        check(bool(reply.strip()),
              "an ordinary command still works afterwards (control)")

    finally:
        httpd.shutdown()

    print()
    if _failures:
        print("%d FAILED:" % len(_failures))
        for f in _failures:
            print("  " + f)
        return 1
    print("server body-limit smoke: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
