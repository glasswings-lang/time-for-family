"""Anything you can dig up can be given, by the name the park calls it.

22 Dec 2026: five players in a row tried to give a ribbon, a feather or some
moss, and were told they hadn't got one while holding forty. A sixth typed
"moss-covered stone", exactly as the park spells it, and was asked whether it
meant moss-covered stone.

Run from the project root:   python dev/give_anything_smoke.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()
import tff_engine as E  # noqa: E402
import tff_play as P  # noqa: E402

_failures = []


def check(ok, label, detail=""):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        print("        ", str(detail)[:500])
        _failures.append(label)


save = _sandbox.save_path("give.json")
P.command(save, "look")


def fill(n=3):
    st = P._load(save)
    inv = st["inventory"]
    for name in E.ITEMS_COMMON:
        inv["common"][name] = n
    for name in E.ITEMS_UNCOMMON:
        inv["uncommon"][name] = n
    for section, pool in (("objects", E.OBJECTS), ("treasures", E.TREASURES)):
        for entry in pool:
            inv[section][entry["name"]] = {
                "count": n, "description": entry.get("description", "")}
    P._save(st)


for name in E.ITEMS_COMMON + E.ITEMS_UNCOMMON:
    st = P._load(save)
    st["inventory"].setdefault("common", {})[name] = 60
    P._save(st)
P.command(save, "build indoor")
P.command(save, "adopt cat")
P.command(save, "go to Indoor 1")
cat = P._load(save)["rooms"][0]["creatures"][0]["name"]
st = P._load(save)
st["inventory"] = {"common": {}, "uncommon": {}, "objects": {}, "treasures": {}}
P._save(st)
fill()
names = sorted(E.giftable_items(P._load(save)))
check({"ribbon", "feather", "moss", "stick"} <= set(names),
      "ribbon, feather, moss and stick are among the things to give")
bad = []
for name in names:
    said = P.command(save, "give %s to %s" % (name, cat))
    if "You give %s the %s." % (cat, name) not in said:
        bad.append((name, said[:90]))
check(not bad, "all %d things can be given by their own names" % len(names), bad)
st = P._load(save)
left = E.giftable_items(st)
check(all(left[n][0] == 2 for n in names), "each gift takes one from the pile",
      {n: left[n][0] for n in names if left[n][0] != 2})
check(len(E.gifts_of(st["rooms"][0]["creatures"][0])) == len(names),
      "and is theirs")
check(all(isinstance(v, int) for s in ("common", "uncommon")
          for v in st["inventory"][s].values()),
      "building materials are still plain numbers, so building still works")
said = P.command(save, "give the feather to %s" % cat)
said += P.command(save, "give feather to %s" % cat)
check("last feather" in said, "the last one is said to be the last", said)
check("no feather left" in P.command(save, "give feather to %s" % cat).lower(),
      "and after it, there are none left")

said = P.command(save, "keep ribbon in Indoor 1")
back = P.command(save, "take ribbon from Indoor 1")
st = P._load(save)
check(st["inventory"]["uncommon"].get("ribbon") == 2,
      "a ribbon put down in a room and picked up again is a ribbon again",
      (said, back, st["inventory"]["uncommon"].get("ribbon")))
said = P.command(save, "give moon to %s" % cat)
check("moon" in said and "'things'" in said and len(said) < 400,
      "asked for something you haven't got: a few you have, not all of them",
      said)
check("ribbon (2)" in P.command(save, "things"), "'things' lists them all")
fill(60)
P.command(save, "go to the park")
said = P.command(save, "build indoor")
check("Built" in said, "and rooms still build", said)

print()
if _failures:
    print("FAILED (%d): %s" % (len(_failures), "; ".join(_failures)))
    sys.exit(1)
print("give_anything_smoke: all good.")
