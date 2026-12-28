"""The park isn't lost, and what happens in it is told. 28 Dec 2026.

From five people reading the code instead of trusting the checks. Each of these
was shown happening first:

  * a blank park opens the newest good copy, says so, and good copies are never
    pushed out by empty ones;
  * a park another program has hold of is left alone;
  * typing the park's path with the other kind of slash loses nothing;
  * a pause holds everything, births and growing up included;
  * babies are announced, wherever and whenever they arrive;
  * solo, a park looked in on often still breeds.

Run from the project root:   python dev/park_is_kept_smoke.py
"""
import json
import os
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
import tff_server as S  # noqa: E402

_failures = []
HOUR = 3600


def check(ok, label, detail=""):
    print(("  ok   " if ok else "  FAIL ") + label)
    if not ok:
        print("        ", str(detail)[:500])
        _failures.append(label)


def cat(name, sex="F", **more):
    c = E.new_creature("cat", sex)
    c.update({"name": name, "age_seconds": 9 * HOUR, "affection": 0.9, **more})
    c["mature_at"] = more.get("mature_at", time.time() - 10)
    return c


def room(name, *who, slots=20, kind="indoor"):
    return {"id": name, "name": name, "type": kind, "slot_count": slots,
            "creatures": list(who), "allowed_species": ["cat"],
            "meters": {m["key"]: 1.0 for m in E.ROOM_TYPES[kind]["meters"]}}


def park(file, *rooms, **more):
    path = _sandbox.save_path(file)
    E.STATE_FILE = pathlib.Path(path)
    st = E.new_state()
    st.update(rooms=list(rooms), last_tick=time.time(), **more)
    E.save_state(st)
    return path, st


def on_disk(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


E.load_types()
E.load_text_assets()
P.command(_sandbox.save_path("warm.json"), "look")

print("-- a park that can't be read --")
for hosted in (False, True):
    path, _ = park("blank%d.json" % hosted, room("Den House", cat("Ana")))
    P.command(path, "look", who="M")
    P.maybe_auto_backup(path)
    copies = E.copies_of(path, E.AUTO_MARK)
    check(len(copies) == 1, "a good copy is beside it", copies)
    size = os.path.getsize(path)
    pathlib.Path(path).write_bytes(b"\0" * size)
    del P.FOR_THE_FEED[:]
    said = P.command(path, "look", who="M", hosted=hosted)
    told = " ".join(P.FOR_THE_FEED) if hosted else said
    check("Den House" in said, "blanked, it opens the copy instead", said)
    check("newest good copy, from" in told, "and says so", told)
    P.command(path, "dig 1", who="M", hosted=hosted)
    check(on_disk(path)["rooms"], "and the copy is the park now")
    said = P.command(path, "look", who="M", hosted=hosted)
    check("Den House" in said and "newest good copy" not in said + " ".join(
        P.FOR_THE_FEED[1:]), "said once", said)

path, _ = park("byte.json", room("Den House", cat("Zoe")))
P.maybe_auto_backup(path)
raw = pathlib.Path(path).read_bytes()
pathlib.Path(path).write_bytes(raw.replace(b"Zoe", b"Zo\xe9", 1))
check("Den House" in P.command(path, "look"), "one bad byte doesn't lock you out")

path, _ = park("empty.json")
E.save_state(dict(E.new_state(), rooms=[], village=[]))
check(P.maybe_auto_backup(path) == "" and pathlib.Path(path).exists(),
      "an empty park isn't worth a copy")

print("-- a park something else has hold of --")
path, _ = park("held.json", room("Den House", cat("Ana")))
real, tries = pathlib.Path.read_text, []


def held(self, *a, **k):
    if self.name == "held.json":
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError("in use")
    return real(self, *a, **k)


pathlib.Path.read_text = held
try:
    said = P.command(path, "look")
finally:
    pathlib.Path.read_text = real
check("Den House" in said and len(tries) >= 3, "it's tried again", (said, tries))
P.tff_play_turn.forget_parks()
sleep, time.sleep = time.sleep, lambda s: None
pathlib.Path.read_text = lambda self, *a, **k: (_ for _ in ()).throw(
    PermissionError("in use")) if self.name == "held.json" else real(self, *a, **k)
try:
    P.command(path, "dig 1")
    left_alone = False
except OSError:
    left_alone = True
finally:
    pathlib.Path.read_text, time.sleep = real, sleep
check(left_alone and on_disk(path)["rooms"], "and never saved over")

print("-- the other kind of slash --")
path, _ = park("slash.json", room("Den House", cat("Ana")))
slashed = path.replace("\\", "/")
P.command(slashed, "look", who="M")
P.command(slashed, "look at Den House", who="M")
E.STATE_FILE = pathlib.Path(path)
st = E.load_state()
st["rooms"][0]["creatures"].append(cat("Newcomer"))
E.save_state(st)
P.tff_play_turn._LAST_WRITE.clear()
P.command(slashed, "help", who="M")
check([c["name"] for c in on_disk(path)["rooms"][0]["creatures"]]
      == ["Ana", "Newcomer"], "'help' doesn't put an old park back")

print("-- copies --")
said = P.command(path, "reset confirm")
P.command(path, "dig 5")
said = P.command(path, "backups")
check("  1. " in said, "copies have numbers", said)
said = P.command(path, "bring back 1")
check("Put back the copy" in said and on_disk(path)["rooms"], "and the number brings one back", said)

print("-- a pause holds everything --")
soon = time.time() + 2 * HOUR
young = cat("Pip", mature_at=soon, den_role="young")
mum = cat("Ana", pair_id="p1")
path, st = park("pause.json", room("Den House", mum, cat("Bo", "M", pair_id="p1")),
                den=[young], time_paused=True, expecting=[{
                    "from_pair": "p1", "room_id": "Den House", "species": "cat",
                    "due_at": soon, "babies": []}])
st["last_tick"] -= 5 * 86400
st["den"][0]["mature_at"] -= 5 * 86400
st["expecting"][0]["due_at"] -= 5 * 86400
E.save_state(st)
hosted = E.load_state()
P.command(path, "resume")
P.command(path, "look")
now = on_disk(path)
check([c["name"] for c in now["den"]] == ["Pip"] and now["expecting"]
      and abs(E.time_until_mature(now["den"][0]) - 2 * HOUR) < 60,
      "five days paused, and nobody grew up or was born", now["den"])
S.tick_world(hosted, time.time())
check(abs(E.time_until_mature(hosted["den"][0]) - 2 * HOUR) < 60, "the same when it's shared")

print("-- news --")


def litter(due, *names):
    babies = [dict(id=n, name=n, species="cat", sex="F", parent_ids=[]) for n in names]
    return {"from_pair": "p1", "room_id": "Den House", "species": "cat",
            "due_at": due, "babies": babies}


for gap, hosted in ((60, False), (3 * HOUR, False), (60, True), (3 * HOUR, True)):
    path, _ = park("news%d%d.json" % (gap, hosted), room("Den House", cat("Ana"), slots=2),
                   expecting=[litter(time.time() - 5, "Nib", "Tuck")])
    st = on_disk(path)
    st["last_tick"] -= gap
    pathlib.Path(path).write_text(json.dumps(st), encoding="utf-8")
    del P.FOR_THE_FEED[:]
    said = P.command(path, "dig 1", who="M", hosted=hosted)
    told = " ".join(P.FOR_THE_FEED) if hosted else said
    check("Nib" in told and "Tuck" in told and "Dug" in said,
          "gone %d minutes, %s: both babies are told" % (gap / 60, "shared" if hosted else "alone"),
          (said, P.FOR_THE_FEED))
    check(("room to spare" in told or "waiting" in told) and "Tuck" in told,
          "   and that one is waiting for a room", told)

print("-- leaving for the wild, the same shared as alone --")
OLD = 400 * HOUR
for much, gone in ((1.0, True), (0.0, False)):
    E.SETTINGS["wild_emigration_chance"] = much
    settled, restless = cat("Homely", settled=True), cat("Rover", affection=0.2)
    settled["age_seconds"] = restless["age_seconds"] = OLD
    _path, st = park("wild.json", room("Den House", settled), room("Alone", restless))
    st["last_tick"] = time.time() - HOUR
    lines = " ".join(S.tick_world(st, time.time()))
    names = [c["name"] for c in E.all_creatures(st)]
    check(("Rover" not in names) == gone and "Homely" in names
          and ("Rover has gone to live in the wild" in lines) == gone,
          "at %d%%: %s" % (much * 100, "Rover goes, and it's said; Homely stays"
                           if gone else "nobody goes"), (names, lines))
E.SETTINGS["wild_emigration_chance"] = 0.05

print("-- auto-breeding, looked in on often --")
path, st = park("breed.json", room("Den House", mum, cat("Bo", "M", pair_id="p1"),
                                   slots=60), auto_breeding=True)
SOLD = E.SETTINGS["breed_success_chance"]
E.SETTINGS["breed_success_chance"] = 9
for _ in range(6):
    st["last_tick"] = time.time() - 1800
    E.apply_elapsed_time(st)
bred = len(st.get("expecting") or []) + len(st["rooms"][0]["creatures"]) - 2
check(bred >= 1, "half an hour at a time, somebody still has a litter", bred)
path, st = park("away.json", room("Den House", *[
    c for i in range(20) for c in (cat("F%d" % i, pair_id="q%d" % i),
                                   cat("M%d" % i, "M", pair_id="q%d" % i))],
    slots=40), auto_breeding=True)
st["last_tick"] = time.time() - 12 * HOUR
E.apply_elapsed_time(st)
gone = (len(st.get("expecting") or []) + len(st["den"]))
check(gone >= 1, "and over half a day away, before the food ran out", gone)
E.SETTINGS["breed_success_chance"] = SOLD

print("-- family, moving, ages --")
mum, kid, aunt = cat("Mum", pair_id="new"), cat("Kid"), cat("Half")
kid.update(parent_pair_id="old", parent_ids=[mum["id"], "gone"])
aunt.update(parent_pair_id="new", parent_ids=[mum["id"], "other"])
r = room("Den House", mum, kid, aunt)
check({c["name"] for c in E.companions_present(kid, r)} == {"Mum", "Half"}
      and E.has_company(kid, r) and E.has_company(mum, room("x", mum, kid))
      and not E.has_company(kid, room("y", kid, cat("Nobody"))),
      "a mother with a new mate is still their mother")
baby = cat("Kit", mature_at=time.time() + 24 * HOUR - 60, dependent_on=mum["id"])
path, _ = park("village.json", room("Den House"), village=[mum, baby])
said = P.command(path, "move Mum to Den House")
check("Welcomed Mum" in said and [c["name"] for c in on_disk(path)["rooms"][0]["creatures"]]
      == ["Mum", "Kit"], "her baby comes with her out of the village", said)
old = cat("Vil", moved_to_village_at=time.time() - 40 * HOUR)
path, _ = park("ages.json", room("Den House", dict(cat("Rom"))), village=[old])
st = E.load_state()
check(st["village"][0]["age_seconds"] == st["rooms"][0]["creatures"][0]["age_seconds"],
      "a day in the village is a day", st["village"][0]["age_seconds"] / HOUR)
mum["pair_id"] = None
one, two = room("Den House", mum, baby, slots=4), room("Small", *[cat("x%d" % i) for i in range(3)], slots=4)
path, st = park("convert.json", one, two)
plan = E.plan_room_retype(st, "Den House", new_type="aquatic")
E.apply_room_retype(st, "Den House", plan)
check(not st["rooms"][0]["creatures"] and len(st["village"]) == 2,
      "converting a room moves a nursing family together, for real",
      (plan["relocations"], st["village"]))
for text, seconds in (("1.5 hours", 5400), ("half an hour", 1800), ("1h 30m", 5400),
                      ("an hour and 5 minutes", 3900), ("2 days", 172800)):
    check(E.parse_duration(text) == seconds, "'%s'" % text, E.parse_duration(text))
for text in ("1 hour banana", "banana 2 hours", "2 hours banana 1 minute"):
    try:
        E.parse_duration(text)
        check(False, "'%s' isn't half understood" % text)
    except ValueError as exc:
        check("banana" in str(exc), "'%s' is asked about" % text, exc)

print()
if _failures:
    print("FAILED (%d)" % len(_failures))
    sys.exit(1)
print("park_is_kept_smoke: all good.")
