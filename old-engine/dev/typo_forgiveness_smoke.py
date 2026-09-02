"""Guard: a near-miss gets a guess you can act on -- whatever kind of word it is.

Names, rooms and meters have been forgiving of a slip for a while. GROUP words
never were, so the last island of "spell it exactly" was the vocabulary the keeper
uses most: 'see all mail glimmers' fell all the way through to the generic
miss, and 'look mail glimmers' was answered with a guess about ROOMS (because
'glimmers' resembles their room 'the glimmer pond') -- which reads as the game
losing the thread completely.

Four things pinned here, all from their real play log:

  1. one mistyped GROUP word is corrected, and answering 'yes' re-runs the
     original line with just that word fixed
  2. a mistyped room TYPE finds rooms of that type -- 'outdor 3' means the
     outdoor room even when it's been renamed 'the front yard', where nothing
     resembles it by name and the old guess landed on 'Indoor 2'
  3. suggestions are ranked CLOSEST FIRST. difflib ranks by closeness and the
     old code rebuilt the list in park order, throwing that away: 'Indoor 1'
     answered "Indoor 2, Outdoor 3, and Indoor 8". A bare 'yes' takes the
     first, so bad ranking picked the wrong room too.
  4. `look`'s room guess is ANSWERABLE. It used to only return the sentence,
     so 'look indor 2' asked "did you mean Indoor 2?" and then had no idea
     what 'yes' meant -- while the same typo through care/breed worked.

Plus the guardrail: a real group, a real name, and a creature whose name
merely CONTAINS a group word must never be "corrected".

Run from the project root:   python dev/typo_forgiveness_smoke.py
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


def build(save):
    for _ in range(20):
        t.command(save, "dig 100")
    t.command(save, "build indoor")
    t.command(save, "build indoor")
    t.command(save, "build outdoor")
    t.command(save, "adopt cat")
    # Rename the outdoor room so NOTHING resembles 'outdor 3' by name -- that's
    # the state their park was in, and where the type guess has to carry it.
    state = json.loads(pathlib.Path(save).read_text(encoding="utf-8"))
    for r in state["rooms"]:
        if r.get("type") == "outdoor":
            r["name"] = "the front yard"
    pathlib.Path(save).write_text(json.dumps(state), encoding="utf-8")


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    save = str(tmp / "park.json")
    build(save)
    W = "keeper"

    print("A mistyped group word is corrected, and 'yes' runs it:")
    for cmd, want in (("look mail cats", "male"),
                      ("pet the elderr cats", "elder"),
                      ("list the babys", "bab")):
        miss = t.command(save, cmd, who=W)
        check("did you mean" in miss.lower() and want in miss.lower(),
              f"{cmd!r} -> suggests {want!r} ({miss.splitlines()[0][:46]})")
        check("yes" in miss.lower(), f"{cmd!r} says how to answer")
        run = t.command(save, "yes", who=W).lower()
        check("did you mean" not in run and "i don't know" not in run,
              f"{cmd!r} -> 'yes' actually runs it")

    print("\nA mistyped room TYPE finds that type, not a closer-looking name:")
    miss = t.command(save, "care for outdor 3", who=W)
    check("front yard" in miss.lower(),
          f"'outdor 3' -> the outdoor room ({miss.splitlines()[0][:52]})")
    check("front yard" in miss.lower() and "indoor" not in miss.lower(),
          "and does not offer an indoor room instead")

    print("\nSuggestions are ranked closest first:")
    miss = t.command(save, "look indor 2", who=W)
    check("did you mean" in miss.lower(), "'indor 2' offers rooms")
    after = miss.lower().split("did you mean", 1)[1]
    check(after.find("indoor 2") < after.find("indoor 1")
          or "indoor 1" not in after,
          f"Indoor 2 is offered before Indoor 1 ({after[:44].strip()})")

    print("\nlook's room guess is answerable:")
    check("yes" in miss.lower(), "'look indor 2' says to answer 'yes'")
    run = t.command(save, "yes", who=W)
    check("indoor 2" in run.lower() and "did you mean" not in run.lower(),
          "and 'yes' opens Indoor 2")

    print("\nNothing correct is 'corrected':")
    state = json.loads(pathlib.Path(save).read_text(encoding="utf-8"))
    who = [c["name"] for r in state["rooms"] for c in r["creatures"]][0]
    for cmd in ("look male cats", "care for all the cats", "pet everyone",
                f"look {who}", "look Indoor 2", "breed all"):
        reply = t.command(save, cmd, who=W)
        check("did you mean" not in reply.lower(),
              f"{cmd!r} just works")

    print("\nA room-shaped miss doesn't suggest a nonsense group:")
    reply = t.command(save, "rename indoor 8 to Indoor 1", who=W)
    check("all the indoor 8" not in reply.lower(),
          f"no 'all the indoor 8' group ({reply.splitlines()[0][:50]})")

    print("\n" + "=" * 56)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s):")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- a near-miss gets a guess you can act on.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
