"""Headless test of "describe a critter" — making a new species without wx.

Covers the whole feature the way an AI kin drives it:
  - build_and_write_species() with minimal answers writes a species whose
    files load through the game's own loader and are shape-identical to a
    hand-shipped (human-made) species;
  - the multi-turn command() walkthrough ('let's make a critter' -> a few
    questions -> a real, adoptable species);
  - the one-shot seed ('invent an axolotl' names it up front);
  - 'cancel' abandons cleanly.

Runs against a throwaway user_data copied from assets/, so it NEVER touches
the real game data. Run from project root:  python dev/species_author_smoke.py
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


def _redirect_to_temp(tmp, tff_engine, tff_species_author, tff_play):
    import tff_play_core
    """Point every data path at a fresh temp user_data seeded from assets/, so
    the test writes species into the temp tree, not the real game."""
    user_data = tmp / "user_data"
    text_dir = user_data / "text"
    types_dir = user_data / "types"
    species_dir = types_dir / "species"
    room_types_dir = types_dir / "room_types"

    # Seed from the factory-reset assets so the loader has real species +
    # room types + text pools to work with.
    shutil.copytree(ROOT / "assets" / "types", types_dir)
    shutil.copytree(ROOT / "assets" / "text", text_dir)

    for mod in (tff_engine,):
        mod.USER_DATA_DIR = user_data
        mod.TEXT_DIR = text_dir
        mod.TYPES_DIR = types_dir
        mod.SPECIES_DIR = species_dir
        mod.ROOM_TYPES_DIR = room_types_dir
        mod.STATE_FILE = user_data / "state.json"
    # tff_species_author bound SPECIES_DIR / TEXT_DIR by value at import.
    tff_species_author.SPECIES_DIR = species_dir
    tff_species_author.TEXT_DIR = text_dir
    # Keep the game's learned-vocabulary file out of the real one too.
    tff_play_core._ALIASES_PATH_OVERRIDE = tmp / "aliases.json"

    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_play_core._content_loaded = True
    return species_dir, text_dir, user_data / "state.json"


def main():
    sys.path.insert(0, str(ROOT))
    # Never touch the real player's user_data -- see dev/_sandbox.py.
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine
    import tff_species_author
    import tff_play
    import tff_play_core

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_species_"))
    try:
        species_dir, text_dir, state_file = _redirect_to_temp(
            tmp, tff_engine, tff_species_author, tff_play)
        _run(tff_engine, tff_species_author, tff_play,
             species_dir, text_dir, str(state_file))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 48)
    if _failures:
        print(f"{len(_failures)} CHECK(S) FAILED.")
        sys.exit(1)
    print("ALL CHECKS PASSED -- a kin can describe a critter into being.")


def _run(tff_engine, author, tff_play, species_dir, text_dir, state_file):
    import json
    import re

    print("1) Direct writer, minimal answers:\n")
    sid, err = author.build_and_write_species({"name": "Owl"})
    check(err is None and sid == "owl",
          "build_and_write_species({name: Owl}) -> ('owl', None)",
          f"{sid!r}, {err!r}")

    owl_json = species_dir / "owl.json"
    check(owl_json.exists(), "owl.json written to the species folder")

    # It loads through the game's own loader and is now in SPECIES_DATA.
    check("owl" in tff_engine.SPECIES_DATA,
          "owl is loaded into SPECIES_DATA (adoptable this session)")

    # Shape-identity: a brand-new species has exactly the fields the human
    # dialog gives a brand-new species — the shared NEW_SPECIES_DEFAULTS plus
    # the per-species identity fields. (breed_cooldown_seconds is deliberately
    # absent on a fresh species — absent means "inherit the global default",
    # exactly what the dialog does; hand-shipped species like cat.json fill it
    # in, but a new one from either path does not.)
    with open(owl_json, encoding="utf-8") as f:
        owl_spec = json.load(f)
    expected_keys = set(author.NEW_SPECIES_DEFAULTS) | {
        "id", "name", "name_plural", "text_directory", "compatible_room_types",
    }
    check(set(owl_spec) == expected_keys,
          "owl.json's fields exactly match a fresh human-made species' shape",
          f"diff: {sorted(set(owl_spec) ^ expected_keys)}")

    # Name style is settable in the text path now -- the one thing only the wx
    # editor could do before. A plain new critter defaults to whole names.
    check(owl_spec.get("name_generation") == "pool",
          "a text-made critter defaults to whole names ('pool'), not mash-ups",
          owl_spec.get("name_generation"))
    author.build_and_write_species({"name": "Robin", "name_generation": "markov"})
    robin = json.load(open(species_dir / "robin.json", encoding="utf-8"))
    check(robin.get("name_generation") == "markov",
          "name_generation: 'markov' is honored when you ask for it",
          robin.get("name_generation"))
    author.build_and_write_species({"name": "Finch", "name_generation": "wobble"})
    finch = json.load(open(species_dir / "finch.json", encoding="utf-8"))
    check(finch.get("name_generation") == "pool",
          "a junk name style falls back to the friendly whole-names default",
          finch.get("name_generation"))

    # update_species: change one thing on an existing critter, leave the rest.
    author.build_and_write_species({
        "name": "Wren", "colors": "brown, buff",
        "descriptions": "a tiny loud bird", "min_babies": 2, "max_babies": 4})
    desc_before = list(tff_engine.SPECIES_DATA["wren"].get("descriptions") or [])
    ok, err = author.update_species("wren", {"colors": "russet, cocoa, straw"})
    wren = tff_engine.SPECIES_DATA["wren"]
    check(ok == "wren" and err is None
          and list(wren.get("colors") or []) == ["russet", "cocoa", "straw"],
          "update_species changes the colour pool", f"{ok!r},{err!r}")
    check(list(wren.get("descriptions") or []) == desc_before,
          "update_species leaves the fields you didn't touch alone")
    _, e2 = author.update_species("wren", {"min_babies": 9, "max_babies": 2})
    check(e2 and "biggest" in e2.lower(),
          "update_species refuses a backwards litter range", e2)
    _, e3 = author.update_species("nonesuch", {"colors": "x"})
    check(e3 and "no critter" in e3.lower(),
          "update_species on an unknown critter fails kindly", e3)

    # Text pools exist and the required ones are non-empty (empty name/colour
    # pools break creature generation at runtime).
    owl_text = text_dir / "species" / "owl"
    for fname in ("names_female.txt", "names_male.txt", "colors.txt",
                  "descriptions.txt", "pet_responses.txt"):
        path = owl_text / fname
        body = [ln for ln in (path.read_text(encoding="utf-8").splitlines()
                              if path.exists() else [])
                if ln.strip() and not ln.strip().startswith("#")]
        check(bool(body), f"owl {fname} exists and is non-empty")

    print("\n2) The multi-turn walkthrough (as a kin would type it):\n")

    def do(cmd):
        return tff_play.command(state_file, cmd)

    r = do("let's make a new critter")
    check("what's it called" in r.lower() or "called" in r.lower(),
          "'let's make a new critter' -> asks the name", r[:70])

    r = do("Sparrowling / Sparrowlings")
    check("what they are" in r.lower() or "look the animal up" in r.lower()
          or "what they ARE" in r,
          "name answered -> asks what the species IS", r[:70])

    # The species-level write-up: MUD-style prose describing the KIND, kept
    # verbatim. Distinct from the per-individual descriptions pool below.
    r = do("A palm-sized bird, all speckled brown, quick as a thrown stone.")
    check("colour" in r.lower() or "color" in r.lower(),
          "name answered -> asks colours", r[:70])

    do("brown, grey, and white")
    r = do("that's all")
    check("like" in r.lower() or "profile" in r.lower(),
          "colours answered -> asks for a description", r[:70])

    # The order changed on 2026-08-09 when the walkthrough went from asking 12
    # of a critter's 24 settings to asking all of them, grouped by idea: who
    # they are, then where they live, then growing up, then babies. 'you pick'
    # takes the default on the ones this test isn't about --
    # species_questions_smoke walks every one of them with a real answer.
    r = do("quick and bright-eyed, always watching")
    check("another one" in r, "description answered -> asks for another", r[:70])
    r = do("that's all")
    check("name" in r.lower(),
          "description answered -> asks for a couple of names", r[:70])

    do("Chirp, Pip, Sky")
    r = do("that's all")
    check("whole names" in r.lower() or "blend" in r.lower(),
          "names answered -> asks how names are made", r[:70])

    r = do("you pick")
    check("sexes" in r.lower() or "female first" in r.lower(),
          "name style answered -> asks the boy/girl words", r[:70])

    r = do("you pick")
    check("grow up" in r.lower(),
          "sex words answered -> asks how fast they grow up", r[:70])
    r = do("fast")
    check("stages of their life" in r.lower(),
          "pace answered -> asks for the stages of their life", r[:70])
    r = do("you pick")
    check("live" in r.lower(),
          "the stages answered -> asks where they live", r[:70])

    do("an aviary")
    r = do("that's all")
    check("care for them" in r.lower() or "pet them" in r.lower(),
          "home answered -> asks how you care for them", r[:70])

    r = do("greet")
    check("need anything else" in r.lower(),
          "care verb answered -> asks what ELSE needs doing for them", r[:70])

    # Needs, added 2026-08-19: petting first, then everything else a species
    # declares it needs looking after. 'nothing' is a real answer and the one
    # a person answering quickly will give, so it is the one worth walking.
    r = do("nothing")
    check("care do they use" in r.lower() or "appetite" in r.lower(),
          "needs answered -> asks how much care they use", r[:70])

    r = do("you pick")
    check("how many" in r.lower(),
          "appetite answered -> asks litter size", r[:70])

    r = do("2 to 3")
    check("call their babies" in r.lower() or "clutch" in r.lower(),
          "litter size answered -> asks what the babies are called", r[:70])

    r = do("a clutch")
    check("expecting" in r.lower() or "litter arrives" in r.lower(),
          "babies-word answered -> asks how long they're expecting", r[:90])

    for _ in range(5):   # gestation, rest between litters, twins, both bonuses
        r = do("you pick")
    check("hello" in r.lower() or "reaction" in r.lower() or "do they do" in r.lower(),
          "the baby questions answered -> asks what they do when greeted", r[:90])

    # Reactions + disabilities: the wx editor could always set these, the text
    # walkthrough could not, so a text-only player (or a kin, which has no
    # other way in) got a critter it could never finish. Both are asked now.
    r = do("*chirps and hops closer*")
    check("another one" in r, "a hello -> asks for another", r[:90])
    r = do("that's all")
    check("born with" in r.lower() or "disabilit" in r.lower()
          or "different" in r.lower(),
          "reactions answered -> asks about disabilities", r[:90])

    r = do("a wing that doesn't fold right, so it rests open")
    check("another" in r.lower(), "one disability -> asks if there's another", r[:90])
    r = do("that's all")
    check("how often" in r.lower(),
          "disabilities answered -> asks how often that happens", r[:90])

    r = do("you pick")
    check("same family" in r.lower(),
          "how often answered -> asks how much family raises it", r[:90])

    r = do("you pick")
    check("live in your park" in r.lower() or "done" in r.lower(),
          "the last question answered -> species is finished", r[:90])

    # The finished species is real and adoptable.
    check("sparrowling" in tff_engine.SPECIES_DATA,
          "the walked-through species loaded into SPECIES_DATA")
    spec = tff_engine.SPECIES_DATA["sparrowling"]["spec"]
    check(spec.get("compatible_room_types") == ["aviary"],
          "'an aviary' mapped to the aviary room type",
          spec.get("compatible_room_types"))
    check(spec.get("min_babies") == 2 and spec.get("max_babies") == 3,
          "'2 to 3' set the litter size", (spec.get("min_babies"), spec.get("max_babies")))
    check(spec.get("care_action_label") == "Greet",
          "'greet' set the care action label", spec.get("care_action_label"))
    check(spec.get("litter_label") == "clutch"
          and spec.get("litter_label_plural") == "clutches",
          "'a clutch' set the babies word + plural",
          (spec.get("litter_label"), spec.get("litter_label_plural")))
    # The description pool got the profile line.
    sp_text = text_dir / "species" / "sparrowling" / "descriptions.txt"
    desc_body = [ln for ln in (sp_text.read_text(encoding="utf-8").splitlines()
                               if sp_text.exists() else [])
                 if ln.strip() and not ln.strip().startswith("#")]
    check(any("bright-eyed" in ln for ln in desc_body),
          "the description answer landed in the descriptions pool", desc_body)
    # 'fast' pace should have shortened maturity vs the normal-pace default.
    check(0 < spec["stages"][0]["seconds"] < 14400,
          "'fast' growth shortened time-to-mature", spec["stages"])

    # --- Parity: what the wx editor can set, the walkthrough can set too ---
    def _pool(fname):
        f = text_dir / "species" / "sparrowling" / fname
        return [ln for ln in (f.read_text(encoding="utf-8").splitlines()
                              if f.exists() else [])
                if ln.strip() and not ln.strip().startswith("#")]

    check(any("hops closer" in ln for ln in _pool("pet_responses.txt")),
          "the reactions answer landed in the pet_responses pool",
          _pool("pet_responses.txt"))
    dis = _pool("disabilities.txt")
    check(dis == ["a wing that doesn't fold right, so it rests open"],
          "the disability landed whole, comma and all", dis)
    # A disabilities list with chance 0.0 is a text file nobody ever reads:
    # listing any must switch the roll on, or the answer is decorative.
    check(spec.get("disability_chance", 0) > 0,
          "listing disabilities gave them a real chance of occurring",
          spec.get("disability_chance"))

    # Adoption is space-first now: prepare a home, then welcome them in.
    # Grant materials and build the aviary the sparrowling needs, then adopt.
    st = tff_engine.load_state()
    inv = st.setdefault(
        "inventory",
        {"common": {}, "uncommon": {}, "objects": {}, "treasures": {}})
    for nm in tff_engine.ITEMS_COMMON:
        inv["common"][nm] = 999
    for nm in tff_engine.ITEMS_UNCOMMON:
        inv["uncommon"][nm] = 999
    inv["treasures"]["sea glass marble"] = {
        "count": 5, "description": "for builds that need a treasure"}
    tff_engine.save_state(st)
    do("build aviary")
    r = do("adopt sparrowling")
    check("sparrowling" in r.lower() and "welcom" in r.lower(),
          "a pair of the new species can be welcomed into a prepared room",
          r[:90])

    print("\n3) One-shot seed + cancel:\n")

    r = do("invent an axolotl")
    check("axolotl" in r.lower() and "what they are" in r.lower(),
          "'invent an axolotl' names it up front and asks the next thing", r[:80])
    # It asked for colours and filed them as what the animal is.
    r = do("a pink one with frills")
    check("colours" in r.lower(), "...and hears the answer as that", r[:80])
    r = do("cancel")
    check("put the axolotl aside" in r and "discard axolotl" in r,
          "'cancel' leaves the in-progress species, and keeps it", r[:70])
    check("Thrown away" in do("discard axolotl"), "'discard' drops it")
    check("cat" in tff_engine.SPECIES_DATA
          and "axolotl" not in tff_engine.SPECIES_DATA,
          "the cancelled axolotl was never written -- and the real species "
          "are still loaded, so this isn't an empty library")

    # After cancelling, ordinary play still works (session fully cleared).
    r = do("look")
    check("park" in r.lower() or "room" in r.lower() or "village" in r.lower(),
          "ordinary commands resume after a cancel", r[:60])

    print("\n4) The walkthrough questions are player-editable text:\n")
    # Reword the name question in announcements.txt and confirm the walkthrough
    # picks it up on reload -- the questions live in the editable text layer now,
    # not hard-coded, so a non-coder owns that wording too.
    ann = text_dir / "announcements.txt"
    ann.write_text("make_species_ask_name: What shall we call the wee "
                   "beastie?\n", encoding="utf-8")
    do("reload")
    r = do("make a new critter")
    check("wee beastie" in r.lower(),
          "a reworded question in announcements.txt takes effect", r[:70])
    do("cancel")

    print("\n5) Several entries at once, from a console that takes one line:\n")
    # The console hands the game ONE line, so newlines aren't available for
    # separating a pool's entries -- and commas can't do it either, because a
    # pet response is a sentence with commas IN it. The keeper reached for ';' and
    # the whole lot went in as a single entry.
    import tff_species_author as A
    got = A._as_lines("purrs softly; brushes your face, and chimes; sings a note")
    check(got == ["purrs softly", "brushes your face, and chimes", "sings a note"],
          "';' separates entries and leaves commas inside them alone", str(got))
    check(A._as_lines("brown, white, grey") == ["brown", "white", "grey"],
          "...and a plain comma list still works")
    check(A._as_lines("a\nb") == ["a", "b"], "...and so do real newlines")

    # A comma only separates things in a pool of NAMES or COLOURS. Inside a
    # SENTENCE it's punctuation, and splitting on it leaves two wrong entries
    # where there was one right one. The keeper: "I'm sad commas don't get
    # registered, that's a problem."
    prose = A._as_lines("small, quick to dart at the approach of daylight",
                        prose=True)
    check(prose == ["small, quick to dart at the approach of daylight"],
          "a comma inside a description stays put", str(prose))
    check(A._as_lines("brushes your face, and chimes; sings a note", prose=True)
          == ["brushes your face, and chimes", "sings a note"],
          "...and ';' still separates prose entries around it")
    check(A._as_lines("brown, white, grey") == ["brown", "white", "grey"],
          "...while a colour list still splits on commas")

    print("\n6) Answering a question with the word it suggested:\n")
    # "How do you care for them -- do you PET them, feed them, greet them,
    # tend them? One word." Every answer it names is a verb, and a bare verb
    # was read as leaving the walkthrough: "Nothing was saved or changed."
    # A kin lost a whole species to it twice, having answered the question
    # exactly as asked.
    for word in ("pet", "feed", "greet", "tend"):
        do("cancel")
        do("discard stellar-owl")
        do("make a new critter")
        do("stellar-owl / stellar-owls")
        do("a small owl made of starlight")
        do("nebula blue, comet white")
        do("that's all")
        do("stardust trails; nebula eyes")
        do("that's all")
        do("Vega, Lyra")          # names
        do("that's all")
        do("you pick")            # how names are made
        do("you pick")            # boy/girl words
        do("you pick")            # how fast they grow
        do("you pick")            # the stages of their life
        do("aviary")
        do("that's all")
        r = do(word)
        check(bool(r.strip()) and "nothing was saved" not in r.lower(),
              "answering the care question with '%s' doesn't throw it away" % word,
              r[:70])
        # The question AFTER the care verb is now "what else needs doing",
        # so that is what moving on looks like. What is being tested here is
        # unchanged: a bare verb answer isn't read as walking out.
        check("need anything else" in r.lower(),
              "...it's taken as the answer and moves on", r[:70])
        do("cancel")

    # The explicit ways out still work at that same question.
    do("discard stellar-owl")
    do("make a new critter")
    do("stellar-owl")
    do("a small owl")
    do("nebula blue")
    do("stardust trails")
    do("aviary")
    r = do("cancel")
    check("put the stellar-owl aside" in r,
          "...and 'cancel' still leaves, at that very question", r[:70])

    # And the name placeholder is forgiving. The files say {name}; square
    # brackets are what a person writing a fill-in-the-blank by hand reaches
    # for, and a whole set of star responses written as "[name] pulses" would
    # otherwise have printed those five characters at their forever.
    import tff_engine as _E
    def _filled(line):
        return _E._accept_any_placeholder_brackets(line).format(name="Wisp")
    check(_filled("{name} purrs") == "Wisp purrs", "{name} is filled in")
    check(_filled("[name] pulses") == "Wisp pulses",
          "...and so is [name], which is what a person actually writes")


if __name__ == "__main__":
    main()
