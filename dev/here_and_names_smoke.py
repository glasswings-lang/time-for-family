"""here_and_names_smoke - naming two animals, and 'here' meaning here.

Both from the LIVE play log, 2026-08-02 13:08-13:09, while the keeper was trying to
get their mice into the room they had just built for them: "I had to fight so hard
to get all the mice where they're supposed to go even when I was right there!"

    > move piper and spricket to the mouse house
      Which creature did you mean - Piper or Spricket? ... or say 'all'
    > all
      Which creature did you mean - Piper or Spricket? ... or say 'all'
    (twice more, then they moved them one at a time)

    [standing in the mouse house]
    > adopt mice here
      Welcomed Junip and Pebbinch - a pair of mice - into Indoor 2.

Three faults:

  1. Two names joined by 'and' read as ONE ambiguous name, so the game asked their
     to choose between the two they had just chosen.
  2. The escape it offered in the same breath -- 'all' -- did nothing, because
     that branch re-runs the line with 'everywhere' appended (right for "fill
     water everywhere", meaningless here). A suggestion the game makes and then
     ignores is worse than none.
  3. `adopt ... here` DROPPED the word, on a comment in tff_play asserting that
     adoption "already puts the pair in the room you're standing in". It never
     did -- with no room named it takes the first suitable room in the save.
     Dropping the word is what hid it: the part that said WHERE was thrown away
     before anything could check it, so the command could not fail.

What this pins:
  1. `move A and B to <room>` moves both, in one command, with no question;
  2. `pet A and B` reaches both (the group resolver is shared, so every verb
     that asks it gets the list);
  3. `adopt <species> here` uses the room you are standing in;
  4. a bare `adopt <species>` prefers the room you're standing in when it suits
     them -- "even when I was right there";
  5. ...but falls back to the ordinary search when that room does NOT suit them,
     rather than refusing because of where you happen to be;
  6. `adopt here` with no animal asks which animal, instead of offering to learn
     the room's name as a species.
"""

import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play  # noqa: E402

WHO = "tester"          # the console ALWAYS passes a name


def _build(save, kind):
    """Dig until a room of `kind` goes up; return its name, or None."""
    for attempt in range(14):
        random.seed(attempt)
        tff_play.command(save, "dig 100", who=WHO)
        reply = tff_play.command(save, f"build a {kind} room", who=WHO)
        if "can't build" not in reply.lower():
            st = tff_play._load(save)
            return st["rooms"][-1]["name"]
    return None


def main():
    fails = []
    save = _sandbox.save_path("here.json")
    tff_play.command(save, "go to the park", who=WHO)
    first = _build(save, "indoor")
    second = _build(save, "indoor")
    aviary = _build(save, "aviary")
    if not (first and second and aviary):
        print("FAIL - couldn't build the rooms this smoke needs; it is NOT "
              "reporting that the game is fine.")
        return 1
    # Freshly built rooms hold only a handful, and this smoke adopts into the
    # same room twice -- without headroom the second pair legitimately overflows
    # elsewhere and the test reads that correct behaviour as the bug. Capacity
    # is setup here, not the thing under test.
    st = tff_play._load(save)
    for r in st["rooms"]:
        r["slot_count"] = max(r.get("slot_count", 0), 20)
    tff_play._save(st)

    tff_play.command(save, f"adopt cats into {first}", who=WHO)
    st = tff_play._load(save)
    room = next((r for r in st["rooms"] if r["name"] == first), None)
    names = [c.get("name") for c in (room or {}).get("creatures", [])][:2]
    if len(names) < 2:
        print("FAIL - couldn't adopt a pair to name; scenario not set up.")
        return 1
    a, b = names

    # 1. two names, one command, no question
    reply = tff_play.command(save, f"move {a} and {b} to {second}", who=WHO)
    low = reply.lower()
    if "which creature" in low or "did you mean" in low:
        fails.append(f"'move {a} and {b} to {second}' asked which one: "
                     f"{reply[:120]!r}")
    else:
        st = tff_play._load(save)
        dest = next((r for r in st["rooms"] if r["name"] == second), {})
        there = {c.get("name") for c in dest.get("creatures", [])}
        if not ({a, b} <= there):
            fails.append(f"only {sorted(there & {a, b})} arrived in {second}; "
                         f"expected both {a} and {b}")

    # 2. the shared group resolver means pet gets it too
    reply = tff_play.command(save, f"pet {a} and {b}", who=WHO)
    if "which creature" in reply.lower():
        fails.append(f"'pet {a} and {b}' asked which one: {reply[:110]!r}")

    # 3 + 4. 'here', and a bare adopt, use the room you're standing in
    tff_play.command(save, "leave", who=WHO)
    tff_play.command(save, f"go to {second}", who=WHO)
    for cmd in (f"adopt cats here", "adopt cats"):
        reply = tff_play.command(save, cmd, who=WHO)
        if second.lower() not in reply.lower():
            fails.append(f"standing in {second}, {cmd!r} put them somewhere "
                         f"else: {reply[:130]!r}")

    # 5. a room that does NOT suit them must not trap the adoption
    tff_play.command(save, "leave", who=WHO)
    tff_play.command(save, f"go to {aviary}", who=WHO)
    reply = tff_play.command(save, "adopt cats", who=WHO)
    if aviary.lower() in reply.lower() or "doesn't accept" in reply.lower():
        fails.append(f"standing in {aviary}, a bare 'adopt cats' should have "
                     f"looked elsewhere: {reply[:130]!r}")

    # 6. 'adopt here' asks which animal, never offers to learn a room as one
    reply = tff_play.command(save, "adopt here", who=WHO)
    low = reply.lower()
    if "my animals are" in low or "tell me which" in low:
        fails.append(f"'adopt here' tried to read the room as a species: "
                     f"{reply[:130]!r}")
    elif "which animal" not in low:
        fails.append(f"'adopt here' didn't ask which animal: {reply[:130]!r}")

    # 7. 'here' must reach EVERY verb that takes a room -- including the ones
    #    that re-parse the whole line. rename / convert / change / give used
    #    `text`, the raw input, so the pre-dispatch 'here' rewrite was silently
    #    discarded for exactly those four and 'here' fell through to a fuzzy
    #    creature match ("Which creature did you mean - Etheren, Etherelle...?").
    #    And `move` wasn't a destination verb at all, so `move X here` produced
    #    "Move X Indoor 1 to which room?" -- a reply that isn't a command, on
    #    the most natural phrasing of the thing they were fighting.
    tff_play.command(save, "leave", who=WHO)
    tff_play.command(save, f"go to {first}", who=WHO)
    st = tff_play._load(save)
    src = next((r for r in st["rooms"] if r["name"] == second), {})
    stray = next((c.get("name") for c in src.get("creatures", [])), None)
    if stray:
        reply = tff_play.command(save, f"move {stray} here", who=WHO)
        # Check the WORLD, not the wording. Looking for the room name in the
        # reply passed on the broken code, because the failure reply is
        # "Move X Indoor 1 to which room? ... You can move to: <every room>"
        # -- which contains the room name we were hunting for. A check that
        # greps the sentence describing the failure for a word the failure
        # happens to contain is no check at all.
        after = tff_play._load(save)
        dest = next((r for r in after["rooms"] if r["name"] == first), {})
        if stray not in {c.get("name") for c in dest.get("creatures", [])}:
            fails.append(f"'move {stray} here' didn't put them in {first}: "
                         f"{reply[:130]!r}")

    reply = tff_play.command(save, "convert here into an aviary", who=WHO)
    if "no room called 'here'" in reply.lower():
        fails.append(f"'convert here' never saw the room: {reply[:120]!r}")

    reply = tff_play.command(save, "rename here to the snuggery", who=WHO)
    if "couldn't find 'here'" in reply.lower() or "which creature" in reply.lower():
        fails.append(f"'rename here' never saw the room: {reply[:120]!r}")

    if fails:
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print("OK - two names move together, 'here' means here for move/rename/"
          "convert as well as adopt, and a bare adopt uses the room you're "
          "standing in without getting stuck in it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
