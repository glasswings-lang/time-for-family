"""The keeper's eye: surface the most useful HUSBANDRY move in a park right now,
as a concrete one-command choice.

A carer (a kin, or a cognitively-loaded human) retreats to petting because
petting needs no judgement, while breeding / welcoming / expanding each need a
decision ("are they ready? is there room? should I?"). Small models dodge open
decisions. So we do the looking FOR them and hand back a bounded, concrete,
one-command option -- recognition over recall. That's what turns "pet a cat
again" into "these two are grown and there's room -- breed them."

opportunities(state) -> list of {kind, priority, room, text, command}, best first
top_hint(state)      -> the single best opportunity dict, or None
"""

import time

try:
    import tff_engine as _E
except Exception:                       # pragma: no cover
    _E = None


def _mature(c, now):
    ma = c.get("mature_at")
    return ma is None or now >= ma


def _breed_ready(state, room, now):
    """Would the engine actually breed a pair in this room right now? Uses the
    engine's own eligible_pairs (bonded + mature + not-too-old + off-cooldown +
    care-ok) when the engine and its content are loaded -- authoritative. Falls
    back to a plain 'a mature M+F of one species' heuristic only when the engine
    isn't available (e.g. a pure-dict unit test)."""
    if _E is not None and getattr(_E, "SPECIES_DATA", None) and room.get("id"):
        try:
            elig = _E.eligible_pairs(state, room["id"])
            if not elig:
                return False
            # eligible_pairs approves bonded/mature/not-retired, but a pair that
            # just had a litter is on a ~1-day cooldown (attempt_breed's
            # "all_resting"). Only surface breed if at least one eligible pair is
            # actually off cooldown -- otherwise the carer fixates on a resting
            # pair and never gets to the real work.
            table = state.get("last_breed_per_pair", {})
            creatures = room.get("creatures", [])
            for pid in elig:
                sp = next((c.get("species") for c in creatures
                           if c.get("pair_id") == pid), None)
                spec = _E.SPECIES_DATA.get(sp, {}).get("spec", {})
                cd = _E.species_breed_cooldown_seconds(spec)
                if now - table.get(pid, 0) >= cd:
                    return True
            return False
        except Exception:
            pass
    by_sp = {}
    for c in room.get("creatures", []):
        if not _mature(c, now):
            continue
        sp = c.get("species")
        sex = "m" if str(c.get("sex", "")).lower().startswith("m") else "f"
        by_sp.setdefault(sp, {"m": [], "f": []})[sex].append(c)
    return any(v["m"] and v["f"] for v in by_sp.values())


def _capacity(room):
    return int(room.get("slot_count", room.get("slots", len(room.get("creatures", [])))))


def opportunities(state, now=None):
    now = now or time.time()
    out = []
    for room in state.get("rooms", []):
        name = room.get("name", "a room")
        cs = room.get("creatures", [])
        free = _capacity(room) - len(cs)

        # Breed: only when the engine would actually pair them (bonded + ready),
        # and there's room to raise the young.
        if free >= 1 and _breed_ready(state, room, now):
            fem = next((c.get("name") for c in cs
                        if not str(c.get("sex", "")).lower().startswith("m")), "one")
            male = next((c.get("name") for c in cs
                         if str(c.get("sex", "")).lower().startswith("m")), "another")
            out.append({
                "kind": "breed", "priority": 3, "room": name,
                "text": "%s and %s are grown and bonded, and there's room to raise "
                        "young in %s" % (fem, male, name),
                "command": "breed %s" % name})

        # Welcome: a room with real spare room -> take someone new in (keeping).
        if free >= 2 and cs:
            sp = cs[0].get("species", "creature")
            out.append({
                "kind": "welcome", "priority": 2, "room": name,
                "text": "%s has space for company -- someone new could be welcomed" % name,
                "command": "adopt %s" % sp})

        # Expand: a full room -> make space so life can keep growing.
        if free <= 0 and cs:
            out.append({
                "kind": "expand", "priority": 2, "room": name,
                "text": "%s is full -- expanding it makes room for more" % name,
                "command": "expand %s" % name})

        # Care: a meter running low (the routine tending, lowest priority).
        low = [k for k, v in room.get("meters", {}).items() if v < 0.5]
        if low:
            out.append({
                "kind": "care", "priority": 1, "room": name,
                "text": "%s's %s is running low" % (name, low[0]),
                "command": "care for %s" % name})

    out.sort(key=lambda o: -o["priority"])
    return out


def top_hint(state, now=None):
    opps = opportunities(state, now)
    return opps[0] if opps else None
