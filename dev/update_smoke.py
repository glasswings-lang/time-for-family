"""Getting a newer version: told once, fetched on a yes, and only the real file.

The keeper, 30 Dec 2026: "just click a button in both and have it update lol or
type a command and get a confirmation and update". A pretend release here; the
real installer is run by installer/try_it.py.

Run from project root:   python dev/update_smoke.py    Exit 0 = clean.
"""

import hashlib
import json
import os
import pathlib
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

FILE = b"pretend installer" * 1000
release = {"version": "99.0.0", "digest": "sha256:" + hashlib.sha256(FILE).hexdigest()}


class GitHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        said = FILE if self.path.endswith(".exe") else json.dumps({
            "tag_name": "v" + release["version"], "assets": [{
                "name": "Time-for-Family-Setup.exe", "digest": release["digest"],
                "browser_download_url": there + "/setup.exe"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(said)))
        self.end_headers()
        self.wfile.write(said)


hub = ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
there = "http://127.0.0.1:%d/release" % hub.server_port
os.environ["TFF_RELEASES"] = there

import tff_update                                      # noqa: E402

_failures, ran, opened, told, asked, closed = [], [], [], [], [], []
tff_update.subprocess = type("S", (), {"Popen": staticmethod(ran.append)})
tff_update.webbrowser = type("W", (), {"open": staticmethod(opened.append)})


def check(cond, label, got=""):
    print(("  ok   " if cond else "  FAIL ") + label
          + ("" if cond else "\n       got: %r" % (str(got)[:600],)))
    if not cond:
        _failures.append(label)


def one(answer=True):
    for shelf in (ran, opened, told, asked, closed):
        shelf.clear()
    return tff_update.Updater(
        told.append, lambda q: asked.append(q) or answer,
        lambda: closed.append(True))


def looked(u, tries=50):
    u.look()
    for _ in range(tries):
        if u._waiting:
            break
        time.sleep(0.05)
    return u.news()


def typed(u, line="update"):
    took = u.take(line)
    for _ in range(200):
        if not u._busy:
            break
        time.sleep(0.05)
    return took


check(tff_update.newer("1.0.10", "1.0.9") and not tff_update.newer("1.0.1", "1.0.1")
      and not tff_update.newer("1.0.1", "1.1"), "later is later, not longer")

os.environ["TFF_INSTALLED"] = ""
from_source = looked(one(), 20)
os.environ["TFF_INSTALLED"] = "windows"
u = one()
said = looked(u)
check("99.0.0" in said and from_source == "",
      "an installed copy looks by itself, and one run from its source doesn't")
check("99.0.0" in said and "update" in said and not told,
      "told at the end of something else, not by itself", said)
check("99.0.0" in said and u.news() == "", "and told once", said)

typed(u)
check(asked and "Get it now?" in asked[0] and ran and closed
      and pathlib.Path(ran[0][0]).read_bytes() == FILE and "/REOPEN=yes" in ran[0],
      "a yes gets it, runs it and closes the game", (asked, told, ran))
u = one(answer=False)
typed(u)
check(asked and not ran and not closed and "not now" in told[-1], "a no doesn't", told)

release["digest"] = "sha256:" + "0" * 64
typed(one())
check(not ran and not closed and "Nothing has changed" in told[-1],
      "a file that isn't the released one is never run", told)
release["digest"] = ""
typed(one())
check(not ran and not closed, "nor one nobody vouches for", told)
try:
    tff_update.fetch("https://example.com/setup.exe", "")
    check(False, "nor one from anywhere else")
except ValueError:
    check(True, "nor one from anywhere else")

os.environ["TFF_INSTALLED"] = "linux"
typed(one())
check(opened and not ran and not closed, "a Mac or Linux opens the page", told)

release["version"] = tff_update.version()
typed(one())
check(not asked and "newest" in told[-1], "nothing newer: it says so", told)

release["version"] = "99.0.0"
u = one()
check(not u.take("update cat") and not u.take("look"),
      "'update cat' still means edit, and the park gets it")
typed(u, "update off")
after_off = looked(one(), 20)
typed(one(), "Update on.")
check("99.0.0" in looked(one()) and after_off == "",
      "'update off' stops it looking, and 'update on' starts it again", after_off)

hub.shutdown()
print("\n%s" % ("ALL PASS" if not _failures else "FAILED: %s" % _failures))
sys.exit(1 if _failures else 0)
