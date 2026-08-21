"""spoken_words_smoke - the words the game SAYS BACK are the player's too.

Everything else in park_words/ is about what you TYPE. This covers the other
half, which is easier to forget precisely because nobody types it, so it never
shows up as a parser bug -- it just gets read aloud every turn in words the
player can't change:

  * how close an animal is to you -- beloved / connected / warming / met /
    stranger  (park_words/how_close.txt)
  * the awkward plurals -- '3 leaves', 'all the baby cats'
    (park_words/plurals.txt)

It also pins the three word lists that were SECOND COPIES of a live list and had
already drifted apart from it -- the drift being the actual bug, not just an
editability complaint:

  * the verbs offered after "I don't know that word" (was a hardcoded 14, so
    turning a verb off left the game recommending a word it no longer answered)
  * the verbs that get an example in a "which one did you mean?" (same)
  * the server's private look-word list, which carried 'status' -- a word the
    game has never understood -- and decides whether a move is broadcast to
    everyone else's feed

Verified to FAIL on the pre-change code.

Run from project root:   python dev/spoken_words_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402
import tff_vocab as V  # noqa: E402

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    # Deliberately NOT setting t._content_loaded -- that flag short-circuits
    # _ensure_content, which is what calls _seed_all_word_files. A smoke that
    # sets it is testing a park whose word files were never written.
    import tempfile
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_spoken_")) / "p.json")
    t.command(save, "look")                   # seeds every word file at once

    vd = pathlib.Path(t.vocab_path())
    close_f, plur_f = vd / "how_close.txt", vd / "plurals.txt"
    actions = vd / "actions.txt"

    def add(path, line):
        path.write_text(path.read_text(encoding="utf-8") + "\n" + line + "\n",
                        encoding="utf-8")

    # -- 1. both files exist and are seeded together --------------------------
    print("\nthe spoken-word files")
    check(close_f.exists() and plur_f.exists(),
          "how_close.txt and plurals.txt seeded on the first turn")
    check("beloved = beloved" in close_f.read_text(encoding="utf-8"),
          "closeness words are real editable lines")
    check("leaf = leaves" in plur_f.read_text(encoding="utf-8"),
          "plurals are real editable lines")

    # -- 2. closeness: the shipped words, then a translation ------------------
    print("\nhow close an animal is to you")
    for val, word in ((0.0, "stranger"), (0.05, "met"), (0.3, "warming"),
                      (0.7, "connected"), (0.95, "beloved")):
        check(E.bond_word(val) == word, f"{val} reads as {word!r}",
              E.bond_word(val))
    add(close_f, "beloved = adored")
    check(E.bond_word(0.95) == "adored", "'beloved = adored' changes what you hear",
          E.bond_word(0.95))
    # The KEY must not move -- code compares tiers, and a reworded 'stranger'
    # that changed its key would start showing a bond line for every animal.
    check(E.bond_tier(0.95) == "beloved",
          "but the stable tier key is unchanged", E.bond_tier(0.95))
    add(close_f, "stranger = a new face")
    check(E.bond_word(0.0) == "a new face" and E.bond_tier(0.0) == E.BOND_STRANGER,
          "same for the bottom tier, which code compares against")

    # -- 3. plurals: shipped, the ordinary rule, and one you add --------------
    print("\nthe awkward plurals")
    for one, n, many in (("leaf", 3, "leaves"), ("fish", 5, "fish"),
                         ("baby", 2, "babies"), ("elder", 2, "elders")):
        check(E.pluralize(one, n) == many, f"{n} {many}", E.pluralize(one, n))
    check(E.pluralize("stick", 2) == "sticks" and E.pluralize("berry", 2) == "berries",
          "the ordinary rule still applies to everything else")
    check(E.pluralize("leaf", 1) == "leaf", "one of something stays singular")
    add(plur_f, "goose = geese")
    check(E.pluralize("goose", 2) == "geese", "'goose = geese' works",
          E.pluralize("goose", 2))
    add(plur_f, "leaf = off")
    check(E.pluralize("leaf", 2) == "leafs",
          "'leaf = off' falls back to the plain rule", E.pluralize("leaf", 2))

    # -- 4. the offered verbs follow the live vocabulary ----------------------
    print("\nthe verbs the game offers you")
    base = t._verb_suggestions()
    check("dig" in base and "adopt" in base, "the shipped verbs are offered", base)
    add(actions, "dig = off")
    check("adopt" in t._verb_suggestions()
          and "dig" not in t._verb_suggestions(),
          "a verb you turned off is no longer recommended", t._verb_suggestions())
    check("adopt" in t._verb_suggestions(), "the others still are")

    # -- 5. the example verbs follow it too -----------------------------------
    print("\nthe verbs that get a worked example")
    check("examine" in t._simple_target_verbs(), "'examine' is one")
    add(actions, "examine = off")
    check("look" in t._simple_target_verbs()
          and "examine" not in t._simple_target_verbs(),
          "and stops being one once turned off")
    check("look" in t._simple_target_verbs(), "'look' still is")

    # -- 6. the server's look-words come from the same place ------------------
    print("\nthe server's idea of 'just looking'")
    import tff_server
    lw = tff_server.Park._look_words()
    check("look" in lw, "'look' counts as looking", sorted(lw))
    check("look" in lw and "status" not in lw,
          "'status' does NOT -- the game never understood it", sorted(lw))
    check("look" in lw and "examine" not in lw,
          "and a turned-off word drops out with the rest", sorted(lw))

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        sys.exit(1)
    print("ALL PASS -- the spoken words belong to the player.")


if __name__ == "__main__":
    main()
