"""field_words_smoke - the words for WHICH part you're editing are the player's.

'edit the cat's colours' / 'change the pond's slots'. Until 2026-07-28 the words
for naming a field lived in TWO hand-kept lists that had to agree by luck:
56 typed phrases in `tff_species_author.EDITABLE_FIELDS`, and 18 printed labels
in `tff_play._EDIT_FIELD_LABELS`. Neither reached a file, so a player could not
add "coat colours", could not turn a colliding word off, and could not translate
the edit menu at all.

Both now come from one place -- tff_vocab.CRITTER_FIELD_WORDS / ROOM_FIELD_WORDS
-- seeded into park_words/critter_fields.txt and room_fields.txt, where the
FIRST word listed for a field is the one the game says back to you.

Verified to FAIL on the pre-2026-07-28 code (the files don't exist, and editing
them changes nothing).

Run from project root:   python dev/field_words_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine  # noqa: E402
import tff_play as t  # noqa: E402
import tff_play_core
import tff_vocab  # noqa: E402

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_engine.load_announcements(tff_engine.TEXT_DIR)
    tff_play_core._content_loaded = True
    t._edit_field_key("colours")          # force the seed
    t._edit_room_field_key("slots")

    vocab = pathlib.Path(t.vocab_path())
    crit, room = vocab / "critter_fields.txt", vocab / "room_fields.txt"

    def add(path, line):
        path.write_text(path.read_text(encoding="utf-8") + "\n" + line + "\n",
                        encoding="utf-8")

    # -- 1. the files exist, with the shipped words as real lines -------------
    print("\nthe words are in a file a person can open")
    check(crit.exists() and room.exists(), "both field-word files were seeded")
    craw = crit.read_text(encoding="utf-8")
    check("colours = colors" in craw and "twins = twin_chance" in craw,
          "critter words are real editable lines")
    check("slots = default_slots" in room.read_text(encoding="utf-8"),
          "room words are real editable lines")

    # -- 2. shipped words still resolve --------------------------------------
    print("\nshipped words reach their field")
    for phrase, key in (("colours", "colors"), ("colour", "colors"),
                        ("twins", "twin_chance"), ("love boost",
                                                   "affection_litter_bonus"),
                        ("what they are", "description"),
                        ("description", "descriptions"),
                        ("their colours", "colors"), ("care word",
                                                      "care_action_label")):
        check(t._edit_field_key(phrase) == key, f"critter {phrase!r} -> {key}",
              t._edit_field_key(phrase))
    for phrase, key in (("slots", "default_slots"), ("cost", "treasure_cost"),
                        ("what you look after", "meters")):
        check(t._edit_room_field_key(phrase) == key, f"room {phrase!r} -> {key}",
              t._edit_room_field_key(phrase))

    # -- 3. the printed menu comes from the same file ------------------------
    print("\nwhat the game says back comes from the file too")
    labels = dict(t._critter_field_words()[1])
    check(labels.get("colors") == "colours", "the menu calls it 'colours'",
          labels.get("colors"))
    check(labels.get("description") == "what they are",
          "the species blurb is called 'what they are'", labels.get("description"))

    # -- 4. a word you add works ---------------------------------------------
    print("\na word you add works")
    add(crit, "coat colours = colors")
    check(t._edit_field_key("coat colours") == "colors",
          "'coat colours = colors' reaches the colours",
          t._edit_field_key("coat colours"))
    add(room, "how big = default_slots")
    check(t._edit_room_field_key("how big") == "default_slots",
          "'how big = default_slots' reaches the slots",
          t._edit_room_field_key("how big"))

    # -- 5. turn the label off and the NEXT word becomes the label ------------
    # This is the bit that makes translation real: the menu has to follow the
    # file, or you can rename a field for typing and still hear the English.
    print("\nturning a word off moves the label on")
    add(crit, "colours = off")
    labels = dict(t._critter_field_words()[1])
    check(labels.get("colors") == "colors",
          "with 'colours' off the menu says 'colors'", labels.get("colors"))
    # 'colours' still RESOLVES here, and should: 'colour' is still on and sits
    # inside it. Turning one spelling off moves the label; it takes the whole
    # family off to stop the word being understood. That's the forgiving
    # behaviour we want -- a player who turns off one spelling hasn't
    # accidentally made their own typo un-typeable.
    check(t._edit_field_key("colours") == "colors",
          "'colours' still resolves via 'colour', which is still on",
          t._edit_field_key("colours"))
    for w in ("colors", "colour", "color", "colour list"):
        add(crit, f"{w} = off")
    check(t._edit_field_key("names") is not None
          and t._edit_field_key("colours") is None,
          "with the whole family off, 'colours' stops resolving -- while "
          "another field beside it still does",
          t._edit_field_key("colours"))
    check(t._edit_field_key("coat colours") == "colors",
          "the word you added still reaches it",
          t._edit_field_key("coat colours"))
    check(dict(t._critter_field_words()[1]).get("colors") == "coat colours",
          "and the menu now says your word",
          dict(t._critter_field_words()[1]).get("colors"))

    # -- 6. a full translation -----------------------------------------------
    print("\ntranslation (turn the English words off, add your own)")
    for w in ("cost", "treasure", "treasure cost"):
        add(room, f"{w} = off")
    add(room, "cout = treasure_cost")
    check(t._edit_room_field_key("cout") == "treasure_cost",
          "'cout = treasure_cost' reaches the cost",
          t._edit_room_field_key("cout"))
    check(dict(t._room_field_words()[1]).get("treasure_cost") == "cout",
          "and the menu now says 'cout'",
          dict(t._room_field_words()[1]).get("treasure_cost"))

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        sys.exit(1)
    print("ALL PASS -- the field words belong to the player.")


if __name__ == "__main__":
    main()
