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


def _mature(c, now):
    ma = c.get("mature_at")
    return ma is None or now >= ma


def _capacity(room):
    return int(room.get("slot_count", room.get("slots", len(room.get("creatures", [])))))


def opportunities(state, now=None):
    now = now or time.time()
    out = []
    for room in state.get("rooms", []):
        name = room.get("name", "a room")
        cs = room.get("creatures", [])
        free = _capacity(room) - len(cs)

        # Breed: a mature male + female of one species, with room to raise young.
        by_sp = {}
        for c in cs:
            if not _mature(c, now):
                continue
            sp = c.get("species")
            # Sex is stored as "M"/"F" in the engine (but be liberal:
            # "male"/"m"/"M" all count as male).
            sex = "m" if str(c.get("sex", "")).lower().startswith("m") else "f"
            by_sp.setdefault(sp, {"m": [], "f": []})[sex].append(c)
        ready = next((v for v in by_sp.values() if v["m"] and v["f"]), None)
        if ready and free >= 1:
            a, b = ready["f"][0], ready["m"][0]
            out.append({
                "kind": "breed", "priority": 3, "room": name,
                "text": "%s and %s are grown, and there's room to raise young in %s"
                        % (a.get("name", "one"), b.get("name", "another"), name),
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
