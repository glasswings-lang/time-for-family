"""thing_slot_smoke - a phrasing rule that says <thing> actually fires.

`park_words/phrasings.txt` offers the keeper a set of slots to write rules with,
and its own seed text lists `<thing>` among them:

    #   <thing>     something from your pockets

Every slot is gated by `tff_play._phrase_check`, which asks the game's own
resolver whether those words really are that kind of thing. For `<thing>` that
gate answered **False for everything**, including items the player was holding,
so any rule using `<thing>` silently never fired. Found 2026-08-31 while moving
the front door into its own bucket -- by asking what a `_resolve_gift_item`
reach was doing in the parser at all.

The cause, and it is worth keeping because the shape recurs:

    _resolve_gift_item(phrase, stock)      <- the definition
    _resolve_gift_item(state, p)           <- the call

Two arguments the wrong way round. The park state is not a phrase, so the
resolver's first line raised AttributeError, `_phrase_check`'s own
`except Exception: return False` swallowed it, and the gate answered a calm,
confident no. Beside it sat `if "_resolve_gift_item" in globals()`, which could
only be False if the module had been half-imported -- a guard that made a broken
call look like a defensive one.

**This is the worst failure shape in this project**: the keeper writes a line in
a word file exactly as documented, nothing happens, and the reasonable
conclusion is that word files do not work. Nothing crashed and no test failed.

WHAT THIS PINS:
  1. `_phrase_check` says YES to a thing the player is actually holding.
  2. A rule written with `<thing>` fires end to end and the item changes hands.
  3. It still says no to something the player has not got, so the gate is a
     gate and not a rubber stamp.

Check 1 and 3 are a pair on purpose: "returns True" alone would also be true of
a check that had been replaced by `return True`.

Verified failing on the pre-fix code: the rule did not fire and the park
answered "I don't know the word 'bestow'".

Run from project root:   python dev/thing_slot_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import re
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_UD = _sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402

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
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_thing_")) / "p.json")
    t.command(save, "look")
    t.command(save, "dig 400")

    # The keeper writes a rule using the slot the seed text offers them.
    f = pathlib.Path(_UD) / "text" / "park_words" / "phrasings.txt"
    f.write_text(f.read_text(encoding="utf-8")
                 + "\nbestow <thing> upon <creature> = give <thing> to <creature>\n",
                 encoding="utf-8")

    # Somewhere to live, and somebody to give to. Digging is rate-limited, so
    # build through a retrying helper rather than a loop that quietly gives up.
    for _ in range(20):
        if "built" in t.command(save, "build an indoor room called the nook").lower():
            break
        t.command(save, "dig 400")
    t.command(save, "adopt cat into the nook")
    t.command(save, "dig 400")

    roll = t.command(save, "list the nook")
    names = re.findall(r"^\s*-\s*([A-Za-z][A-Za-z'\- ]*?)\s+-\s", roll, re.M)
    things = t.command(save, "things")
    items = [ln.strip(" -").split(" (")[0].strip()
             for ln in things.splitlines() if ln.strip().startswith("- ")]
    # Pick a thing whose name shares no WORD with any other thing in the
    # pockets. The resolver matches on containment, so "bell on a string"
    # beside "rusted bicycle bell" is genuinely ambiguous on the word "bell" --
    # and the slot matcher probes short spans before long ones, so it asks the
    # question before it ever reaches the full name. That is the resolver doing
    # its job, but it made this smoke depend on what a random dig turned up:
    # it passed for hours and then failed on a run that dug up two bells.
    # A test that needs a specific shape of input has to CHOOSE that input.
    def unambiguous(cands):
        for c in cands:
            words = set(c.lower().split())
            if not any(words & set(o.lower().split())
                       for o in cands if o != c):
                return c
        return None
    item = unambiguous(items)
    check(bool(names) and bool(item),
          "test setup: a creature to give to, and a thing with a distinct name",
          (names[:1], items))
    if not (names and item):
        return 1
    who = names[0]

    state = t._load(save)
    check(t._phrase_check(state, "thing", item) is True,
          "the gate says YES to a thing actually in your pockets", item)
    check(t._phrase_check(state, "thing", "a thing nobody owns") is False,
          "and still says NO to something you have not got")

    reply = t.command(save, f"bestow {item} upon {who}")
    check(who in reply and item in reply and "don't know the word" not in reply,
          "a rule written with <thing> fires, and the item changes hands",
          reply[:160])

    # And a name that really is ambiguous must ASK rather than dead-end. This
    # is the case that made this smoke flaky, pinned deliberately instead of
    # avoided: the rule still reaches the resolver, and the resolver still gets
    # to ask its question.
    # A word that appears in TWO different item names -- found by counting, not
    # by intersecting the first two "shares a word with something" items, which
    # is what the first version did. Those two can each overlap a DIFFERENT
    # third item, giving an empty intersection and an IndexError on one run in
    # four. Wrong for the same reason the check above was: it assumed a shape
    # of the random haul instead of looking for it.
    counts = {}
    for c in items:
        for w in set(c.lower().split()):
            counts.setdefault(w, []).append(c)
    # Longest first, and never a little word. Sorted alphabetically this
    # picked "a" -- shared by "bell on a string" and half the pockets -- and
    # the gate strips articles before resolving, so it correctly said no and
    # the test called that a bug. Twice now this smoke has failed by
    # assuming a shape of the random haul instead of choosing one.
    ambiguous_words = sorted((w for w, owners in counts.items()
                              if len(owners) > 1 and len(w) > 3
                              # "stone" is a thing of its own, so it's clear.
                              and w not in owners),
                             key=len, reverse=True)
    if ambiguous_words:
        word = ambiguous_words[0]
        amb = t.command(save, f"bestow {word} upon {who}")
        check("don't know the word" not in amb
              and ("did you mean" in amb.lower() or "which" in amb.lower()
                   or "haven't got" in amb.lower()),
              "an ambiguous thing-name is asked about, not refused as a bad word",
              amb[:160])

    print()
    if _failures:
        print("FAILED: " + "; ".join(_failures))
        return 1
    print("A <thing> rule fires, and the gate is still a gate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
