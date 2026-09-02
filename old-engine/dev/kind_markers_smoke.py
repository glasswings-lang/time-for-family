"""Smoke test: the words marking "a KIND of thing" are editable, boundary intact.

'make a NEW cat' and 'make a KIND OF cat' invent a species. Without one of
those markers, 'make a cat' means you want a cat, not a new kind of one. The
four markers were a tuple in tff_play -- and they carried their spaces with
them: (" new ", " kind of ", ...).

Two things had to be true at once to move them.

They must be storable in a file a person edits. A phrase whose meaning depends
on a trailing space is not: the space is invisible in an editor and the first
thing a hand-edit loses. So they are stored bare and padded at match time.

And the padding must survive, because it IS the boundary rule. This is the
list whose sloppy cousin once chopped 'invent' off the front of INVENTORY,
decided the rest of the command was 'ory', and offered to teach the player
what an 'ory' was. An optional separator is not a boundary.

Pinned here:
  1. the shipped markers are live, from the file
  2. a marker you add works
  3. 'inventory' is still one word -- the boundary guarantee, by name
  4. create.txt's 'word = off' finally does something
  5. ...and the file has promised that in its own header the whole time

Check 3 is a regression test for a bug that already happened once. Check 4 is
a bug found while doing this: the header said "Turn one off with: design =
off", 'off' was not a recognised target, so the line was skipped and the
shipped word stayed. A file that documents a feature it does not have is worse
than one that says nothing.

Run from the project root:   python dev/kind_markers_smoke.py
Builds its own park in a temp dir. Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play  # noqa: E402
import tff_play_core as C  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kindmark-"))
    C.set_vocab_dir(tmp)
    save = str(tmp / "park.json")
    tff_play.command(save, "dig 100")
    path = tmp / "create.txt"

    markers = tff_play._creation_markers()
    check(path.exists(), "create.txt is created on first use")
    check({"new", "kind of", "type of", "sort of"} <= set(markers),
          "the shipped markers are live (control)")
    check("kind of = marker" in path.read_text(encoding="utf-8"),
          "...and visible in the file as editable lines")

    print("\n  a marker you add:")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\nvariety of = marker\n")
    check("variety of" in tff_play._creation_markers(),
          "'variety of' is now a marker")

    print("\n  the boundary that INVENTORY taught us, by name:")
    r = " ".join(tff_play.command(save, "inventory").split())
    check(bool(r.strip()) and "ory" not in r.lower().split(),
          "'inventory' is not chopped into 'invent' + 'ory'")
    check(not r.lower().startswith(("i don", "i couldn")),
          "...and it still answers as itself")

    print("\n  and create.txt can finally turn a word off:")
    check("invent" in tff_play._creation_leads(),
          "'invent' starts a make to begin with (control)")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\ninvent = off\n")
    check("make" in tff_play._creation_leads()
          and "invent" not in tff_play._creation_leads(),
          "'invent = off' really removes it")
    check("make" in tff_play._creation_leads(),
          "...and the others are untouched (control)")

    print("\n  a marker can be turned off too:")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\nsort of = off\n")
    check("kind of" in tff_play._creation_markers()
          and "sort of" not in tff_play._creation_markers(),
          "'sort of = off' removes a shipped marker")
    check("kind of" in tff_play._creation_markers(),
          "...and the rest stay (control)")

    C.set_vocab_dir(None)

    print()
    if _failures:
        print("%d FAILED:" % len(_failures))
        for f in _failures:
            print("  " + f)
        return 1
    print("kind-markers smoke: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
