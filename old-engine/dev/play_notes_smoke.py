"""play_notes_smoke - five things found by actually playing the game.

Not invented cases. Each one is small, each was invisible from inside the code,
and each cost real time at the keyboard.

  1. `treasures` dead-ended on "I don't know the word 'treasures'". You go and
     DIG for treasures -- it's the obvious word for "show me what I found", and
     it wasn't a word. `things` worked; nothing else did.

  2. Only four species shipped a nicknames file, so every other species had
     nowhere to record one. A keeper with their own word for an animal had no
     file to write it in, and the word could never come to mean anything. The
     fix isn't cleverer matching, it's giving every species the empty file that
     invites the answer.

  3. Species text pools written in roleplay voice -- wrapped in asterisks, some
     lines led by '> ' -- were read back verbatim, so every response arrived
     with stray punctuation in it. Strip the WRAPPER only; emphasis inside a
     line is the author's.

  4. A room's name used as an adjective ("all the reading nook elders") reached
     the group-filter reader, which knows ages and species and nothing else.
     Only "in <room>" worked, and the refusal listed every filter EXCEPT a room
     name.

  5. The "could use some attention" nudge counted the whole park and named the
     lowest creature by percentage -- a number you can't act on, in no
     particular place.

Verified to FAIL on the pre-change code.

Run from project root:   python dev/play_notes_smoke.py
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


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_notes_")) / "p.json")
    t.command(save, "look")

    # -- 1. 'treasures' shows what you're carrying ----------------------------
    print("\nthe word for what you dug up")
    base = t.command(save, "things")
    for word in ("treasures", "treasure", "items", "pockets"):
        r = t.command(save, word)
        check(r == base, f"{word!r} shows your things", r[:60])
    _tre = t.command(save, "treasures")
    check(bool(_tre.strip()) and "don't know the word" not in _tre.lower(),
          "'treasures' is no longer an unknown word")

    # -- 2. every species can be nicknamed ------------------------------------
    print("\nevery species has somewhere to put a nickname")
    cdir = pathlib.Path(t.vocab_path()) / "creatures"
    files = {f.stem for f in cdir.glob("*.txt")}
    missing = sorted(set(E.SPECIES_DATA) - files)
    check(not missing, "a nickname file exists for every loaded species",
          missing[:6])
    check(len(files) >= len(E.SPECIES_DATA) >= 5,
          f"{len(files)} files for {len(E.SPECIES_DATA)} species")

    # And a nickname you write in one actually works. Pick any species with a
    # creature-free name so the assertion doesn't depend on the shipped roster.
    sid = sorted(E.SPECIES_DATA)[0]
    f = cdir / f"{sid}.txt"
    f.write_text(f.read_text(encoding="utf-8") + "wibbles\n", encoding="utf-8")
    r = t.command(save, "adopt wibbles")
    check("don't know" not in r.lower() and "couldn't tell" not in r.lower(),
          f"a nickname written into {sid}.txt is understood", r[:70])

    # -- 3. roleplay markup is stripped from a text pool ----------------------
    print("\nroleplay markup in a species' text pool")
    for raw, want in (
        ("*nuzzles your cheek*", "nuzzles your cheek"),
        ("> *hoots softly at you*", "hoots softly at you"),
        ("> plain line", "plain line"),
        ("**very emphatic**", "very emphatic"),
        ("_a quiet sound_", "a quiet sound"),
        # left alone: emphasis INSIDE a line belongs to whoever wrote it
        ("they *really* means it", "they *really* means it"),
        ("a line with * one star", "a line with * one star"),
        ("ordinary line", "ordinary line"),
    ):
        got = E.tidy_pool_line(raw)
        check(got == want, f"{raw!r} -> {want!r}", got)

    # end to end: a pool file written kin-style reads back clean
    pool = E.TEXT_DIR / "species" / sid / "pet_responses.txt"
    pool.parent.mkdir(parents=True, exist_ok=True)
    pool.write_text("*{name} blinks slowly*\n> *{name} trills*\n",
                    encoding="utf-8")
    E.load_text_assets()
    got = E.SPECIES_DATA.get(sid, {}).get("pet_responses") or []
    check(got and not any(ln.startswith(("*", ">")) for ln in got),
          "a kin-written pool file reads back without the markup", got[:2])

    # -- 4. a room NAME among the filter words is a location ------------------
    # 'move all elders IN reading nook' worked; 'move all READING NOOK elders'
    # did not, and the refusal listed every filter except a room name -- so it
    # sent the player looking in the wrong place. Both are ordinary English.
    print("\na room's name used as an adjective")
    # Digging is random, so one dig doesn't reliably fund a room -- keep going
    # until the build actually lands. (A first draft dug once and passed by
    # luck; the run after it built no room and the whole block reported
    # failures that had nothing to do with what's being tested.)
    built = ""
    for _ in range(12):
        built = t.command(save, "build an indoor room called the reading nook")
        if "couldn't" not in built.lower() and "need" not in built.lower():
            break
        t.command(save, "dig 200")
    check("reading nook" in built.lower(),
          "test setup: the reading nook got built", built[:80])
    t.command(save, "adopt cat into the reading nook")
    for phrase in ("pet all reading nook elders",
                   "pet all the reading nook elders",
                   "pet all elders reading nook"):
        r = t.command(save, phrase)
        check("couldn't tell what" not in r.lower(),
              f"{phrase!r} scopes to the room", r[:70])
        check("reading nook" in r.lower(), f"{phrase!r} names the room", r[:70])
    _atn = t.command(save, "pet all the reading nook").lower()
    check("reading nook" in _atn and "couldn't tell what" not in _atn,
          "'all the reading nook' means everyone in it")
    # a genuinely unknown word still refuses -- and now says rooms are an option
    r = t.command(save, "pet all wibbly cats")
    check("couldn't tell what" in r.lower(), "an unknown filter word still refuses",
          r[:60])
    check("room" in r.lower(), "and the refusal now mentions a room's name",
          r[:110])

    # -- 5. the attention nudge is room-bounded -------------------------------
    # Was a park-wide count plus the least-loved creature's affection as a
    # PERCENTAGE: a number in no particular place, and one the rest of the
    # game deliberately never shows, because a number invites completing it.
    print("\nthe 'could use a hand' nudge")
    # Force the condition rather than hoping for it -- a check that quietly
    # doesn't run is no check at all.
    E.STATE_FILE = pathlib.Path(save)
    st = E.load_state()
    touched = 0
    for room in st.get("rooms", []):
        for c in room.get("creatures", []):
            c["affection"] = 0.0
            touched += 1
    E.save_state(st)
    check(touched > 0, f"set {touched} creature(s) low so the nudge fires")
    look = t.command(save, "look")
    att = [ln for ln in look.splitlines()
           if "hand" in ln.lower() or "attention" in ln.lower()]
    check(bool(att), "the nudge appears when someone needs a hand", look[:90])
    if att:
        line = att[0]
        check(bool(line.strip()) and "%" not in line,
              "no percentage in it", line[:80])
        check("reading nook" in line.lower()
              and "across the park" not in line.lower(),
              "not a park-wide tally", line[:80])
        check("reading nook" in line.lower(),
              "it names the room to go to", line[:80])

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        sys.exit(1)
    print("ALL PASS -- five things from a real evening of playing.")


if __name__ == "__main__":
    main()
