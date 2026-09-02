"""The numbers CLAUDE.md quotes for a ratchet must be the numbers in the code.

On 2026-08-19 three of the five ratchet figures in CLAUDE.md were wrong:

    MAX_GUESSING      code 10    doc said 41
    MAX_HARDCODED     code 72    doc said 207
    ALLOWED_ORPHANS   code 48    doc said 123 of 359

The first one had a second source. raw_phrase_smoke's own docstring opened
with "THE NUMBER THIS GUARDS IS 41" while its own constant twenty lines down
said 10 -- the headline was never updated when thirteen verbs were converted.
A session read the headline, believed it, and copied it into CLAUDE.md.

Why this is worth a guard rather than more care. A ratchet written down four
times looser than it really is invites the next session to "lower" 41 to 20,
count it as progress, and actually raise it by ten. The ratchet's own smoke
would catch that -- but only AFTER the doc had already pointed them the wrong
way, and CLAUDE.md is what gets read *before* anything is run. Every other
invariant in this project is machine-checked precisely because remembering
does not scale; the file that records the invariants was the one part still
running on somebody noticing.

Two checks, from one idea -- a number stated about a ratchet is a claim, and
a claim can be checked:

  A. If CLAUDE.md calls a smoke a ratchet, that smoke's ratchet constants must
     each appear, as a number, in its entry. Catches a doc that quietly stops
     mentioning the real figure (the orphan entry said only 123 of 359).

  B. Any number a *claim phrase* introduces -- "the number is N", "holding at
     N", "ratchets this at N", "THE NUMBER THIS GUARDS IS N" -- must equal one
     of that smoke's ratchet constants, whether the phrase is in CLAUDE.md or
     in the smoke's own docstring. Catches both halves of the raw_phrase bug.

Deliberately NOT a check that every integer in an entry matches something:
those entries carry real prose with real numbers in it ("a third of the file",
"26 of them", "123 of 359" kept as history). Only phrases that announce a
ratchet's value are read as claims about it.

Imports no game module, so it needs no sandbox -- it reads files and parses
syntax trees, nothing else.

Run from project root:   python dev/ratchet_numbers_smoke.py
Exit 0 = clean.
"""

import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dev"))
import _sources  # noqa: E402 -- the one place that knows which
#                                files a source-reading smoke reads
DEV = ROOT / "dev"
_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  ({sample})" if sample else ""))
        _failures.append(label)


# A name that means "this many, and it may only go down".
_RATCHET_NAME = re.compile(r"^(MAX_|ALLOWED_)[A-Z0-9_]+$")

# Phrases that ANNOUNCE a ratchet's value. Kept narrow on purpose: an entry is
# prose, and a scanner that reads every integer as a claim would fail on the
# first sentence that said "twice" with a digit.
_CLAIM = re.compile(
    r"(?:number this guards is|the number is|ratchets?(?: this)? at"
    r"|holding at|pinned at|currently)\s*\**\s*(\d+)", re.I)


def ratchet_constants(path):
    """{name: value} for module-level MAX_*/ALLOWED_* integers in a smoke."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return {}
    out = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if (isinstance(target, ast.Name)
                    and _RATCHET_NAME.match(target.id)
                    and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, int)
                    and not isinstance(node.value.value, bool)):
                out[target.id] = node.value.value
    return out


def docstring_of(path):
    try:
        return ast.get_docstring(
            ast.parse(path.read_text(encoding="utf-8", errors="replace"))) or ""
    except SyntaxError:
        return ""


def claude_entries():
    """{smoke filename: [every CLAUDE.md block that mentions it]}.

    The smoke list writes one long unwrapped line per entry, but the parser-
    conventions section wraps its bullets across several lines -- and reading
    only the first line there loses the number. (Found by this smoke, on its
    first run: it reported vocab_surfacing as undocumented when 'Currently
    **0**' was sitting two lines below the filename.)

    So a block runs from the line naming the smoke until the next top-level
    bullet, the next heading, or a blank line.

    EVERY mention, not just the first. A smoke can be named in more than one
    place -- hardcoded_sentences is described in "Design values to preserve"
    AND in the smoke list -- and keeping only the first hid a wrong number in
    the second. (Found by running this smoke against the real mistakes it was
    written for: it caught three of the four, and the one it missed was the
    one with two entries.)
    """
    # CLAUDE.md AND every doc under docs/, found by GLOB.
    #
    # It was CLAUDE.md alone until 2026-08-26, the day that file was cut from
    # 447 lines to 198 and the whole test section -- every ratchet number in
    # it -- moved to docs/TESTING.md. Left as it was, this smoke would have
    # found nothing to check and passed, silently, on an empty set. That is the
    # exact blindness three OTHER smokes suffered the same day when six modules
    # moved out from under their hand-written file lists. Glob, so a document
    # moving cannot make a checker go quiet.
    out = {}
    lines = []
    for doc in _sources.docs():
        lines += doc.read_text(encoding="utf-8", errors="replace").splitlines()
    for i, line in enumerate(lines):
        for m in re.finditer(r"dev/([a-z0-9_]+_smoke)\.py", line):
            name = m.group(1) + ".py"
            block = [line]
            for nxt in lines[i + 1:]:
                if (not nxt.strip() or nxt.startswith("- ")
                        or nxt.startswith("#") or nxt.lstrip().startswith("- `dev/")
                        # A MARKDOWN TABLE ROW IS ITS OWN ENTRY. Added
                        # 2026-08-31, when docs/TESTING.md gained a generated
                        # index of every smoke as a table. A row is neither a
                        # blank line nor a bullet, so a block starting at one
                        # row ran to the end of the table -- swallowing every
                        # other smoke's row with it. That made the entry for
                        # `fumble_smoke` contain the word "ratchet" (from a
                        # different row) while not containing 6000, and four
                        # ratchets reported as undocumented when all four were
                        # documented correctly a few lines above.
                        or nxt.lstrip().startswith("|")):
                    break
                block.append(nxt)
            out.setdefault(name, []).append("\n".join(block))
    return out


def audit():
    """Every disagreement between a ratchet constant and a number claimed
    about it. Returns a list of plain-English problems."""
    problems = []
    entries = claude_entries()
    for path in sorted(DEV.glob("*_smoke.py")):
        if path.name == pathlib.Path(__file__).name:
            continue
        consts = ratchet_constants(path)
        if not consts:
            continue
        values = set(consts.values())
        blocks = entries.get(path.name, [])

        # A -- if a block calls it a ratchet, that block must state its number.
        for n, entry in enumerate(blocks, 1):
            if "ratchet" not in entry.lower():
                continue
            numbers_in_entry = set(int(x) for x in re.findall(r"\d+", entry))
            where = f"CLAUDE.md entry {n} of {len(blocks)}"
            for name, val in sorted(consts.items()):
                if val not in numbers_in_entry:
                    problems.append(
                        f"{path.name}: {name} is {val}, and {where} "
                        f"never says {val}")

        # B -- any number a claim phrase introduces must be one of them.
        texts = [(f"CLAUDE.md entry {n} of {len(blocks)}", b)
                 for n, b in enumerate(blocks, 1)]
        texts.append((path.name + " docstring", docstring_of(path)))
        for where, text in texts:
            for claimed in _CLAIM.findall(text or ""):
                if int(claimed) not in values:
                    problems.append(
                        f"{path.name}: {where} claims {claimed}, but the "
                        f"constants are "
                        + ", ".join(f"{k}={v}" for k, v in sorted(consts.items())))
    return problems


def main():
    print("ratchet constants found:")
    total = 0
    for path in sorted(DEV.glob("*_smoke.py")):
        if path.name == pathlib.Path(__file__).name:
            continue
        for name, val in sorted(ratchet_constants(path).items()):
            print(f"   {name:20} = {val:<6} {path.name}")
            total += 1
    check(total >= 5,
          f"the scanner finds ratchet constants at all ({total} of them) -- "
          "a scan that matches nothing passes forever", f"found {total}")

    # --- controls, before believing the result ---------------------------
    print("\ncontrols")
    planted_doc = ("- `dev/pretend_smoke.py` — a RATCHET on nonsense. "
                   "The number is 99 and may only go DOWN.")
    check(_CLAIM.findall(planted_doc) == ["99"],
          "the claim reader spots a stated number in a doc entry",
          str(_CLAIM.findall(planted_doc)))
    prose = ("It has been re-measured twice, excusing 26 of them, and "
             "roughly 40 were cleared. It was a third of the file (123 of 359).")
    check(_CLAIM.findall(prose) == [],
          "and reads ordinary prose numbers as prose, not as claims -- "
          "otherwise every entry would fail on its own history",
          str(_CLAIM.findall(prose)))

    # --- the real audit ---------------------------------------------------
    print("\nevery ratchet, code against what is written about it")
    problems = audit()
    for p in problems:
        print("    " + p)
    check(not problems,
          "every stated number matches its constant, in CLAUDE.md and in the "
          "smoke's own docstring",
          f"{len(problems)} disagreement(s)")

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        print("\nFix the number, don't loosen the check. If a ratchet moved,")
        print("the doc moves with it -- that is the whole point.")
        return 1
    print("All ratchet numbers agree with the code.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
