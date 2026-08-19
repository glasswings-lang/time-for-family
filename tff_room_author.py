"""Make a new room type without touching wx.

The human "room type" editor (RoomTypeEditorDialog in tff_editors.py) has always
been the only way to author a *kind* of room — but it's welded to wx, so the
headless / AI play path (tff_play.py, the console, the `creature_park` tool a kin
drives) had no way in. You could invent a whole new SPECIES from the text layer
(tff_species_author) but not a home for it — a glimmer had nowhere to live but
the shared Aquatic room, in with fish and snails. This module is the room-type
counterpart to tff_species_author: the GUI-free heart of room-type authoring.

- `write_room_type_file(spec, house_species)` is THE writer — the single place
  that lays a room type down on disk (`<id>.json` under ROOM_TYPES_DIR) AND, for
  each species meant to live there, adds this room type to that species'
  `compatible_room_types` (the single source of truth — a room type's own
  `compatible_species` field is ignored at read time; see tff_engine's
  `room_type_compatible_species`). So a kin-made room houses its animals exactly
  the way a GUI-made one does.
- `build_and_write_room_type(values)` takes a bag of plain values (a name, which
  animals live there, what you look after for them) — merges brand-new-room
  defaults, turns friendly meter words into the full meter dicts the engine
  wants, fills gaps with safe fallbacks, validates, and writes. Returns
  `(room_type_id, None)` on success or `(None, "a plain-English reason")` on a
  problem — never raises, never pops a dialog.
"""

import json
import re

import tff_engine
import tff_vocab
from tff_engine import ROOM_TYPES_DIR, SPECIES_DIR, ROOM_TYPES, SPECIES_DATA


# Brand-new-room-type defaults. Kept as the single source so the walkthrough
# starts from one place. `meters` and `compatible` are filled at call time.
NEW_ROOM_TYPE_DEFAULTS = {
    "default_slots": 4,
    "treasure_cost": 0,
    # A modest, buildable recipe out of the common dig pool so a fresh room type
    # can actually be built without a treasure hunt (cozy-by-default).
    "build_recipe": {"stick": 4, "leaf": 4, "stone": 3, "moss": 2},
}

# The two meters every room gets when the player doesn't say otherwise — the
# universal pair (something to eat, something to drink). Generated through
# `_meter_from_label` so they carry the same shape as a custom one.
_DEFAULT_METER_LABELS = ["Food", "Water"]


def default_meter_labels():
    """The meters a new room type gets when the player doesn't say otherwise.

    From text/new_room/meters.txt -- the same treatment the starter pools for a
    new critter get, so 'what every new room looks after' is a line you can
    change rather than two words in the source."""
    return tff_vocab.read_pool(
        tff_engine.TEXT_DIR / "new_room" / "meters.txt", _DEFAULT_METER_LABELS,
        chr(10).join((
            "What a brand-new room type looks after, when you don't say.",
            "One per line. Lines starting with # are ignored.",
            "Every room type you make from now on starts with these.")))

# A day's worth of decay by default — the same order of magnitude the shipped
# room types use for their food meter (86400s). One dial the player never has
# to think about.
_DEFAULT_DECAY_SECONDS = 86400


def slugify_room_type_id(text):
    """Lowercase, alphanumerics + underscore only. Empty string if nothing
    usable. Mirrors tff_species_author.slugify_species_id so ids can't diverge."""
    cleaned = re.sub(r"[^a-z0-9_]+", "_", (text or "").strip().lower())
    return re.sub(r"_+", "_", cleaned).strip("_")


def _as_lines(value):
    """Coerce a pool value into a clean list of non-empty entries. Accepts a
    list already, or a string with entries separated by newlines / commas /
    'and' (so 'food, water and shade' works in one breath)."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = [str(v).strip() for v in value]
    else:
        items = []
        for line in str(value).splitlines():
            for part in re.split(r"[,\n]| and ", line):
                items.append(part.strip())
    return [it for it in items if it]


def _meter_from_label(label):
    """Turn a friendly meter word ('food', 'a spring', 'water quality') into the
    full meter dict the engine reads. Generic verb/word defaults that read fine
    on anything — a modder can hand-tune the JSON later for flavour."""
    label = (label or "").strip()
    label = re.sub(r"^(a|an|the|some)\s+", "", label, flags=re.I).strip()
    if not label:
        return None
    key = slugify_room_type_id(label) or "care"
    pretty = label[:1].upper() + label[1:]
    return {
        "key": key,
        "label": pretty,
        "verb_present": "Refill",
        "verb_past": "Refilled",
        "low_word": "low in",
        "empty_word": "empty",
        "full_word": "full",
        "decay_seconds": _DEFAULT_DECAY_SECONDS,
    }


def _build_meters(values):
    """Build the meter list from `values['meters']` (friendly labels or already-
    built dicts), falling back to the default food + water pair. De-duplicates
    on key so 'food, food' can't make two food meters."""
    raw = values.get("meters")
    metered = []
    if raw and isinstance(raw, (list, tuple)) and raw and isinstance(raw[0], dict):
        metered = [m for m in raw if m.get("key")]
    else:
        labels = _as_lines(raw)
        if not labels:
            labels = default_meter_labels()
        for lab in labels:
            m = _meter_from_label(lab)
            if m:
                metered.append(m)
    if not metered:
        metered = [_meter_from_label(l) for l in default_meter_labels()]
    seen, out = set(), []
    for m in metered:
        if m and m["key"] not in seen:
            seen.add(m["key"])
            out.append(m)
    return out


def resolve_house_species(values):
    """Resolve `values['species']` (ids, display names, or a friendly string) to
    a list of real species ids. Unknown names are dropped. Returns [] when the
    player named none / said 'you pick' (the caller decides what that means)."""
    raw = values.get("species") or values.get("compatible_species")
    names = _as_lines(raw)
    out = []
    for name in names:
        key = name.strip().lower()
        for sid, data in SPECIES_DATA.items():
            spec = data.get("spec") or {}
            ids = {sid.lower(), str(spec.get("name", "")).lower(),
                   str(spec.get("name_plural", "")).lower()}
            # Match the word or its singular ('glimmers' -> 'glimmer') against
            # the species' own id / name / plural.
            if (key in ids or key.rstrip("s") in ids) and sid not in out:
                out.append(sid)
                break
    return out


def remove_room_type_from_species(sid, rid):
    """Drop room type `rid` from species `sid`'s compatible_room_types on disk.

    Refuses to leave a species homeless: if `rid` is the ONLY room type that
    species claims, nothing is written and False comes back, so the caller can
    say so rather than stranding every one of them in the village. Same guard
    `room_type_delete_impact` applies from the other direction."""
    path = SPECIES_DIR / f"{sid}.json"
    try:
        with open(path, "r", encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False
    compat = list(spec.get("compatible_room_types") or [])
    if rid not in compat or len(compat) <= 1:
        return False
    compat.remove(rid)
    spec["compatible_room_types"] = compat
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(spec, f, indent=2)
    except OSError:
        return False
    return True


def _add_room_type_to_species(sid, rid):
    """Add room type `rid` to species `sid`'s compatible_room_types on disk (the
    single source of truth for who lives where). Best-effort; returns True on a
    real change, False if already present or on any I/O problem."""
    path = SPECIES_DIR / f"{sid}.json"
    try:
        with open(path, "r", encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False
    compat = list(spec.get("compatible_room_types") or [])
    if rid in compat:
        return False
    compat.append(rid)
    spec["compatible_room_types"] = compat
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(spec, f, indent=2)
    except OSError:
        return False
    return True


#: The public name. A room type nobody claims is OPEN to everybody, which is
#: the right default and a trap the moment you want to narrow it -- so the text
#: layer needs the same door the writer uses.
add_room_type_to_species = _add_room_type_to_species


def write_room_type_file(spec, house_species=()):
    """THE room-type writer. Lays `spec` down as `<id>.json` under
    ROOM_TYPES_DIR, then adds the room type to each species in `house_species`
    (their compatible_room_types is the source of truth). Returns None on
    success or a plain-English error string on the first I/O problem."""
    rid = spec.get("id")
    if not rid:
        return "That room type has no id, so I can't save it."
    try:
        ROOM_TYPES_DIR.mkdir(parents=True, exist_ok=True)
        with open(ROOM_TYPES_DIR / f"{rid}.json", "w", encoding="utf-8") as f:
            json.dump(spec, f, indent=2)
    except OSError as e:
        return f"Couldn't write the room type file: {e}"
    for sid in house_species:
        _add_room_type_to_species(sid, rid)
    return None


def build_and_write_room_type(values):
    """Turn a bag of plain values into a finished room type on disk.

    `values` is forgiving — supply what you know, leave out the rest:
      name (required), id, description,
      species (a list or a comma/'and' string of species to house here),
      meters (friendly words like 'food, water' OR already-built meter dicts),
      default_slots, treasure_cost, build_recipe.

    Returns (room_type_id, None) on success or (None, "reason") on a
    validation/write problem. Never raises.
    """
    values = values or {}

    name = str(values.get("name", "")).strip()
    if not name:
        return None, "I need a name for the room first."

    rid = slugify_room_type_id(values.get("id") or name)
    if not rid:
        return None, (
            f"I couldn't make an id out of '{name}'. Give it a name with some "
            "letters or numbers in it."
        )
    if rid in ROOM_TYPES:
        existing = (ROOM_TYPES[rid].get("name") or rid)
        return None, (
            f"There's already a room type called '{existing}' (id '{rid}'). "
            "Pick a different name."
        )

    spec = dict(NEW_ROOM_TYPE_DEFAULTS)
    spec["build_recipe"] = dict(NEW_ROOM_TYPE_DEFAULTS["build_recipe"])
    spec["id"] = rid
    spec["name"] = name
    spec["description"] = str(values.get("description", "")).strip() or (
        f"A {name.lower()} — a home you made yourself.")

    spec["meters"] = _build_meters(values)

    for key in ("default_slots", "treasure_cost"):
        if values.get(key) not in (None, ""):
            try:
                spec[key] = max(0, int(values[key]))
            except (ValueError, TypeError):
                return None, f"'{values[key]}' isn't a whole number for {key.replace('_', ' ')}."
    spec["default_slots"] = max(1, int(spec.get("default_slots", 4)))

    if isinstance(values.get("build_recipe"), dict) and values["build_recipe"]:
        spec["build_recipe"] = dict(values["build_recipe"])

    house = resolve_house_species(values)
    # Record it on the room type too (legacy field; ignored at read time but
    # kept truthful so a hand-reader of the JSON sees who lives here).
    spec["compatible_species"] = list(house)

    err = write_room_type_file(spec, house_species=house)
    if err:
        return None, err

    # Refresh in-memory definitions so the room is buildable this turn.
    try:
        tff_engine.load_types()
    except Exception:
        pass
    return rid, None


# What a player can change about a room they already made, mapped to the value
# keys update_room_type understands. Friendly words on the left so the text
# layer can offer them.
# Words live in tff_vocab.ROOM_FIELD_WORDS, seeded into park_words/
# room_fields.txt. See the note on tff_species_author.EDITABLE_FIELDS.
EDITABLE_ROOM_FIELDS = {w: key
                        for key, words in tff_vocab.ROOM_FIELD_WORDS.items()
                        for w in words}


def update_room_type(rid, values):
    """Change fields on an EXISTING room type and write it back through the one
    writer. Loads the current spec from disk, applies only the keys present in
    `values`, leaves the rest untouched. Keys: name, description,
    default_slots, treasure_cost, meters (friendly words or already-built dicts).
    Returns (rid, None) on success or (None, 'reason'). Never raises.

    `species` IS handled -- it just writes to the other side. A species'
    compatible_room_types is the source of truth, so setting a room's guest
    list means editing every species named (and every species dropped). It
    used to be left out on the grounds that the two-sidedness made it somebody
    else's job, and the result was that the room-type editor offered six
    fields, none of which was who the room is for. A player looking at a room
    built for glimmers had no way to say "glimmers" from there.
    """
    path = ROOM_TYPES_DIR / f"{rid}.json"
    try:
        with open(path, "r", encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None, f"There's no room called '{rid}' to change."

    if str(values.get("name", "")).strip():
        spec["name"] = str(values["name"]).strip()
    if values.get("description") not in (None, ""):
        spec["description"] = str(values["description"]).strip()
    for key in ("default_slots", "treasure_cost"):
        if values.get(key) not in (None, ""):
            try:
                spec[key] = max(0, int(values[key]))
            except (ValueError, TypeError):
                return None, (f"'{values[key]}' isn't a whole number for "
                              f"{key.replace('_', ' ')}.")
    spec["default_slots"] = max(1, int(spec.get("default_slots", 4)))
    # What it takes to build one, as an already-built {item: count} dict --
    # the text layer parses the player's words, so the one writer never has to
    # know about phrasing. An empty one is IGNORED rather than written: an edit
    # someone backed out of must not erase a recipe they chose.
    if isinstance(values.get("build_recipe"), dict) and values["build_recipe"]:
        spec["build_recipe"] = {str(k): max(1, int(v))
                                for k, v in values["build_recipe"].items()}
    if values.get("meters") not in (None, ""):
        spec["meters"] = _build_meters(values)

    # Who lives here. Written to the SPECIES files, which are the source of
    # truth; the room type's own `compatible_species` stays ignored at read
    # time, so there is nothing here that can drift out of step with it.
    house = ()
    if values.get("species") not in (None, ""):
        house = resolve_house_species(values)
        if not house:
            return None, ("I don't know any of those animals. Say 'animals' to "
                          "hear the ones I do.")
        for sid in tff_engine.room_type_compatible_species(rid):
            if sid not in house:
                # A species whose ONLY home is this room type keeps it --
                # remove_room_type_from_species refuses, and stranding every
                # one of them in the village is not a thing a guest-list edit
                # should be able to do by omission.
                remove_room_type_from_species(sid, rid)

    err = write_room_type_file(spec, house_species=house)
    if err:
        return None, err
    try:
        tff_engine.load_types()
    except Exception:
        pass
    return rid, None
