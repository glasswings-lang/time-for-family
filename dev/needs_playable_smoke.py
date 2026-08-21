"""A need you can see, and a need you can do something about.

The last slice: needs were created, stored, and decaying, and there was no way
to look at one or raise it. Both halves land together on purpose -- a need
draining with no way to top it up is a chore you can watch and can't do, which
is the opposite of what this game is.

What's pinned:

- a need shows on the single-creature view, **in the file's own words** for
  where it stands ("gleaming" / "getting scruffy" if that is what the species
  says), not in ours
- the verb from the file raises it, and the park says the file's own PAST
  tense back -- the other half of a two-way word file, and the whole reason
  data verbs exist
- a bundled `care` raises draining needs too, so there is a bulk way to do
  them, but leaves TRAINING alone: a track that only goes up is taught, not
  tended, and having `care` teach every animal to sit would make the word
  meaningless
- naming one animal does just that one
- an animal whose species declares nothing is untouched, and the detail view
  doesn't grow an empty line for it

Run from project root:   python dev/needs_playable_smoke.py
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


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine as E
    import tff_play
    import tff_play_core

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_needs_play_"))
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

    # A species whose state words are ITS OWN, so the display check can tell
    # "read from the file" from "hard-coded words that happen to fit".
    d = td / "species" / "cat"
    d.mkdir(parents=True, exist_ok=True)
    (d / "needs.txt").write_text(
        "Grooming\nyou say: brush\nthey say: brushed\n"
        "when it is full: gleaming\nwhen it is empty: badly needs brushing\n"
        "runs out after: 10 hours\n\n\n"
        "Sitting\nyou say: practise\nruns out after: never\n",
        encoding="utf-8")

    def do(cmd):
        return tff_play.command(save, cmd)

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
    do("go to the parlour")

    def set_needs(**vals):
        st = E.load_state()
        for c in st["rooms"][0]["creatures"]:
            c["needs"] = dict(vals)
        E.save_state(st)

    def need_of(name, key):
        st = E.load_state()
        for c in st["rooms"][0]["creatures"]:
            if c["name"] == name:
                return (c.get("needs") or {}).get(key)
        return None

    names = [c["name"] for c in E.load_state()["rooms"][0]["creatures"]]
    first, second = names[0], names[1]

    print("you can see it, in the species' own words")
    set_needs(grooming=0.02, sitting=0.0)
    r = do("look at " + first)
    check("Grooming" in r and "badly needs brushing" in r,
          "an empty need shows the word the FILE gives it, not ours", r[:200])
    set_needs(grooming=1.0, sitting=0.0)
    r = do("look at " + first)
    check("gleaming" in r and "badly needs brushing" not in r,
          "and a full one shows the file's other word", r[:200])

    print("\ntraining reads as how far along, not how full")
    check("Sitting: not started" in r,
          "a track that only goes up doesn't say 'full'", r[:200])

    print("\nthe verb from the file does the thing")
    set_needs(grooming=0.1, sitting=0.0)
    r = do("brush the cats")
    check("Brushed" in r and first in r,
          "the park says the file's own PAST tense back, and who it did it to",
          r[:80])
    check(need_of(first, "grooming") > 0.3 and need_of(second, "grooming") > 0.3,
          "and both cats in the room went up",
          (need_of(first, "grooming"), need_of(second, "grooming")))

    print("\nnaming one does just that one")
    set_needs(grooming=0.1, sitting=0.0)
    do("brush " + first)
    check(need_of(first, "grooming") > 0.3
          and need_of(second, "grooming") < 0.2,
          "the one named went up and the other did not",
          (need_of(first, "grooming"), need_of(second, "grooming")))

    print("\ncare does the draining ones in bulk, and leaves training alone")
    set_needs(grooming=0.1, sitting=0.1)
    do("care")
    check(need_of(first, "grooming") > 0.15,
          "a bundled care tops up a draining need -- there is a bulk way to "
          "do them", need_of(first, "grooming"))
    check(abs((need_of(first, "sitting") or 0) - 0.1) < 0.001
          and need_of(first, "grooming") > 0.15,
          "and does NOT teach them to sit, while the draining one on the same "
          "animal did move -- so this is a real exclusion",
          (need_of(first, "sitting"), need_of(first, "grooming")))

    print("\nthe training verb still works on its own")
    set_needs(grooming=1.0, sitting=0.0)
    r = do("practise")
    check("Practised" in r and (need_of(first, "sitting") or 0) > 0.3,
          "practising is how a track that only goes up goes up", r[:70])

    print("\na species that declares nothing is untouched")
    do("adopt dog")
    st = E.load_state()
    dog = next((c for c in st["rooms"][0]["creatures"]
                if c.get("species") == "dog"), None)
    check(dog is not None, "there is a dog to check")
    if dog:
        r = do("look at " + dog["name"])
        check("Grooming" not in r and "Age:" in r,
              "no needs line for a species with no needs.txt -- and the rest "
              "of the detail view is still there, so this isn't an empty reply",
              r[:160])

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All needs-playable checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
