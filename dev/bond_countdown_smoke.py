"""bond_countdown_smoke - "soon" is not an answer; say how long.

Typing 'breed' in a room whose only couple isn't ready got one of two replies:

    A male and female here are still bonding - give them a little longer
    The only possible couple here is still growing up - they'll be old
    enough to bond soon.

    "bond soon? when?"

Fair question. The game knew. tff_engine.closest_bonding_pair and
closest_growing_pair both existed, and the second one's docstring even says what
it is for -- "Used to make the breed_still_growing message specific" -- and
NEITHER was called from anywhere. Meanwhile the announcements file had carried
"about {remaining} until they pair" the whole time, on a path reached by other
means. So there were two answers to one question and the vague one sat on the
route people take by typing 'breed'.

"soon" and "a little longer" are the shape of an answer with the number taken
out. Someone waiting on a litter cannot tell a minute from an afternoon, and the
park is played in both.

Run from the project root:   python dev/bond_countdown_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys
import tempfile
import time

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


def has_a_time(reply):
    """A reply that actually answers 'when' names a unit of time."""
    low = reply.lower()
    return any(u in low for u in
               ("second", "minute", "hour", "day", "under a minute"))


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_bond_")) / "p.json")
    t.command(save, "look")

    built = False
    for _ in range(30):
        r = t.command(save, "build an indoor room called the nook")
        if "built" in r.lower() and "nook" in r.lower():
            built = True
            break
        t.command(save, "dig 400")
    check(built, "test setup: built a room")
    t.command(save, "adopt cat into the nook")
    t.command(save, "go to the nook")

    print("\na couple that isn't ready yet")
    r = t.command(save, "breed")
    check(has_a_time(r) and "soon" not in r.lower(),
          "the reply doesn't say 'soon'", r[:110])
    check(has_a_time(r) and "a little longer" not in r.lower(),
          "nor 'a little longer'", r[:110])
    check(has_a_time(r), "it names an actual length of time", r[:110])

    print("\nthe other of the two waits")
    # Replace the room's residents with a newborn couple so the OTHER branch
    # fires. Which branch a freshly adopted pair lands on depends on the
    # species' maturity age, so both are driven rather than assumed.
    st = t._load(save)
    now = time.time()
    for room in st.get("rooms", []):
        if room.get("name") == "the nook":
            room["creatures"] = [
                {"id": "bs1", "name": "Pip", "species": "cat", "sex": "M",
                 "born_at": now, "pair_id": None, "affection": 0.5},
                {"id": "bs2", "name": "Nan", "species": "cat", "sex": "F",
                 "born_at": now, "pair_id": None, "affection": 0.5},
            ]
    t._save(st)
    r2 = t.command(save, "breed")
    check(has_a_time(r2) and "soon" not in r2.lower(),
          "this one doesn't say 'soon' either", r2[:110])
    check(has_a_time(r2), "it names a length of time too", r2[:110])
    check(("Pip" in r2 and "Nan" in r2),
          "and names the couple, so you know who to wait on", r2[:110])

    # A sweep for the same fault elsewhere turned up two more places where the
    # game knew a time and said a word instead. A third -- "no digs left, come
    # back tomorrow" -- is unreachable: digs_per_day is 0, meaning no daily
    # limit, so it cannot fire unless somebody turns the limit back on.
    print("\nthe cooldown after a litter says how long")
    st = t._load(save)
    now2 = time.time()
    for room in st.get("rooms", []):
        if room.get("name") == "the nook":
            for c in room.get("creatures") or []:
                c["mature_at"] = now2 - 100
                c["born_at"] = now2 - 60 * 60 * 24 * 10
                c["pair_id"] = "smokepair"
    st["last_breed_per_pair"] = {"smokepair": now2 - 600}
    st["expecting"] = []
    t._save(st)
    r3 = t.command(save, "breed")
    check("resting" in r3.lower(), "test setup: the pair is on cooldown", r3[:90])
    check("resting" in r3.lower() and "cooldown" not in r3.lower(),
          "it no longer just says 'after their cooldown'", r3[:110])
    check(has_a_time(r3), "it names how long the rest has left", r3[:110])

    print("\n'babies soon' on the park survey says when the first is due")
    st = t._load(save)
    st["expecting"] = [{"due_at": time.time() + 3600, "pair_id": "e1"},
                       {"due_at": time.time() + 120, "pair_id": "e2"}]
    t._save(st)
    t.command(save, "leave")
    line = ""
    for ln in t.command(save, "look").split("\n"):
        if "Expecting" in ln:
            line = ln
    check(bool(line), "the survey still has an Expecting line", line)
    check(bool(line) and "soon" not in line.lower(),
          "it doesn't say 'soon'", line)
    check(has_a_time(line), "it says when the FIRST one is due", line)

    print("\nthe two replies are genuinely different messages")
    check(r.strip() != r2.strip(),
          "growing-up and bonding are not the same wait")

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        return 1
    print("ALL PASS -- the game says how long, because it knew all along.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
