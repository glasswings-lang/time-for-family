"""The help covers everything the game does, and everything in it works.

22 Dec 2026, the keeper: "the help tells all of that, and also includes the rest
of the commands and the game's capabilities? hint: I don't think so, and it
needs to." So:

  * every command in the game's own table is on a page, with what it does;
  * every example on every page is typed into a real park, and understood;
  * 'help' plus ANY word the game knows for a command explains it;
  * help is short to start with, and has nothing in it that reads as code.

If this fails after you add a command: write a line for it on one of the
help_page_ messages in tff_announcements.py.

Run from the project root:   python dev/help_complete_smoke.py
"""
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()
import tff_client                                      # noqa: E402
import tff_grammar  # noqa: E402
import tff_help  # noqa: E402
import tff_play as P  # noqa: E402
import tff_vocab  # noqa: E402

_failures = []


def check(ok, label, detail=""):
    if not ok:
        print("  FAIL " + label)
        print("        ", str(detail)[:300].replace("\n", " / "))
        _failures.append(label)


save = _sandbox.save_path("help.json")


def say(line, where=None):
    # Through the door a player comes in by: who may come in is answered there.
    return tff_client.LocalBackend(where or save, "Moss").command(line)


for _ in range(20):
    say("dig 50")
for line, answer in (("build indoor", "Built"), ("build outdoor", "Built"),
                     ("adopt cat", "Welcomed"), ("go to Indoor 1", "step into"),
                     ("keep stick in Indoor 1", "You put")):
    said = say(line)
    check(answer in said, "set up: " + line, said)

menu = say("help")
words = tff_vocab.verb_word_map()
pages = {p: say("help " + p) for p in tff_help.PAGES}
check(all("help %s:" % p in menu for p in pages), "every page is on the menu", menu)
check(len(menu.splitlines()) <= 13, "the menu is short", len(menu.splitlines()))
everything, more = "", say("help everything")
while "Say next for more." in more:
    check(len(more) < 3000, "'help everything' comes a bit at a time", len(more))
    everything += more
    more = say("next")
everything += more
check("That's all of the help." in more, "and says when that's all", more)
check(all(text in everything for text in pages.values()),
      "'help everything' is all of it")
check(all(text in say("all") for text in pages.values()), "'all' is the lot at once")
for mark in ("<", ">", "[", "]", "{", "}", "_", "park_words", ".txt"):
    check("look:" in everything and mark not in menu + everything, "nothing that reads as code: " + mark)

covered = set()
# Looked for in the first line only: further down is the park being helpful.
MISSED = ("don't know", "couldn't", "didn't catch", "can't tell", "did you mean",
          "no room called", "haven't got", "which one", "doesn't accept",
          "nothing's half-made", "didn't find")
for page, text in pages.items():
    check(tff_help.lines_of(text) or page == "world", "%s has lines" % page, text)
    for said, does in tff_help.lines_of(text):
        group = tff_help.group_of(said, words)
        covered.add(group)
        check(does.strip(), "says what it does: " + said)
        park = _sandbox.save_path("try.json")
        shutil.copy(save, park)
        if said.startswith(("carry on", "discard", "unfinished")):
            for line in ("make a new critter", "owl", "cancel"):
                say(line, park)
        if said.startswith("build") or said.startswith("dig"):
            say("leave", park)
        if said.startswith("forget"):
            say("teach fuss = pet", park)
        if said.startswith("remove"):
            said = "remove Outdoor 2"
        if said.startswith("resume"):
            say("pause", park)
        reply = say(said, park)
        # Editing asks which one: that's the walkthrough, not a miss.
        low = reply.lower().splitlines()[0].replace("which one would you like", "")
        check(reply.strip() and not any(m in low for m in MISSED), "[%s] %s" % (page, said), reply)
        print("  %-10s %-46s %s" % (page, said, reply[:70].replace("\n", " / ")))

left_out = sorted(set(tff_grammar.VERBS) - covered)
check(not left_out, "every command the game has is on a page", left_out)
for word in sorted(words):
    said = say("help " + word)
    page = tff_help.page_named(word)
    check("don't have any help" not in said and len(said.splitlines()) >= 3
          and "<" not in said
          and (page is None or said == pages[page]),
          "'help %s' explains it" % word, said)
for word in ("make", "invent", "let", "purr", "next", "memorial", "expecting",
             "village", "den", "wild", "areas", "lonely", "disability",
             "everyone", "you pick", "elders"):
    said = say("help " + word)
    check(("There's more" in said or said in pages.values())
          and "don't have" not in said,
          "'help %s' finds something" % word, said)
say("teach snuffle = pet")
check("love" in say("help snuffle") or "just the one" in say("help snuffle"),
      "a word you taught has help too", say("help snuffle"))
for line in ("what can i do", "help me", "commands", "?"):
    check(say(line) == menu, "'%s' is the menu" % line, say(line))
check("don't have any help on 'zorp'" in say("help zorp"),
      "and a word it doesn't know, it says so")
P.command(save, "leave", who="Moss")
print()
if _failures:
    print("FAILED (%d)" % len(_failures))
    sys.exit(1)
print("help_complete_smoke: all good.")
