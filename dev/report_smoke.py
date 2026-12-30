"""Saying something's wrong, from any copy of the game, and it arrives.

The keeper, 30 Dec 2026, with testers finding rough edges on their own
computers: "we're doing this the professional way or we're not doing it at
all." A real park server here, a pretend GitHub, and nothing leaves the machine.

Run from project root:   python dev/report_smoke.py    Exit 0 = clean.
"""

import json
import os
import pathlib
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

issues = []


class GitHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        said = self.rfile.read(int(self.headers["Content-Length"]))
        issues.append((self.path, self.headers["Authorization"], json.loads(said)))
        self.send_response(201)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")


hub = ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
os.environ["TFF_GITHUB_API"] = "http://127.0.0.1:%d" % hub.server_port
os.environ["TFF_REPORT_TO"] = "http://127.0.0.1:1"      # nobody there yet

import tff_client                                      # noqa: E402
import tff_engine as E                                 # noqa: E402
import tff_report                                      # noqa: E402
import tff_server                                      # noqa: E402

_failures = []


def check(cond, label, got=""):
    print(("  ok   " if cond else "  FAIL ") + label
          + ("" if cond else "\n       got: %r" % (str(got)[:600],)))
    if not cond:
        _failures.append(label)


E.ensure_user_data_dir()
save = str(pathlib.Path(tempfile.mkdtemp()) / "park.json")
solo = tff_client.LocalBackend(save, "Quill")


def waiting():
    return list((E.USER_DATA_DIR / "reports-waiting").glob("*.txt"))


# ---- on somebody's own computer, with no way through
solo.command("dig 5")
said = solo.command("report")
check("What went wrong" in said, "it asks", said)
said = solo.command("@everyone my cat vanished")
check("Send it?" in said and "> dig 5" in said and "Time for Family" in said,
      "and shows everything before anything goes", said)
check("public page anybody can read" in said and "Quill" not in said,
      "it says who can read it, and leaves the name out", said)
said = solo.command("yes")
check("kept it" in said and len(waiting()) == 1 and not issues,
      "no way through: it says so and keeps it", said)
check("> dig 5" in str(solo.read_new(0))
      and "cat vanished" not in str(solo.read_new(0)),
      "a report is never the park's news", solo.read_new(0))
said = solo.command("report the den is odd")
check("Send it?" in said, "all in one line works", said)
said = solo.command("no")
check("nothing was sent" in said and len(waiting()) == 1, "no means no", said)

# ---- the park server, and the one kept goes with the next
httpd, park, _ = tff_server.build_server(
    str(pathlib.Path(tempfile.mkdtemp()) / "shared.json"), "secret", port=0,
    heartbeat_seconds=0)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
there = "http://127.0.0.1:%d" % httpd.server_address[1]
os.environ["TFF_REPORT_TO"] = there

joined = tff_client.ServerBackend(there, "secret", "Juniper")
joined.command("look")
joined.command("report")
said = joined.command("the pond says nothing")
check("Send it?" in said and "> look" in said, "joined to a park: the same", said)
said = joined.command("yes")
check("Sent" in said and not waiting(), "it arrives, and the kept one too", said)

# ---- a kin, who types straight into the park. The real server can't reach the
# internet, its own address included: its helper has to do the delivering.
(E.USER_DATA_DIR / "github.txt").write_text(
    "token = pretend\nrepo = someone/reports\n", encoding="utf-8")
os.environ["TFF_REPORT_TO"] = "http://127.0.0.1:1"
park.run_command("Tamsin", "report the pond says nothing")
said = park.run_command("Tamsin", "yes")
check("Sent" in said, "somebody typing into the park can too", said)
tff_report.file_them()                                  # what the helper does

until = time.time() + 20
while len(issues) < 3 and time.time() < until:
    time.sleep(0.2)
titles = [i[2]["title"] for i in issues]
check(len(issues) == 3 and issues[0][0] == "/repos/someone/reports/issues"
      and issues[0][1] == "Bearer pretend", "three issues are opened", titles)
check(any("cat vanished" in t for t in titles) and not any("@" in t for t in titles)
      and all(i[2]["body"].startswith("```") for i in issues),
      "and nobody's @name calls anybody", titles)

# ---- a stranger can't fill the server
codes = [tff_report.receive("x", "stranger")[0] for _ in range(8)]
check(codes.count(200) == 6 and codes[-1] == 429, "only so many an hour", codes)
check(tff_report.receive("x" * 20000, "other")[0] == 400, "and not so big")

httpd.shutdown()
print("\n%s" % ("ALL PASS" if not _failures else "FAILED: %s" % _failures))
sys.exit(1 if _failures else 0)
