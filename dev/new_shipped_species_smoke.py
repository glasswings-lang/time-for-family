"""A species the game starts shipping reaches a park that already exists.

`ensure_user_data_dir` fills in whole missing subtrees and stops there. A park
that has been played already HAS a `user_data/types/species` folder, so the
copy skipped it and never looked inside — and a species added to `assets/`
reached nobody. Not its spec, not its names, not the animal at all. The only
way in was somebody copying files by hand, which is not a thing you can ask of
the person the game is for.

The keeper asked for the obvious version: take whatever is in the folder. The
obvious version needs one thing added to it, and it is the whole of the risk
here — **deleting a species removes it from `user_data`**, so a pass that
copies anything missing would put it back on the next launch, and the next,
and the next. A park is allowed to not want rabbits.

So this keeps a record of every id it has ever handed over. In the record and
absent from the park = you deleted it, and it stays deleted. In neither =
genuinely new, and it arrives.

**The cautious first run is load-bearing**, exactly as it is for
`announcements_baseline.txt` and the text top-up: with no record yet, a
species you deleted and a species you never had look identical, so the first
pass writes the record and hands over nothing. That makes this strictly better
than what came before and never worse — a park missing something today goes on
missing it, and everything shipped from now on arrives by itself.

What's pinned:

- a newly shipped species arrives complete — spec, names, description AND its
  needs.txt — so it isn't an animal with no words
- a species you deleted does NOT come back, across repeated launches
- ...and a new one still arrives in that same park, so the memory is a
  scalpel and not an off switch
- the first run hands over nothing, and records what it saw
- nothing you already have is ever overwritten
- room types get the same treatment

Run from project root:   python dev/new_shipped_species_smoke.py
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


MOTH = {"id": "moth", "name": "Moth", "name_plural": "Moths",
        "description": "Soft and dusty, drawn to any light left on.",
        "sex_label_female": "female", "sex_label_male": "male",
        "sex_short_female": "F", "sex_short_male": "M",
        "compatible_room_types": ["indoor"], "starter_pairs": 1,
        "text_directory": "moth", "care_action_label": "Watch"}


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine as E

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_newspecies_"))
    box = tmp / "assets"                 # a shipped tree we can add to
    shutil.copytree(ROOT / "assets" / "types", box / "types")
    shutil.copytree(ROOT / "assets" / "text", box / "text")
    ud = tmp / "user_data"
    E.ASSETS_TYPES_DIR = box / "types"
    E.ASSETS_TEXT_DIR = box / "text"
    E.USER_DATA_DIR = ud
    E.TEXT_DIR = ud / "text"
    E.TYPES_DIR = ud / "types"
    E.SPECIES_DIR = ud / "types" / "species"
    E.ROOM_TYPES_DIR = ud / "types" / "room_types"

    def launch():
        E.ensure_user_data_dir()
        E.load_types()
        E.load_text_assets()

    def ship_moth():
        (box / "types" / "species" / "moth.json").write_text(
            json.dumps(MOTH), encoding="utf-8")
        md = box / "text" / "species" / "moth"
        md.mkdir(parents=True, exist_ok=True)
        (md / "names_female.txt").write_text("Dusk\nEmber\nVesper\n",
                                             encoding="utf-8")
        (md / "names_male.txt").write_text("Ash\nTallow\n", encoding="utf-8")
        (md / "descriptions.txt").write_text("Wings like folded paper.\n",
                                             encoding="utf-8")
        (md / "needs.txt").write_text(
            "Lamplight\nyou say: leave a light for\nruns out after: 2 days\n",
            encoding="utf-8")

    launch()                             # a park, made from today's box
    before = set(E.SPECIES_DATA)
    check(len(before) >= 5, "a park exists, with the shipped species in it",
          len(before))

    print("the first pass hands over nothing, and writes down what it saw")
    # Read defensively: on the code this was written against there is no
    # record at all, and a smoke that dies on its own setup reports one crash
    # where it should report every check failing (rule 1).
    try:
        rec = json.loads(
            (ud / "_shipped_content.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        rec = {}
        print("    (no record written: %s)" % exc.__class__.__name__)
    check(sorted(rec.get("species") or []) == sorted(before),
          "the record names every species this park already had", rec.get("species"))

    print("\na species the game starts shipping arrives, complete")
    ship_moth()
    launch()
    check("moth" in E.SPECIES_DATA, "the animal is in the park")
    got = E.SPECIES_DATA.get("moth", {})
    check(got.get("name_pool_f") == ["Dusk", "Ember", "Vesper"],
          "with the names it was given -- an animal that arrives nameless "
          "reads exactly like a broken install", got.get("name_pool_f"))
    check((got.get("spec") or {}).get("description", "").startswith("Soft and"),
          "and its write-up, so 'look moth' says something")
    # declared_needs, not species_needs: the subject here is whether the FILE
    # arrived with the species. species_needs also carries petting, which is
    # synthesised from the species JSON and would be present whether or not
    # the needs.txt ever shipped -- so asking the broad question would pass
    # this check on a species whose file never came at all.
    check([n["label"] for n in E.declared_needs("moth")] == ["Lamplight"],
          "and its needs.txt came too",
          [n["label"] for n in E.declared_needs("moth")])

    print("\na species you deleted stays deleted")
    (ud / "types" / "species" / "rabbit.json").unlink()
    shutil.rmtree(ud / "text" / "species" / "rabbit")
    for _ in range(3):
        launch()
    check("rabbit" not in E.SPECIES_DATA and "cat" in E.SPECIES_DATA,
          "three launches later, rabbits have not climbed back in -- and the "
          "park still has its other species, so this isn't a park that failed "
          "to load")
    # Paired: without this, a pass that had simply stopped working would look
    # identical to one that correctly remembers.
    check("moth" in E.SPECIES_DATA,
          "...while the moth is still there, so the memory is a scalpel and "
          "not an off switch")

    print("\nand a NEW one still arrives in that same park")
    (box / "types" / "species" / "beetle.json").write_text(
        json.dumps(dict(MOTH, id="beetle", name="Beetle",
                        name_plural="Beetles", text_directory="beetle")),
        encoding="utf-8")
    launch()
    check("beetle" in E.SPECIES_DATA and "rabbit" not in E.SPECIES_DATA,
          "the beetle lands and the rabbits stay gone")

    print("\nnothing you already have is overwritten")
    yours = ud / "text" / "species" / "cat" / "names_female.txt"
    yours.write_text("Mine\nOnlyMine\n", encoding="utf-8")
    launch()
    check(yours.read_text(encoding="utf-8") == "Mine\nOnlyMine\n",
          "a file you wrote is left exactly as you wrote it",
          yours.read_text(encoding="utf-8")[:40])

    print("\nroom types get the same treatment")
    (box / "types" / "room_types" / "burrow.json").write_text(json.dumps(
        {"id": "burrow", "name": "Burrow", "description": "Dug in deep.",
         "meters": [{"key": "bedding", "label": "Bedding",
                     "verb_present": "Freshen", "verb_past": "Freshened",
                     "low_word": "flat", "empty_word": "bare",
                     "full_word": "deep", "decay_seconds": 86400}],
         "build_recipe": {"stick": 2}, "default_slots": 4}), encoding="utf-8")
    launch()
    check("burrow" in E.ROOM_TYPES, "a newly shipped room type arrives too",
          sorted(E.ROOM_TYPES))

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All new-shipped-content checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
