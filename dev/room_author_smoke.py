"""Headless test of "make a room" — inventing a new ROOM TYPE without wx.

Covers the feature the way a player / kin drives it from the text layer:
  - build_and_write_room_type() writes a room type whose JSON loads through the
    game's own loader AND adds itself to each housed species' compatible_room_types
    (the single source of truth for who lives where);
  - the multi-turn command() walkthrough ('make a new room' -> a few questions
    -> a real, buildable room type);
  - the creation-word mapper: 'make a room' / 'create a habitat' / a taught word
    all open the room wizard, while plain 'build aquatic' does NOT;
  - the auto-pair offer: finishing a new SPECIES offers a room, and 'yes' opens
    the room wizard pre-set to that species (so it gets a home of its own).

Runs against a throwaway user_data copied from assets/, so it NEVER touches the
real game data. Run from project root:  python dev/room_author_smoke.py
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


def _redirect_to_temp(tmp, tff_engine, tff_species_author, tff_room_author, tff_play):
    import tff_play_core
    user_data = tmp / "user_data"
    text_dir = user_data / "text"
    types_dir = user_data / "types"
    species_dir = types_dir / "species"
    room_types_dir = types_dir / "room_types"

    shutil.copytree(ROOT / "assets" / "types", types_dir)
    shutil.copytree(ROOT / "assets" / "text", text_dir)

    tff_engine.USER_DATA_DIR = user_data
    tff_engine.TEXT_DIR = text_dir
    tff_engine.TYPES_DIR = types_dir
    tff_engine.SPECIES_DIR = species_dir
    tff_engine.ROOM_TYPES_DIR = room_types_dir
    tff_engine.STATE_FILE = user_data / "state.json"
    # Both authors bound their dirs by value at import.
    tff_species_author.SPECIES_DIR = species_dir
    tff_species_author.TEXT_DIR = text_dir
    tff_room_author.SPECIES_DIR = species_dir
    tff_room_author.ROOM_TYPES_DIR = room_types_dir
    # Keep the game's learned vocabulary out of the real files too.
    tff_play_core._ALIASES_PATH_OVERRIDE = tmp / "aliases.json"
    tff_play_core._VOCAB_DIR_OVERRIDE = tmp / "park_words"

    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_play_core._content_loaded = True
    return species_dir, room_types_dir, str(user_data / "state.json")


def main():
    sys.path.insert(0, str(ROOT))
    # Never touch the real player's user_data -- see dev/_sandbox.py.
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine
    import tff_species_author
    import tff_room_author
    import tff_play
    import tff_play_core

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_room_"))
    try:
        species_dir, room_types_dir, state_file = _redirect_to_temp(
            tmp, tff_engine, tff_species_author, tff_room_author, tff_play)
        _run(tff_engine, tff_room_author, tff_play,
             species_dir, room_types_dir, state_file, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 48)
    if _failures:
        print(f"{len(_failures)} CHECK(S) FAILED.")
        sys.exit(1)
    print("ALL CHECKS PASSED -- a player can build a home for their own animals.")


def _run(tff_engine, author, tff_play, species_dir, room_types_dir, state_file, tmp):
    import json

    print("1) Direct writer, house an existing species:\n")
    rid, err = author.build_and_write_room_type(
        {"name": "Sky Nest", "species": "bird", "meters": "food, perch"})
    check(err is None and rid == "sky_nest",
          "build_and_write_room_type -> ('sky_nest', None)", f"{rid!r}, {err!r}")
    check((room_types_dir / "sky_nest.json").exists(),
          "sky_nest.json written to the room_types folder")
    check(rid in tff_engine.ROOM_TYPES,
          "sky_nest is loaded into ROOM_TYPES (buildable this session)")
    # The source of truth: bird's own compatible_room_types now includes it.
    bird = json.load(open(species_dir / "bird.json", encoding="utf-8"))
    check("sky_nest" in (bird.get("compatible_room_types") or []),
          "the housed species' compatible_room_types gained the new room",
          bird.get("compatible_room_types"))
    check(tff_engine.room_type_compatible_species("sky_nest") == ["bird"],
          "room_type_compatible_species reports the housed species",
          tff_engine.room_type_compatible_species("sky_nest"))
    spec = tff_engine.ROOM_TYPES["sky_nest"]
    check([m["key"] for m in spec.get("meters", [])] == ["food", "perch"],
          "friendly meter words became real meters", spec.get("meters"))

    # Dupe name is refused.
    _, err2 = author.build_and_write_room_type({"name": "Sky Nest"})
    check(err2 is not None and "already" in err2.lower(),
          "a duplicate room-type name is refused", err2)

    # Change a room AFTER it's made (update_room_type -- the edit-a-room core).
    rid3, err3 = author.update_room_type(
        "sky_nest", {"name": "Cloud Nest", "meters": "food, water, warmth", "default_slots": 8})
    check(err3 is None and rid3 == "sky_nest",
          "update_room_type -> ('sky_nest', None)", f"{rid3!r}, {err3!r}")
    spec2 = tff_engine.ROOM_TYPES["sky_nest"]
    check(spec2.get("name") == "Cloud Nest"
          and [m["key"] for m in spec2.get("meters", [])] == ["food", "water", "warmth"]
          and spec2.get("default_slots") == 8,
          "an existing room's name, meters & slots are all changeable",
          f"name={spec2.get('name')} slots={spec2.get('default_slots')}")
    _, err4 = author.update_room_type("nope_room", {"name": "X"})
    check(err4 is not None and "no room" in err4.lower(),
          "update_room_type on an unknown room fails kindly", err4)

    print("\n2) The make-a-room walkthrough:\n")

    def do(cmd):
        return tff_play.command(state_file, cmd)

    r = do("make a new room")
    check("called" in r.lower(),
          "'make a new room' -> asks the room's name", r[:70])
    r = do("Grotto")
    check("live here" in r.lower() or "animals" in r.lower(),
          "name answered -> asks which animals live here", r[:70])
    do("fish, snail")
    r = do("that's all")
    check("look after" in r.lower() or "food" in r.lower(),
          "species answered -> asks what you look after", r[:70])
    do("food, water")
    r = do("that's all")
    check("build" in r.lower() and ("moss" in r.lower() or "skip" in r.lower()),
          "meters answered -> asks what it takes to build one", r[:90])
    # The walkthrough gained this fourth question when it turned out there was
    # no way, at creation OR afterwards, to choose what a room you invented
    # costs -- the old window's "Build recipe" box went with the window.
    do("moss 5, dewdrop 4")
    r = do("that's all")
    check("build grotto" in r.lower() or "you can build" in r.lower(),
          "recipe answered -> the room type is finished", r[:90])
    check("grotto" in tff_engine.ROOM_TYPES,
          "the walked-through room type loaded into ROOM_TYPES")
    check(set(tff_engine.room_type_compatible_species("grotto")) == {"fish", "snail"},
          "both named species now live in the grotto",
          tff_engine.room_type_compatible_species("grotto"))

    print("\n3) The creation-word mapper + guardrail:\n")

    # Plain build must NOT open the wizard.
    r = do("build aquatic")
    check(bool(r.strip()) and "what's it called" not in r.lower(),
          "'build aquatic' stays plain building, not the wizard", r[:60])

    r = do("create a habitat")
    check("what's it called" in r.lower() or "called" in r.lower(),
          "'create a habitat' opens the room wizard", r[:60])
    do("cancel")

    # A taught creation word ('pond = room') works next turn.
    create_file = tmp / "park_words" / "create.txt"
    tff_play._load_create_words()  # seed the file
    create_file.write_text(create_file.read_text(encoding="utf-8") + "\npond = room\n",
                           encoding="utf-8")
    r = do("make a pond")
    check("what's it called" in r.lower() or "called" in r.lower(),
          "a taught word ('pond = room') opens the room wizard", r[:60])
    do("cancel")

    print("\n4) Auto-pair: a new species offers a room of its own:\n")

    do("make a new critter")
    # The walkthrough asks all 25 of a critter's settings (24 since
    # 2026-08-09, plus what else they need looking after since 08-19),
    # grouped by idea; only the two this test cares about (where they live, and
    # a big litter to fill a room) get real answers.
    do("Glimmer / Glimmers")   # name
    do("you pick")             # what they are (species write-up)
    do("silver, gold")         # colours
    do("that's all")
    do("you pick")             # description
    do("you pick")             # names
    do("you pick")             # how names are made
    do("you pick")             # boy/girl words
    do("fast")                 # growth pace
    do("you pick")             # the stages of their life
    do("the water")            # where they live
    do("that's all")
    do("you pick")             # care action
    do("nothing")              # anything else they need looking after
    do("you pick")             # how much care they use
    do("3 to 20")              # litter size
    do("you pick")             # babies word
    do("you pick")             # expecting for
    do("you pick")             # rest between litters
    do("you pick")             # twins
    do("you pick")             # affection bonus
    do("you pick")             # good-care bonus
    do("you pick")             # reactions
    do("none")                 # disabilities
    do("you pick")             # how often
    r = do("you pick")         # how much family raises it -> species finished
    check("room of their own" in r.lower() or "yes / no" in r.lower(),
          "finishing a species offers to make it a room", r[:100])
    r = do("yes")
    check("glimmer" in r.lower() and "called" in r.lower(),
          "'yes' opens the room wizard pre-set to the new species", r[:90])
    do("Glimmer Pool")
    do("you pick")      # species was preset, so meters comes next
    r = do("skip")      # ...then what it takes to build
    check("build glimmer pool" in r.lower(),
          "the auto-paired room finishes and is buildable", r[:90])
    check("glimmer_pool" in
          (tff_engine.SPECIES_DATA["glimmer"]["spec"].get("compatible_room_types") or []),
          "the new species now lives in its own new room",
          tff_engine.SPECIES_DATA["glimmer"]["spec"].get("compatible_room_types"))

    # Declining is graceful too.
    do("make a new critter")
    answers = ["Nubbin / Nubbins", "you pick", "brown", "that's all", "you pick",   # who
               "you pick", "you pick", "you pick",                    # names, style, sexes
               "normal", "you pick",                                  # growing up
               "indoors", "that's all", "you pick", "nothing", "you pick",          # home, care, needs, appetite
               "1 to 2", "you pick", "you pick", "you pick",          # babies
               "you pick", "you pick", "you pick",
               "you pick", "none", "you pick", "you pick"]            # themselves
    for a in answers:
        do(a)
    r = do("no")
    check("adopt nubbin" in r.lower() or "no problem" in r.lower(),
          "declining the room offer bows out gracefully", r[:90])


if __name__ == "__main__":
    main()
