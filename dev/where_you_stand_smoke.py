"""where_you_stand_smoke - the game keeping track of where you are.

Two bugs, one cause. The village and the den are places you can stand in --
'go to the village' works and says so -- but they are not rows in
state['rooms'], and the "which room am I in" lookup went through the room list.
So the park agreed you were in the village when you asked plainly, and denied
it the moment you said 'here':

    > go to the village
    You step into the village. ...
    > here
    The village - a safe home for those who live here ...
    > pet everyone here
    You're out in the park, so 'here' isn't anywhere yet.

Two different ideas of where you were standing, one of them wrong.

The same forgetfulness made a bare 'breed' ask "breed which room?" of someone
plainly stood in one -- while 'pet', 'look' and 'care' all took the room they
were in without being told twice.

Verified to FAIL on the pre-change code.

Run from project root:   python dev/where_you_stand_smoke.py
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


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


NOWHERE = "isn't anywhere yet"


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_stand_")) / "p.json")
    t.command(save, "look")

    # Digging is random; keep going until the room is actually funded.
    built = ""
    for _ in range(12):
        built = t.command(save, "build an indoor room called the nook")
        if "couldn't" not in built.lower() and "need" not in built.lower():
            break
        t.command(save, "dig 300")
    check("nook" in built.lower(), "test setup: the nook got built", built[:70])
    t.command(save, "adopt cat into the nook")

    # -- 1. 'here' means the village when you're in the village ---------------
    print("\nstanding in the village")
    step = t.command(save, "go to the village")
    check("village" in step.lower(), "you can step into the village", step[:60])
    for cmd in ("here", "look here", "pet everyone here", "pet all cats here"):
        r = t.command(save, cmd)
        check(bool(r.strip()) and NOWHERE not in r,
              f"{cmd!r} knows you're in the village", r[:70])
    check("village" in t.command(save, "pet everyone here").lower(),
          "and the reply names the village",
          t.command(save, "pet everyone here")[:70])

    # -- 2. the den too ------------------------------------------------------
    print("\nstanding in the den")
    t.command(save, "go to the den")
    for cmd in ("look here", "pet everyone here"):
        r = t.command(save, cmd)
        check(NOWHERE not in r, f"{cmd!r} knows you're in the den", r[:70])

    # -- 3. a room still behaves exactly as before ---------------------------
    print("\nstanding in a room")
    t.command(save, "go to the nook")
    for cmd in ("look here", "pet everyone here", "pet all cats here"):
        r = t.command(save, cmd)
        check(NOWHERE not in r and "nook" in r.lower(),
              f"{cmd!r} still means the nook", r[:70])

    # -- 4. out in the park, 'here' is still honestly nowhere ----------------
    print("\nout in the park")
    t.command(save, "leave")
    r = t.command(save, "look here")
    check(NOWHERE in r, "'here' out in the park still says so plainly", r[:70])

    # -- 5. a bare 'breed' uses the room you're standing in -------------------
    print("\na bare 'breed'")
    r = t.command(save, "breed")
    check("which room" in r.lower(),
          "out in the park it still asks which room", r[:70])
    t.command(save, "go to the nook")
    r = t.command(save, "breed")
    check(bool(r.strip()) and "which room" not in r.lower(),
          "standing in a room it does NOT ask which room", r[:80])
    check(r == t.command(save, "breed the nook"),
          "and gives exactly what naming the room gives", r[:80])

    # -- 5b. 'here' says WHICH ONES when a destination follows ---------------
    # "move all here to living room" answered "I couldn't tell what 'to' means
    # in that group." The swap that teaches every verb the word 'here' read it
    # as the DESTINATION for move -- right for 'move Finny here', wrong when
    # the sentence already names one. It emitted a second 'to', the line became
    # 'move all to the nook to living room', _parse_move split at the wrong one
    # and the spare preposition landed in the group filter. Which word got
    # blamed depended on the room's name, which is why it looked like two bugs.
    print("\n'here' as the ones, not the place")
    far = ""
    t.command(save, "leave")            # rooms are built out in the park
    for _ in range(12):
        far = t.command(save, "build an indoor room called the far room")
        if "couldn't" not in far.lower() and "need" not in far.lower():
            break
        t.command(save, "dig 300")
    check("far room" in far.lower(), "test setup: a second room to move to",
          far[:70])

    def _count(room_name):
        E.STATE_FILE = pathlib.Path(save)
        st = E.load_state()
        for room in st.get("rooms", []):
            if room.get("name", "").lower() == room_name:
                return len(room.get("creatures") or [])
        return -1

    t.command(save, "go to the nook")
    before = _count("the far room")
    r = t.command(save, "move all here to the far room")
    check(bool(r.strip()) and "couldn't tell" not in r.lower(),
          "'move all here to <room>' is understood", r[:90])
    check(_count("the far room") > before,
          "...and actually moves them",
          "%d -> %d in the far room" % (before, _count("the far room")))

    # The other reading has to survive: with no destination named, 'here' IS
    # the destination, which is the whole reason the swap exists.
    t.command(save, "go to the far room")
    r = t.command(save, "move all here")
    check("couldn't tell" not in r.lower() and "no room called" not in r.lower(),
          "'move all here' still means move them TO here", r[:90])

    # -- 6. stopping being lonely gets said out loud --------------------------
    # Reaching 'beloved' got a callout and stopping being LONELY did not, so
    # the change a keeper most wants to hear about was only ever a mood word
    # buried in a list. And the blanket line ended ", content" -- a claim about
    # every animal it summarised, rather than a note about what you just did.
    print("\nstopping being lonely")
    E.STATE_FILE = pathlib.Path(save)
    st = E.load_state()
    moved = 0
    for room in st.get("rooms", []):
        for c in list(room.get("creatures", [])):
            room["creatures"].remove(c)
            c["affection"] = 0.28          # just under the lonely line
            st.setdefault("village", []).append(c)
            moved += 1
    E.save_state(st)
    check(moved > 0, f"test setup: {moved} creature(s) alone and nearly lonely")
    # Stand where they are first. This test was written before "you reach what
    # is where you are" landed above, and had been petting the village from
    # inside the nook -- which the rule now refuses, correctly. Naming a place
    # you aren't in doesn't reach into it; petting is something you do with the
    # animal in front of you. So walk over, exactly as a player would.
    t.command(save, "go to the village")
    r = t.command(save, "pet everyone")
    check("settled now" in r.lower(),
          "crossing out of lonely is announced", r[:110])
    again = t.command(save, "pet everyone")
    check(bool(again.strip()) and "settled now" not in again.lower(),
          "and not repeated once they are settled", again[:90])

    # And the refusal you get for reaching from elsewhere has to read like a
    # sentence. It used to splice the group label in front of a plural verb and
    # come out "Everyone in the village aren't here -- they're in the village.
    # Go to one of those": disagreeing with itself, repeating the place back at
    # them, and offering a choice between one thing.
    t.command(save, "go to the nook")
    away = t.command(save, "pet everyone in the village")
    check("aren't here" not in away.lower() and "one of those" not in away.lower(),
          "reaching from another room is refused in plain English", away[:110])
    check("village" in away.lower(),
          "and still says where they actually are", away[:110])

    print("\nthe blanket line")
    check(bool(r.strip()) and "settle in around you, content" not in r,
          "no mood label tacked onto the summary line", r[:90])

    # -- 7. who speaks after a bulk pet varies -------------------------------
    # The reaction WORDS were already random; the speakers were cared[:2], i.e.
    # save order, so the same two animals spoke every time you tended a big
    # room and the rest were permanently silent. In a park where most groups
    # are past the roll-call cap that is most of your animals, which is a
    # strange thing for a game about noticing them.
    print("\nwho speaks after a bulk pet")
    # Section 6 emptied the rooms into the village, so re-populate rather than
    # depending on what an earlier section happened to leave behind.
    t.command(save, "adopt cat into the nook")
    E.STATE_FILE = pathlib.Path(save)
    st = E.load_state()
    room = next((r for r in st.get("rooms", []) if r.get("creatures")), None)
    check(room is not None, "test setup: a room with someone in it")
    if room:
        base = dict(room["creatures"][0])
        for i in range(12):          # comfortably past the roll-call cap
            c = dict(base)
            c["id"], c["name"] = f"probe{i}", f"Probe{i}"
            room["creatures"].append(c)
        room["slot_count"] = 40
        E.save_state(st)
        names = [c["name"] for c in room["creatures"]]
        check(len(names) > t._ROLL_CALL_MAX,
              f"test setup: {len(names)} in the room, past the cap of "
              f"{t._ROLL_CALL_MAX}")
        spoke = set()
        for _ in range(40):
            lead = t.command(save, "pet everyone in the nook").split(", and ")[0]
            spoke |= {n for n in names if n in lead}
        check(len(spoke) > 2,
              f"more than the same two ever speak ({len(spoke)} of {len(names)} "
              "over 40 pets)", sorted(spoke))

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        sys.exit(1)
    print("ALL PASS -- the game knows where you are, and says what changed.")


if __name__ == "__main__":
    main()
