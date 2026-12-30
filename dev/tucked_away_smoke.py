"""An egg is an egg: laid, waiting in its nest, and nobody yet.

The keeper, 29 Dec 2026, having given the birds an egg stage: "Eggs don't even
*have* a thing in tff. You can't pet an egg. We don't have a post-inside mom,
pre-ready for the world state where they can linger." It was right. "Pip - a
lonely egg hen bird" could be petted, bobbed her head, and be given a pebble.

A stage can be tucked away now: an egg, a cocoon, a seed. This plays it, by
typing, in a park of its own.

Run from project root:   python dev/tucked_away_smoke.py    Exit 0 = clean.
"""

import json
import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

import tff_engine as E                                 # noqa: E402
import tff_play as P                                   # noqa: E402

E.ensure_user_data_dir()
E.load_types()
E.load_text_assets()
SAVE = str(pathlib.Path(tempfile.mkdtemp()) / "park.json")
_failures = []


def check(cond, label, got=""):
    print(("  ok   " if cond else "  FAIL ") + label
          + ("" if cond else "\n       got: %r" % (str(got)[:600],)))
    if not cond:
        _failures.append(label)


def say(*lines):
    said = ""
    for line in lines:
        said = P.command(SAVE, line, who="Quill")
    return said


def park(change=None):
    """The save as it is, or changed by hand."""
    P.tff_play_turn.flush_park(SAVE)
    state = json.loads(pathlib.Path(SAVE).read_text(encoding="utf-8"))
    if change:
        change(state)
        pathlib.Path(SAVE).write_text(json.dumps(state), encoding="utf-8")
        P.tff_play_turn.forget_parks()
    return state


def later(hours, life=True):
    """That many hours of an animal's life go by, or of the clock's."""
    hours *= E.lifecycle_pace() if life else 1

    def back(state):
        state["last_tick"] = state.get("last_tick", time.time()) - hours * 3600
        for lot in state.get("expecting", []):
            lot["due_at"] -= hours * 3600
    park(back)


# ---- making one, by answering the questions
say("dig 900", "build aviary", "make a new critter")
for line in ("puddler / puddlers", "a small brown one", "you pick", "you pick",
             "you pick", "you pick", "girl, boy", "you pick"):
    said = say(line)
said = say("egg", "2 hours")
check("tucked away" in said and "egg" in said, "it asks if they're out in the world", said)
said = say("tucked away")
check("comes after the egg" in said, "and then neither babies nor mother arise", said)
said = say("chick", "1 hour")
check("tucked away" in said, "it asks for each stage", said)
said = say("out", "no", "no", "cocoon", "3 hours", "a cocoon", "duck",
           "for the rest of their life", "out", "yes")
check("egg for 2 hours (tucked away)" in said and "cocoon for 3 hours (tucked away)"
      in said and "duck (when they can have babies)" in said, "it says the life back",
      said)
say("aviary", "that's all", "I pet them", "nothing", "you pick", "3")
for _ in range(16):
    said = say("you pick")
    if "Done" in said:
        break
check("Done" in said, "it's made", said)
say("no")
stages = E.tff_stages.stages_of(E.SPECIES_DATA["puddler"]["spec"])
check([bool(s.get("tucked")) for s in stages] == [True, False, True, False],
      "and its file says which are tucked away", stages)
sent = E.SPECIES_DATA["puddler"]["spec"]
check(E.tff_stages.tidy(stages)[0].get("tucked") is True, "a tidy keeps it")

# ---- somebody you welcome is somebody you can meet
say("let puddlers live in aviary 1", "go to aviary 1")
said = say("adopt puddler")
two = park()["rooms"][0]["creatures"]
check(len(two) == 2 and {c["stage"] for c in two} == {"chick"},
      "adopting brings two you can meet, not two eggs", two)

# ---- laid
def pair(state):
    for c, sex, name in zip(state["rooms"][0]["creatures"], "FM", ("Mab", "Otis")):
        c.update(stage="duck", stage_seconds=0.0, sex=sex, name=name, pair_id="p1")
    state["expecting"] = [{
        "id": "x", "from_pair": "p1", "room_id": state["rooms"][0]["id"],
        "species": "puddler", "conceived_at": time.time(), "due_at": time.time() + 600,
        "no_room_warned": False, "babies": [
            {"id": "b%d" % i, "name": n, "species": "puddler", "sex": "F",
             "parent_ids": [c["id"] for c in state["rooms"][0]["creatures"]],
             "description": "Small."} for i, n in enumerate(("Pip", "Wren", "Fen"))]}]


park(pair)
said = say("expecting")
check("Mab and Otis" in said, "before that, she's expecting", said)
later(0.3, life=False)
said = say("look")
check("Something new" in said and "3 puddler eggs" in said, "laying them is news", said)
check(said.count("Something new") == 1 and "Tucked away: 3 puddler eggs" in said
      and "to go" in said, "and the room shows them", said)
check("Pip" not in said and "Mab" in said, "without giving their names away", said)
said = say("look")
check("Something new" not in said and "3 puddler eggs" in said, "it's told once", said)
check("No pairs" in say("expecting"), "she isn't expecting any more")
check(len(park()["rooms"][0]["creatures"]) == 2, "they take nobody's place")

# ---- you can't do things to an egg
before = json.dumps(park()["expecting"][0]["babies"])
for line in ("list eggs", "look at the eggs", "look puddler eggs"):
    said = say(line)
    check("Tucked away in Aviary 1: 3 puddler eggs" in said, "%r says where" % line, said)
for line in ("move the eggs to the village", "give pebble to pip", "rename pip to Bo",
             "pet pip", "look at pip", "breed the eggs"):
    said = say(line)
    check(json.dumps(park()["expecting"][0]["babies"]) == before and
          len(park()["expecting"]) == 1, "%r changes nothing" % line, said)
said = say("pet the eggs")
check("stay close" in said and "3 puddler eggs" in said, "but they can have company", said)
check(park()["expecting"][0]["company"] > 0, "and it's kept")

# ---- hatched
later(2.1)
said = say("look")
born = park()["rooms"][0]["creatures"][2:]
check(sorted(c["name"] for c in born) == ["Fen", "Pip", "Wren"] and "Pip" in said,
      "they hatch, and now they've names", said)
check({c["stage"] for c in born} == {"chick"} and all(
    c["affection"] > 0.5 for c in born), "as chicks, who've had company", born)
check(not park()["expecting"] and "Tucked away" not in say("look"), "the nest's empty")

# ---- a cocoon is still themselves
say("rename pip to Pippin")
later(1.05)
said = say("look")
state = park()
check(len(state["rooms"][0]["creatures"]) == 2 and len(state["expecting"]) == 3
      and "Pippin" in said and "in cocoons" in said, "three chicks go into cocoons", said)
said = say("look at pippin")
check("Pippin" in said and "cocoon" in said and "Aviary 1" in said, "you're told where Pippin is", said)
check("in a cocoon" in say("pet pippin") and "Pippin" in say("list cocoons"),
      "and can't pet a cocoon either")
later(3.05)
said = say("look")
state = park()
out = {c["name"]: c for c in state["rooms"][0]["creatures"]}
check("Pippin" in out and out["Pippin"]["stage"] == "duck" and out["Pippin"]["id"] == "b0"
      and not state["expecting"], "Pippin comes out as Pippin", out)
check("cocoon to duck" in said, "and it's news", said)

# ---- they can linger
def full(state):
    room = state["rooms"][0]
    room["slot_count"] = len(room["creatures"]) + 1
    state["expecting"] = [{"id": "y", "from_pair": "p1", "room_id": room["id"],
                           "species": "puddler", "tucked": "egg",
                           "due_at": time.time() - 60, "babies": [
                               {"id": "z%d" % i, "name": n, "species": "puddler", "sex": "M"}
                               for i, n in enumerate(("Bo", "Ash"))]}]


park(full)
said = say("look")
state = park()
check([len(l["babies"]) for l in state["expecting"]] == [1] and not state.get("den")
      and "waiting for somewhere to live" in said, "with room for one, one hatches and "
      "one waits", said)


def bigger(state):
    state["rooms"][0]["slot_count"] += 3


park(bigger)
say("look")
state = park()
check(not state["expecting"] and "Ash" in [c["name"] for c in state["rooms"][0][
    "creatures"]], "and hatches when there's room", state["expecting"])

# ---- twins share an egg
def twins(state):
    room = state["rooms"][0]
    room["creatures"] = room["creatures"][:2]
    room["slot_count"] = 4
    state["expecting"] = [{"id": "t", "from_pair": "p1", "room_id": room["id"],
                           "species": "puddler", "tucked": "egg",
                           "due_at": time.time() + 3600, "babies": [
                               dict(id=i, name=n, species="puddler", sex="F",
                                    parent_ids=["q"], **(
                                   {"twin_of": t} if t else {})) for i, n, t in (
                                   ("a", "Ada", ""), ("b", "Bea", ""), ("c", "Cat", "b"),
                                   ("d", "Dot", "b"))]}]


park(twins)
said = say("look")
check("2 puddler eggs" in said, "four of them, three being triplets, is two eggs", said)
later(1.1, life=False)
said = say("look")
state = park()
there = [c["name"] for c in state["rooms"][0]["creatures"]]
check("Ada" in there and not {"Bea", "Cat", "Dot"} & set(there) and len(
    state["expecting"][0]["babies"]) == 3 and "1 puddler egg" in said,
    "with room for two, one hatches, and the triplets wait together", (there, said))
park(bigger)
said = say("look")
check("Bea, Cat, and Dot are triplets" in said, "and it's said that they are", said)
said = say("look at bea")
check("same-birth siblings" in said and "Dot" in said and "sibling Ada" in said, "and again when you look at one", said)
check("Cat" in say("look at bea's twins") or "Cat" in say("list bea's twins"),
      "you can ask for them", say("list bea's twins"))

# ---- a long time away goes through it all in order
park(pair)
later(30)
said = say("look")
state = park()
check({c["stage"] for c in state["rooms"][0]["creatures"]} <= {"duck", "chick"}
      and all(l.get("tucked") for l in state["expecting"]), "thirty hours at once", said)

# ---- eggs somebody already had, as pets, before there was such a thing
def pets(state):
    state["expecting"] = []
    state["rooms"][0]["creatures"][0].update(stage="egg", stage_seconds=60.0)


park(pets)
said = say("look")
check(len(park()["expecting"]) == 1 and "Mab in an egg" in said,
      "an egg that was being petted goes into its nest, name and all", said)

# ---- how many can come at once is the animal's to say
said = say("edit puddler", "the most in one birth", "five", "done")
check(E.SPECIES_DATA["puddler"]["spec"].get("most_at_birth") == 5, "'five' is heard",
      said)
room = E.load_state()["rooms"][0]
for most, chance, sizes in ((5, 1.0, {5}), (2, 1.0, {2}), (None, 1.0, {2}), (5, 0.0, {1})):
    spec = E.SPECIES_DATA["puddler"]["spec"]
    spec.update(twin_chance=chance, min_babies=1, max_babies=1,
                affection_litter_bonus=0, condition_litter_bonus=0)
    spec.pop("most_at_birth", None)
    if most:
        spec["most_at_birth"] = most
    got = set()
    for _ in range(12):
        state = E.load_state()
        two = [dict(id=i, name=i, species="puddler", sex=s, stage="duck", stage_seconds=0,
                    pair_id="p1", affection=1.0) for i, s in (("m", "M"), ("f", "F"))]
        state["rooms"][0].update(creatures=two, meters={})
        state["last_breed_per_pair"] = {}
        what, lot = E.attempt_breed(state, state["rooms"][0]["id"])
        if what == "conceived":
            got.add(len(lot["babies"]))
    check(got == sizes, "the most is %s, with a chance of %g: %s" % (most, chance, sizes), got)
E.load_types()

# ---- changing one
said = say("edit puddler", "when they grow up", "chick", "tucked away")
check("tucked away" in said and "chick" in said, "it can be changed", said)
say("yes")
check(E.tff_stages.stages_of(E.SPECIES_DATA["puddler"]["spec"])[1].get("tucked"),
      "and it is")
say("done")

print()
print("%d FAILED" % len(_failures) if _failures else "ALL PASS")
sys.exit(1 if _failures else 0)
