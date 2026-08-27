"""nickname_reach_smoke - your own names for rooms shorten like real ones do.

Real room names have always matched on a fragment: 'go mossling' finds
'mossling forest'. A NICKNAME taught with `remember` had to be typed almost in
full, so a room answering to "the browny place" could not be reached with
'go browny'.

That is backwards. The names a person chose themselves are the ones they
shorten, so the strict matching landed exactly where it was least wanted -- and
the park had *just called it* "the browny place" in its own reply, because
untranslate() says a player's names back to them. From the outside it reads as
the game denying a room it had named a second earlier.

    "i'm always trying to go to the browny place, and it calls itself the
     browny place so... i don't know what's wrong"

Nothing was wrong with them. `go mossling` worked for a reason that had nothing
to do with mosslings: those letters sit inside the room's real name.

WHAT KEEPS THIS SAFE, and what the second half of this file is for: 'the cat
house' shortens to 'cat', and a blind fragment pass would rewrite 'pet all cats'
into 'pet all Indoor 1s'. So a fragment is only accepted when it is the WHOLE
argument of a place-taking verb (go / goto / enter / visit). After 'go', a bare
word can only be somewhere you are trying to stand.

Run from the project root:   python dev/nickname_reach_smoke.py
Works in a temp dir; never touches a real park. Exit 0 = clean.
"""

import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_aliases as A  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got!r})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_nick_"))
    store = tmp / "aliases.json"
    # The real shape, from a real park.
    store.write_text(json.dumps({"the keeper": {
        "the cat house": "Indoor 1",
        "the browny place": "Indoor 2",
    }}), encoding="utf-8")

    def T(text):
        return A.translate(str(store), "the keeper", text)

    print("a nickname now shortens, like a real room name does")
    check(T("go browny") == "go Indoor 2",
          "'go browny' reaches 'the browny place'", T("go browny"))
    check(T("go to browny") == "go Indoor 2",
          "...with a 'to' in front", T("go to browny"))
    check(T("enter cat") == "enter Indoor 1",
          "'enter cat' reaches 'the cat house'", T("enter cat"))
    check(T("go browny place") == "go Indoor 2",
          "a longer fragment still works", T("go browny place"))

    print("\nand the full forms are untouched")
    check(T("go to the browny place") == "go to Indoor 2",
          "the whole nickname still resolves", T("go to the browny place"))
    check(T("pet all brownys in the browny place")
          == "pet all brownys in Indoor 2",
          "a nickname mid-sentence still resolves")

    print("\nTHE GUARD: a fragment must not escape into other commands")
    for cmd in ("pet all cats", "pet all brownys", "look cats here",
                "care for the cats", "adopt cat", "rename cat to Boots",
                "breed cats", "list cats"):
        check(T(cmd) == cmd, f"{cmd!r} is left completely alone", T(cmd))
    check(T("go and pet the cats") == "go and pet the cats",
          "'go and pet the cats' isn't read as a place",
          T("go and pet the cats"))

    print("\nan ambiguous fragment is left for the game to ask about")
    store.write_text(json.dumps({"the keeper": {
        "the cat house": "Indoor 1",
        "the cat cottage": "Indoor 5",
    }}), encoding="utf-8")
    check(T("go cat") == "go cat",
          "'go cat' matching two nicknames substitutes neither", T("go cat"))
    check(T("go cat house") == "go Indoor 1",
          "...but a fragment that fits only one still lands",
          T("go cat house"))

    print("\nhalf a word is not a fragment")
    store.write_text(json.dumps({"the keeper": {
        "the browny place": "Indoor 2"}}), encoding="utf-8")
    check(T("go brown") == "go brown",
          "'go brown' doesn't reach 'browny' by half a word", T("go brown"))
    check(T("go own") == "go own",
          "nor 'own' from the middle of it", T("go own"))

    print("\nnobody else's names leak in")
    store.write_text(json.dumps({
        "the keeper": {"the browny place": "Indoor 2"},
        "Someone": {"the sunny spot": "Indoor 8"},
    }), encoding="utf-8")
    check(T("go sunny") == "go sunny",
          "another player's nickname is not mine to shorten", T("go sunny"))

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        return 1
    print("ALL PASS -- your names for rooms work the way real names do.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
