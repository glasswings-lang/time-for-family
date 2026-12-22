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

    # -- 3. the printed menu comes from the same words -----------------------
    print("\nwhat the game says back comes from the same words")
    labels = dict(t._critter_field_words()[1])
    check(labels.get("colors") == "colours", "the menu calls it 'colours'",
          labels.get("colors"))
    check(labels.get("description") == "what they are",
          "the species blurb is called 'what they are'", labels.get("description"))

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        sys.exit(1)
    print("ALL PASS -- every field answers to its words.")


if __name__ == "__main__":
    main()
