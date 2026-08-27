"""Smoke test: a word file has to work in BOTH directions.

The keeper's rule is that the words are theirs. `vocab_surfacing_smoke` guards
that every word list lives in a file -- and it does its job. But it only ever
asks whether the words are in a file. It cannot ask which WAY they flow, and
several files turned out to run one way only:

    you teach the park `wee = baby`
    the park understands you perfectly
    and answers "baby" at you, forever

That is worse than the word never having been editable. You made the change,
nothing happened, and the reasonable thing to conclude is that the file is
broken -- so you stop trusting the whole system. It is also invisible from
inside the code: both halves look fine on their own, and nothing connects
them.

It bit hardest on the line under every creature in every room --

    Mittens - a content baby female cat (newborn)

where 'content' and 'baby' were plain English in `_mood_word_for` and
`_stage_word`, while describing.txt sat there accepting your synonyms for
both. Found 2026-08-10 by a session reading the text layer by eye; no script
had a hope of seeing it, and this one only checks it now that we know.

`how_close.txt` is the shape that was already right and got copied: a fixed
set of tiers on the left, your word on the right. You cannot add a stage or
move where one begins -- that is a rule -- but what it is CALLED is yours.

What this pins, per tier: rename it in the file, and the park says YOUR word.
And the other direction still works, because a file that starts answering in
your words but stops understanding them is no better a trade.

Run from the project root:   python dev/two_way_words_smoke.py
Builds its own park in a temp dir. Exit 0 = clean.
"""

import pathlib
import re
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play as t  # noqa: E402
import tff_play_core as C  # noqa: E402

_failures = []


def check(ok, label):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        _failures.append(label)


def creature_line(save, room="Indoor 1"):
    reply = t.command(save, "look at " + room)
    for line in reply.splitlines():
        if " - a " in line:
            return line
    return reply


def main():
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_twoway_")) / "park.json")
    t.command(save, "look")
    for _ in range(14):
        t.command(save, "dig 100")
    t.command(save, "build an indoor room")
    t.command(save, "adopt cat")

    print("\n-- as shipped --")
    line = creature_line(save)
    check("baby" in line, "a newborn is called a baby")
    check("content" in line or "lonely" in line or "happy" in line,
          "and has a mood word")

    print("\n-- you rename them in describing.txt --")
    path = C._vocab_describing_path()
    path.write_text(
        path.read_text(encoding="utf-8")
        .replace("call a baby = baby", "call a baby = wee one")
        .replace("call a content one = content", "call a content one = settled")
        .replace("call a lonely one = lonely", "call a lonely one = wants company"),
        encoding="utf-8")
    line = creature_line(save)
    check("wee one" in line, "the park says YOUR word for a baby")
    check("wee one" in line and "baby" not in line,
          "...and stops saying its own")
    check("settled" in line or "wants company" in line,
          "the park says YOUR mood word")

    print("\n-- and it still understands the words you may type --")
    reply = t.command(save, "pet the babies")
    check(bool(reply.strip()) and "don't know" not in reply.lower(),
          "'babies' is still a word you can type")

    print("\n-- how full a meter is, and the units of time --")
    import tff_engine as E
    meters = C._vocab_meters_path()
    meters.write_text(
        meters.read_text(encoding="utf-8")
        .replace("call a full one = full", "call a full one = brimming"),
        encoding="utf-8")
    check("brimming" in t.command(save, "look at Indoor 1"),
          "a full meter is called what YOU call it")

    times = E.TEXT_DIR / "park_words" / "time_words.txt"
    times.write_text(
        times.read_text(encoding="utf-8")
        .replace("call an hour = hour, hours", "call an hour = heure, heures"),
        encoding="utf-8")
    # time_words.txt has promised "What you CALL it is yours" in its own
    # header since the day it shipped, and honoured only the half you type.
    check("heures" in creature_line(save),
          "an hour is called what YOU call it -- the file said so all along")
    check("heures" in creature_line(save)
          and "hours" not in creature_line(save),
          "...and the shipped word is gone")

    print("\n-- the page footer offers words that actually work --")
    # It used to print three fixed strings, so it told you to say 'next'
    # however you had renamed things -- the one place in the park that
    # printed a command at you without checking it still worked. And
    # paging.txt was the one word file that ignored `word = off`, so you
    # couldn't take the wrong one away either.
    paging = C._vocab_paging_path()
    paging.write_text(
        paging.read_text(encoding="utf-8").replace("next = next", "next = off")
        + "\nonwards = next\n", encoding="utf-8")
    check(t._paging_intent("onwards") == "next"
          and t._paging_intent("next") is None,
          "'next = off' takes a word away")
    check(t._paging_intent("onwards") == "next", "...and yours works instead")
    footer = C._render_page({"title": "Things", "rows": ["a"] * 80}, 0)
    # The positive is that the footer still EXISTS and still offers paging --
    # 'onwards' is the word for it now, but the footer may phrase the offer
    # without quoting any word at all, so pin the footer itself.
    check(bool(footer.strip()) and "'next'" not in footer,
          "the footer stops offering a word you turned off")

    print("\n-- who someone is to someone else --")
    labels = C.describing_labels()
    check(labels[("kin", "partner")] == "partner", "shipped: partner")
    describing = C._vocab_describing_path()
    describing.write_text(
        describing.read_text(encoding="utf-8")
        .replace("call a partner = partner", "call a partner = sweetheart"),
        encoding="utf-8")
    check(C.describing_labels()[("kin", "partner")] == "sweetheart",
          "a partner is called what YOU call them")
    check(C.describing_labels().get(("kin_many", "partner")) == "partners",
          "and there's a word for more than one of them")

    # And the line that lists them. It grouped companions by the WORD for the
    # relation and then looked each group up by the English name of the tier,
    # so renaming 'partner' didn't reword the line -- it emptied it. A rename
    # that deletes people from a sentence, with nothing to say why.
    import tff_engine as E2
    _st = E2.load_state()
    _rm = next(r for r in _st["rooms"] if len(r.get("creatures") or []) >= 2)
    for _c in _rm["creatures"]:
        _c["pair_id"] = "twoway_pair"
    _summary = t._company_summary(_rm["creatures"][0], _rm)
    check("sweetheart" in _summary,
          "renaming a partner rewords the line that lists them")
    check(_rm["creatures"][1]["name"] in _summary,
          "...and does NOT make them vanish out of it")
    describing.write_text(
        describing.read_text(encoding="utf-8")
        .replace("call two or more partners = partners",
                 "call two or more partners = sweethearts"),
        encoding="utf-8")
    # A third in the room on the same pair id, purely so the line has to
    # reach for the PLURAL word -- with two it stays singular and the check
    # would pass without ever reading the plural at all.
    _extra = dict(_rm["creatures"][1])
    _extra["id"], _extra["name"] = "twoway_extra", "Tuppence"
    _rm["creatures"].append(_extra)
    for _c in _rm["creatures"]:
        _c["pair_id"] = "twoway_pair"
    check("sweethearts" in t._company_summary(_rm["creatures"][0], _rm),
          "more than one of them is called what YOU call them")
    _rm["creatures"] = [c for c in _rm["creatures"]
                        if c.get("id") != "twoway_extra"]

    print("\n-- and the name it gives a GROUP back to you --")
    # 'All the baby cats -- no one to care for there right now.' The words in
    # that phrase are the same tiers as everywhere else, but the label was
    # built from the raw tier names plus a handful of code-side nouns, so it
    # answered in our English however the file had been reworded. It is echoed
    # back on nearly every bulk command.
    check("wee one" in t.command(save, "pet all the baby cats"),
          "a group is named back to you in YOUR stage word")
    _bulk = t.command(save, "pet all the baby cats")
    check("wee one" in _bulk and "baby" not in _bulk, "...and not in ours")
    describing.write_text(
        describing.read_text(encoding="utf-8")
        .replace("call a bunch of them = ones",
                 "call a bunch of them = souls"),
        encoding="utf-8")
    check("souls" in t.command(save, "move all the lonely ones to the village"),
          "even the catch-all noun for a group is yours")

    print("\n-- the park's dials answer to the name you gave them --")
    # The last one-way file. settings.txt took your word in and the settings
    # list went on printing ours, from a table in code -- so you could rename
    # a dial, be understood perfectly, and never once see your own word.
    settings = pathlib.Path(C._vocab_dir()) / "settings.txt"
    # It used to appear only once you first said 'change something' -- the file
    # naming the park's dials didn't exist for anyone who hadn't already found
    # the verb.
    check(settings.exists(), "settings.txt is there from the first turn")
    t._setting_words()                      # seed it anyway, so the rest is real
    check("how fast life goes" in t.command(save, "settings"),
          "shipped: how fast life goes")
    settings.write_text(
        settings.read_text(encoding="utf-8")
        .replace("how fast life goes = lifecycle_pace",
                 "how quick life is = lifecycle_pace"),
        encoding="utf-8")
    listing = t.command(save, "settings")
    check("how quick life is" in listing, "a dial is called what YOU call it")
    check("how quick life is" in listing
          and "how fast life goes" not in listing,
          "...and the shipped word is gone")
    check("how quick life is" in t.command(save, "change how quick life is to 2"),
          "...and changing it answers in your word too")
    # Adding a word is not renaming: the shipped one still prints, exactly as
    # critter_fields.txt behaves, so nobody's list moves under them for adding
    # a synonym.
    settings.write_text(settings.read_text(encoding="utf-8")
                        + "\nspeed = lifecycle_pace\n", encoding="utf-8")
    check("how quick life is" in t.command(save, "settings"),
          "adding a word doesn't move the printed one")
    check("how quick life is" in t.command(save, "change speed to 3"),
          "...and the added word is understood")

    print("\n-- the note under each line of help --")
    # The last big block of help still written in code. Same bargain as
    # how_close.txt: the SHAPE of a verb is a rule, the sentence ABOUT it
    # is yours.
    shipped_help = t.command(save, "help")
    check("with nothing after it" in shipped_help,
          "as shipped, 'look' carries its note")
    notes_path = C._vocab_what_each_does_path()
    check(notes_path.exists(),
          "the file is seeded on load, not the first time you ask for help")
    notes_path.write_text(
        notes_path.read_text(encoding="utf-8")
        .replace("look = with nothing after it, the room you're standing in",
                 "look = have a look round wherever you are")
        .replace("leave = step back out to the park", "leave = off"),
        encoding="utf-8")
    reworded = t.command(save, "help")
    check("have a look round wherever you are" in reworded,
          "reword a note and help says your words")
    # The whole sentence, not a fragment: another verb's note opens with the
    # same four words, so a short needle here passes for the wrong reason.
    check("with nothing after it, the room you're standing in" not in reworded
          and "have a look round" in reworded,
          "...and stops saying its own")
    check("step back out to the park" not in reworded
          and "leave" in reworded,
          "a note set to 'off' is not printed, but the verb still is")
    one = t.command(save, "help look")
    check("have a look round wherever you are" in one,
          "asking about one thing uses your wording too")

    print("\n-- a blanked or missing line keeps the park's own word --")
    path.write_text(
        path.read_text(encoding="utf-8").replace("call a baby = wee one", ""),
        encoding="utf-8")
    check("baby" in creature_line(save),
          "with the line gone, it falls back to 'baby' rather than nothing")

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        for f in _failures:
            print("   - " + f)
        return 1
    print("ALL PASS -- the words go both ways.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
