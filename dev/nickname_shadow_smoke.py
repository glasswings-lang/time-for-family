"""A name you invented must never shadow a room the park actually has.

The keeper, 2026-08-19, about two in the morning: "I'm locked out of the house."

The park had a room called `the house`. They typed `go to the house` and was
told there was no room called **'Indoor 1'** -- a name they had not typed, for a
room that had not existed since they renamed it.

The chain, and every link is worth keeping:

  1. They had a private nickname from before rooms could be renamed:
     "the cat house" -> Indoor 1.
  2. Indoor 1 was renamed to "the house". The nickname was left pointing at a
     room that no longer existed.
  3. `translate` matches a nickname on a FRAGMENT for 'go'-shaped commands, so
     somebody whose room answers to 'the browny place' can type 'go browny'.
     "the house" is a fragment of "the cat house".
  4. So their line was rewritten to `go Indoor 1` before the game ever saw it,
     and the game answered honestly about a room that was gone.

And the reason it hid for months: **the play log records the line AFTER
rewriting.** The evidence said they had typed `go Indoor 1`. Three times. They
hadn't typed it once. An instrument that reports your own words back to you
wrongly is the worst kind of quiet, because every investigation starts there.

Two rules now, both needing the park in hand (`save_path`):

  * a real room name in the line wins -- no nickname may touch it;
  * a nickname pointing at a room that is gone is dead, and skipped.

And the third, so it can't recur: renaming a room CARRIES every player's
nicknames for it. Plus a way to see them, because a name you can't list is a
name you can't audit -- which is how one sat unnoticed from the day rooms
became renameable.

Run from the project root:  python dev/nickname_shadow_smoke.py
Exit 0 = clean.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))

import _sandbox

_sandbox.install()

import tff_aliases
import tff_play

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


save = _sandbox.save_path("nicks.json")
store = tff_aliases._store_path(save)
say = lambda t: tff_play.command(save, t)


def put(mine):
    pathlib.Path(store).write_text(json.dumps({"R": mine}), encoding="utf-8")


def tr(text):
    return tff_aliases.translate(store, "R", text, save_path=save)


print("\nA nickname must not shadow a real room\n")

for c in ("dig 300", "dig 300", "dig 300", "build indoor", "build outdoor"):
    say(c)
say("rename Indoor 1 to the house")
say("rename Outdoor 2 to the cat house")

# --- 1. The exact shape of the bug, with BOTH rooms real. ----------------
put({"the cat house": "the cat house"})
check(tr("go to the house") == "go to the house",
      "'go to the house' is left alone -- the house is a real room",
      tr("go to the house"))
# The pair that proves translation is switched on at all: a nickname that is
# NOT a room name still gets rewritten. Without this, check 1 would pass on a
# translate() that had simply been disabled.
put({"the cosy corner": "the house"})
check(tr("go to the cosy corner") == "go to the house",
      "while a real nickname still translates (control)",
      tr("go to the cosy corner"))
check(tr("go cosy") == "go the house",
      "...including on a fragment, which is what the feature is for",
      tr("go cosy"))

# --- 2. A nickname pointing at a room that's gone is skipped. ------------
put({"the cat house": "Indoor 1"})       # renamed away; nothing answers to it
check(tr("go to the house") == "go to the house",
      "a DEAD nickname doesn't eat the sentence", tr("go to the house"))
check(tr("go to the cat house") == "go to the cat house",
      "...and doesn't fire on its own name either", tr("go to the cat house"))

# --- 3. Renaming a room carries the nicknames with it. -------------------
put({"the snug": "the house"})
say("rename the house to the cottage")
carried = json.loads(pathlib.Path(store).read_text(encoding="utf-8"))
check(carried.get("R", {}).get("the snug") == "the cottage",
      "renaming a room moves every player's name for it", carried)
check(tr("go to the snug") == "go to the cottage",
      "so the nickname still works afterwards", tr("go to the snug"))

# --- 4. You can SEE what you've taught it. -------------------------------
listed = tff_aliases.my_nicknames(save, store, "R")
check("the snug" in listed and "the cottage" in listed,
      "'nicknames' shows the name AND the room it means", listed[:140])
put({"the snug": "the cottage", "a ghost": "Indoor 99"})
listed = tff_aliases.my_nicknames(save, store, "R")
check("ghost" in listed and "gone" in listed.lower(),
      "and a name pointing nowhere is SHOWN, not hidden", listed[:200])
check(tff_aliases.handle_remember(save, store, "R", "nicknames") is not None,
      "and asking for it is a thing you can type")
check(tff_aliases.handle_remember(save, store, "R", "look") is None,
      "while an ordinary command is not mistaken for the request")

print()
if _failures:
    print(f"{len(_failures)} FAILURE(S)")
    sys.exit(1)
print("all clean")
