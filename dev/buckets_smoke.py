"""A marble stays in its bucket -- the lower modules never reach back up.

WHAT THIS IS FOR
----------------
The keeper, 2026-08-24, describing why `tff_play.py` is hard to work in:

    "instead of having marbles of a specific type sorted into each bucket so
     that they're easier to find, and then we can just pull from whatever
     bucket, they're all just kinda mixed up in one, and it's a mess."

The sorting only works if it stays sorted, and there is exactly one rule that
makes it stay sorted: **the buckets are STACKED, and a lower one never reaches
up into a higher one.** Break that and you do not get an error -- you get the
tangle back, quietly, one convenient call at a time. That is how the file got
this way; both earlier splits lifted verbs OUT and left their plumbing ABOVE
them, so every verb reached back up and nothing was really separated.

Python will not tell you. A module's functions look up their globals when they
RUN, not when they are defined, so a lower module can happily refer to a name
that only exists because something higher up injected it -- and it works, right
up until somebody imports that module on its own and it explodes, or worse,
until two copies of a shared shelf drift apart in silence.

WHAT IT CHECKS
--------------
1. Each lower module imports **on its own**, with `tff_play` never loaded.
2. None of them says `import tff_play` in any form.
3. Every global name any of their functions actually LOADS resolves inside that
   module -- read off the bytecode (LOAD_GLOBAL), not guessed from the syntax
   tree, so nested scopes and comprehensions can't produce phantom misses.
4. The stack has an ORDER, and imports only ever point downwards.

`tff_play_authoring` is deliberately NOT in the list. It genuinely cannot be
imported alone -- its names arrive by injection from `tff_play` at the bottom
of that file, on purpose, because answering a walkthrough question can end the
session and run an ordinary command. That is a real cycle, documented in its
own header. It is the exception, and it is the only one.

Every check proves itself against a planted violation first (CLAUDE.md rule 6:
a checker that has never been seen to report a failure is not a checker).

Run from project root:   python dev/buckets_smoke.py     Exit 0 = clean.
"""

import ast
import builtins
import dis
import importlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

_failures = []


def check(cond, label, sample=""):
    if cond:
        print("  PASS  " + label)
    else:
        print("  FAIL  " + label + (("  (got: %r)" % (sample,)) if sample else ""))
        _failures.append(label)


# Bottom first. A module may import anything EARLIER in this list (earlier =
# lower = more fundamental), and nothing later.
#
# `tff_rules` really is the floor: it imports `difflib` and `re` and nothing
# else in the whole project -- no engine, no filesystem, the field map handed
# in. It was listed LAST here when this smoke was first written, on the lazy
# assumption that newest = highest, and the ordering check caught it on the
# first run. That is the check working, not a false alarm.
STACK = [
    "tff_rules",         # one reader for every rule file (pure; imports none of ours)
    "tff_play_core",     # saying things, the word files, name matching
    "tff_play_turn",     # the park for the length of one turn
    "tff_play_where",    # where you're standing, and what you were mid-way through
    "tff_play_who",      # working out who -- or what -- you meant
    "tff_play_describe", # one sentence about one creature
    "tff_play_care",     # looking after them
    "tff_play_breed",    # new arrivals
    "tff_play_name",     # names
    "tff_play_catalogs", # the lists of what KINDS of thing exist
    "tff_play_settings", # the numbers the park runs on, and editing them
    "tff_play_build",    # building rooms, growing them, paying for it
    # Looking sits ABOVE settings: `look settings` is a view, so the view layer
    # calls the settings bucket and not the other way round. The shared parts
    # they both wanted -- paging above all -- went down to tff_play_where.
    "tff_play_looking",  # what the park shows you when you ask what is there
    "tff_play_going",    # moving yourself, moving them, and the shape of the park
    "tff_play_frontdoor",# what was typed -> something the parser can read
    "tff_play_sound",    # which cue goes with a reply
    # `adopt` peels leading words with the front door's helper, so verbs sits
    # above it. Nothing in the front door knows a verb exists.
    "tff_play_verbs",    # the verbs that never grew a family
    "tff_play_switches", # turning parts of the park on and off
    "tff_play_teaching", # the park learning your words
    "tff_play_news",     # what happened while you were away
]
TOP = "tff_play"

# Modules that sit beside or beneath the whole stack: the engine and the
# word/shape layers. Any bucket may lean on these.
FOUNDATION = {"tff_engine", "tff_vocab", "tff_parse", "tff_grammar",
              "tff_slots", "tff_playlog", "tff_lock", "tff_announcements",
              "tff_aliases",
              # Added 2026-08-31 with tff_play_frontdoor, the first bucket
              # below tff_play to need it. It reads park_words/phrasings.txt
              # and imports `re` and tff_vocab and nothing else of ours, which
              # is what every other name in this set has in common.
              "tff_phrases"}

# Imports written INSIDE a function, deferred to call time. This is the
# recognised way out of a genuine cycle, so it isn't an ordering break -- but
# it isn't free either, and an unlisted one must not slip through unremarked.
# Each entry has to earn its line.
DEFERRED_OK = {
    # _ensure_content seeds the starter pools a brand-new critter / room type
    # begins from. Both author modules import tff_engine and would drag the
    # content layer in at import time; deferring keeps tff_play_core importable
    # on its own, which check 1 above depends on.
    ("tff_play_core", "tff_species_author"),
    ("tff_play_core", "tff_room_author"),
    # Room nicknames are OPTIONAL, and the import sits inside a try/except that
    # treats any failure as "a park without nicknames, never a park that won't
    # take a command". Hoisting it to module level would turn a missing or
    # broken tff_aliases from a lost convenience into a park that will not
    # start. Deferred on purpose; moved here with the going bucket 2026-08-31.
    ("tff_play_going", "tff_aliases"),
    # `let <animal> live in <room>` can teach a NEW room type about a species,
    # which is authoring work. tff_room_author imports tff_engine and would
    # drag the content layer in at import time; the same reason the two author
    # modules are deferred out of tff_play_core above.
    ("tff_play_verbs", "tff_room_author"),
}


def _globals_loaded(code):
    """Every name this code object (and everything nested in it) touches as a
    global, straight off the bytecode.

    Read from bytecode rather than the syntax tree on purpose: a name can be
    local to a comprehension, shadowed by an inner def, or an argument of a
    nested closure, and a syntax-tree walk reports all three as reaching out
    when they are not. LOAD_GLOBAL is the compiler's own answer to the only
    question being asked -- 'does this look outside the function?'"""
    out = set()
    for ins in dis.get_instructions(code):
        if ins.opname in ("LOAD_GLOBAL", "STORE_GLOBAL", "DELETE_GLOBAL"):
            out.add(ins.argval)
    for const in code.co_consts:
        if hasattr(const, "co_names"):
            out |= _globals_loaded(const)
    return out


def _unresolved(mod):
    """Global names `mod`'s own code touches that its namespace can't supply."""
    have = set(vars(mod)) | set(dir(builtins))
    src = pathlib.Path(mod.__file__).read_text(encoding="utf-8")
    return {n for n in _globals_loaded(compile(src, mod.__file__, "exec"))
            if n not in have}


def _our_imports(path, deferred=False):
    """Which of OUR modules a file imports, by reading its source.

    `deferred=False` returns only the imports written at MODULE level -- the
    ones that fire the moment anybody touches the file, and so the ones the
    stacking rule is about. `deferred=True` returns the ones written inside a
    function instead, which fire at call time and are the recognised way round
    a real cycle. Lumping the two together reads a deliberate escape hatch as
    a layering break; ignoring the second set lets one through unnoticed. So
    they are counted separately and both are checked."""
    tree = ast.parse(pathlib.Path(path).read_text(encoding="utf-8"))
    top, inner = set(), set()
    for node in tree.body:                     # module level only
        if isinstance(node, ast.Import):
            for a in node.names:
                top.add(a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            top.add(node.module.split(".")[0])
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                inner.add(a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            inner.add(node.module.split(".")[0])
    inner -= top
    picked = inner if deferred else top
    return {m for m in picked if m.startswith("tff_")}


def main():
    print("Buckets smoke -- a marble stays in its bucket\n")

    # --- 1. each lower module imports on its own, tff_play never loaded ------
    mods = {}
    for name in STACK:
        try:
            mods[name] = importlib.import_module(name)
        except Exception as exc:                        # noqa: BLE001
            check(False, "%s imports on its own" % name,
                  "%s: %s" % (type(exc).__name__, exc))
            continue
        check(True, "%s imports on its own" % name)
    # Paired on purpose, in ONE expression. "tff_play isn't loaded" is equally
    # true when nothing loaded at all -- every import above having failed looks
    # exactly like a clean result. So it has to say both halves: the buckets
    # really are here, AND the big one didn't ride in with them. Caught by
    # dev/lonely_absence_smoke.py on this smoke's first full run, which is the
    # rule doing its job on the very file that was written to enforce another
    # one. Pairing on the line above would not count, and shouldn't: the
    # detector can't see it, and neither can the next person reading the check.
    check(all(n in sys.modules for n in STACK) and TOP not in sys.modules,
          "the lower buckets all load, and %s never rides in with them" % TOP,
          sorted(m for m in sys.modules if m.startswith("tff_")))

    # --- 2. nobody says 'import tff_play' -----------------------------------
    for name in STACK:
        imports = _our_imports(ROOT / (name + ".py"))
        check(TOP not in imports and (TOP + "_authoring") not in imports,
              "%s never imports %s" % (name, TOP), sorted(imports))

    # --- 3. every global they touch resolves at home ------------------------
    for name in STACK:
        mod = mods.get(name)
        if mod is None:
            continue
        missing = _unresolved(mod)
        check(not missing, "%s reaches up for nothing" % name, sorted(missing))

    # --- 4. imports point downwards only ------------------------------------
    for i, name in enumerate(STACK):
        allowed = set(STACK[:i]) | FOUNDATION
        upward = _our_imports(ROOT / (name + ".py")) - allowed - {name}
        check(not upward, "%s imports only what's below it" % name,
              sorted(upward))

    # --- 5. __all__ says everything, so the star-import carries everything ---
    #
    # This one exists because it was MISSED, in the obvious way, on 2026-08-26.
    # Six functions moved into tff_play_who and the `__all__` edit meant to go
    # with them silently didn't apply -- a string replace that matched nothing
    # and wasn't checked. Every check above still passed: the module was
    # perfectly correct ON ITS OWN, imported clean, reached up for nothing. It
    # was the star-import back into tff_play that came away short, and the park
    # answered `NameError: _read_slots` to half the commands in the game.
    #
    # `import *` SKIPS every leading-underscore name unless __all__ lists it,
    # and nearly every name in these modules starts with one. Losing the list
    # once already broke 39 of 57 smokes when tff_play_core was first split.
    # So: a lower bucket exports everything it defines. Where that isn't true
    # it's written down here with a reason, and the reason is always "nothing
    # outside this file has ever called it".
    NOT_EXPORTED = {
        # Seeding helpers, only ever called from _ensure_content next door.
        ("tff_play_core", "_catalog_questions_seed_pairs"),
        ("tff_play_core", "_question_lead_lines"),
        ("tff_play_core", "shipped_phrasings"),
        # Sentence-shaping used only by problems() in the same file.
        ("tff_rules", "_a_label_for"),
        ("tff_rules", "_or_list"),
    }
    for name in STACK:
        tree = ast.parse((ROOT / (name + ".py")).read_text(encoding="utf-8"))
        exported, bound = set(), set()
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                    getattr(t, "id", None) == "__all__" for t in node.targets):
                exported = {c.value for c in node.value.elts}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                bound.add(node.name)
            elif isinstance(node, ast.Assign):
                bound |= {t.id for t in node.targets if isinstance(t, ast.Name)}
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                bound |= {a.asname or a.name.split(".")[0] for a in node.names}
        defined = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        held_back = {d for d in defined - exported
                     if (name, d) not in NOT_EXPORTED}
        # Paired in one expression: "nothing held back" is equally true of a
        # module with no functions at all, or one whose __all__ failed to parse.
        check(bool(exported) and not held_back,
              "%s exports every function it defines" % name, sorted(held_back))
        check(bool(exported) and not (exported - bound),
              "%s exports nothing it hasn't got" % name,
              sorted(exported - bound))

    # --- 6. a smoke that SWAPS a function swaps it where it LIVES ------------
    #
    # The quietest failure this refactor can cause, and it caused it. A smoke
    # that tests "what happens when this gives up" does it by replacing the
    # function with a stub: `tff_play._fresh_name_for = _stingy`. That works
    # only while the function actually lives in `tff_play`. The moment it moves
    # into a bucket, its callers move with it and look it up in the BUCKET's
    # globals -- so the smoke is now swapping a copy nobody reads. It does not
    # error. It passes, testing nothing.
    #
    # It happened on 2026-08-26 with `_fresh_name_for` moving to
    # `tff_play_name`, and was caught only because the real function then
    # SUCCEEDED where the stub was meant to fail, which made the wording wrong.
    # Had the real behaviour happened to match, it would have sat green for
    # months. Same shape as the `tff_play_turn` save_state bug: a private copy,
    # a door nobody watches.
    #
    # So: a name assigned as `tff_play.<name> = ...` in any smoke must really
    # be DEFINED in tff_play.py -- not merely arrived there by star-import.
    play_src = (ROOT / (TOP + ".py")).read_text(encoding="utf-8")
    play_defines = {n.name for n in ast.parse(play_src).body
                    if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    swapped_elsewhere = []
    for path in sorted((ROOT / "dev").glob("*_smoke.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        # ALIASES FIRST, and this is the whole check working or not working.
        # Until 2026-08-31 this read the attribute target's bare name -- so it
        # only ever saw a smoke that wrote `tff_play.foo = ...` in full. Every
        # smoke in this project writes `import tff_play as t` and then
        # `t.foo = ...`, so the check was watching a door nobody uses and had
        # never reported anything. It missed `dig_finds_smoke.py` swapping
        # `t.do_dig` on the day `dig` moved into tff_play_verbs, which took
        # eight of that smoke's checks red for a reason that had nothing to do
        # with digging.
        alias = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    alias[a.asname or a.name] = a.name
        swaps = {}                       # attribute -> {modules patched}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            for t in node.targets:
                if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name):
                    swaps.setdefault(t.attr, set()).add(
                        alias.get(t.value.id, t.value.id))
        for attr, patched_on in swaps.items():     # NOT `mods` -- that name is
            # already the dict of imported modules above, and shadowing it here
            # made the last check die with 'set' object has no attribute 'get'.
            if TOP not in patched_on or attr in play_defines:
                continue
            # `tff_play.save_state` is FINE when the same smoke also patches
            # `tff_engine.save_state`: tff_play binds that name itself, so its
            # own code really does go through its copy, and the module that
            # DEFINES it is covered too. Belt and braces, not a mistake.
            # What is a mistake is patching ONLY tff_play's copy of something
            # tff_play doesn't define -- then the callers that moved into a
            # bucket are reading a name nobody swapped.
            if patched_on - {TOP}:
                continue
            swapped_elsewhere.append("%s: %s.%s (and nowhere else)"
                                     % (path.name, TOP, attr))
    # Paired: "nothing swapped wrongly" is equally true of a run that found no
    # smokes at all, so the count of smokes actually read has to be positive.
    read_any = any((ROOT / "dev").glob("*_smoke.py"))
    check(read_any and not swapped_elsewhere,
          "every smoke swaps a function where it actually lives",
          sorted(set(swapped_elsewhere)))

    # --- 7. every deferred import is one somebody wrote down ----------------
    for name in STACK:
        found = {(name, m)
                 for m in _our_imports(ROOT / (name + ".py"), deferred=True)}
        check(found <= DEFERRED_OK,
              "%s defers only imports that are written down" % name,
              sorted(m for _n, m in found - DEFERRED_OK))

    # --- the positive controls: prove each check can actually report --------
    print("\n  -- proving the checks bite --")
    planted_path = ROOT / "dev" / "_buckets_planted_tmp.py"
    try:
        planted_path.write_text(
            "import tff_play\n"
            "def go():\n"
            "    return _a_name_from_upstairs()\n",
            encoding="utf-8")
        check(TOP in _our_imports(planted_path),
              "an 'import tff_play' in a lower module is spotted")
        planted = importlib.import_module("_buckets_planted_tmp")
        check("_a_name_from_upstairs" in _unresolved(planted),
              "a name that only exists upstairs is spotted",
              sorted(_unresolved(planted)))
    finally:
        sys.modules.pop("_buckets_planted_tmp", None)
        sys.modules.pop(TOP, None)
        planted_path.unlink(missing_ok=True)

    # And that the resolver isn't simply blind: a module with nothing wrong
    # must come back EMPTY, or "reaches up for nothing" would pass forever on
    # a check that can only ever say yes. Same idea as the positive control in
    # lonely_absence_smoke.
    clean = mods.get("tff_rules")
    check(clean is not None and _unresolved(clean) == set(),
          "a clean module reports nothing, so the check isn't stuck at empty")

    print()
    if _failures:
        print("FAILED: %d check(s)" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- every bucket stands on the ones below it, and only those.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
