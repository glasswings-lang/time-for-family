"""Headless test of the play-by-typing layer (tff_play.py).

Drives a full loop the way an AI (or a hearthkin tool) would — look, adopt,
dig, build, move, care, breed — against a throwaway save, and checks each
verb returns sensible plain-English. This is the Phase-3 regression guard;
it complements headless_smoke.py (which tests the engine mechanics) by
exercising the AI-facing narration + command layer.

Run from project root:   python dev/play_smoke.py
Never touches the real state.json (uses a temp save). Exit 0 = clean.
"""

import pathlib
import re
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def _is_named(name):
    """True when some creature in the park really is called `name`.

    The invariant a rename check should test. Reading the reply's
    English tests the wording instead, and the wording is editable."""
    import tff_engine          # imported inside main(), so fetch it here
    low = name.strip().lower()
    return any(c.get("name", "").strip().lower() == low
               for c in tff_engine.all_creatures(tff_engine.load_state()))


def main():
    sys.path.insert(0, str(ROOT))
    # Never touch the real player's user_data -- see dev/_sandbox.py.
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import atexit
    import shutil
    import tff_play
    import tff_play_core
    import tff_vocab
    import tff_engine
    import tff_room_author
    import tff_species_author

    # Sandbox the CONTENT dirs (species / room types / text) onto a throwaway
    # copy of assets/, so the smoke can never read OR write the real player's
    # user_data. (Without this it ran against real game data -- a completed
    # make-a-critter / make-a-room would have written species/room files into
    # the actual park.) The two authors bind their dirs by value at import.
    _tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_play_smoke_"))
    atexit.register(shutil.rmtree, _tmp, ignore_errors=True)
    _ud = _tmp / "user_data"
    _td, _ty = _ud / "text", _ud / "types"
    shutil.copytree(ROOT / "assets" / "types", _ty)
    shutil.copytree(ROOT / "assets" / "text", _td)
    tff_engine.USER_DATA_DIR = _ud
    tff_engine.TEXT_DIR = _td
    tff_engine.TYPES_DIR = _ty
    tff_engine.SPECIES_DIR = _ty / "species"
    tff_engine.ROOM_TYPES_DIR = _ty / "room_types"
    tff_room_author.ROOM_TYPES_DIR = _ty / "room_types"
    tff_room_author.SPECIES_DIR = _ty / "species"
    tff_species_author.SPECIES_DIR = _ty / "species"
    tff_species_author.TEXT_DIR = _td
    tff_engine.load_types()
    tff_engine.load_text_assets()
    tff_engine.load_announcements(_td)
    tff_play_core._content_loaded = True

    save = pathlib.Path(tempfile.gettempdir()) / "tff_play_smoke_state.json"
    if save.exists():
        save.unlink()
    save = str(save)

    # Learn into a throwaway vocabulary file, never the real player's one.
    aliases = pathlib.Path(tempfile.gettempdir()) / "tff_play_smoke_aliases.json"
    if aliases.exists():
        aliases.unlink()
    tff_play_core._ALIASES_PATH_OVERRIDE = aliases

    print("Playing a full loop via the text-adventure command parser:\n")

    def do(cmd, who=""):
        return tff_play.command(save, cmd, who=who)

    r = do("look")
    check("empty" in r.lower() or "waiting" in r.lower(),
          "'look' (fresh park) invites you to adopt", r[:80])

    r = do("adopt cat")
    check("dig" in r.lower() and "build" in r.lower(),
          "'adopt cat' with no room -> refuses, points to dig+build", r[:80])

    r = do("adopt a dragon")
    check("don't know" in r.lower() and "dragon" in r.lower(),
          "'adopt a dragon' -> offers to learn the word", r[:80])

    r = do("dig 5 times")
    check(r.lower().startswith("dug"), "'dig 5 times' -> reports the haul", r[:80])

    # Grant materials directly so build is deterministic (the AI would dig
    # for these; we don't want the test to depend on dig randomness).
    tff_engine.STATE_FILE = pathlib.Path(save)
    st = tff_engine.load_state()
    inv = st.setdefault(
        "inventory",
        {"common": {}, "uncommon": {}, "objects": {}, "treasures": {}})
    for nm in tff_engine.ITEMS_COMMON:
        inv["common"][nm] = 999
    for nm in tff_engine.ITEMS_UNCOMMON:
        inv["uncommon"][nm] = 999
    tff_engine.save_state(st)

    r = do("build an indoor room called Cozy Room")
    check("built" in r.lower() and "cozy room" in r.lower(),
          "'build an indoor room called Cozy Room' -> built", r[:80])

    r = do("build treehouse")
    check("no room type" in r.lower(),
          "'build treehouse' -> lists available types", r[:80])

    # Now that a room is ready, adoption welcomes a pair straight into it
    # (space-first adoption — the sanctuary is never a staging area).
    r = do("adopt cat")
    check("welcom" in r.lower() and "cozy room" in r.lower(),
          "'adopt cat' with a room ready -> pair welcomed into it", r[:80])

    # 'adopt <species> to <room>' targets a named room (from a logged miss).
    do("expand Cozy Room by 4")   # make room for another pair
    r = do("adopt cat into Cozy Room")
    check("welcom" in r.lower() and "cozy room" in r.lower(),
          "'adopt cat into Cozy Room' -> welcomed into the named room", r[:80])
    r = do("adopt cat to Nowhere Room")
    check("no room called" in r.lower() or "did you mean" in r.lower(),
          "'adopt ... to <bad room>' -> clear miss, not a species error", r[:80])

    # Put a creature in the village (the sanctuary) so we can test moving one
    # into a room. Adoption no longer seeds the village, so seed it directly.
    st = tff_engine.load_state()
    tff_engine.seed_village_pair(st, "cat")
    # Give the villager a unique sentinel name so `move <name>` can't collide
    # with a random-named cat already in Cozy Room (that collision made this
    # test flaky ~1 run in 3 -- random names aren't seeded here).
    villager = "Villagerbramble"
    st["village"][0]["name"] = villager
    tff_engine.save_state(st)

    # 'pet village' -- a NAMED place -- tends the village, it does NOT fuzz to a
    # creature name. (Logged bug: 'pet village' -> "did you mean a creature
    # named Trilla and Prilla?". Places are now surfaced into park_words and
    # resolved before creatures.) Snapshot/restore around it: petting raises the
    # villager's affection, and a later status test controls that villager's
    # state, so this assertion must leave no trace.
    _snap = tff_engine.load_state()
    r = do("pet village")
    # Pinned on WHAT HAPPENED, not on the sentence: village care goes through
    # _care_village now (same shape as the den's), so the old exact phrasing
    # would fail a working fix. The invariant is that it tends the village and
    # never fuzzes 'village' onto a creature whose name looks a bit like it.
    check(villager.lower() in r.lower()
          and "did you mean" not in r.lower()
          and "couldn't find" not in r.lower(),
          "'pet village' (named place) tends the village, not creature-fuzz",
          r[:100])
    tff_engine.save_state(_snap)

    r = do(f"move {villager} to Cozy Room")
    check(("moved" in r.lower() or "welcom" in r.lower())
          and "cozy room" in r.lower(),
          f"'move {villager} to Cozy Room'", r[:80])

    r = do("move Nobody to Cozy Room")
    check("couldn't find" in r.lower(),
          "'move Nobody to Cozy Room' -> not found", r[:80])

    # Tending a room now requires standing in it (the keeper, 2026-08-02:
    # "everything in rooms stays in those rooms" -- caring from across the
    # park told their they were somewhere they were not). These checks are about
    # typo-mending and meter phrasing, not distance, so step in first and
    # keep testing what they were written to test.
    do("go to Cozy Room")
    r = do("care for Cozy Room")
    do("leave")
    check("cozy room" in r.lower()
          and ("refill" in r.lower() or "affection" in r.lower()),
          "'care for Cozy Room' -> meters + affection", r[:80])

    r = do("breed Cozy Room")
    check(isinstance(r, str) and len(r) > 0,
          "'breed Cozy Room' -> a sensible status line", r[:80])

    r = do("look at Cozy Room")
    check("cozy room" in r.lower() and "slot" in r.lower(),
          "'look at Cozy Room' -> describes it", r[:80])

    r = do(f"look at {villager}")
    check(villager.lower() in r.lower() and "lives in" in r.lower(),
          f"'look at {villager}' -> describes the creature", r[:80])

    # A GROUP phrase whose location happens to contain a real creature's name
    # as a substring must NOT be stolen by the creature-substring fallback.
    # Play log had 'look pairs in bin' returning the chinchilla Bin instead
    # of the group of pairs in the tribble bin room, because Bin's name sat
    # inside 'bin'. The reorder in look() tries the group parse first, and
    # surfaces its own 'no such room' error rather than fuzzy-matching a
    # creature whose name happens to sit in the location word.
    r = do("look pairs in Pebble")
    # Tight check: the fix surfaces the group parser's own 'no such room'
    # error naming the location. On the old code this variously returned
    # Pebble's own description ('Lives in: Cozy Room') OR an ambiguous
    # 'which creature did you mean' when other cats' names matched too --
    # so a loose 'lives in' check falsely passed on old code with multiple
    # named cats around. The exact phrasing ties the check to the fix.
    check("room called 'pebble'" in r.lower(),
          "'look pairs in <a creature's name>' -> group-shaped miss "
          "('no such room' error), not stolen by creature substring", r[:100])

    # 'adopt female cat' -- a sex qualifier on the species used to hard-fail
    # ("I don't know 'female cat' yet"). Adoption welcomes PAIRS so the sex
    # can't be honoured, but the phrasing now peels 'female' and welcomes a
    # pair as if the player had typed bare 'adopt cat'. Play log had this
    # exact wall on 'adopt female dog to front yard'.
    r = do("adopt female cat")
    check("welcom" in r.lower() and "don't know" not in r.lower(),
          "'adopt female cat' -> welcomes a pair (sex qualifier peeled), "
          "no 'don't know'", r[:100])

    # 'pet expecting' -- the game NAMES the expecting pairs in its own
    # announcements and in 'look expecting', but on old code 'pet expecting'
    # dead-ended at "I don't know 'expecting' yet" and offered to learn it
    # as a species. Now _resolve_collective recognises 'expecting' /
    # 'pregnant' / etc as the parents from state's expecting records, and
    # care()/pet fans out to them.
    _st = tff_engine.load_state()
    _room = _st["rooms"][0]
    _ids = [c["id"] for c in _room.get("creatures", [])[:2]]
    _st.setdefault("expecting", []).append({
        "id": "smoke_exp_1",
        "species": "cat",
        "room_id": _room["id"],
        "parent_ids": _ids,
        "babies": [],
        "conceived_at": 0,
        "due_at": 999999999999,
    })
    tff_engine.save_state(_st)
    r = do("pet expecting")
    check("don't know" not in r.lower()
          and ("expecting" in r.lower() or "cared" in r.lower()
               or "pet" in r.lower() or "beloved" in r.lower()),
          "'pet expecting' -> pets the parents of expecting pairs, "
          "not a dead end", r[:150])
    # Clean up so later checks don't see a fake expecting record.
    _st = tff_engine.load_state()
    _st["expecting"] = [e for e in _st.get("expecting", [])
                        if e.get("id") != "smoke_exp_1"]
    tff_engine.save_state(_st)

    # 'neaten names' -- a synonym for the built-in 'tidy names'. The words
    # ship as editable seeds in park_words/actions.txt, so an operator can
    # teach their own synonyms too. Old code answered 'neaten' as an unknown
    # word; the fix seeds neaten/sort/straighten/declutter as tidy synonyms
    # in the actions template.
    r = do("neaten names")
    check("don't know the word" not in r.lower()
          and ("tidied" in r.lower() or "no shared names" in r.lower()
               or "renamed" in r.lower() or "everyone" in r.lower()),
          "'neaten names' -> the actions.txt synonym runs tidy_names",
          r[:100])

    # views.txt -- teach 'up the duff' as a synonym for the expecting view.
    try:
        _views_path = pathlib.Path(tff_play._vocab_views_path())
        tff_play._seed_file(_views_path, tff_play._views_template())
        _views_path.write_text(
            _views_path.read_text(encoding="utf-8")
            + "\nup the duff = expecting\n", encoding="utf-8")
    except AttributeError:
        check(False, "views.txt: _vocab_views_path missing -- file move "
              "not applied", "AttributeError")
        _views_path = None
    if _views_path is not None:
        # Seed an expecting record so the group has something to describe.
        _st = tff_engine.load_state()
        _room = _st["rooms"][0]
        _ids = [c["id"] for c in _room.get("creatures", [])[:2]]
        _st.setdefault("expecting", []).append({
            "id": "smoke_exp_2",
            "species": "cat",
            "room_id": _room["id"],
            "parent_ids": _ids,
            "babies": [],
            "conceived_at": 0,
            "due_at": 999999999999,
        })
        tff_engine.save_state(_st)
        r = do("pet up the duff")
        check("don't know" not in r.lower()
              and ("expecting" in r.lower() or "cared" in r.lower()
                   or "pet" in r.lower() or "beloved" in r.lower()),
              "views.txt: a hand-taught 'up the duff = expecting' routes to the "
              "expecting group next turn", r[:150])
        _st = tff_engine.load_state()
        _st["expecting"] = [e for e in _st.get("expecting", [])
                            if e.get("id") != "smoke_exp_2"]
        tff_engine.save_state(_st)

    # 'move X into Y' -- move only knew ' to ' as a destination separator,
    # so 'move all from den into aviary' fell off a cliff into the syntax
    # help. Play log had the keeper bouncing off that wall four times.
    do("expand Cozy Room by 2")   # make sure the move has a slot to land in
    _st_move = tff_engine.load_state()
    _st_move.setdefault("den", []).append({
        "id": "smoke_den_into_1",
        "name": "Smokeinto",
        "species": "cat",
        "age_seconds": 0,
        "mature_at": 999999999999.0,
        "affection": 0.5,
        "sex": "F",
    })
    tff_engine.save_state(_st_move)
    r = do("move Smokeinto into Cozy Room")
    check("welcomed" in r.lower() and "cozy room" in r.lower(),
          "move accepts ' into ' as a destination separator, not just ' to '",
          r[:100])
    _st_move = tff_engine.load_state()
    _st_move["den"] = [d for d in _st_move.get("den", [])
                       if d.get("id") != "smoke_den_into_1"]
    for _room in _st_move.get("rooms", []):
        _room["creatures"] = [c for c in _room.get("creatures", [])
                              if c.get("id") != "smoke_den_into_1"]
    tff_engine.save_state(_st_move)

    # dig_report_many -- 'Dug N times and found: ...'; every big dig.
    import tff_announcements as _A_dig
    _old_dig = _A_dig.ANNOUNCEMENTS.get("dig_report_many")
    _A_dig.ANNOUNCEMENTS["dig_report_many"] = "Scoured the ground {digs_done} times: {haul}!"
    r = do("dig 3 times")
    check("Scoured the ground" in r,
          "dig_report_many override reaches the next dig -- 'Dug N times "
          "and found: ...' is now file-editable", r[:100])
    if _old_dig is None:
        _A_dig.ANNOUNCEMENTS.pop("dig_report_many", None)
    else:
        _A_dig.ANNOUNCEMENTS["dig_report_many"] = _old_dig

    # adopt_welcomed -- the reply on a successful adoption. Prove it's
    # rewordable through the ANNOUNCEMENTS override path.
    import tff_announcements as _A_adopt
    _old_wel = _A_adopt.ANNOUNCEMENTS.get("adopt_welcomed")
    _A_adopt.ANNOUNCEMENTS["adopt_welcomed"] = (
        "*happy tears* {names} joined us in {room_name}!")
    r = do("adopt cat")
    check("*happy tears*" in r and "joined us in" in r,
          "adopt_welcomed override reaches the next adopt -- the welcome "
          "message is now file-editable", r[:100])
    if _old_wel is None:
        _A_adopt.ANNOUNCEMENTS.pop("adopt_welcomed", None)
    else:
        _A_adopt.ANNOUNCEMENTS["adopt_welcomed"] = _old_wel

    # The two most-read blocks in the game: the line under every creature in
    # every room, and the room heading above them. Every WORD inside was
    # already yours; the frame holding them together was English in Python, so
    # the lines you read most were the ones you couldn't touch.
    import tff_announcements as _A_desc
    _old_desc = {k: _A_desc.ANNOUNCEMENTS.get(k)
                 for k in ("creature_line", "room_heading", "room_care",
                           "breed_tag_soon")}
    _A_desc.ANNOUNCEMENTS["creature_line"] = (
        "{name}, {a} {mood} {kind} -- {stage}, {sex}, {age}, {fuss}{tag}")
    _A_desc.ANNOUNCEMENTS["room_heading"] = (
        "~ {name} ~ {filled}/{slots} home to {a} {kind} bunch")
    _A_desc.ANNOUNCEMENTS["room_care"] = "Looking after: {meters}"
    _A_desc.ANNOUNCEMENTS["breed_tag_soon"] = " (grown up in {when})"
    # A room small enough to list its animals one by one: past the
    # at-a-glance cap a room summarises instead, and that's a different block.
    _rm_desc = next((rm for rm in tff_engine.load_state()["rooms"]
                     if 0 < len(rm.get("creatures") or []) <= 6), None)
    r = do("look at %s" % (_rm_desc or {}).get("name", "Cozy Room"))
    check("~ " in r and "bunch" in r,
          "room_heading override reaches the room block -- the most-read "
          "heading in the game is file-editable", r[:90])
    check("Looking after:" in r,
          "room_care override -- the care line is file-editable", r[-80:])
    # Past the at-a-glance cap a room summarises instead of listing, so the
    # creature rows are asked for by name -- the same rows, one page at a time.
    _rows = do("list %s" % (_rm_desc or {}).get("name", "Cozy Room"))
    _crow = next((l for l in _rows.splitlines() if " -- " in l), "")
    check(" -- " in _crow and "," in _crow,
          "creature_line override reaches every creature row -- the line "
          "under every animal is file-editable", _crow[:90])
    # Asked of a creature who is definitely too young, rather than of whoever
    # happens to be in the room -- every animal in there is already grown, so
    # a check on the room's rows would pass without the note ever appearing.
    _young = tff_play._breed_tag({"mature_at": time.time() + 90000})
    check("grown up in" in _young,
          "breed_tag_soon override -- the ', can breed in X' note on every "
          "young animal is file-editable", _young)
    for _k, _v in _old_desc.items():
        if _v is None:
            _A_desc.ANNOUNCEMENTS.pop(_k, None)
        else:
            _A_desc.ANNOUNCEMENTS[_k] = _v

    # The bulk-action replies, the page foot, and the den's nudge -- the
    # last sizeable cluster of sentences that had no key.
    import tff_announcements as _A_bulk
    _old_bulk = {k: _A_bulk.ANNOUNCEMENTS.get(k)
                 for k in ("care_group_done", "care_group_nobody",
                           "expand_added", "page_footer")}
    _A_bulk.ANNOUNCEMENTS["care_group_done"] = "fussed {label}: {how}"
    _A_bulk.ANNOUNCEMENTS["care_group_nobody"] = "{label}: nobody about"
    _A_bulk.ANNOUNCEMENTS["expand_added"] = "{room} grew by {n} to {total}"
    _A_bulk.ANNOUNCEMENTS["page_footer"] = "page {page}/{pages} -- {moves}"
    check("nobody about" in do("pet the dogs").lower(),
          "the 'no one here' answer to a bulk care is yours")
    _rm_b = tff_engine.load_state()["rooms"][0]["name"]
    do("go %s" % _rm_b)
    r = do("pet the cats")
    check("fussed" in r.lower() and "cared for" not in r.lower(),
          "...and the answer when there ARE some", r[:60])
    do("leave")
    r = do("expand %s by 1" % _rm_b)
    check("grew by 1 to" in r, "...and the confirmation when a room grows",
          r[:60])
    _pg = tff_play_core._render_page({"title": "Things", "rows": ["a"] * 80}, 0)
    check("page 1/7" in _pg and "Page 1 of" not in _pg,
          "...and the footer under every long list", _pg[-60:])
    for _k, _v in _old_bulk.items():
        if _v is None:
            _A_bulk.ANNOUNCEMENTS.pop(_k, None)
        else:
            _A_bulk.ANNOUNCEMENTS[_k] = _v

    # Auto-breeding's two status lines, the adopt-by-letter list, and room
    # nicknames -- tff_aliases had no editable path at all, like tff_carer.
    import tff_announcements as _A_ab
    _old_ab = {k: _A_ab.ANNOUNCEMENTS.get(k)
               for k in ("autobreed_park_on", "adoptable_with_letter",
                         "nickname_saved")}
    _A_ab.ANNOUNCEMENTS["autobreed_park_on"] = "Babies will come on their own."
    _A_ab.ANNOUNCEMENTS["adoptable_with_letter"] = "With {letter}: {names}."
    _A_ab.ANNOUNCEMENTS["nickname_saved"] = "{nickname} it is, just for you."
    check("Babies will come on their own." in do("autobreed on"),
          "the auto-breeding status line is yours")
    do("autobreed off")
    r = do("animals c")
    check("With C:" in r and "Welcome one with" not in r,
          "...and the animals-by-letter list", r[:60])
    import tff_aliases as _al, tempfile as _tf, pathlib as _pl
    _store = str(_pl.Path(_tf.mkdtemp()) / "aliases.json")
    _rm_ab = tff_engine.load_state()["rooms"][0]["name"]
    r = _al.handle_remember(save, _store, "the keeper",
                            "remember %s as the snug" % _rm_ab)
    check("the snug it is, just for you." == r,
          "...and the room nickname the server saves for you", str(r)[:60])
    for _k, _v in _old_ab.items():
        if _v is None:
            _A_ab.ANNOUNCEMENTS.pop(_k, None)
        else:
            _A_ab.ANNOUNCEMENTS[_k] = _v

    # Teaching a word, and refusing a name. The park negotiating vocabulary
    # with you, in wording that was fixed -- and a kin spent three turns in it
    # today trying to teach 'skip', reasoning against sentences neither of us
    # could soften.
    import tff_announcements as _A_tw
    _old_tw = {k: _A_tw.ANNOUNCEMENTS.get(k)
               for k in ("teach_verb_done", "teach_unknown_meaning",
                         "name_is_a_species", "carer_hint_welcome")}
    _A_tw.ANNOUNCEMENTS["teach_verb_done"] = "lovely -- {word} means {means}"
    _A_tw.ANNOUNCEMENTS["teach_unknown_meaning"] = "I don't know {means} sorry"
    _A_tw.ANNOUNCEMENTS["name_is_a_species"] = "{name} is an animal already"
    check("lovely -- snuggle means pet" in do("teach snuggle = pet"),
          "the confirmation when you teach a word is yours")
    do("forget snuggle")
    check("I don't know wibble sorry" in do("teach blip = wibble"),
          "...and the refusal when it can't follow you")
    _st_tw = tff_engine.load_state()
    _rm_tw = _st_tw["rooms"][0]["name"]
    r = do("rename %s to cat" % _rm_tw)
    check("cat is an animal already" in r,
          "...and the refusal when a name would confuse the park", r[:70])

    # The keeper hints a kin reads to choose its next move. tff_carer had no
    # editable path at all -- it is neither the text layer nor the GUI, so it
    # goes through announcements the way the GUI does.
    # Which hint you get depends on the park's state, so reword all four and
    # look for the marker -- otherwise the check passes or fails on whether
    # the rooms happen to be full.
    for _hk in ("carer_hint_welcome", "carer_hint_expand", "carer_hint_breed",
                "carer_hint_care"):
        _old_tw.setdefault(_hk, _A_tw.ANNOUNCEMENTS.get(_hk))
        _A_tw.ANNOUNCEMENTS[_hk] = "MARKER: something to do in {room}"
    import tff_carer as _carer
    # A hand-made state, so this tests the WORDING and not whether the
    # smoke's park happens to have a full room this far down the file.
    _fake = {"rooms": [{"name": "Test Nook", "slot_count": 1, "meters": {},
                        "creatures": [{"name": "A", "sex": "F",
                                       "species": "cat"}]}]}
    _texts = [h.get("text", "") for h in _carer.hints(_fake)]         if hasattr(_carer, "hints") else []
    if not _texts:
        _h = _carer.top_hint(_fake)
        _texts = [(_h or {}).get("text", "")] if isinstance(_h, dict) else []
    check(any("MARKER:" in t for t in _texts),
          "a keeper hint a kin reads is file-editable too", str(_texts)[:80])
    for _k, _v in _old_tw.items():
        if _v is None:
            _A_tw.ANNOUNCEMENTS.pop(_k, None)
        else:
            _A_tw.ANNOUNCEMENTS[_k] = _v

    # What a PLACE is. The village and the den describing themselves when
    # empty are the sanctuary's own account of what it is for -- "a home for
    # those who can't return to the wild, or who'd simply rather stay" -- and
    # of everything in the park those are the words most worth being the
    # keeper's own. They were the game's.
    import tff_announcements as _A_pl
    _old_pl = {k: _A_pl.ANNOUNCEMENTS.get(k)
               for k in ("village_empty", "village_title", "den_empty",
                         "creature_card_lives_in")}
    _A_pl.ANNOUNCEMENTS["village_empty"] = "{place} waits, warm and empty."
    _A_pl.ANNOUNCEMENTS["village_title"] = "{place} -- everyone who stayed"
    _A_pl.ANNOUNCEMENTS["den_empty"] = "{place}: no little ones tonight."
    _A_pl.ANNOUNCEMENTS["creature_card_lives_in"] = "Home: {place}."
    # Empty or not, the village describes itself -- two different lines, and
    # which one you meet depends on the park, so the check asks the park.
    r = do("look village")
    _has = bool(tff_engine.load_state().get("village"))
    _want = "everyone who stayed" if _has else "waits, warm and empty"
    check(_want in r and "safe home for those who live here" not in r,
          "what the village SAYS it is, is yours to write", r[:70])
    r = do("look den")
    check("no little ones tonight" in r and "overflow nursery" not in r,
          "...and so is the den's", r[:70])
    _who = next((c["name"] for rm in tff_engine.load_state()["rooms"]
                 for c in rm.get("creatures") or []), None)
    if _who:
        r = do("look at %s" % _who)
        check("Home:" in r and "Lives in:" not in r,
              "...and the line on every creature's card", r[:90])
    for _k, _v in _old_pl.items():
        if _v is None:
            _A_pl.ANNOUNCEMENTS.pop(_k, None)
        else:
            _A_pl.ANNOUNCEMENTS[_k] = _v

    # The walkthrough's own words. Making a critter or a room is where a kin
    # and a non-coder both actually spend their time, and every hint it gave
    # when an answer didn't parse was wording nobody could change -- in the
    # one flow that is nothing BUT a conversation.
    import tff_announcements as _A_wt
    _old_wt = {k: _A_wt.ANNOUNCEMENTS.get(k)
               for k in ("make_animal_bad_name", "make_animal_name_taken",
                         "walkthrough_step_back", "walkthrough_recap")}
    _A_wt.ANNOUNCEMENTS["make_animal_bad_name"] = "hmm, letters please, love"
    _A_wt.ANNOUNCEMENTS["make_animal_name_taken"] = "we've got a {name} already"
    _A_wt.ANNOUNCEMENTS["walkthrough_step_back"] = "back one, then."
    _A_wt.ANNOUNCEMENTS["walkthrough_recap"] = "so far:\n{answers}"
    do("make a new critter")
    check("letters please, love" in do("!!!"),
          "the hint for a name that won't work is file-editable")
    check("we've got a cat already" in do("cat"),
          "...so is the one for a name already taken")
    do("dustmoth")
    check(do("review").startswith("so far:"),
          "...so is the recap of what you've said")
    check("back one, then." in do("back"),
          "...so is the step-back")
    do("cancel")
    for _k, _v in _old_wt.items():
        if _v is None:
            _A_wt.ANNOUNCEMENTS.pop(_k, None)
        else:
            _A_wt.ANNOUNCEMENTS[_k] = _v

    # A name given in quote marks. Tamsin, helping a kin name a room:
    # `> make a new room called "roost"`. It worked, and the room was called
    # '"roost"' -- quote marks and all, in every line the park ever printed
    # about it. Quoting is what a person does to mark where a name starts and
    # stops; keeping the marks means keeping punctuation nobody wanted.
    r = do('make a new room called "quoted nook"')
    check("quoted nook" in r.lower() and '"quoted nook"' not in r,
          "a room named in quote marks loses the quote marks", r[:70])
    do("cancel")
    do("make a new room")
    r = do("a kin's nook")
    # The positive is that it MOVED ON -- the reply is the next question, not
    # an echo of the name -- which is what "the name was accepted" looks like
    # from outside.
    check("?" in r and "couldn't make a name" not in r.lower(),
          "...but an apostrophe INSIDE a name is left alone", r[:70])
    do("cancel")

    # A question that sends you somewhere must not cost you the answer.
    # A kin, making a roost (2026-08-12): asked what it takes to build one, it
    # said 'stone 5, wood 3'; the park answered "I don't know of 'wood' to
    # build with. Say 'items' to see what there is to dig up." It said
    # 'items' -- and the park threw the half-made room away. The next line was
    # 'skip', which that same question had offered, and there was nothing left
    # to skip.
    do("make a room")
    do("wording nook")                     # name
    do("you pick")                         # who lives here
    do("food, water")                      # what you look after
    r = do("items")                        # the way out the refusal offered
    check("?" in r and "left those questions" not in r.lower(),
          "a read-only word mid-walkthrough doesn't throw the room away",
          r[:80])
    check("what does it take to build" in r.lower(),
          "...it answers, then asks the question again", r[-90:])
    r = do("skip")
    # 'skip' is the LAST answer, so the positive is that it finished -- the
    # reply names the room it just made.
    check("nook" in r.lower() and "don't know the word" not in r.lower(),
          "...and the walkthrough is still there to finish", r[:80])

    # The catalogs -- what the park HAS, listed. The pattern was consistent
    # and backwards: in every one of these the EMPTY state had a key and the
    # content did not, so the park could tell you in your own words that it
    # had nothing to say, and only in ours when it had something.
    import tff_announcements as _A_cat
    _cat_over = {
        "meters_overview_title": "How everyone's doing:",
        "species_catalog_title": "Who lives with you:",
        "adoptable_title": "{n} could come home, if you like:",
        "room_types_title": "Homes you could build:",
        "meter_kinds_title": "What each kind of home needs:",
        "one_meter_title": "{meter} everywhere:",
        "settings_row": "- {dial} is {value}",
    }
    _old_cat = {k: _A_cat.ANNOUNCEMENTS.get(k) for k in _cat_over}
    _A_cat.ANNOUNCEMENTS.update(_cat_over)
    for _cmd, _want in (("look meters", "How everyone's doing:"),
                        ("look species", "Who lives with you:"),
                        ("animals", "could come home, if you like:"),
                        ("rooms types", "Homes you could build:"),
                        ("meters", "What each kind of home needs:"),
                        ("look food", "everywhere:"),
                        ("settings", " is ")):
        _r = do(_cmd)
        check(_want in _r,
              f"'{_cmd}' reads its wording from the file, not from code",
              _r[:80])
    for _k, _v in _old_cat.items():
        if _v is None:
            _A_cat.ANNOUNCEMENTS.pop(_k, None)
        else:
            _A_cat.ANNOUNCEMENTS[_k] = _v

    # The memorial roster, and breeding more than one room at once.
    import tff_announcements as _A_mem
    _old_mem = {k: _A_mem.ANNOUNCEMENTS.get(k)
                for k in ("memorial_row", "breed_nowhere_for_group")}
    _A_mem.ANNOUNCEMENTS["memorial_row"] = "* {name}, once a {kind}{note}"
    _A_mem.ANNOUNCEMENTS["breed_nowhere_for_group"] = (
        "{label} have no nursery, love.")
    _st_mem = tff_engine.load_state()
    _st_mem.setdefault("remembered", []).append(
        {"name": "Willow", "species": "cat", "reason": "grown"})
    tff_engine.save_state(_st_mem)
    r = do("look memorial")
    check("* Willow, once a cat" in r,
          "memorial_row override -- every line of the in-memory roster is "
          "file-editable", r[:120])
    _st_mem = tff_engine.load_state()
    _st_mem["remembered"] = [d for d in _st_mem["remembered"]
                             if d.get("name") != "Willow"]
    tff_engine.save_state(_st_mem)
    r = do("breed the village")
    check("no nursery, love" in r,
          "breed_nowhere_for_group override -- the refusal when a group has "
          "no room to breed in is file-editable", r[:100])
    for _k, _v in _old_mem.items():
        if _v is None:
            _A_mem.ANNOUNCEMENTS.pop(_k, None)
        else:
            _A_mem.ANNOUNCEMENTS[_k] = _v

    # The emotional beats: the send-off when someone leaves for the wild, the
    # line introducing a newborn, and the list of who's expecting. All three
    # were plain sentences in code.
    import tff_announcements as _A_beat
    _old_beat = {k: _A_beat.ANNOUNCEMENTS.get(k)
                 for k in ("departure_grown_one", "wild_emigration_one",
                           "meet_line", "expecting_title", "expecting_row")}
    _A_beat.ANNOUNCEMENTS["departure_grown_one"] = "{names} is off to the woods."
    _A_beat.ANNOUNCEMENTS["wild_emigration_one"] = "{name} went wandering."
    _A_beat.ANNOUNCEMENTS["meet_line"] = "say hello to {name}, {a} {who}"
    _st_beat = tff_engine.load_state()
    _rem = _st_beat.setdefault("remembered", [])
    _before = len(_rem)
    _rem.append({"name": "Wisp", "reason": "grown"})
    tff_engine.save_state(_st_beat)
    _note = tff_play._departure_note(save, _before)
    check("Wisp is off to the woods." in _note,
          "departure_grown_one override -- the send-off for a young one who "
          "grew up and left is file-editable", _note[:80])
    _st_beat = tff_engine.load_state()
    _st_beat["remembered"].append({"name": "Bramble", "reason": "old"})
    tff_engine.save_state(_st_beat)
    _note = tff_play._departure_note(save, _before + 1)
    check("Bramble went wandering." in _note,
          "the send-off for one who left for the wild reuses "
          "wild_emigration_one -- a message stranded by the GUI retirement, "
          "for exactly this event", _note[:80])
    _st_beat = tff_engine.load_state()
    _st_beat["remembered"] = _st_beat["remembered"][:_before]
    tff_engine.save_state(_st_beat)
    _meet = tff_play._meet_line({"name": "Pip", "species": "cat",
                                 "colors": ["ash"], "sex": "F"})
    check(_meet.startswith("say hello to Pip,"),
          "meet_line override -- how a newborn is introduced is file-editable",
          _meet[:60])
    for _k, _v in _old_beat.items():
        if _v is None:
            _A_beat.ANNOUNCEMENTS.pop(_k, None)
        else:
            _A_beat.ANNOUNCEMENTS[_k] = _v

    # 'help' -- the verb table is built from tff_grammar, but the four blocks
    # under it, and the sentence above it, were hand-written English in code.
    import tff_announcements as _A_help
    _old_help = {k: _A_help.ANNOUNCEMENTS.get(k)
                 for k in ("help_table_intro", "help_groups", "help_one_word")}
    _A_help.ANNOUNCEMENTS["help_table_intro"] = "Just say what you'd like."
    _A_help.ANNOUNCEMENTS["help_groups"] = "  Lots at once: 'all the cats'."
    _A_help.ANNOUNCEMENTS["help_one_word"] = ""      # blanking turns it off
    r = do("help")
    check(r.startswith("Just say what you'd like."),
          "help_table_intro override -- the sentence above the verb table is "
          "file-editable", r[:60])
    check("Lots at once:" in r and "baby / adult / elder" not in r,
          "help_groups override -- a block under the table is file-editable",
          r[-200:])
    check("Lots at once:" in r and "help <word>" not in r,
          "blanking a help block turns that section off, rather than leaving "
          "a gap or reverting", r[-120:])
    for _k, _v in _old_help.items():
        if _v is None:
            _A_help.ANNOUNCEMENTS.pop(_k, None)
        else:
            _A_help.ANNOUNCEMENTS[_k] = _v

    # rooms_overview_title -- the survey title; the paginator adds the '(N):'
    # count. Prove the override reaches the player's next command.
    import tff_announcements as _A_rooms
    _old_hdr = _A_rooms.ANNOUNCEMENTS.get("rooms_overview_title")
    _A_rooms.ANNOUNCEMENTS["rooms_overview_title"] = "Homes"
    r = do("look")
    check("Homes (" in r,
          "rooms_overview_title override reaches the next 'look' -- the survey "
          "title is file-editable", r[:80])
    if _old_hdr is None:
        _A_rooms.ANNOUNCEMENTS.pop("rooms_overview_title", None)
    else:
        _A_rooms.ANNOUNCEMENTS["rooms_overview_title"] = _old_hdr

    # status_beloved -- shown on every high-affection creature under
    # 'look at <name>'. Highest per-creature visibility. Manipulate the
    # villager's affection past the beloved threshold so the status line
    # actually paints the marker. Prove the override path via ANNOUNCEMENTS.
    import tff_announcements as _A_status
    _st_ov = tff_engine.load_state()
    for _v in _st_ov.get("village", []):
        if _v.get("name") == villager:
            _v["affection"] = 0.95
            _v["age_seconds"] = 3600 * 24 * 5
            break
    tff_engine.save_state(_st_ov)
    _old_beloved = _A_status.ANNOUNCEMENTS.get("status_beloved")
    _A_status.ANNOUNCEMENTS["status_beloved"] = "Deeply loved. Every moment matters."
    r = do(f"look at {villager}")
    check("Deeply loved" in r,
          "status_beloved override reaches 'look at <creature>' -- "
          "the engine's beloved marker is now file-editable", r[:150])
    if _old_beloved is None:
        _A_status.ANNOUNCEMENTS.pop("status_beloved", None)
    else:
        _A_status.ANNOUNCEMENTS["status_beloved"] = _old_beloved

    # 'move Finny' (no destination) -> asks WHICH room, not the plain syntax
    # help. Matches how bare adopt/breed/expand ask for their object.
    _st_move = tff_engine.load_state()
    _st_move.setdefault("den", []).append({
        "id": "smoke_den_nodest_1",
        "name": "Smokecat",
        "species": "cat",
        "age_seconds": 0,
        "mature_at": 999999999999.0,
        "affection": 0.5,
        "sex": "F",
    })
    tff_engine.save_state(_st_move)
    r = do("move Smokecat")
    check("which room" in r.lower() and "smokecat" in r.lower(),
          "'move <name>' with no destination -> 'move to WHICH room?' "
          "prompt with the room list, not the plain syntax dump", r[:150])
    _st_move = tff_engine.load_state()
    _st_move["den"] = [d for d in _st_move.get("den", [])
                       if d.get("id") != "smoke_den_nodest_1"]
    tff_engine.save_state(_st_move)

    # phrasings.txt -- teach 'find X' as 'look X' and confirm the rewrite.
    # Uses `villager` (currently 'Villagerbramble'), not Pebble -- Pebble is
    # only renamed IN from the villager later on in this smoke.
    try:
        _phr_path = pathlib.Path(tff_play._vocab_phrasings_path())
        tff_play._seed_file(_phr_path, tff_play._phrasings_template())
        _phr_path.write_text(
            _phr_path.read_text(encoding="utf-8")
            + "\nfind = look\n", encoding="utf-8")
        r = do(f"find {villager}")
        check(villager.lower() in r.lower() and "lives in" in r.lower()
              and "don't know" not in r.lower(),
              "phrasings.txt: 'find <name>' rewrites to 'look <name>' via a "
              "hand-taught line", r[:100])
    except AttributeError:
        check(False, "phrasings.txt: _vocab_phrasings_path missing -- file "
              "move not applied", "AttributeError")

    # 'the sanctuary' + 'the village' + 'the den' used to be hard-coded in
    # _parse_collective_scope. Now they route through views.txt too, so an
    # operator can teach 'the meadow = village' and 'care for the meadow'
    # tends every villager. Prove it via a hand-taught synonym.
    try:
        _views_path2 = pathlib.Path(tff_play._vocab_views_path())
        tff_play._seed_file(_views_path2, tff_play._views_template())
        _views_path2.write_text(
            _views_path2.read_text(encoding="utf-8")
            + "\nthe meadow = village\n", encoding="utf-8")
        # Need at least one villager to have something to tend.
        _st = tff_engine.load_state()
        tff_engine.seed_village_pair(_st, "cat")
        tff_engine.save_state(_st)
        r = do("care for the meadow")
        check("don't know" not in r.lower()
              and ("cared" in r.lower() or "village" in r.lower()
                   or "everyone" in r.lower() or "settle" in r.lower()),
              "views.txt: 'the meadow = village' -> 'care for the meadow' "
              "tends the villagers", r[:150])
    except AttributeError:
        check(False, "views.txt village/den routing: _vocab_views_path "
              "missing -- file move not applied", "AttributeError")

    r = do("help")
    check("adopt" in r.lower() and "breed" in r.lower(),
          "'help' -> lists the commands", r[:80])

    r = do("flibbertigibbet the whatsit")
    check("don't know the word" in r.lower(),
          "nonsense verb -> offers to learn the word", r[:80])

    # --- the added gameplay verbs ---
    r = do(f"rename {villager} to Pebble")
    # Pinned to the FACT, not the wording: the reply names the new name and a
    # creature really is called it now. The old check looked for the word
    # "renamed", which lives in announcements.txt and is the keeper's to
    # change -- the same trap reworded_refusals_smoke exists to close.
    check("pebble" in r.lower() and _is_named("Pebble"),
          "'rename <creature> to Pebble' -> renamed", r[:80])

    # Renaming a thing to its own name with an article on the front. The
    # collision check is article-blind on purpose (so 'cat house' finds 'the
    # cat house'), which meant it matched the room against ITSELF and refused:
    # 'rename living room to the living room' -> "There's already a room
    # called living room." From the keeper's play log, 2026-08-12.
    _st_self = tff_engine.load_state()
    _rm_self = _st_self["rooms"][0]["name"]
    r = do("rename %s to the %s" % (_rm_self, _rm_self))
    check(_rm_self.lower() in r.lower()
          and "already a room called" not in r.lower(),
          "a room can be renamed to its own name with a 'the' on the front -- "
          "it isn't a clash with anything but itself", r[:90])
    _rooms_now = [rm["name"] for rm in tff_engine.load_state()["rooms"]]
    check(("the " + _rm_self) in _rooms_now,
          "...and the rename actually lands", str(_rooms_now)[:80])
    do("rename the %s to %s" % (_rm_self, _rm_self))     # put it back
    # A real clash between two DIFFERENT rooms is still refused -- that is
    # what the check is for, and the fix must not open it up.
    # Rooms and creatures share one namespace, so a creature's name is the
    # clash that's always available here -- there may only be one room.
    _someone = next((c["name"] for rm in tff_engine.load_state()["rooms"]
                     for c in rm.get("creatures") or []), None)
    if _someone:
        r = do("rename %s to the %s" % (_rm_self, _someone))
        check("already someone called" in r.lower(),
              "but a name that belongs to somebody ELSE is still refused",
              r[:80])

    # A typo'd name now offers a guess AND lets you answer by typing it: the
    # 'did you mean?' is interactive, not a dead end.
    r = do("rename Pebbel to Rocky")
    check("did you mean" in r.lower() and "pebble" in r.lower(),
          "typo'd name -> 'did you mean Pebble?'", r[:70])
    r = do("Pebble")                      # answer the did-you-mean by typing it
    check("rocky" in r.lower() and _is_named("Rocky"),
          "typing the guessed name answers it -> the rename happens", r[:70])
    do("rename Rocky to Pebble")          # restore the name for later checks
    # 'no' backs out gracefully instead of "I don't know the word 'no'".
    # (Use a transposition typo, not a substring like 'Pebbl' which would just
    # resolve straight to Pebble and never trigger a did-you-mean.)
    r = do("rename Pebbel to Zzz")        # -> did you mean Pebble?
    check("did you mean" in r.lower(), "typo still offers a guess", r[:60])
    r = do("no")
    check("never mind" in r.lower() and "don't know" not in r.lower(),
          "'no' to a did-you-mean backs out gently (not 'I don't know no')", r[:70])
    do("rename Pebbel to Zzz")            # -> did you mean Pebble?
    r = do("the first one")
    check("zzz" in r.lower() and _is_named("Zzz"),
          "'the first one' picks the guess", r[:70])
    do("rename Zzz to Pebble")            # restore for later checks
    # conversational correction: 'no, I meant <other>' re-runs with the fix
    do("adopt cat")                       # ensure a 2nd creature exists to correct TO
    _second = next((c["name"] for r_ in tff_engine.load_state()["rooms"]
                    for c in r_["creatures"] if c["name"] != "Pebble"), None)
    if _second:
        do("rename Pebbel to Zzz")        # -> did you mean Pebble?
        r = do(f"no, I meant {_second}")
        check(_is_named("Zzz") and _second.lower() in r.lower()
              and "zzz" in r.lower(),
              "'no, I meant <other>' re-runs with the correction spliced in", r[:75])
        do(f"rename Zzz to {_second}")    # restore

    r = do("care for Pebble")
    # The single-creature care reaction names the creature (from the editable
    # pet-response pool) and reports the BOND in words. It used to show an
    # affection percentage, but that number is care -- shared, and empty again
    # in six hours -- so the progress it showed was a treadmill. The bond is
    # what actually grew, it belongs to this keeper, and it never goes back
    # down.
    check("pebble" in r.lower() and "no room or creature" not in r.lower(),
          "'care for Pebble' -> pets one creature", r[:80])
    check("pebble" in r.lower() and "%" not in r,
          "...and reports it in words, not a percentage", r[:80])

    # Petting a VILLAGE creature reaches beloved/100% and SAYS so — the fix for
    # 'pet and pet and never see it get 100' (village affection doesn't decay,
    # so patience always pays off; the reply just has to show it).
    st = tff_engine.load_state()
    tff_engine.seed_village_pair(st, "cat")
    tff_engine.save_state(st)
    vname = st["village"][-1]["name"]
    seen_beloved = False
    for _ in range(4):
        r = do(f"care for {vname}")
        if any(w in r.lower() for w in ("met", "warming", "connected",
                                        "beloved", "getting to know")):
            seen_beloved = True
            break
    check(seen_beloved,
          "petting a village creature deepens the bond, said in words", r[:80])

    # --- 'did you mean?' for the words that used to fall through to the
    # confusing 'my animals are ...' list: meter typos, creature-name typos
    # when petting, and little keystroke slips like 'fro' for 'for'. Pebble is
    # a cat in Cozy Room; Cozy Room (indoor) has food + water meters. ---
    r = do("pet Pebbel")                      # a name typo, not an animal name
    check("did you mean" in r.lower() and "pebble" in r.lower()
          and "my animals" not in r.lower(),
          "'pet Pebbel' -> 'did you mean Pebble?' (not the animal list)", r[:80])
    r = do("Pebble")                          # answer it -> the pet happens
    check("pebble" in r.lower() and "don't know" not in r.lower(),
          "typing the guessed name answers a pet typo -> it pets Pebble", r[:80])

    r = do("refill the fod")                  # a close meter typo -> a guess
    check("did you mean" in r.lower() and "food" in r.lower()
          and "my animals" not in r.lower(),
          "'refill the fod' -> 'did you mean food?' (not the animal list)", r[:80])

    r = do("refill the fud")                   # a far meter typo -> name the
    check("my animals" not in r.lower()        # meters, still never the animals
          and ("meter" in r.lower() or "food" in r.lower()),
          "'refill the fud' -> names the meters, never the animal list", r[:80])

    r = do("look meaters")                    # a meter typo on look
    check("did you mean" in r.lower() and "meters" in r.lower(),
          "'look meaters' -> points at the meters view", r[:80])

    r = do("care fro Cozy Room")              # 'fro' slip -> 'for' (shipped)
    check("cozy room" in r.lower() and "don't know" not in r.lower(),
          "'care fro Cozy Room' -> 'fro' mended to 'for', room cared", r[:80])

    do("go to Cozy Room")
    r = do("refill teh water")                # 'teh' slip -> 'the' (shipped)
    do("leave")
    check("topped up" in r.lower() or "full" in r.lower(),
          "'refill teh water' -> 'teh' mended to 'the', meter topped up", r[:80])

    # A DIFFERENT keyboard slips differently -> a player teaches their own slip
    # in plain text (park_words/spellings.txt), and it mends on the next line.
    _sp = pathlib.Path(tff_play._vocab_spellings_path())
    _sp.parent.mkdir(parents=True, exist_ok=True)
    with open(_sp, "a", encoding="utf-8") as _f:
        _f.write("\nkaer = care\n")
    r = do("kaer for Cozy Room")
    check("cozy room" in r.lower() and "don't know" not in r.lower(),
          "a self-taught slip (kaer = care) mends on the next line", r[:80])
    check(any("spelling" in lbl.lower() for lbl, _ in tff_play.vocab_files()),
          "the spellings file shows up in the word-file picker", "")
    # Teaching a word had no undo and no way to look at what you had taught.
    # taught() and forget() both existed and NOTHING dispatched them -- the
    # only way to see or remove a taught word was to hand-edit aliases.json.
    # Worse, teach migrates into the editable actions file now, so taught()
    # read a store the game had moved away from (teach a word, ask what you
    # have taught, be told nothing) and forget() could not reach the word at
    # all. A word you can add by asking and can only take back by hand is the
    # exact trap this park is meant not to have.
    do("teach snorgle = pet")
    check("snorgle" in do("taught").lower(),
          "'taught' lists a word you just taught", do("taught")[:70])
    r = do("forget snorgle")
    check("forgotten" in r.lower(), "'forget <word>' takes it back", r[:60])
    _after = do("taught").lower()
    check("taught me any new words" in _after and "snorgle" not in _after,
          "...and it's gone from the list -- which the park says out loud, so "
          "this can tell 'removed' from 'said nothing'")
    check("don't know the word 'snorgle'" in do("snorgle the cats").lower(),
          "...and the park stops answering to it")
    r = do("forget pet")
    check("built to know" in r.lower(),
          "a word the game ships can't be forgotten -- it says so plainly",
          r[:60])
    # Paired on purpose: the positive half proves the park UNDERSTOOD 'pet'
    # and went looking (it names where the cats are), so the absence half
    # means the word survived rather than the reply being empty.
    _still = do("pet the cats").lower()
    check("you'll find them" in _still
          and "don't know the word 'pet'" not in _still,
          "...and asking to forget it didn't cost you the word", _still[:60])
    # The first cut of that refusal was a lie: forget removed ANY matching
    # line from actions.txt, so 'forget pet' quietly deleted a word the game
    # ships while telling you it hadn't. The shipped baseline is the line
    # between yours and ours, and both halves of teaching have to respect it.
    _actions = tff_play._vocab_actions_path()
    _before = _actions.read_text(encoding="utf-8")
    do("forget pet")
    check("pet" in _actions.read_text(encoding="utf-8")
          and _actions.read_text(encoding="utf-8") == _before,
          "...and refusing means the shipped line is still in the file")

    # ...and its NAME is yours as well. 'words all' is the door to every other
    # editable file in the park, and the labels on that door were the one part
    # of it written in ink.
    import tff_announcements as _A_wf
    _old_wf = _A_wf.ANNOUNCEMENTS.get("wordfile_actions")
    _A_wf.ANNOUNCEMENTS["wordfile_actions"] = "Doing words -- how you ask"
    r = do("words all")
    check("Doing words -- how you ask" in r,
          "the name of a word file is itself a word you can change", r[:70])
    check("Doing words -- how you ask" in r and "what a kin does" not in r,
          "...and the shipped one is gone", r[:70])
    if _old_wf is None:
        _A_wf.ANNOUNCEMENTS.pop("wordfile_actions", None)
    else:
        _A_wf.ANNOUNCEMENTS["wordfile_actions"] = _old_wf

    # --- 'edit a critter': change what you made, right in the game (no files) ---
    r = do("edit cat")
    check("editing cats" in r.lower() and "colours" in r.lower(),
          "'edit cat' -> opens the change-a-critter menu", r[:80])
    r = do("colours")
    check("colour" in r.lower() and "right now" in r.lower(),
          "picking 'colours' -> asks the new value, shows the current one", r[:80])
    r = do("midnight, ginger, frost")
    check("changed" in r.lower() and "cat" in r.lower(),
          "giving a value -> saves it and offers another change", r[:80])
    cat_colors = list(tff_engine.SPECIES_DATA["cat"].get("colors") or [])
    check(cat_colors == ["midnight", "ginger", "frost"],
          "the edit actually persisted to the cat's colour pool", str(cat_colors))
    r = do("name style")
    r = do("whole names please")
    check("changed" in r.lower(),
          "name style is editable in the game (no file-diving)", r[:70])
    # the pet-me-bigger-heaps dials, reachable by typing (the whole point):
    r = do("love boost")
    check("right now" in r.lower(),
          "'love boost' -> asks for a number, shows the current one", r[:80])
    r = do("6")
    r = do("home boost")
    r = do("4")
    _spec = tff_engine.SPECIES_DATA["cat"]["spec"]
    check(_spec.get("affection_litter_bonus") == 6
          and _spec.get("condition_litter_bonus") == 4,
          "love + home boost dials are editable in the text game (no files)",
          f"aff={_spec.get('affection_litter_bonus')} cond={_spec.get('condition_litter_bonus')}")
    # the freshly-wired critter fields: where they live, twins, disabilities, sex words
    do("where they live"); do("indoor")
    do("twins");           do("25")
    do("disabilities");    do("moves a little slower, three-legged")
    do("boy/girl words");  do("they, he")
    _s3 = tff_engine.SPECIES_DATA["cat"]["spec"]
    _d3 = tff_engine.SPECIES_DATA["cat"]
    check("indoor" in (_s3.get("compatible_room_types") or [])
          and abs(_s3.get("twin_chance", 0) - 0.25) < 0.001
          and len(_d3.get("disabilities") or []) >= 1
          and _s3.get("sex_label_female") == "they",
          "where-they-live, twins, disabilities & sex words are text-editable",
          f"rooms={_s3.get('compatible_room_types')} twin={_s3.get('twin_chance')} "
          f"dis={len(_d3.get('disabilities') or [])} fem={_s3.get('sex_label_female')}")
    r = do("how they grow")
    r = do("wibble")                          # unreadable growth answer
    check("fast" in r.lower() and "slow" in r.lower(),
          "an unreadable edit value -> gentle retry, doesn't crash", r[:80])
    r = do("done")
    check("all done editing" in r.lower(),
          "'done' closes the edit session", r[:70])
    r = do("edit dragon")
    check("couldn't find" in r.lower() and "dragon" in r.lower(),
          "'edit dragon' -> kind 'no such critter', lists yours", r[:80])
    # the edit prompts live in the words file (editable), like everything else
    import tff_announcements as _A
    _saved_em = _A.ANNOUNCEMENTS.get("edit_menu")
    _A.ANNOUNCEMENTS["edit_menu"] = "TWEAKING {critter}: {options}"
    r = do("edit cat")
    check(r.startswith("TWEAKING cats"),
          "the edit menu wording is editable in the words file", r[:50])
    _A.ANNOUNCEMENTS["edit_menu"] = _saved_em
    do("done")

    # --- 'edit a ROOM': the twin of edit-a-critter, reachable by typing ---
    r = do("edit aquatic")
    check("aquatic" in r.lower()
          and ("look after" in r.lower() or "name" in r.lower()),
          "'edit aquatic' -> opens the room-editing menu", r[:90])
    do("name"); do("Fish Tank")
    check(tff_engine.ROOM_TYPES["aquatic"].get("name") == "Fish Tank",
          "a room's name is editable by typing", tff_engine.ROOM_TYPES["aquatic"].get("name"))
    do("what you look after"); do("food, water, plants")
    _mk = [m["key"] for m in tff_engine.ROOM_TYPES["aquatic"].get("meters", [])]
    check(_mk == ["food", "water", "plants"],
          "a room's care meters are editable by typing", str(_mk))
    r = do("done")
    check("done" in r.lower() or "set" in r.lower(),
          "'done' closes the room-edit session", r[:60])
    r = do("edit nowhere-land")
    check("couldn't find" in r.lower(),
          "'edit <nonsense>' -> kind not-found naming critters AND rooms", r[:90])
    # verb flexibility -- lots of words open the editor; 'change X into Y' still
    # means convert (routed by ' into ').
    r = do("change cat")
    check("editing cat" in r.lower(),
          "'change cat' (no 'into') opens the editor", r[:70])
    do("done")
    r = do("modify cat")
    check("editing cat" in r.lower(),
          "'modify cat' opens the editor (a synonym verb)", r[:70])
    do("done")

    # These nudges live in the WORDS file (announcements.txt), so a player can
    # reword them in plain text -- prove the meter one is actually sourced there.
    import tff_announcements as _A
    _saved_dym = _A.ANNOUNCEMENTS.get("dym_meter")
    _A.ANNOUNCEMENTS["dym_meter"] = "REWORDED {token} {options}"
    r = do("look meaters")
    check(r.startswith("REWORDED"),
          "the meter 'did you mean' line is editable in the words file", r[:60])
    _A.ANNOUNCEMENTS["dym_meter"] = _saved_dym    # restore for later checks

    # A stale words file (from before new lines shipped) gets the new lines
    # ADDED on load, while any wording the player already changed is kept -- the
    # mechanism that keeps 'every word lives in a file you can edit' true.
    _tt = pathlib.Path(tempfile.mkdtemp())
    (_tt / "announcements.txt").write_text(
        "# my file\nwelcome_home: Welcome back, dear!\n", encoding="utf-8")
    tff_engine.load_announcements(_tt)
    _after = (_tt / "announcements.txt").read_text(encoding="utf-8")
    check("dym_meter:" in _after and "Welcome back, dear!" in _after,
          "a stale words file gains new lines on load, keeping the player's edits",
          "")
    tff_engine.load_announcements(_td)            # restore the smoke's own words

    # The "I don't understand you" fight-words are editable in the words file
    # too -- reword the look dead-end and prove the game says the new version.
    _saved_ml = _A.ANNOUNCEMENTS.get("miss_look")
    _A.ANNOUNCEMENTS["miss_look"] = "No idea what '{token}' is, sweetheart."
    r = do("look zzznothinghere")
    check(r.startswith("No idea what 'zzznothinghere'"),
          "a 'couldn't find' fight-message is editable in the words file", r[:60])
    _A.ANNOUNCEMENTS["miss_look"] = _saved_ml     # restore for later checks

    # --- 'you are here' care: a bare / whole-population care tends the place
    #     you're STANDING in; from the park it gently redirects (the reach-the-
    #     whole-park-at-once bulk retired when rooms became somewhere to BE).
    #     Aimed care ('all cats', 'everyone in <room>') is untouched. ---
    # Pebble is a cat living in Cozy Room at this point; `do` is in the park.
    r = do("care for everyone")
    check("look park" in r.lower() or "go to" in r.lower(),
          "'care for everyone' from the park -> gentle redirect (bulk retired)",
          r[:90])
    r = do("pet")
    check("look park" in r.lower() or "go to" in r.lower(),
          "bare 'pet' from the park -> redirect (not 'name a species')", r[:90])
    r = do("care")
    check("look park" in r.lower() or "go to" in r.lower(),
          "bare 'care' from the park -> redirect", r[:90])
    # ...but standing IN a room, a bare 'care' tends THAT room.
    do("go to Cozy Room")
    r = do("care")
    check("cozy room" in r.lower() and "look park" not in r.lower(),
          "a bare 'care' while standing in a room tends that room", r[:90])
    do("leave")

    # Aimed care is NOT untouched by the rule above, whatever the comment
    # there used to say: 'you reach what is where you are' applies to every
    # affectionate care, aimed or not, so from the park all of these redirect.
    # Both checks below used to look for a word the REDIRECT also contains
    # ("all the cats" was echoed back by the old refusal, "cozy room" is in it
    # by definition), so both were passing on a command that petted nobody.
    r = do("care for all cats")
    check("cozy room" in r.lower() and "cared for" not in r.lower(),
          "'care for all cats' from the park -> redirect naming where they are",
          r[:80])

    # Standing with them, the same aimed care actually tends them.
    do("go to Cozy Room")
    r = do("care for all cats")
    check("cared for" in r.lower(),
          "'care for all cats' standing with them -> tends the group", r[:80])

    r = do("care for everyone in Cozy Room")
    check("cared for" in r.lower() or "no one" not in r.lower(),
          "'care for everyone in Cozy Room' -> room-scoped group care", r[:80])
    do("leave")

    # Age / sex / mood filters parse (whether or not anyone matches right now).
    r = do("care for all the male cats")
    check("couldn't tell" not in r.lower() and "don't know" not in r.lower(),
          "'care for all the male cats' -> sex filter understood", r[:80])

    r = do("care for all the adult cats")
    check("couldn't tell" not in r.lower() and "don't know" not in r.lower(),
          "'care for all the adult cats' -> age filter understood", r[:80])

    r = do("care for all the lonely ones")
    check("couldn't tell" not in r.lower() and "don't know" not in r.lower(),
          "'care for all the lonely ones' -> mood filter understood", r[:80])

    r = do("care for all the sparkly cats")
    check("couldn't tell what 'sparkly'" in r.lower(),
          "'care for all the sparkly cats' -> friendly unknown-word message",
          r[:80])

    # Determiner-LESS groups the way people (and kins) actually type them --
    # no leading 'all'/'every'. These used to fail as "no creature called
    # 'adult cats'"; now they resolve. (Regression net for the parser gap
    # that was training kins to give up and retreat to 'care for everyone'.)
    r = do("care for adult cats")
    check("couldn't find" not in r.lower() and "couldn't tell" not in r.lower(),
          "'care for adult cats' (no determiner) -> resolves as a group", r[:80])
    r = do("care for cats from Cozy Room")
    check("cozy room" in r.lower() and "couldn't find" not in r.lower(),
          "'from <room>' understood as 'in <room>'", r[:80])
    r = do("care for 1 cat from Cozy Room")
    check("couldn't find" not in r.lower() and "couldn't tell" not in r.lower(),
          "leading count ('1 cat from ...') understood", r[:80])
    # 'old <Name>' must NOT be mistaken for an elder group -- the name wins,
    # so it falls through to single-target handling (here, the unknown-target
    # prompt) instead of silently caring for every elder.
    r = do("care for old Nobodyname")
    check("cared for" not in r.lower()
          and ("don't know" in r.lower() or "couldn't find" in r.lower()
               or "did you mean" in r.lower()),
          "'old <unknown-name>' -> not hijacked as a group", r[:80])

    # Word-TYPES taught in the vocab pass: room types as filters/scope,
    # 'the park' as the whole park, bond words, and word-number counts.
    def _understood(resp):
        low = resp.lower()
        return ("couldn't find" not in low and "couldn't tell" not in low
                and "don't know" not in low and "no room called" not in low)
    r = do("care for indoor cats")
    check(_understood(r), "room type as a filter ('indoor cats')", r[:80])
    r = do("care for the indoor rooms")
    check(_understood(r), "room type as a bare group ('the indoor rooms')", r[:80])
    r = do("look at the park")
    check("creature park" in r.lower() or "rooms" in r.lower(),
          "'look at the park' -> whole-park overview", r[:80])
    r = do("care for the park")
    check(_understood(r), "'the park' == the whole park", r[:80])
    r = do("care for the bonded pairs")
    check(_understood(r), "bond words ('the bonded pairs') parse", r[:80])
    r = do("care for the single ones")
    check(_understood(r), "bond words ('the single ones') parse", r[:80])
    r = do("care for two cats")
    check(_understood(r), "word-number count ('two cats')", r[:80])
    r = do("care for a couple of cats")
    check(_understood(r), "'a couple of cats' understood as a count", r[:80])

    r = do("move everyone in Cozy Room to village")
    check("moved" in r.lower() and "village" in r.lower(),
          "'move everyone in Cozy Room to village' -> bulk move", r[:80])

    # Affection reaches the village now -- a creature settled in the
    # sanctuary can still be comforted (no 'move them into a room first'
    # refusal).
    r = do("care for Pebble")
    check("in the village" in r.lower(),
          "'care for Pebble' (in village) -> pets the villager", r[:80])

    r = do("expand Cozy Room")
    check("slot" in r.lower(), "'expand Cozy Room' -> added a slot", r[:80])

    r = do("convert Cozy Room to treehouse")
    check("no room type" in r.lower(),
          "'convert ... to treehouse' -> unknown type refused", r[:80])

    # 'convert <empty room> to <different type>' -- the old check refused
    # every cross-type conversion of an empty room because it started the
    # plan with the OLD type's allowed_species and intersected with the NEW
    # type's compat set, which is empty when the two types share no species
    # (indoor <-> aviary, aquatic <-> outdoor, etc.). Play log had 'convert
    # indoor 3 to aviary' answered with "would leave it with no species
    # allowed" on a room that had zero creatures. Now a type change with no
    # explicit allowed_species defaults new_allowed to the target type's
    # full compat, so a plain conversion just works.
    do("build an indoor room called Smokeconvert")
    r = do("convert Smokeconvert to aviary")
    check("converted" in r.lower() and "aviary" in r.lower()
          and "no species allowed" not in r.lower(),
          "'convert <empty indoor> to aviary' -> just converts, no "
          "'no species allowed' refusal", r[:120])
    # Pin the FIX itself, not just the non-refusal: converting to a different
    # type must actually EXPAND the guest list to the new type's full roster
    # (and drop species the new type can't host). Without this, the fix could
    # silently regress -- the guest list could quietly stay narrow while the
    # check above still passed. This is the "convert changes the type but not
    # the allowed list" bug, pinned.
    tff_engine.STATE_FILE = pathlib.Path(save)
    _sc = next((rm for rm in tff_engine.load_state()["rooms"]
                if rm["name"].lower() == "smokeconvert"), None)
    _aviary_roster = set(tff_engine.room_type_compatible_species("aviary"))
    _sc_allowed = set(_sc.get("allowed_species") or []) if _sc else set()
    check(_sc is not None and _sc_allowed == _aviary_roster
          and "cat" not in _sc_allowed,
          "convert resets the guest list to the new type's full roster "
          "(pins the silent-narrow-list regression)",
          str(sorted(_sc_allowed)))

    r = do("autobreed on")
    check("is on" in r.lower(), "'autobreed on' -> ON", r[:80])

    r = do("auto-breed off")
    check("is off" in r.lower(), "'auto-breed off' -> OFF", r[:80])

    # --- room mistypes ask what you meant (instead of a dead 'no room') ---
    r = do("breed Coyz Room")
    check("did you mean" in r.lower() and "cozy room" in r.lower(),
          "'breed Coyz Room' (typo) -> did-you-mean Cozy Room", r[:90])

    r = do("care for Coyz Room")
    check("did you mean" in r.lower() and "cozy room" in r.lower(),
          "'care for Coyz Room' (typo) -> did-you-mean Cozy Room", r[:90])

    r = do("look at Coyz Room")
    check("did you mean" in r.lower() and "cozy room" in r.lower(),
          "'look at Coyz Room' (typo) -> did-you-mean Cozy Room", r[:90])

    # --- breed accepts a group / whole-park phrase, not just one room ---
    r = do("breed all")
    check(isinstance(r, str) and len(r) > 0 and "no room called" not in r.lower(),
          "'breed all' -> fans out over rooms (no 'no room' error)", r[:90])

    r = do("breed the cats")
    check(isinstance(r, str) and "no room called" not in r.lower(),
          "'breed the cats' -> species group, not a room error", r[:90])

    # --- per-player rename: the game answers back in YOUR nickname ---
    import tff_aliases
    ali_store = str(pathlib.Path(tempfile.gettempdir()) / "tff_smoke_perplayer.json")
    if pathlib.Path(ali_store).exists():
        pathlib.Path(ali_store).unlink()
    tff_aliases.handle_remember(save, ali_store, "the keeper",
                                "remember Cozy Room as the cat cottage")
    canonical_reply = do("look at Cozy Room")
    mine = tff_aliases.untranslate(ali_store, "the keeper", canonical_reply)
    theirs = tff_aliases.untranslate(ali_store, "Friend", canonical_reply)
    check("the cat cottage" in mine.lower() and "cozy room" not in mine.lower(),
          "untranslate -> the actor sees their own room nickname", mine[:90])
    check("cozy room" in theirs.lower() and "cat cottage" not in theirs.lower(),
          "untranslate -> a friend still sees the real room name", theirs[:90])

    # article-agnostic nickname: 'the cat cottage' also matches 'cat cottage'
    check(tff_aliases.translate(ali_store, "the keeper", "care for cat cottage")
          == "care for Cozy Room",
          "nickname resolves without the leading 'the'")

    # 'look <group>' works like 'list' (not just look at one room/creature)
    r = do("look all cats")
    check("cat" in r.lower() and "couldn't find" not in r.lower(),
          "'look all cats' -> describes the group", r[:80])

    # 'expand <room> <n>' -- a trailing bare number is the amount
    r = do("expand Cozy Room 2")
    check("cozy room" in r.lower() and "no room" not in r.lower(),
          "'expand Cozy Room 2' -> trailing number is the amount", r[:80])

    # --- natural-phrasing preambles (the universal MUD flails) ---
    check(tff_play._normalize_input("please can you breed the cats!") == "breed the cats",
          "'please can you ... !' peels to the bare command")
    check(tff_play._normalize_input("where is the den") == "look the den",
          "'where is X' -> 'look X'")
    check(tff_play._normalize_input("how many cats") == "list cats",
          "'how many X' -> 'list X'")
    check(tff_play._normalize_input("go to indoor 1") == "go indoor 1",
          "'go to X' -> the movement verb 'go X' (was 'look'; now you step in)")
    check(tff_play._normalize_input("make a new owl") == "make a new owl",
          "a 'make a new critter' line is left intact")
    r = do("please look")
    check("rooms" in r.lower(), "'please look' -> runs look", r[:60])
    r = do("i want to dig 1")
    check(r.lower().startswith("dug"), "'i want to dig 1' -> runs dig", r[:60])

    # --- 'babies' / 'little ones' mean the BABY group, not everyone ---
    check(tff_play._parse_collective_scope("babies") == "babies",
          "'babies' scopes to the baby group (not the whole park)")
    check(tff_play._parse_collective_scope("the little ones") == "babies",
          "'little ones' -> the baby group")
    check(tff_play._parse_collective_scope("little guys") == "babies",
          "'little guys' -> the baby group")
    check(tff_play._parse_collective_scope("little guys") == "babies"
          and tff_play._parse_collective_scope("everyone") == "",
          "'everyone' still means the whole park -- while a real group word "
          "beside it still resolves, so this isn't a dead resolver")

    # --- hand-editable group words (park_words/groups.txt) ---
    _gv = pathlib.Path(tempfile.mkdtemp())
    tff_play.set_vocab_dir(_gv)
    try:
        tff_play._load_group_words()  # seeds the template file
        gf = _gv / "groups.txt"
        gf.write_text(gf.read_text(encoding="utf-8")
                      + "\nthe oldies = elders\nlads = males\n", encoding="utf-8")
        check(tff_play._parse_collective_scope("the oldies") == "elders",
              "hand-added 'the oldies = elders' works")
        check(tff_play._parse_collective_scope("oldies") == "elders",
              "...and matches without the leading 'the'")
        check(tff_play._parse_collective_scope("lads") == "males",
              "hand-added 'lads = males' works")
    finally:
        tff_play.set_vocab_dir(None)

    # --- room-type words: built-in synonyms reach build/convert, plus a
    #     hand-editable park_words/room_types.txt (the gap that made 'build
    #     water' fail) ---
    check(tff_play._resolve_room_type("water") == "aquatic",
          "'water' resolves to the aquatic room type (built-in synonym)",
          tff_play._resolve_room_type("water"))
    check(tff_play._resolve_room_type("house") == "indoor",
          "'house' resolves to indoor (built-in synonym)")
    r = do("build water")
    check(("built" in r.lower() or "aquatic" in r.lower())
          and "no room type called" not in r.lower(),
          "'build water' finds a room type, not 'no such type'", r[:70])
    _rtv = pathlib.Path(tempfile.mkdtemp())
    tff_play.set_vocab_dir(_rtv)
    try:
        tff_play._kind_words(True)  # seed room_types.txt (via tff_vocab)
        rf = _rtv / "room_types.txt"
        rf.write_text(rf.read_text(encoding="utf-8") + "\nhutch = outdoor\n",
                      encoding="utf-8")
        check(tff_play._resolve_room_type("hutch") == "outdoor",
              "hand-added 'hutch = outdoor' resolves for build/convert")
        # Group scoping must NOT pick up loose synonyms (a creature named
        # 'Wild' shouldn't be read as the glade room type).
        check(tff_play._as_room_type("hutch") == "outdoor"
              and tff_play._as_room_type("wild") is None,
              "group scoping ignores loose synonyms ('wild' is not a room "
              "type) -- while a real one beside it still resolves")
        check(tff_play._as_room_type("hutch") == "outdoor",
              "...but a TAUGHT room-type word does resolve in group scoping")

        # --- meter words: a hand-editable park_words/meters.txt ('grub = food')
        #     overlaid onto a room that actually has that meter ---
        tff_play._load_meter_words()  # seed
        mf = _rtv / "meters.txt"
        mf.write_text(mf.read_text(encoding="utf-8") + "\ngrub = food\n",
                      encoding="utf-8")
        _st = tff_engine.load_state()
        _room = next((rm for rm in _st["rooms"] if "food" in rm.get("meters", {})),
                     None)
        check(_room is not None and
              tff_play._room_meter_aliases(_room).get("grub") == "food",
              "hand-added 'grub = food' names the food meter")

        # --- answer words: teach your own yes/no (park_words/answers.txt) ---
        tff_play._load_answer_words()  # seed
        af = _rtv / "answers.txt"
        af.write_text(af.read_text(encoding="utf-8")
                      + "\nmhm = yes\nbuzz off = no\n", encoding="utf-8")
        check("mhm" in tff_play._affirm_words()
              and "buzz off" in tff_play._deny_words(),
              "hand-added 'mhm = yes' / 'buzz off = no' load")
        do("rename Pebbel to Zzz")          # -> did you mean Pebble?
        r = do("mhm")                       # answer with the TAUGHT yes-word
        check("zzz" in r.lower() and _is_named("Zzz"),
              "a taught yes-word ('mhm') answers a did-you-mean", r[:70])
        do("rename Zzz to Pebble")          # restore
    finally:
        tff_play.set_vocab_dir(None)

    # --- a room's OWN name beats a type word buried inside it (the front-yard
    #     lock-out). With several outdoor rooms, 'the front yard' must ENTER that
    #     one room, not be read as "every outdoor room" because 'yard' is an
    #     outdoor kind-word. Likewise 'the mouse house' over several indoor
    #     rooms. This is the acceptance test for the scoped-parser rebuild's P1
    #     (docs/design/every-word-in-a-file.md). Set up rooms directly so the
    #     type is genuinely ambiguous. ---
    # Isolated on its OWN save so the extra rooms + 'you are here' can't disturb
    # the shared park the later checks read (pagination / bare-look scoping).
    fy_save = str(pathlib.Path(tempfile.mkdtemp()) / "fy_state.json")
    tff_play.command(fy_save, "look", who="Willow")   # init the save
    _st = tff_play._load(fy_save)
    _st.setdefault("rooms", []).extend([
        {"id": "fy_smoke", "name": "the front yard", "type": "outdoor",
         "slot_count": 10, "allowed_species": ["dog"], "meters": {},
         "meter_last_refilled": {}, "creatures": []},
        {"id": "od_a_smoke", "name": "Outdoor A", "type": "outdoor",
         "slot_count": 10, "allowed_species": ["dog"], "meters": {},
         "meter_last_refilled": {}, "creatures": []},
        {"id": "od_b_smoke", "name": "Outdoor B", "type": "outdoor",
         "slot_count": 10, "allowed_species": ["dog"], "meters": {},
         "meter_last_refilled": {}, "creatures": []},
        {"id": "mh_smoke", "name": "the mouse house", "type": "indoor",
         "slot_count": 10, "allowed_species": ["cat"], "meters": {},
         "meter_last_refilled": {}, "creatures": []},
        {"id": "in_x_smoke", "name": "Indoor X", "type": "indoor",
         "slot_count": 10, "allowed_species": ["cat"], "meters": {},
         "meter_last_refilled": {}, "creatures": []},
    ])
    tff_play._save(_st)

    def fy(cmd):
        return tff_play.command(fy_save, cmd, who="Willow")

    r = fy("go to the front yard")
    check("front yard" in r.lower() and "which room did you mean" not in r.lower(),
          "'go to the front yard' ENTERS the front yard (name beats 'yard' type)",
          r[:90])
    r = fy("go to front yard")   # article already stripped
    check("front yard" in r.lower() and "which room did you mean" not in r.lower(),
          "'go to front yard' (no 'the') still enters the front yard", r[:90])
    r = fy("go to the mouse house")
    check("mouse house" in r.lower() and "which room did you mean" not in r.lower(),
          "'go to the mouse house' enters it (name beats 'house' type)", r[:90])
    # A BARE kind word still works: 'go to outdoor' with several is answerable,
    # and naming the room resolves it in one step (no did-you-mean loop).
    r = fy("go to outdoor")
    check("which room did you mean" in r.lower(),
          "bare 'go to outdoor' (several outdoor rooms) still asks which", r[:90])
    r = fy("the front yard")   # answer the disambig
    check("front yard" in r.lower() and "which room did you mean" not in r.lower(),
          "answering 'the front yard' resolves the ask (no loop)", r[:90])
    # A bare place NAME with no verb is a move (how you type in a MUD), not an
    # unknown word -- 'the front yard' used to dead-end on "I don't know 'the'".
    fy("leave")
    r = fy("the front yard")
    check("front yard" in r.lower() and "i don't know" not in r.lower(),
          "a bare room name with no verb walks you there", r[:90])
    # ...and the natural words for stepping back out work outside a walkthrough.
    r = fy("out")
    check("park" in r.lower() and "i don't know" not in r.lower(),
          "'out' steps back to the park (not an unknown word)", r[:90])

    # --- 'lonely' means ALONE, not merely unpetted -------------------------
    # It used to be a pure function of affection, which decays to nothing in
    # six hours -- so a creature lying beside its lifelong partner, in a room
    # full of its own family, was described as lonely because the player went
    # to sleep. Company (a partner, friend, parent, child or sibling in the
    # room) now answers loneliness; the player's affection is what lifts a
    # creature ABOVE content, not what rescues it from despair.
    _st = tff_play._load(fy_save)
    _fyr = next(r_ for r_ in _st["rooms"] if r_["id"] == "fy_smoke")
    def _pal(i, **kw):
        c = {"id": f"pal{i}", "name": f"Pal{i}", "species": "dog", "sex": "F",
             "affection": 0.0, "age_seconds": 9999, "pair_id": None,
             "parent_pair_id": None, "colors": [], "description": "x",
             "mature_at": 0}
        c.update(kw); return c
    _fyr["creatures"] = [_pal(1, pair_id="pp"), _pal(2, pair_id="pp"), _pal(3)]
    tff_play._save(_st)
    r = fy("look at the front yard")
    _line1 = next((l for l in r.splitlines() if "Pal1" in l), "")
    _line3 = next((l for l in r.splitlines() if "Pal3" in l), "")
    check("Pal1" in _line1 and "lonely" not in _line1.lower(),
          "a creature beside its partner is NOT described as lonely", _line1)
    check("lonely" in _line3.lower(),
          "a creature with nobody it knows IS still described as lonely",
          _line3)
    # A bond that exists but is never mentioned isn't visible to the player.
    # The room notes ONE closeness (never one per pair -- that would bury the
    # room and flood a screen reader), and the single-creature view says who
    # they have with them, aggregated into one line.
    check(any("Pal1" in l and "Pal2" in l for l in r.splitlines()),
          "the room view notices a pair who belong together", r[-90:])
    # Counted within the ROOM LISTING, whose lines are indented -- not across
    # the whole reply. Since 2026-08-21 a solo turn can be led by the park's
    # own news ("Some have decided this is home: Pal1 and Pal2."), which names
    # the same two and is not a closeness line. Widening the count to the
    # whole reply made this read as a regression in the room view.
    check(sum(1 for l in r.splitlines()
              if l[:1].isspace() and "Pal1" in l and "Pal2" in l) == 1,
          "...exactly ONE closeness line, however many pairs are in the room")
    r2 = fy("look at Pal1")
    check("pal2" in r2.lower() and "partner" in r2.lower(),
          "'look at <creature>' names their partner", r2[:110])
    r3 = fy("look at Pal3")
    check("pal3" in r3.lower() and "here with them" not in r3.lower(),
          "a creature with nobody gets no company line", r3[:110])
    # The words are the player's: closeness lines come from an editable pool.
    check(hasattr(tff_engine, "CLOSENESS_LINES") and tff_engine.CLOSENESS_LINES,
          "closeness lines load from the editable closeness.txt pool")
    # ...and the SURVEY has to answer it the same way. It asked the older
    # question -- affection alone -- so the same room read as "3 feeling
    # lonely" in 'list rooms' while 'look at' it called two of the three
    # content. The survey is what a keeper reads every turn, so the wrong
    # count is the one that gets acted on: it sends them to pet a room that
    # was already content, which is precisely what company was added to stop.
    _survey = fy("list rooms")
    _fyrow = next((l for l in _survey.splitlines()
                   if "front yard" in l.lower()), "")
    check("1 feeling lonely" in _fyrow,
          "the survey counts only the genuinely alone, as the room view does",
          _fyrow)
    check("front yard" in _fyrow.lower() and "3 feeling lonely" not in _fyrow,
          "...so a roomful of family is never reported lonely in the survey",
          _fyrow)

    # --- giving: the dug-up things finally do something --------------------
    # Objects and treasures stacked up in the inventory and were spent on
    # nothing -- only raw materials were, on rooms -- while every one of them
    # is obviously a thing you'd give an animal. A gift is permanent: it
    # belongs to that creature and remembers who it came from.
    for _ in range(30):
        fy("dig 40")
    _stock = tff_engine.giftable_items(tff_play._load(fy_save))
    if _stock:
        _thing = sorted(_stock)[0]
        _before = _stock[_thing][0]
        r = fy("things")
        check(_thing in r.lower() or _thing in r,
              "'things' lists what you could give away", r[:80])
        r = fy(f"give the {_thing} to Pal1")
        check("pal1" in r.lower() and "theirs now" in r.lower(),
              f"'give the {_thing} to Pal1' hands it over", r[:100])
        _after = tff_engine.giftable_items(tff_play._load(fy_save)).get(
            _thing, (0, ""))[0]
        check(_after == _before - 1, "giving spends one from the inventory")
        r = fy("look at Pal1")
        check(_thing in r.lower() and "gift" in r.lower(),
              "the gift shows on the creature, with who gave it", r[:140])
        # It must SURVIVE -- a gift that evaporated would be the same trap as
        # affection decaying overnight.
        _cat = next(c for rm in tff_play._load(fy_save)["rooms"]
                    for c in rm["creatures"] if c["name"] == "Pal1")
        check(any(g.get("from") == "Willow"
                  for g in tff_engine.gifts_of(_cat)),
              "the gift permanently records who gave it")
        r = fy("give a spaceship to Pal1")
        check("haven't got" in r.lower(),
              "giving something you don't have says so kindly", r[:80])

        # --- run out of a thing vs never have had one ----------------------
        # Two different answers, and the park could only give the second.
        # `give_none_left` ("You've no {thing} left to give.") was registered,
        # documented and wired to a branch nothing could reach: giftable_items
        # drops a stack the moment it hits zero, so the last one you gave away
        # came back as *no such thing*, under a list of the twenty-odd things
        # nobody asked about -- a whole screenful, read aloud, for a one-word
        # question. Found 2026-09-06 while merging the give and keep doors.
        # `a_giftable_kind` asks the item POOLS, not your history, so the park
        # needs no new memory to say the kinder sentence.
        _all = tff_engine.giftable_items(tff_play._load(fy_save))
        _one = next((n for n in sorted(_all) if tff_engine.a_giftable_kind(n)),
                    "")
        check(bool(_one), "there is a real shipped thing to run out of", _one)
        if _one:
            for _ in range(int(_all[_one][0])):
                fy(f"give the {_one} to Pal1")
            r = fy(f"give the {_one} to Pal1")
            check("left to give" in r.lower() and _one in r.lower()
                  and "you have:" not in r.lower(),
                  "running out of a thing says you have none LEFT -- and does "
                  "not read out the whole of your pockets", r[:120])
            r2 = fy(f"keep the {_one} in Nook")
            check("left to put down" in r2.lower() and _one in r2.lower(),
                  "and the keep door answers the same way -- add and remove "
                  "stay symmetric", r2[:120])
            r3 = fy("give a spaceship to Pal1")
            check("haven't got" in r3.lower() and "you have:" in r3.lower(),
                  "while a thing the park has never heard of STILL lists what "
                  "you do have, which is where that list helps", r3[:120])
        r = fy("give")
        check("give <thing>" in r.lower() or "say:" in r.lower(),
              "a bare 'give' explains the shape instead of erroring", r[:80])

        # --- bond vs care: the two jobs one number used to do ---------------
        # Care is shared upkeep and ebbs. The bond is what a creature is to ONE
        # keeper: permanent, monotonic, and said in words. Being away could
        # empty the old affection meter overnight and make a park read as a
        # wall of neglect; a bond can never be lost that way.
        _cat = next(c for rm in tff_play._load(fy_save)["rooms"]
                    for c in rm["creatures"] if c["name"] == "Pal1")
        _b_before = tff_engine.bond_with(_cat, "Willow")
        check(_b_before > 0, "giving a gift builds the giver's bond")
        check(tff_engine.bond_with(_cat, "Kestrel") == 0,
              "...and only THEIR bond -- another keeper is still a stranger")
        r = fy("look at Pal1")
        _bond_line = next((l for l in r.splitlines()
                           if l.strip().lower().startswith("you and")), "")
        check(_bond_line and "%" not in _bond_line,
              "the bond is shown as a word, never a percentage", _bond_line)
        # Care ebbs; the bond does not.
        _st = tff_play._load(fy_save)
        _c = next(c for rm in _st["rooms"] for c in rm["creatures"]
                  if c["name"] == "Pal1")
        _c["affection"] = 1.0
        _bond_snapshot = tff_engine.bond_with(_c, "Willow")
        _st["last_tick"] = time.time() - 24 * 3600      # a day away
        tff_play._save(_st)
        _st2 = tff_play._load(fy_save)
        _c2 = next(c for rm in _st2["rooms"] for c in rm["creatures"]
                   if c["name"] == "Pal1")
        check(_c2.get("affection", 1.0) < 1.0, "care ebbs while you're away")
        check(tff_engine.bond_with(_c2, "Willow") >= _bond_snapshot,
              "the bond does NOT ebb -- nothing you love ever un-loves you")
        check(tff_engine.gifts_of(_c2),
              "and the gift is still theirs after the absence")

        # --- the memorial remembers who they belonged to -------------------
        # It used to keep a name, a species and an age, so the moment someone
        # left they fell out of the family tree entirely and the park could
        # never say who they had been to anyone.
        _st3 = tff_play._load(fy_save)
        _room3 = next(r_ for r_ in _st3["rooms"] if r_["id"] == "fy_smoke")
        _gone = next(c for c in _room3["creatures"] if c["name"] == "Pal1")
        _entry = tff_engine.memorial_entry(_gone, 0, reason="grown",
                                           room=_room3)
        check(_entry.get("gifts") and _entry["gifts"][0].get("from") == "Willow",
              "a memorial entry records the gift and who gave it")
        check(_entry.get("bonds"),
              "...and which keepers had a bond with them")
        check(any("Pal2" in n for n in _entry.get("close_to", [])),
              "...and who they were close to at the end")
        # It reads as a sentence, and an old plain entry still renders.
        _st3["remembered"] = [
            dict(_entry, name="Mossy"),
            {"name": "Older", "species": "dog", "left_at": 0,
             "age_seconds_at_leaving": 10},
        ]
        tff_play._save(_st3)
        r = fy("look memorial")
        check("mossy" in r.lower() and "gave" in r.lower(),
              "the memorial says who someone belonged to", r[:150])
        check(any(l.strip().endswith("the dog") for l in r.splitlines()),
              "an entry from before this still gets its plain line", r[:150])

        # The memorial can run to thousands of names. It used to cap at 30 and
        # drop the rest, so everyone but the most recent thirty was unreachable
        # -- and those were the ones now worth reaching. It paginates like every
        # other long list, and can be searched.
        _st4 = tff_play._load(fy_save)
        _st4["remembered"] = (
            [{"name": f"Ghost{i}", "species": "dog", "left_at": 0,
              "age_seconds_at_leaving": 10} for i in range(60)]
            + [dict(_entry, name="Mossy", close_to=["Bramble"])])
        tff_play._save(_st4)
        r = fy("memorial")
        check("showing" in r.lower(),
              "a long memorial paginates instead of capping", r[:90])
        check("showing" in r.lower() and "more before them" not in r.lower(),
              "...so nobody is dropped off the end", r[:90])
        r2 = fy("next")
        check("showing" in r2.lower() and r2 != r,
              "'next' turns the memorial page", r2[:90])
        r = fy("memorial Mossy")
        check("mossy" in r.lower() and "ghost" not in r.lower(),
              "searching the memorial by name finds just them", r[:90])
        r = fy("memorial Bramble")
        check("mossy" in r.lower(),
              "...and searching by who they were close to finds them too",
              r[:90])
        r = fy("memorial Zzzznope")
        check("no one in the memorial matches" in r.lower(),
              "a search with no match says so kindly", r[:90])
    # A structural word must never be learnable as a verb. A real park had 'the'
    # taught as a verb (from a loop where the game asked what the unknown word
    # 'the' meant); it lay dormant only because its target wasn't a verb yet,
    # and would have made EVERY command starting with 'the' run that action.
    # Refused on write AND filtered on read, so old poisoned data can't fire.
    tff_play._learn_alias("verbs", "the", "look")
    check(isinstance(tff_play._effective_aliases().get("verbs"), dict)
          and tff_play._effective_aliases()["verbs"].get("the") is None,
          "a structural word ('the') can never be taught as a verb -- and there IS an alias store, so it was refused rather than absent")
    r = fy("the front yard")
    check("front yard" in r.lower(),
          "...so 'the <room>' still means that room, not a learned action",
          r[:90])
    # An emote is a feeling, not a word to teach.
    r = fy("purr")
    check("i don't know" not in r.lower() and "purr" in r.lower(),
          "'purr' gets a warm reply, not 'I don't know that word'", r[:90])
    # '<room type> <number>' that doesn't exist guides to the rooms you DO have
    # -- and the suggestion must survive as an answerable did-you-mean.
    r = fy("outdoor 99")
    check("i don't know" not in r.lower()
          and ("did you mean" in r.lower() or "no room called" in r.lower()),
          "'outdoor 99' guides to your outdoor rooms (never 'I don't know')",
          r[:90])
    # A modder can turn a colliding built-in OFF in the editable file.
    _kv = pathlib.Path(tempfile.mkdtemp())
    tff_play.set_vocab_dir(_kv)
    try:
        tff_play._kind_words(True)  # seed
        kf = _kv / "room_types.txt"
        kf.write_text(kf.read_text(encoding="utf-8") + "\nyard = off\n",
                      encoding="utf-8")
        check(tff_play._kind_words(True)
              and "yard" not in tff_play._kind_words(True),
              "'yard = off' turns off a shipped kind-word (built-ins are "
              "editable) -- the other kind words are still there")
    finally:
        tff_play.set_vocab_dir(None)

    # --- built-in verbs are editable in park_words/actions.txt: turn a shipped
    #     verb OFF (so it can be removed / renamed / translated), and a taught
    #     replacement works in its place. Isolated vocab dir; restored after. ---
    _vv = pathlib.Path(tempfile.mkdtemp())
    tff_play.set_vocab_dir(_vv)
    try:
        tff_play._load_vocab_actions()  # seed actions.txt
        avf = _vv / "actions.txt"
        avf.write_text(avf.read_text(encoding="utf-8")
                       + "\ndig = off\nexcavate = dig\n", encoding="utf-8")
        check("look" in tff_play._known_verb_tokens_now()
              and "dig" not in tff_play._known_verb_tokens_now(),
              "'dig = off' removes 'dig' from the typed-verb set -- while the "
              "rest of the verbs are still in it")
        r = do("dig 3")
        check("dug" not in r.lower() and "did you mean 'dig'" not in r.lower(),
              "'dig = off': typing 'dig' no longer digs and isn't suggested back",
              r[:80])
        r = do("excavate 3")
        check("dug" in r.lower(),
              "a taught replacement ('excavate = dig') digs in its place", r[:80])
    finally:
        tff_play.set_vocab_dir(None)
    # And with nothing turned off, the full built-in set is intact (no drift).
    # Was `== _KNOWN_VERB_TOKENS` until 2026-08-19, when a room type's meter
    # verb and a species' need verb started reaching the parser -- so the set
    # legitimately CONTAINS words that aren't built-ins. What this check is
    # for is drift in the other direction: a built-in going missing. So it
    # asks for the built-ins as a subset, and names what's extra if it grows
    # in a way nobody expected.
    _now = tff_play._known_verb_tokens_now()
    _extra = _now - tff_play._KNOWN_VERB_TOKENS
    check("dig" in _now and tff_play._KNOWN_VERB_TOKENS <= _now,
          "with no 'off' lines, every built-in verb is still recognised"
          + (f" (content also declares: {sorted(_extra)})" if _extra else ""))

    # --- number words editable / translatable in park_words/numbers.txt ---
    _nv = pathlib.Path(tempfile.mkdtemp())
    tff_play.set_vocab_dir(_nv)
    try:
        tff_play._number_words()  # seed numbers.txt
        nf = _nv / "numbers.txt"
        nf.write_text(nf.read_text(encoding="utf-8") + "\ndozen = 12\nten = off\n",
                      encoding="utf-8")
        nums = tff_play._number_words()
        check(nums.get("dozen") == 12,
              "hand-added 'dozen = 12' loads as a number word")
        check(nums.get("dozen") == 12 and "ten" not in nums,
              "'ten = off' turns off a shipped number word")
        check(tff_play._peel_count(["dozen", "cats"]) == (12, ["cats"]),
              "a taught number word is read as a count ('dozen cats' -> 12)")
    finally:
        tff_play.set_vocab_dir(None)

    # --- looking / going / creation words are editable + translatable ---
    #     (park_words/looking.txt, going.txt, and 'word = start' in create.txt)
    _lv = pathlib.Path(tempfile.mkdtemp())
    tff_play.set_vocab_dir(_lv)
    try:
        tff_play._looking_words("park")          # seed looking.txt
        tff_vocab.going_phrases(_lv)             # seed going.txt
        tff_play._creation_leads()               # seed create.txt starts
        lf = _lv / "looking.txt"
        lf.write_text(lf.read_text(encoding="utf-8")
                      + "\npartout = park\nousuisje = whereami\n", encoding="utf-8")
        gf = _lv / "going.txt"
        gf.write_text(gf.read_text(encoding="utf-8") + "\nwander to = in\n",
                      encoding="utf-8")
        cf = _lv / "create.txt"
        cf.write_text(cf.read_text(encoding="utf-8") + "\ndream up = start\n",
                      encoding="utf-8")
        check("partout" in tff_play._looking_words("park"),
              "hand-added 'partout = park' is a whole-park looking word")
        check("ousuisje" in tff_play._looking_words("whereami"),
              "hand-added 'ousuisje = whereami' asks where you are")
        r = do("ousuisje")
        check(bool(r.strip()) and "i don't know" not in r.lower(),
              "...and typing it actually answers where you are", r[:70])
        check("dream up" in tff_play._creation_leads(),
              "hand-added 'dream up = start' begins a make")
        r = do("wander to Cozy Room")
        check("cozy room" in r.lower() and "i don't know" not in r.lower(),
              "hand-added 'wander to = in' walks you into a room", r[:70])
        # Turning a shipped one off works too.
        lf.write_text(lf.read_text(encoding="utf-8") + "\nabout = off\n",
                      encoding="utf-8")
        check(tff_play._looking_words("park")
              and "about" not in tff_play._looking_words("park"),
              "'about = off' turns off a shipped looking word, and the rest "
              "of them are still there")
    finally:
        do("leave")          # 'wander to' stepped us in; don't leave the
        tff_play.set_vocab_dir(None)   # later whole-park checks standing inside

    # --- catalogs: 'what kinds exist' (species / room types / meters) ---
    # 'species'/'animals' now browse the adoptable list BY FIRST LETTER (it
    # scales as species multiply); it leads with what you keep, then a line per
    # letter. (Was the park-census view; changed 2026-07-17.)
    r = do("species")
    check("welcome" in r.lower() and "cat" in r.lower() and "\n  " in r,
          "'species' -> the by-letter adoptable browse", r[:70])
    r = do("animals c")
    check("cat" in r.lower() and "starting with c" in r.lower(),
          "'animals c' -> jumps to just the C animals", r[:70])
    r = do("what can I adopt")
    check("welcome" in r.lower() or "park" in r.lower(),
          "'what can I adopt' -> the species catalog", r[:70])
    r = do("room types")
    check("build" in r.lower() and ("indoor" in r.lower() or "aquatic" in r.lower()),
          "'room types' -> buildable room kinds + costs", r[:70])
    r = do("what can I build")
    check("build" in r.lower() and "needs" in r.lower(),
          "'what can I build' -> room-type catalog", r[:70])
    r = do("list meters")
    check("care meters" in r.lower() and "room" in r.lower(),
          "'list meters' -> meter kinds by room type (not fill status)", r[:70])
    # look vs list split: 'look meters' is current STATUS, 'list meters' is the
    # catalog -- they must differ.
    check(do("look meters") != do("list meters"),
          "'look meters' (status) differs from 'list meters' (catalog)")
    # catalogs stay bounded with many custom room types (the fumbler found this)
    _saved_rt = dict(tff_engine.ROOM_TYPES)
    try:
        for _i in range(60):
            tff_engine.ROOM_TYPES["cust_%d" % _i] = {
                "id": "cust_%d" % _i, "name": "Custom %d" % _i,
                "meters": [{"key": "food", "label": "Food"}],
                "build_recipe": {"stick": 3}, "compatible_species": []}
        rt = tff_play._room_types_catalog({"rooms": [], "village": [], "den": []})
        check(len(rt) < 6000 and "more kinds" in rt,
              "'list room types' stays bounded with 60+ custom kinds", "%d chars" % len(rt))
    finally:
        tff_engine.ROOM_TYPES.clear()
        tff_engine.ROOM_TYPES.update(_saved_rt)

    # --- bulk replies summarise at scale (no 9KB wall in the log/feed) ---
    many = [tff_engine.new_creature("cat", "F") for _ in range(12)]
    phrase = tff_play._pet_reactions_phrase(many)
    check("others settle in" in phrase and len(phrase) < 300,
          "bulk care summarises past the roll-call cap (no wall)", phrase[:80])
    small = [tff_engine.new_creature("cat", "F") for _ in range(2)]
    _small_phrase = tff_play._pet_reactions_phrase(small)
    check(bool(_small_phrase.strip())
          and "others settle in" not in _small_phrase,
          "a small group still gets named, not summarised", _small_phrase[:80])

    # --- round-trip: the game names these, so you can act on them by name ---
    r = do("care for the village")
    check("village" in r.lower() and "don't know" not in r.lower(),
          "'care for the village' works (like 'look village')", r[:80])
    r = do("look expecting")
    check("expecting" in r.lower() and "couldn't find" not in r.lower(),
          "'look expecting' -> the expecting view", r[:80])
    r = do("look memorial")
    check("couldn't find" not in r.lower()
          and ("memory" in r.lower() or "wild" in r.lower()),
          "'look memorial' -> the in-memory roster (or its empty state)", r[:80])

    # help lists the memorial/expecting views (the discovery gap) + walkthroughs
    h = do("help")
    check("look memorial" in h.lower() and "look expecting" in h.lower()
          and "make a new room" in h.lower() and "species" in h.lower(),
          "help lists the views + catalogs + make-a-room (no hidden features)")

    # a wild departure gets a warm send-off + a pointer to the memorial
    st = tff_engine.load_state()
    st.setdefault("remembered", []).append(
        {"name": "Wanderer", "species": "cat", "reason": "grown"})
    tff_engine.save_state(st)
    note = tff_play._departure_note(save, len(st["remembered"]) - 1)
    check("wanderer" in note.lower() and "wild" in note.lower()
          and "look memorial" in note.lower(),
          "a wild departure -> warm send-off + 'look memorial' pointer", note[:80])
    r = do("refill Cozy Room")
    check("cozy room" in r.lower() and "don't know" not in r.lower(),
          "'refill <room>' -> care verb", r[:80])
    check(tff_play._normalize_input("top up Cozy Room") == "care for Cozy Room",
          "'top up X' -> 'care for X'")

    # --- sound cues: the play layer NAMES the sound for what a move did ---
    check(tff_play.sound_cue_for("adopt cat", "Welcomed X into Cozy Room") == "welcome",
          "sound_cue_for: adopt -> welcome")
    check(tff_play.sound_cue_for("breed X", "A litter arrived from X! 3 new babies.") == "breed_success",
          "sound_cue_for: a litter -> breed_success")
    check(tff_play.sound_cue_for("breed X", "The breeding pairs here are resting after a recent litter.") == "breed_fail",
          "sound_cue_for: resting pairs -> breed_fail")
    check(tff_play.sound_cue_for("pet everyone", "Cared for everyone: ...") == "pet",
          "sound_cue_for: pet -> pet")
    check(tff_play.sound_cue_for("look den", "little ones waiting for a room") is None,
          "sound_cue_for: a look is silent (no chime)")
    check(tff_play.sound_cue_for("", "> adopt cat\nWelcomed X into Cozy Room") == "welcome",
          "sound_cue_for: reads the '> line' from a feed entry")

    # --- individual meters: 'refill the water in <room>' tops up just that one ---
    do("go to Cozy Room")
    r = do("refill the water in Cozy Room")
    do("leave")
    check("topped up" in r.lower() and "full now" in r.lower(),
          "'refill the water in <room>' -> tops up one meter", r[:80])
    do("go to Cozy Room")
    r = do("top up Cozy Room's food")
    do("leave")
    check("topped up" in r.lower() and "food" in r.lower(),
          "\"top up <room>'s food\" -> one meter by possessive", r[:80])
    # a group phrase with 'in <room>' is NOT mistaken for a meter
    r = do("care for everyone in Cozy Room")
    check("topped up" not in r.lower()
          and ("cared for" in r.lower() or "no one" in r.lower()
               or "everyone" in r.lower()),
          "'care for everyone in <room>' still a group, not a meter", r[:80])

    # --- 'look meters' -> the read-only care readout (twin of 'refill all') ---
    r = do("look meters")
    check("care meters" in r.lower() and "cozy room" in r.lower(),
          "'look meters' -> per-room care readout", r[:80])
    r = do("look all meters")
    check("care meters" in r.lower(),
          "'look all meters' -> the same readout", r[:80])

    # --- creation-word mapper: 'make a room' / 'create a species' open the
    #     right wizard; plain 'build <type>' must NOT ---
    r = do("build aquatic")
    check(("built" in r.lower() or "materials" in r.lower()
           or "dig" in r.lower())
          and "what's it called" not in r.lower(),
          "'build aquatic' stays plain building, not the make-a-room wizard",
          r[:60])
    r = do("make a new room")
    check("called" in r.lower(),
          "'make a new room' -> opens the room wizard", r[:60])
    do("cancel")
    # a leftover word that isn't an animal is taken as the room NAME
    # ('make room shadow' -> a room called Shadow, skips the name question)
    r = do("make room shadow")
    check("shadow" in r.lower() and ("live here" in r.lower() or "animals" in r.lower()),
          "'make room shadow' -> names it Shadow, asks who lives there", r[:70])
    do("cancel")
    r = do("create a species")
    check("called" in r.lower(),
          "'create a species' -> opens the critter wizard", r[:60])
    do("cancel")
    # Bare 'make' (no noun) guides instead of "I don't know 'make'".
    r = do("make")
    check("make what" in r.lower() and "room" in r.lower(),
          "bare 'make' -> 'a new animal or a new room?' guidance", r[:60])
    r = do("remember")
    check("as" in r.lower() and "room" in r.lower(),
          "bare 'remember' -> explains 'remember <room> as <name>'", r[:60])

    r = do("reload")
    check("reloaded" in r.lower() and "species" in r.lower(),
          "'reload' -> re-reads definitions from disk", r[:80])

    r = do("reset")
    check("reset confirm" in r.lower(),
          "'reset' (no confirm) -> asks to confirm first", r[:80])

    r = do("look")
    check("rooms" in r.lower() and "village" in r.lower(),
          "'look' (whole park) -> compact one-line-per-room overview", r[:80])

    # A species' declared irregular plural must resolve back to it. 'mouse'
    # is the one non-'+s' plural in the roster; the resolver used to only
    # unwind regular plurals, so 'adopt mice' / 'look at the mice' hit a wall
    # while every regular-plural species worked. Also pins the DISPLAY plural
    # ('mice', never 'mouses').
    check(tff_play._resolve_species("mice") == "mouse",
          "'mice' resolves to the mouse species (irregular plural)",
          str(tff_play._resolve_species("mice")))
    check(tff_play._resolve_species_in_phrase("mice into indoor")[0] == "mouse",
          "'mice into indoor' parses the mouse species out of the phrase")
    check(tff_play._species_word_plural("mouse") == "mice",
          "mouse pluralises to 'mice', not 'mouses'",
          tff_play._species_word_plural("mouse"))

    # --- 'let X live in ROOM': widen a room's guest list from the text layer
    #     (the "the mouse house won't take mice" fix). Places no animals; just
    #     opens the door. Reuses the engine's room-retype planner. Always drives
    #     a NAMED player, the way the console does (pending did-you-mean state is
    #     per-player). ---
    def dpl(cmd):
        return tff_play.command(save, cmd, "P1")

    def _allowed(room_name):
        tff_engine.STATE_FILE = pathlib.Path(save)
        _s = tff_engine.load_state()
        for _rm in _s["rooms"]:
            if _rm["name"].lower() == room_name.lower():
                return list(_rm.get("allowed_species") or [])
        return None

    def _narrow(room_name, allow):
        """Force a room's guest list narrow (no mice) with slots free, so the
        widen has something to do -- mirrors the real park's narrow indoor
        rooms (allowed_species ['cat','dog']) that triggered the bug."""
        tff_engine.STATE_FILE = pathlib.Path(save)
        _s = tff_engine.load_state()
        for _rm in _s["rooms"]:
            if _rm["name"].lower() == room_name.lower():
                _rm["allowed_species"] = list(allow)
                _rm["slot_count"] = 6
        tff_engine.save_state(_s)

    # top up materials (earlier builds may have spent them) so these builds work
    tff_engine.STATE_FILE = pathlib.Path(save)
    _s = tff_engine.load_state()
    _inv = _s.setdefault("inventory",
                         {"common": {}, "uncommon": {}, "objects": {}, "treasures": {}})
    for _nm in tff_engine.ITEMS_COMMON:
        _inv["common"][_nm] = 999
    for _nm in tff_engine.ITEMS_UNCOMMON:
        _inv["uncommon"][_nm] = 999
    tff_engine.save_state(_s)

    dpl("build an indoor room called Mousekeep")
    _narrow("Mousekeep", ["cat"])
    r = dpl("let mice live in the mousekeep")
    check("mouse" in (_allowed("Mousekeep") or []),
          "'let mice live in <room>' -> mice added to the guest list", r[:90])
    r2 = dpl("adopt mouse into the mousekeep")
    check("welcom" in r2.lower(),
          "...so adoption into that room now succeeds", r2[:90])
    r = dpl("let mice live in the mousekeep")
    check("already" in r.lower(),
          "repeating it -> gentle 'can already live', not an error", r[:90])

    dpl("build an aviary room called Skykeep")
    r = dpl("let mice live in skykeep")
    check("mouse" not in (_allowed("Skykeep") or [])
          and ("can't live" in r.lower() or "belong in" in r.lower()),
          "type-incompatible (mice in an aviary) -> explains, doesn't widen", r[:90])

    dpl("build an indoor room called Burrowkeep")
    _narrow("Burrowkeep", ["cat"])
    r = dpl("let mice live in Burowkeep")          # single-word typo
    check("did you mean" in r.lower() and "burrowkeep" in r.lower(),
          "a typo'd room asks back ('did you mean Burrowkeep?')", r[:90])
    r = dpl("yes")
    check("mouse" in (_allowed("Burrowkeep") or []),
          "'yes' to that did-you-mean -> mice added (per-player pending works)", r[:90])

    # a trigger word hand-added to living.txt works next turn (editable, not
    # hard-coded) -- the same proof the other vocab files carry.
    _llv = pathlib.Path(tempfile.mkdtemp())
    tff_play.set_vocab_dir(_llv)
    try:
        tff_play._load_living_words()   # seed the file
        _lf = _llv / "living.txt"
        _lf.write_text(_lf.read_text(encoding="utf-8") + "\nmay live in\n",
                       encoding="utf-8")
        dpl("build an indoor room called Nookkeep")
        _narrow("Nookkeep", ["cat"])
        r = dpl("mice may live in Nookkeep")
        check("mouse" in (_allowed("Nookkeep") or []),
              "hand-added 'may live in' trigger widens the guest list next turn",
              r[:90])
    finally:
        tff_play.set_vocab_dir(None)

    # the refusal becomes the teacher: adopting / moving into a room whose TYPE
    # could host the species but whose guest list doesn't points at the new verb
    # (not the make-a-room-only advice).
    dpl("build an indoor room called Teachkeep")
    _narrow("Teachkeep", ["cat"])
    r = dpl("adopt mouse into Teachkeep")
    check("live in" in r.lower() and "teachkeep" in r.lower(),
          "adopt into a type-OK narrow room -> teaches 'let ... live in'", r[:110])
    tff_engine.STATE_FILE = pathlib.Path(save)
    _s = tff_engine.load_state()
    _mname = next((c["name"] for _rm in _s["rooms"]
                   for c in _rm.get("creatures", [])
                   if c.get("species") == "mouse"), None)
    if _mname:
        r = dpl(f"move {_mname} to Teachkeep")
        check("live in" in r.lower() and "teachkeep" in r.lower(),
              "move into a type-OK narrow room -> teaches 'let ... live in'", r[:110])

    # hijack guard: an ordinary sentence that merely contains 'let' is NOT
    # swallowed by the new command.
    r = dpl("let me look at the cats")
    check(bool(r.strip()) and "can live" not in r.lower(),
          "'let me look at the cats' isn't mistaken for a let-live command", r[:90])

    # --- 'you are here': stepping into rooms, and per-room looking. Drives a
    #     NAMED player (location is per-player). Reuses dpl / _allowed / _narrow
    #     from the let-live block above. ---
    dpl("build an indoor room called Roamone")
    dpl("build an indoor room called Roamtwo")

    r = dpl("where am I")
    check("park" in r.lower(),
          "'where am I' before entering -> you're in the park", r[:80])
    r = dpl("go to Roamone")
    check("roamone" in r.lower(),
          "'go to Roamone' -> steps in and shows the room", r[:80])
    r = dpl("where am I")
    check("roamone" in r.lower(), "'where am I' now names the room", r[:80])
    r = dpl("look")
    check("roamone" in r.lower() and "roamtwo" not in r.lower(),
          "bare 'look' shows just the room you're in, not the whole park", r[:90])
    r = dpl("look park")
    check("roamtwo" in r.lower(),
          "'look park' still gives the whole-park overview", r[:90])
    r = dpl("look around")
    check("roamtwo" in r.lower(), "'look around' also shows the whole park", r[:90])
    r = dpl("visit Roamtwo")
    check("roamtwo" in r.lower(), "'visit Roamtwo' is movement too", r[:80])
    r = dpl("enter the Roamone")
    check("roamone" in r.lower(), "'enter the Roamone' is movement too", r[:80])

    # 'dig' / 'build' are PARK actions -- from inside a room they redirect you
    # out to the park first (the world-shaping-vs-presence split). The player is
    # standing in Roamone right now (from the 'enter' just above).
    r = dpl("dig 3")
    check("go to the park" in r.lower() and "dug" not in r.lower(),
          "'dig' from inside a room -> redirects to the park, no haul", r[:90])
    r = dpl("build an indoor room called Roamhutch")
    check("go to the park" in r.lower() and "roamhutch" not in r.lower(),
          "'build' from inside a room -> redirects to the park, not built", r[:90])

    # step out to the park (a first-class place you can 'go to'), then build.
    r = dpl("go to the park")
    check("head out into the park" in r.lower(),
          "'go to the park' steps you out to the park explicitly", r[:80])

    # 'let mice live here' uses the room you're standing in
    dpl("build an indoor room called Roamhutch")
    _narrow("Roamhutch", ["cat"])
    dpl("go to Roamhutch")
    r = dpl("let mice live here")
    check("mouse" in (_allowed("Roamhutch") or []),
          "'let mice live here' widens the room you're standing in", r[:90])

    r = dpl("leave")
    check("park" in r.lower(), "'leave' steps back out to the park", r[:80])
    r = dpl("look")
    check("roamtwo" in r.lower(),
          "bare 'look' in the park shows the whole overview again", r[:90])

    r = dpl("go to Roamoen")     # typo that genuinely misses
    check("did you mean" in r.lower() and "roamone" in r.lower(),
          "'go to <typo>' -> did you mean Roamone?", r[:90])
    r = dpl("yes")
    check("roamone" in r.lower() and "step" in r.lower(),
          "'yes' -> steps into Roamone", r[:90])
    dpl("leave")

    # a stale phrasings.txt ('go to = look', from before movement existed) is
    # still forced to the movement verb, so a live park isn't stranded.
    _pv = pathlib.Path(tempfile.mkdtemp())
    tff_play.set_vocab_dir(_pv)
    try:
        (_pv / "phrasings.txt").write_text(
            "go to = look\nenter = look\n", encoding="utf-8")
        n = tff_play._normalize_input("go to Roamone")
        check(n.split()[0] == "go",
              "a stale 'go to = look' file is forced to 'go' (movement)", n)
    finally:
        tff_play.set_vocab_dir(None)

    # hijack guard: 'go ahead and ...' is a preamble, not a movement command.
    r = dpl("go ahead and look")
    check("no room called" not in r.lower() and "which room" not in r.lower(),
          "'go ahead and look' isn't mistaken for a movement command", r[:90])

    # --- the village and the den are PLACES you can step into, not just rooms
    #     (Brick 2 of the care arc). A village pair was seeded far above. ---
    dpl("leave")                                 # start from the park
    r = dpl("go to the village")
    check("village" in r.lower() and "step" in r.lower(),
          "'go to the village' -> you step into the village", r[:80])
    r = dpl("where am I")
    check("village" in r.lower(), "'where am I' -> the village", r[:80])
    r = dpl("look")
    check("village" in r.lower() and "rooms (" not in r.lower(),
          "bare 'look' in the village shows the village, not the park survey",
          r[:100])
    r = dpl("go to the den")                     # step straight to the den
    check("den" in r.lower() and "step" in r.lower(),
          "'go to the den' -> you step into the den", r[:80])
    r = dpl("where am I")
    check("den" in r.lower(), "'where am I' -> the den", r[:80])
    r = dpl("go to the sanctuary")
    check("village" in r.lower(),
          "'sanctuary' is a synonym for the village", r[:80])
    r = dpl("visit the nursery")
    check("den" in r.lower(),
          "'nursery' (via visit->go) is a synonym for the den", r[:80])
    dpl("leave")

    # --- Brick 3: bare care tends the PLACE you stand in (room / village /
    #     den); the untargeted whole-park bulk retires to a gentle redirect;
    #     aimed care is untouched. ---
    r = dpl("refill all")                        # in the park -> redirect
    check("look park" in r.lower() or "go to" in r.lower(),
          "'refill all' from the park -> redirect (whole-park bulk retired)",
          r[:90])
    dpl("go to the village")
    r = dpl("pet")
    check("look park" not in r.lower() and "no need" not in r.lower()
          and "don't know" not in r.lower(),
          "a bare 'pet' in the village loves on the villagers (not a redirect)",
          r[:100])
    dpl("go to the den")
    r = dpl("refill")
    check("den" in r.lower()
          and ("no care meters" in r.lower() or "company" in r.lower()),
          "a 'refill' in the den explains there are no meters there", r[:100])
    dpl("leave")
    r = dpl("care for all cats")                  # aimed care still works
    check("look park" not in r.lower() and "no need" not in r.lower(),
          "aimed care ('all cats') is untouched by the here-scoping", r[:90])

    # --- the park survey is one paginated report: 'look park' and 'list rooms'
    #     converge, and a big park is handed over a screenful at a time (not a
    #     wall), with the village/den/nudge folded into a footer shown once. ---
    dpl("leave")                                 # stand in the park to survey it
    tff_engine.STATE_FILE = pathlib.Path(save)   # top up materials for the builds
    _s = tff_engine.load_state()
    _inv = _s.setdefault("inventory",
                         {"common": {}, "uncommon": {}, "objects": {}, "treasures": {}})
    for _nm in tff_engine.ITEMS_COMMON:
        _inv["common"][_nm] = 9999
    for _nm in tff_engine.ITEMS_UNCOMMON:
        _inv["uncommon"][_nm] = 9999
    tff_engine.save_state(_s)
    for _i in range(14):                          # overflow one page (_PAGE_SIZE=12)
        dpl(f"build an indoor room called Pageroom{_i}")
    # Put someone in each of them. Empty rooms are summarised on one footer
    # line now rather than listed a row each (see dev/empty_rooms_smoke.py), so
    # fourteen EMPTY rooms are one line and would not paginate anything. The
    # thing under test is that a big park arrives a screenful at a time, and a
    # big park means rooms with animals in them.
    _s = tff_engine.load_state()
    _seed = next((c for _r in _s.get("rooms", []) for c in _r.get("creatures", [])),
                 None)
    if _seed is not None:
        for _i, _r in enumerate(_s.get("rooms", [])):
            if not _r.get("creatures"):
                _c = dict(_seed)
                _c["id"], _c["name"] = f"pagecat{_i}", f"Pagecat{_i}"
                _r["creatures"] = [_c]
        tff_engine.save_state(_s)
    r = dpl("look park")
    check("page 1 of" in r.lower() and "next" in r.lower(),
          "'look park' paginates when the park is big (screenful at a time)",
          r[-100:])
    check("see who's inside" in r.lower(),
          "the survey footer (nudge/hint) shows on the first page", r[-160:])
    check("indoor 1" not in r.lower() and "list " in r.lower(),
          "the footer hint names a room you actually have, not a generic "
          "'Indoor 1'", r[-120:])
    r2 = dpl("list rooms")
    check("page 1 of" in r2.lower(),
          "'list rooms' is the SAME paginated survey as 'look park'", r2[:70])
    r = dpl("next")
    check("page 2 of" in r.lower(), "'next' turns to page 2 of the survey", r[:70])
    r = dpl("all")
    check("all of them" in r.lower() and "pageroom13" in r.lower(),
          "'all' opens the whole survey at once", r[:70])

    # A paging word with no list open. Four different wrong answers came out
    # of here -- 'next' got "I don't know the word 'next' yet" (it does),
    # 'all' got "You don't have any everyone right now", 'back a page' walked
    # you out of the room, and 'more' got offered as a misspelling of 'move',
    # which if you said yes would have broken paging for good.
    for _word in ("next", "more", "all", "back a page"):
        _r = dpl(_word)          # the 'all' above closed the session
        check("no list open" in _r.lower(),
              f"'{_word}' with nothing to page says the list has closed", _r[:90])
        check("did you mean" not in _r.lower(),
              f"...and '{_word}' is never offered as a typo for a verb", _r[:90])

    # --- Brick 4a: the village / den can be renamed like any room (public),
    #     and the new name shows everywhere; the built-in words never break. ---
    dpl("leave")
    r = dpl("rename the village to Elders Rest")
    check("renamed" in r.lower() and "elders rest" in r.lower(),
          "'rename the village to X' renames it (public)", r[:90])
    r = dpl("go to the village")                  # built-in word still works...
    check("elders rest" in r.lower(),
          "the built-in 'village' still works and shows the new name", r[:90])
    r = dpl("where am I")
    check("elders rest" in r.lower(),
          "'where am I' shows the renamed village", r[:80])
    dpl("leave")
    r = dpl("go to Elders Rest")                  # ...and so does the new name
    check("elders rest" in r.lower(),
          "'go to <the new name>' resolves to the village", r[:80])
    dpl("leave")
    r = dpl("look park")
    check("elders rest" in r.lower() and "the village" not in r.lower(),
          "the survey footer shows the renamed village, not 'the village'",
          r[-200:])
    r = dpl("rename the den to Nursery Nook")
    check("renamed" in r.lower() and "nursery nook" in r.lower(),
          "'rename the den to X' renames it (public)", r[:90])
    r = dpl("go to Nursery Nook")
    check("nursery nook" in r.lower(),
          "'go to <the den's new name>' resolves", r[:80])
    dpl("leave")

    # --- den countdown: the den view shows how long each little one has before
    #     it grows up and heads to the wild (how long you've got to house it) ---
    import copy as _copy, time as _time
    tff_engine.STATE_FILE = pathlib.Path(save)
    _dst = tff_engine.load_state()
    _src = next((c for _rm in _dst["rooms"] for c in _rm.get("creatures", [])),
                None) or (_dst.get("village") or [None])[0]
    if _src is not None:
        _soon = _copy.deepcopy(_src)
        _soon["id"] = "dc_soon"
        _soon["name"] = "Sproutling"
        _soon["den_role"] = "young"
        _soon["mature_at"] = _time.time() + 2 * 24 * 3600   # ~2 days off, stable
        _dst.setdefault("den", []).append(_soon)
        tff_engine.save_state(_dst)
        r = dpl("go to the den")
        check("sproutling" in r.lower() and "to give them a room" in r.lower(),
              "the den view shows how long each little one has to be housed",
              r[:200])
        dpl("leave")

    # --- the two vocabulary questions, and why they must stay different -----
    # known_verbs answers "is this emote an ACTION?" for park mode, so it has
    # to stay narrow: a feeling is not a failed move, and a word that only ever
    # turns up mid-sentence must never make '*everyone gathers*' run something.
    # known_command_starts answers the wider "could this line be a command?"
    # for a caller holding a line the player already MARKED as one (hearthkin's
    # '> '). Both read the editable files rather than lists of their own, so a
    # word a player adds to answers.txt / paging.txt / living.txt reaches the
    # right one of them without a code edit.
    _kv, _kc = tff_play.known_verbs(), tff_play.known_command_starts()
    check(_kv < _kc, "known_command_starts is strictly wider than known_verbs")
    for _w in ("let", "yes", "no", "more"):
        check(_w in _kc,
              f"a kin can answer / let-live with '{_w}' on a marked line")
    # Walkthrough steering, from session_words.txt. 'cancel' is the one that
    # matters most: without it a kin that started making an animal on a marked
    # line had no way out of the question at all.
    for _w in ("you", "cancel", "back", "review", "skip"):
        check(_w in _kc, f"a kin can steer a walkthrough with '{_w}'")
    # known_targets is the other half of what a kin's park mode asks the game:
    # the names a move could be ABOUT, used to spot an action-emote whose verb
    # isn't known yet. It listed rooms, creatures and species -- but only the
    # built-in words 'village' and 'den', so a park that had RENAMED either
    # (which the park itself then prints everywhere) had a real place its kins
    # couldn't be seen naming. Areas are proper nouns the same way.
    _tg = tff_play.known_targets(save)
    _st_tg = tff_engine.load_state()
    for _label, _nm in (("the village", tff_play._village_name(_st_tg)),
                        ("the den", tff_play._den_name(_st_tg))):
        check((_nm or "").lower() in _tg,
              f"whatever this park calls {_label} is a name a kin can be seen "
              f"using ({_nm!r})")

    # Making something. 'make' is handled BEFORE the verb parse, so it was in
    # no list of verbs -- and a caller filtering a kin's marked line on those
    # lists dropped every making command in silence. A kin, told in its own
    # park instructions it could say '> make a new animal', sent
    # '> make room roost' and got nothing back.
    for _w in ("make", "create", "invent"):
        check(_w in _kc,
              f"a kin can start making something with '{_w}' on a marked line")

    # The narrow list must NOT gain these. 'everyone' and 'live' are the ones
    # that bite: they lead perfectly ordinary emotes.
    for _w in ("everyone", "sure", "right", "continue", "live", "can"):
        check(_w not in _kv,
              f"'{_w}' stays OUT of the emote router (a feeling is not a move)")
    # File-driven, not a list in code: a trigger a player adds contributes its
    # own lead word, and a middle word never becomes one.
    check("let" in tff_play._living_lead_words()
          and "live" not in tff_play._living_lead_words(),
          "let-live leads come from living.txt, minus the joining words")

    # --- the way OUT of a walkthrough is the player's word too --------------
    # These were the one walkthrough word list still in code, next to cancel /
    # back / review which all live in session_words.txt. Whole-line match only:
    # a description can legitimately start with 'look', and a first-word match
    # ate exactly that once ('look' became a room's NAME).
    check("look" in tff_play._session_words("leave"),
          "the walkthrough's leave words come from session_words.txt")
    check(tff_play._breaks_out_of_walkthrough("Look.")
          and not tff_play._breaks_out_of_walkthrough("look at those ears"),
          "a bare 'look' leaves; a description starting 'look' does not")

    # --- reset keeps a copy of the park it wiped ---------------------------
    # Reset is the ONE command here that can't be undone by playing on. The
    # whole game promises nothing is lost by not being perfect, and a wipe with
    # no copy breaks that promise in the place it would hurt most. It is also
    # reachable by a kin in a single line ('reset confirm'), and on a shared
    # park the creatures it takes aren't its own.
    _rd = pathlib.Path(tempfile.mkdtemp(prefix="tff_reset_smoke_"))
    _rs = str(_rd / "rp.json")
    tff_play.command(_rs, "dig 20", who="R")
    tff_play.command(_rs, "build indoor", who="R")
    _before = pathlib.Path(_rs).read_text(encoding="utf-8")
    _rr = tff_play.command(_rs, "reset confirm", who="R")
    _baks = sorted(_rd.glob("rp.json.before-reset-*.bak"))
    check(bool(_baks), "reset keeps a copy of the park it wiped", _rr[:90])
    if _baks:
        check(_baks[0].read_text(encoding="utf-8") == _before,
              "...the copy is the park exactly as it stood")
        check(_baks[0].name in _rr,
              "...and the reply says where the copy is", _rr[:120])
    # Asking without confirming must still change nothing at all.
    _rs2 = str(_rd / "rp2.json")
    tff_play.command(_rs2, "dig 20", who="R")
    _b2 = pathlib.Path(_rs2).read_text(encoding="utf-8")
    tff_play.command(_rs2, "reset", who="R")
    check(pathlib.Path(_rs2).read_text(encoding="utf-8") == _b2
          and not list(_rd.glob("rp2.json.before-reset-*.bak")),
          "an unconfirmed reset wipes nothing and makes no copy")

    # --- a bulk reply is never a wall of names -----------------------------
    # 'move all elders to the village' on the real park answered with two
    # hundred names in one sentence -- 1.9 KB in the transcript, one breath in
    # NVDA. Every other bulk reply already caps and tallies (_cap_and_tally);
    # the group-move summary was the one that missed it.
    _wd = pathlib.Path(tempfile.mkdtemp(prefix="tff_wall_smoke_"))
    _ws = str(_wd / "wp.json")
    for _ in range(6):                  # digging is random; keep at it
        tff_play.command(_ws, "dig 60", who="W")
        if "built" in tff_play.command(_ws, "build indoor", who="W").lower():
            break
    tff_play.command(_ws, "adopt cat", who="W")
    _wst = tff_play._load(_ws)
    _wroom = _wst["rooms"][0]
    _wseed = dict(_wroom["creatures"][0])
    _wroom["slot_count"] = max(_wroom.get("slot_count", 0), 80)
    for _i in range(60):
        _wc = dict(_wseed)
        _wc["id"] = "wall_%d" % _i
        _wc["name"] = "Wallcat"          # all sharing one name, on purpose
        _wroom["creatures"].append(_wc)
    tff_play._save(_wst)
    r = tff_play.command(_ws, "move everyone to the village", who="W")
    check(len(r) < 400 and "more creature" in r.lower(),
          "a 60-creature move names a few and tallies the rest, not a wall",
          r[:200])

    # --- tidy names tells the truth about what it couldn't do --------------
    # A species' name pool runs dry in a big park, so _fresh_name_for gives up
    # rather than hand out a fresh collision. The report still announced every
    # group as sorted ("31 were called Wilbur -- the rest have their own now")
    # while renaming six, which sent the player round the same command again.
    # Swapped on tff_play_NAME, not on tff_play. `tidy_names` lives in
    # tff_play_name now and looks _fresh_name_for up in its OWN globals, so
    # patching the copy that arrived in tff_play by star-import changes
    # nothing -- the code walks through a different door. This smoke went
    # green-while-testing-nothing for exactly one commit that way, on
    # 2026-08-26, and only failed because the untouched real function then
    # succeeded where the stub was supposed to give up. Same shape as the
    # tff_play_turn save_state bug. dev/buckets_smoke.py now checks that a
    # smoke swaps a function where it LIVES.
    import tff_play_name
    _orig_fresh = tff_play_name._fresh_name_for
    _budget = {"left": 3}

    def _stingy(state, cat, taken, *a, **k):
        if _budget["left"] <= 0:
            return None
        _budget["left"] -= 1
        return _orig_fresh(state, cat, taken, *a, **k)

    try:
        tff_play_name._fresh_name_for = _stingy
        r = tff_play.command(_ws, "tidy names", who="W")
        check("have their own now" not in r.lower()
              and "still sharing" in r.lower(),
              "a part-finished tidy says who's still sharing, doesn't claim "
              "the group is sorted", r[:200])
        # Nothing free at all: don't fall through to "nothing to tidy".
        tff_play_name._fresh_name_for = lambda *a, **k: None
        r = tff_play.command(_ws, "tidy names", who="W")
        check("run out" in r.lower() and "nothing to tidy" not in r.lower(),
              "a tidy with no spare names says so, not 'nothing to tidy'",
              r[:200])
    finally:
        tff_play_name._fresh_name_for = _orig_fresh

    # --- and it has to come back before the console gives up ---------------
    # tff_client waits 20 seconds for a reply. On the real 2,273-creature park
    # 'tidy names' took 38, so the work landed and the player was told the park
    # couldn't be reached -- twice, with no way to tell it had actually run.
    # A bulk command that can't answer in time is a broken command.
    _td = pathlib.Path(tempfile.mkdtemp(prefix="tff_tidytime_smoke_"))
    _ts = str(_td / "tp.json")
    for _ in range(6):
        tff_play.command(_ts, "dig 60", who="T")
        if "built" in tff_play.command(_ts, "build indoor", who="T").lower():
            break
    tff_play.command(_ts, "adopt cat", who="T")
    _tst = tff_play._load(_ts)
    _troom = _tst["rooms"][0]
    _tseed = dict(_troom["creatures"][0])
    _troom["slot_count"] = 1200
    for _i in range(900):
        _tc = dict(_tseed)
        _tc["id"] = "crowd_%d" % _i
        _tc["name"] = "Crowdcat%d" % (_i % 8)   # 8 names over 900 creatures
        _troom["creatures"].append(_tc)
    tff_play._save(_tst)
    _t0 = time.time()
    r = tff_play.command(_ts, "tidy names", who="T")
    _elapsed = time.time() - _t0
    # 15s, not 8. The console gives up at 20, and "well inside that" is the
    # property worth guarding: you type it and you are not abandoned.
    #
    # 8 measured the weather. All on the same 900 creatures, one afternoon
    # (2026-08-22): 7.3s, then 5.7s after tidy_names stopped guessing at names,
    # then an hour later 10.1s on unchanged code and 9.5s with that day's work
    # on top. The machine drifted further than any change did, so a limit that
    # tight reported how busy the computer was as a code failure -- and it did
    # it while the code was getting FASTER, which is the worst way for a guard
    # to be wrong.
    #
    # What this gives up: it will no longer notice a change that costs two
    # seconds here. What it still catches is a blow-up, which is the failure
    # that has actually happened -- the couple-keyed bonding timers cost 1.2s
    # per COMMAND on a real park, and at this scale would be minutes, not
    # seconds. The number is printed either way, so a drift is readable even
    # when it passes.
    print(f"         ('tidy names' over 900 took {_elapsed:.1f}s)")
    check(_elapsed < 15.0,
          "'tidy names' over 900 creatures answers well inside the console's "
          "20s wait", "took %.1fs" % _elapsed)
    # The cat pool genuinely can't yield 400 unique names, so some sharing is
    # left over -- the invariant is that the number the reply OWNS UP to is the
    # number actually still shared. That's the check the old report failed.
    _tst = tff_play._load(_ts)
    _tnames = [tff_play._name_key(c.get("name"))
               for c in tff_engine.all_creatures(_tst)]
    _really_left = len(_tnames) - len(set(_tnames))
    _claimed = re.search(r"(\d+) are still sharing", r)
    _claimed = int(_claimed.group(1)) if _claimed else 0
    check(_claimed == _really_left,
          "...and the count it owns up to is the number really still sharing",
          "said %d, actually %d" % (_claimed, _really_left))

    # The shared common pool is meant to be topped up -- its own header invites
    # dropping the public-domain SSA baby-name list straight in, which is tens
    # of thousands of lines. The sweep has to gather the spare ones with the
    # CHEAP checks; running the one that re-reads park_words over every name in
    # a 63,000-line pool took two and a half minutes for the same answer.
    _oldF = list(tff_engine.NAMES_COMMON_F)
    _oldM = list(tff_engine.NAMES_COMMON_M)
    try:
        _big = ["Smokename%d" % _i for _i in range(40000)]
        tff_engine.NAMES_COMMON_F[:] = _big      # mutate the shelf, never rebind
        tff_engine.NAMES_COMMON_M[:] = _big
        _t0 = time.time()
        tff_play.command(_ts, "tidy names", who="T")
        _elapsed = time.time() - _t0
        check(_elapsed < 8.0,
              "...and stays quick when the shared pool is a 40,000-name list",
              "took %.1fs" % _elapsed)
        _tst = tff_play._load(_ts)
        _tn = [tff_play._name_key(c.get("name"))
               for c in tff_engine.all_creatures(_tst)]
        check(len(set(_tn)) == len(_tn),
              "...and with names to spare, everyone ends up with their own",
              "%d names, %d distinct" % (len(_tn), len(set(_tn))))
    finally:
        tff_engine.NAMES_COMMON_F[:] = _oldF
        tff_engine.NAMES_COMMON_M[:] = _oldM

    # --- you can ask where your own words live -----------------------------
    # Nearly every word the game answers to is a line in a text file the player
    # owns -- but there was no way to ASK where, so getting stuck meant finding
    # somebody who reads code. "those gotta be in a text file so i don't gotta
    # come back here every time i get stuck."
    r = do("words")
    check("park_words" in r and "don't know the word" not in r.lower(),
          "'words' says where your word files are", r[:90])
    check("actions.txt" in r,
          "...and names the one you'd reach for first", r[:120])
    check("i'll ask what it means" in r.lower(),
          "...and says you can just type a word and be asked, no file needed",
          r[:200])
    _short = len(r)
    r = do("words all")
    check("actions.txt" in r and len(r) > _short,
          "'words all' lists every one of them", r[:90])
    for _w in ("vocabulary", "wordlist"):
        check("park_words" in do(_w), "'%s' finds it too" % _w)

    # --- the other ways of asking where you are ----------------------------
    # 'where am I' worked; a bare 'where' -- the commonest way anyone asks --
    # dead-ended, along with 'location', 'whereabouts', 'what room is this'.
    # All from the play log.
    _wd2 = pathlib.Path(tempfile.mkdtemp(prefix="tff_where_smoke_"))
    _ws2 = str(_wd2 / "wp.json")
    for _ in range(6):
        tff_play.command(_ws2, "dig 60", who="W")
        if "built" in tff_play.command(_ws2, "build indoor", who="W").lower():
            break
    tff_play.command(_ws2, "adopt cat", who="W")
    tff_play.command(_ws2, "go to Indoor 1", who="W")
    for _q in ("where", "where now", "location", "whereabouts",
               "what room is this", "where am i"):
        r = tff_play.command(_ws2, _q, who="W")
        check("indoor 1" in r.lower() and "don't know the word" not in r.lower(),
              "'%s' answers with the room you're in" % _q, r[:90])

    # 'here' means somewhere, and only `look` knew it. 'breed here' answered
    # "there's no room called 'here'", which reads as a typo you could fix.
    r = tff_play.command(_ws2, "here", who="W")
    check("indoor 1" in r.lower(), "a bare 'here' shows the room you're in",
          r[:90])
    for _c in ("list here", "care here", "expand here by 2"):
        r = tff_play.command(_ws2, _c, who="W")
        check(bool(r.strip()) and "no room called" not in r.lower(),
              "'%s' knows where here is" % _c, r[:90])
    # ...and out in the park, 'here' isn't a typo -- it's just not anywhere yet.
    tff_play.command(_ws2, "leave", who="W")
    r = tff_play.command(_ws2, "breed here", who="W")
    check("no room called" not in r.lower() and "isn't anywhere yet" in r.lower(),
          "'here' out in the park says you're not anywhere, not 'no such room'",
          r[:110])
    tff_play.command(_ws2, "go to Indoor 1", who="W")

    # --- the village is a place you can tend -------------------------------
    # 'pet village' fuzzed onto three creatures called Trilla, Silane and
    # Prilla and asked which was meant. Both village paths set room="village"
    # and fell through to code that had never heard the word.
    _vst = tff_play._load(_ws2)
    _vst.setdefault("village", []).append(
        dict(_vst["rooms"][0]["creatures"][0], id="villager_1",
             name="Villagerkin"))
    tff_play._save(_vst)
    for _c in ("pet village", "care for the village"):
        r = tff_play.command(_ws2, _c, who="W")
        check("did you mean" not in r.lower() and "couldn't find" not in r.lower(),
              "'%s' tends the village instead of guessing a creature" % _c,
              r[:110])
    r = tff_play.command(_ws2, "refill the village", who="W")
    check("no care meters" in r.lower(),
          "...and a refill there says plainly that nothing runs down", r[:110])

    # --- a compass word is answered, not refused ---------------------------
    # This is a text adventure, so of course somebody types 'e'. Every compass
    # word used to dead-end, and 'east' was offered as a word to TEACH AS A
    # VERB -- the exact dormant-alias trap that has already bitten a real park.
    # The park has no compass and isn't getting one; a direction is read as
    # "I want to go somewhere" and answered with where you can actually go.
    _cd = pathlib.Path(tempfile.mkdtemp(prefix="tff_compass_smoke_"))
    _cs = str(_cd / "cp.json")
    for _ in range(6):
        tff_play.command(_cs, "dig 60", who="C")
        if "built" in tff_play.command(_cs, "build indoor", who="C").lower():
            break
    for _w in ("e", "east", "n", "up", "in", "go east", "go to the north"):
        r = tff_play.command(_cs, _w, who="C")
        check("don't know the word" not in r.lower()
              and "didn't catch a command" not in r.lower()
              and "no room called" not in r.lower(),
              "'%s' is answered, not refused" % _w, r[:110])
        check("indoor 1" in r.lower(),
              "...and says where you CAN go", r[:110])
    # A room really named after a direction must still win.
    tff_play.command(_cs, "rename Indoor 1 to North", who="C")
    r = tff_play.command(_cs, "go to North", who="C")
    check("north" in r.lower() and "no compass" not in r.lower(),
          "a room actually named North still beats the compass word", r[:110])

    # --- a park never grows behind your back -------------------------------
    # Auto-breeding defaulted to ON for a park nobody had told either way, and
    # the server heartbeat runs day and night. A real park reached 994 animals
    # in one room that way, over six days, while its keeper believed the whole
    # time that it "came turned off" -- and there was no command to ask, only
    # to set. Both halves of that are checked here.
    _ad = pathlib.Path(tempfile.mkdtemp(prefix="tff_autobreed_smoke_"))
    _as = str(_ad / "ap.json")
    r = tff_play.command(_as, "look", who="A")          # makes the park
    _ast = tff_play._load(_as)
    check(_ast.get("auto_breeding") is False,
          "a brand-new park says, in writing, that auto-breeding is off",
          repr(_ast.get("auto_breeding", "(absent)")))
    check(tff_engine.auto_breed_offline_catchup(_ast, 999999) == ([], []),
          "...and breeds nothing while it's off")
    _ast.pop("auto_breeding", None)
    check(tff_engine.auto_breed_offline_catchup(_ast, 999999) == ([], []),
          "...absent means off, not 'yes please'")

    r = tff_play.command(_as, "autobreed", who="A")
    check("off" in r.lower() and "on" not in r.lower().split("say")[0],
          "bare 'autobreed' ASKS instead of setting it", r[:120])
    tff_play.command(_as, "autobreed on", who="A")
    r = tff_play.command(_as, "autobreed", who="A")
    check("is on" in r.lower(), "...and says so once it's on", r[:120])
    _ast = tff_play._load(_as)
    check(_ast.get("auto_breeding") is True,
          "...without the asking having changed anything by accident")
    tff_play.command(_as, "autobreed off", who="A")
    r = tff_play.command(_as, "autobreed", who="A")
    check("is off" in r.lower(), "...and says so again once it's off", r[:120])

    # --- a crowded room is a glance, not a roll call -----------------------
    # "it makes NVDA read lots at once so it goes roar." Looking at a room read
    # out twelve residents in full -- name, age, care percentage, breeding
    # status each -- and looking at a room is the thing you do most. A small
    # room still names everyone (that's the warm part); a crowded one says who
    # lives here, how they are, and points at `list`.
    _gd = pathlib.Path(tempfile.mkdtemp(prefix="tff_glance_smoke_"))
    _gs = str(_gd / "gp.json")
    for _ in range(6):
        tff_play.command(_gs, "dig 60", who="G")
        if "built" in tff_play.command(_gs, "build indoor", who="G").lower():
            break
    tff_play.command(_gs, "adopt cat", who="G")
    _small = tff_play.command(_gs, "look Indoor 1", who="G")
    check(_small.count("\n  - ") == 2,
          "a small room still names everyone in it",
          "%d named" % _small.count("\n  - "))

    _gst = tff_play._load(_gs)
    _groom = _gst["rooms"][0]
    _gseed = dict(_groom["creatures"][0])
    _groom["slot_count"] = 400
    for _i in range(300):
        _gc = dict(_gseed)
        _gc["id"] = "glance_%d" % _i
        _gc["name"] = "Glancecat%d" % _i
        _groom["creatures"].append(_gc)
    tff_play._save(_gst)
    _big = tff_play.command(_gs, "look Indoor 1", who="G")
    check("Indoor 1" in _big and "\n  - " not in _big,
          "a 300-creature room doesn't roll-call a single resident",
          _big[:160])
    check(len(_big) < 400,
          "...and the whole room reads in a few short lines",
          "%d characters" % len(_big))
    check("302 cats live here" in _big,
          "...it says who lives there", _big[:160])
    check(_big.rstrip().splitlines()[-1].strip().startswith("Say 'list"),
          "...and the way to the full roll call comes LAST, where a screen "
          "reader reaches it after the description",
          _big.rstrip().splitlines()[-1][:80])
    # Care ebbing is expected and must never be read out as a tally of everyone
    # you've failed -- the game promises not to punish it.
    for _gc in _groom["creatures"]:
        _gc["affection"] = 0.05
    tff_play._save(_gst)
    _sad = tff_play.command(_gs, "look Indoor 1", who="G")
    check("302 could use" not in _sad and "301 could use" not in _sad,
          "a room that's drifted low isn't read out as a count of everyone "
          "you've failed", _sad[:200])
    # The roll call still exists, on request.
    _listed = tff_play.command(_gs, "list Indoor 1", who="G")
    check(_listed.count("\n  - ") > 5,
          "'list' is still the full roll call, a page at a time",
          "%d named" % _listed.count("\n  - "))

    # --- the ebbing number is never worded as how much YOU care ------------
    # It read "care 0%", which is a sentence about the keeper, not the animal.
    # The keeper read it exactly as written: "it says care is 0 percent for them,
    # but that's not true, I care about them a lot, I pet them and stuff."
    _gst = tff_play._load(_gs)
    for _gc in _gst["rooms"][0]["creatures"]:
        _gc["affection"] = 0.0
    tff_play._save(_gst)
    _listed = tff_play.command(_gs, "list Indoor 1", who="G")
    check("care 0%" not in _listed and "care 0 %" not in _listed,
          "someone who hasn't been fussed lately is never listed as "
          "'care 0%'", _listed[:200])
    check("due a cuddle" in _listed,
          "...it says what it actually is — they're due a cuddle",
          _listed[:200])
    # The paged list has to pass the ROOM through, or the mood word can't know
    # anyone has company and everybody reads as lonely. (Freshly adopted cats
    # genuinely know nobody yet -- pairing and friendships take time -- so this
    # gives them a partner first and checks the wording follows.)
    _gst = tff_play._load(_gs)
    _pair = _gst["rooms"][0]["creatures"][:2]
    for _gc in _pair:
        _gc["pair_id"] = "smoke_pair_1"
    tff_play._save(_gst)
    _listed = tff_play.command(_gs, "list Indoor 1", who="G")
    _first = [ln for ln in _listed.splitlines()
              if _pair[0].get("name", "?") in ln]
    check(_first and " lonely " not in _first[0],
          "someone listed beside their partner isn't called lonely",
          (_first or [""])[0][:120])

    # --- a look reads the park once and writes it once ---------------------
    # A plain 'look' wrote the whole save THREE times: once for the time that
    # passed on load, then twice more for the page marker -- one write to drop
    # the stale page, one to record the new one. On the keeper's 1.83 MB park that
    # was most of what looking cost. Counted rather than timed, so the check
    # says what it means and doesn't wobble with the machine.
    _kd = pathlib.Path(tempfile.mkdtemp(prefix="tff_look_smoke_"))
    _ks = str(_kd / "kp.json")
    for _ in range(6):
        tff_play.command(_ks, "dig 60", who="L")
        if "built" in tff_play.command(_ks, "build indoor", who="L").lower():
            break
    tff_play.command(_ks, "adopt cat", who="L")
    # Enough rooms that the overview pages -- paging is what opens the page
    # session, and the page session is what the extra writes were for.
    _kst = tff_play._load(_ks)
    _kseed = _kst["rooms"][0]
    for _i in range(20):
        _kr = dict(_kseed)
        _kr["id"] = "lookroom_%d" % _i
        _kr["name"] = "Lookroom %d" % _i
        # One resident each. Empty rooms collapse to a single footer line now
        # (dev/empty_rooms_smoke.py), so twenty EMPTY rooms are one line and
        # would page nothing -- and paging is the thing under test here.
        _kseedcat = next((c for c in _kseed.get("creatures", [])), None)
        if _kseedcat is not None:
            _kc = dict(_kseedcat)
            _kc["id"], _kc["name"] = "lookcat_%d" % _i, "Lookcat %d" % _i
            _kr["creatures"] = [_kc]
        else:
            _kr["creatures"] = []
        _kst["rooms"].append(_kr)
    tff_play._save(_kst)

    _writes = {"n": 0}
    _real_save = tff_engine.save_state

    def _counting_save(state):
        _writes["n"] += 1
        return _real_save(state)

    try:
        tff_engine.save_state = _counting_save
        tff_play.save_state = _counting_save
        r = tff_play.command(_ks, "look", who="L")
        check("showing 1-" in r, "the look-smoke park is big enough to page",
              r.splitlines()[0][:60])
        _writes["n"] = 0
        tff_play.command(_ks, "look", who="L")
        check(_writes["n"] == 1,
              "a 'look' writes the park once, not once per page marker",
              "wrote %d times" % _writes["n"])
    finally:
        tff_engine.save_state = _real_save
        tff_play.save_state = _real_save

    # ...and the room-level company index has to give the OLD walk's answer for
    # every resident, or 'lonely' quietly starts meaning something else.
    _kst = tff_play._load(_ks)
    _kroom = next((r for r in _kst["rooms"] if r.get("creatures")), None)
    if _kroom is None:
        check(False, "look-smoke park has a room with residents in it")
    else:
        _kidx = tff_engine.room_company_index(_kroom)
        _kbad = [c.get("name") for c in _kroom["creatures"]
                 if not (tff_engine.has_company(c, _kroom, _kidx)
                         == tff_engine.has_company(c, _kroom)
                         == bool(tff_engine.companions_present(c, _kroom)))]
        check(not _kbad,
              "company read off the room index matches the old creature walk",
              "disagreed on: %s" % (_kbad[:4],))

    # --- Ambient moments, and per-species closeness ----------------------
    #
    # Both of these are about the park saying what it already knows. The
    # ambient pool, its setting and its message all survived the old window's
    # retirement; the thing that FIRED them did not, so ambient.txt was loaded
    # and never spoken for months. Neither `_ambient_moment` nor
    # `_closeness_pool_for` exists at the commit before this block, so every
    # check here fails on the old code rather than quietly passing.
    print("\nAmbient moments and per-species closeness:")

    _known_ambient = set(tff_engine.AMBIENT_MOMENTS)
    check(bool(_known_ambient), "there are ambient lines loaded to say at all")

    def _ambient_tail(save):
        tff_play._AMBIENT_LAST_WINDOW.clear()
        reply = tff_play.command(save, "look")
        tail = reply.strip().splitlines()[-1].strip()
        return tail in _known_ambient, tail

    _spoke, _line = _ambient_tail(_ks)
    check(_spoke, "a look now ends with an ambient observation", _line)

    # ...and not on every single look, which is what would flood a screen
    # reader. One per ambient_interval_seconds, however often you look.
    _again = tff_play.command(_ks, "look").strip().splitlines()[-1].strip()
    check(bool(_again) and _again not in _known_ambient,
          "...but not on the very next look -- one per interval, not one per turn",
          _again)

    # The interval must be read from the SAVE, not from the module: every
    # _load re-syncs SETTINGS off the save, so setting it in memory measures
    # the default twice and proves nothing. This bit the hand-check first.
    def _set_ambient_interval(save, value):
        _s = tff_play._load(save)
        _s.setdefault("settings", {})["ambient_interval_seconds"] = value
        tff_play._save(_s)

    _set_ambient_interval(_ks, 0)
    _off, _oline = _ambient_tail(_ks)
    check(not _off, "the setting at 0 turns ambient off, as its help says", _oline)
    _set_ambient_interval(_ks, 1200)
    _back, _bline = _ambient_tail(_ks)
    check(_back, "...and putting the interval back turns it on again", _bline)

    # A species with an empty closeness.txt -- every shipped one -- keeps using
    # the park-wide pool, exactly as before this file existed.
    _sp_dir = tff_engine.TEXT_DIR / "species" / "cat"
    check((_sp_dir / "closeness.txt").exists(),
          "each species gets its own closeness.txt, created empty")
    _a = {"species": "cat", "name": "Pip"}
    _b = {"species": "cat", "name": "Bramble"}
    check(tff_play._closeness_pool_for(_a, _b) == tff_engine.CLOSENESS_LINES,
          "an empty species pool falls back to the park's closeness lines")

    (_sp_dir / "closeness.txt").write_text(
        "{name} wheeks, and {other} answers from across the room.\n",
        encoding="utf-8")
    tff_engine.load_text_assets()
    check("wheeks" in " ".join(tff_play._closeness_pool_for(_a, _b)),
          "...and words written for a species are used for that species")
    check(tff_play._closeness_pool_for(_a, {"species": "dog", "name": "Fen"})
          == tff_engine.CLOSENESS_LINES,
          "a mixed-species pair uses the park pool -- a fish can't wheek back")
    check(tff_play._closeness_pool_for({"species": "dog", "name": "Fen"},
                                       {"species": "dog", "name": "Ash"})
          == tff_engine.CLOSENESS_LINES,
          "...and another species is left entirely alone")
    check("Pip wheeks" in tff_play._closeness_line(_a, _b),
          "the names really do land in the species line")

    # --- fill-in words: whichever brackets you wrote -----------------------
    #
    # {name} and [name] are indistinguishable to a screen reader at most
    # punctuation levels, and two species' reaction pools were written with
    # square ones. The game printed them out literally, forever, with nothing
    # to say why. The accepted spellings now live in park_words/placeholders.txt
    # like every other word the player owns.
    print("\nFill-in words:")

    for wrote, why in (("[name]", "square brackets"),
                       ("<name>", "angle brackets"),
                       ("{name}", "curly brackets, as before")):
        got = tff_play._fill_pet_response(wrote + " sings a low note", "Vega")
        check(got.startswith("Vega "), "%s is filled in (%s)" % (wrote, why), got)

    # The rule is the WORD, never the bracket. A kin opens a reply with a
    # bracketed emote and a keeper writes stage directions; eating those would
    # be a worse bug than the one this fixes.
    for keep in ("[laughs] settles in beside you",
                 "a quiet one (a small one) dozes",
                 "[shivers] and curls up"):
        check(tff_play._fill_pet_response(keep, "Vega") == keep,
              "left alone: %r" % keep)

    check("{other}" in tff_vocab.normalize_placeholders("[other] shuffles over"),
          "the second creature in a closeness line works the same way")

    # Positive control: without the rule, the brackets reach the player. If this
    # reads False the checks above prove nothing, because everything would pass.
    _raw = "[name] sings a low note"
    check(_raw.format(name="Vega") == _raw,
          "positive control: untreated, the brackets really do print literally")

    # The file is the player's, seeded with the rest rather than on first read.
    _ph = tff_engine.TEXT_DIR / "park_words" / "placeholders.txt"
    check(_ph.exists(), "placeholders.txt is seeded like every other word file")
    _words = tff_vocab.placeholder_words(_ph.parent)
    check(_words.get("name") == "name" and _words.get("color2") == "color2",
          "...and it lists the fill-in words the game ships")
    check(tff_vocab.normalize_placeholders("[glow] there", {"glow": "name"})
          == "{name} there",
          "a word added to that file is honoured (translation works)")
    check(tff_vocab.normalize_placeholders("[name] there", {}) == "[name] there",
          "...and a word turned off in it is left alone")

    # --- what it takes to build a room you invented ------------------------
    #
    # The retired wxPython editor had a "Build recipe" box with a picker per
    # ingredient. It went with that window, and the typing walkthrough never
    # grew a replacement -- so every custom room type silently got the same
    # four materials, and `build_recipe` appeared NOWHERE in the text layer:
    # not at creation, not in the list of things `edit` can change. A real
    # park had four hand-made room types, all costing stick 4 / leaf 4 /
    # stone 3 / moss 2, none of it chosen.
    print("\nWhat it takes to build:")
    import json as _json

    _rp = pathlib.Path(tempfile.mkdtemp(prefix="tff_recipe_"))
    atexit.register(shutil.rmtree, _rp, ignore_errors=True)
    _rs = str(_rp / "park.json")

    def _R(text):
        return tff_play.command(_rs, text, who="Recipe")

    def _recipe(rid):
        try:
            return _json.load(open(tff_engine.ROOM_TYPES_DIR / (rid + ".json"),
                                   encoding="utf-8")).get("build_recipe")
        except Exception:
            return None

    _R("look")
    _R("make a room"); _R("Moss Hollow"); _R("cat"); _R("food, water")
    _typo = _R("moss 5, dewdrp 4")
    check("dewdrop" in _typo,
          "a typo'd material is caught with the real name suggested", _typo[:60])
    check("dewdrop" in _typo and _recipe("moss_hollow") is None,
          "...and nothing is written while it's still being asked")
    _bad = _R("unobtainium 3")
    check("unobtainium" in _bad,
          "a material that doesn't exist is refused by name", _bad[:60])
    _R("moss 5, dewdrop 4, pinecone 2")
    check(_recipe("moss_hollow") == {"moss": 5, "dewdrop": 4, "pinecone": 2},
          "the recipe you gave is what gets saved", str(_recipe("moss_hollow")))

    # The half that matters for rooms that already exist: changing it after.
    _R("edit moss hollow"); _R("recipe"); _R("dewdrop 9, 2 moss")
    check(_recipe("moss_hollow") == {"dewdrop": 9, "moss": 2},
          "it can be changed afterwards, so old rooms needn't be remade",
          str(_recipe("moss_hollow")))
    # The number may lead or follow -- '2 moss' above, 'dewdrop 9' beside it.
    check(_recipe("moss_hollow").get("moss") == 2,
          "...and the count is understood either side of the word")

    _R("edit moss hollow"); _R("name"); _R("Mossy Hollow")
    check(_recipe("moss_hollow") == {"dewdrop": 9, "moss": 2},
          "changing something else leaves the recipe alone")
    _R("done")

    _R("make a room"); _R("Star Nook"); _R("cat"); _R("food"); _R("skip")
    check(_recipe("star_nook") == {"stick": 4, "leaf": 4, "stone": 3, "moss": 2},
          "'skip' still gives the sensible default, as it always did")

    # Positive control: without the question the walkthrough is three long, and
    # every check above would pass against a room type nobody chose the cost of.
    check(len(tff_play._ROOM_QUESTIONS) == 4
          and tff_play._ROOM_QUESTIONS[-1][0] == "build_recipe",
          "the question is the LAST one -- inserting it would re-point sessions")

    print("\n" + "=" * 48)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s): {_failures}")
        return 1
    print("ALL CHECKS PASSED -- the AI can play by typing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
