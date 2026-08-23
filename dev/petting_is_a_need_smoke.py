"""Petting is a need like any other -- the gate step of the needs work.

Step 2 of the "Suggested order" in docs/design/needs-actions-and-lookup-tables.md,
and the one that document calls "the part that decides whether the work
succeeded". Steps 1, 3, 4 and 5 all shipped; this one did not, so the park has
carried TWO care systems side by side: needs, which live in a file anyone can
edit, and petting, which was two constants in Python --

    _PET_AFFECTION = 0.18
    _MASS_CARE_AFFECTION = 0.10

That split is why `care` still forks three ways (`affection` / `meters` /
`both`) at twenty-odd branches, and why somebody opening a species looking for
"how do I change petting" found every other need listed and not that one.

What is being pinned here:

**Petting is IN the list.** `species_needs` names `affection` first, for every
species, ahead of whatever the file declares. First because a person scanning
for it should not have to reach the end, and because the format is only honest
if the oldest need in the game is expressed in it.

**In the species' own word.** `verb_present` comes from `care_action_label`,
which is already in every species JSON and already varies -- cats are Petted,
snails are Misted, birds are Visited, mosslings are Tended. That field is the
answer to "where do I change it", and it is findable today without this smoke
passing.

**Read and written THROUGH to `cat["affection"]`.** The spec is explicit that
purity costs more than it is worth here: affection is read by the breeding
gate, the mood words, the beloved threshold and the litter bonus, so the value
stays exactly where it is on disk and the needs layer reads through to it. The
consequence is the check that matters most below -- **a park saved before this
change pets identically after it, with no migration pass.**

**It decays ONCE.** Affection had two hand-written decay loops, one in
`apply_elapsed_time` and a mirror in the server's `tick_world`. Needs decay
through a single shared function called from both. Folding affection in
deletes the mirror -- so this also checks the two clocks agree about affection,
the way dev/needs_decay_smoke.py already does for a declared need. Two copies
of a decay loop have drifted before; that is why meter_draw_smoke exists.

Every check below pairs its absence with a positive from the same call, per
CLAUDE.md rule 4 -- "not double-decayed" is equally true of a park where
nothing decayed at all, so each one proves the other half moved.

Run from project root:   python dev/petting_is_a_need_smoke.py
Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile
import time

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
    import tff_server as S

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_petting_need_"))
    ud = tmp / "user_data"
    td, ty = ud / "text", ud / "types"
    shutil.copytree(ROOT / "assets" / "types", ty)
    shutil.copytree(ROOT / "assets" / "text", td)
    E.USER_DATA_DIR = ud
    E.TEXT_DIR = td
    E.TYPES_DIR = ty
    E.SPECIES_DIR = ty / "species"
    E.ROOM_TYPES_DIR = ty / "room_types"
    E.STATE_FILE = tmp / "park.json"
    E.load_types()
    E.load_text_assets()
    E.load_announcements(td)

    # A cat with one ordinary draining need beside petting, so every check
    # below has a non-affection control sitting on the same creature.
    d = td / "species" / "cat"
    d.mkdir(parents=True, exist_ok=True)
    (d / "needs.txt").write_text(
        "Grooming\nyou say: brush\nruns out after: 10 hours\n", encoding="utf-8")
    E._NEEDS_CACHE.pop("cat", None)

    def park(affection=0.5, species="cat"):
        return {"rooms": [{"id": "r1", "name": "the parlour", "type": "indoor",
                           "slots": 4, "meters": {}, "meter_last_refilled": {},
                           "creatures": [{"id": "c1", "name": "Tess",
                                          "species": species, "sex": "F",
                                          "affection": affection}]}],
                "village": [], "den": []}

    # ---------------------------------------------------------------- listed
    print("\npetting is in the list, first, for every species")
    cat_needs = E.species_needs("cat")
    keys = [n.get("key") for n in cat_needs]
    check(keys[:1] == ["affection"] and "grooming" in keys,
          "affection is the FIRST need a cat has, and the need the file "
          "declares is still there behind it -- so it was prepended, not "
          "substituted for the file's own contents", keys)

    # The control that makes the one above mean something: a species with NO
    # needs.txt at all must still have petting, because petting is not
    # declared by any file -- it is every species' by default.
    _dogs = td / "species" / "dog" / "needs.txt"
    if _dogs.exists():
        _dogs.unlink()
    E._NEEDS_CACHE.pop("dog", None)
    dog_keys = [n.get("key") for n in E.species_needs("dog")]
    check(dog_keys == ["affection"],
          "a species with no needs.txt has exactly one need -- petting -- so "
          "the list is never empty and no species is left with nothing a "
          "keeper can do for it", dog_keys)

    # ------------------------------------------------------------ in its word
    print("\nin the species' own word for it")
    def verb_of(sid):
        for n in E.species_needs(sid):
            if n.get("key") == "affection":
                return n.get("verb_present")
        return None

    check(verb_of("cat") == "Pet" and verb_of("snail") == "Mist",
          "a cat is Petted and a snail is Misted -- the word comes from each "
          "species' own care_action_label, not from one hard-coded string",
          f"cat={verb_of('cat')} snail={verb_of('snail')}")

    # Change the field, get the new word: proves it is READ from the species
    # rather than matched against a table of known species names.
    # Set it where load_types actually puts it -- one level down, under
    # "spec". Writing a flat key here instead would be a test that passes
    # against a shape the loader never produces, which is how the first run of
    # this smoke reported cat working and snail broken from one bug.
    E.SPECIES_DATA["cat"]["spec"]["care_action_label"] = "Fuss over"
    E._NEEDS_CACHE.pop("cat", None)
    check(verb_of("cat") == "Fuss over" and verb_of("snail") == "Mist",
          "editing one species' care_action_label changes that species' word "
          "and leaves the others alone",
          f"cat={verb_of('cat')} snail={verb_of('snail')}")
    E.SPECIES_DATA["cat"]["spec"]["care_action_label"] = "Pet"
    E._NEEDS_CACHE.pop("cat", None)

    # ------------------------------------------------------- the migration
    print("\na park saved before this change reads identically after it")
    _by_key = {n["key"]: n for n in E.species_needs("cat")}
    # Every check from here down needs the affection block to exist. When it
    # does not -- which is the whole point on the old code -- stand in a
    # plausible one rather than raising, so the rest of the file still runs
    # and REPORTS. A smoke that dies at the first missing piece tells you one
    # thing; a smoke that runs to the end tells you the shape of what's
    # absent, which is what you want when you are watching it fail on purpose.
    aff = _by_key.get("affection") or {
        "key": "affection",
        "decay_seconds": int(E.SETTINGS.get("affection_decay_seconds", 21600)),
    }
    groom = _by_key["grooming"]

    old = park(affection=0.42)["rooms"][0]["creatures"][0]
    check("needs" not in old and
          abs(E.creature_need_value(old, aff) - 0.42) < 0.001,
          "a creature with an affection of 0.42 and NO needs dict at all -- "
          "exactly what every save on disk looks like today -- reads back as "
          "0.42 through the needs layer, so nothing has to be migrated",
          E.creature_need_value(old, aff))

    check(abs(E.creature_need_value(old, aff) - 0.42) < 0.001
          and E.creature_need_value(old, groom) == 1.0,
          "and the ordinary need on that same untouched creature still reads "
          "FULL, so affection's 0.42 came from the creature rather than from "
          "the never-touched default leaking across",
          f"affection={E.creature_need_value(old, aff)} "
          f"grooming={E.creature_need_value(old, groom)}")

    # --------------------------------------------------------- write-through
    print("\nraising it moves the value the rest of the game reads")
    st = park(affection=0.30)
    cat = st["rooms"][0]["creatures"][0]
    E.tend_creature_need(cat, "affection", amount=0.20)
    check(abs(cat.get("affection", 0) - 0.50) < 0.001,
          "tending affection moved cat['affection'] itself -- the field the "
          "breeding gate, the mood words and the beloved marker all read",
          cat.get("affection"))
    check(abs(cat.get("affection", 0) - 0.50) < 0.001
          and abs((cat.get("needs") or {}).get("affection", 0.50) - 0.50)
          < 0.001,
          "and it did not fork -- if a copy was also written into the needs "
          "bag it agrees with the real field rather than drifting from it",
          f"field={cat.get('affection')} bag={(cat.get('needs') or {}).get('affection')}")

    # The control: an ordinary need does live in the bag.
    E.tend_creature_need(cat, "grooming", amount=0.25)
    check((cat.get("needs") or {}).get("grooming") is not None
          and abs(cat.get("affection", 0) - 0.50) < 0.001,
          "while an ordinary need is stored in the needs bag as before, and "
          "tending it left affection where it was",
          f"grooming={(cat.get('needs') or {}).get('grooming')} "
          f"affection={cat.get('affection')}")

    # ------------------------------------------------------------ one decay
    print("\nit runs down once, not twice")
    # affection_decay_seconds defaults to 21600 (six hours full->empty).
    rate = int(E.SETTINGS.get("affection_decay_seconds", 21600))
    st = park(affection=1.0)
    E.decay_creature_needs(st, rate // 2)
    got = st["rooms"][0]["creatures"][0]
    check(abs(got.get("affection", -1) - 0.5) < 0.02,
          "half of affection's own decay window takes a full creature to "
          "half -- through the SAME shared function that decays every other "
          "need", got.get("affection"))

    st = park(affection=1.0)
    st["last_tick"] = time.time() - rate // 2
    E.apply_elapsed_time(st)
    got = st["rooms"][0]["creatures"][0]
    check(abs(got.get("affection", -1) - 0.5) < 0.02
          and got.get("needs", {}).get("grooming") is not None,
          "and the same window through the engine's full catch-up lands on "
          "the same half -- not a quarter, which is what two decay loops "
          "both firing would leave -- while the ordinary need moved too, so "
          "the catch-up really ran", f"affection={got.get('affection')} "
          f"grooming={got.get('needs', {}).get('grooming')}")

    # --------------------------------------------------------- both clocks
    print("\nthe two clocks agree about petting")
    window = 3 * 3600
    now = time.time()

    a = park(affection=1.0)
    a["last_tick"] = now - window
    E.apply_elapsed_time(a)
    via_engine = a["rooms"][0]["creatures"][0].get("affection")

    b = park(affection=1.0)
    b["last_tick"] = now - window
    S.tick_world(b, now)
    via_heartbeat = b["rooms"][0]["creatures"][0].get("affection")

    check(via_engine is not None and via_heartbeat is not None
          and abs(via_engine - via_heartbeat) < 0.01,
          "three hours through the engine's catch-up and three through the "
          "server's heartbeat leave affection in the same place",
          f"engine={via_engine} heartbeat={via_heartbeat}")
    check(via_engine is not None
          and abs(via_engine - (1.0 - window / rate)) < 0.02,
          "and both landed on the right number, not merely the same wrong "
          "one", via_engine)

    # ------------------------------------------------------------ sanctuary
    print("\nthe sanctuary is still left alone")
    st = park(affection=1.0)
    st["village"] = [{"id": "v1", "name": "Nan", "species": "cat",
                      "affection": 1.0}]
    E.decay_creature_needs(st, 50 * 3600)
    check(st["village"][0].get("affection") == 1.0
          and st["rooms"][0]["creatures"][0].get("affection", 1.0) < 1.0,
          "a village creature's affection does not drain while a room "
          "creature's does -- you cannot reach them to pet them, and the "
          "rule survived affection becoming a need",
          f"village={st['village'][0].get('affection')} "
          f"room={st['rooms'][0]['creatures'][0].get('affection')}")

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All petting-is-a-need checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
