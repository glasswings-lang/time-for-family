"""A park on a server somewhere: started from one file, stopped by being asked.

What deploy/ needs to be true. No window, so no launcher to be the owner: the
file says whose park it is, and they're told a password once. Linux stops a
service with a signal, and nothing may be lost by it (29 Dec 2026).

Run from project root:   python dev/server_start_smoke.py     Exit 0 = clean.
"""

import contextlib
import io
import pathlib
import re
import signal
import sys
import threading
import time
import urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()
import tff_client                                      # noqa: E402
import tff_people as W                                 # noqa: E402
import tff_server                                      # noqa: E402

_failures = []


def check(cond, label, got=""):
    print(("  ok   " if cond else "  FAIL ") + label
          + ("" if cond else "  (got: %r)" % (got,)))
    if not cond:
        _failures.append(label)


save = pathlib.Path(_sandbox.save_path("far.json"))
how = save.parent / "server.txt"
given = (ROOT / "deploy" / "server.txt").read_text(encoding="utf-8")
PORT = 18931
how.write_text(re.sub(r"(?m)^park = .*$", lambda m: "park = %s" % save,
                      given).replace("owner = Owner", "owner = Moss").replace(
                          "port = 8765", "port = %d" % PORT), encoding="utf-8")
heard, said = {}, io.StringIO()


def say(who, password, line, port=PORT):
    try:
        return tff_client.ServerBackend("127.0.0.1:%d" % port, password,
                                        who).command(line)
    except urllib.error.HTTPError as e:
        return "TURNED AWAY %d" % e.code


def visit():
    """What happens while it's open, and then Linux asking it to stop."""
    try:
        for _ in range(100):
            if "password:" in said.getvalue():
                break
            time.sleep(0.1)
        heard["password"] = re.search(r"\w{4}(?:-\w{4}){4}", said.getvalue()).group(0)
        heard["owner"] = say("Moss", heard["password"], "who can come in")
        heard["dug"] = say("Moss", heard["password"], "dig 5")
        heard["none"] = say("Quill", "", "look")
        for _ in range(12):
            heard["same"] = say("Quill", "an old one", "look")
        heard["still"] = say("Moss", heard["password"], "look")
        for n in range(10):
            say("Quill", "guess %d" % n, "look")
        heard["guessed"] = say("Quill", "guess 99", "look")
        say("Moss", heard["password"], "look")
    finally:
        signal.raise_signal(signal.SIGTERM)


threading.Thread(target=visit, daemon=True).start()
with contextlib.redirect_stdout(said):
    code = tff_server.main([str(how)])

check("the owner" in heard.get("owner", ""), "the file says whose park it is, and "
      "they're told a password that works", (said.getvalue(), heard))
check("Dug" in heard.get("dug", ""), "they can play", heard.get("dug"))
check(heard.get("none") == "TURNED AWAY 401", "with no shared password, no password "
      "gets nobody in", heard.get("none"))
check(heard.get("same") == "TURNED AWAY 401" and "TURNED" not in heard.get(
    "still", "TURNED"), "a kin with an old password doesn't lock the house out",
      (heard.get("same"), heard.get("still")))
check(heard.get("guessed") == "TURNED AWAY 429", "somebody guessing is stopped",
      heard.get("guessed"))
check(code == 0 and "stopped" in said.getvalue(), "asked to stop, it stops", code)
check(save.exists() and '"inventory"' in save.read_text(encoding="utf-8"),
      "and what was dug is written down")
check(W.make_owner(str(save), "Moss") == "", "starting again keeps their password")

here = "10.1.2.3"
W._WRONG.clear()
for n in range(10):
    W.guessing(here, "x%d" % n)
check(W.guessing(here) and not W.guessing("10.1.2.4"), "only the one guessing is "
      "stopped")
W._WRONG[here] = {k: t - W._FOR_SECONDS for k, t in W._WRONG[here].items()}
check(not W.guessing(here) and not W._WRONG, "and not for ever, or kept")

unit = (ROOT / "deploy" / "time-for-family.service").read_text(encoding="utf-8")
site = (ROOT / "deploy" / "nginx-park.conf").read_text(encoding="utf-8")
port = re.search(r"(?m)^port = (\d+)", given).group(1)
check("user_data/server.txt" in unit and "127.0.0.1:%s;" % port in site,
      "the files in deploy/ agree with each other")
check(len(re.findall(r"(?m)^\s*server_name ", site)) == 1
      and len(re.findall(r"(?m)^[^#\n]*park\.example\.com", site)) == 1,
      "and the name is written in one place")

print()
if _failures:
    print("FAILURES: %d" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS -- a park can live somewhere else.")
