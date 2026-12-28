"""Playing alone hears what playing together hears.

A hosted park's heartbeat put the park's own life into the shared feed every
five seconds -- pairs forming, animals settling and growing old, litters
conceived, the den's young ready to be welcomed, a room's care slipping. A
solo park computed every one of those events, on every single turn, and said
nothing about any of them.

It wasn't a missing feature. The engine had always worked them out and
`apply_elapsed_time` had always stashed them; the only code that turned them
into sentences lived in `tff_server`, which a solo player never loads. And the
away report -- the one thing that did speak -- threw the whole lot away below a
ten-minute window, so playing steadily meant a window that was never ten
minutes and news that was never said.

The one that costs something is the den: a young one who is ready goes to the
wild if nobody welcomes them, so a silent den is a decision made for you.

Also here, because it is the same brief and the same seam:

- `remember <room> as <name>` -- the game's own printed example -- worked only
  on a server. Solo it printed the instructions and did nothing with them.
- `edit type` said "Lovely -- changed" about the template and nothing about
  the rooms already built from it.

What's pinned:

- a pair forming, a creature settling and a room's care going low all reach a
  SOLO player, in the park's own registered wording
- and each is said ONCE -- the next turn is quiet, so this can't become chatter
- a hosted turn stays silent, because its heartbeat feeds everyone rather than
  only whoever happened to type
- `remember` / a nickname / `nicknames` all work with no server anywhere
- `edit type` names the rooms that gained a meter and the ones that lost one,
  and says nothing when the edit wasn't about meters

Run from project root:   python dev/solo_hears_it_smoke.py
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


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine as E
    import tff_play
    import tff_play_core

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_solo_hears_"))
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

    def do(cmd, **kw):
        return tff_play.command(save, cmd, who="the keeper", **kw)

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
    do("build an indoor room called the parlour")
    do("adopt cat")

    def ripen(low=True):
        """Put the park one short turn away from a pair forming and a room
        running low. The window stays UNDER the away-report threshold on
        purpose -- that is the case that was silent."""
        st = E.load_state()
        for c in st["rooms"][0]["creatures"]:
            c["mature_at"] = time.time() - 10
            c["bonding_seconds"] = 99999
        if low:
            for k in st["rooms"][0]["meters"]:
                st["rooms"][0]["meters"][k] = 0.15
            # Re-arm the one-shot. Without this the second ripen() is a no-op
            # -- the room has already been noticed as low -- and the hosted
            # check below passes because there was nothing to say, not because
            # hosted suppressed anything. That is exactly the failure rule 4
            # exists for, and it happened while writing this file.
            st["rooms"][0].pop("meters_low_noticed", None)
        st["last_tick"] = time.time() - 60
        E.save_state(st)

    print("a solo park says what just happened in it")
    ripen()
    r = do("look")
    check("become a pair" in r, "a pair forming reaches a solo player", r[:200])
    check("Meters getting low" in r,
          "and so does a room's care slipping -- the thing you can still do "
          "something about", r[:260])
    check("Rooms (1)" in r,
          "and the reply you actually asked for is still there under it",
          r[-160:])

    print("\nand says it once")
    r2 = do("look")
    check("become a pair" not in r2 and "Meters getting low" not in r2
          and "Rooms (1)" in r2,
          "the next turn is quiet -- news is one-shot, so it can't become "
          "chatter (and the reply still arrived, so this isn't silence)",
          r2[:200])

    print("\na hosted turn stays quiet: its feed tells everyone, not just you")
    ripen()
    # Guarded rather than assumed: on the code this was written against there
    # is no `hosted` at all, and a smoke that dies on its own setup reports one
    # crash where it should report every check failing (rule 1).
    try:
        r3 = do("look", hosted=True)
    except TypeError as exc:
        r3 = ""
        check(False, "hosted=True suppresses the news, and the reply is "
                     "unaffected", str(exc))
    if r3:
        check("Meters getting low" not in r3 and "Rooms (1)" in r3,
              "hosted=True suppresses the news, and the reply is unaffected",
              r3[:200])
    # Paired with the above: prove the park really WAS about to say something,
    # so this check can tell 'suppressed' from 'nothing was going to happen'.
    r4 = do("look")
    check("Meters getting low" in r4,
          "and the very next solo turn says it -- so the hosted turn "
          "suppressed real news rather than there being none", r4[:200])

    print("\nthe den's young are announced -- the one that costs something")
    st = E.load_state()
    room = st["rooms"][0]
    baby = dict(room["creatures"][0])
    baby.update({"id": "den-1", "name": "Pippin", "den_role": "young",
                 "in_den_since": time.time() - 5, "pair_id": None,
                 "mature_at": time.time() + 99999})
    st.setdefault("den", []).append(baby)
    st["last_tick"] = time.time() - 60
    E.save_state(st)
    r5 = do("look")
    check("Pippin" in r5,
          "a young one waiting in the den is named to a solo player", r5[:260])

    print("\nyour own name for a room, with no server anywhere")
    r = do("remember the parlour as the cottage")
    check("cottage" in r and "To give a room your own name" not in r,
          "'remember <room> as <name>' does the thing instead of explaining "
          "itself", r[:160])
    r = do("go to the cottage")
    check("the cottage" in r and "couldn't find" not in r.lower(),
          "the nickname is understood, and the park answers in it", r[:120])
    r = do("nicknames")
    check("cottage" in r, "and you can list what you've taught it", r[:120])

    print("\nediting a room type says what your built rooms did about it")
    do("leave")                 # you build out in the park, not from a room
    built = do("build an indoor room called the snug")
    # A control, and not a formality: without it the build failed silently
    # (the player was still standing in a room), one room got reported instead
    # of two, and the check read as a bug in the code it was testing.
    check("the snug" in built and "Built" in built,
          "the second room really got built -- the check below is about "
          "naming BOTH of them", built[:120])
    do("edit type indoor")
    do("what you look after")
    r = do("instead Food, Water, Warmth")
    # "the cottage", not "the parlour": this player gave it a name of their own
    # a few lines up, and the news speaks in their names like everything else.
    check("Warmth" in r and "the cottage" in r and "the snug" in r,
          "it names the rooms that gained a meter -- in the player's own name "
          "for one of them", r[:300])
    check("Litter" in r and "no longer" in r,
          "and the ones that lost one", r[:300])
    check("Warmth" in r and "Anything else" in r
          and r.index("Warmth") < r.index("Anything else"),
          "the news comes before the prompt -- the last thing read out should "
          "be the thing you have to answer", r[:300])
    r = do("name")
    r = do("The Sitting Room")
    check("Lovely" in r and "no longer" not in r and "starting full" not in r,
          "and an edit that wasn't about meters says nothing extra", r[:200])

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All solo-parity checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
