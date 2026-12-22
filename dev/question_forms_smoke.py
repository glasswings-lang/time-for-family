"""Smoke test: asking about a room in plain words works, including the forms
that name a room at the end.

The bare questions ("what animals are there", "what can I adopt") already
worked. The moment a room was named -- "what animals are there IN the nook",
"what can I adopt INTO Glade 6" -- the parser fell off a cliff and dumped the
whole help text. Five of eight real phrasings failed that way.

They're two different questions and now get two different answers:

  "what animals are there in <room>"  -> who LIVES there  (a look)
  "what can live in <room>"           -> what that room ACCEPTS + free space

Also pins that answer-padding is file-driven: the filler ignored when you
answer a question ("i meant Indoor 2") comes from politeness.txt's '= answer'
lines, not a frozen list in code.

Run from the project root:   python dev/question_forms_smoke.py
Builds its own park in a temp file. Exit 0 = clean.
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
    vocab = pathlib.Path(tempfile.mkdtemp(prefix="tff_qform_vocab_"))
    t.set_vocab_dir(str(vocab))
    save = pathlib.Path(tempfile.gettempdir()) / "tff_question_forms_smoke.json"
    if save.exists():
        save.unlink()
    p = str(save)

    try:
        for _ in range(40):
            t.command(p, "dig 50")
        t.command(p, "build indoor")        # -> Indoor 1
        t.command(p, "adopt cat into Indoor 1")

        HELP = "type a command in plain words"   # the wall we used to hit

        # 1. "what's in there" forms -> a look at that room
        for q in ("what animals are there in Indoor 1",
                  "what animals are in Indoor 1",
                  "what is in Indoor 1",
                  "who lives in Indoor 1"):
            r = t.command(p, q).lower()
            check(HELP not in r and "indoor 1" in r,
                  f"'{q}' -> looks at the room")

        # 2. "what could live there" forms -> what the room ACCEPTS
        for q in ("what can I adopt into Indoor 1",
                  "what animals can live in Indoor 1",
                  "what can live in Indoor 1"):
            r = t.command(p, q).lower()
            check(HELP not in r and "can house" in r,
                  f"'{q}' -> what the room accepts")

        # the two questions must give DIFFERENT answers
        lives = t.command(p, "what animals are there in Indoor 1").lower()
        accepts = t.command(p, "what can live in Indoor 1").lower()
        check(lives != accepts and "can house" in accepts and "can house" not in lives,
              "'what's in there' and 'what can live there' answer differently")

        # 3. the bare forms still reach the catalogue
        for q in ("what animals are there", "what can I adopt"):
            r = t.command(p, q).lower()
            check(HELP not in r and "welcome" in r, f"'{q}' -> the catalogue")

        # 4. a bad room name still degrades gracefully, never the help wall
        r = t.command(p, "what can live in Nowhere 9").lower()
        check(HELP not in r and ("no room" in r or "did you mean" in r
                                 or "your rooms are" in r),
              "'what can live in <no such room>' -> a helpful miss, not the wall")

        # 5. a word of yours in politeness.txt joins the answer padding
        pol = vocab / "politeness.txt"
        t._answer_padding()                      # force the seed
        shipped = t._answer_padding()
        check("i" in shipped and "meant" in shipped,
              "the shipped answer padding is there")
        pol.write_text("righto = answer\n", encoding="utf-8")
        check(t._answer_padding() == set(shipped) | {"righto"},
              "a word added to politeness.txt joins it, and the rest stay",
              )

        # 6. politeness is peeled by the WORD, never off the end of a real one.
        # 'ty' (thank-you shorthand) was stripped without a word boundary, so
        # it ate the tail of any name ending in it: 'rename Bob to Verity'
        # stored "Veri", and Misty/Kitty/Rusty/Dusty/Trinity/Beauty all lost
        # their last two letters. Silent -- the command still succeeded.
        print("\nNames aren't eaten by the politeness stripper:")
        for name in ("Verity", "Misty", "Kitty", "Rusty", "Dusty", "Trinity",
                     "Beauty", "Marty", "Sooty"):
            got = t._normalize_input("rename Bob to " + name)
            check(got.endswith(name), f"{name} survives intact (got {got!r})")

        print("\nBut real politeness is still peeled:")
        for line, want in (("care for Indoor 1 please", "care for Indoor 1"),
                           ("look thanks", "look"),
                           ("pet the cats ty", "pet the cats"),
                           ("dig 10, thank you", "dig 10"),
                           ("look.", "look")):
            got = t._normalize_input(line)
            check(got == want, f"{line!r} -> {got!r}")

        print("\n" + "=" * 56)
        if _failures:
            print(f"FAILED: {len(_failures)} check(s):")
            for f in _failures:
                print("  - " + f)
            return 1
        print("ALL PASS -- room questions answer instead of dumping help.")
        return 0
    finally:
        t.set_vocab_dir(None)
        import shutil
        shutil.rmtree(vocab, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
