"""Make a new species without touching wx.

The human "Add species" dialog (SpeciesEditorDialog in tff_editors.py) has
always been the only way to author a creature — but it's welded to wx, so the
headless / AI play path (tff_play.py, the `tff(command)` tool a kin drives)
had no way in. A kin that wanted to invent an owl had to hand-write a strict
JSON config with a dozen fields and ages in raw seconds; local models can't do
that and shouldn't have to.

This module is the shared, GUI-free heart of species authoring:

- `write_species_files(spec, text_pools)` is THE writer — the single place that
  lays a species down on disk (its `<id>.json` plus the six text-pool files).
  Both the human dialog and the headless walkthrough call it, so a kin-made
  species is byte-for-byte the same shape as a human-made one. This is the
  load-bearing anti-drift rule: there is exactly one writer.
- `build_and_write_species(values)` takes a bag of plain values (a name, some
  colours, where they live, roughly how fast they grow) — merges the same
  brand-new-species defaults the dialog uses, turns friendly phrases into the
  seconds the engine wants, fills any gaps with safe fallbacks so nothing
  breaks at runtime, validates, and writes. Returns `(species_id, None)` on
  success or `(None, "a plain-English reason")` on a problem — never raises,
  never pops a dialog, so the text-adventure layer can just relay the reply.

`NEW_SPECIES_DEFAULTS` is the one copy of the starter numbers/labels; the wx
dialog imports it too, so the defaults can't drift between the two paths.
"""

import json
import random
import re

import tff_engine
from tff_engine import (
    SPECIES_DIR, TEXT_DIR, SPECIES_DATA, ROOM_TYPES,
    parse_duration, _resolve_text_file_header,
)


# Brand-new-species defaults. All times are real seconds; the friendly-phrase
# inputs on both paths ("2 hours") are parsed to these before anything is
# written. Kept here as the single source so the wx dialog and the headless
# walkthrough start a fresh species from exactly the same place — a second
# copy of these numbers drifting out of sync is precisely the failure this
# module exists to prevent. `compatible_room_types` is deliberately NOT here:
# each path fills it in at call time (the dialog from its checklist, the
# walkthrough from the "where do they live?" answer), defaulting to the first
# available room type.
NEW_SPECIES_DEFAULTS = {
    "starter_age_min_seconds": 1800,     # 30 minutes
    "starter_age_max_seconds": 7200,     # 2 hours
    "starter_pairs": 1,
    "gestation_seconds": 1800,           # 30 minutes
    # Baby for 4 hours (the first of them with their mother), then adult until
    # 60, then an elder until they leave for the wild.
    "stages": [
        {"key": "baby", "name": "baby", "seconds": 14400, "babies": False,
         "mother": 3600},
        {"key": "adult", "name": "adult", "seconds": 201600, "babies": True,
         "quiet": True},
        {"key": "elder", "name": "elder", "seconds": 0, "babies": False,
         "then": "wild"}],
    # How much of a room's care one of them uses. 1 is an ordinary appetite;
    # a room FULL of ordinary appetites drains at the rate its room type
    # describes. Half as hungry as a rabbit -> 0.5; a shoal that clouds the
    # water fast -> 3. Per-meter is allowed too, as {"water": 3, "default": 1}.
    "meter_draw": 1.0,
    "twin_chance": 0.0,
    "disability_chance": 0.0,            # opt-in; needs a filled pool to fire
    "litter_label": "litter",
    "litter_label_plural": "litters",
    "care_action_label": "Pet",
    "sex_label_female": "female",
    "sex_label_male": "male",
    "sex_short_female": "F",
    "sex_short_male": "M",
    # Whole, cosy names by default (the names you gave), not blended mash-ups --
    # a friendlier default for a hand-made critter. Pass name_generation:
    # "markov" to opt into blended names instead.
    "name_generation": "pool",
    "min_babies": 1,
    "max_babies": 4,
}

# The six text-pool files every species carries, in the order the wx dialog
# writes them. Keys are the canonical pool names a caller supplies in the
# text_pools dict handed to write_species_files.
_TEXT_POOL_FILES = [
    ("names_female.txt", "name_pool_f"),
    ("names_male.txt", "name_pool_m"),
    ("descriptions.txt", "descriptions"),
    ("pet_responses.txt", "pet_responses"),
    ("disabilities.txt", "disabilities"),
    ("colors.txt", "colors"),
]

# Friendly words a player might use for where a creature lives, mapped to the
# built-in room-type ids. Matched only as a fallback: an answer that already
# names a real room type (or its display name) wins first. Unknown room types
# a modder added still work if the player types the id/name directly.
#
# The words themselves now live in tff_vocab.KIND_WORDS (single source), so the
# same table seeds the editable park_words/room_types.txt and this authoring
# resolver -- no second hard-coded copy to drift.
import tff_stages
import tff_vocab
_ROOM_TYPE_SYNONYMS = tff_vocab.KIND_WORDS

# Roughly-how-fast-they-grow presets. The number scales every life-stage
# duration off the normal-pace defaults, so "fast" owls mature and age in half
# the time and "slow" ones take twice as long — one dial the player actually
# has intuition for, instead of seven raw seconds fields.
#
# The three speeds and what they do to the numbers -- a RULE. The WORDS that
# reach them live in park_words/growing.txt (tff_vocab.PACE_WORDS).
_PACE_SPEEDS = {"fast": 0.5, "normal": 1.0, "slow": 2.0}


def _pace_factor(pace):
    """How much to scale a life-stage duration for a spoken pace word."""
    word = (pace or "").strip().lower()
    speed = tff_vocab.pace_words(TEXT_DIR / "park_words").get(word)
    return _PACE_SPEEDS.get(speed)


_PACE_SCALED_KEYS = (
    "starter_age_min_seconds", "starter_age_max_seconds", "gestation_seconds",
)

# Safe fallbacks so a species always works the moment it's made, even when the
# player skipped a question. Empty pools would leave new creatures with generic
# placeholder names / no colour / no description at runtime — "not optional",
# per the design.
#
# These are the SEEDS for text/new_critter/*.txt -- same six filenames a real
# species dir uses, so the starting words a brand-new animal gets are edited
# exactly like the words of one that already exists. Change them there and
# every critter you invent from then on starts from your words, not these.
_FALLBACK_NAMES_F = [
    "Luna", "Daisy", "Willow", "Rosie", "Clover", "Poppy", "Hazel", "Maple",
]
_FALLBACK_NAMES_M = [
    "Milo", "Ollie", "Buddy", "Rusty", "Pip", "Finn", "Toby", "Bramble",
]
_FALLBACK_COLORS = [
    "brown", "grey", "white", "black", "tan", "cream", "dappled",
]
_FALLBACK_DESCRIPTIONS = [
    "has bright, curious eyes",
    "is soft and warm to hold",
    "has a gentle, easy way about them",
    "watches everything with quiet interest",
]
_FALLBACK_PET_RESPONSES = [
    "{name} leans happily into your hand",
    "{name} makes a soft, contented sound",
    "{name} settles closer, calm and trusting",
    "{name} nuzzles you back",
]


_NEW_CRITTER_POOLS = {
    "names_female.txt": (_FALLBACK_NAMES_F, "Girl names a brand-new animal starts with."),
    "names_male.txt": (_FALLBACK_NAMES_M, "Boy names a brand-new animal starts with."),
    "colors.txt": (_FALLBACK_COLORS, "Colours a brand-new animal starts with."),
    "descriptions.txt": (_FALLBACK_DESCRIPTIONS,
                         "Descriptions a brand-new animal starts with. "
                         "Written to read fine on any animal."),
    "pet_responses.txt": (_FALLBACK_PET_RESPONSES,
                          "What a brand-new animal does when you pet it. "
                          "{name} is replaced with its name."),
}


def _new_critter_pool(fname):
    """The starter pool a brand-new critter gets for one of its text files.

    Lives in text/new_critter/<same filename a species dir uses>, so it's
    edited exactly like the pools of an animal that already exists. Falls back
    to the shipped lines if the file can't be read -- an empty pool would leave
    new creatures nameless, and that is not optional."""
    lines, header = _NEW_CRITTER_POOLS[fname]
    header = chr(10).join((
        header,
        "One per line. Lines starting with # are ignored.",
        "Every animal you invent from now on starts from these."))
    return tff_vocab.read_pool(TEXT_DIR / "new_critter" / fname, lines, header)


def seed_new_critter_pools():
    """Write all five starter-pool files at once, on content load.

    Not lazily, when something happens to need one: the name pools are only
    read when the shared common pool is empty, so left alone they would never
    appear -- and a file the player can't see is a file they can't edit, which
    is the whole failure this is meant to fix. (Same reason word files snapshot
    together in _seed_all_word_files.)"""
    for fname in _NEW_CRITTER_POOLS:
        try:
            _new_critter_pool(fname)
        except Exception:
            pass


def _starter_names(sex, count=40):
    """A starter name list for an animal made without any names of its own.

    Drawn as a random SAMPLE of the shared common pool (text/names_common_*.txt)
    rather than a fixed handful, for two reasons: eight names is far too thin --
    Markov on a pool that small keeps minting the same few blends -- and every
    unnamed animal getting the IDENTICAL list is how three different species
    ended up wearing the same eight names. A sample gives each new animal a real,
    distinct, editable pool from the moment it exists.
    """
    pool = list(tff_engine.NAMES_COMMON_F if sex == "F" else tff_engine.NAMES_COMMON_M)
    if not pool:
        return _new_critter_pool(
            "names_female.txt" if sex == "F" else "names_male.txt")
    return random.sample(pool, min(count, len(pool)))


def slugify_species_id(text):
    """Lowercase, alphanumerics + underscore only. Empty string if there was
    nothing usable. The one implementation — tff_editors' _slugify_id delegates
    here so ids the dialog and the walkthrough mint can't diverge."""
    cleaned = re.sub(r"[^a-z0-9_]+", "_", (text or "").strip().lower())
    return re.sub(r"_+", "_", cleaned).strip("_")


def _as_lines(value, prose=False):
    """Coerce a pool value into a clean list of non-empty lines. Accepts a
    list already, or a string with entries separated by newlines, semicolons
    or commas (so a kin can answer 'brown, white, grey' in one breath).

    A SEMICOLON anywhere means semicolons are the separator and commas are
    just punctuation.

    `prose=True` for a pool whose entries are SENTENCES -- descriptions, pet
    responses, disabilities. Those never split on a comma, because a comma
    inside one is punctuation and nothing else:

        "small, quick to dart at the approach of daylight"
        "{name} brushes your face so gently, and chimes"

    Splitting those leaves you with "small" and "quick to dart...", which is
    two wrong entries instead of one right one. The keeper, on being told commas
    were the fallback separator: "I'm sad commas don't get registered, that's
    a problem." It was. A comma only separates things in a pool of NAMES or
    COLOURS, where an entry is a word or two and never a clause.

    Newlines and semicolons separate entries in every pool, prose or not.
    """
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = [str(v).strip() for v in value]
    else:
        text = str(value)
        if ";" in text:
            sep = ";"
        elif prose:
            sep = None                    # newlines only; commas are theirs
        else:
            sep = ","
        items = []
        for line in text.splitlines():
            items.extend(part.strip() for part in
                         (line.split(sep) if sep else [line]))
    # 'red, blue, and green' had a colour in it called "and green".
    return [it for it in (it if prose else re.sub(r"^and\s+", "", it, flags=re.I)
                          for it in items) if it]


def _set_chances(spec, values):
    """Put the chances an answer gave into `spec`, for making an animal and for
    changing one alike. What to say if one can't be read, or ""."""
    for key, most in (("twin_chance", 1.0), ("disability_chance", 1.0),
                      ("disability_family_mult", 100.0)):
        if values.get(key) not in (None, ""):
            try:
                spec[key] = max(0.0, min(most, float(values[key])))
            except (ValueError, TypeError):
                return (f"'{values[key]}' isn't a number I can use for "
                        f"{key.replace('_', ' ')}.")
    return ""


def resolve_room_type(word):
    """Map a plain answer ('indoors', 'a pond', 'aviary') to a real room-type
    id, or None if nothing fits. Prefers an exact id/display-name match against
    the room types actually loaded (so modder-added types work), then the
    friendly-synonym table."""
    key = (word or "").strip().lower()
    if not key:
        return None
    # Drop a leading article and a trailing "room" so "a cozy room" -> "cozy".
    key = re.sub(r"^(a|an|the|some)\s+", "", key)
    key = re.sub(r"\s+room$", "", key).strip()
    if not key:
        return None
    for rid, data in ROOM_TYPES.items():
        if key == rid.lower() or key == (data.get("name", "").lower()):
            return rid
    # Any synonym word appearing in the answer.
    for token in re.findall(r"[a-z]+", key):
        rid = _ROOM_TYPE_SYNONYMS.get(token)
        if rid and rid in ROOM_TYPES:
            return rid
    return None


def _default_room_type():
    """The room type a species falls back to when the player says 'you pick'
    or gives an answer we can't map. Prefer indoor (the most common home), else
    the first room type that exists."""
    if "indoor" in ROOM_TYPES:
        return "indoor"
    return next(iter(ROOM_TYPES), None)


def write_species_files(spec, text_pools, only=None):
    """THE species writer. Lays `spec` down as `<id>.json` under SPECIES_DIR and
    writes the six text-pool files (with their proper headers) under
    TEXT_DIR/species/<text_directory>/. Both the wx dialog and the headless
    walkthrough call this, so the files are identical whoever made them.

    `text_pools` is a dict keyed by pool name (name_pool_f, name_pool_m,
    descriptions, pet_responses, disabilities, colors); each value is a list of
    lines (already cleaned) — blank lines are skipped on write.

    `only` is the set of pool keys this save actually CHANGED. Pools outside it
    are left alone on disk. This matters because an edit's pools come from the
    running game's in-memory copy: rewriting all six meant changing one setting
    (say, name style) silently reverted every hand-edit made to that species'
    names, colours and descriptions since the game started. Pass None (the
    default, used when creating a species or saving the full dialog) to write
    every pool as before.

    Returns None on success, or a plain-English error string on the first I/O
    problem (never raises)."""
    sid = spec.get("id")
    if not sid:
        return "That species has no id, so I can't save it."
    text_dir = spec.get("text_directory") or sid
    try:
        SPECIES_DIR.mkdir(parents=True, exist_ok=True)
        with open(SPECIES_DIR / f"{sid}.json", "w", encoding="utf-8") as f:
            json.dump(dict(spec, stages=tff_stages.to_keep(
                tff_stages.stages_of(spec))), f, indent=2)
    except OSError as e:
        return f"Couldn't write the species file: {e}"

    species_text_dir = TEXT_DIR / "species" / text_dir
    try:
        species_text_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return f"Couldn't make the species' text folder: {e}"

    for fname, pool_key in _TEXT_POOL_FILES:
        if only is not None and pool_key not in only:
            continue          # untouched by this save -- leave the file alone
        header = _resolve_text_file_header(fname, spec)
        lines = [str(x).strip() for x in (text_pools.get(pool_key) or [])]
        try:
            with open(species_text_dir / fname, "w", encoding="utf-8") as f:
                for header_line in header.splitlines():
                    f.write(f"# {header_line}\n")
                f.write("\n")
                for line in lines:
                    if line:
                        f.write(line + "\n")
        except OSError as e:
            return f"Couldn't write {fname}: {e}"

    # needs.txt is a BLOCK format, not one-entry-per-line, so it can't go
    # through the pool loop above (which drops blank lines -- and the blank
    # lines are the format). Rendered by the engine, beside the parser that
    # reads it back, so the two can't drift apart unnoticed.
    if "needs" in (text_pools or {}) and (only is None or "needs" in only):
        import tff_engine
        label = (spec.get("name_plural") or spec.get("name") or "them").lower()
        try:
            with open(species_text_dir / "needs.txt", "w", encoding="utf-8") as f:
                f.write(tff_engine.render_needs_text(text_pools.get("needs"),
                                                     label))
        except OSError as e:
            return f"Couldn't write needs.txt: {e}"
    return None


def build_and_write_species(values):
    """Turn a bag of plain values into a finished species on disk.

    `values` is forgiving — supply what you know, leave out the rest:
      name (required), name_plural, id,
      colors, names_female, names_male, descriptions, pet_responses,
        disabilities   (each a list or a comma/newline string),
      room_type   (a friendly word) OR compatible_room_types (list of ids),
      growth_pace ('fast' | 'normal' | 'slow'),
      min_babies, max_babies, starter_pairs, care_action_label,
      sex_label_female / _male, twin_chance, disability_chance,
      and any *_seconds age field either as raw seconds or a friendly phrase
        ('4 hours') under its plain name (gestation,
        breed_cooldown, starter_age_min, starter_age_max).

    Missing pools get generic-but-safe fallbacks so the species works the
    instant it's made. Returns (species_id, None) on success or
    (None, "reason") on a validation/write problem. Never raises.
    """
    values = values or {}

    name = str(values.get("name", "")).strip()
    if not name:
        return None, "I need a name for the animal first."

    sid = slugify_species_id(values.get("id") or name)
    if not sid:
        return None, (
            f"I couldn't make an id out of '{name}'. Give it a name with some "
            "letters or numbers in it."
        )
    if sid in SPECIES_DATA:
        return None, (
            f"There's already a species called '{name}' (id '{sid}') in the "
            "game. Pick a different name."
        )

    # Start from the shared defaults, then let the caller's values override.
    spec = dict(NEW_SPECIES_DEFAULTS)
    spec["id"] = sid
    spec["name"] = name
    spec["name_plural"] = str(values.get("name_plural", "")).strip() or tff_engine.pluralize(name, 2)
    spec["text_directory"] = sid

    # Growth pace scales every life-stage duration off the defaults.
    pace = str(values.get("growth_pace", "")).strip().lower()
    factor = _pace_factor(pace)
    if factor and factor != 1.0:
        for key in _PACE_SCALED_KEYS:
            spec[key] = max(1, int(round(spec[key] * factor)))
    # The stages, when they've said: theirs, as they said them.
    spec["stages"] = values.get("stages") or tff_stages.scaled(
        spec["stages"], factor or 1.0)

    # Explicit duration overrides — accept raw seconds or a friendly phrase
    # under the field's plain name. Applied after pace so a specific answer
    # wins over the preset.
    duration_aliases = {
        "starter_age_min": "starter_age_min_seconds",
        "starter_age_max": "starter_age_max_seconds",
        "gestation": "gestation_seconds",
        "breed_cooldown": "breed_cooldown_seconds",
    }
    for alias, key in duration_aliases.items():
        raw = values.get(alias, values.get(key))
        if raw is None or raw == "":
            continue
        if isinstance(raw, (int, float)):
            spec[key] = max(0, int(raw))
        else:
            try:
                spec[key] = parse_duration(str(raw))
            except ValueError as e:
                return None, f"For how long {alias.replace('_', ' ')} takes: {e}"

    if spec["starter_age_min_seconds"] > spec["starter_age_max_seconds"]:
        # Keep it sane rather than erroring on a preset edge — swap them.
        spec["starter_age_min_seconds"], spec["starter_age_max_seconds"] = (
            spec["starter_age_max_seconds"], spec["starter_age_min_seconds"],
        )

    # Simple passthrough labels / numbers.
    # `description` is the SPECIES-level blurb -- what this kind of creature IS,
    # the thing a player reads before deciding to adopt one. Distinct from the
    # `descriptions` POOL, which is per-individual lines drawn at random. Room
    # types have carried this field since the start; species had no equivalent,
    # so there was nowhere to say what an animal actually looks like.
    for key in ("description", "care_action_label",
                "sex_label_female", "sex_label_male",
                "sex_short_female", "sex_short_male", "litter_label",
                "litter_label_plural"):
        if str(values.get(key, "")).strip():
            spec[key] = str(values[key]).strip()

    # Name style: 'pool' uses the whole names you gave; 'markov' blends new
    # made-up names out of them. The text maker couldn't set this before -- the
    # only thing the wx editor could do that the text path couldn't. Junk is
    # ignored so the friendly default (see NEW_SPECIES_DEFAULTS) stands.
    ng = str(values.get("name_generation", "")).strip().lower()
    if ng in ("pool", "markov"):
        spec["name_generation"] = ng

    for key in ("starter_pairs", "min_babies", "max_babies"):
        if values.get(key) not in (None, ""):
            try:
                spec[key] = max(0 if key == "starter_pairs" else 1,
                                int(values[key]))
            except (ValueError, TypeError):
                return None, f"'{values[key]}' isn't a whole number for {key.replace('_', ' ')}."
    if spec["min_babies"] > spec["max_babies"]:
        return None, "The smallest litter can't be bigger than the biggest litter."

    # Opt-in "the more you pet it, the bigger its heaps" — extra babies a
    # fully-loved pair adds. 0 (the default) means the critter ignores affection
    # for litter size, exactly like every existing species.
    if values.get("affection_litter_bonus") not in (None, ""):
        try:
            spec["affection_litter_bonus"] = max(0, int(values["affection_litter_bonus"]))
        except (ValueError, TypeError):
            return None, (
                f"'{values['affection_litter_bonus']}' isn't a whole number for "
                "the affection litter bonus."
            )

    # Opt-in "good conditions -> more young, poor conditions -> fewer" — extra
    # babies a pair in a fully-cared-for room adds. 0 (default) ignores it.
    if values.get("condition_litter_bonus") not in (None, ""):
        try:
            spec["condition_litter_bonus"] = max(0, int(values["condition_litter_bonus"]))
        except (ValueError, TypeError):
            return None, (
                f"'{values['condition_litter_bonus']}' isn't a whole number for "
                "the condition litter bonus."
            )

    # How hard this animal leans on a room's care meters -- a multiple of the
    # room type's own rate, where 1 is an ordinary appetite. The one field the
    # walkthrough can now ask about that the builder couldn't set, so a
    # text-made critter always ate exactly like everything else.
    if values.get("meter_draw") not in (None, ""):
        try:
            spec["meter_draw"] = max(0.0, float(values["meter_draw"]))
        except (ValueError, TypeError):
            return None, (f"'{values['meter_draw']}' isn't a number for how "
                          "much care they use.")

    err = _set_chances(spec, values)
    if err:
        return None, err

    # Where they live. An explicit list wins; else map the friendly word;
    # else fall back to the default room type. Never leave it empty — a
    # species with no compatible room is stranded in the village forever.
    compatible = values.get("compatible_room_types")
    if compatible:
        compatible = [r for r in compatible if r in ROOM_TYPES]
    if not compatible:
        rid = resolve_room_type(values.get("room_type")) or _default_room_type()
        compatible = [rid] if rid else []
    if not compatible:
        return None, (
            "There are no room types loaded, so this animal would have "
            "nowhere to live. Add a room type first."
        )
    spec["compatible_room_types"] = compatible

    # Text pools — fill any the caller left empty with safe generic lines so
    # the species is playable immediately (names especially: an empty name
    # pool permanently stamps the seeded starter pair with placeholders).
    text_pools = {
        "name_pool_f": _as_lines(values.get("names_female")) or _starter_names("F"),
        "name_pool_m": _as_lines(values.get("names_male")) or _starter_names("M"),
        "colors": _as_lines(values.get("colors")) or _new_critter_pool("colors.txt"),
        "descriptions": _as_lines(values.get("descriptions"), prose=True) or _new_critter_pool("descriptions.txt"),
        "pet_responses": _as_lines(values.get("pet_responses"), prose=True) or _new_critter_pool("pet_responses.txt"),
        "disabilities": _as_lines(values.get("disabilities"), prose=True),  # empty is fine
    }
    # Needs are a list of dicts, not a pool of lines, and the writer renders
    # them into needs.txt's block format. Added only when the caller actually
    # mentioned them: a key that is always present would have every species
    # ever made write out an empty needs.txt, and an empty LIST is a real
    # answer meaning "nothing beyond petting".
    if "needs" in values:
        text_pools["needs"] = values.get("needs") or []

    return _made(sid, write_species_files(spec, text_pools))


def _made(which, err):
    """What making or changing an animal or a room ends with: (its id, None), or
    (None, what went wrong). It's read back in at once, so it can be adopted or
    built this turn and not only after a reload."""
    if err:
        return None, err
    try:
        tff_engine.load_types()
    except Exception:
        pass
    return which, None


# What a player can change about a critter they already made, mapped to the
# value keys update_species understands. Friendly words on the left so the text
# layer can offer them; each is a thing they CHOSE when they made the critter
# (plus name style), so "you can change anything you picked" is the whole story.
# The words for WHICH field you mean now live in tff_vocab.CRITTER_FIELD_WORDS
# and are seeded into park_words/critter_fields.txt, where they can be added to,
# turned off, or translated. This stays as the built-in {phrase: key} view for
# any caller that just wants the shipped defaults; anything resolving a phrase a
# PLAYER typed should go through tff_play._edit_field_key, which reads the file.
EDITABLE_FIELDS = {w: key
                   for key, words in tff_vocab.CRITTER_FIELD_WORDS.items()
                   for w in words}


def update_species(sid, values):
    """Change fields on an EXISTING species and write it back through the one
    writer. Loads the current spec + text pools, applies only the keys present
    in `values`, leaves the rest untouched. `values` keys: name, name_plural,
    colors, descriptions, pet_responses, names (both name pools) / names_female
    / names_male, care_action_label, litter_label(+_plural), growth_pace,
    name_generation, min_babies, max_babies. Returns (sid, None) or
    (None, 'reason'). Never raises."""
    data = SPECIES_DATA.get(sid)
    if not data:
        return None, f"There's no critter called '{sid}' to change."
    spec = dict(data.get("spec") or {})
    pools = {
        "name_pool_f": list(data.get("name_pool_f") or []),
        "name_pool_m": list(data.get("name_pool_m") or []),
        "descriptions": list(data.get("descriptions") or []),
        "pet_responses": list(data.get("pet_responses") or []),
        "disabilities": list(data.get("disabilities") or []),
        "colors": list(data.get("colors") or []),
    }
    # Needs come from the species' own needs.txt rather than SPECIES_DATA, and
    # only ride along when this edit actually mentions them -- absent means
    # "leave the file alone", which is what `only` below enforces for the rest.
    if "needs" in values:
        pools["needs"] = values.get("needs") or []

    # Simple label fields.
    for key in ("name", "name_plural", "description", "care_action_label",
                "litter_label", "litter_label_plural",
                "sex_label_female", "sex_label_male"):
        if str(values.get(key, "")).strip():
            spec[key] = str(values[key]).strip()

    ng = str(values.get("name_generation", "")).strip().lower()
    if ng in ("pool", "markov"):
        spec["name_generation"] = ng

    # Growth pace re-derives the life-stage timings from the preset (so
    # "make them grow slower" is predictable, off the same base the maker uses).
    # Growth pace scales THIS SPECIES' OWN timings, not the generic preset.
    #
    # It used to re-derive from NEW_SPECIES_DEFAULTS, which silently threw away
    # whatever the species actually had. Setting a cat to "slow" did not make
    # the cat slower: its elder age went 72,000 -> 432,000 and its starter age
    # went 25,920 -> 3,600, because those are the generic numbers doubled, not
    # the cat's. A shipped or hand-tuned species lost its character to one
    # word, and the editor showed "however you set it" as the current value, so
    # nothing anywhere said it had happened.
    #
    # Scaling what's there means "slower" means slower THAN IT IS, which is
    # what the word says. It compounds if you say it twice -- that is now
    # legible rather than surprising, and the individual stages are editable
    # for anyone who wants exact numbers.
    pace = str(values.get("growth_pace", "")).strip().lower()
    factor = _pace_factor(pace)
    if factor and factor != 1.0:
        for k in _PACE_SCALED_KEYS:
            base = spec.get(k) or NEW_SPECIES_DEFAULTS.get(k, 0)
            spec[k] = max(1, int(round(base * factor)))
        spec["stages"] = tff_stages.scaled(tff_stages.stages_of(spec), factor)
    for k in ("stages", "stages_gone"):
        spec[k] = values.get(k) or spec.get(k) or {}

    # The individual life stages, in seconds, already parsed by the text layer.
    for k in _PACE_SCALED_KEYS + ("breed_cooldown_seconds",):
        if values.get(k) not in (None, ""):
            try:
                spec[k] = max(1, int(values[k]))
            except (ValueError, TypeError):
                return None, f"'{values[k]}' isn't a length of time."

    for key in ("min_babies", "max_babies"):
        if values.get(key) not in (None, ""):
            try:
                spec[key] = max(1, int(values[key]))
            except (ValueError, TypeError):
                return None, f"'{values[key]}' isn't a whole number for {key.replace('_', ' ')}."

    # How much of a room's care they use up. A plain number here; a modder
    # hand-editing the JSON can also give one per meter.
    if values.get("meter_draw") not in (None, ""):
        try:
            spec["meter_draw"] = max(0.0, float(values["meter_draw"]))
        except (ValueError, TypeError):
            return None, (f"'{values['meter_draw']}' isn't a number for how "
                          "much they use. 1 is an ordinary appetite.")
    if int(spec.get("min_babies", 1)) > int(spec.get("max_babies", 1)):
        return None, "The smallest litter can't be bigger than the biggest litter."

    # "The more you pet it, the bigger its heaps." Editable after the fact so any
    # critter -- even one made before this trick existed -- can be given it (or
    # have it turned back off) later.
    if values.get("affection_litter_bonus") not in (None, ""):
        try:
            spec["affection_litter_bonus"] = max(0, int(values["affection_litter_bonus"]))
        except (ValueError, TypeError):
            return None, (
                f"'{values['affection_litter_bonus']}' isn't a whole number for "
                "the affection litter bonus."
            )

    # Sibling dial: good conditions -> more young. Editable after the fact too.
    if values.get("condition_litter_bonus") not in (None, ""):
        try:
            spec["condition_litter_bonus"] = max(0, int(values["condition_litter_bonus"]))
        except (ValueError, TypeError):
            return None, (
                f"'{values['condition_litter_bonus']}' isn't a whole number for "
                "the condition litter bonus."
            )

    err = _set_chances(spec, values)
    if err:
        return None, err

    # Where they live -- resolve friendly room words to real room-type ids so a
    # critter's home(s) can be changed after it's made.
    if values.get("compatible_room_types") not in (None, ""):
        raw = values["compatible_room_types"]
        wanted = raw if isinstance(raw, (list, tuple)) else _as_lines(raw)
        rids = []
        for w in wanted:
            rid = w if w in ROOM_TYPES else resolve_room_type(w)
            if rid and rid not in rids:
                rids.append(rid)
        if not rids:
            # Names what IS accepted rather than repeating an offer that had
            # just been refused: the old wording ended "or the name of one you
            # made", which is exactly what a player types here.
            _known = ", ".join(sorted(
                (spec_.get("name") or t) for t, spec_ in ROOM_TYPES.items()))
            return None, ("I couldn't tell which room that is. The kinds of "
                          "room you have are: %s. You can also name a room "
                          "you built and I'll use its kind." % _known)
        spec["compatible_room_types"] = rids

    # Pools — replace only the ones given; an all-blank answer keeps the old pool
    # (so you can't accidentally wipe a pool to nothing). `touched` records which
    # pool FILES this save may rewrite: the rest are left alone on disk, because
    # `pools` above came from the running game's in-memory copy and rewriting all
    # six would silently revert any hand-edit made since the game loaded.
    touched = set()
    if values.get("colors") not in (None, ""):
        pools["colors"] = _as_lines(values["colors"]) or pools["colors"]
        touched.add("colors")
    if values.get("descriptions") not in (None, ""):
        pools["descriptions"] = _as_lines(values["descriptions"], prose=True) or pools["descriptions"]
        touched.add("descriptions")
    if values.get("pet_responses") not in (None, ""):
        pools["pet_responses"] = _as_lines(values["pet_responses"], prose=True) or pools["pet_responses"]
        touched.add("pet_responses")
    if values.get("names") not in (None, ""):
        nm = _as_lines(values["names"])
        if nm:
            pools["name_pool_f"] = nm
            pools["name_pool_m"] = nm
            touched.update(("name_pool_f", "name_pool_m"))
    if values.get("names_female") not in (None, ""):
        pools["name_pool_f"] = _as_lines(values["names_female"]) or pools["name_pool_f"]
        touched.add("name_pool_f")
    if values.get("names_male") not in (None, ""):
        pools["name_pool_m"] = _as_lines(values["names_male"]) or pools["name_pool_m"]
        touched.add("name_pool_m")
    if values.get("disabilities") not in (None, ""):
        pools["disabilities"] = _as_lines(values["disabilities"], prose=True)
        touched.add("disabilities")
    # Needs are a LIST, and an empty one is a real answer ("nothing beyond
    # petting"), so the test is presence of the key rather than truthiness --
    # the `not in (None, "")` guard above would read [] as "don't touch it"
    # and silently ignore somebody clearing their needs.
    if "needs" in values:
        touched.add("needs")

    return _made(sid, write_species_files(spec, pools, only=touched))
