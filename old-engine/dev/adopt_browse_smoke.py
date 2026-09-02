"""Smoke test: the adoption list scales -- browse by first letter, no wall.

The problem this pins: bare 'adopt' used to recite EVERY species as one comma
wall ("ai, bird, brownie, cat, ...") -- fine at five species, torture read aloud
at fifty, and it only grows, because you can invent species at any time. The fix
is alphabetical, self-organising (a new species just falls into its letter, no
category to tag): bare 'adopt' stays a short pointer, 'animals' lists one letter
per line, and 'animals c' jumps straight to a letter.

Invariant going forward: bare 'adopt' never recites the whole roster, and the
browse is reachable and letter-jumpable. Regress to the wall and this fails.

Run from the project root:   python dev/adopt_browse_smoke.py
Never touches a real save or vocabulary. Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play as t  # noqa: E402

_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


def main():
    vocab = pathlib.Path(tempfile.mkdtemp(prefix="tff_adopt_vocab_"))
    t.set_vocab_dir(str(vocab))
    save = pathlib.Path(tempfile.gettempdir()) / "tff_adopt_browse_smoke.json"
    if save.exists():
        save.unlink()
    p = str(save)

    try:
        # A little park so the "you already keep" lead has something to say.
        for _ in range(30):
            t.command(p, "dig 50")
        t.command(p, "build indoor")
        t.command(p, "adopt cat into Indoor 1")

        species = [t._species_word(s) for s in t.SPECIES_DATA]
        n = len(species)
        print(f"(game has {n} species loaded)\n")

        bare = t.command(p, "adopt")
        # Bare adopt must NOT be the wall: it shouldn't list most of the species.
        listed = sum(1 for w in species if w in bare)
        check(listed <= 2,
              f"bare 'adopt' doesn't recite the roster ({listed} species names in it)")
        check("animals" in bare.lower(),
              "bare 'adopt' points at the 'animals' browse")

        browse = t.command(p, "animals")
        # One line per first-letter present. Every species appears exactly once,
        # and the display is chunked into letter lines (not one run-on).
        check(all(w in browse for w in species),
              "'animals' shows every species")
        letters = sorted({w[0].upper() for w in species})
        check(all(f"\n  {L}:" in browse or browse.startswith(f"  {L}:")
                  for L in letters),
              "'animals' groups one line per first letter")
        check(browse.count("\n") >= len(letters),
              "'animals' is chunked by letter (a line each), not a single wall")

        # Letter jump: pick a letter that exists and confirm it narrows.
        L = letters[0]
        jump = t.command(p, f"animals {L.lower()}")
        in_letter = [w for w in species if w[0].upper() == L]
        out_letter = [w for w in species if w[0].upper() != L]
        check(all(w in jump for w in in_letter),
              f"'animals {L.lower()}' shows the {L} animals")
        check(not any(w in jump for w in out_letter) or len(out_letter) == 0,
              f"'animals {L.lower()}' shows ONLY the {L} animals")

        # A letter with nothing degrades gracefully, never a crash / wall.
        empty = t.command(p, "animals qzx"[:8])
        missing = next((chr(c) for c in range(ord("a"), ord("z") + 1)
                        if chr(c).upper() not in letters), None)
        if missing:
            g = t.command(p, f"animals {missing}")
            check("say 'animals'" in g.lower() or "no animals" in g.lower(),
                  f"'animals {missing}' (no matches) degrades gracefully")

        # Natural phrasings reach the same browse.
        check("A:" in t.command(p, "what can I adopt") or
              t.command(p, "what can I adopt").count("\n") >= len(letters),
              "'what can I adopt' reaches the letter browse")

        print("\n" + "=" * 52)
        if _failures:
            print(f"FAILED: {len(_failures)} check(s):")
            for f in _failures:
                print("  - " + f)
            return 1
        print("ALL PASS -- adoption browses by letter and never walls.")
        return 0
    finally:
        t.set_vocab_dir(None)
        import shutil
        shutil.rmtree(vocab, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
