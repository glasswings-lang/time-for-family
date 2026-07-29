"""Smoke test: the meter bugs the PLAY LOG caught in real play.

All four came out of one session's <save>.play.jsonl, where the same request was
retyped five ways and bounced every time. They're pinned here so they can't
come back:

  1. "one meter, every room" had NO working phrasing. 'fill water' asked which
     room and wouldn't take an answer of 'all'; 'fill all water' fell into the
     group parser ("what does 'water' mean in that group?"); 'fill water in all
     rooms' was read as a meter NAME. Now all of them work.
  2. Answering the "which room did you mean?" question with 'all' dead-ended on
     "I don't know the word 'all'". Now it means every one of them.
  3. 'look food' answered "I couldn't find a meter called 'food'. Did you mean
     food?" -- suggesting back the exact word typed, on a word that WAS a real
     meter. Now looking at a meter reads it out room by room, and the suggester
     can never echo the input.
  4. The meter-miss line promised to "top it up" even on a LOOK.

Run from the project root:   python dev/meter_scope_smoke.py
Builds its own park in a temp file; never touches a real save. Exit 0 = clean.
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
    vocab = pathlib.Path(tempfile.mkdtemp(prefix="tff_meter_vocab_"))
    t.set_vocab_dir(str(vocab))
    save = pathlib.Path(tempfile.gettempdir()) / "tff_meter_scope_smoke.json"
    if save.exists():
        save.unlink()
    p = str(save)

    try:
        # Two rooms that both carry a 'water' meter, so "which room?" is real.
        for _ in range(40):
            t.command(p, "dig 50")
        t.command(p, "build indoor")     # -> Indoor 1
        t.command(p, "build outdoor")    # -> Outdoor 2
        rooms = t._load(p).get("rooms", [])
        watery = [r for r in rooms if t._room_meter_aliases(r).get("water")]
        check(len(watery) >= 2,
              f"test park has 2+ rooms with a water meter ({len(watery)})")

        # 1. one meter, every room -- every phrasing from the log.
        for phrase in ("fill water everywhere", "fill all water",
                       "fill water in all rooms", "top up water everywhere"):
            r = t.command(p, phrase).lower()
            check("topped up" in r and "all" in r,
                  f"'{phrase}' fills that meter in every room")

        # 2. 'all' answers the which-room question.
        ask = t.command(p, "fill water")
        check("which room" in ask.lower(), "'fill water' still asks which room")
        check("all" in ask.lower(),
              "the question offers 'all' as an answer")
        ans = t.command(p, "all").lower()
        check("topped up" in ans,
              "answering 'all' fills the meter in every room")

        # 3. looking at a real meter reads it out; never echoes the input back.
        look = t.command(p, "look water")
        check("room by room" in look.lower() or "indoor 1" in look.lower(),
              "'look water' reads that meter out room by room")
        check("did you mean water" not in look.lower(),
              "'look water' never suggests back the word you typed")
        # A genuine typo still gets a helpful (different) suggestion.
        typo = t.command(p, "look watr").lower()
        check("water" in typo or "meter" in typo,
              "a real typo ('watr') still gets a suggestion")

        # 4. the meter-miss line doesn't promise a fill on a look.
        miss = t.command(p, "look meaters").lower()
        check("top it up" not in miss,
              "the meter-miss line no longer promises to 'top it up' on a look")

        print("\n" + "=" * 54)
        if _failures:
            print(f"FAILED: {len(_failures)} check(s):")
            for f in _failures:
                print("  - " + f)
            return 1
        print("ALL PASS -- the play-log meter bugs stay fixed.")
        return 0
    finally:
        t.set_vocab_dir(None)
        import shutil
        shutil.rmtree(vocab, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
