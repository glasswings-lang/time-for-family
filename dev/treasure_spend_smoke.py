"""treasure_spend_smoke - a treasure is worth keeping for something again.

In the retired wxPython GUI, adding a slot to a room had THREE ways to pay:
5 common items, one treasure, or one object. When the GUI went, only the commons
path was rebuilt for the text game. Nobody noticed, because nothing failed --
`expand` still worked. What quietly happened is that a treasure dropped to a
single use (giving one to a creature) and an object to none at all.

    "there were more uses for treasures, and they could be used for more than
     just giving, in the old gui game"

They were right, and the loss was smaller than it looked: consume_treasure and
consume_object were never removed from the engine, and all three replies
(slot_added_commons / _treasure / _object) were still sitting registered in
tff_announcements the whole time. Only the way in was missing. This pins the
way in.

The economics are restored, NOT reinvented: 5 commons OR 1 treasure OR 1 object,
one slot each. That ratio is what makes a treasure worth saving for a room that
matters rather than spending on the first one that fills up.

Run from the project root:   python dev/treasure_spend_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def slots(save, name):
    for r in t._load(save).get("rooms", []):
        if r.get("name", "").lower() == name.lower():
            return int(r.get("slot_count", 0))
    return -1


def held(save, section, name):
    inv = (t._load(save).get("inventory") or {}).get(section) or {}
    return int((inv.get(name) or {}).get("count", 0) or 0)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_treas_")) / "p.json")
    t.command(save, "look")

    built = False
    for _ in range(30):
        r = t.command(save, "build an indoor room called the nook")
        if "built" in r.lower() and "nook" in r.lower():
            built = True
            break
        t.command(save, "dig 400")
    check(built, "test setup: built a room")

    # A known inventory, so the checks are about the payment and not about what
    # digging happened to turn up. Commons emptied so the commons path can't
    # silently satisfy a test meant for treasures.
    st = t._load(save)
    inv = st.setdefault("inventory", {})
    inv["common"] = {}
    inv["treasures"] = {
        "old key": {"count": 2, "description": "Doesn't fit anything here."},
        "sea glass marble": {"count": 1, "description": "Frosted green."},
    }
    inv["objects"] = {"toy mouse": {"count": 1, "description": "Nibbled."}}
    t._save(st)
    before = slots(save, "the nook")

    print("\npaying with a treasure you name")
    r = t.command(save, "expand the nook with the old key")
    check("Spent treasure" in r and "old key" in r,
          "it says which treasure went", r[:80])
    check(slots(save, "the nook") == before + 1, "the room grew by one slot")
    check(held(save, "treasures", "old key") == 1, "one key was spent, not two")

    print("\npaying with an object you name")
    r = t.command(save, "expand the nook with the toy mouse")
    check("Spent object" in r and "toy mouse" in r,
          "objects can pay too -- they had no use at all before", r[:80])
    check(held(save, "objects", "toy mouse") == 0, "the object was spent")

    print("\nnot naming one: 'with a treasure' picks for you")
    r = t.command(save, "expand the nook with a treasure")
    check("Spent treasure" in r, "it picks one and says which", r[:80])

    print("\nasking for something you don't have")
    r = t.command(save, "expand the nook with the moon")
    check("don't have" in r, "it says so plainly", r[:70])
    check("more kinds" in r or len(r) < 400,
          "and the list of what you DO have is capped, not a wall", str(len(r)))
    check(slots(save, "the nook") == before + 3,
          "a refused payment costs no slot and no treasure")

    print("\nwith nothing of that kind at all")
    st = t._load(save)
    st["inventory"]["objects"] = {}
    t._save(st)
    r = t.command(save, "expand the nook with an object")
    check("haven't found any" in r, "it says where they come from", r[:80])
    check("common items" in r, "...and points at the way that does work", r[:90])

    print("\nrunning out of commons now names the other ways to pay")
    r = t.command(save, "expand the nook")
    check("common items" in r, "still explains the commons cost", r[:70])
    check("treasure" in r,
          "and offers the treasure you're holding -- it used to just say 'dig'",
          r[:140])

    print("\nplain 'expand' is unchanged when you CAN pay in commons")
    st = t._load(save)
    st["inventory"]["common"] = {"stick": 20}
    t._save(st)
    now = slots(save, "the nook")
    r = t.command(save, "expand the nook")
    check(slots(save, "the nook") == now + 1, "commons still buy a slot", r[:70])
    check(slots(save, "the nook") == now + 1 and "Spent treasure" not in r,
          "and don't quietly spend a treasure instead", r[:70])

    # Caught in real play, from the log: 'expand Indoor 2 by 6 with treasure'
    # added ONE slot. The amount sits between the room and the payment, and the
    # generic trailing-number peel never saw it -- so 'by 100' in commons bought
    # twenty-four slots while 'by 6 with treasure' bought one, on a park holding
    # two thousand treasures.
    print("\n'by N with a treasure' spends N of them, not one")
    st = t._load(save)
    st["inventory"]["common"] = {}
    st["inventory"]["treasures"] = {
        "old key": {"count": 3, "description": "x"},
        "sea glass marble": {"count": 4, "description": "y"},
    }
    st["inventory"]["objects"] = {"toy mouse": {"count": 2, "description": "z"}}
    t._save(st)
    now = slots(save, "the nook")
    r = t.command(save, "expand the nook by 6 with a treasure")
    check(slots(save, "the nook") == now + 6,
          "six slots for six treasures", str(slots(save, "the nook") - now))
    # The exact split between kinds is not the point and shouldn't be pinned --
    # it falls out of re-checking which kind is most plentiful after each spend.
    # What matters is that each kind is reported ONCE, with a number.
    import re as _re
    check(bool(_re.search(r"\d+ sea glass marbles", r))
          and bool(_re.search(r"\d+ old keys", r)),
          "each kind is named once, with a count", r[:130])
    check("old key" in r and "old key, old key" not in r,
          "...never the same name six times over", r[:130])

    # 'with a treasure' used to take the alphabetically first kind, so a lone
    # 'antique brass button' went before forty spare marbles and one unlucky
    # letter could spend the only one of something. These are things whose
    # descriptions say "the kind you keep, and never quite say why".
    print("\npicking for you reaches for what's plentiful, not what's precious")
    st = t._load(save)
    st["inventory"]["treasures"] = {
        "antique brass button": {"count": 1, "description": "the only one"},
        "sea glass marble": {"count": 40, "description": "plenty of these"},
    }
    t._save(st)
    r = t.command(save, "expand the nook with a treasure")
    check("sea glass marble" in r, "it spent one of the forty", r[:90])
    check(held(save, "treasures", "antique brass button") == 1,
          "the only-one-of-its-kind is left alone")
    check("sea glass marble" in r and "antique" not in r,
          "...and isn't even mentioned, alphabet notwithstanding", r[:90])

    print("\n'to N with a treasure' grows it to that size")
    now = slots(save, "the nook")
    t.command(save, "expand the nook to %d with a treasure" % (now + 4))
    check(slots(save, "the nook") == now + 4, "'to' is a target, not an amount")

    print("\nnaming one kind never reaches for a different one")
    st = t._load(save)
    st["inventory"]["treasures"] = {"old key": {"count": 2, "description": "x"},
                                    "spare gem": {"count": 9, "description": "y"}}
    t._save(st)
    now = slots(save, "the nook")
    r = t.command(save, "expand the nook by 5 with the old key")
    check(slots(save, "the nook") == now + 2,
          "it stops at the two keys instead of spending gems", r[:100])
    check(held(save, "treasures", "spare gem") == 9,
          "the gems are untouched")
    check("used up your treasures after 2" in r,
          "and it says it ran out", r[:130])

    # "using is too a thing you can say in place of with" -- and the fix for
    # that was first written as 'with|using|for' inside the parser, which is the
    # wrong home for it. `teach` can't help: it only knows verbs and animals, so
    # 'teach using = with' dead-ends on "I don't know 'with' myself". So the
    # words live in a file instead, like every other word a person might say
    # differently.
    print("\nseveral ways to say what you're paying with")
    st = t._load(save)
    st["inventory"]["common"] = {}
    st["inventory"]["treasures"] = {"old key": {"count": 20, "description": "x"}}
    t._save(st)
    for phrase in ("with", "using", "for", "by spending", "paying with",
                   "in exchange for"):
        now = slots(save, "the nook")
        r = t.command(save, f"expand the nook {phrase} a treasure")
        check(slots(save, "the nook") == now + 1,
              f"'{phrase} a treasure' pays for a slot", r[:70])

    print("\nand a word YOU add works on the next line, no restart")
    words_file = t._vocab_paying_path()
    words_file.write_text(
        words_file.read_text(encoding="utf-8") + "via\n", encoding="utf-8")
    now = slots(save, "the nook")
    r = t.command(save, "expand the nook via a treasure")
    check(slots(save, "the nook") == now + 1,
          "'via a treasure' works once 'via' is in the file", r[:70])

    print("\n'expand <room> by N' still means N slots, not a payment")
    # The sections above emptied the commons to keep them out of the way, so
    # give them back -- this check is about the commons path.
    st = t._load(save)
    st["inventory"]["common"] = {"stick": 40}
    t._save(st)
    now = slots(save, "the nook")
    t.command(save, "expand the nook by 2")
    check(slots(save, "the nook") == now + 2,
          "'by 2' is still an amount", str(slots(save, "the nook")))

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        return 1
    print("ALL PASS -- treasures and objects buy slots again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
