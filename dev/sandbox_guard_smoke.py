"""Smoke test: no smoke test is allowed to touch the real park.

The rule is already written down (CLAUDE.md, rule 3 for the smokes): every
smoke calls `_sandbox.install()` before it touches the engine, so running the
suite can never reach into the keeper's live `user_data/`. It has been broken
before, expensively -- a run consumed the one-time creation of the `_shipped/`
top-up baseline, which permanently swallowed five word files' worth of shipped
entries. They still worked; they just could no longer see them or turn them off.

The trouble is that a smoke which forgets is SILENT. It passes. The damage
lands somewhere the tests never look. So the rule was true when it was written
and quietly stopped being true: on 2026-08-09 a full run of the suite touched
167 files in the real user_data, and six smokes turned out to be reaching in.
Nothing was lost that time, and nothing said a word either way.

A rule nobody checks is a wish. This checks it.

It reads the source rather than running anything, so it is fast enough to
never be the reason you skip it. One thing is required of every smoke that
imports any part of the game:

    `_sandbox.install()` is called, and called BEFORE that first import.

Before, because importing the engine is itself enough to create directories
and seed baselines in whatever park it can see -- a redirect afterwards is a
redirect too late.

A smoke that imports nothing from the game (this one) has nothing to sandbox,
and is left alone. That is the whole exemption, and it is structural rather
than a list somebody has to keep honest.

Six smokes did their own redirect by hand instead and were, when measured,
clean. They call the shared helper now anyway: fifteen copies of the same
setup drifting apart is how the 2026-07-28 damage happened, and "clean when
somebody last checked" is not a property you can rely on.

**Reading the source cannot catch everything, and one thing it missed is
worth knowing about.** `term_smoke` sandboxes itself properly and then starts
a real server as a CHILD PROCESS, which works its own paths out from its own
`__file__` and cheerfully found the live park -- 158 files, with the suite
reporting itself clean throughout. That one isn't a discipline problem, so it
isn't fixed by a rule: `_sandbox.install()` now exports `TFF_USER_DATA`, which
a child does inherit and the engine reads at import. Any future smoke that
spawns a process is covered by installing the sandbox, same as everything
else. The way that class of leak gets FOUND is still by measuring -- snapshot
user_data's mtimes, run the suite, diff.

Run from the project root:   python dev/sandbox_guard_smoke.py
Touches nothing. Exit 0 = clean.
"""

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEV = ROOT / "dev"

# The project's own modules. Importing any of these is "touching the engine"
# for the purposes of rule 2 -- _sandbox itself is obviously exempt.
PROJECT = tuple(
    p.stem for p in ROOT.glob("tff_*.py")
) + ("time_for_family", "play", "park_keeper")

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def _scopes(tree):
    """{node: enclosing function node or None} for everything in the file.

    Needed because line order isn't execution order. Two smokes keep a helper
    that imports the game defined ABOVE the main() that installs the sandbox --
    which reads as "imports first" and isn't: the helper only runs when main()
    calls it, long after. Comparing within a scope is the honest question."""
    out, stack = {}, [None]

    def walk(node):
        for child in ast.iter_child_nodes(node):
            out[child] = stack[-1]
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                stack.append(child)
                walk(child)
                stack.pop()
            else:
                walk(child)
    walk(tree)
    return out


def first_lines(path):
    """(line of the _sandbox.install() call, line of the first project import
    that could beat it), either being None when there isn't one.

    "Could beat it" means an import in the same scope as the install call, or
    one at module level -- those are the ones that genuinely run first."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    scope = _scopes(tree)

    install = None
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "install"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "_sandbox"
                and (install is None or node.lineno < install.lineno)):
            install = node

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [(node.module or "").split(".")[0]]
        else:
            continue
        if any(n in PROJECT for n in names):
            imports.append(node)

    if install is None:
        first = min((n.lineno for n in imports), default=None)
        return None, first

    here = scope.get(install)
    relevant = [n.lineno for n in imports
                if scope.get(n) is None or scope.get(n) is here]
    return install.lineno, min(relevant, default=None)


def main():
    smokes = sorted(DEV.glob("*_smoke.py"))
    print(f"\n-- {len(smokes)} smokes, all of which must sandbox first --")

    missing, late = [], []
    for path in smokes:
        installed, imported = first_lines(path)
        if imported is None:
            continue          # imports nothing of the game -- nothing to sandbox
        if installed is None:
            missing.append(path.name)
        elif installed > imported:
            late.append(f"{path.name} (installs on line {installed}, "
                        f"imports on line {imported})")

    check(not missing,
          "every smoke that loads the game sandboxes first"
          + ("" if not missing else f" -- missing in: {', '.join(missing)}"))
    check(not late,
          "...and calls it before the first project import"
          + ("" if not late else f" -- too late in: {'; '.join(late)}"))

    # The guard has to be able to SEE a break, or it passes forever saying
    # nothing. Plant one and make sure it is caught.
    print("\n-- the guard's own teeth --")
    planted = DEV / "_sandbox_guard_planted.py"
    planted.write_text("import tff_engine\n", encoding="utf-8")
    try:
        installed, imported = first_lines(planted)
        check(installed is None and imported == 1,
              "a smoke with no sandbox call is spotted")
    finally:
        planted.unlink()

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        for f in _failures:
            print("   - " + f)
        print("\nFix: three lines straight after `sys.path.insert(0, str(ROOT))`:")
        print('    sys.path.insert(0, str(ROOT / "dev"))')
        print("    import _sandbox  # noqa: E402")
        print("    _sandbox.install()")
        return 1
    print("ALL PASS -- the suite cannot reach the keeper's park.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
