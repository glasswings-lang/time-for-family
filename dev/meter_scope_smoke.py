"""Smoke test: the meter bugs the PLAY LOG caught in real play.

All four came out of one session's <save>.play.jsonl, where the same request was
retyped five ways and bounced every time. They're pinned here so they can't
come back:

  1. "one meter, every room" had NO working phrasing. 'fill water' asked which
     room and wouldn't take an answer of 'all'; 'fill all water' fell into the
     group parser ("what does 'water' mean in that group?"); 'fill water in all
     rooms' was read as a meter NAME. Now all of them work.
  2. Answering the "which room did you mean?" question with 'all' dead-ended on
     "I don't know the word 'all'". Now it means every one of them.
  3. 'look food' answered "I couldn't find a meter called 'food'. Did you mean
     food?" -- suggesting back the exact word typed, on a word that WAS a real
     meter. Now looking at a meter reads it out room by room, and the suggester
     can never echo the input.
  4. The meter-miss line promised to "top it up" even on a LOOK.

Run from the project root:   python dev/meter_scope_smoke.py
Builds its own park in a temp file; never touches a real save. Exit 0 = clean.
"""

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

# Presence and chores are different things, and this file is where the chores
# half is pinned -- so the presence half is checked here too, right beside it.
# Splitting them across two files is how one of them quietly gets relaxed to
# make the other pass.
#
# From real play, 2026-07-31: 'pet all baby AIs' typed out in the park reached
# into every room at once, five times over. In life you cannot pet a baby in
# another room. But refilling water across every room from anywhere is NOT the
# same act, and the four bugs above exist because that had no working phrasing
# at all -- so the split is on what the verb IS (contact vs chores), never on
# whether a group was named.

_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


def main():
    vocab = pathlib.Path(tempfile.mkdtemp(prefix="tff_meter_vocab_"))
    t.set_vocab_dir(str(vocab))
    save = pathlib.Path(tempfile.gettempdir()) / "tff_meter_scope_smoke.json"
    if save.exists():
        save.unlink()
    p = str(save)

    try:
        # Two rooms that both carry a 'water' meter, so "which room?" is real.
        for _ in range(40):
            t.command(p, "dig 50")
        t.command(p, "build indoor")     # -> Indoor 1
        t.command(p, "build outdoor")    # -> Outdoor 2
        rooms = t._load(p).get("rooms", [])
        watery = [r for r in rooms if t._room_meter_aliases(r).get("water")]
        check(len(watery) >= 2,
              f"test park has 2+ rooms with a water meter ({len(watery)})")

        # 1. one meter, every room -- every phrasing from the log.
        #
        # THE KEEPER RETIRED THIS BEHAVIOUR, 2026-08-02: "everything in rooms stays
        # in those rooms. Bulk care needs to *go*." So these phrasings no longer
        # top up every room -- but the bug this file exists to prevent was never
        # "sweeping doesn't work", it was that the same request retyped FIVE
        # WAYS bounced every time, once into the group parser ("what does
        # 'water' mean in that group?"). That must never come back. So every
        # phrasing still has to be UNDERSTOOD, and answered with somewhere to
        # go -- recognised and redirected, never a wall and never a shrug.
        for phrase in ("fill water everywhere", "fill all water",
                       "fill water in all rooms", "top up water everywhere"):
            r = t.command(p, phrase).lower()
            check("topped up" not in r,
                  f"'{phrase}' no longer sweeps every room")
            check("go to" in r and "room" in r,
                  f"'{phrase}' still says where to go instead of bouncing")
            check("what does" not in r and "couldn't tell" not in r
                  and "don't know" not in r,
                  f"'{phrase}' is still understood, not thrown at the group "
                  f"parser or the unknown-word path")

        # ...and standing in a room, the same phrasing tends that room.
        first_watery = watery[0].get("name")
        t.command(p, f"go to {first_watery}")
        r = t.command(p, "fill all water").lower()
        check("topped up" in r,
              "standing in a room, 'fill all water' tends that room")
        check("all 2 rooms" not in r and "all 3 rooms" not in r,
              "...and only that room")
        t.command(p, "leave")

        # 2. 'all' answers the which-room question -- the question must still be
        # answerable, even though the answer is now a redirect rather than a
        # sweep. (The original bug was 'all' dead-ending on "I don't know the
        # word 'all'"; an unanswerable question is the thing being prevented.)
        ask = t.command(p, "fill water")
        check("which room" in ask.lower(), "'fill water' still asks which room")
        ans = t.command(p, "all").lower()
        check(bool(ans.strip()) and "don't know the word" not in ans,
              "answering 'all' is still understood, not a dead end")

        # 3. looking at a real meter reads it out; never echoes the input back.
        look = t.command(p, "look water")
        check("room by room" in look.lower() or "indoor 1" in look.lower(),
              "'look water' reads that meter out room by room")
        check(("room by room" in look.lower() or "indoor 1" in look.lower())
              and "did you mean water" not in look.lower(),
              "'look water' never suggests back the word you typed")
        # A genuine typo still gets a helpful (different) suggestion.
        typo = t.command(p, "look watr").lower()
        check("water" in typo or "meter" in typo,
              "a real typo ('watr') still gets a suggestion")

        # 4. the meter-miss line doesn't promise a fill on a look.
        miss = t.command(p, "look meaters").lower()
        check(bool(miss.strip()) and "top it up" not in miss,
              "the meter-miss line no longer promises to 'top it up' on a look")

        # 5. affection needs you present; chores do not.
        #
        # This park is built for meters and has no residents, so give it some.
        # Placed straight into the room rather than adopted: species have
        # room-type rules, and every check below only asks WHERE someone is.
        print("\naffection needs you in the room -- chores don't")
        st = t._load(p)
        rooms_with_names = [r for r in st.get("rooms", []) if r.get("name")]
        for i, room in enumerate(rooms_with_names[:2]):
            room.setdefault("creatures", []).append(
                {"id": f"smoke-cat-{i + 1}", "name": f"Cat {i + 1}",
                 "species": "cat", "affection": 0.5})
        t._save(st)
        first_room = (rooms_with_names[0].get("name")
                      if rooms_with_names else None)
        check(bool(first_room), "test setup: a room with someone in it")

        t.command(p, "leave")
        # Check the EFFECT, not the sentence. These two used to look for the
        # literal words "aren't here" and "go to", which is the refusal's
        # wording -- rewordable in announcements.txt by design, so the check
        # broke the moment that line was fixed, while proving nothing about
        # whether anybody actually got petted.
        before = {c["id"]: c.get("affection", 0.5)
                  for room in t._load(p).get("rooms", [])
                  for c in room.get("creatures", [])}
        r = t.command(p, "pet all cats")
        after = {c["id"]: c.get("affection", 0.5)
                 for room in t._load(p).get("rooms", [])
                 for c in room.get("creatures", [])}
        # Nobody GAINED. Not "nothing changed" -- affection decays with real
        # time, so the two reads differ on their own and an equality check
        # fails for a reason that has nothing to do with petting.
        check(all(after.get(i, 0) <= b for i, b in before.items()),
              "'pet all cats' from the park doesn't reach into rooms")
        check(bool(first_room) and first_room.lower() in r.lower(),
              "...and says where they are instead of just refusing")
        if first_room:
            t.command(p, f"go to {first_room}")
            r = t.command(p, "pet all cats")
            check("Cared for" in r,
                  "standing with them, the same command works")
            t.command(p, "leave")

        # The split between contact and chores is RETIRED (the keeper, 2026-08-02:
        # "So is water-ing; that's care and the same things apply"). Chores are
        # care, and care happens where you are. What remains is the invariant
        # that outlives any particular rule here: the park never answers a
        # perfectly ordinary sentence with a wall.
        r = t.command(p, "fill all water")
        check("go to" in r.lower() and "topped up" not in r.lower(),
              "chores no longer reach every room from the park")
        check("go to" in r.lower(),
              "...and say where to go instead")
        r = t.command(p, "pet the village")
        check(bool(r.strip()) and "aren't here" not in r,
              "the village is never gated -- it isn't a room you stand in")

        print("\n" + "=" * 54)
        if _failures:
            print(f"FAILED: {len(_failures)} check(s):")
            for f in _failures:
                print("  - " + f)
            return 1
        print("ALL PASS -- the play-log meter bugs stay fixed.")
        return 0
    finally:
        t.set_vocab_dir(None)
        import shutil
        shutil.rmtree(vocab, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
