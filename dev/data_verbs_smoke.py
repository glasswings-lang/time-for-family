"""A verb declared in a file is a verb the game can hear.

The wall under both room meters and species needs. A room type's meter names
its action word and a species' need names its own, and until now those words
only ever reached the DISPLAY: the park would say "Forked the hay" and then
answer "I don't know the word 'fork' yet" when you typed it. A file that says a
word the game refuses is the two-way-words failure in its purest form.

**This was written down as already working before anyone ran it** -- in
docs/design/needs-actions-and-lookup-tables.md and then again in a commit
message. It wasn't. That is why this smoke exists rather than a quiet fix.

The dangerous half is collisions, and they are not hypothetical. Of the
eighteen verbs the shipped content declares today, SEVEN are already verbs:

    pet feed clean tend refill tidy   -> all already mean `care`  (harmless)
    refresh                           -> reloads your content from disk
    visit                             -> walks you to a room
    leave gifts                       -> `leave` owns that line on its own

So the rule this pins is **the shipped table always wins.** Content may only
claim a word the game had no answer for. Anything else would change what an
existing command does in a park where somebody has been typing it for months,
and `refresh` in particular would be a person asking to top up a glade's water
and getting every definition re-read instead.

Run from project root:   python dev/data_verbs_smoke.py
Exit 0 = clean.
"""

import json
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


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine as E
    import tff_play
    import tff_play_core
    import tff_vocab

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_data_verbs_"))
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

    # A meter with a verb the game has never heard of.
    p = ty / "room_types" / "indoor.json"
    spec = json.loads(p.read_text(encoding="utf-8"))
    spec["meters"].append({
        "key": "hay", "label": "Hay", "verb_present": "Fork",
        "verb_past": "Forked", "low_word": "low on", "empty_word": "empty",
        "full_word": "full", "decay_seconds": 86400})
    p.write_text(json.dumps(spec, indent=2), encoding="utf-8")

    def do(cmd):
        return tff_play.command(save, cmd)

    do("look")
    E.STATE_FILE = pathlib.Path(save)
    st = E.load_state()
    inv = st.setdefault("inventory",
                        {"common": {}, "uncommon": {}, "objects": {},
                         "treasures": {}})
    for n in E.ITEMS_COMMON:
        inv["common"][n] = 999
    for n in E.ITEMS_UNCOMMON:
        inv["uncommon"][n] = 999
    E.save_state(st)
    do("build an indoor room called the barn")
    do("go to the barn")

    def empty_the_hay():
        st = E.load_state()
        st["rooms"][0]["meters"]["hay"] = 0.2
        E.save_state(st)

    def hay():
        return E.load_state()["rooms"][0]["meters"]["hay"]

    print("a word invented in a file is understood")
    for phrase in ("fork the hay", "fork", "fork hay"):
        empty_the_hay()
        reply = do(phrase)
        check(hay() > 0.9 and "don't know the word" not in reply,
              f"'{phrase}' tops the meter up -- and isn't refused",
              f"{reply[:60]} [hay {hay():.2f}]")

    print("\nand it says the thing back in the file's own words")
    empty_the_hay()
    reply = do("fork the hay")
    check("Hay" in reply and "barn" in reply,
          "the reply names the meter and the room", reply[:80])

    print("\nthe shipped table always wins")
    # The two that matter. Both are declared by shipped content AND are
    # already verbs, and both would change what an existing command does.
    claimed = E.data_declared_verbs()
    check("refresh" not in claimed and "fork" in claimed,
          "'refresh' is not claimed by content (it reloads) while an "
          "unclaimed word IS -- so this is a real exclusion, not an empty map",
          sorted(claimed))
    check("visit" not in claimed and "fork" in claimed,
          "nor 'visit', which walks you to a room")
    reply = do("refresh")
    check("eloaded" in reply,
          "and typing it still reloads, in a park whose glade declares "
          "'Refresh' for its water", reply[:60])

    print("\na multi-word verb whose first word is taken is dropped whole")
    check("leave gifts" not in claimed and "fork" in claimed,
          "'leave gifts' can never fire because `leave` owns that line -- "
          "the multi-word rule in CLAUDE.md, applied to content")

    print("\nan ordinary unknown word is unaffected")
    reply = do("floop the hay")
    check("don't know the word" in reply and "floop" in reply,
          "still offers to learn it, rather than being swallowed", reply[:70])

    print("\nthe words come from the content, so turning it off removes it")
    # The control that proves the file is the source. Take the meter away and
    # the verb must stop being a verb -- otherwise this passes on a hard-coded
    # list that happens to contain 'fork'.
    spec["meters"] = [m for m in spec["meters"] if m.get("key") != "hay"]
    p.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    E.load_types()
    after = E.data_declared_verbs()
    check("fork" not in after and "restore" in after,
          "removing the meter removes its verb, while another content verb "
          "survives -- the map really is read from the files", sorted(after))

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All data-verb checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
