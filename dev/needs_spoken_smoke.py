"""A need running low is said out loud, in the species' own words.

A room's care meters were watched and announced. An ANIMAL's needs were not,
so a need could drain the whole way to empty and the park never mentioned it —
you would only find out by looking at each animal, one at a time, which for a
park of any size means never.

The keeper, asked whether being told would nag: *"it's not a nag if you don't
know."* That is the rule this file pins. Being told about something you had no
way to discover is information; the nagging would be the other kind.

**Training is deliberately silent**, and that is the same rule rather than an
exception to it. A track that only goes up has no "low" to report: it starts
at nothing and stays there until you teach somebody, so a line about it would
say the same thing every day and tell you nothing you did not already know.

What's pinned:

- an animal whose draining need has slipped low is named, using the word
  **its own needs.txt gives that band** — not a word from the code
- the middle band and the empty band each say their own thing
- animals the park would describe the same way are named in ONE line, capped,
  so a big park can't rebuild the wall the roll-call caps exist to prevent
- **training says nothing**, checked on the same animal in the same reply as a
  draining need that DOES speak, so the silence is an exclusion and not an
  outage
- it is said once; a partial top-up that leaves it low doesn't buy a second
  telling, and a real recovery re-arms it
- village animals are left out (you cannot reach their needs), paired with a
  room animal in the same reply that is named
- the cost is linear in the animals, not in animals x needs: a species' needs
  are read once per species per pass, not once per creature

Run from project root:   python dev/needs_spoken_smoke.py
Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


NEEDS = (
    "Sunning\n"
    "you say: sun\n"
    "when it is full: stretched out and warm\n"
    "when it is low: in the last of the sun\n"
    "when it is empty: looking for the light\n"
    "runs out after: 2 days\n"
    "\n\n"
    "Coming when called\n"
    "you say: beckon\n"
    "runs out after: never\n"
)


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine as E
    import tff_play
    import tff_play_core

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_needs_spoken_"))
    ud = tmp / "user_data"
    td, ty = ud / "text", ud / "types"
    shutil.copytree(ROOT / "assets" / "types", ty)
    shutil.copytree(ROOT / "assets" / "text", td)
    E.USER_DATA_DIR = ud
    E.TEXT_DIR = td
    E.TYPES_DIR = ty
    E.SPECIES_DIR = ty / "species"
    E.ROOM_TYPES_DIR = ty / "room_types"
    save = str(tmp / "park.json")
    tff_play_core._ALIASES_PATH_OVERRIDE = tmp / "aliases.json"

    d = td / "species" / "cat"
    d.mkdir(parents=True, exist_ok=True)
    (d / "needs.txt").write_text(NEEDS, encoding="utf-8")

    def do(cmd):
        return tff_play.command(save, cmd, who="the keeper")

    do("look")
    E.STATE_FILE = pathlib.Path(save)
    st = E.load_state()
    inv = st.setdefault("inventory", {"common": {}, "uncommon": {},
                                      "objects": {}, "treasures": {}})
    for n in E.ITEMS_COMMON:
        inv["common"][n] = 999
    for n in E.ITEMS_UNCOMMON:
        inv["uncommon"][n] = 999
    E.save_state(st)
    do("build indoor")
    do("adopt cat")
    do("adopt cat")

    def set_needs(sunning, sitting=0.0, rearm=True):
        st = E.load_state()
        for c in st["rooms"][0]["creatures"]:
            c["needs"] = {"sunning": sunning, "coming_when_called": sitting}
            if rearm:
                c.pop("needs_low_noticed", None)
        st["last_tick"] = time.time() - 60
        E.save_state(st)

    names = [c["name"] for c in E.load_state()["rooms"][0]["creatures"]]

    print("it is said, in the words the species' own file gives that band")
    set_needs(0.05)
    r = do("look")
    check("looking for the light" in r,
          "an empty need says the file's EMPTY word", r[:160])
    set_needs(0.4)
    r = do("look")
    check("in the last of the sun" in r and "looking for the light" not in r,
          "and the middle band says the file's LOW word instead -- so the "
          "band is being read, not just 'something is wrong'", r[:160])

    print("\nanimals the park would describe the same way share one line")
    set_needs(0.05)
    r = do("look")
    said = [l for l in r.splitlines() if "looking for the light" in l]
    check(len(said) == 1, "one line, not one per animal", said)
    check(all(n in said[0] for n in names[:4]) if said else False,
          "and every one of them is named in it", said[:1])

    print("\ntraining says nothing -- there is no 'low' for a track that "
          "only goes up")
    set_needs(0.05, sitting=0.0)
    r = do("look")
    check("looking for the light" in r,
          "the draining need on these same animals DID speak this turn",
          r[:160])
    check("Coming when called" not in r and "not started" not in r,
          "...and the training need beside it said nothing -- so this is an "
          "exclusion, not an outage", r[:200])

    print("\nsaid once, and not again for a top-up that leaves it low")
    set_needs(0.05)
    told = do("look")                # the telling
    # Every "it stayed quiet" below is paired with this: on code where the
    # feature is simply absent, silence would satisfy all of them.
    check("looking for the light" in told,
          "it spoke the first time (the quiet checks below mean nothing "
          "without this)", told[:160])
    r = do("look")
    check("looking for the light" in told and "looking for the light" not in r
          and "Rooms" in r,
          "the next turn is quiet, and the reply still arrived", r[:160])
    set_needs(0.15, rearm=False)     # nudged, still in the low band
    r = do("look")
    check("looking for the light" in told and "looking for the light" not in r,
          "a partial top-up that leaves it low doesn't buy a second telling",
          r[:160])
    set_needs(1.0, rearm=False)      # properly full again
    do("look")
    set_needs(0.05, rearm=False)     # and back down
    r = do("look")
    check("looking for the light" in r,
          "but a real recovery re-arms it, so it can speak again -- "
          "otherwise it would be a one-time message, not a watch", r[:160])

    print("\nvillage animals are left out: you can't reach their needs")
    st = E.load_state()
    room = st["rooms"][0]
    exile = room["creatures"].pop()
    exile_name = exile["name"]
    exile["needs"] = {"sunning": 0.0, "coming_when_called": 0.0}
    exile.pop("needs_low_noticed", None)
    st.setdefault("village", []).append(exile)
    for c in room["creatures"]:
        c["needs"] = {"sunning": 0.05, "coming_when_called": 0.0}
        c.pop("needs_low_noticed", None)
    st["last_tick"] = time.time() - 60
    E.save_state(st)
    r = do("look")
    check("looking for the light" in r and exile_name not in r,
          "the ones in a room are named and the one in the village is not — "
          "paired, so an empty reply can't satisfy it", r[:200])

    print("\nthe cost is linear in the animals, not animals x needs")
    st = E.load_state()
    base = dict(st["rooms"][0]["creatures"][0])
    st["rooms"][0]["slots"] = 400
    st["rooms"][0]["creatures"] = []
    for i in range(300):
        c = dict(base)
        c.update({"id": "many-%d" % i, "name": "Pal%d" % i,
                  "needs": {"sunning": 0.05, "coming_when_called": 0.0}})
        c.pop("needs_low_noticed", None)
        st["rooms"][0]["creatures"].append(c)
    E.save_state(st)
    real = E.species_needs
    calls = {"n": 0}

    def counted(sid):
        calls["n"] += 1
        return real(sid)
    # Guarded: on the code this was written against there is no
    # _need_feed_lines, and a smoke that dies on its own setup reports one
    # crash where it should report every check failing (rule 1).
    if not hasattr(tff_play, "_need_feed_lines"):
        check(False, "a pass over 300 animals reads the species' needs a "
                     "handful of times, not once each",
              "there is no _need_feed_lines at all")
        return _report()
    E.species_needs = counted
    try:
        tff_play._need_feed_lines(E.load_state())
    finally:
        E.species_needs = real
    check(calls["n"] <= 4,
          "a pass over 300 animals reads the species' needs a handful of "
          "times, not once each (%d calls)" % calls["n"], calls["n"])

    return _report()


def _report():
    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All needs-spoken checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
