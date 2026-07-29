"""Guard: no species is silently shipping on placeholder / borrowed names.

The bug this exists to make impossible: glimmer (and chinchilla, tribble) were
created through the species maker without names, so the maker quietly filled
them from an 8-name fallback list (Luna/Daisy/Milo/...). Every one wore the SAME
borrowed names, and nothing anywhere said so -- incomplete looked identical to
complete. This is the same shape as the tool-bucket bug: a thing that exists but
is missing its required companion data, failing silently.

This test makes that failure LOUD. For every species the game loads, it asserts:

  1. both name pools (female + male) are non-empty,
  2. neither pool is the generic fallback set (a species that never got names),
  3. no two species share an identical pool (borrowed/copied from each other),

and WARNS (doesn't fail) when a Markov-naming species has a thin pool, since the
chain wants room to wander. Add a species on borrowed names and this fails with
its name -- so the "half-baked species" class can't ship again.

Run from the project root:   python dev/species_names_smoke.py
Exit 0 = every species has its own real names.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E             # noqa: E402
import tff_species_author as A     # noqa: E402

_MARKOV_MIN = 20   # below this, Markov has little to work with (warning only)


def run_checks(species_data, fallback_f, fallback_m):
    """Pure check over a species dict -> (failures, passes, warnings) lists.

    Kept separate from loading so a positive-control test can hand it a
    deliberately-broken species dict and confirm the guard actually FIRES --
    without disk reloads silently healing the sabotage first.
    """
    failures, passes, warnings = [], [], []
    seen_f, seen_m = {}, {}   # exact pool -> first species that claimed it

    for sid in sorted(species_data):
        data = species_data[sid]
        pf = [n for n in (data.get("name_pool_f") or []) if n]
        pm = [n for n in (data.get("name_pool_m") or []) if n]
        setf, setm = frozenset(pf), frozenset(pm)
        mode = (data.get("spec", {}).get("name_generation") or "pool").lower()

        # 1. non-empty
        if not pf:
            failures.append(f"{sid}: female name pool is EMPTY")
        if not pm:
            failures.append(f"{sid}: male name pool is EMPTY")
        if not pf or not pm:
            continue

        # 2. not the generic fallback (a species that never got real names)
        if setf == fallback_f:
            failures.append(f"{sid}: female pool is the generic fallback (never named)")
        if setm == fallback_m:
            failures.append(f"{sid}: male pool is the generic fallback (never named)")

        # 3. no two species share an identical pool (borrowed from each other)
        if setf in seen_f:
            failures.append(f"{sid}: female pool is identical to {seen_f[setf]}'s")
        else:
            seen_f[setf] = sid
        if setm in seen_m:
            failures.append(f"{sid}: male pool is identical to {seen_m[setm]}'s")
        else:
            seen_m[setm] = sid

        # Soft: a Markov species wants a roomy corpus.
        if mode == "markov":
            thin = min(len(set(pf)), len(set(pm)))
            if thin < _MARKOV_MIN:
                warnings.append(
                    f"{sid}: Markov naming but only {thin} names in a pool "
                    f"(< {_MARKOV_MIN}); add more for better variety")

        if setf != fallback_f and setm != fallback_m:
            passes.append(f"{sid}: has its own female ({len(pf)}) + male ({len(pm)}) names")

    return failures, passes, warnings


def main():
    E.ensure_user_data_dir()
    E.load_types()
    E.load_text_assets()

    species = sorted(E.SPECIES_DATA)
    print(f"Checking {len(species)} species: {', '.join(species)}\n")

    failures, passes, warnings = run_checks(
        E.SPECIES_DATA,
        frozenset(A._FALLBACK_NAMES_F),
        frozenset(A._FALLBACK_NAMES_M),
    )

    for line in passes:
        print("  PASS  " + line)
    if warnings:
        print("\nWarnings (not failures):")
        for w in warnings:
            print("  WARN  " + w)

    print("\n" + "=" * 56)
    if failures:
        print(f"FAILED: {len(failures)} species-naming problem(s):")
        for f in failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- every species has its own real names.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
