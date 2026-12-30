"""How much machinery there is, and it may only go DOWN.

WHAT THIS IS FOR
----------------
Sage, 2026-09-07, on the plan to grow a new model alongside the old one:

    "The thing is, I don't want the code to blow up in size over that. Cause
     you and I both know that's what claude's automaticly going to reach for"

Correct, and "I'll be careful" is worthless from a maintainer who will not be
the one to notice. The default instinct is an adapter layer, a compatibility
shim, the old path kept "just in case", two ways to do everything, and the
file quietly doubles. So this is a ratchet instead of a promise.

**RATCHET: `MAX_MACHINERY` is 14807, and may only go DOWN.**

(29 Dec 2026: up once, from 14652, on the keeper's yes, for eggs, cocoons, seeds and twins.)

The bargain it enforces is the one `what-a-file-can-say.md` set for this idea
before any of it was built, and which had already been forgotten once: *the
feature pays for itself by deleting code rather than adding it.* Every step of
moving the park's rules into files has to be paid for by removing the thing it
replaces, IN THE SAME CHANGE. A step that cannot be paid for does not ship
quietly -- it becomes a conversation with the keeper.

It would already have caught something. The measure layer (2026-09-06) made
the engine bigger and deleted nothing, because nothing was migrated onto it
yet. Under this rule that would have been a conversation rather than a commit.

WHAT IT COUNTS, AND WHY NOT LINES
---------------------------------
Statements, via the syntax tree -- roughly "how many things the code actually
does". NOT lines, and this matters:

* **comments and docstrings are free.** This codebase's comments carry the
  reasoning, the bugs that were found, and the decisions that must not be
  undone; several of them are the only record of why something is the way it
  is. A guard that made explaining things expensive would be actively harmful.
* formatting, blank lines and line-wrapping do not move the number, so it
  cannot be gamed by reflowing and cannot be tripped by tidying.

Only the shipped modules (`tff_*.py`) are counted. `dev/` is deliberately
outside it: smokes are the safety net, and a rule that made writing one
expensive would be the worst possible trade for this project.

HOW A PERSON CHECKS THIS
------------------------
Not "is the architecture cleaner". Just: **did the number go down.** That is
the whole point of the shape -- it is legible to somebody who cannot read the
code, and there is no wriggling.

Run from project root:   python dev/engine_size_smoke.py    Exit 0 = clean.
"""

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

# May only go DOWN. Do not raise it to make a change fit -- that is the one
# move this file exists to prevent. If a step genuinely cannot be paid for,
# say so to the keeper and let them decide.
MAX_MACHINERY = 14807

_failures = []


def check(cond, label, sample=""):
    if cond:
        print("  ok   " + label)
    else:
        print("  FAIL " + label + (("  (got: %r)" % (sample,)) if sample else ""))
        _failures.append(label)


def machinery(source):
    """How many things this source actually DOES.

    Every statement in the syntax tree, minus the bare-string ones, which are
    docstrings -- prose, not machinery. Walking the tree rather than counting
    lines is what makes comments free and makes reflowing invisible.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    total = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt):
            continue
        if (isinstance(node, ast.Expr)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            continue                        # a docstring
        total += 1
    return total


def measure():
    """(total, [(count, filename), ...]) across the shipped modules."""
    rows = []
    for path in sorted(ROOT.glob("tff_*.py")):
        got = machinery(path.read_text(encoding="utf-8"))
        if got is None:
            continue
        rows.append((got, path.name))
    return sum(n for n, _ in rows), rows


total, rows = measure()

print("machinery in the shipped modules: %d statements" % total)
print()
for n, name in sorted(rows, reverse=True)[:6]:
    print("  %6d  %s" % (n, name))
print("  %6d  ...and %d more" % (sum(n for n, _ in sorted(rows, reverse=True)[6:]),
                                 max(0, len(rows) - 6)))
print()

check(bool(rows) and total > 0,
      "the shipped modules were actually found and read (%d of them)" % len(rows),
      len(rows))


# ------------------------------------------------------ the ratchet itself

if total > MAX_MACHINERY:
    check(False,
          "holding at %d; this change ADDS %d statements. Pay for it by "
          "deleting what it replaces, in the same change -- or ask the keeper. "
          "Do NOT raise MAX_MACHINERY."
          % (MAX_MACHINERY, total - MAX_MACHINERY), total)
elif total < MAX_MACHINERY:
    print("  ok   down from %d to %d -- please set MAX_MACHINERY = %d."
          % (MAX_MACHINERY, total, total))
else:
    print("  ok   holding at %d; nothing grew" % MAX_MACHINERY)


# ------------------------------------------------------ the controls

# Rule 7: a checker that has never been seen to report a failure is not a
# checker. Prove each half of the counting rule.

planted = machinery("a = 1\nb = 2\nif a:\n    c = 3\n")
check(planted == 4,
      "control: plain statements are counted -- four here", planted)

free = machinery('"""A module docstring."""\n# a comment\n\n\na = 1\n')
check(free == 1,
      "control: a docstring and a comment cost NOTHING, so explaining "
      "yourself stays free", free)

reflowed_a = machinery("x = foo(1, 2, 3)\n")
reflowed_b = machinery("x = foo(\n    1,\n    2,\n    3,\n)\n")
check(reflowed_a == reflowed_b == 1,
      "control: re-wrapping a line does not move the number, so this cannot "
      "be gamed by reflowing and cannot be tripped by tidying",
      (reflowed_a, reflowed_b))

grew = machinery("a = 1\n") < machinery("a = 1\nb = 2\n")
check(grew, "control: adding a real statement really does raise it")

# And that the dev/ tree is outside it -- a rule that made writing a smoke
# expensive would be the worst possible trade for this project.
check(not any(name.startswith("_") or "smoke" in name for _n, name in rows),
      "control: the smokes are NOT counted, so the safety net stays free",
      [name for _n, name in rows if "smoke" in name])


print()
if _failures:
    print("FAILURES: %d" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS -- the machinery did not grow.")
