"""areas_reachable_smoke -- an area the park NAMES is an area you can go to.

Three faults, all found by playing a scratch park by hand on 2026-08-22 rather
than by any script. See docs/design/areas-and-neighbours.md.

1. `go to <an area>` dead-ended. The areas reply names areas ("Other areas: the
   orchard") and `direction_area_howto_park` says outright "say 'go to' any
   room or area by name" -- and the park answered "There's no room called
   'orchard'". A word the game supplied one line earlier is the worst possible
   unknown word.

2. An area named after a room-type word silently meant the TYPE. `room_types.txt`
   ships `meadow = glade`, so an area called "the meadow" was read as *a glade
   room* and walked you into a room in no area at all. No refusal anywhere in
   it -- the confident-wrong-answer shape of CLAUDE.md rule 6, and the reason
   this file checks WHERE YOU ENDED UP rather than whether the reply looked
   happy.

3. `where can I go` said "Indoor 2 - 4 creatures" while `rooms` said
   "2 brownies, 2 dogs". The keeper: "you do need to be told what creatures are in
   a room, whether it's in an area or not."

And the rule under all of it (areas-and-neighbours.md rule 4): a park with no
areas.txt is untouched. Most parks will never have an area, and a feature that
changes their reply merely by existing has already broken the rule it was
built to keep.
"""
import sys, pathlib, shutil, json

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
_sandbox.install()

import tff_engine
import tff_play as P

FAILED = []


def check(ok, label, detail=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + ("" if ok else "\n          " + str(detail)))
    if not ok:
        FAILED.append(label)


def new_park(areas_lines=None):
    """A small park, optionally with an areas.txt. Fresh save each time."""
    save = pathlib.Path(_sandbox.save_path("areas_reach.json"))
    if save.exists():
        save.unlink()
    p = str(save)
    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_engine.load_announcements(tff_engine.TEXT_DIR)
    P.command(p, "look", who="K")
    # Digging has a daily limit, so a build can fail for want of materials
    # rather than for anything under test. Same honest-build loop as
    # areas_smoke / empty_rooms_smoke.
    for kind, nm in (("indoor", "the cat house"), ("indoor", "the dog house"),
                     ("glade", "the moss patch"), ("aviary", "the owl roost")):
        for _ in range(20):
            b = P.command(p, f"build an {kind} room called {nm}", who="K")
            if nm.lower() in b.lower() and "built" in b.lower():
                break
            P.command(p, "dig 400", who="K")
    P.command(p, "adopt cat", who="K")
    path = tff_engine.TEXT_DIR / "park_words" / "areas.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# areas\n" + "\n".join(areas_lines or []) + "\n",
                    encoding="utf-8")
    return p


def rooms_of(p):
    d = json.load(open(p))
    return [r.get("name") for r in d.get("rooms", [])]


def standing_in(p, who="K"):
    return P.command(p, "where am i", who=who)


print("areas_reachable_smoke")
print("-" * 60)

# ---- 1. an area you can go to ---------------------------------------
p = new_park()
names = rooms_of(p)
a, b, glade = names[0], names[1], [n for n in names if "moss" in n][0]
P.command(p, f"{a} is in the cottages", who="K")
P.command(p, f"{glade} is in the orchard", who="K")

P.command(p, f"go to {a}", who="K")
r = P.command(p, "go to the orchard", who="K")
where = standing_in(p)
check(glade in where and "no room called" not in r.lower(),
      "`go to <an area>` walks you into a room in that area",
      f"reply={r.strip()[:120]!r} / standing={where.strip()[:90]!r}")

# ---- 2. an area beats a kind word -----------------------------------
# `meadow = glade` is shipped vocabulary, so this is the real collision and
# not a contrived one. The area holds the AVIARY; the park also has a glade.
p = new_park()
names = rooms_of(p)
aviary = [n for n in names if "owl" in n][0]
glade = [n for n in names if "moss" in n][0]
P.command(p, f"{aviary} is in the meadow", who="K")
P.command(p, f"go to {names[0]}", who="K")
P.command(p, "go to the meadow", who="K")
where = standing_in(p)
check(aviary in where,
      "an area named after a room-type word means the AREA, not the type",
      f"'meadow' is a glade synonym; wanted {aviary!r}, "
      f"standing={where.strip()[:110]!r}")
# Paired on purpose, in the SAME expression. "the glade isn't where I am"
# is equally true when the reply is empty, the command wasn't understood, or
# the park fell over -- silence satisfies an absence. CLAUDE.md rule 4.
check(aviary in where and glade not in where,
      "...and specifically not into the glade the kind word points at",
      f"standing={where.strip()[:110]!r}")

# ---- 3. a room's own name still beats an area -----------------------
p = new_park()
names = rooms_of(p)
first, second = names[0], names[1]
P.command(p, f"{second} is in the {first.lower()}", who="K")   # area named AFTER a room
P.command(p, f"go to {second}", who="K")
P.command(p, f"go to {first}", who="K")
where = standing_in(p)
check(first in where,
      "a room's own name still beats an area with the same name",
      f"wanted {first!r}, standing={where.strip()[:110]!r}")

# ---- 4. several occupied rooms -> an answerable question ------------
p = new_park()
names = rooms_of(p)
P.command(p, f"adopt rabbit", who="K")
P.command(p, f"{names[0]} is in the cottages", who="K")
P.command(p, f"{names[1]} is in the cottages", who="K")
P.command(p, "go to the park", who="K")
r = P.command(p, "go to the cottages", who="K")
answerable = ("which" in r.lower() and names[0] in r and names[1] in r)
check(answerable or names[0] in standing_in(p) or names[1] in standing_in(p),
      "an area of several rooms asks which, or walks you to the one that counts",
      f"reply={r.strip()[:160]!r}")

# ---- 5. the reply says WHO lives nearby, not how many ----------------
p = new_park()
names = rooms_of(p)
P.command(p, f"{names[0]} is in the cottages", who="K")
P.command(p, f"{names[1]} is in the cottages", who="K")
P.command(p, f"go to {names[1]}", who="K")
r = P.command(p, "where can i go", who="K")
check("cat" in r.lower() and "creatures" not in r.lower(),
      "`where can I go` names the creatures nearby instead of counting them",
      f"reply={r.strip()[:200]!r}")

# ---- 6. rule 4 -- a park with no areas.txt is untouched --------------
p = new_park()
names = rooms_of(p)
P.command(p, f"go to {names[0]}", who="K")
before = P.command(p, "where can i go", who="K")
check("Nearby:" not in before and names[1] in before,
      "with an empty areas.txt the old reply is unchanged",
      f"reply={before.strip()[:200]!r}")
r = P.command(p, "go to the orchard", who="K")
check("orchard" in r.lower() and names[0] in standing_in(p),
      "...and an unknown place is still an ordinary miss, not an area",
      f"reply={r.strip()[:160]!r}")

print("-" * 60)
if FAILED:
    print(f"FAILED {len(FAILED)}:")
    for f in FAILED:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS")
