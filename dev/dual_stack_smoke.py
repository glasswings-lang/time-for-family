"""A park answers at BOTH kinds of address, so 'localhost' isn't the slow one.

Run: python dev/dual_stack_smoke.py

A machine has two families of address -- IPv4 (127.0.0.1) and IPv6 (::1) --
and "localhost" names both of them. Windows tries IPv6 first. Bound to
0.0.0.0 the park answered only on IPv4, so a client typing `localhost` opened
a connection to ::1, waited for it to time out, and only then fell back to the
address that worked.

Measured on a real park: 2013 ms a command via `localhost`, 1 ms via
127.0.0.1. Two thousand times, for one word, and it lands on whoever typed the
more natural of the two names. Nothing on screen said why -- it just felt like
the park was slow, which sends you looking at the park.

This pins the SHAPE that removes the delay (reachable on both families) rather
than timing it. A stopwatch assertion passes or fails on how busy the machine
is; "does it answer on ::1" is the actual fact, and it cannot be true and slow.

Deliberately NOT pinned: "localhost answers". It answered before this fix too
-- slowly, via the fallback -- so that check passes on the broken code, which
makes it worse than nothing. Verified by running this against the old server:
the ::1 check fails there, and a localhost check did not.

Also pinned: naming a specific host still binds only that host. The dual-stack
socket is for the wildcard case -- someone who says 127.0.0.1 asked for one
address and must not quietly get every interface on the box.
"""

import json
import pathlib
import socket
import sys
import threading
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
_sandbox.install()

import tff_server as SRV

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


def ping(host, port, password="pw", timeout=8):
    url = "http://%s:%d/ping?password=%s" % (host, port, password)
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8")).get("ok") is True


save = _sandbox.save_path("dual.json")
httpd, park, hb = SRV.build_server(save, "pw", host="0.0.0.0", port=0,
                                   heartbeat_seconds=0)
port = httpd.server_address[1]
t = threading.Thread(target=httpd.serve_forever, daemon=True)
t.start()
try:
    check(ping("127.0.0.1", port), "the park answers on IPv4")
    if socket.has_ipv6:
        ok6 = False
        try:
            ok6 = ping("[::1]", port)
        except Exception as e:
            print("        (IPv6 request failed: %s)" % e)
        check(ok6, "...and on IPv6, which is what kills the two-second wait")
        # NOT checked: "does localhost work". It works on the broken code too
        # -- that is the whole nature of this bug. The IPv6 fallback SUCCEEDS,
        # two seconds later, so an assertion that localhost answers passes
        # happily on the version this fixes. A check that cannot tell slow
        # from correct is worse than no check, so the one above (does ::1
        # answer at all) is the one that carries the meaning.
    else:
        print("        (no IPv6 on this machine -- IPv4-only path is correct here)")
finally:
    httpd.shutdown()
    httpd.server_close()

# A named host is a request for THAT host, not for every interface.
httpd2, _p2, _h2 = SRV.build_server(_sandbox.save_path("dual2.json"), "pw",
                                    host="127.0.0.1", port=0,
                                    heartbeat_seconds=0)
try:
    check(httpd2.address_family == socket.AF_INET,
          "naming 127.0.0.1 still binds IPv4 only, not the whole machine")
finally:
    httpd2.server_close()

# The fallback must be a real path, not a promise: a machine with no usable
# IPv6 still has to get a working park rather than a crash.
made = SRV._make_httpd("127.0.0.1", 0, SRV.make_handler(park, "pw"))
try:
    check(made is not None and made.server_address[1] > 0,
          "the IPv4 fallback really builds a listening server")
finally:
    made.server_close()

print()
if _failures:
    print("FAILED (%d):" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("All dual-stack checks passed.")
