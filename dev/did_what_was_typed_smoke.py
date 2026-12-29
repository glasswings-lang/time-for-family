"""Four moves that quietly did something else (found in the play record, 28 Dec 2026).

`adopt 4 fish` brought two, `adopt male cat` brought a pair, `beckon mini` (for
minny) beckoned the whole room, `cansel` became a moth's word for nectar, and
`move all elders to village` from among the cats emptied the pond.

Run from project root: python dev/did_what_was_typed_smoke.py
"""

import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
_sandbox.install()
import tff_engine as E
import tff_play as t

fails = []
SAVE = pathlib.Path(tempfile.mkdtemp()) / "park.json"


def check(ok, label, got=""):
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f" (got: {got!r})"))
    if not ok:
        fails.append(label)


def say(line):
    return t.command(str(SAVE), line, who="Moss")


def park():
    return json.loads(SAVE.read_text(encoding="utf-8"))


def living(room):
    return next(r for r in park()["rooms"] if r["name"] == room)["creatures"]


say("look")
st = E.new_state()
st["rooms"] = [
    {"id": "a", "name": "Cat House", "type": "indoor", "allowed_species": ["cat"],
     "slot_count": 14, "creatures": [], "meter_last_refilled": {},
     "meters": {"food": 1.0, "water": 1.0, "litter": 1.0}},
    {"id": "b", "name": "The Pool", "type": "aquatic", "allowed_species": ["fish"],
     "slot_count": 30, "creatures": [], "meter_last_refilled": {},
     "meters": {"food": 1.0, "water_quality": 1.0}}]
SAVE.write_text(json.dumps(st), encoding="utf-8")

say("go cat house")
say("adopt cat")
check(sorted(c["sex"] for c in living("Cat House")) == ["F", "M"], "adopt cat: still a pair")
say("adopt 5 male cats")
check([c["sex"] for c in living("Cat House")][2:] == ["M"] * 5, "adopt 5 male cats: five boys")
say("adopt female cat")
check([c["sex"] for c in living("Cat House")][7:] == ["F"], "adopt female cat: one girl")
r = say("adopt 40 cats")
check(len(living("Cat House")) == 8 and "40" in r, "more than there's room for: none come, and it says so", r)
say("go the pool")
say("adopt 4 fish")
check(sorted(c["sex"] for c in living("The Pool")) == ["F", "F", "M", "M"], "adopt 4 fish: two pairs")
say("adopt 3 fihs")
say("yes")
check(len(living("The Pool")) == 7, "a slip in the animal's name keeps the number", len(living("The Pool")))

say("go cat house")
who = living("Cat House")[0]["name"]
r = say("beckon qqqqq")
check(r.startswith("There's nobody called 'qqqqq'"), "a name nobody has: asks, does nothing", r)
r = say("beckon " + who)
check(r.startswith("Beckoned " + who + ". Coming when called: ") and "," not in r, "one name: just the one", r)
for line in ("beckon", "beckon all", "beckon the cats", "beckon them", "beckon everyone"):
    r = say(line)
    check("Beckoned" in r and "more" in r, line + ": everybody here", r)

st = park()
for room in st["rooms"]:
    for c in room["creatures"][:2]:
        c["age_seconds"] = 10 ** 9
        c["mature_at"] = 1.0
SAVE.write_text(json.dumps(st), encoding="utf-8")
before = len(living("The Pool"))
r = say("move all elders to village")
check(len(living("The Pool")) == before and len(living("Cat House")) == 6,
      "move all elders, among the cats: only the cats", r)
r = say("move all the fish to village")
check(len(living("The Pool")) == before and "The Pool" in r, "a group that's elsewhere: says where", r)
r = say("move all elders in the park to village")
check(len(living("The Pool")) == before - 2, "naming the park still reaches the whole park", r)

for slip in ("cansel", "cancle", "cancel"):
    say("edit cat needs")
    say("sunning")
    say("what you do")
    r = say(slip)
    check("All done editing" in r, slip + ": backs out", r)
check(any(n["verb_present"].lower() == "sun" for n in E.declared_needs("cat")), "and the word is unchanged")
say("edit cat needs")
say("sunning")
say("what you do")
r = say("candle")
check(r.startswith("For sunning, you candle them"), "control: 'candle' is a word, not a slip", r)

say("done")
say("cancel")

# --- things typed whole stay whole --------------------------------------
say("go cat house")
a, b = [c["name"] for c in living("Cat House")][:2]
r = say("rename %s to Road to Nowhere" % a)
check("Road to Nowhere" in [c["name"] for c in living("Cat House")], "a new name with 'to' in it", r)
r = say("rename Road to Nowhere to Salt and Pepper")
check("is now Salt and Pepper." in r, "an old name with 'to' in it", r)
r = say("call Salt and Pepper Quennell")
check("Salt and Pepper is now Quennell." in r, "call: the whole old name goes", r)
r = say("go the pool; pet")
check("You step into The Pool" in r and "In The Pool:" in r, "two moves on one line: both happen", r)
r = say("pet; zorpy")
check("I don't know how to do 'zorpy'" in r and "In The Pool" not in r, "control: a second half that isn't a move: nothing half-done", r)

say("make a new critter")
for _ in range(60):
    q = say("review") and t._species_question(t._get_species_session(str(SAVE), "Moss"), t._get_species_session(str(SAVE), "Moss")["step"])
    if "makes life a bit different" in q:
        break
    say("Zeep" if "called" in q and "What" in q and "it" in q and not t._get_species_session(str(SAVE), "Moss")["answers"] else
        "a moon pool" if "babies all together" in q else "nothing" if "besides a fuss" in q else "you pick")
r = say("wings that never fold, so they rest open")
check("another" in r, "one disability, then: is there another?", r)
r = say("a torn hindwing")
check("another" in r, "and again", r)
r = say("that's all")
check("How often" in r, "that's all: the next question", r)
made = t._get_species_session(str(SAVE), "Moss")["answers"]
check(made["disabilities"] == ["wings that never fold, so they rest open", "a torn hindwing"],
      "a comma doesn't cut one in two", made["disabilities"])
check(made.get("litter_label") == "moon pool", "a word for babies can be two words", made.get("litter_label"))
say("cancel")

# --- words that used to dead-end ----------------------------------------
say("go cat house")
for line, want in (("needs cat", "cats need looking after"), ("needs here", "Cat House"),
                   ("needs the pool", "The Pool"), ("need", "Cat House"),
                   ("babies here", "in Cat House"), ("expecting here", "No pairs"),
                   ("beck", "beckon"), ("pte", "'pet'"), ("meaters", "'meters'")):
    r = say(line)
    check(want in r and "to list" not in r, line, r)
    say("no")
r = say("train quennell")
check(r.startswith("Beckoned Quennell. Coming when called: "), "train one: names the lesson and how it's going", r)
r = say("train")
check(r.startswith("Beckoned ") and "," in r, "train: everybody here", r)
r = say("train qqqqq")
check("nobody called" in r, "train a name nobody has", r)
say("out")
r = say("dig 1000")
check("Dug 1000 times" in r, "dig 1000 digs a thousand", r)
check("Dug 1000 times" in r and "at once" not in r,
      "...and says nothing about a limit it didn't meet", r)
r = say("dig 1,200")
check("Dug 1200 times" in r, "a comma inside a number is still one number", r)
r = say("dig 20000")
check("Dug 10000 times" in r and "digs at once" in r,
      "past the park's own number, it stops there and says which setting", r)
say("change digs at once to 5")
r = say("dig 9")
check("Dug 5 times" in r, "the setting is the park's to change", r)
say("change digs at once to 0")
r = say("dig 12000")
check("Dug 12000 times" in r and "at once" not in r, "nought means no limit", r)

# --- a mate left behind, autobreed, and breeding one kind ----------------


def grown(name, sex, kind="cat", pair=None, parents=None, age=3600.0):
    c = E.new_creature(kind, sex, pair_id=pair, name=name, age_seconds=age)
    c.update(parent_pair_id=parents, mature_at=1.0)
    return c


def fresh(cats, fish=(), village=()):
    st = E.new_state()
    st["rooms"] = [
        {"id": "a", "name": "Cat House", "type": "indoor", "allowed_species":
         ["cat", "dog"], "slot_count": 40, "creatures": list(cats),
         "meter_last_refilled": {}, "meters": {"food": 1.0, "water": 1.0, "litter": 1.0}},
        {"id": "b", "name": "The Pool", "type": "aquatic", "allowed_species": ["fish"],
         "slot_count": 30, "creatures": list(fish), "meter_last_refilled": {},
         "meters": {"food": 1.0, "water_quality": 1.0}}]
    st["village"] = list(village)
    st["next_pair_num"] = 50
    SAVE.write_text(json.dumps(st), encoding="utf-8")


fresh([grown("Ann", "F", pair="p1"), grown("Bob", "M", pair="p1"), grown("Cal", "M")])
say("go cat house")
r = say("move Bob to village")
check("Left without their mate: Ann, in Cat House." in r, "moving one of a pair says who's left behind", r)
st = park()
E.progress_pairing(st, 5000.0)
by = {c["name"]: c.get("pair_id") for c in st["rooms"][0]["creatures"] + st["village"]}
check(by["Ann"] and by["Ann"] == by["Cal"] != "p1" and by["Bob"] is None,
      "...and she can find someone new", by)
fresh([grown("Ann", "F", pair="p1"), grown("Cal", "F")], village=[grown("Bob", "M", pair="p1")])
say("move Bob to Cat House")
st = park()
E.progress_pairing(st, 5000.0)
by = {c["name"]: c.get("pair_id") for c in st["rooms"][0]["creatures"]}
check(by == {"Ann": "p1", "Bob": "p1", "Cal": None}, "bringing the mate home first: still a pair", by)
fresh([grown("Ann", "F", pair="p1"), grown("Bob", "M", pair="p1")])
r = say("move everyone to village")
check("Moved Ann and Bob" in r and "Left without" not in r, "both go: nothing to say", r)

fresh([grown("Ann", "F")])
rooms = lambda: [x.get("auto_breeding") for x in park()["rooms"]]
say("out")
say("autobreed on")
say("go cat house")
r = say("autobreed off here")
check(rooms() == [False, None] and "'autobreed Cat House park'" in r, "one room off, and how to undo it", r)
r = say("autobreed park")
check(rooms() == [None, None] and "follows the park again" in r, "autobreed park, in the room: back with the rest", r)
say("autobreed on here")
r = say("autobreed park off")
check(rooms() == [True, None] and park()["auto_breeding"] is False and "whole park" in r,
      "autobreed park off: the whole park, and it says so", r)
say("out")
r = say("autobreed park")
check(rooms() == [True, None] and "autobreed Cat House park" in r, "out in the park: tells, changes nothing", r)
say("autobreed cat house park")
check(rooms() == [None, None], "naming the room from outside", rooms())

st = park()
st["rooms"][0]["name"] = "Cat House 3"
SAVE.write_text(json.dumps(st), encoding="utf-8")
say("autobreed cat house off")
check(rooms() == [False, None], "a room's name without its number, when there's only one", rooms())
r = say("autobreed all on")
check(rooms() == [False, None] and park()["auto_breeding"] is True and "whole park" in r,
      "autobreed all on: the whole park", r)

dogs = [grown("Rex", "M", "dog", "p3"), grown("Fay", "F", "dog", "p3")]
said = []
for _ in range(25):
    fresh([grown("Ann", "F", pair="p1"), grown("Bob", "M", pair="p1")] + dogs)
    say("go cat house")
    said.append(say("breed dogs"))
    st = park()
    born = {e["species"] for e in st.get("expecting", [])} | {
        c["species"] for c in st["rooms"][0]["creatures"][4:]}
    if born:
        break
check(born == {"dog"}, "breed dogs, beside cats: only the dogs", (born, said[-1]))
check("p3" in park()["last_breed_per_pair"], "and what breeding writes is really saved", park().get("last_breed_per_pair"))
fresh([grown("Ann", "F", pair="p1"), grown("Bob", "M", pair="p1"), grown("Rex", "M", "dog")])
say("go cat house")
r = say("breed fish")
check("None of all the fish are here" in r, "breed a kind that isn't here: says so", r)
r = say("breed dogs")
check("no breeding pairs" in r and not park().get("expecting"), "one dog beside a pair of cats: says so, breeds nobody", r)

# --- picking some of them out by what they are ---------------------------
def coloured(name, sex, colors, **more):
    return dict(grown(name, sex, **more), colors=colors)


def named(line):
    r = say(line)
    return sorted(n for n in ("Ann", "Bob", "Cal", "Dot", "Eve", "Fay", "Grey") if n + " " in r.split(":", 1)[-1]), r


fam = [coloured("Ann", "F", ["grey", "white"], pair="p1"), coloured("Bob", "M", ["black", "black"], pair="p1"),
       coloured("Cal", "M", ["grey", "black"], parents="p1"), coloured("Dot", "F", ["dawn grey", "cream"], parents="p1"),
       coloured("Eve", "F", ["white", "white"]), coloured("Grey", "M", ["ginger", "ginger"], age=10 ** 9)]
fam[4]["friends"] = [fam[0]["id"]]
fam[0]["friends"] = [fam[4]["id"]]
fam[3]["mature_at"] = 9e12
fresh(fam)
say("go cat house")
for line, want in (("look grey cats", ["Ann", "Cal", "Dot"]), ("look black boys", ["Bob", "Cal"]),
                   ("look grey and white cats", ["Ann"]), ("look dawn grey ones", ["Dot"]),
                   ("look ann's babies", ["Cal", "Dot"]), ("look anns kids", ["Cal", "Dot"]),
                   ("ann's daughters", ["Dot"]), ("look cal's sister", ["Dot"]),
                   ("look the mother of cal", ["Ann"]), ("look ann's mate", ["Bob"]),
                   ("look friends of ann", ["Eve"]), ("look kittens", ["Dot"])):
    got, r = named(line)
    check(got == want, line, (got, r))
r = say("look ann")
check("Grey and white." in r, "looking at one says what colours they are", r)
r = say("pet grey")
check(r.startswith("Grey "), "a colour on its own is somebody's name", r)
r = say("move ann's babies to village")
check({c["name"] for c in park()["village"]} == {"Cal", "Dot"}, "and moving them moves just them", r)

# Born with what they were given.
mum, dad = coloured("Ann", "F", ["grey", "grey"], pair="p1"), coloured("Bob", "M", ["grey", "grey"], pair="p1")
baby = {"id": "b1", "name": "Tiny", "species": "cat", "sex": "F", "parent_pair_id": "p1",
        "parent_ids": [mum["id"], dad["id"]], "colors": ["grey", "grey"], "disability": "three legs"}
fresh([mum, dad])
st = park()
st["expecting"] = [{"id": "e", "from_pair": "p1", "room_id": "a", "species": "cat", "babies": [baby],
                    "conceived_at": 1, "due_at": 1, "no_room_warned": False}]
SAVE.write_text(json.dumps(st), encoding="utf-8")
say("look")
born = next((c for c in living("Cat House") if c["name"] == "Tiny"), {})
check([born.get(k) for k in ("colors", "disability", "parent_ids")] ==
      [baby[k] for k in ("colors", "disability", "parent_ids")],
      "a baby keeps the colours, the disability and the parents she was given", born)

say("go cat house")
r = say("look Tiny")
check("Born with: three legs." in r, "looking at her says so, plainly", r)
got = [line for line in ("look disabled cats", "pet disabled cats") if "Tiny" in say(line) and "Ann" not in say(line)]
check(len(got) == 2, "disabled cats: just her", got)
check("born with three legs" in t._meet_line(born), "and it's said when she's born", t._meet_line(born))

print()
if fails:
    print(f"{len(fails)} FAILED")
    sys.exit(1)
print("ALL PASS")
