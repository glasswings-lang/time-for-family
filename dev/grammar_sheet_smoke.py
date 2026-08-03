"""grammar_sheet_smoke - the readable sheet has to stay true.

tff_grammar.py holds one row per verb: what it takes, and an example. It prints
as docs/grammar.txt, which is the first artifact in this project a non-coder can
read to check the design. Rozaya, on the ratchet built earlier the same day:

    "The counter also lets through patches. It doesn't check *how* we got here.
     it checks *if we got there*."

A sheet answers that -- but only while it's true. A description of the code can
drift out of date silently, and a stale sheet is worse than none, because it
looks like documentation. So this holds it honest three ways:

  1. every verb the game dispatches has a row, and every row names a real verb
     -- a new verb cannot be added without appearing on the sheet;
  2. every row's EXAMPLE is run against a real park, and must not come back
     "I don't understand" or "I don't know the word" -- a shape that stops
     being true is caught by the game itself;
  3. docs/grammar.txt matches what the table renders now, so the committed sheet
     is never behind the code.

What it CANNOT check yet: that a slot's declared type is the type the verb
actually resolves. The verbs still parse for themselves (dev/raw_phrase_smoke.py
counts 41 places). That check becomes possible when they read their slots from
the table instead -- and at that point this file should grow a fourth item.

Regenerate the sheet with:   python tff_grammar.py > docs/grammar.txt
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_grammar  # noqa: E402
import tff_play  # noqa: E402
import tff_vocab  # noqa: E402

SHEET = ROOT / "docs" / "grammar.txt"
WHO = "tester"

# Replies that mean the game did not understand the shape at all. A refusal
# ("you need 2 more sticks") is a fine answer to an example -- it means the verb
# parsed and the world said no. Not understanding is the failure.
NOT_UNDERSTOOD = (
    "i don't know the word", "i didn't understand", "i don't understand",
    "i didn't catch a command",
)


def _stock_the_park(save):
    """A throwaway park with one room and one animal, for the examples to use.

    Returns (room_name, creature_name), or (None, None). Digging is a dice roll
    and a fresh park is empty, so keep trying rather than assuming one pass is
    enough -- a scenario that silently fails to exist makes every check below
    pass for the wrong reason.
    """
    import random
    tff_play.command(save, "go to the park", who=WHO)
    for attempt in range(16):
        random.seed(attempt)
        tff_play.command(save, "dig 100", who=WHO)
        reply = tff_play.command(save, "build an indoor room", who=WHO)
        if "can't build" not in reply.lower():
            break
    tff_play.command(save, "adopt cats", who=WHO)
    st = tff_play._load(save)
    for r in st.get("rooms", []):
        for c in r.get("creatures", []):
            return r.get("name"), c.get("name")
    return None, None


def _dispatched_groups():
    """Every verb group tff_play actually branches on, read from its syntax."""
    src = (ROOT / "tff_play.py").read_text(encoding="utf-8", errors="replace")
    body = src[src.find("def _run_command("):]
    groups = set(re.findall(r'_g\s*==\s*"([a-z_]+)"', body))
    for inner in re.findall(r"_g in \(([^)]*)\)", body):
        groups |= set(re.findall(r'"([a-z_]+)"', inner))
    # handled before the main chain, but just as real
    groups |= set(re.findall(r'verb_word_map\(\)\.get\(verb\) == "([a-z_]+)"', src))
    return groups


def main():
    fails = []
    known = set(tff_vocab.verb_word_map().values())
    table = set(tff_grammar.VERBS)

    # 1. completeness, both directions
    dispatched = _dispatched_groups()
    if not dispatched:
        print("FAIL - couldn't read the dispatch table out of tff_play.py, so "
              "this smoke is NOT reporting that the sheet is complete.")
        return 1
    for group in sorted(dispatched - table):
        fails.append(f"the game dispatches {group!r} but it has no row in "
                     f"tff_grammar.VERBS -- it would be missing from the sheet")
    for group in sorted(table - known):
        fails.append(f"tff_grammar.VERBS has a row for {group!r}, which isn't a "
                     f"verb the game knows")

    # 2. every example still works -- against a real park, for real.
    save = _sandbox.save_path("grammar.json")
    room, creature = _stock_the_park(save)
    if not room or not creature:
        print("FAIL - couldn't build a park with a room and an animal in it, "
              "so the examples below prove nothing.")
        return 1
    fill = {"room": room, "creature": creature, "animal": "cat"}

    for group in sorted(table):
        example = tff_grammar.VERBS[group].get("example")
        if not example:
            fails.append(f"{group!r} has no example, so nothing checks its shape")
            continue
        try:
            example = example.format(**fill)
        except (KeyError, IndexError):
            fails.append(f"{group!r}: example {example!r} uses a placeholder "
                         f"this smoke doesn't fill in")
            continue
        try:
            reply = tff_play.command(save, example, who=WHO)
        except Exception as exc:                      # pragma: no cover
            fails.append(f"{group!r}: example {example!r} raised "
                         f"{type(exc).__name__}: {exc}")
            continue
        low = (reply or "").lower()
        # "Say: rename <creature or room> to <new name>" is the game telling
        # you the SHAPE is wrong -- which is precisely what this check is for,
        # and it slipped through at first because it isn't a refusal and isn't
        # an unknown word. Measured: breaking rename's example to 'rename X
        # into Y' and give's to 'give X a pebble' both passed until this went
        # in. Keyed on the example's own first word, so a verb reached by a
        # synonym ('remember' for nickname) is matched too.
        typed = example.strip().split(" ")[0].lower()
        if not low.strip():
            fails.append(f"{group!r}: example {example!r} answered with nothing")
        elif any(m in low for m in NOT_UNDERSTOOD):
            fails.append(f"{group!r}: example {example!r} isn't understood any "
                         f"more -- the shape on the sheet has gone stale: "
                         f"{reply[:100]!r}")
        elif f"say: {typed}" in low and not tff_grammar.VERBS[group].get("prompts"):
            fails.append(f"{group!r}: example {example!r} was answered with the "
                         f"verb's own syntax help, which means the shape on the "
                         f"sheet is not the shape the verb wants: {reply[:100]!r}")
        tff_play.command(save, "cancel", who=WHO)   # never leave a walkthrough open

    # 3. the committed sheet matches the table
    rendered = tff_grammar.render_sheet(tff_vocab.verb_word_map())
    if not SHEET.exists():
        fails.append(f"{SHEET.relative_to(ROOT)} doesn't exist -- regenerate it: "
                     f"python tff_grammar.py > docs/grammar.txt")
    else:
        on_disk = SHEET.read_text(encoding="utf-8")
        if on_disk.replace("\r\n", "\n") != rendered.replace("\r\n", "\n"):
            fails.append(f"{SHEET.relative_to(ROOT)} is out of date -- the sheet "
                         f"a person reads no longer matches the table the game "
                         f"uses. Regenerate: python tff_grammar.py > "
                         f"docs/grammar.txt")

    if fails:
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print(f"OK - {len(table)} verbs, every one dispatched, every example still "
          f"understood, and docs/grammar.txt matches the table.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
