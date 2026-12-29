"""What five people reading the code found in what you can type. 28 Dec 2026.

The keeper: "have independent readers work out possible issues from the code
rather than simply relying on the tests." Every line here was played and did the
wrong thing first, usually while sounding as if it had done the right one.

Run from the project root:   python dev/readers_found_smoke.py
"""
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()
import tff_engine as E  # noqa: E402
import tff_play as P  # noqa: E402

_failures = []
save = _sandbox.save_path("found.json")
P.command(save, "look")


def fresh():
    P.tff_play_turn.forget_parks()
    E.STATE_FILE = pathlib.Path(save)
    st = E.new_state()

    def who(kind, name, sex="F"):
        c = E.new_creature(kind, sex)
        c.update(name=name, age_seconds=9 * 3600, mature_at=1)
        return c

    def room(name, *them, kind="indoor"):
        return {"id": name, "name": name, "type": kind, "slot_count": 20,
                "creatures": list(them), "allowed_species": [],
                "meters": {m["key"]: 1.0 for m in E.ROOM_TYPES[kind]["meters"]}}
    st.update(rooms=[
        room("Indoor 1", who("cat", "Otis", "M"), who("cat", "Penny"),
             who("dog", "Rex", "M"), who("cat", "Ty", "M")),
        room("Pond", kind="aquatic"), room("the pond garden", kind="outdoor"),
        room("Marlow's den", who("cat", "Marlow", "M"), who("cat", "Etheren"),
             who("cat", "Etherelle")),
        room("Indoor 2", who("dog", "Kit")), room("the new room")],
        village=[], last_tick=time.time())
    E.save_state(st)


def play(*lines, new=True):
    if new:
        fresh()
    return [P.command(save, line, who="Moss") for line in lines][-1]


def where():
    st = P._load(save)
    return {c["name"]: r["name"] for r in st["rooms"] for c in r["creatures"]}


def rooms():
    return [r["name"] for r in P._load(save)["rooms"]]


def love():
    return {c["name"]: c["affection"] for r in P._load(save)["rooms"]
            for c in r["creatures"] if c["affection"] > 0.55}


def check(ok, label, detail=""):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        print("        ", str(detail)[:400])
        _failures.append(label)


print("-- an answer, or something new --")
r = play("remove the pond garden", "yes")
check("the pond garden" not in rooms() and "Pond" in rooms(), "yes takes the room it asked about", r)
r = play("remove Pond", "go")
check("Pond" in rooms() and "Go where" in r, "'go' isn't a yes", r)
r = play("remove Pond", "Pond")
check("Pond" in rooms() and "Pond" in r, "nor is its name", r)
r = play("reset but don't confirm")
check(len(rooms()) == 6 and "reset confirm" in r, "'reset but don't confirm' doesn't", r)
r = play("move Otsi to Pond garden", "look at Otis")
check(where()["Otis"] == "Indoor 1" and "Otis - " in r, "looking at Otis doesn't move him", r)
r = play("rename Pennny to Bob", "yes")
check("Penny is now Bob" in r, "and yes still does it", r)
r = play("move Ether to indoor 2", "cuddle Etheren")
check(where()["Etheren"] == "Marlow's den", "nor does cuddling, by any word for it", r)
r = play("pet Ether", "all")
check({"Etheren", "Etherelle"} <= set(love()), "'all' is all of them", (r, love()))
r = play("move Rex to indoor", "Indoor 2")
check(where()["Rex"] == "Indoor 2", "'indoor' asks which, and hears", r)

print("-- names --")
r = play("remember Indoor 1 as the pen", "pet Penny")
check(list(love()) == ["Penny"], "the pen isn't in Penny", (r, love()))
play("remember Indoor 1 as the nest", "edit cat what they are",
     "It nestles in the nest.", "done")
check(E.SPECIES_DATA["cat"]["spec"]["description"] == "It nestles in the nest.",
      "what you write stays as you wrote it", E.SPECIES_DATA["cat"]["spec"]["description"])
play("forget the pen", new=False)
r = play("forget the nest", new=False)
check("Forgotten" in r and "haven't given" in play("nicknames", new=False),
      "a nickname can be forgotten", r)
r = play("put Marlow in Indoor 2")
check(where()["Marlow"] == "Indoor 2", "putting Marlow somewhere moves Marlow", r)
r = play("go to indoor 1", "pet Ty")
check(list(love()) == ["Ty"], "Ty is a name", (r, love()))
for new in ("Miss Ty", "My Love", "Zoë", "Anne-Marie", "Mr. Bean",
            "O\u2019Malley", "Dew, Queen of Moss"):
    r = play("rename Otis to " + new)
    check(new in where() and "%s - " % new in play("look at " + new, new=False),
          "'%s' is kept, and found" % new, (r, list(where())))
r = play("go to indoor 1", "pet him")
check(not love() and "him" in r, "'him' isn't in anybody's name", (r, love()))
r = play("rename Pond to New Animal House", "go to the new room")
check("New Animal House" in rooms() and "You step into the new room" in r,
      "a new room is a room, not the start of making one", r)

print("-- everybody named, and nobody else --")
r = play("move all the cats and dogs to indoor 2")
check(set(where().values()) == {"Indoor 2"}, "cats AND dogs", where())
r = play("move Otis and Fluffernutter to indoor 2")
check(where()["Otis"] == "Indoor 1" and "Fluffernutter" in r, "somebody not here is said", r)
r = play("go to Marlow's den", "pet 2 cats")
check(len(love()) == 2, "two cats are two of the ones here", (r, love()))
r = play("go to indoor 2", "care for everyone in indoor 1")
check(not love() and "not here with you" in r, "care is being there", r)
play("go to indoor 1", "pet")
check(all(E.bond_with(c, "Moss") > 0 for c in P._load(save)["rooms"][0]["creatures"]),
      "a plain pet gets you known")
r = play("go to indoor 1; cuddle Penny")
check(list(love()) == ["Penny"], "two things on a line, by any word", (r, love()))
r = play("go to indoor 1", "leave Otis alone")
check("Just say 'leave'" in r, "leaving him alone isn't leaving", r)
check(not P._load(save).get("time_paused") and "only thing I can pause" in play(
    "pause the music"), "nor is pausing the music pausing the park")
check("Dug 10 times" in play("dig ten"), "ten is ten")

print("-- words you teach --")
r = play("teach fuss = pet", "teach fuss = look", "teach fuss = pet", "fuss Otis")
check(list(love()) == ["Otis"], "taught back again, it takes", r)
r = play("teach boop = cat", "taught", new=False)
check("boop" in r, "an animal's word is on the list", r)
r = play("forget boop", new=False)
check("forgotten" in r and "boop" not in play("taught", new=False), "and can go", r)
r = play('teach "zorp" = pet', "teach visit with = pet", "teach whistle at = beckon",
         "go to indoor 1", "zorp Rex", "visit with Otis")
check(set(love()) == {"Rex", "Otis"}, "quotes, and two words", (r, love()))
r = play("whistle at Penny", new=False)
check("Beckoned Penny" in r, "and an animal's own word will do for a meaning", r)
play("forget whistle at", "forget visit with", "forget zorp", "forget fuss", new=False)

print("-- rooms --")
for _ in range(3):
    play("dig 400", new=_ == 0)
r = play("build indoor called Snug", "put bottle cap in Snug", "remove Snug", "yes", new=False)
check("Snug" not in rooms() and "put in it: bottle cap" in r, "what you kept there comes back", r)
r = play("build indoor called Pond", new=False)
check(rooms().count("Pond") == 1 and "already a room" in r, "two can't be called Pond", r)
r = play("expand all to 21", "expand Indoor 2 3", new=False)
check({x["name"]: x["slot_count"] for x in P._load(save)["rooms"]}["Indoor 2"] == 24,
      "all of them, and by three", r)
r = play("disable autobreed Pond", "autobreed on in Pond 3", new=False)
check("no room called 'pond 3'" in r.lower(), "there is no Pond 3", r)
play("Pond is in the cottages", "rename Pond to Puddle", new=False)
check("Puddle" in {x["name"] for x in P._load(save)["rooms"]
                   if P._area_map(P._load(save)).get(x["id"]) == "the cottages"},
      "a renamed room keeps its area")

print("-- making and changing --")
play("edit cat twins", "1%", "done")
check(E.SPECIES_DATA["cat"]["spec"]["twin_chance"] == 1 / 100, "1% is one in a hundred",
      E.SPECIES_DATA["cat"]["spec"]["twin_chance"])
play("edit cat twins", "0", "care word", "you pick", "done", new=False)
check(E.SPECIES_DATA["cat"]["spec"]["care_action_label"] == "Pet", "'you pick' picks")
r = play("edit cat", "the name of their kind", "dog", new=False)
check("already one" in r, "two kinds can't share a name", r)
play("done", "edit cat colours", "change black to onyx", "remove grey", "done", new=False)
check({"onyx"} <= set(E.SPECIES_DATA["cat"]["colors"]) and not
      {"black", "grey"} & set(E.SPECIES_DATA["cat"]["colors"]), "one change after another",
      E.SPECIES_DATA["cat"]["colors"])
r = play("make a new critter", "water dragon", "a kind of creature that glows", new=False)
check("colours" in r, "a dragon's name, and what it is, are answers", r)
r = play("night", "that's all", "quick", "that's all",
         "Ana for girls; Bo for boys", "back", "you pick", "review", new=False)
check("Colours: night" in r and "Bo" not in r and "Ana" not in r, "back forgets all of it", r)
play("cancel", "discard water dragon", new=False)
r = play("make a new room", "grotto", "cats and dragonflies", new=False)
check("dragonflies" in r and "Who should live there" in r, "an animal it doesn't know is said", r)
r = play("cats", "that's all", "water", "back", new=False)
check("look after" in r, "water is an answer, and back goes back", r)
play("cancel", "discard grotto", new=False)
r = play("change how fast life goes", new=False)
check(r.startswith("How fast life goes: right now"), "asked in English", r)

print()
if _failures:
    print("FAILED (%d)" % len(_failures))
    sys.exit(1)
print("readers_found_smoke: all good.")
