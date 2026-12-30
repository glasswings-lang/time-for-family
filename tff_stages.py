"""The stages an animal's life goes through, which its own file decides.

docs/design/life-stages.md is the keeper's design. Nothing about a stage is
fixed here: how many there are, what they're called, how long they last, and
whether the last one goes round again are all in the animal's own list.

One stage is a dict:

    key      what a creature remembers. Never changes, so a rename is only a
             rename.
    name     what it's called.
    seconds  how long it lasts, on the creature's own clock.
    babies   whether they can have babies in it.
    mother   whether they still need their mother: True for all of it, or the
             first so many (real) seconds of it.
    tucked   they're not out in the world for this one: an egg, a cocoon, a
             seed. tff_engine keeps them apart until it's over.
    then     only on the last: "stay", "wild", or the key of the stage it goes
             back to.
    same     only when it goes back: False when it's somebody new.

This file knows about LISTS. Where a creature is in one, and moving it along,
is tff_engine's (stage_of, grow). It imports nothing of ours.
"""

import re

# What an animal's file said before it had a list, 28 Dec 2026. Anything still
# written that way is turned into the list that means the same.
OLD_WAY = ("breeding_age_seconds", "breeding_age_days", "elder_age_seconds",
           "elder_age_days", "max_breeding_age_seconds",
           "max_breeding_age_days", "mother_dependency_seconds")
A_GAME_DAY = 3600.0
# What `tidy` puts back itself, or is never kept.
WORKED_OUT = {"kind", "quiet", "then", "same"}


def stages_of(spec):
    """An animal's list of stages, with `kind` worked out for each."""
    if "stages" not in spec or not spec.keys().isdisjoint(OLD_WAY):
        spec["stages"] = _starting_list(spec)
    stages = spec["stages"]
    if any("kind" not in s for s in stages):
        ever = any(s.get("babies") for s in stages)
        for i, stage in enumerate(stages):
            stage["kind"] = "adult" if stage.get("babies") else (
                "baby" if any(s.get("babies") or not ever for s in
                              ahead(stages, i))
                else "elder")
    return stages


def _starting_list(spec):
    """Baby, adult and elder, with the lengths this animal has always had."""
    def old(name):
        """That age in seconds, and out of the file it comes."""
        days, secs = (spec.pop(name + end, None) for end in ("_days", "_seconds"))
        try:
            return float(secs if secs is not None else (days or 0) * A_GAME_DAY)
        except (TypeError, ValueError):
            return 0.0
    grown, old_at, legacy, mother = (old(n) for n in (
        "breeding_age", "elder_age", "max_breeding_age", "mother_dependency"))
    old_at = old_at or legacy
    out = [{"key": "baby", "name": "baby", "seconds": grown, "babies": False}
           ] if grown > 0 else []
    # `quiet`: growing up was never news. A list somebody has changed tells
    # every stage, because they've said the stages matter.
    out.append({"key": "adult", "name": "adult", "babies": True, "quiet": True,
                "seconds": max(0.0, old_at - grown)})
    if old_at > 0:
        out.append({"key": "elder", "name": "elder", "seconds": 0.0,
                    "babies": False})
    out[0]["mother"] = mother
    out[-1]["then"] = "wild" if old_at > 0 else "stay"
    return out


def index_of(stages, key):
    # Asked about every animal, several times a command: a plain loop is quicker.
    for i, stage in enumerate(stages):
        if stage["key"] == key:
            return i


def next_index(stages, i):
    """Where the list goes after stage `i`, or None when it stops there."""
    return i + 1 if i + 1 < len(stages) else index_of(stages,
                                                      stages[i].get("then"))


def ahead(stages, i):
    """Every stage this same creature still has to come, each once."""
    out, j = [], next_index(stages, i)
    while j is not None and stages[j] not in out and (
            j > i or stages[-1].get("same", True)):
        out.append(stages[j])
        i, j = j, next_index(stages, j)
    return out


def comes_out(stages, i):
    """The first stage from `i` on that they're out in the world for. None if
    there isn't one, and then nothing is ever tucked away: it'd be for good."""
    return next((s for s in [stages[i]] + ahead(stages, i)
                 if not s.get("tucked")), None)


def to_keep(stages):
    """The list as it goes in the file: what's worked out isn't written down."""
    return [{k: v for k, v in s.items() if k != "kind"} for s in stages]


def scaled(stages, factor):
    """The same life, slower or faster."""
    return [dict(s, seconds=s["seconds"] * factor, **(
        {} if s.get("mother") in (None, True) else
        {"mother": s["mother"] * factor})) for s in stages]


def tidy(stages):
    """A changed list, ready to keep: what's worked out goes, and only the last
    stage says what happens after it."""
    said = next((s for s in reversed(stages) if s.get("then")), {})
    then, same = said.get("then"), said.get("same", True)
    out = [{k: v for k, v in s.items() if k not in WORKED_OUT} for s in stages]
    # Round to itself, and the same one, is staying.
    if then != "wild" and (index_of(stages, then) is None
                           or same and then == stages[-1]["key"]):
        then = "stay"
    out[-1].update(then=then, same=same)
    return out


def new_key(stages, name, gone=()):
    """A key for a new stage that no stage has, or ever had: somebody may still
    be in the one that went."""
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "stage"
    key, n = base, 2
    while key in gone or index_of(stages, key) is not None:
        key, n = "%s_%d" % (base, n), n + 1
    return key
