"""Shipped word lists reaching parks that already exist (top_up_text_file).

The rule a player's files live by is "yours, never overwritten" -- which meant
a park made a year ago never heard about a treasure, a verb or a name the game
started shipping since. This covers the mechanism that fixes that without ever
taking an edit away:

  * first run records what we ship and adds NOTHING (no baseline = no proof)
  * a later shipped addition arrives, under a comment saying why
  * an entry the player DELETED never creeps back
  * an entry the player REWORDED keeps their wording, no duplicate
  * a word switched off with 'word = off' stays off
  * comments, order and the player's own additions are left alone

Run from project root:   python dev/text_top_up_smoke.py
Never touches the real user_data (uses a temp text dir). Exit 0 = clean.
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

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_topup_smoke_"))
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    text = tmp / "text"
    text.mkdir(parents=True)
    tff_engine.TEXT_DIR = text

    live = text / "treasures.txt"

    def read():
        return live.read_text(encoding="utf-8")

    def entries():
        return tff_engine._entry_lines(read())

    V1 = ("# Treasures. One per line.\n"
          "#\n"
          "old key | Doesn't seem to fit anything around here.\n"
          "silver thimble | Just the size for a sparrow's hat.\n"
          "sea glass marble | Frosted green, smooth as a worry stone.\n")

    # --- first run: record, add nothing --------------------------------
    live.write_text(V1, encoding="utf-8")
    added = tff_engine.top_up_text_file(live, V1)
    check(added == [], "first run adds nothing (no baseline = no proof)",
          str(added))
    check(tff_engine.shipped_baseline_path(live).exists(),
          "...but it records what the game ships now")
    check(len(entries()) == 3, "...and leaves the file exactly as it was",
          str(len(entries())))

    # --- the game ships two more --------------------------------------
    V2 = V1 + ("jar of buttons | Sounds like rain when you tilt it.\n"
               "small horseshoe | A pony's, not a horse's.\n")
    added = tff_engine.top_up_text_file(live, V2)
    check(sorted(tff_engine.entry_key(a) for a in added)
          == ["jar of buttons", "small horseshoe"],
          "a later shipped addition arrives", str(added))
    _lines = read().splitlines()
    _note = next((i for i, ln in enumerate(_lines)
                  if ln.startswith("#") and "after this file" in ln), -1)
    check(_note >= 0
          and any("jar of buttons" in ln for ln in _lines[_note:]),
          "...under a comment saying where it came from", str(_lines[-4:]))
    check(len(entries()) == 5, "...and nothing else changed",
          str(len(entries())))
    check(tff_engine.top_up_text_file(live, V2) == [],
          "...and running again adds no duplicates")

    # --- the player deletes one, then the game ships more --------------
    kept = [ln for ln in read().splitlines()
            if not ln.startswith("jar of buttons")]
    live.write_text("\n".join(kept) + "\n", encoding="utf-8")
    V3 = V2 + "beeswax candle stub | Still smells faintly of honey.\n"
    added = tff_engine.top_up_text_file(live, V3)
    check([tff_engine.entry_key(a) for a in added] == ["beeswax candle stub"],
          "the new one arrives...", str(added))
    check(any(tff_engine.entry_key(e) == "beeswax candle stub"
              for e in entries())
          and not any(tff_engine.entry_key(e) == "jar of buttons"
                      for e in entries()),
          "...and the one they deleted does NOT creep back",
          str([e for e in entries() if "jar" in e]))

    # --- the player rewords one ---------------------------------------
    mine = "old key | It opens the shed at the bottom of my nan's garden."
    live.write_text(read().replace(
        "old key | Doesn't seem to fit anything around here.", mine),
        encoding="utf-8")
    V4 = V3 + "wind-up key | There's no clock near here, and it still turns.\n"
    tff_engine.top_up_text_file(live, V4)
    check(mine in read(), "a reworded entry keeps the player's wording")
    check(sum(1 for e in entries()
              if tff_engine.entry_key(e) == "old key") == 1,
          "...and isn't duplicated by the shipped version",
          str([e for e in entries() if tff_engine.entry_key(e) == "old key"]))

    # --- the other half of that rule: OUR wording, ours to fix ---------
    # Adding alone could never reach an entry a park already had, so a
    # description we shipped clumsily stayed clumsy forever. Same proof as the
    # reword above, read the other way round: still exactly as we shipped it
    # means untouched, means ours.
    _pos_before = [tff_engine.entry_key(e) for e in entries()]
    better = "silver thimble | Just the size for a sparrow's Sunday hat."
    V5 = V4.replace(
        "silver thimble | Just the size for a sparrow's hat.", better + "\n")
    tff_engine.top_up_text_file(live, V5)
    check(better in read(),
          "a line the player never touched follows the game's better wording")
    check(mine in read(),
          "...while the line they DID reword is still theirs")
    check([tff_engine.entry_key(e) for e in entries()] == _pos_before,
          "...and it changed in place: same entries, same order",
          str([tff_engine.entry_key(e) for e in entries()]))
    check(read().splitlines()[0].startswith("#"),
          "...with the file's own comments left alone")
    check(sum(1 for e in entries()
              if tff_engine.entry_key(e) == "silver thimble") == 1,
          "...and was not added a second time")
    check(tff_engine.top_up_text_file(live, V5) == []
          and better in read(),
          "...and a second run is a no-op")

    # A refresh must never resurrect something the player threw away.
    check(better in read() and not any(tff_engine.entry_key(e) == "jar of buttons"
                                       for e in entries()),
          "a deleted entry stays deleted through a refresh")

    # --- 'word = off' is an edit too -----------------------------------
    words = text / "park_words" / "actions.txt"
    words.parent.mkdir(parents=True, exist_ok=True)
    W1 = "# Park actions.\nwelcome = adopt\nexcavate = dig\n"
    words.write_text(W1, encoding="utf-8")
    tff_engine.top_up_text_file(words, W1)
    words.write_text(W1.replace("excavate = dig", "excavate = off"),
                     encoding="utf-8")
    W2 = W1 + "rummage = dig\n"
    added = tff_engine.top_up_text_file(words, W2)
    check([tff_engine.entry_key(a) for a in added] == ["rummage"],
          "a new word arrives in a park_words file", str(added))
    check("excavate = off" in words.read_text(encoding="utf-8")
          and "excavate = dig" not in words.read_text(encoding="utf-8"),
          "...and a word switched off with '= off' stays off")

    # --- the player's own lines are never touched ----------------------
    live.write_text(read() + "my own treasure | Mine, not the game's.\n",
                    encoding="utf-8")
    before = read()
    # V5, not V4: V5 is what the game ships now. Handing it the OLDER text
    # would be the game un-shipping a fix, and the refresh would rightly follow
    # it back down -- that is not "nothing new", it's a different shipped line.
    tff_engine.top_up_text_file(live, V5)
    check(read() == before, "a run with nothing new changes not one byte")
    check("my own treasure | Mine, not the game's." in read(),
          "...and the player's own entries survive every pass")

    # --- and the file still parses as a pool ---------------------------
    pool = tff_engine._read_named_lines(live, [])
    check(len(pool) == len(entries()) and all(p["name"] for p in pool),
          "the topped-up file still reads as a pool",
          "%d parsed / %d entries" % (len(pool), len(entries())))

    # --- end to end, through the real loader ---------------------------
    # The unit checks above call top_up_text_file directly. This one proves the
    # wiring: a park with its own user_data, a shipped addition in assets/, and
    # load_text_assets() carrying it across -- which is how it will actually
    # happen on a park that's been running for a year.
    e2e = pathlib.Path(tempfile.mkdtemp(prefix="tff_topup_e2e_"))
    atexit.register(shutil.rmtree, e2e, ignore_errors=True)
    a_text, a_types = e2e / "assets" / "text", e2e / "assets" / "types"
    u_text, u_types = e2e / "user_data" / "text", e2e / "user_data" / "types"
    shutil.copytree(ROOT / "assets" / "text", a_text)
    shutil.copytree(ROOT / "assets" / "types", a_types)
    shutil.copytree(a_text, u_text)
    shutil.copytree(a_types, u_types)
    tff_engine.USER_DATA_DIR = e2e / "user_data"
    tff_engine.ASSETS_TEXT_DIR = a_text
    tff_engine.ASSETS_TYPES_DIR = a_types
    tff_engine.TEXT_DIR = u_text
    tff_engine.TYPES_DIR = u_types
    tff_engine.SPECIES_DIR = u_types / "species"
    tff_engine.ROOM_TYPES_DIR = u_types / "room_types"
    tff_engine.load_types()

    tff_engine.load_text_assets()          # first run: records baselines only
    _cat_names = u_text / "species" / "cat" / "names_female.txt"
    _before_names = _cat_names.read_text(encoding="utf-8")
    _before_treas = (u_text / "treasures.txt").read_text(encoding="utf-8")

    tff_engine.load_text_assets()          # nothing new shipped
    check((u_text / "treasures.txt").read_text(encoding="utf-8")
          == _before_treas
          and _cat_names.read_text(encoding="utf-8") == _before_names,
          "a normal load changes no player file at all")

    # Now the game ships one more of each.
    for rel, line in ((["treasures.txt"], "brass compass | Still sure "
                       "which way north is."),
                      (["species", "cat", "names_female.txt"], "Bramblewick")):
        p = a_text.joinpath(*rel)
        p.write_text(p.read_text(encoding="utf-8") + line + "\n",
                     encoding="utf-8")
    tff_engine.load_text_assets()

    check("brass compass" in (u_text / "treasures.txt").read_text(
        encoding="utf-8"), "a newly shipped treasure reaches an old park")
    check("Bramblewick" in _cat_names.read_text(encoding="utf-8"),
          "a newly shipped species name reaches an old park too")
    check(any(t["name"] == "brass compass" for t in tff_engine.TREASURES),
          "...and it's live in the pool the same load, not next launch")
    check("Bramblewick" in (tff_engine.SPECIES_DATA["cat"]["name_pool_f"]),
          "...same for the species pool")

    # --- every word file gets its snapshot on the FIRST load -----------
    # The subtle one. If a file only records its baseline when some command
    # happens to read it, a file read on rare turns takes its snapshot months
    # late -- by then the shipped addition is already in it, gets recorded as
    # "always been there", and is never offered to anyone. So the snapshot has
    # to be taken for all of them at once, as content loads.
    import tff_play
    import tff_play_core
    pw_home = pathlib.Path(tempfile.mkdtemp(prefix="tff_topup_words_"))
    atexit.register(shutil.rmtree, pw_home, ignore_errors=True)
    pud = pw_home / "user_data"
    pud.mkdir()
    shutil.copytree(ROOT / "assets" / "text", pud / "text")
    shutil.copytree(ROOT / "assets" / "types", pud / "types")
    tff_engine.USER_DATA_DIR = pud
    tff_engine.TEXT_DIR = pud / "text"
    tff_engine.TYPES_DIR = pud / "types"
    tff_engine.SPECIES_DIR = pud / "types" / "species"
    tff_engine.ROOM_TYPES_DIR = pud / "types" / "room_types"
    tff_engine.ASSETS_TEXT_DIR = ROOT / "assets" / "text"
    tff_engine.ASSETS_TYPES_DIR = ROOT / "assets" / "types"
    tff_play_core._content_loaded = False
    tff_play._TOPPED_UP.clear()
    tff_play_core._ALIASES_PATH_OVERRIDE = pw_home / "aliases.json"
    tff_play.command(str(pw_home / "park.json"), "look", who="T")

    words_dir = pud / "text" / "park_words"
    base_dir = pud / "text" / tff_engine.SHIPPED_BASELINE_DIRNAME / "park_words"
    on_disk = sorted(words_dir.rglob("*.txt"))
    no_baseline = [f.name for f in on_disk
                   if not (base_dir / f.relative_to(words_dir)).exists()]
    check(len(on_disk) > 20, "the park seeded its word files",
          "%d files" % len(on_disk))
    check(not no_baseline,
          "every word file records its baseline on the first load, not when "
          "something happens to read it", str(no_baseline))

    print("\n" + "=" * 48)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s): {_failures}")
        return 1
    print("ALL CHECKS PASSED -- shipped additions reach old parks, "
          "and edits survive.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
