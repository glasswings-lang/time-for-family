"""Headless smoke test for Time for Family's game logic (the "brain").

Runs the game's rules with NO windows: loads content, starts a fresh park,
adopts creatures, saves/reloads, lets time pass, and breeds a pair — then
checks everything came out sane. It deliberately exercises the parts most
sensitive to a careless file-split: the shared content shelves (loaded
species, name pools) that both the brain and the screen read from.

Run from the project root:   python dev/headless_smoke.py

It NEVER touches your real save — save/load are redirected to a temp file.
Exit code 0 = all good; non-zero = something regressed.

This is the safety check to re-run after every modularization step.
"""

import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Species-neutral placeholders the name generator falls back to ONLY when a
# species' name pool is empty. Seeing one of these for a shipped species means
# the name pools went stale — the classic "cat names leaked onto X" bug.
PLACEHOLDERS = {
    "Newcomer", "Visitor", "Wanderer", "Stranger", "Friend",
    "Guest", "Drifter", "Pilgrim", "Traveler", "Sojourner",
    "Roamer", "Rambler", "Foundling", "Arrival", "Newbie",
}

SHIPPED_SPECIES = ["cat", "dog", "rabbit", "chicken", "fish"]

_failures = []


def check(cond, label):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}")
        _failures.append(label)


def load_game():
    """Import the engine as a normal module. This must succeed with NO
    wxPython involved -- that's the whole point of the engine split."""
    sys.path.insert(0, str(ROOT))
    # Never touch the real player's user_data -- see dev/_sandbox.py. Installed
    # here rather than at import time because the engine import IS the check
    # below; _sandbox imports tff_engine itself, so it has to come after the
    # path is set but its redirect still lands before any content loads.
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    import tff_engine
    if "wx" in sys.modules:
        print("  WARN  importing the engine pulled in wx (it shouldn't)")
    else:
        print("  PASS  engine imported with no wx loaded")
    return tff_engine


def main():
    print("Loading engine module: tff_engine.py")
    tff = load_game()

    # Mirror main()'s headless setup (no sounds, no wx.App).
    tff.ensure_user_data_dir()
    tff.load_types()
    tff.load_text_assets()

    # Redirect save/load to a throwaway file so the real state.json is safe.
    tmp = pathlib.Path(tempfile.gettempdir()) / "tff_headless_smoke_state.json"
    if tmp.exists():
        tmp.unlink()
    tff.STATE_FILE = tmp
    print(f"Save redirected to temp: {tmp}\n")

    # --- Content loaded ---
    print("Content loading:")
    for sp in SHIPPED_SPECIES:
        check(sp in tff.SPECIES_DATA, f"species '{sp}' is loaded")
    # Announcements now live in tff_announcements.py; the engine re-exports
    # them. Confirm the shared ANNOUNCEMENTS shelf filled and the formatter
    # resolves through it.
    check(bool(tff.ANNOUNCEMENTS), "announcements shelf is populated")
    check(tff.format_announcement("welcome_home") == "Welcome home.",
          "format_announcement resolves a template")

    # --- Name generator canary (the global-staleness target) ---
    # A placeholder only MEANS "the pools went stale" if it couldn't have come
    # from the shared pool honestly. It can now: the shared names include
    # Sojourner and Friend, both real given names, and drawing one at random was
    # reported as a stale-pool regression about once in a dozen runs. A flaky
    # canary is worse than none -- it teaches you to ignore it.
    legit = {n.strip() for n in (tff.NAMES_COMMON_F + tff.NAMES_COMMON_M)}
    placeholders = PLACEHOLDERS - legit
    print("\nName generators (cat-leak canary):")
    for sp in SHIPPED_SPECIES:
        for sex in ("F", "M"):
            name = tff.random_creature_name(sp, sex)
            ok = bool(name) and name not in placeholders
            check(ok, f"{sp}/{sex} -> real name ({name!r})")
        desc = tff.random_description(sp)
        check(isinstance(desc, str), f"{sp} description is a string")

    # A big room of one species must not run out of names. Every shipped
    # species has between 14 and 34 names of its own; Markov blending stretches
    # that to a few dozen more, and then it used to start repeating -- a real
    # park had eight creatures called Willover. The shared pool is the backstop,
    # and it only works if it's big enough to BE one.
    print("\nA roomful of one species all get their own name:")
    for sp in ("sprite", "cat"):
        taken, names = set(), []
        for _ in range(300):
            n = tff.random_creature_name(sp, "F", avoid=taken)
            taken.add(n.strip().lower())
            names.append(n)
        check(len(set(names)) == 300,
              f"300 {sp}s in a row, no two alike ({len(set(names))} distinct)")
        check(not (set(names) & placeholders),
              f"...and not one of them fell back to a placeholder")
        # ...and none of them is a word the parser is BUILT from. A short pool
        # of short names blends into short fragments, and one roll produced a
        # creature called "The" -- which in a game you play by typing is not
        # cosmetic: 'pet The' and 'move The to the nook' stop being readable.
        never = {n for n in names if n.lower() in tff._name_never()}
        check(not never, f"...and none is named after an article or a joining "
                         f"word ({sorted(never)[:3]})")

    # A species' OWN written names get used before anything is blended or
    # borrowed. In "markov" mode the blend used to win every time, so the names
    # a person actually wrote never appeared at all: 0 of 500 AI names were one
    # of the 108 in that species' file. Blending is meant to carry on AFTER the
    # written names, not instead of them.
    print("\nThe names a person wrote come first:")
    for sp in ("ai", "cat"):
        own = {n.strip().lower() for n in
               (tff.SPECIES_DATA.get(sp, {}).get("name_pool_f") or [])}
        if not own:
            continue
        taken, got = set(), []
        for _ in range(min(len(own), 12)):
            n = tff.random_creature_name(sp, "F", avoid=taken)
            taken.add(n.strip().lower())
            got.append(n.strip().lower())
        check(all(n in own for n in got),
              f"{sp}: the first {len(got)} names all come from its own file")

    # --- Affection-boosted litters (opt-in per species) ---
    print("\nAffection-boosted litters (pet-me-bigger-heaps):")
    plain = {"min_babies": 2, "max_babies": 4}                        # no flag
    boosted = {"min_babies": 2, "max_babies": 4, "affection_litter_bonus": 6}
    # A species WITHOUT the flag ignores affection entirely -- proves existing
    # critters are untouched.
    check(tff.adjusted_litter_range(plain, 0.0)
          == tff.adjusted_litter_range(plain, 1.0)
          == (2, 4),
          "no flag -> litter range unaffected by affection")
    lo0, hi0 = tff.adjusted_litter_range(boosted, 0.0)
    lo5, hi5 = tff.adjusted_litter_range(boosted, 0.5)
    lo1, hi1 = tff.adjusted_litter_range(boosted, 1.0)
    check(hi0 == 4, "flagged + unloved (affection 0) -> plain base max")
    check(hi0 < hi5 < hi1, "flagged -> biggest heap grows with affection")
    check(hi1 == 10, "flagged + fully loved -> base max + full bonus")
    check(lo1 >= lo0, "flagged -> smallest heap never shrinks with affection")

    # Sibling dial: good CONDITIONS (full care meters) -> more young; poor
    # conditions -> fewer, even for an adored pair.
    cond = {"min_babies": 2, "max_babies": 4, "condition_litter_bonus": 6}
    _, hi_poor = tff.adjusted_litter_range(cond, 1.0, 0.0)   # adored, neglected room
    _, hi_ok   = tff.adjusted_litter_range(cond, 1.0, 0.5)
    _, hi_good = tff.adjusted_litter_range(cond, 1.0, 1.0)   # adored AND thriving
    check(hi_poor == 4, "conditions flag + poor care -> plain base max")
    check(hi_poor < hi_ok < hi_good, "conditions flag -> heap grows with care level")
    check(hi_good == 10, "conditions flag + great care -> base max + full bonus")
    # Both dials stack: loved AND thriving is the biggest of all.
    both = {"min_babies": 2, "max_babies": 4,
            "affection_litter_bonus": 6, "condition_litter_bonus": 6}
    _, hi_both = tff.adjusted_litter_range(both, 1.0, 1.0)
    check(hi_both == 16, "both dials stack (base 4 + 6 love + 6 conditions)")

    # --- Fresh park ---
    print("\nFresh park:")
    state = tff.new_state()
    check(tff.state_is_fresh(state), "new_state() reports fresh")
    check(not state["rooms"], "new park has no rooms")
    check(not state["village"], "new park has no villagers")

    # --- Adopt ---
    print("\nAdopt a cat pair (seed_village_pair):")
    tff.seed_village_pair(state, "cat")
    villagers = list(state["village"])
    check(len(villagers) >= 2, f"village grew to {len(villagers)}")
    check(all(c.get("species") == "cat" for c in villagers),
          "all adopted are cats")
    check(all(c.get("name") and c["name"] not in PLACEHOLDERS for c in villagers),
          "adopted cats have real names")

    # --- Save / reload round trip ---
    print("\nSave + reload round trip:")
    tff.save_state(state)
    check(tmp.exists(), "state file written")
    reloaded = tff.load_state()
    check(len(reloaded["village"]) == len(villagers),
          "village count survives reload")

    # --- Time passing ---
    print("\nLet time pass (apply_elapsed_time):")
    before_ages = [tff.cat_age_seconds(c) for c in state["village"]]
    state["last_tick"] = time.time() - 3 * 3600  # pretend 3 hours elapsed
    tff.apply_elapsed_time(state)
    after_ages = [tff.cat_age_seconds(c) for c in state["village"]
                  if c in state["village"]]
    check(any(a > b for a, b in zip(after_ages, before_ages))
          or not after_ages,  # (empty only if everyone emigrated, unlikely)
          "creatures aged after elapsed time")

    # --- Village is a PURE sanctuary now: nothing breeds there ---
    print("\nVillage no longer breeds (auto_breed_village is a no-op):")
    for c in state["village"]:
        c["age_seconds"] = 30000.0  # ~8.3h: mature, not elder for cats
        c["mature_at"] = time.time() - 1
        c["affection"] = 1.0
    tff.SETTINGS["breed_success_chance"] = 1.0
    tff.SETTINGS["breed_min_care"] = 0.0
    den_before = len(state.get("den", []))
    village_before = len(state["village"])
    produced = []
    for _ in range(50):
        produced += tff.auto_breed_village(state)
    check(produced == []
          and len(state.get("den", [])) == den_before
          and len(state["village"]) == village_before,
          "the village produces no litters (a home, never a breeding pool)")

    # --- Manual breed mates EVERY ready pair in a room, not just one.
    # Regression: attempt_breed picked a single random ready pair, so a room
    # with several ready pairs only ever bred one per 'breed all' command. ---
    print("\nManual breed mates every ready pair in a room:")
    _exp_before = len(state.get("expecting", []))
    _two_pair_room = {
        "id": "twopairs", "name": "Two Pairs", "allowed_species": ["cat"],
        "slot_count": 8, "meters": {"food": 1.0, "water": 1.0, "clean": 1.0},
        "creatures": [
            {"id": "tf1", "name": "Ada", "species": "cat", "sex": "F",
             "pair_id": "tp1", "affection": 1.0},
            {"id": "tm1", "name": "Bo", "species": "cat", "sex": "M",
             "pair_id": "tp1", "affection": 1.0},
            {"id": "tf2", "name": "Cy", "species": "cat", "sex": "F",
             "pair_id": "tp2", "affection": 1.0},
            {"id": "tm2", "name": "Di", "species": "cat", "sex": "M",
             "pair_id": "tp2", "affection": 1.0},
        ],
    }
    state.setdefault("rooms", []).append(_two_pair_room)
    _results, _blocking, _nesting = tff.attempt_breed_all(state, "twopairs")
    _conceived = [r for r in _results if r[0] == "conceived"]
    check(_blocking is None and len(_conceived) == 2,
          "both ready pairs in a room breed on one 'breed all' (not just one)")
    _again, _blk_again, _nest_again = tff.attempt_breed_all(state, "twopairs")
    check(_blk_again == "all_resting" and not _again,
          "just-bred pairs rest -> an instant re-breed is blocked")
    # Isolate: drop this block's room + the expecting records it created so the
    # den/village checks below start from the same state they always have.
    del state.get("expecting", [])[_exp_before:]
    state["rooms"].remove(_two_pair_room)

    # --- A room litter with no space overflows to the DEN (process_expecting) ---
    print("\nRoom-litter overflow goes to the den (not the village):")
    now = time.time()
    village_pre = len(state["village"])
    # No rooms exist yet, so this litter has nowhere to land -> the den.
    baby = {"id": "ovf1", "name": "Denling", "species": "cat", "sex": "F"}
    state.setdefault("expecting", []).append({
        "due_at": now - 1, "room_id": None, "species": "cat",
        "from_pair": "pX", "babies": [baby],
    })
    births = tff.process_expecting(state, now=now)
    in_den = [c for c in state.get("den", []) if c.get("id") == "ovf1"]
    check(len(in_den) == 1 and in_den[0].get("den_role") == "young",
          "an overflow baby lands in the den, tagged as waiting young")
    check(all(c.get("id") != "ovf1" for c in state["village"])
          and len(state["village"]) == village_pre,
          "the overflow baby did NOT go to the village")
    check(any("Denling" in b.get("to_den", []) for b in births),
          "the birth record reports the baby went to the den")

    # --- Den: keep-cue while young, off to the wild once grown ---
    print("\nDen: a keep-cue while young, then off to the wild once grown:")
    denling = in_den[0]
    denling["mature_at"] = now + 10 * 3600  # a real childhood ahead
    res1 = tff.den_homecoming_pass(state, now=now)
    check(any(n == "Denling" for n, _ in res1.get("young_ready", [])),
          "keep-cue fires once when a youngster is waiting in the den")
    check(any(c.get("id") == "ovf1" for c in state.get("den", [])),
          "the youngster WAITS in the den while it's still growing up")
    res2 = tff.den_homecoming_pass(state, now=now)
    check(not res2.get("young_ready"),
          "the keep-cue fires only once (no nagging)")
    check(not res1.get("parents_home") and not res2.get("parents_home"),
          "parents are never in the den now (no family shuffle)")
    # Grow it up -> it heads off to live its own life.
    denling["mature_at"] = now - 1
    res3 = tff.den_homecoming_pass(state, now=now)
    check((bool(res3.get("young_to_wild")) or bool(res3.get("young_to_village")))
          and all(c.get("id") != "ovf1" for c in state.get("den", [])),
          "a grown youngster leaves the den (to the wild, or village if disabled)")

    # --- Room build + meter decay ---
    # (Regression guard: apply_elapsed_time decays room meters via
    # meter_decay_seconds_for. A park with no rooms never exercises that
    # path -- which is exactly how a stranded helper slipped through once.)
    print("\nBuild a room and age its meters (meter_decay_seconds_for):")
    inv = state.setdefault(
        "inventory",
        {"common": {}, "uncommon": {}, "objects": {}, "treasures": {}},
    )
    for nm in tff.ITEMS_COMMON:
        inv["common"][nm] = 999
    for nm in tff.ITEMS_UNCOMMON:
        inv["uncommon"][nm] = 999
    before_rooms = len(state["rooms"])
    tff.build_new_room(state, "indoor", "Test Indoor", add_starters=False)
    check(len(state["rooms"]) > before_rooms, "indoor room built from inventory")
    if len(state["rooms"]) > before_rooms:
        room = state["rooms"][-1]
        for k in room["meters"]:
            room["meters"][k] = 1.0
        check(bool(room["meters"]), "room has care meters")
        # An EMPTY room's meters hold: nothing is eating the food or clouding
        # the water. Meter draw follows the residents now, so this room -- built
        # deliberately with no starters -- is the case that proves it.
        state["last_tick"] = time.time() - 3 * 3600
        tff.apply_elapsed_time(state)
        check(all(v == 1.0 for v in room["meters"].values()),
              "an empty room's meters don't run down on their own")
        # Put someone in it and time starts costing something again.
        room["creatures"].append({
            "id": "meter-canary", "name": "Canary", "species": "cat", "sex": "F",
            "pair_id": None, "age_seconds": 10.0, "affection": 0.5})
        state["last_tick"] = time.time() - 3 * 3600
        tff.apply_elapsed_time(state)
        check(any(v < 1.0 for v in room["meters"].values()),
              "room meters decayed after time passed, with someone living there")

    # --- Player action cores (the de-tangled handles Phase 3 needs) ---
    print("\nPlayer action cores:")
    # The breeding canary above sent the village pair off to the den to
    # raise their litter, so seed a fresh villager to rename here.
    tff.add_villager(state, "cat", "F")
    v = state["village"][0]
    old = tff.rename_creature(state, v["id"], "Testname")
    check(old is not None and v["name"] == "Testname",
          "rename_creature renamed a villager")
    n0 = len(state["village"])
    nv = tff.add_villager(state, "cat", "F")
    check(nv is not None and len(state["village"]) == n0 + 1,
          "add_villager added a cat to the village")
    tff.set_auto_breeding(state, True)
    check(state.get("auto_breeding") is True,
          "set_auto_breeding wrote the save flag")
    tff.apply_settings(state, {"breed_min_care": 0.25})
    check(tff.SETTINGS.get("breed_min_care") == 0.25
          and state.get("settings", {}).get("breed_min_care") == 0.25,
          "apply_settings updated SETTINGS and the save")
    if state["rooms"]:
        rid = state["rooms"][-1]["id"]
        plan = tff.plan_room_retype(state, rid, new_name="Renamed Room")
        check(plan.get("status") == "ok" and plan.get("name_changed"),
              "plan_room_retype detects a rename")
        tff.apply_room_retype(state, rid, plan)
        check(state["rooms"][-1]["name"] == "Renamed Room",
              "apply_room_retype applied the rename")

    # --- Room-type delete guard ---
    print("\nRoom-type delete guard (room_type_delete_impact):")
    saved_species = dict(tff.SPECIES_DATA)
    try:
        tff.SPECIES_DATA["only_here"] = {
            "spec": {"name": "Onlyhere",
                     "compatible_room_types": ["testroom"]}}
        tff.SPECIES_DATA["also_else"] = {
            "spec": {"name": "Alsoelse",
                     "compatible_room_types": ["testroom", "indoor"]}}
        strand, also = tff.room_type_delete_impact("testroom")
        check("Onlyhere" in strand,
              "single-home species flagged as would-strand (delete refused)")
        check("Alsoelse" not in strand and "also_else" in also,
              "multi-home species is safe + marked for tidy-up, not stranded")
        strand2, also2 = tff.room_type_delete_impact("unreferenced_type")
        check(not strand2 and not also2,
              "deleting an unreferenced room type strands no one")
    finally:
        tff.SPECIES_DATA.clear()
        tff.SPECIES_DATA.update(saved_species)

    # --- Friendship: the bond that isn't breeding -------------------------
    # Creatures keep each other company. Before this, "lonely" meant nothing
    # but "the player hasn't petted this one recently", so an animal lying
    # beside its lifelong partner in a room full of its own family was
    # reported as lonely because the player went to sleep.
    print("\nFriendship and company:")
    st = {"rooms": [{"id": "r1", "name": "Test Room", "type": "indoor",
                     "slot_count": 20, "allowed_species": ["cat"],
                     "meters": {}, "meter_last_refilled": {}, "creatures": []}],
          "village": [], "den": [], "remembered": []}
    def _mk(i, **kw):
        c = {"id": f"c{i}", "name": f"Cat{i}", "species": "cat", "sex": "F",
             "affection": 0.0, "age_seconds": 9999, "pair_id": None,
             "parent_pair_id": None, "colors": [], "description": "x",
             "mature_at": 0}
        c.update(kw); return c
    room = st["rooms"][0]
    a, b = _mk(1, pair_id="p1"), _mk(2, pair_id="p1")      # partners
    sib1, sib2 = _mk(3, parent_pair_id="p9"), _mk(4, parent_pair_id="p9")
    solo = _mk(5)
    room["creatures"] = [a, b, sib1, sib2, solo]

    check(tff.has_company(a, room), "a partner in the room counts as company")
    check(tff.has_company(sib1, room), "a sibling in the room counts as company")
    check(not tff.has_company(solo, room),
          "a creature with nobody it knows is genuinely alone")
    check(any(c is b for c in tff.companions_present(a, room)),
          "companions_present names the actual partner")

    # Friendships form from time shared, for anyone -- no sex, maturity or
    # relatedness rule, unlike pairing.
    lone_a, lone_b = _mk(6), _mk(7)
    st2 = {"rooms": [dict(room, creatures=[lone_a, lone_b])], "village": [],
           "den": [], "remembered": []}
    need = tff.SETTINGS["friendship_formation_seconds"]
    for _ in range(40):
        tff.progress_friendships(st2, need)
        if tff.friends_of(lone_a):
            break
    check(tff.are_friends(lone_a, lone_b) and tff.are_friends(lone_b, lone_a),
          "two unrelated creatures sharing a room become friends, symmetrically")
    check(tff.has_company(lone_a, st2["rooms"][0]),
          "...and a friend then counts as company")

    # The cap holds, so nobody befriends a whole room.
    cap = tff.SETTINGS["max_friends"]
    many = [_mk(100 + i) for i in range(12)]
    st3 = {"rooms": [dict(room, creatures=many)], "village": [], "den": [],
           "remembered": []}
    for _ in range(200):
        tff.progress_friendships(st3, need)
    check(max(len(tff.friends_of(c)) for c in many) <= cap,
          f"no creature holds more than {cap} friends")

    # Settling never reverses: an already-settled creature stays settled, so
    # adding this to a live park can't put anyone back up for the wild.
    settled_alone = _mk(200, settled=True)
    st4 = {"rooms": [dict(room, creatures=[settled_alone])], "village": [],
           "den": [], "remembered": []}
    tff.life_stage_transitions_pass(st4)
    check(settled_alone.get("settled") is True,
          "a settled creature with no company stays settled (never un-settles)")

    # --- Summary ---
    print("\n" + "=" * 48)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s) regressed:")
        for f in _failures:
            print(f"  - {f}")
        return 1
    print("ALL CHECKS PASSED -- the brain runs clean with no windows.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
