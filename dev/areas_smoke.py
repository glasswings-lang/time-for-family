"""areas_smoke - the park has a shape, and it costs nobody their exits.

park_words/areas.txt gives each room an area; rooms sharing one are "nearby"
each other when you ask where you can go. See
docs/design/areas-and-neighbours.md -- this pins the four decided rules, and
the fourth is the one that matters most:

    drawing a map must never make a room harder to reach than it is today.

So the checks come in two halves. The second half is the feature. The FIRST
half is that a park with nothing in areas.txt answers exactly as it did before
-- most parks will never have an area, and a feature that changes their reply
by existing has already failed. That check is not a formality; it is the point.

Also pinned, because both were wrong in the first draft and only showed up by
running it:

  - "elsewhere in the park" is LAST in a list of areas, never sorted among
    them. Sorted alphabetically it landed ahead of "indoors" and read as
    though it were an area of its own, which is precisely what it is not.
  - a room's creature COUNT appears beside its name. pluralize() returns the
    word alone, so the obvious call produced "the bird house - creatures".

Run from project root:   python dev/areas_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    save = str(pathlib.Path(tempfile.mkdtemp(prefix="tff_areas_")) / "p.json")
    t.command(save, "look")

    # Same honest-build helper as empty_rooms_smoke: digging has a daily limit,
    # so a build can fail for want of materials rather than anything under test.
    def build(kind, name):
        for _ in range(20):
            b = t.command(save, f"build an {kind} room called {name}")
            if name.lower() in b.lower() and "built" in b.lower():
                return True
            t.command(save, "dig 400")
        return False

    made = sum(build(k, n) for k, n in (
        ("aviary", "the owl roost"),
        ("aviary", "the bird house"),
        ("aviary", "Aviary 11"),
        ("outdoor", "the glimmer pond"),
        ("indoor", "Indoor 9"),
    ))
    check(made == 5, f"test setup: built {made} of 5 rooms")

    # Residents placed directly rather than adopted: species have room-type
    # rules, and every check here only ever asks how MANY a room has.
    def populate(name, n):
        state = t._load(save)
        for room in state.get("rooms", []):
            if room.get("name", "").lower() == name.lower():
                room.setdefault("creatures", []).extend(
                    {"name": f"Resident {i + 1}", "species": "tribble"}
                    for i in range(n))
        t._save(state)

    populate("the owl roost", 3)
    populate("the bird house", 9)
    populate("the glimmer pond", 5)

    def ask(where):
        t.command(save, "leave")
        if where:
            t.command(save, f"go to {where}")
        return t.command(save, "north")

    areas_file = t._vocab_areas_path()

    print("\nan unauthored park is untouched (rule 4)")
    areas_file.write_text("# nothing here yet\n", encoding="utf-8")
    r = ask("the owl roost")
    check("no compass" in r.lower(),
          "with no areas set, the old reply is what comes back", r[:70])
    check("the bird house" in r and "Indoor 9" in r,
          "...and it still names the rooms individually", r[:90])

    areas_file.write_text(
        "# the keeper's own comment\n"
        "\n"
        "the owl roost    = the aviaries\n"
        "the bird house   = the aviaries\n"
        "Aviary 11        = the aviaries\n"
        "the glimmer pond = waterside\n"
        "a room that was bulldozed = the woodland\n",
        encoding="utf-8")

    print("\nstanding in an area")
    r = ask("the owl roost")
    check("in the aviaries" in r, "your area is named", r[:80])
    check("the bird house" in r, "a room sharing it is named", r[:110])
    # Was `"9 creatures" in r`. Changed 2026-08-22: the reply now names the
    # SPECIES ("9 tribbles"), because a bare number tells you a room is worth
    # visiting and not what is in it, and this was the one place in the game
    # that counted instead of naming (the keeper: "you do need to be told what
    # creatures are in a room, whether it's in an area or not").
    #
    # The original intent survives intact and is what is checked here: a
    # NUMBER has to reach the line. pluralize() returns the word alone, so the
    # obvious call rendered "the bird house - creatures" -- the bug this check
    # was written for. Naming the species without the count would slip past a
    # check that only looked for the word.
    check("9 " in r and "— creatures" not in r and "- creatures" not in r,
          "...with a count on it, never a bare 'creatures'", r[:110])
    check("waterside" in r, "another area is named", r[:140])
    check("waterside" in r and "the glimmer pond" not in r,
          "...but that area's ROOMS are not listed - that is the win", r[:140])
    check("Aviary 11" in r and "empty" in r.lower(),
          "an empty neighbour is collapsed but still named", r[:140])

    print("\nrule 2: the village is reachable, never 'nearby'")
    village = t._village_name(t._load(save))
    nearby_half = r.split("Other areas")[0]
    check(bool(nearby_half.strip())
          and village.lower() not in nearby_half.lower(),
          "the village is not listed among nearby rooms", nearby_half[:90])

    print("\nrule 3: a room with no area stays reachable")
    r_here = ask("the owl roost")
    check("elsewhere in the park" in r_here,
          "an unplaced room shows up as 'elsewhere in the park'", r_here[:150])
    tail = r_here.split("Other areas:")[1] if "Other areas:" in r_here else ""
    check(tail.strip().startswith("indoors") is False
          and tail.find("elsewhere in the park") > tail.find("waterside"),
          "'elsewhere in the park' comes LAST, not sorted among the areas",
          tail[:90])

    r = ask("Indoor 9")
    check("isn't in any area" in r, "standing in one says so plainly", r[:80])
    check("the aviaries" in r and "waterside" in r,
          "...and still names every area", r[:140])

    print("\nrule 4: 'go to' reaches an unplaced room from anywhere")
    t.command(save, "leave")
    r = t.command(save, "go to Indoor 9")
    check("Indoor 9" in r and "which room" not in r.lower(),
          "'go to Indoor 9' still steps into it", r[:70])

    print("\nout in the park")
    r = ask("")
    check("areas" in r.lower() and "the aviaries" in r,
          "the park answers with its areas", r[:100])

    print("\na line naming a room that no longer exists")
    check(bool(ask("the owl roost").strip())
          and "woodland" not in ask("the owl roost"),
          "a stale line is skipped in silence, not announced or crashed on")

    print("\nthe reply is lines, and each line is its own editable entry")
    r = ask("the owl roost")
    lines = [ln for ln in r.split("\n") if ln.strip()]
    check(len(lines) == 4,
          "four short lines, not one long one", f"{len(lines)} lines")
    check(lines[0].endswith("."), "each line ends in a full stop, so a "
          "screen reader pauses", lines[1] if len(lines) > 1 else "")
    check(all(ln.endswith(".") for ln in lines),
          "...all of them", [ln[-25:] for ln in lines])

    # announcements.txt is 'key: template', ONE LINE EACH, read with a
    # per-line loop -- so a literal newline inside a value orphans everything
    # after it, and the orphan has no colon so it is skipped in silence. The
    # whole reply above is assembled from one key per line for that reason.
    # Scoped to our own keys on purpose: two older entries elsewhere in the
    # registry do embed newlines, and that is a separate question from this.
    import tff_announcements as A
    embedded = [k for k, v in A.DEFAULT_ANNOUNCEMENTS.items()
                if k.startswith("direction_area") and "\n" in v]
    check(not embedded,
          "no direction_area line smuggles a newline into one entry",
          embedded)

    # ---- emptying a message means silence ----
    #
    # General announcements behaviour rather than an areas one, but it lives
    # here because this smoke already installs the sandbox and already drives
    # _say. announcement_drift_smoke would be the thematic home and does not
    # sandbox itself -- it only ever touches tff_announcements and its own temp
    # dir -- so importing tff_play into it would reach the real user_data.
    #
    # Emptying a line used to do nothing visible: _say fell back to its
    # code-side backup, so the game said the shipped wording and the edit
    # looked ignored. "Never empty" was a rule about accidents that had grown
    # to override a decision.
    print("\nemptying a message silences it")
    import tff_announcements as A2

    def set_line(key, value):
        p = E.TEXT_DIR / "announcements.txt"
        # The file holds only the lines a keeper has written there.
        kept = [ln for ln in p.read_text(encoding="utf-8").splitlines()
                if not ln.startswith(key + ":")]
        p.write_text("\n".join(kept + [f"{key}:{value}", ""]),
                     encoding="utf-8")
        A2.load_announcements(E.TEXT_DIR)

    KEY, BACKUP = "meter_low_one", "{meter} is getting low in {room_name}."
    kw = dict(meter="Food", room_name="the nook")
    set_line(KEY, " " + BACKUP)
    check(t._say(KEY, BACKUP, **kw) != "", "test setup: it speaks normally")
    set_line(KEY, "")
    check(BACKUP and t._say(KEY, BACKUP, **kw) == "",
          "emptied, it says nothing at all -- with a real fallback available, "
          "so this is a decision and not an empty default")
    A2.load_announcements(E.TEXT_DIR)
    check(BACKUP and t._say(KEY, BACKUP, **kw) == "",
          "...and is still silent on the next launch")

    print("\nbut DELETING the line is a gap, not a decision")
    p = E.TEXT_DIR / "announcements.txt"
    txt = p.read_text(encoding="utf-8")
    p.write_text("\n".join(ln for ln in txt.splitlines()
                           if not ln.startswith(KEY + ":")), encoding="utf-8")
    A2.load_announcements(E.TEXT_DIR)
    check(t._say(KEY, BACKUP, **kw) != "",
          "a deleted line comes back, so a slip can't lose a message")

    print("\nsilencing one line of a reply removes it, leaving no hole")
    set_line("direction_area_howto_room", "")
    r = ask("the owl roost")
    check(all(ln.strip() for ln in r.split("\n")),
          "no blank line is left behind", r)
    check(len([ln for ln in r.split("\n") if ln.strip()]) == 3,
          "three lines now, not four with a gap", r)
    check(bool(r.strip()) and "Say 'leave'" not in r,
          "the silenced line is genuinely gone", r)

    print("\nsetting an area from inside the game")
    t.command(save, "leave")
    r = t.command(save, "the owl roost is in the aviaries")
    check("the aviaries" in r, "'<room> is in <area>' works", r[:70])
    r = t.command(save, "put the glimmer pond in waterside")
    check("waterside" in r, "'put <room> in <area>' works too", r[:70])
    r = t.command(save, "the glimmer pond belongs in the woodland")
    check("Moved" in r and "waterside" in r,
          "changing area says what it moved out of", r[:80])
    t.command(save, "go to Indoor 9")
    r = t.command(save, "this room is in indoors")
    check("Indoor 9" in r and "indoors" in r,
          "'this room is in <area>' uses where you're standing", r[:70])
    t.command(save, "leave")
    r = t.command(save, "this room is in indoors")
    check("out in the park" in r,
          "...and says so plainly when you're not in one", r[:70])
    r = t.command(save, "the shed that isn't there is in the woodland")
    check("don't see a room" in r, "an unknown room is answered, not crashed",
          r[:70])

    # Both of these were live bugs, found by playing rather than by testing.
    print("\nmaking an area on its own is answered, not dead-ended")
    for cmd in ("make a new area called the woodland",
                "create an area called the woodland",
                "add an area the woodland",
                "new area the woodland"):
        r = t.command(save, cmd)
        check(bool(r.strip()) and "don't know the word" not in r.lower(),
              f"{cmd!r} isn't a dead end", r[:60])
        check("is in" in r,
              "...it points at the phrasing that does work", r[:80])

    print("\nfiller words don't become part of the area name")
    r = t.command(save, "the owl roost is in a new area called the woodland")
    check("into the woodland" in r or "in the woodland" in r,
          "'a new area called X' names the area X", r[:80])
    check("a new area called the woodland" not in
          areas_file.read_text(encoding="utf-8"),
          "and nothing nonsense was written to the file")
    # Those two cases moved the owl roost to the woodland. Put it back, or the
    # next check reads a park this section quietly rearranged under it.
    t.command(save, "the owl roost is in the aviaries")

    print("\n...and it actually took effect")
    r = ask("the owl roost")
    check("in the aviaries" in r, "the reply reflects the new area", r[:60])

    print("\n'put' still moves a creature -- the verb isn't stolen")
    r = t.command(save, "put Resident 1 in the bird house")
    # The reply may be a which-one question rather than a move -- either is
    # fine here, and neither is the AREA code. The positive is just that the
    # park answered as itself.
    check(bool(r.strip()) and "area" not in r.lower(),
          "'put <creature> in <room>' never reaches the area code", r[:80])

    print("\nthe keeper's file keeps its shape when we write to it")
    areas_file.write_text(
        "# a comment of mine\n"
        "\n"
        "the bird house = the aviaries\n"
        "a room that was bulldozed = the woodland\n",
        encoding="utf-8")
    t.command(save, "the owl roost is in the aviaries")
    t.command(save, "the glimmer pond is in waterside")
    after_write = areas_file.read_text(encoding="utf-8")
    check("# a comment of mine" in after_write, "the comment is still there")
    check("a room that was bulldozed = the woodland" in after_write,
          "so is the line we can't resolve")
    check("the owl roost = the aviaries" in after_write,
          "and the new line was added")
    check("the owl roost = the aviaries" in after_write
          and "\n\n\n" not in after_write,
          "no blank-line creep from repeated writes",
          repr(after_write[-60:]))
    t.command(save, "the owl roost is in the woodland")
    body = areas_file.read_text(encoding="utf-8")
    check(body.lower().count("the owl roost =") == 1,
          "changing a room's area replaces its line, never duplicates it")

    # The old "the file is only ever read" section used to live here. It is
    # gone because it is no longer true -- step 3 writes to the file -- and
    # because the section above supersedes it: proving a comment survives a
    # WRITE is strictly stronger than proving it survives a read.

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        sys.exit(1)
    print("ALL PASS -- the park has a shape and nothing got harder to reach.")


if __name__ == "__main__":
    main()
