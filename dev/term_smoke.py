"""term_smoke - the terminal client can actually reach a server and play.

tff_term.py is the only way to play a hosted park without a desktop. Everything
it needs already existed -- tff_client.ServerBackend has command/feed/ping -- and
there was simply no front door: tff_console.pyw is a wxPython window, so a plain
shell, an SSH session, a headless box or a script had no route in.

This is an INTEGRATION smoke, unlike its neighbours: it starts a real
tff_server on a throwaway park and a spare port, talks to it over HTTP as a
subprocess would, and shuts it down. It exists because every part of this can be
green on its own and still not connect -- the first working version of tff_term
crashed on exit with "_show_others() takes 2 positional arguments but 3 were
given", after a patch had updated the call and silently failed to update the
definition. Every command had worked; the session still died.

What it pins:
  1. a wrong password is told apart from an unreachable server -- answering a
     401 with "is the server running?" sends you to check the wrong thing;
  2. a real session connects, runs commands, and exits 0;
  3. your OWN moves aren't echoed back at you from the shared feed;
  4. 'quit' is handled by the client and never sent to the park.
"""

import json
import pathlib
import socket
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

PASSWORD = "smoke-password"


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _run(port, password, keys, timeout=90):
    return subprocess.run(
        [sys.executable, str(ROOT / "tff_term.py"),
         "--server", "http://localhost:%d" % port,
         "--password", password, "--name", "Ada"],
        input=keys, capture_output=True, text=True, cwd=str(ROOT),
        timeout=timeout)


def main():
    fails = []
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_term_smoke_"))
    park = tmp / "park.json"
    park.write_text(json.dumps(
        {"version": 1, "rooms": [], "village": [], "den": []}), encoding="utf-8")
    port = _free_port()

    server = subprocess.Popen(
        [sys.executable, str(ROOT / "tff_server.py"), str(park),
         "--password", PASSWORD, "--port", str(port)],
        cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        # Wait for the door to open rather than guessing at a sleep.
        for _ in range(40):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.25)
        else:
            print("FAIL - the test server never came up, so nothing below "
                  "proves anything about the client.")
            return 1

        # 1. wrong password, named as such
        bad = _run(port, "not-the-password", "quit\n", timeout=45)
        if bad.returncode == 0:
            fails.append("a wrong password was accepted")
        elif "password" not in bad.stdout.lower():
            fails.append(f"a wrong password didn't mention the password -- it "
                         f"sends you to check the wrong thing: "
                         f"{bad.stdout.strip()[:120]!r}")

        # 2 + 3 + 4. a real session
        good = _run(port, PASSWORD, "dig 5\nteach zzfuss = pet\nquit\n")
        if good.returncode != 0:
            fails.append(f"a normal session exited {good.returncode} -- "
                         f"stderr: {good.stderr.strip()[-200:]!r}")
        out = good.stdout
        if "connected" not in out.lower():
            fails.append(f"never reported connecting: {out[:120]!r}")
        if "dug" not in out.lower():
            fails.append(f"'dig 5' didn't come back through the server: "
                         f"{out[:200]!r}")
        if "got it" not in out.lower():
            fails.append(f"'teach zzfuss = pet' didn't work over the server: "
                         f"{out[:200]!r}")
        if "[Ada]" in out:
            fails.append("your own move was echoed back from the feed -- it "
                         "reads as though it happened twice")
        if "don't know the word 'quit'" in out.lower():
            fails.append("'quit' was sent to the park instead of ending the "
                         "session")
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:      # pragma: no cover
            server.kill()

    if fails:
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print("OK - the terminal client reaches a real server, plays, tells a bad "
          "password from a dead one, and leaves cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
