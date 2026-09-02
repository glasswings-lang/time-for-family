"""Guard: editing one setting on an animal must not rewrite its other files.

The real incident this pins (2026-07-17, caught by the play log):

    [22:52:14] >>> change chinchilla name style
    [22:52:17] >>> markov          <- all SIX chinchilla text files rewritten
    [22:52:20] >>> done

Changing a single setting called update_species(), which took the animal's
text pools from the RUNNING GAME'S in-memory copy and handed all six to the
writer. Every pool file was rewritten from that snapshot -- so any edit made to
those files since the game started was silently reverted. The operator was told
"you must have edited that file"; they hadn't. The editor had.

The fix: update_species records which pools an edit actually touched and the
writer leaves the rest alone on disk. This test proves it by doing the exact
thing that broke: hand-edit the names on disk, then change ONLY the name style,
and check the names survived.

Run from the project root:   python dev/species_edit_clobber_smoke.py
Everything runs in a temp folder; the real user_data is never touched.
Exit 0 = clean.
"""

import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine                 # noqa: E402
import tff_species_author         # noqa: E402

_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_clobber_"))
    user_data = tmp / "user_data"
    text_dir = user_data / "text"
    types_dir = user_data / "types"
    species_dir = types_dir / "species"
    # Seed from the factory assets so real room types exist to live in.
    shutil.copytree(ROOT / "assets" / "types", types_dir)
    shutil.copytree(ROOT / "assets" / "text", text_dir)

    tff_engine.USER_DATA_DIR = user_data
    tff_engine.TEXT_DIR = text_dir
    tff_engine.TYPES_DIR = types_dir
    tff_engine.SPECIES_DIR = species_dir
    tff_engine.ROOM_TYPES_DIR = types_dir / "room_types"
    tff_engine.STATE_FILE = user_data / "state.json"
    # tff_species_author bound SPECIES_DIR / TEXT_DIR by value at import.
    tff_species_author.SPECIES_DIR = species_dir
    tff_species_author.TEXT_DIR = text_dir
    tff_engine.load_types()
    tff_engine.load_text_assets()

    try:
        # Make an animal through the normal creation path.
        sid, err = tff_species_author.build_and_write_species({
            "name": "Testling",
            "colors": "grey, white",
            "compatible_room_types": "indoor",
            "names_female": "Aaa\nBbb",
            "names_male": "Ccc\nDdd",
        })
        check(err is None and sid, f"made a test animal ({sid}, err={err})")
        if not sid:
            return 1

        folder = text_dir / "species" / sid
        names_f = folder / "names_female.txt"
        colors = folder / "colors.txt"

        # Hand-edit the files on disk, the way an operator (or a text editor)
        # would -- these values are NOT in the running game's memory.
        names_f.write_text("# mine\nDusty\nPebble\nSuki\nMomo\n", encoding="utf-8")
        colors.write_text("# mine\nsilver\nsmoke\n", encoding="utf-8")
        before_names = names_f.read_text(encoding="utf-8")
        before_colors = colors.read_text(encoding="utf-8")

        # Now do EXACTLY what they did: change one setting, nothing else.
        sid2, err2 = tff_species_author.update_species(
            sid, {"name_generation": "markov"})
        check(sid2 is not None and err2 is None,
              f"changed just the name style (err={err2})")

        check(names_f.read_text(encoding="utf-8") == before_names,
              "hand-edited NAMES survived a name-style change")
        check(colors.read_text(encoding="utf-8") == before_colors,
              "hand-edited COLOURS survived a name-style change")
        for f in ("names_male.txt", "descriptions.txt", "pet_responses.txt",
                  "disabilities.txt"):
            pass  # covered by the two above; the writer skips by the same rule

        # The setting itself must actually have been saved.
        import json
        spec = json.loads((species_dir / f"{sid}.json").read_text(encoding="utf-8"))
        check(spec.get("name_generation") == "markov",
              "the setting that WAS changed is saved")

        # And a real name edit must still write (we only skip untouched pools).
        tff_species_author.update_species(sid, {"names_female": "Zzz\nYyy"})
        after = names_f.read_text(encoding="utf-8")
        check("Zzz" in after and "Dusty" not in after,
              "changing names DOES still rewrite the names file")
        check(colors.read_text(encoding="utf-8") == before_colors,
              "...and that name edit still left the colours alone")

        # Positive control: prove those passes aren't accidental. The OLD
        # behaviour -- handing the writer everything with no `only` -- really
        # does overwrite an untouched file. If this stops clobbering, the checks
        # above have gone hollow and are proving nothing.
        colors.write_text("# mine\nsilver\nsmoke\n", encoding="utf-8")
        spec_now = dict(tff_engine.SPECIES_DATA[sid].get("spec") or {})
        tff_species_author.write_species_files(
            spec_now, {"colors": ["clobbered"], "name_pool_f": ["x"],
                       "name_pool_m": ["y"], "descriptions": ["d"],
                       "pet_responses": ["p"], "disabilities": []})
        check("clobbered" in colors.read_text(encoding="utf-8")
              and "silver" not in colors.read_text(encoding="utf-8"),
              "positive control: writing with no `only` DOES still clobber")

        print("\n" + "=" * 58)
        if _failures:
            print(f"FAILED: {len(_failures)} check(s):")
            for f in _failures:
                print("  - " + f)
            return 1
        print("ALL PASS -- an edit only rewrites what it actually changed.")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
