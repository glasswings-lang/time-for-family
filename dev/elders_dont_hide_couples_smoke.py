"""An elder pair in a room must not hide the younger ones (28 Dec 2026).

`breed` in a pond with a retired pair AND a young couple still bonding said
"there'll be no more litters here". Fifty minutes later the couple had one. The
elders never stopped anybody breeding; the reason given was simply wrong,
because the game looked at settled pairs first and stopped there.

Also here: brothers and sisters pair like anybody else, and family only changes
how often a baby has a disability (the keeper, 28 Dec 2026). And a save
must be on the disk before it replaces the old one (the park came back as
zeros after a power cut on 27 Dec 2026).

Run from project root: python dev/elders_dont_hide_couples_smoke.py
"""

import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
UD = _sandbox.install()
import tff_engine as E
import tff_play_breed as B

E.load_types()
E.load_text_assets()

fails = []


def check(ok, label, got=""):
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f" (got: {got!r})"))
    if not ok:
        fails.append(label)


OLD = 10 ** 9


def cat(name, sex, pair=None, parents=None, elder=False, grown=True):
    c = E.new_creature("cat", sex, pair_id=pair, name=name,
                       age_seconds=OLD if elder else 3600.0)
    c["parent_pair_id"] = parents
    c["mature_at"] = time.time() + (-1 if grown else 7200)
    return c


def room_says(cats):
    room = {"id": "r1", "name": "Den One", "type": "indoor",
            "allowed_species": ["cat"], "slot_count": 50, "creatures": cats,
            "meters": {k: 1.0 for k in ("food", "water", "litter")},
            "meter_last_refilled": {}}
    st = E.new_state()
    st["rooms"] = [room]
    return B._breed_one(st, room), st


elders = lambda: [cat("Old Ann", "F", "p1", elder=True),
                  cat("Old Bob", "M", "p1", elder=True)]
check(all(E.is_too_old_to_breed(c) for c in elders()), "control: the elders really are elders")

r, _ = room_says(elders())
check("retirement" in r and "no more litters" not in r,
      "only elders: says they're retired, promises nothing about the room", r)

r, _ = room_says(elders() + [cat("Fern", "F", parents="a"), cat("Moss", "M", parents="b")])
check("Fern" in r and "Moss" in r and "still bonding" in r,
      "elders and a bonding couple: names the couple", r)

r, _ = room_says(elders() + [cat("Fern", "F", parents="a", grown=False),
                             cat("Moss", "M", parents="b", grown=False)])
check("Fern" in r and "Moss" in r and "still growing" in r,
      "elders and a couple still growing: names the couple", r)

r, _ = room_says([cat("Fern", "F", parents="a"), cat("Moss", "M", parents="a")])
check("Fern" in r and "still bonding" in r, "brothers and sisters bond too", r)

# ...and being family changes only how often a disability comes, by the
# animal's own number when it has one, or the park's.
spec = E.SPECIES_DATA["cat"]["spec"]
asked = []
real = E.maybe_disability
E.maybe_disability = lambda sid, chance_mult=1.0: asked.append(chance_mult)
try:
    for same, own, want in ((True, None, 3.0), (True, 5.0, 5.0), (False, 5.0, 1.0)):
        spec.pop("disability_family_mult", None)
        if own:
            spec["disability_family_mult"] = own
        for _ in range(60):
            two = [cat("Fern", "F", "p2", parents="a"),
                   cat("Moss", "M", "p2", parents="a" if same else "b")]
            asked.clear()               # making those two rolled as well
            room_says(two)
            if asked:
                break
        check(asked and set(asked) == {want}, f"family {same}, own number {own}: "
              f"rolls {want} times as often", asked)
finally:
    E.maybe_disability = real
    spec.pop("disability_family_mult", None)

r, _ = room_says([cat("Fern", "F")])
check("no breeding pairs" in r, "control: one alone still says there's no pair", r)

caught = False
for _ in range(60):
    r, st = room_says(elders() + [cat("Fern", "F", "p2"), cat("Moss", "M", "p2")])
    if st.get("expecting") or "new litter" in r:
        caught = True
        break
check(caught, "a young pair beside an elder pair really does have a litter", r)

order = []
real_sync, real_replace = os.fsync, os.replace
os.fsync = lambda fd: (order.append("on disk"), real_sync(fd))[1]
os.replace = lambda a, b: (order.append("takes its place"), real_replace(a, b))[1]
try:
    E.STATE_FILE = UD / "elders_smoke.json"
    E.save_state({"rooms": [], "village": []})
finally:
    os.fsync, os.replace = real_sync, real_replace
check(order == ["on disk", "takes its place"],
      "a save is on the disk before it replaces the old one", order)

print()
if fails:
    print(f"{len(fails)} FAILED")
    sys.exit(1)
print("ALL PASS")
