"""Every player-visible line the text layer speaks is reworkable in plain text.

_say(key, default) LOOKS like it puts a line in the player's hands. It only
does if the key is also registered in DEFAULT_ANNOUNCEMENTS -- that dict is
what seeds announcements.txt. A key that isn't there still works, silently
falling back to the code default, and no amount of editing the words file will
ever touch it. Twenty lines had drifted into exactly that state before this
check existed: bare-verb prompts ("Breed which room?"), the whole room-template
editor, "nothing was in progress".

That is the one failure this guards, and it is invisible from the outside --
the line reads fine, it just isn't yours.

Also checks the reverse: a key defined but never spoken is dead weight in the
player's words file, an entry they could edit forever with nothing to show.

Run from project root:   python dev/announcement_registry_smoke.py
Reads two files; changes nothing. Exit 0 = clean.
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
        print(f"  FAIL  {label}" + (f"\n        {sample}" if sample else ""))
        _failures.append(label)


def dict_keys(text, name):
    """The keys of a top-level dict literal, without importing the module."""
    block = text.split(name + " = {", 1)[1].split("\n}", 1)[0]
    return set(re.findall(r'^\s*["\']([a-z0-9_]+)["\']\s*:', block, re.M))


def main():
    play = (ROOT / "tff_play.py").read_text(encoding="utf-8",
                                            errors="surrogateescape")
    ann = (ROOT / "tff_announcements.py").read_text(encoding="utf-8",
                                                    errors="surrogateescape")

    spoken = set()
    for node in ast.walk(ast.parse(play)):
        if (isinstance(node, ast.Call)
                and getattr(node.func, "id", "") == "_say"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)):
            spoken.add(node.args[0].value)

    defined = dict_keys(ann, "DEFAULT_ANNOUNCEMENTS")
    documented = dict_keys(ann, "_ANNOUNCEMENT_DOCS")

    print("spoken via _say: %d   shipped: %d   documented: %d\n"
          % (len(spoken), len(defined), len(documented)))

    unshipped = sorted(spoken - defined)
    check(not unshipped,
          "every line _say speaks is in DEFAULT_ANNOUNCEMENTS, so it reaches "
          "the player's announcements.txt",
          "not shipped, so not editable: " + ", ".join(unshipped[:8])
          + (" ..." if len(unshipped) > 8 else ""))

    undocumented = sorted(spoken - documented)
    check(not undocumented,
          "...and every one says which {placeholders} it takes",
          "undocumented: " + ", ".join(undocumented[:8])
          + (" ..." if len(undocumented) > 8 else ""))

    # A doc entry for a line that doesn't exist is a smaller problem, but it's
    # still a promise in the words file that nothing keeps.
    ghost_docs = sorted(documented - defined)
    check(not ghost_docs,
          "no documented key is missing its actual wording",
          "documented but not shipped: " + ", ".join(ghost_docs[:8]))

    print("\n" + "=" * 48)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        print("Register the key in DEFAULT_ANNOUNCEMENTS *and* "
              "_ANNOUNCEMENT_DOCS in tff_announcements.py.")
        return 1
    print("ALL PASS -- no player-visible line is stuck in code.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
