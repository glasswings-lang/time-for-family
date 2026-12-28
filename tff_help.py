# SPDX-License-Identifier: CC0-1.0
"""tff_help.py -- the help: a short menu, and a page for each thing on it.

22 Dec 2026, the keeper, asked whether help told people everything the game
does: "I don't think so, and it needs to." It was one alphabetical list of
forty-odd shapes in angle brackets, nine with no explanation, and nothing at all
about areas, the village, families, or how the park works.

The WRITING is in tff_announcements (help_menu_*, help_page_*), like every other
sentence. A page is a title, then lines of "  what you type: what happens".
What you type is a real command with a name from the reader's own park in it, so
dev/help_complete_smoke.py can type every one of them, and can say which of the
game's commands no page mentions. That is what keeps this whole.
"""
import tff_grammar

# page -> the other words that ask for it.
PAGES = {
    "start": ("starting", "getting started", "begin", "new", "basics",
              "how to play"),
    "looking": ("looking around", "getting around", "places", "going"),
    "caring": ("care for animals", "animals", "creatures", "critters"),
    "families": ("family", "babies", "breeding", "pairs", "friends"),
    "rooms": ("room", "building", "areas"),
    "things": ("thing", "treasures", "gifts", "digging"),
    "making": ("inventing", "new animals", "making animals", "questions"),
    "words": ("teaching", "my words", "vocabulary"),
    "people": ("sharing", "passwords", "password", "who can come in", "owner"),
    "park": ("the park", "sound", "sounds", "time", "saving"),
    "world": ("how it works", "the world", "ages", "the village", "the den",
              "the wild"),
}
# page -> (its line on the menu, the page): the names of the two messages.
SAID_BY = {
    "start": ("help_about_start", "help_page_start"),
    "looking": ("help_about_looking", "help_page_looking"),
    "caring": ("help_about_caring", "help_page_caring"),
    "families": ("help_about_families", "help_page_families"),
    "rooms": ("help_about_rooms", "help_page_rooms"),
    "things": ("help_about_things", "help_page_things"),
    "making": ("help_about_making", "help_page_making"),
    "words": ("help_about_words", "help_page_words"),
    "people": ("help_about_people", "help_page_people"),
    "park": ("help_about_park", "help_page_park"),
    "world": ("help_about_world", "help_page_world"),
}
EVERYTHING = ("everything", "all", "all of it", "the lot", "more")
WHOLE_MENU = ("me", "can i do", "can i say", "can i type", "do i do",
              "else can i do", "commands", "topics", "help")


def names_for(state, room=None):
    """Real names from this park for the examples, or likely ones."""
    rooms = state.get("rooms") or []
    lived_in = [r for r in rooms if r.get("creatures")]
    room = room if room in rooms else (lived_in or rooms or [None])[0]
    folk = (room or {}).get("creatures") or [
        c for r in lived_in for c in r["creatures"]]
    return {"room": (room or {}).get("name") or "Indoor 1",
            "creature": (folk[0].get("name") if folk else None) or "Luna",
            "animal": (folk[0].get("species") if folk else None) or "cat"}


def page_named(word):
    word = " ".join((word or "").lower().split()).strip(" .,!?'\"")
    return next((p for p, also in PAGES.items() if word == p or word in also),
                None)


def lines_of(page_text):
    """[(what you type, what happens)] from one page."""
    out = []
    for line in page_text.splitlines()[1:]:
        said, colon, does = line.strip().partition(": ")
        if colon and line.startswith("  "):
            out.append((said, does))
    return out


def group_of(said, words):
    """Which of the game's commands this line is one of, or None."""
    parts = said.lower().split()
    for n in range(len(parts), 0, -1):
        if " ".join(parts[:n]) in words:
            return words[" ".join(parts[:n])]
    return None


def about(word, words, pages, notes, also, see):
    """One command, or any other word the pages use: what it takes, every
    example of it, and where the rest is. None when nothing mentions it."""
    word = " ".join((word or "").lower().split()).strip(" .,!?'\"")
    group = words.get(word)
    exact, loose = [], []
    for page, text in pages.items():
        # What isn't a command: how the park works.
        loose += [(page, line) for line in text.splitlines()[1:]
                  if not group and not line.startswith("  ")
                  and word in line.lower()]
        for said, does in lines_of(text):
            row = (page, "  %s: %s" % (said, does))
            if group and group_of(said, words) == group:
                exact.append(row)
            elif not group and word in said.lower().split():
                exact.append(row)
            elif not group and word in (said + " " + does).lower():
                loose.append(row)
    rows = exact or loose
    if rows:                    # the page with most about it, and each once
        pages_hit = [page for page, _row in rows]
        best = max(pages_hit, key=pages_hit.count)
        rows = sorted(rows, key=lambda r: r[0] != best)
        seen = {}
        for page, row in rows:
            seen.setdefault(row.partition(": ")[0], (page, row))
        rows = list(seen.values())
    if not rows and not group:
        return None
    out = [row for _page, row in rows]
    if group:
        note = tff_grammar._note_for(group, notes)
        if note:
            out.insert(0, note)
        others = sorted(w for w, g in words.items() if g == group and w != word)
        if others:
            out.append(also(", ".join(others)))
    if rows:
        out.append(see(rows[0][0]))
    return "\n".join([word] + out)
