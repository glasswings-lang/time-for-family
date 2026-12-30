"""A name is found however the dash is typed, and 'edit room' means a room.

From the keeper's own play log, 29 Dec 2026, four lines one after another in a
park with a kind of room called lamp-room:

    edit room            -> "how many friendships are checked at once, or how
                             well kept a room must be to breed?"
    edit room type       -> "I couldn't find a room called 'type' to change"
    edit lamp room       -> "I couldn't find a critter, a room or a park setting"
    edit room lamp room  -> "I couldn't find a room called 'lamp room'"

What it's CALLED is never changed: only how it's found.

Run from project root:   python dev/names_with_dashes_smoke.py    Exit 0 = clean.
"""

import json
import pathlib
import sys
import tempfile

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
for src, folder, new in (
        ("indoor", E.ROOM_TYPES_DIR, dict(id="lamp_room", name="lamp-room")),
        ("cat", E.SPECIES_DIR, dict(id="stellar_owl", name="Stellar-owl",
                                    name_plural="Stellar-owls"))):
    made = json.loads((folder / (src + ".json")).read_text(encoding="utf-8"))
    (folder / (new["id"] + ".json")).write_text(
        json.dumps(dict(made, **new)), encoding="utf-8")
E.load_types()
SAVE = str(pathlib.Path(tempfile.mkdtemp()) / "park.json")
_failures = []


def say(line):
    return P.command(SAVE, line, who="Quill")


def check(cond, label, got=""):
    print(("  ok   " if cond else "  FAIL ") + label
          + ("" if cond else "\n       got: %r" % got[:300]))
    if not cond:
        _failures.append(label)


for line in ("edit room", "edit rooms", "edit room type", "change room"):
    r = say(line)
    check("Which one?" in r and "lamp-room" in r and "friendships" not in r,
          "%r asks which room, and lists them" % line, r)
for line in ("edit lamp room", "edit lamp-room", "edit Lamp Room", "edit lamp_room",
             "edit room lamp room", "edit room type lamp room",
             "edit the lamp-room"):
    r = say(line)
    check("lamp-room" in r and "couldn't find" not in r
          and P._get_edit_session(SAVE, "Quill").get("rid") == "lamp_room",
          "%r opens the lamp-room" % line, r)
    say("done")
r = say("edit how well kept a room must be to breed")
check("Which one?" not in r and "kept" in r, "a park setting with 'room' in it "
      "is still a setting", r)
say("done")
say("dig 400")
say("build aviary")
for line in ("edit bird", "edit birds", "edit the bird", "edit bird colours"):
    r = say(line)
    check("your room" not in r and "bird" in r.lower() and P._get_edit_session(
        SAVE, "Quill").get("sid") == "bird", "%r is the animal, aviary or no aviary" % line, r)
    say("done")
check("Aviary 1" in say("edit aviary 1"), "a room by its name is still the room")
for typed in ("stellar owl", "stellar-owl", "Stellar Owl"):
    check(P._resolve_species(typed) == "stellar_owl", "%r is the stellar-owl" % typed)
for typed in ("", " ", "-", "_"):
    check(P._resolve_species(typed) is None and P._resolve_room_type(typed) is None,
          "%r is nobody" % typed)
state = E.new_state()
state["rooms"] = [{"id": "r1", "name": "lamp-room 5", "type": "lamp_room",
                   "creatures": []},
                  {"id": "r2", "name": "Indoor 1", "type": "indoor",
                   "creatures": []}]
for typed in ("lamp room 5", "lamp-room 5", "the Lamp-Room 5"):
    got = P._resolve_room(state, typed)
    check(got and got["name"] == "lamp-room 5", "%r is that room" % typed, str(got))
check(state["rooms"][0]["name"] == "lamp-room 5"
      and E.ROOM_TYPES["lamp_room"]["name"] == "lamp-room",
      "and nothing's been renamed")

print()
print("%d FAILED" % len(_failures) if _failures else "ALL PASS")
sys.exit(1 if _failures else 0)
