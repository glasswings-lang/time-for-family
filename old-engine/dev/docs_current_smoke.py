"""docs_current_smoke - the documentation cannot quietly fall behind the code.

WHY THIS EXISTS
---------------
The keeper, 2026-08-31, unprompted, before any of this was measured:

    "I have a funny feeling the docs, and I do mean all of them, are several
     versions of *lag*"

They were, and the measurement was worse than the hunch:

  * `docs/TESTING.md` listed **53 of 122** smokes -- 69 missing -- while
    `CLAUDE.md` described that file as "the smokes, every ratchet number".
  * `CLAUDE.md`'s module-stack block was missing three buckets AND had the
    order wrong, so the one diagram a new session reads first was a lie about
    which module may import which.
  * two ratchet constants (`MAX_LEAKS`, `MAX_VERB_TABLES`) were documented
    nowhere at all.

None of that could fail a test, so none of it did. Every one of the ten buckets
lifted that day needed four separate documents edited by hand, and the only
thing standing between "edited three of them" and a wrong note was somebody
remembering. `docs/design/` opens with the reason that matters:

    a wrong note in one of those is worse than no note

**A doc nobody can verify is a doc that will be wrong.** This makes the four
facts that rot fastest into checks.

WHAT IT PINS
------------
1. Every `tff_*.py` module appears in `docs/WHAT-EACH-FILE-DOES.md` -- the
   plain-language index the keeper is pointed at first.
2. Every `dev/*_smoke.py` appears in `docs/TESTING.md`.
3. Every counted limit in the suite (`MAX_*`, `ALLOWED_*`) is named in
   `docs/TESTING.md` **with its current value**. A ratchet cannot be loosened
   without the change surfacing in prose.
4. `CLAUDE.md`'s stack block lists exactly `dev/buckets_smoke.py`'s `STACK`, in
   the same order, so the diagram and the guard cannot disagree.

HOW THIS DIFFERS FROM dev/ratchet_numbers_smoke.py
---------------------------------------------------
That one existed first and should have been read before this was written. It
asks: **is a number STATED about a ratchet the number in the code?** -- catching
a doc that says 41 when the constant is 10. This one asks a different question:
**is the thing documented AT ALL?** `MAX_LEAKS` and `MAX_VERB_TABLES` were named
in no document anywhere, so there was no stated number to disagree with, and the
older guard was correct to say nothing about them.

They overlap on purpose and neither replaces the other: one guards the truth of
what is written, the other guards that it is written.

WHAT IT DELIBERATELY DOES NOT DO
--------------------------------
It does not check that the PROSE is true -- no test can. It checks the four
things that go stale mechanically, the ones where being out of date is a
countable fact rather than a judgement. Everything else still needs a person to
read it, which is why `docs/design/` says so at the top of every file.

Each check is paired with its own positive control, because "nothing is
missing" is equally true of a run that read no files at all -- which is the
failure this project has recorded more often than any other.

Run from project root:   python dev/docs_current_smoke.py
Reads only. Touches no park. Exit 0 = clean.
"""

import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"\n          {sample}" if sample else ""))
        _failures.append(label)


def _read(rel):
    p = ROOT / rel
    return p.read_text(encoding="utf-8") if p.exists() else ""


def main():
    modules = sorted(p.stem for p in ROOT.glob("tff_*.py"))
    smokes = sorted(p.name for p in (ROOT / "dev").glob("*_smoke.py"))
    each_file = _read("docs/WHAT-EACH-FILE-DOES.md")
    testing = _read("docs/TESTING.md")
    claude = _read("CLAUDE.md")

    # The controls first. Every check below is "nothing is missing", which a
    # run that found nothing would also satisfy.
    check(len(modules) > 20 and len(smokes) > 100 and bool(each_file)
          and bool(testing) and bool(claude),
          "control: the modules, the smokes and all three docs were actually read",
          "modules=%d smokes=%d each_file=%d testing=%d claude=%d"
          % (len(modules), len(smokes), len(each_file), len(testing), len(claude)))

    missing_mod = [m for m in modules if m not in each_file]
    check(not missing_mod,
          "every module is in docs/WHAT-EACH-FILE-DOES.md",
          "missing: " + ", ".join(missing_mod))

    missing_smoke = [s for s in smokes if s not in testing]
    check(not missing_smoke,
          "every smoke is in docs/TESTING.md",
          "missing (%d): %s" % (len(missing_smoke), ", ".join(missing_smoke[:8])))

    # --- 3. ratchet numbers -------------------------------------------------
    pat = re.compile(r"^\s*(MAX_[A-Z_]+|ALLOWED_[A-Z_]+)\s*=\s*(\d+)", re.M)
    limits = []
    for p in sorted((ROOT / "dev").glob("*_smoke.py")):
        for m in pat.finditer(p.read_text(encoding="utf-8")):
            limits.append((p.name, m.group(1), m.group(2)))
    wrong = []
    for fname, name, val in limits:
        if name not in testing:
            wrong.append("%s (%s) is documented nowhere" % (name, fname))
            continue
        # the value has to appear on a line that names the constant
        near = [ln for ln in testing.split("\n") if name in ln]
        if not any(val in ln for ln in near):
            wrong.append("%s is %s in %s, but docs/TESTING.md says otherwise"
                         % (name, val, fname))
    check(bool(limits) and not wrong,
          "every ratchet is documented, with the number the code actually uses",
          "; ".join(wrong))

    # --- 4. the stack diagram matches the guard -----------------------------
    bs = _read("dev/buckets_smoke.py")
    block = re.search(r"STACK = \[(.*?)\n\]", bs, re.S)
    stack = re.findall(r'"(tff_[a-z_]+)"', block.group(1)) if block else []
    diagram = re.search(r"```\ntff_engine.*?\n```", claude, re.S)
    listed = re.findall(r"^  (tff_play_[a-z_]+|tff_rules)",
                        diagram.group(0), re.M) if diagram else []
    check(bool(stack) and bool(listed) and listed == list(reversed(stack)),
          "CLAUDE.md's stack diagram is the STACK from buckets_smoke, in order",
          "diagram=%s\n          stack (reversed)=%s"
          % (listed, list(reversed(stack))))

    print()
    if _failures:
        print("FAILED: " + "; ".join(_failures))
        print("\nThese are all one-line fixes. The point is that nobody has to")
        print("remember to make them.")
        return 1
    print("The docs match the code: %d modules, %d smokes, %d ratchets, %d buckets."
          % (len(modules), len(smokes), len(limits), len(stack)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
