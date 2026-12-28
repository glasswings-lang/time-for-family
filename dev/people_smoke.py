"""Everybody has their own password, and the owner runs it all by typing.

The keeper, 29 Dec 2026: "make it so i can fix it without you?" A real server on
a real port, the owner's window, two kin and a stranger.

Run from project root:   python dev/people_smoke.py     Exit 0 = clean.
"""

import json
import pathlib
import re
import sys
import threading
import urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()
import tff_client                                      # noqa: E402
import tff_engine as E                                 # noqa: E402
import tff_people as W                                 # noqa: E402
import tff_play as P                                   # noqa: E402
import tff_server                                      # noqa: E402

_failures = []


def check(cond, label, got=""):
    print(("  ok   " if cond else "  FAIL ") + label
          + ("" if cond else "  (got: %r)" % (got,)))
    if not cond:
        _failures.append(label)


save = _sandbox.save_path("people.json")
P.command(save, "look")
W.owned_by(save, "Moss")
httpd, park, _hb = tff_server.build_server(save, "old one", port=0,
                                           heartbeat_seconds=0, owner_key="KEY")
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:%d" % httpd.server_address[1]


def say(who, password, line):
    try:
        return tff_client.ServerBackend(URL, password, who).command(line)
    except urllib.error.HTTPError as e:
        return "TURNED AWAY %d" % e.code


moss = lambda line: say("Moss", "KEY", line)
AWAY = "TURNED AWAY 401"

print("[the shared password still works, but it isn't the owner]")
check(say("Quill", "old one", "look") != AWAY, "a kin gets in as before")
check(say("Quill", "wrong", "look") == AWAY, "the wrong one doesn't")
check(say("Moss", "old one", "look") == AWAY, "saying you're the owner isn't enough")
said = say("Quill", "old one", "let Sage in")
check("Only Moss" in said, "and only the owner lets people in", said)

print("[somebody with their own]")
said = moss("let Quill in")
quill = re.search(r"^\w{4}(?:-\w{4}){4}$", said, re.M).group(0)
check(quill, "the owner is told a password", said)
check(quill in said and quill not in json.dumps(park.feed) and quill not in "".join(
    p.read_text(encoding="utf-8", errors="ignore")
    for p in pathlib.Path(save).parent.glob("people.json*")),
    "it isn't in the feed, or written down anywhere")
check(say("Quill", "old one", "look") != AWAY, "the old one works until they've "
      "used their own")
check(say("Quill", quill, "look") != AWAY, "their own lets them in")
check(say("Quill", "old one", "look") == AWAY, "...and from then on it's the only "
      "one that's them")
check(say("Quill", quill.upper().replace("-", " "), "look") != AWAY,
      "typed another way, it's still theirs")
say("Moss", quill, "dig 3")
check(park.feed[-1]["who"] == "Quill", "they're who their password says, whatever "
      "they call themselves", park.feed[-1])
check(tff_client.ServerBackend(URL, quill, "Quill").ping()
      and tff_client.ServerBackend(URL, "KEY", "Moss").feed_count() >= 1,
      "and the news can be read with either")

print("[what each may do]")
NO = "only some people"
moss("teach zibble = pet")
state = P._load(save)
state["rooms"] = [{"id": "r", "name": "Attic", "type": "indoor", "slot_count": 4,
                   "creatures": [], "allowed_species": [], "meters": {}}]
E.STATE_FILE = pathlib.Path(save)
P._save(state)
for line in ("reset confirm", "reset", "bring back 1", "pause", "remove Attic",
             "remove Attic for good", "autobreed park off", "autobreed on",
             "forget zibble", "teach zibble = dig", "change how fast life goes to 1x"):
    check(NO in say("Quill", quill, line), "a kin can't '%s'" % line,
          say("Quill", quill, line))
check(P._load(save)["rooms"] and "What would you like to change" in say(
    "Quill", quill, "edit cat"),
      "and the park's all there; they can change animals")
say("Quill", quill, "done")
check("can't change animals now" in moss("Quill can't change animals"), "told not to")
check(NO in say("Quill", quill, "edit cat"), "...they can't")
check("can remove rooms now" in moss("quill can remove rooms"), "told they may")
check("ON in Attic" in say("Quill", quill, "autobreed Attic on"), "babies in one "
      "room are anybody's to decide")
check("Got it" in say("Quill", quill, "teach wuzzle = pet"), "and a kin can teach "
      "a new word")
check("zibble" in moss("taught") and "forgotten" in moss("forget wuzzle"),
      "the owner's word is still there, and the owner can take one back")
said = say("Quill", quill, "remove Attic for good")
check("Attic" in said and NO not in said and not P._load(save)["rooms"], "...they can")
said = moss("who can come in")
check("Moss: the owner" in said and "Quill: can come in, and can remove rooms." in said,
      "the list says who and what", said)
check("paused" in moss("pause") and "moving" in moss("resume"), "the owner can do it all")

print("[changing your mind]")
said = moss("new password for Quill")
fresh = re.search(r"^\w{4}(?:-\w{4}){4}$", said, re.M).group(0)
check(say("Quill", quill, "look") == AWAY and say("Quill", fresh, "look") != AWAY, "a new one stops the old one",
      say("Quill", fresh, "look"))
check(NO in say("Quill", fresh, "edit cat"), "...and what they may do is the same")
said = moss("Quill can't come in")
check(say("Quill", fresh, "look") == AWAY and say("Quill", "old one", "look") == AWAY
      and "shared password" in said, "stopped, and the shared one is mentioned", said)
moss("let Clover in")
moss("turn the shared password off")
check(say("Juniper", "old one", "look") == AWAY, "the shared one can be turned off")
moss("turn the shared password on")
check(say("Juniper", "old one", "look") != AWAY, "and on again")

print("[the owner, from somewhere else]")
mine = re.search(r"^\w{4}(?:-\w{4}){4}$", moss("new password for me"), re.M).group(0)
check("paused" in say("Moss", mine, "pause") and "Quill" in say(
    "Moss", mine, "who can come in"), "their own password is the owner's")
say("Moss", mine, "resume")

print("[kept safe]")
people = pathlib.Path(save + ".people.json")
people.write_bytes(b"\0" * 40)
check(say("Moss", mine, "look") != AWAY, "a blanked list opens its spare")
check(say("Quill", "", "look") == AWAY,
      "no password is no password")
solo = tff_client.LocalBackend(save, "Moss")
check("Clover" in solo.command("who can come in"), "and it can be run playing alone")
check(W.handle(save, "Moss", True, "let mice live in the barn") is None,
      "'let mice live in the barn' is still about mice")

before = W.load(save)["people"]
W.owned_by(save, "clover")
after = W.load(save)["people"]
check(W.load(save)["owner"] == "clover" and "Clover" not in after
      and after["clover"]["password"] == before["Moss"]["password"]
      != before["Clover"]["password"],
      "an owner called what a kin was called isn't let in by the kin's password",
      W.load(save))
httpd.shutdown()
print()
if _failures:
    print("FAILURES: %d" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS -- everybody comes in as themselves.")
