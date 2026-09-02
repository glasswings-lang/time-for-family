"""What the park CALLS how a need is doing is a word in a file.

Two halves of one rule: **compare the rung, print the word.**

A need that a species keeps topped up could always carry its own words
("when it is full: gleaming"). A need it TEACHES could not carry anything:
"not started" / "coming along" / "got it" were an inline if-chain in
tff_engine.creature_status_line, so a park could translate every word around
them and those three stayed English forever. That is the two-way-words failure
sitting inside the one feature whose whole point is that nothing is locked in
code. Both kinds now fall back to park_words/needs_words.txt, and a species'
own word still beats it.

The same mistake with the sides swapped was live in the server, which is why
it is checked here rather than somewhere tidier: _meter_feed_lines asked "is
this meter low?" by comparing the PRINTED word against the English the game
shipped with. That word comes out of meters.txt -- the file the player is
invited to rewrite. Rename "getting low" and the low-meter notice stops
firing, in silence, for exactly the person who made the words their own.

What's pinned:

- each of the three TAUGHT rungs says the file's word, and the rewording
  really does defeat the old hard-coded one (paired, so a blank reply can't
  satisfy it)
- a draining need that says nothing about itself takes the park-wide words too
- a need that DOES say wins over the park-wide file -- the fallback is a
  fallback, not an override
- editing the file works next turn, nothing recompiled
- and the server's low-meter notice survives renaming the very word it used to
  look for

Run from project root:   python dev/needs_words_smoke.py
Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


NEEDS_WORDS = (
    "call an untaught one = untouched\n"
    "call one coming along = halfway there\n"
    "call a learned one = knows it cold\n"
    "call a full one = spotless\n"
    "call a low one = due a brush\n"
    "call an empty one = crying out for it\n"
)


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine as E
    import tff_play
    import tff_play_core
    import tff_vocab

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_needs_words_"))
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

    # Three needs on one animal, chosen so each layer of the lookup is
    # separately visible: one taught, one draining that says nothing about
    # itself, one draining that does.
    d = td / "species" / "cat"
    d.mkdir(parents=True, exist_ok=True)
    (d / "needs.txt").write_text(
        "Sitting\nyou say: practise\nruns out after: never\n\n\n"
        "Grooming\nyou say: brush\nruns out after: 10 hours\n\n\n"
        "Shine\nyou say: polish\nruns out after: 10 hours\n"
        "when it is full: gleaming\n",
        encoding="utf-8")

    def do(cmd):
        return tff_play.command(save, cmd)

    do("look")

    words_path = td / "park_words" / "needs_words.txt"
    check(words_path.exists(),
          "the file seeds itself with the other word files, not on the rare "
          "turn something reads it")

    def write_words(body):
        # mkdir/getattr rather than assuming: on the code this was written
        # against, neither the file nor the cache exists, and a smoke that
        # dies on its own setup reports one crash where it should report every
        # check failing. Failing loudly per check is what proves each one is
        # real (rule 1).
        words_path.parent.mkdir(parents=True, exist_ok=True)
        words_path.write_text(body, encoding="utf-8")
        # mtime granularity is coarser than this test is fast; clear the cache
        # so a rewrite in the same second is definitely seen.
        getattr(tff_vocab, "_NEED_WORDS_CACHE", {}).update(
            {"mtime": None, "data": None})

    write_words(NEEDS_WORDS)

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
    do("go to the parlour")

    def set_needs(**vals):
        st = E.load_state()
        for c in st["rooms"][0]["creatures"]:
            c["needs"] = dict(vals)
        E.save_state(st)

    who = E.load_state()["rooms"][0]["creatures"][0]["name"]

    print("something you TEACH says the file's word on every rung")
    for value, mine, shipped in ((0.0, "untouched", "not started"),
                                 (0.3, "halfway there", "coming along"),
                                 (0.9, "knows it cold", "got it")):
        set_needs(sitting=value, grooming=1.0, shine=1.0)
        r = do("look at " + who)
        check("Sitting: " + mine in r,
              "at %.1f the park says my word (%s)" % (value, mine), r[:220])
        # Paired with the positive above: this is what lets the check tell
        # "read from the file" from "the reply never arrived".
        check("Sitting: " + mine in r and shipped not in r,
              "and the word it shipped with (%s) is gone -- so the rewording "
              "really did defeat the old one" % shipped, r[:220])

    print("\na draining need that says nothing takes the park-wide words too")
    for value, mine in ((1.0, "spotless"), (0.4, "due a brush"),
                        (0.05, "crying out for it")):
        set_needs(sitting=0.0, grooming=value, shine=1.0)
        r = do("look at " + who)
        check("Grooming: " + mine in r,
              "at %.2f a need with no words of its own says '%s'"
              % (value, mine), r[:220])

    print("\nbut a need that DOES say wins over the file")
    set_needs(sitting=0.0, grooming=1.0, shine=1.0)
    r = do("look at " + who)
    check("Shine: gleaming" in r and "Grooming: spotless" in r,
          "the species' own word for full beats the park-wide one -- and the "
          "need beside it still shows the park-wide one, so this is a real "
          "precedence and not the file being ignored", r[:260])

    print("\nediting the file works next turn, nothing recompiled")
    write_words(NEEDS_WORDS.replace("call a full one = spotless",
                                    "call a full one = right as rain"))
    r = do("look at " + who)
    check("Grooming: right as rain" in r and "Grooming: spotless" not in r,
          "changing the word changed what the park says", r[:260])

    print("\nthe same rule in the server: rename the word it looks for")
    import tff_server as S
    meters_path = td / "park_words" / "meters.txt"
    tff_play_core.meter_level_labels()          # seeds meters.txt if absent

    def low_lines():
        st = E.load_state()
        room = st["rooms"][0]
        room.pop("meters_low_noticed", None)
        for key in room.get("meters", {}):
            room["meters"][key] = 0.1
        return S._meter_feed_lines(st)

    check(bool(low_lines()),
          "with the shipped words, a run-down room is noticed at all")
    base = meters_path.read_text(encoding="utf-8")
    meters_path.write_text(
        base + "\ncall a low one = due a look\ncall an empty one = please\n",
        encoding="utf-8")
    check(tff_play_core._meter_word(0.1) == "please",
          "the rename really took -- the park prints the new word",
          tff_play_core._meter_word(0.1))
    # Same reason as write_words above: on the old code there is no
    # _meter_level_key, and _meter_feed_lines reaches for it through P.
    if not hasattr(tff_play_core, "_meter_level_key"):
        check(False, "and the low-meter notice still fires, having been told "
                     "to compare the band rather than read the English it "
                     "shipped with", "there is no _meter_level_key at all")
        return _report()
    check(bool(low_lines()),
          "and the low-meter notice still fires, having been told to compare "
          "the band rather than read the English it shipped with")

    return _report()


def _report():
    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All need-words checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
