"""Joining a park must not require typing punctuation exactly.

Run: python dev/server_address_smoke.py

The address of a shared park had to be written scheme, colon, two slashes,
host, colon, port, in that order, with nothing out of place. That is six pieces
of punctuation before the part that carries any meaning, and it has to be got
right by ear. Worse, getting it wrong fails like the server being down -- so
the natural response is to go and check the server, which is fine, which
teaches you nothing.

Hearthkin's park settings already took this in its stride (host and port in
separate boxes, scheme filled in for you). The game's own console did not: it
handed `--server` straight to the client untouched.

What is pinned here:
  * the short forms all mean the same thing as the long one;
  * https is left alone -- assuming http is a default, not a correction;
  * an IPv6 literal survives, bracketed or not;
  * empty stays empty rather than becoming a URL to nowhere;
  * the HOST is never rewritten. 'localhost' stays 'localhost'. It is slower
    than 127.0.0.1 against an IPv4-only server, and quietly sending somebody
    to a different machine than the one they named would be a far worse bug
    than a slow one.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
_sandbox.install()

from tff_client import normalize_server_address as norm, ServerBackend

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


FULL = "http://127.0.0.1:8765"

check(norm("http://127.0.0.1:8765") == FULL, "the long form still works")
check(norm("127.0.0.1:8765") == FULL, "...without the http bit")
check(norm("127.0.0.1") == FULL, "...without the port either")
check(norm("http://127.0.0.1:8765/") == FULL, "a trailing slash is ignored")
check(norm("  127.0.0.1:8765  ") == FULL, "stray spaces are ignored")
check(norm("example.com/park/") == "https://example.com:443/park",
      "a park sharing a website keeps what's after the slash")
check(norm("https://example.com/park?x=1") == "https://example.com:443/park",
      "...but not a question mark and what follows")
check(norm("127.0.0.1:9000/park") == "http://127.0.0.1:9000/park",
      "...with a port, too")

# The secure door every website has, 29 Dec 2026: this used to knock on 8765.
check(norm("park.example.com") == "https://park.example.com:443",
      "a name off the internet is all anybody has to type")
check(norm("https://park.example.com/") == "https://park.example.com:443",
      "...or the whole of it, pasted")
check(norm("park.example.com:9000") == "http://park.example.com:9000"
      and norm("http://park.example.com") == "http://park.example.com:8765"
      and norm("mybox.local") == "http://mybox.local:8765",
      "...and anything that says more, or is at home, is taken at its word")

# https is a CHOICE, not a typo -- assuming http must never overwrite it.
check(norm("https://box:9000") == "https://box:9000", "https is left alone")
check(norm("box:9000") == "http://box:9000", "...but a bare host gets http")

# IPv6, which is exactly where punctuation rules get confusing.
check(norm("[::1]:8765") == "http://[::1]:8765", "a bracketed IPv6 survives")
check(norm("::1") == "http://[::1]:8765", "...and a bare one gets brackets")

check(norm("box") == "http://box:8765" and norm("") == "", "empty in, empty out")
check(norm("box:9000") == "http://box:9000" and norm("   ") == "", "...and whitespace counts as empty")

# The host is data, not something to be helpful about.
check(norm("localhost:8765") == "http://localhost:8765",
      "localhost stays localhost, never silently swapped for an IP")

# The backend really uses it -- not just the helper in isolation.
check(ServerBackend("127.0.0.1:8765", "pw", "who").base == FULL,
      "the client normalises what it is handed")
check(ServerBackend("http://127.0.0.1:8765", "pw", "who").base == FULL,
      "...and leaves an already-good address unchanged")

# A hopeless address must not become a plausible one.
check(ServerBackend("", "pw", "who").base == "",
      "an empty address stays empty rather than becoming a URL")

print()
if _failures:
    print("FAILED (%d):" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("All server-address checks passed.")
