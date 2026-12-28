"""A shared park and a park played alone are the same park. 28 Dec 2026.

The keeper: "I don't know how different individual and shared parks have become
and that in itself worries me." The server had its own copy of everything that
happens as time goes by, and each thing fixed in one was missing from the other.

  * the same park, the same luck, the same hours: the same animals after, alone
    and shared;
  * and the same told, in the same words;
  * the server doesn't call any of the engine's passes for itself, so a new one
    can't be added to half the parks.

Run from the project root:   python dev/one_clock_smoke.py
"""
import ast
import copy
import json
import pathlib
import random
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
        print("        ", str(detail)[:700])
        _failures.append(label)


def park():
    """Couples, an old one who's restless, a litter due, one in the den."""
    random.seed(7)
    E.STATE_FILE = pathlib.Path(_sandbox.save_path("clock.json"))
    st, now = E.new_state(), time.time()

    def cat(name, sex, **more):
        c = E.new_creature("cat", sex)
        c.update(dict({"id": name, "name": name, "age_seconds": 9 * HOUR,
                       "mature_at": now - 10, "affection": 0.8}, **more))
        return c
    them = [cat("%s%d" % (sex, i), sex, pair_id="p%d" % i)
            for i in range(6) for sex in "FM"]
    st.update(rooms=[
        {"id": n, "name": n, "type": "indoor", "slot_count": 40, "creatures": c,
         "allowed_species": ["cat"], "meters": {"food": 1.0, "water": 1.0, "litter": 1.0}}
        for n, c in (("Den House", them),
                     ("Alone", [cat("Rover", "M", age_seconds=400 * HOUR, affection=0.1)]))],
        den=[cat("Pip", "F", den_role="young", mature_at=now + 3 * HOUR)],
        village=[cat("Homely", "F", age_seconds=400 * HOUR, settled=True)],
        auto_breeding=True, last_tick=now)
    st["expecting"] = [{"from_pair": "p0", "room_id": "Den House", "species": "cat",
                        "due_at": now + HOUR, "babies": [
                            dict(id="Nib", name="Nib", species="cat", sex="F",
                                 parent_ids=["F0", "M0"])]}]
    return st, now


E.load_types()
E.load_text_assets()
P.command(_sandbox.save_path("warm.json"), "look")
E.SETTINGS["wild_emigration_chance"] = 1.0
real = time.time
# The same luck means the same made-up ids too.
E.uuid.uuid4 = lambda: E.uuid.UUID(int=random.getrandbits(128))


def live(start, now, step, steps, shared):
    st, told = copy.deepcopy(start), []
    random.seed(3)
    for _ in range(steps):
        now += step
        time.time = lambda now=now: now
        if shared:
            told += S.tick_world(st, now)
        else:
            left, kept = len(st.get("remembered", [])), len(st.get("sanctuary_log", []))
            E.apply_elapsed_time(st)
            told += [x for x in (P._away_report(st, None),
                                 P._departure_note("", left, st),
                                 P._sanctuary_note("", kept, st)) if x]
    time.time = real
    return st, told, json.dumps(st, sort_keys=True, default=str)


for step, steps, how in ((300, 60, "five hours, a bit at a time"), (30 * HOUR, 1, "a day and more away")):
    start, now = park()
    alone, said, was = live(start, now, step, steps, False)
    shared, heard, now_is = live(start, now, step, steps, True)
    check(was == now_is, how + ": the same park either way",
          next((was[i - 80:i + 80] + " /// " + now_is[i - 80:i + 80]
                for i, (a, b) in enumerate(zip(was, now_is)) if a != b), "lengths"))
    check(said == heard and len(said) > 0, "   and the same told", (said, heard))
    names = {c["name"] for c in E.all_creatures(shared)}
    check("Nib" in names and "Rover" not in names and "Homely" in names,
          "   and it all really happened: born, gone, stayed", names)
    told = " ".join(heard)
    check("Nib" in told and "Rover" in told, "   and was said", told)

tree = ast.parse((ROOT / "tff_server.py").read_text(encoding="utf-8"))
calls = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call)
         and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
         and n.func.value.id == "E"}
own = {c for c in calls if c.endswith("_pass") or c.startswith(
    ("progress_", "process_", "deliver_", "attempt_", "decay_", "drain_", "auto_breed"))}
check("apply_elapsed_time" in calls and not own,
      "the server has no clock of its own", (calls, own))

print()
if _failures:
    print("FAILED (%d)" % len(_failures))
    sys.exit(1)
print("one_clock_smoke: all good.")
