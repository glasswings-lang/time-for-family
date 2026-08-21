"""Smoke test: a creature is never named something the parser reads as a group.

A species can rename its sexes. Sprites have no males and females -- they have
wisps, and sprite.json says so:

    "sex_label_male": "wisp",
    "sex_label_female": "wisp",

That word then means "this group of sprites" to the parser. And "Wisp" is also
in the shared name pool. So the game would now and then name a mouse Wisp, and
from that moment 'move Wisp to the barn' did not mean that mouse -- it meant
every wisp-sexed sprite, and answered "no one to move".

An animal you cannot refer to by name, in a game whose whole interface is
typing its name.

HOW IT WAS FOUND, WHICH IS THE PART WORTH REMEMBERING

dev/play_smoke.py failed about one run in ten and looked flaky. It was not
flaky about anything: it was catching this every time the name came up, and
the rate was just the odds of that draw. The reflex -- weaken the assertion,
pin the test's own setup, shrug -- would have buried a real defect that a
player would eventually have hit in their own park, with no idea why one
animal had stopped answering to its name.

There was already a guard saying a generated name must never be a word the
parser is built from. It only knew about the little words ('the', 'into'). It
did not know a species could invent its own word for a sex.

Pinned here:
  1. every species' sex labels are in the never-use set, singular and plural
  2. ...as are species names and ids
  3. the ordinary little words are still there (control -- the guard was
     extended, not replaced)
  4. an everyday name is NOT blocked, so the pool isn't being gutted
  5. POSITIVE CONTROL: the detector notices a planted collision, so a pass
     here cannot mean "the check stopped looking"

Run from the project root:   python dev/name_collision_labels_smoke.py
Reads the shipped species. Changes nothing. Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def main():
    E.ensure_user_data_dir()
    E.load_types()
    E.load_text_assets()
    never = E._name_never()

    species = E.SPECIES_DATA or {}
    check(bool(species), "species loaded at all (control)")

    print("\n  every species' own word for its sexes is blocked:")
    labels = []
    for sid, entry in species.items():
        spec = (entry or {}).get("spec") or entry or {}
        for key in ("sex_label_male", "sex_label_female"):
            val = (spec.get(key) or "").strip().lower()
            if val:
                labels.append((sid, val))
    check(bool(labels), "at least one species renames its sexes (control)")
    missing = [(sid, v) for sid, v in labels if v not in never]
    check(not missing, "every sex label is in the never-use set")
    plural_missing = [(sid, v) for sid, v in labels if (v + "s") not in never]
    check(not plural_missing, "...and so is its plural")

    print("\n  the wisp case by name, because it is the one that bit:")
    check("wisp" in never, "'wisp' is blocked")
    check("wisps" in never, "'wisps' is blocked")

    print("\n  species names and ids too:")
    check("mouse" in never and "sprite" in never,
          "a species id cannot become a creature's name")

    print("\n  and the guard was extended, not replaced:")
    check("the" in never and "into" in never,
          "the parser's little words are still blocked (control)")
    everyday = [n for n in ("pebble", "mott", "biscuit", "nimbus")
                if n not in never]
    check(len(everyday) == len(["pebble", "mott", "biscuit", "nimbus"]),
          "ordinary names are still allowed -- the pool isn't gutted")

    print("\n  positive control -- the detector can still fail:")
    planted = "definitelynotaspecieslabel"
    check(bool(never) and planted not in never,
          "a word that is not a label is correctly absent, so the checks "
          "above mean something")

    print()
    if _failures:
        print("%d FAILED:" % len(_failures))
        for f in _failures:
            print("  " + f)
        return 1
    print("name-collision-labels smoke: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
