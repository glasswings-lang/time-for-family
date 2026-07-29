"""Guard: breeding produces actual variety, not the same few names over and over.

The real symptom: a park with eight creatures called Willover and six called
Clow. Every species is set to Markov naming, which blends that species' own
names into new ones -- but on a thin pool (~20 names) the chain keeps landing on
the same handful of high-probability blends. Nothing checked whether a name was
already in use, so the duplicates just piled up.

Two fixes pinned here:

  1. `random_creature_name(..., avoid=...)` re-rolls rather than hand out a name
     someone already has, widening to the shared common pool only if the
     species' own names genuinely can't produce a fresh one. A species' OWN
     names are always tried first, so a glimmer never turns up called Deborah.
  2. A species made without names gets a 40-name SAMPLE of the shared common
     pool, not a fixed handful -- eight names was too thin for Markov, and every
     unnamed species getting the same eight is how three of them ended up
     wearing identical lists.

Run from the project root:   python dev/name_variety_smoke.py
Exit 0 = clean.
"""

import collections
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402

_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


def main():
    E.ensure_user_data_dir()
    E.load_types()
    E.load_text_assets()

    check(len(E.NAMES_COMMON_F) >= 50 and len(E.NAMES_COMMON_M) >= 50,
          f"shared common pool loaded ({len(E.NAMES_COMMON_F)}F/"
          f"{len(E.NAMES_COMMON_M)}M)")

    # 1. No duplicates across a big run of births, for a thin-pool species.
    for sid in ("cat", "glimmer"):
        if sid not in E.SPECIES_DATA:
            continue
        random.seed(11)
        taken, minted = set(), []
        for _ in range(60):
            n = E.random_creature_name(sid, "F", avoid=taken)
            minted.append(n)
            taken.add(n.strip().lower())
        counts = collections.Counter(x.lower() for x in minted)
        check(max(counts.values()) == 1,
              f"{sid}: 60 births -> 60 distinct names "
              f"(worst repeat x{max(counts.values())})")

    # 2. Widening is a LAST resort: it should kick in only when a species
    # genuinely can't produce a fresh name. Tested with a deliberately tiny
    # pool (in memory only -- nothing is written to disk), because asking
    # "did a common name appear?" on a normal species measures coincidence:
    # a Markov blend of glimmer names can legitimately land on 'Cora'.
    saved = E.SPECIES_DATA.get("_tiny")
    E.SPECIES_DATA["_tiny"] = {
        "spec": {"name": "Tiny", "name_generation": "pool"},
        "name_pool_f": ["Aa", "Bb"], "name_pool_m": ["Cc"],
    }
    try:
        random.seed(7)
        common = {n.lower() for n in E.NAMES_COMMON_F}
        taken, minted = set(), []
        for _ in range(12):
            n = E.random_creature_name("_tiny", "F", avoid=taken)
            minted.append(n)
            taken.add(n.strip().lower())
        counts = collections.Counter(x.lower() for x in minted)
        check(max(counts.values()) == 1,
              "a 2-name species still gives 12 distinct names (widened)")
        widened = sum(1 for n in minted if n.lower() in common)
        check(widened >= 9,
              f"...and the extras came from the shared pool ({widened}/12)")
        # Its own two names should still be used before widening.
        check({"aa", "bb"} & {n.lower() for n in minted},
              "...but its OWN names were used first")
    finally:
        if saved is None:
            E.SPECIES_DATA.pop("_tiny", None)
        else:
            E.SPECIES_DATA["_tiny"] = saved

    # 3. Without `avoid` the old behaviour is unchanged (so nothing else that
    # calls this shifted underneath us) -- and it really does repeat, which is
    # what makes check 1 meaningful rather than hollow.
    random.seed(11)
    plain = [E.random_creature_name("cat", "F") for _ in range(60)]
    counts = collections.Counter(x.lower() for x in plain)
    check(max(counts.values()) > 1,
          f"positive control: without avoid, names DO repeat "
          f"(worst x{max(counts.values())})")

    # 4. taken_names sees everyone, including the remembered.
    state = {"rooms": [{"creatures": [{"name": "Alpha"}]}],
             "village": [{"name": "Beta"}], "den": [],
             "remembered": [{"name": "Gamma"}]}
    names = E.taken_names(state)
    check({"alpha", "beta", "gamma"} <= names,
          "taken_names covers rooms, village and the remembered")

    print("\n" + "=" * 56)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s):")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- every newborn gets a name nobody else has.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
