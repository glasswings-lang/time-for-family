"""Guard: the name check is as loose as the parser it protects.

Rooms and creatures share one namespace on purpose (see _name_taken), so a
creature may not take a room's name. But the check compared raw text while
room LOOKUP is deliberately article-agnostic -- 'care for cat house' finds
'the cat house'. So the guard was stricter than the ambiguity it exists to
prevent:

    room 'the glimmer pond'
    rename X to 'the glimmer pond'   -> refused        (correct)
    rename X to 'glimmer pond'       -> ALLOWED        (the hole)

and afterwards both answered to the same words. The keeper hit this for real; the
creature ended up shadowed by the room and unreachable by name.

Pinned here: a name collides if the PARSER would confuse it, not if the
strings happen to match. Also covers the second half of the same report --
renaming one of several identically-named creatures used to be silent, so
there was no sign which of seven Willovers had just changed.

Run from the project root:   python dev/name_collision_smoke.py
Builds its own park in a temp file. Exit 0 = clean.
"""

import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play as t  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    save = str(tmp / "park.json")
    for _ in range(6):
        t.command(save, "dig 100")
    t.command(save, "build indoor called the glimmer pond")
    t.command(save, "adopt cat")

    state = json.loads(pathlib.Path(save).read_text(encoding="utf-8"))
    room = state["rooms"][0]
    check(room["name"] == "the glimmer pond", "built a room with a 'the' name")
    for c in room["creatures"]:
        c["name"] = "Willover"
    pathlib.Path(save).write_text(json.dumps(state), encoding="utf-8")
    twins = len(room["creatures"])

    print("\nA room's name is taken however you spell it:")
    for spelling in ("the glimmer pond", "glimmer pond", "GLIMMER POND",
                     "The Glimmer Pond", "  glimmer pond  "):
        reply = t.command(save, f"rename Willover to {spelling}")
        check("already a room" in reply.lower(),
              f"refused {spelling!r}")

    print("\nAnd nothing was quietly renamed along the way:")
    state = json.loads(pathlib.Path(save).read_text(encoding="utf-8"))
    still = [c["name"] for c in state["rooms"][0]["creatures"]]
    check(all(n == "Willover" for n in still),
          "every creature kept its name through the refusals")

    print("\nA free name still works:")
    reply = t.command(save, "rename Willover to Sparkle")
    check("renamed" in reply.lower(), "an unused name is accepted")
    check(str(twins) in reply and "still" in reply.lower(),
          "renaming one of several says so, and how many are left")

    print("\nRepeating it works down the pile:")
    reply = t.command(save, "rename Willover to Glint")
    state = json.loads(pathlib.Path(save).read_text(encoding="utf-8"))
    names = sorted(c["name"] for c in state["rooms"][0]["creatures"])
    check(names == ["Glint", "Sparkle"], f"all duplicates cleared: {names}")
    check(bool(reply.strip()) and "still" not in reply.lower(),
          "the last one renamed doesn't claim others share the name")

    print("\nA name that is only an article is refused kindly:")
    reply = t.command(save, "rename Sparkle to the")
    check("blank" in reply.lower() or "little word" in reply.lower(),
          "'the' alone is refused with an explanation, not a crash")

    print("\n" + "=" * 56)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s):")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- a name collides when the parser would confuse it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
