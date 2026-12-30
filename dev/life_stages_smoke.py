"""An animal's stages of life are its own list, and changing the list is kind.

docs/design/life-stages.md, the keeper's design, 28 Dec 2026: "that way nothing
of a life stage gets coded in, you can have an arbitrary number, and it's just...
kind of a lifecycle loop." Every row of that page's table is a check here, along
with each way a life can end: stay, the wild, round again, somebody new.

Run from project root:   python dev/life_stages_smoke.py     Exit 0 = clean.
"""

import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()
import tff_engine as E                                 # noqa: E402
import tff_play as P                                   # noqa: E402
import tff_stages as S                                 # noqa: E402

_failures = []
HOUR = 3600.0


def check(cond, label, got=""):
    print(("  ok   " if cond else "  FAIL ") + label
          + ("" if cond else "  (got: %r)" % (got,)))
    if not cond:
        _failures.append(label)


save = _sandbox.save_path("stages.json")
P.command(save, "look")
E.SETTINGS["lifecycle_pace"] = 1.0


def stage(key, hours=0, babies=False, **more):
    return dict(key=key, name=key, seconds=hours * HOUR, babies=babies, **more)


def animal(*stages, gone=None):
    """A made-up animal with these stages."""
    E.SPECIES_DATA["flit"] = {"spec": {
        "id": "flit", "name": "flit", "name_plural": "flits",
        "stages": S.tidy(list(stages)), "stages_gone": gone or {}},
        "name_pool_f": ["Ash", "Bo", "Cy"], "name_pool_m": ["Dot", "Eb", "Fen"]}


def one(at=None, hours=0.0):
    c = E.new_creature("flit", "F", age_seconds=0.0)
    if at:
        c.update(stage=at, stage_seconds=hours * HOUR)
    return c


egg, wing = stage("egg", 1), stage("wing", 5, True)
old = stage("old", then="wild")

print("[the old three are where everybody starts]")
E.SPECIES_DATA["flit"] = {"spec": {"id": "flit", "breeding_age_seconds": 2 * HOUR,
                                  "elder_age_seconds": 10 * HOUR,
                                  "mother_dependency_seconds": HOUR}}
now = time.time()
for label, c, want in (
        ("still growing", dict(age_seconds=0, mature_at=now + HOUR), "baby"),
        ("grown, with no time to be grown by", dict(age_seconds=0), "adult"),
        ("grown a while ago", dict(age_seconds=5 * HOUR, mature_at=now - 9), "adult"),
        ("old", dict(age_seconds=11 * HOUR), "elder")):
    c["species"] = "flit"
    check(E.stage_of(c)["name"] == want, "somebody from before: %s" % label,
          E.stage_of(c)["name"])
growing = dict(species="flit", age_seconds=0, mature_at=now + HOUR)
check(abs(E.time_until_mature(growing) - HOUR) < 3, "...with as long to go as "
      "they had", E.time_until_mature(growing))
check("breeding_age_seconds" not in
      E.SPECIES_DATA["flit"]["spec"], "...and the old numbers are gone, so "
      "nothing can go by them")

print("[any number of them, in order, however long you're away]")
animal(egg, stage("grub", 2), stage("sleep", 3), wing, old)
c = one()
went, new = E.grow(c, 1.5 * HOUR)
check([s["name"] for s in went] == ["grub"] and not new, "an hour and a half on, "
      "an egg is a grub", went)
went, _ = E.grow(c, 6 * HOUR)
check([s["name"] for s in went] == ["sleep", "wing"], "and later everything in "
      "between was gone through", [s["name"] for s in went])
check(E.is_mature(c) and not E.is_elder(c), "a wing can have babies")
check(E.may_leave(c) is False, "...and isn't up for the wild")
E.grow(c, 50 * HOUR)
check(E.is_elder(c) and E.may_leave(c), "at the end of the list they are")

print("[changing the list never sends anybody backwards]")
c = one("grub", 0.5)
animal(egg, stage("grub", 2), stage("doze", 4), wing, old)
went, _ = E.grow(c, 1.6 * HOUR)
check(c["stage"] == "doze", "a stage added after where they are: they reach it",
      c["stage"])
c = one("wing", 1)
animal(stage("speck", 9), egg, stage("grub", 2), wing, old)
E.grow(c, 0.1)
check(c["stage"] == "wing", "one added before where they are: nothing happens")
check(one()["stage"] == "speck", "...only a baby starts there")
animal(egg, stage("wing", 0, True, then="stay"))
c = one("wing")
E.grow(c, 500 * HOUR)
check(c["stage"] == "wing" and not E.may_leave(c), "the last one can be for good")
animal(egg, stage("wing", 5, True), stage("grey", then="stay"))
went, _ = E.grow(c, 1 * HOUR)
check(c["stage"] == "wing", "one added after the last: not all at once")
E.grow(c, 4.5 * HOUR)
check(c["stage"] == "grey", "...they get there, counting from when it was added",
      c["stage"])
renamed = dict(wing, name="flapper")
animal(egg, renamed, old)
c = one("wing", 2)
check(E.stage_of(c)["name"] == "flapper" and c["stage_seconds"] == 2 * HOUR,
      "a renamed stage is the same stage")
animal(egg, old, gone={"grub": "wing", "wing": "old"})
c = one("grub", 1)
check(E.stage_of(c)["name"] == "old", "a stage taken away: on to the next, even "
      "when that has gone too", E.stage_of(c)["name"])
animal(egg, stage("grub", 1), stage("sleep", 1), wing, old)
c = one("grub", 40)
E.grow(c, 1.0)
check(c["stage"] == "sleep", "a length made shorter: on by one stage, not all of "
      "them", c["stage"])

print("[round again]")
animal(egg, wing, stage("still", 1, then="egg", same=True))
c = one()
c.update(name="Wren", bonds={"m": 0.8}, pair_id="p")
E.grow(c, 7.5 * HOUR)
check(c["stage"] == "egg" and c["name"] == "Wren" and c["bonds"] == {"m": 0.8},
      "the same one keeps their name and what they are to you", c)
check(not E.is_elder(one("still")), "...and isn't past having babies, with more "
      "to come")
t = time.time()
E.grow(c, 10 ** 9 * HOUR)
check(time.time() - t < 1, "a very long time away doesn't go round lap by lap")
state = E.new_state()
animal(egg, wing, stage("still", 1, then="egg", same=False))
c = one("still", 0.9)
mate = one("wing")
c.update(name="Wren", bonds={"m": 0.8}, pair_id="p", age_seconds=9 * HOUR)
mate.update(name="Lark", pair_id="p")
state["village"] = [c, mate]
news = E.grow_everybody(state, 0.2 * HOUR)
new = state["village"][0]
check(new["name"] != "Wren" and new["stage"] == "egg" and not new.get("bonds")
      and new["age_seconds"] == 0, "somebody new has their own name and nobody yet",
      new)
check([r["name"] for r in state["remembered"]] == ["Wren"]
      and mate["pair_id"] is None, "...the one before is remembered, and their "
      "mate is free")
said = " ".join(P._stage_lines(news))
check("Wren" in said and new["name"] in said, "...and it's told", said)
animal(stage("a"), stage("b", then="a", same=True))
c = one()
E.grow(c, 100.0)
check(True, "a loop with no time in it doesn't hang")

print("[their mother, and what each stage needs]")
animal(dict(egg, mother=True), wing, old)
check(E.needs_mother(one()) and not E.needs_mother(one("wing")),
      "a stage that needs her, and one that doesn't")
animal(dict(stage("egg", 4), mother=HOUR), wing, old)
check(E.needs_mother(one("egg", 0.5)) and not E.needs_mother(one("egg", 1.5)),
      "or only the first hour of it")
real = E.declared_needs
E.declared_needs = lambda sid: [
    {"key": "leaf", "label": "Leaf", "stage": "egg", "decay_seconds": 60,
     "verb_present": "Leaf"},
    {"key": "sun", "label": "Sun", "decay_seconds": 60, "verb_present": "Sun"}]
needs = lambda c: {n["key"] for n in E.needs_of(c)}
check({"leaf", "sun"} <= needs(one()) and "leaf" not in needs(one("wing"))
      and "sun" in needs(one("wing")), "a need can belong to one stage")
E.declared_needs = real
check(E._parse_needs_text(E.render_needs_text([{
    "key": "leaf", "label": "Leaf", "stage": "egg", "decay_seconds": 60,
    "verb_present": "Leaf"}]))[0].get("stage") == "egg", "...and is kept in the "
      "animal's file")


def go(*lines, who="M"):
    return [P.command(save, line, who=who) for line in lines][-1]


print("[made by answering small questions]")
go("invent a flutterby", *["you pick"] * 7)
said = go("caterpillar", "2 hours", "out", "no", "yes", "chrysalis", "a banana")
check("How long" in said, "an answer it can't read is asked again", said)
said = go("1 hour", "out", "no", "back")
check("babies" in said, "'back' goes back one question, not to the start", said)
said = go("no", "no", "flutterby", "3 hours", "out", "yes", "back to caterpillar",
          "somebody new")
check("caterpillar for 2 hours, then chrysalis for 1 hour, then flutterby for 3 "
      "hours (when they can have babies), then somebody new, starting as "
      "caterpillar" in said, "and it says the whole life back", said)
said = go("indoor", "that's all", "feed", "leaves", "munch", "6 hours")
check("caterpillar, chrysalis" in said, "a need is asked which stage it's for", said)
said = go("caterpillars", "that's all", *["you pick"] * 9, "none", "you pick",
          "you pick", "no")
spec = (E.SPECIES_DATA.get("flutterby") or {}).get("spec") or {}
check([s["key"] for s in spec.get("stages", [])]
      == ["caterpillar", "chrysalis", "flutterby"]
      and spec["stages"][-1]["then"] == "caterpillar"
      and spec["stages"][-1]["same"] is False, "the animal is made with them", said)

print("[what you type, and what it says back]")
state = P._load(save)
room = {"id": "r", "name": "Leafy", "type": "indoor", "slot_count": 9,
        "allowed_species": [], "meters": {}, "creatures": []}
state["rooms"] = [room]
for name, at in (("Ivy", "caterpillar"), ("Fern", "chrysalis"),
                 ("Moss", "flutterby")):
    c = E.new_creature("flutterby", "F", name=name, age_seconds=0.0)
    c["stage"] = at
    room["creatures"].append(c)
cat = E.new_creature("cat", "M", name="Tib", age_seconds=0.0)
room["creatures"].append(cat)
P._save(state)
said = go("look caterpillars")
check("Ivy" in said and "Fern" not in said and "Moss" not in said,
      "'look caterpillars'", said)
said = go("look babies")
check(all(n in said for n in ("Tib", "Ivy", "Fern")) and "Moss" not in said,
      "'look babies' is anybody still growing up", said)
said = go("look flutterbies")
check(all(n in said for n in ("Ivy", "Fern", "Moss")),
      "an animal's own name still means all of them, whatever a stage is called",
      said)
check("flutterby female flutterby" not in said and "caterpillar" in said,
      "nobody is a flutterby flutterby", said)
said = go("go to Leafy", "munch")
check("Ivy" in said and "Moss" not in said, "only the caterpillars are munched for",
      said)

print("[changed by answering small questions]")
go("edit cat stages", "add", "big kitten", "after baby", "5 hours", "out")
said = go("no")
check("mother" in said, "'no' answers the question, and doesn't end the edit", said)
said = go("no")
check("then big kitten for 5 hours, then adult" in said, "a stage is put where "
      "you say", said)
state = P._load(save)
tib = E.all_creatures(state)
next(c for c in tib if c["name"] == "Tib").update(stage="big_kitten",
                                                  stage_seconds=0.0)
P._save(state)
said = go("done", "look big kittens")
check("Tib" in said, "a name of two words can be typed", said)
said = go("edit cat stages", "remove big kitten")
check("adult stage now" in said, "taking one away says where they went", said)
said = go("done", "look adults")
check("Tib" in said, "...and there they are", said)
go("edit cat stages", "remove adult", "done")
state = P._load(save)
state["rooms"][0]["creatures"] = [E.new_creature("cat", s, age_seconds=0.0)
                                  for s in "FM"]
P._save(state)
said = go("go to Leafy", "breed")
check("No stage of their lives" in said, "no stage can have babies: `breed` says "
      "so", said)
said = go("look Leafy")
check("baby" in said and "too old" not in said, "...and nobody is called too old",
      said)

print("[what a fresh reader found, 28 Dec 2026]")
go("cancel", "cancel")


def lives(kind):
    return {s["name"]: s for s in S.stages_of(E.SPECIES_DATA[kind]["spec"])}


def edit(*lines, kind="rabbit"):
    said = go("edit %s stages" % kind, *lines)
    go("done")
    return said


edit("remove adult", kind="dog")
edit("add adult", "after baby", "5 hours", "yes", "no", kind="dog")
edit("remove elder", kind="dog")
spec = E.SPECIES_DATA["dog"]["spec"]
for was in ("adult", "elder"):
    c = dict(E.new_creature("dog", "F", age_seconds=0.0), stage=was)
    check(E.stage_of(c)["name"] == "adult", "taken away, put back and taken away "
          "again: somebody in '%s' still gets somewhere" % was)
E.SPECIES_DATA["dog"]["spec"]["stages_gone"] = {"x": "y", "y": "x"}
check(E.stage_of(dict(c, stage="x"))["name"], "even going round in circles stops")

edit("add ancient", "after elder", "2 hours", "out", "no", "ghost", "1 hour",
     "out", "no",
     "they leave for the wild", "4 hours")
now = lives("rabbit")
check(list(now) == ["baby", "adult", "elder", "ancient", "ghost"]
      and now["elder"]["seconds"] == 4 * HOUR, "two new ones after the last: the "
      "old last is still asked how long", now)
edit("add teen after baby", "3 hours", "out", "no", "no")
edit("add old teen", "after teen", "1 hour", "out", "no", "no")
said = edit("add big one", "after old teen", "1 hour", "out", "no", "no")
check(list(lives("rabbit"))[:5] == ["baby", "teen", "old teen", "big one", "adult"],
      "'add teen after baby', and 'old teen' isn't 'teen'", list(lives("rabbit")))
said = go("edit rabbit stages", "ghost", "what comes next", "go round again")
check("Back to which" in said, "'go round again' asks where", said)
go("baby", "somebody new", "done")
check(lives("rabbit")["ghost"]["same"] is False, "...and it's heard")
said = edit("remove ghost")
last = lives("rabbit")["ancient"]
check(last["then"] == "baby" and last["same"] is False, "taking the last one away "
      "keeps what came after it: somebody new", last)
edit("add ghost", "after ancient", "1 hour", "out", "no", "back to baby", "the same one")
last = lives("rabbit")["ghost"]
check(last["then"] == "baby" and last["same"] is True, "...and a new last one's "
      "own answer wins", last)

animal(egg, stage("wing", 2, True, then="egg", same=True))
check(S.tidy([stage("wing", 2, True, then="wing", same=True)])[-1]["then"]
      == "stay", "round to itself, the same one, is staying")
animal(egg, stage("wing", 0, True, then="wild"))
c = one("wing")
E.grow(c, 1.0)
ready = E.may_leave(c)
animal(egg, stage("wing", 100, True, then="wild"))
E.grow(c, 1.0)
check(ready and not E.may_leave(c), "a last stage made longer: not up for the "
      "wild yet")

for name in ("grey", "you pick", "sleepy :(", "three", "disabled"):
    said = go("edit hamster stages", "elder", "what it's called", name)
    check("What" in said and "elder" in lives("hamster"), "'%s' can't be a stage"
          % name, said)
    go("cancel")
edit("baby", "what it's called", "kitten", kind="hamster")
state = P._load(save)
state["rooms"][0]["creatures"] = [
    E.new_creature("bird", "F", name="Tib", age_seconds=0.0),
    E.new_creature("hamster", "F", name="Pip", age_seconds=0.0)]
P._save(state)
said = go("look kittens")
check("Pip" in said and "Tib" not in said, "a hamster's kittens are hamsters", said)

animal(stage("seed", 5), stage("stone", 5, then="stay"))
c = one()
check(not E.is_elder(c) and E.is_elder(one("stone")), "an animal that never has "
      "babies isn't old from birth")
said = P._describe_creature(c)
check("seed" in said and "breed" not in said, "...and isn't told when it can",
      P._describe_creature(c))

animal(egg, wing, old)
c = dict(one("egg", 0.5), dependent_on="x")
state = E.new_state()
state.update(village=[c, dict(species="flit", id="b", name="Bo", age_seconds=0,
                              mature_at=time.time() + HOUR)])
E.save_state(state)
was, away = json.dumps(E.load_state()["village"][0], sort_keys=True), \
    E.SPECIES_DATA.pop("flit")
E.save_state(state)
lost = E.load_state()
E.grow_everybody(lost, 0.1)
check(lost["village"][0]["stage"] == "egg"
      and lost["village"][0]["stage_seconds"] == 0.5 * HOUR
      and "stage" not in lost["village"][1] and "mature_at" in lost["village"][1],
      "an animal whose file can't be read keeps everybody's place", lost["village"])
born = E.baby_to_cat({"id": "n", "name": "New", "species": "flit", "sex": "F"})
E.SPECIES_DATA["flit"] = away
check(E.stage_of(born)["name"] == "egg", "one born meanwhile starts at the start",
      born)
check(E.stage_of(lost["village"][0])["name"] == "egg", "...and they're there when "
      "it comes back")

from tff_species_author import update_species          # noqa: E402
update_species("bird", {"growth_pace": "slow"})
kept = json.loads((E.SPECIES_DIR / "bird.json").read_text(encoding="utf-8"))
check(all("kind" not in s and "seconds" in s for s in kept["stages"]),
      "nothing worked out is written in the file", kept["stages"])

update_species("chicken", {"needs": [{"key": "warm", "label": "Warmth",
               "verb_present": "Warm", "decay_seconds": 60, "stage": "baby"}]})
go("make a new kind of chicken", "pullet", *["you pick"] * 7, "chick", "1 hour",
   "out", "no", "no", "hen", "for the rest of their life", "out", "yes",
   *["you pick"] * 15, "no")
made = {n["key"]: n for n in E.declared_needs("pullet")}
check("warmth" in made and not made["warmth"].get("stage"), "a need from another "
      "animal's stage is for all of them here", made)
said = edit("remove baby", kind="chicken")
check("warmth" in said and not E.declared_needs("chicken"), "a need that went with "
      "its stage is said", said)

print()
if _failures:
    print("FAILURES: %d" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS -- every animal's life is its own list.")
