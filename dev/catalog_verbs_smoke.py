"""catalog_verbs_smoke - the 'show me what there is' verbs are the player's too.

`rooms`, `species`, `animals`, `things`, `words`, `reload`, `reset` and friends
are typed as often as `look` and `dig`, but until 2026-07-28 they lived in a flat
tuple (`tff_vocab.EXTRA_VERB_TOKENS`) that was never written into
`park_words/actions.txt`. Adding a synonym worked and `word = off` worked -- but
neither was DISCOVERABLE, and translating one was impossible in practice: you
translate by turning the English word off and adding your own, and you cannot
turn off a word you cannot find.

This smoke pins the three things a non-coder actually needs:

  1. every shipped catalog word appears in actions.txt as a real editable line
  2. a word you ADD reaches the same command
  3. a word you turn OFF stops working -- and its siblings keep working, so
     turning the English word off and adding your own is a real translation

Verified to FAIL on the pre-2026-07-28 code (check 1 fails outright: the words
were never seeded; check 3's translation half fails because the off-list only
covered words the file had listed).

Run from project root:   python dev/catalog_verbs_smoke.py
Sandboxed -- never touches the real player's user_data. Exit 0 = clean.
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


def main():
    sys.path.insert(0, str(ROOT))
    # Never touch the real player's user_data -- see dev/_sandbox.py.
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import atexit
    import tff_engine
    import tff_play
    import tff_play_core
    import tff_room_author
    import tff_species_author
    import tff_vocab

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_catalog_smoke_"))
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    ud = tmp / "user_data"
    td, ty = ud / "text", ud / "types"
    shutil.copytree(ROOT / "assets" / "types", ty)
    shutil.copytree(ROOT / "assets" / "text", td)
    tff_engine.USER_DATA_DIR = ud
    tff_engine.TEXT_DIR = td
    tff_engine.TYPES_DIR = ty
    tff_engine.SPECIES_DIR = ty / "species"
    tff_engine.ROOM_TYPES_DIR = ty / "room_types"
    tff_room_author.ROOM_TYPES_DIR = ty / "room_types"
    tff_room_author.SPECIES_DIR = ty / "species"
    tff_species_author.SPECIES_DIR = ty / "species"
    tff_species_author.TEXT_DIR = td
    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_engine.load_announcements(td)
    tff_play_core._content_loaded = True

    save = str(tmp / "park.json")
    cmd = lambda text: tff_play.command(save, text)
    cmd("look")                                  # force first-run seeding

    actions = pathlib.Path(tff_play.vocab_path()) / "actions.txt"

    def lines():
        return [ln.strip() for ln in actions.read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.strip().startswith("#")]

    def add(line):
        actions.write_text(actions.read_text(encoding="utf-8") + "\n" + line + "\n",
                           encoding="utf-8")

    # -- 1. every shipped catalog word is a real editable line ------------------
    print("\ncatalog words are visible in actions.txt")
    present = lines()
    missing = []
    for group, words in tff_vocab.CATALOG_VERB_GROUPS.items():
        for w in words:
            if f"{w} = {group}" not in present:
                missing.append(f"{w} = {group}")
    check(not missing, "every catalog word is seeded as 'word = group'",
          ", ".join(missing[:6]))

    # The whole point: a player reading the file can SEE them.
    raw = actions.read_text(encoding="utf-8")
    check("rooms = rooms" in raw and "vocab = words" in raw
          and "adoptable = species" in raw,
          "the words a player would look for are findable in the file")

    # -- 2. the shipped words work, and mean the same as their group -----------
    print("\nshipped catalog words reach their command")
    base_rooms = cmd("rooms")
    check(cmd("overview") == base_rooms, "'overview' == 'rooms'", cmd("overview"))
    base_things = cmd("things")
    for w in ("inventory", "stuff"):
        check(cmd(w) == base_things, f"'{w}' == 'things'", cmd(w))
    base_words = cmd("words")
    for w in ("wordlist", "vocabulary", "vocab"):
        check(cmd(w) == base_words, f"'{w}' == 'words'", cmd(w))
    base_species = cmd("species")
    for w in ("animals", "adoptable"):
        check(cmd(w) == base_species, f"'{w}' == 'species'", cmd(w))

    # -- 3. a word you ADD reaches the same command ----------------------------
    print("\na word you add works")
    add("listing = rooms")
    check(cmd("listing") == base_rooms, "'listing = rooms' reaches the room scan",
          cmd("listing"))
    add("pockets = things")
    check(cmd("pockets") == base_things, "'pockets = things' reaches your things",
          cmd("pockets"))

    # -- 4. a word you turn OFF stops working, siblings survive ----------------
    print("\na word you turn off stops working")
    add("vocab = off")
    off_reply = cmd("vocab")
    check(off_reply != base_words, "'vocab = off' stops 'vocab' running the command",
          off_reply)
    check(cmd("words") == base_words, "'words' still works after 'vocab = off'",
          cmd("words"))

    # -- 5. translation: turn the English word off, add your own ---------------
    # This is the case the old code could not do, and the reason any of this
    # matters -- adapting the game into another language, or into plainer words
    # for a child, without opening a .py file.
    print("\ntranslation (turn the English word off, add your own)")
    add("things = off")
    add("inventory = off")
    add("stuff = off")
    add("affaires = things")
    check(cmd("affaires") == base_things, "'affaires = things' reaches your things",
          cmd("affaires"))
    check(cmd("things") != base_things, "the English 'things' is genuinely off",
          cmd("things"))

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        sys.exit(1)
    print("ALL PASS -- the catalog verbs belong to the player.")


if __name__ == "__main__":
    main()
