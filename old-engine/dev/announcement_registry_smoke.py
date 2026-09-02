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

And that the two copies of a message AGREE. `_say(key, default)` carries a
code-side fallback for a missing words file; DEFAULT_ANNOUNCEMENTS holds the
line the player actually reads. Twelve had drifted apart, and the direction
varied: sometimes the fallback was stale, but four times the CODE held the
better wording and nobody ever saw it -- including one with a long comment
above it explaining why it had been rewritten, to a string nothing prints.
Invisible from either side alone; you have to hold both up together.

Run from project root:   python dev/announcement_registry_smoke.py
Reads two files; changes nothing. Exit 0 = clean.
"""

import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dev"))
import _sources  # noqa: E402 -- the one place that knows which
#                                files a source-reading smoke reads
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


# Every module that can call _say. It was tff_play.py ALONE until 2026-08-26,
# which meant that from the moment the buckets came out, a player-visible line
# in tff_play_care or tff_play_name could ship unregistered and nothing would
# notice -- and this ratchet is one of the two that must stay at ZERO. Unlike
# the three ratchets that "improved" the same day, this one never showed a
# wrong number; it simply stopped covering most of the text layer. A hole, not
# a lie, which is arguably worse: nothing at all looked odd.
# Found by GLOB, never by hand. A hand-written list goes stale the day a new
# module appears -- and on 2026-08-26 four smokes in this suite did exactly
# that at once, three of them reporting improvements that had not happened
# because the code they counted had walked into files they did not name.
# `tff_play*.py` catches every bucket, including ones nobody has thought of
# yet. Nothing to remember, nothing to forget.
SPEAKING = tuple(p.name for p in _sources.text_layer())


def main():
    ann = (ROOT / "tff_announcements.py").read_text(encoding="utf-8",
                                                    errors="surrogateescape")

    spoken = set()
    for name in SPEAKING:
        src = (ROOT / name).read_text(encoding="utf-8",
                                      errors="surrogateescape")
        for node in ast.walk(ast.parse(src)):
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

    # The two copies of a message must AGREE. `_say(key, default)` carries a
    # code-side fallback for when the words file is missing, and the shipped
    # line in DEFAULT_ANNOUNCEMENTS is what the player actually reads. They
    # drifted apart on twelve keys, and the direction varied: sometimes the
    # fallback was stale, but four times the CODE held the better wording and
    # the player never saw it. A comment above one of them explained at length
    # why it had been rewritten -- to a string nothing prints. Nobody can spot
    # this from either side alone; you have to hold both up together.
    # Read the shipped wording out of the SOURCE rather than importing it:
    # this smoke deliberately never loads the game (see the header), and a
    # module import here would need the sandbox dance for no gain.
    shipped_text = {}
    for node in ast.walk(ast.parse(ann)):
        if (isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Dict)
                and any(getattr(t, "id", "") == "DEFAULT_ANNOUNCEMENTS"
                        for t in node.targets)):
            for k, v in zip(node.value.keys, node.value.values):
                if (isinstance(k, ast.Constant) and isinstance(v, ast.Constant)
                        and isinstance(v.value, str)):
                    shipped_text[k.value] = v.value
    drifted = []
    for name in SPEAKING:                 # every speaking module, not just one
        src = (ROOT / name).read_text(encoding="utf-8",
                                      errors="surrogateescape")
        for node in ast.walk(ast.parse(src)):
            if (isinstance(node, ast.Call)
                    and getattr(node.func, "id", "") == "_say"
                    and len(node.args) >= 2
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[1], ast.Constant)):
                key, fallback = node.args[0].value, node.args[1].value
                shipped = shipped_text.get(key)
                if shipped is not None and shipped != fallback:
                    drifted.append("%s (%s line %d)"
                                   % (key, name, node.lineno))
    check(not drifted,
          "...and the code's fallback for a line says the same as the line "
          "we ship, so which one you get can never change the wording",
          "drifted: " + ", ".join(sorted(set(drifted))[:8])
          + (" ..." if len(drifted) > 8 else ""))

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
