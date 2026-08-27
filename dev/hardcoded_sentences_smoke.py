"""A RATCHET on whole sentences the park says that nobody can reword.

The rule this defends is the keeper's, and it is the one the whole park_words and
announcements design exists for: every player-visible word is theirs to change,
in plain text, without opening a .py file. They are a non-coder. Wording is the
part of this project they CAN direct, and hard-coding it takes that away.

Two guards already stand near this one, and between them they left a door open
the width of a barn:

  * announcement_registry_smoke checks every line that goes through `_say`
    is registered -- so it only ever sees lines already halfway to being
    editable. A sentence that never calls `_say` is invisible to it.
  * vocab_surfacing_smoke walks the syntax tree for bags of WORDS -- verb
    lists, name lists, room-type words. A prose sentence is not a word list,
    so it is invisible to that one too.

Which means a plain `return f"Topped up {label} in {where}."` sails past both,
forever, and the park says it to their every day of their life with nowhere to go
and change it. When this check was first written there were 131 of them:

    "Topped up water in the cat house."
    "Built Indoor 1 (an indoor room, 4 slots). It can house: ..."
    "There's no one in the barn to pet yet."
    "The pairs here are past breeding age now - they've earned a peaceful
     retirement, so there'll be no more litters from them."

Not one of those appears in announcements.txt. Editing that file cannot reach
them. There was no error, no warning, and no way to find out except by trying
and being quietly disappointed.

HOW TO CLEAR ONE. Give the sentence a key in DEFAULT_ANNOUNCEMENTS (plus its
placeholder line in _ANNOUNCEMENT_DOCS), then call it through `_say(key,
"<the same wording>", ...)`. The code default stays as the backstop, so
nothing can end up empty. Then lower MAX_HARDCODED by one. Same shape as the
vocabulary backlog, which went 50 -> 0 the same way.

THE NUMBER MAY ONLY GO DOWN. Never raise it to make a run pass -- raising it
is the act of taking one more sentence out of their hands.

This counts sentences, not perfection. A string that is punctuation, a format
fragment, a debug line or a docstring is skipped; anything shaped like a thing
you would SAY to a person is counted. It will occasionally count something
that never reaches a player. That is the right way round for a ratchet: it
errs toward making us look.

Run from the project root:   python dev/hardcoded_sentences_smoke.py
Reads source only; touches nothing. Exit 0 = clean.
"""

import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_announcements as A  # noqa: E402

# Every module that talks to a player. A module missing from here is a place
# the rule stops applying -- which is exactly how the vocabulary backlog stayed
# hidden at "4" for months while the real number was 50.
# 2026-08-26: this list went stale the moment tff_play was split into buckets,
# and the count "fell" 71 -> 43. Twenty-eight hard-coded sentences had not been
# fixed; they had moved into files this tuple did not name. It was one keystroke
# from being locked in as an improvement. Third instance the same day, after
# raw_phrase_smoke and verb_leak_smoke -- see dev/blind_spot_smoke.py, which now
# exists so a fourth cannot happen quietly.
# Found by GLOB, never by hand. A hand-written list goes stale the day a new
# module appears -- and on 2026-08-26 four smokes in this suite did exactly
# that at once, three of them reporting improvements that had not happened
# because the code they counted had walked into files they did not name.
# `tff_play*.py` catches every bucket, including ones nobody has thought of
# yet. Nothing to remember, nothing to forget.
SPEAKING = tuple(sorted(
    [p.name for p in ROOT.glob("tff_play*.py")]
    + ["tff_server.py", "tff_carer.py", "tff_aliases.py", "tff_client.py"]))

# Measured 2026-08-09, the day the hole was found; re-measured 2026-08-10
# with a truer ruler (see the note below the scan). Only ever lower this.
MAX_HARDCODED = 71

# Looks like something you'd say to a person: starts like a sentence, is long
# enough not to be a fragment, and ends on real punctuation.
#
# THE SCAN WAS WIDENED the same day, before the number had time to settle into
# a habit. The first version required a capital letter at the front, which
# silently excused every sentence beginning with somebody's NAME -- and this is
# a game about animals with names, so there were 26 of them:
#
#     "{name} has set off for the wild."
#     "{name} is a baby still nursing - move its mother instead..."
#     "{room} doesn't accept {creatures}."
#
# 123 -> 149 on the day it widened. Nothing regressed; the debt was always
# there and the ruler was short. Same lesson as vocab_surfacing_smoke, whose
# real backlog turned out to be 50 when it had been reporting 4: DO NOT narrow
# the scan to bring the number down.
# WIDENED AGAIN 2026-08-10, after the keeper asked the right question: were these
# found by reading, or by a script? By a script, and they are right that scripts
# and prose are a poor match. So the list this produces was read by hand, all
# 106 of what a deliberately over-wide net caught beyond it, and three more
# blind spots turned up:
#
#   * a sentence inside brackets -- "(Say 'back' to redo the last one.)" --
#     ends on ')' and so failed the "ends in punctuation" test;
#   * a sentence ending in a placeholder -- "{name} settles under your
#     hand.{beat}" -- same;
#   * every HEADING. "Animals in your park:", "Expecting babies soon:",
#     "Care meters, by kind of room:", "Kinds of room you can build:". Those
#     are words on their screen as much as any sentence is, and all eighteen
#     descriptions of their own word files were among them.
#
# The net is now over-inclusive on purpose: it also catches the tail-half of a
# sentence built by joining strings, and counts it separately from its head.
# That inflates the number, and it is the right way round -- this file says so
# a few lines up. A ratchet that errs toward making us look is doing its job;
# one that errs the other way is how 4 hid 50.
_CODEISH = re.compile(r"\\b|\(\?:|\(\?!|\\[dswDSW]|^#")


def looks_said(text):
    """True when `text` reads like something the park says to a person."""
    if not text or _CODEISH.search(text):
        return False
    if len(text) < 16 or " " not in text:
        return False
    # ignore trailing brackets, quotes and placeholders when looking for the end
    tail = re.sub(r"(\{[^}]*\}|%[sd]|[)\"'\s])+$", "", text)
    if re.search(r"[.!?]$", tail):
        return True
    if text.endswith(":") and len(text) > 18:
        return True
    return len(text) > 40


_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


# Helpers that take a key and a default and hand both straight to `_say`. A
# sentence passed to one of these is as editable as one passed to `_say`
# itself, and counting it would be a false alarm -- the four milestone callouts
# ("{who} is beloved now!", "{who} and 3 others are settled now.") arrive here.
#
# Kept as a short named list rather than inferred, because "does this function
# eventually reach _say" is a question about the whole call graph and a wrong
# guess in the generous direction silently excuses a real hard-coded line.
# Add one only after reading its body. Found with:
#     the first argument to _say is a variable, not a literal
# _hint_text (tff_carer) and _line (tff_aliases) are the same idea one module
# out: those two are neither the text layer nor the GUI, so they look the line
# up through tff_announcements directly and keep the code wording as the
# fallback. A sentence handed to either is as editable as one handed to _say.
FORWARDERS = ("_crossing_callout", "_hint_text", "_line")


def _editable_strings(tree):
    """Strings handed to `_say` / `_ask_prompt` -- already the player's.

    Also `("some_key", "the wording")` pairs, where the first half is a
    REGISTERED announcement key. Several replies are chosen from a table --
    the nine reasons a room can't breed, say -- and the table can't call
    `_say` for every row: `_say` notes the key of each line it produces, so
    building all nine would tell the play log that one breed refused nine
    different ways. The table therefore holds the key beside its wording and
    only the chosen row is spoken. That sentence is as editable as any other,
    and requiring the first half to be a real key is what keeps this from
    excusing any old two-string tuple."""
    out = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in ("_say", "_ask_prompt") + FORWARDERS):
            for arg in node.args:
                for sub in ast.walk(arg):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                        out.add(id(sub))
        elif isinstance(node, ast.Tuple) and len(node.elts) == 2:
            first, second = node.elts
            if (isinstance(first, ast.Constant) and isinstance(first.value, str)
                    and isinstance(second, ast.Constant)
                    and isinstance(second.value, str)
                    and first.value in A.DEFAULT_ANNOUNCEMENTS):
                out.add(id(second))
    return out


def _docstrings(tree):
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef,
                             ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if (isinstance(first, ast.Expr)
                    and isinstance(first.value, ast.Constant)
                    and isinstance(first.value.value, str)):
                out.add(id(first.value))
    return out


def hardcoded(path):
    """Distinct player-shaped sentences in `path` that never reach the words
    file. An f-string counts as its skeleton, so two spellings of the same
    sentence with different variables in it are one sentence, not two."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    skip = _editable_strings(tree) | _docstrings(tree)
    found = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in skip):
            text = node.value.strip()
            if looks_said(text):
                found.add(re.sub(r"\{[^}]*\}|%[sd]", "{}", text))
        elif isinstance(node, ast.JoinedStr) and id(node) not in skip:
            text = "".join(
                p.value if isinstance(p, ast.Constant) else "{}"
                for p in node.values).strip()
            if looks_said(text):
                found.add(text)
    return found


def main():
    per_file = {name: hardcoded(ROOT / name) for name in SPEAKING}
    total = sum(len(v) for v in per_file.values())

    print(f"\nsentences the park says that nobody can reword: {total}\n")
    for name, found in per_file.items():
        if found:
            print(f"  {len(found):4}  {name}")

    # A ratchet that cannot see a breach passes forever and teaches everyone
    # to trust it. Plant one and confirm it is caught, before believing the
    # number above. (orphan_messages_smoke does the same, for the same reason.)
    planted = ROOT / "dev" / "_hardcoded_guard_planted.py"
    planted.write_text(
        'def reply():\n    return "This line is not in the words file at all."\n',
        encoding="utf-8")
    try:
        caught = bool(hardcoded(planted))
    finally:
        planted.unlink()
    check(caught, "positive control: a planted hard-coded sentence is spotted")

    if total > MAX_HARDCODED:
        new = total - MAX_HARDCODED
        check(False, f"{new} NEW hard-coded sentence(s) -- {total} > {MAX_HARDCODED}")
        print("\n        A sentence in the code is a sentence the keeper cannot")
        print("        reword. Give it a key in DEFAULT_ANNOUNCEMENTS and say")
        print("        it through _say(key, \"<same wording>\"). Do not raise")
        print("        MAX_HARDCODED to make this pass.")
    elif total < MAX_HARDCODED:
        check(True, f"down from {MAX_HARDCODED} to {total}")
        print(f"        Please set MAX_HARDCODED = {total} in this file.")
    else:
        check(True, f"holding at {MAX_HARDCODED}; none of them is new")

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        return 1
    print("ALL PASS -- the backlog of unreachable wording did not grow.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
