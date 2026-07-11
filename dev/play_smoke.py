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
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    sys.path.insert(0, str(ROOT))
    import tff_play
    import tff_engine

    save = pathlib.Path(tempfile.gettempdir()) / "tff_play_smoke_state.json"
    if save.exists():
        save.unlink()
    save = str(save)

    # Learn into a throwaway vocabulary file, never the real player's one.
    aliases = pathlib.Path(tempfile.gettempdir()) / "tff_play_smoke_aliases.json"
    if aliases.exists():
        aliases.unlink()
    tff_play._ALIASES_PATH_OVERRIDE = aliases

    print("Playing a full loop via the text-adventure command parser:\n")

    def do(cmd):
        return tff_play.command(save, cmd)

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

    # Put a creature in the village (the sanctuary) so we can test moving one
    # into a room. Adoption no longer seeds the village, so seed it directly.
    st = tff_engine.load_state()
    tff_engine.seed_village_pair(st, "cat")
    tff_engine.save_state(st)
    villager = st["village"][0]["name"]

    r = do(f"move {villager} to Cozy Room")
    check(("moved" in r.lower() or "welcom" in r.lower())
          and "cozy room" in r.lower(),
          f"'move {villager} to Cozy Room'", r[:80])

    r = do("move Nobody to Cozy Room")
    check("couldn't find" in r.lower(),
          "'move Nobody to Cozy Room' -> not found", r[:80])

    r = do("care for Cozy Room")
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

    r = do("help")
    check("adopt" in r.lower() and "breed" in r.lower(),
          "'help' -> lists the commands", r[:80])

    r = do("flibbertigibbet the whatsit")
    check("don't know the word" in r.lower(),
          "nonsense verb -> offers to learn the word", r[:80])

    # --- the added gameplay verbs ---
    r = do(f"rename {villager} to Pebble")
    check("renamed" in r.lower() and "pebble" in r.lower(),
          "'rename <creature> to Pebble' -> renamed", r[:80])

    r = do("care for Pebble")
    # The single-creature care reaction names the creature and comes from the
    # editable pet-response pool (429a075) — it won't contain a literal
    # "affection", so assert the creature was found and pet, not a keyword.
    check("pebble" in r.lower() and "no room or creature" not in r.lower(),
          "'care for Pebble' -> pets one creature", r[:80])

    # --- bulk 'everyone' / 'all <category>' care + move ---
    # Pebble is a cat living in Cozy Room at this point.
    r = do("care for everyone")
    check("cared for everyone" in r.lower(),
          "'care for everyone' -> tends every in-room creature", r[:80])

    r = do("care for all cats")
    check("all the cats" in r.lower(),
          "'care for all cats' -> tends the whole species group", r[:80])

    r = do("care for everyone in Cozy Room")
    check("cozy room" in r.lower() and "no one" not in r.lower(),
          "'care for everyone in Cozy Room' -> room-scoped group care", r[:80])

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
    check("couldn't find" not in r.lower(),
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

    r = do("autobreed on")
    check("is on" in r.lower(), "'autobreed on' -> ON", r[:80])

    r = do("auto-breed off")
    check("is off" in r.lower(), "'auto-breed off' -> OFF", r[:80])

    r = do("reload")
    check("reloaded" in r.lower() and "species" in r.lower(),
          "'reload' -> re-reads definitions from disk", r[:80])

    r = do("reset")
    check("reset confirm" in r.lower(),
          "'reset' (no confirm) -> asks to confirm first", r[:80])

    r = do("look")
    check("park" in r.lower() and "village" in r.lower(),
          "'look' (whole park) -> full overview", r[:80])

    print("\n" + "=" * 48)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s): {_failures}")
        return 1
    print("ALL CHECKS PASSED -- the AI can play by typing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
