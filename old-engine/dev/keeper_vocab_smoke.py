"""Smoke test: no action verb dead-ends, and the keeper's own words all land --
and every word involved is EDITABLE, never hard-coded.

Three things this pins, all of which kept biting a park-mode kin in real play
(it would narrate "Breed." or "welcome someone new" and get a wall back):

  1. A bare action verb ('breed', 'expand', 'build') fell straight into name
     resolution on the empty string and answered "There's no room called ''" --
     a dead end the model can't recover from. Every action verb now asks
     "which?" (or acts sensibly) on a missing object, the way 'adopt'/'move'
     always have.

  2. park mode's framing (park_keeper.MECHANISM) TELLS the kin to "welcome
     someone new" -- so the game has to understand the exact words it hands the
     kin. 'welcome' ships as an editable line (welcome = adopt) in
     park_words/actions.txt; the "someone new" object phrases live in an
     editable park_words/newcomers.txt. Neither is hard-coded in a frozen set.

  3. Because those words are just seeded text files, the operator can add their
     own ('rehome = adopt', 'a wee one') and they land on the very next turn.
     This test proves that end-to-end -- a guard against anyone "helpfully"
     moving the vocabulary back into code.

The invariant, going forward: a bare invocation of ANY known verb must produce a
graceful reply -- a "which one?" prompt or a real action -- never a dead-end
signature; and the keeper vocabulary stays in editable files. Add a verb that
dead-ends, or hard-code a word that should be editable, and this test fails.

Run from the project root:   python dev/keeper_vocab_smoke.py
Never touches a real save OR the real vocabulary -- both run in temp folders.
Exit 0 = clean.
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

# Substrings that mean the reply dead-ended -- the model was handed a wall it
# can't act on. An empty-quote echo ("called ''") is the resolver choking on an
# empty object; the "don't know" lines are an unrecognised verb.
_DEAD_END_MARKERS = (
    "called ''",
    "called '.'",
    "i don't know the word",
    "i didn't understand",
    "i couldn't find ''",
    "i don't understand",
)

_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


def _fresh_park(vocab_dir):
    """A small populated park in a throwaway file, built through the real front
    door (dig -> build -> adopt), with the vocabulary pointed at a temp folder so
    the seed templates (not the operator's real words) are what we test."""
    t.set_vocab_dir(str(vocab_dir))
    tmp = pathlib.Path(tempfile.gettempdir()) / "tff_keeper_vocab_smoke.json"
    if tmp.exists():
        tmp.unlink()
    p = str(tmp)
    for _ in range(30):
        t.command(p, "dig 50")          # plenty of materials
    t.command(p, "build indoor")        # -> Indoor 1
    t.command(p, "build outdoor")       # -> Outdoor 2
    t.command(p, "adopt cat into Indoor 1")
    t.command(p, "adopt chicken into Outdoor 2")
    return p


def _reply(park, cmd):
    try:
        return (t.command(park, cmd) or "").strip()
    except Exception as e:      # a raised exception IS a dead end
        return "EXC: " + repr(e)


def _graceful(park, cmd):
    r = _reply(park, cmd).lower()
    return not any(m in r for m in _DEAD_END_MARKERS)


def main():
    vocab_dir = pathlib.Path(tempfile.mkdtemp(prefix="tff_keeper_vocab_"))
    try:
        park = _fresh_park(vocab_dir)

        # Sanity: the park really got built, or the rest is meaningless.
        look = _reply(park, "look").lower()
        check("indoor 1" in look and "outdoor 2" in look,
              "test park built (Indoor 1 + Outdoor 2 present)")

        # 1) Every action verb, invoked BARE (no object). None may dead-end.
        print("\nBare action verbs degrade gracefully (never a dead end):")
        bare_verbs = [
            "look", "dig", "adopt", "build", "move", "care", "pet",
            "breed", "expand", "enlarge", "rename", "convert", "feed",
        ]
        for v in bare_verbs:
            check(_graceful(park, v), f"bare '{v}' -> graceful (no dead end)")

        # The three that used to fall into "There's no room called ''" must now
        # actively ASK which -- prove the helpful prompt, not just the absence
        # of the bad string.
        print("\nCreation verbs ask 'which?' on a missing object:")
        check("which room" in _reply(park, "breed").lower(),
              "bare 'breed' asks which room")
        check("which room" in _reply(park, "expand").lower(),
              "bare 'expand' asks which room")
        check("which kind" in _reply(park, "build").lower(),
              "bare 'build' asks which kind of room")
        check("which animal" in _reply(park, "adopt").lower(),
              "bare 'adopt' asks which animal (unchanged, the model)")

        # 2) The words park mode hands the kin all resolve to a real move.
        print("\nKeeper-mechanism vocabulary all lands (park_keeper.MECHANISM):")
        check("which animal" in _reply(park, "welcome someone new").lower(),
              "'welcome someone new' asks which animal (welcome rides adopt)")
        wc = _reply(park, "welcome chicken into Outdoor 2").lower()
        check("welcomed" in wc or "outdoor 2" in wc,
              "'welcome <species> into <room>' actually adopts")
        for cmd in ("care for Indoor 1", "breed Indoor 1", "expand Indoor 1",
                    "move", "dig 3", "build indoor", "adopt a newcomer"):
            check(_graceful(park, cmd), f"keeper command '{cmd}' -> graceful")

        # 3) The vocabulary is EDITABLE, not hard-coded: the seeded files exist,
        # carry the defaults, and a hand-added word lands on the next turn.
        print("\nKeeper words are editable text, not frozen in code:")
        actions = vocab_dir / "actions.txt"
        newcomers = vocab_dir / "newcomers.txt"
        check(actions.exists() and "welcome = adopt" in actions.read_text("utf-8"),
              "actions.txt seeded with 'welcome = adopt'")
        check(newcomers.exists(),
              "newcomers.txt seeded (the 'someone new' word list)")
        with actions.open("a", encoding="utf-8") as fh:
            fh.write("\nrehome = adopt\n")
        with newcomers.open("a", encoding="utf-8") as fh:
            fh.write("\na wee one\n")
        check("which animal" in _reply(park, "rehome").lower(),
              "a hand-added 'rehome = adopt' works next turn (no restart)")
        check("which animal" in _reply(park, "adopt a wee one").lower(),
              "a hand-added newcomer phrase 'a wee one' works next turn")

        print("\n" + "=" * 52)
        if _failures:
            print(f"FAILED: {len(_failures)} check(s) regressed:")
            for f in _failures:
                print("  - " + f)
            return 1
        print("ALL CHECKS PASSED -- no dead-ends; keeper words land; all editable.")
        return 0
    finally:
        t.set_vocab_dir(None)
        import shutil
        shutil.rmtree(vocab_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
