"""den_overflow_smoke - babies take an empty suitable room before the den.

The keeper: "i really, really hate that it spills creatures into the den as the
first thing, when you could have them go into empty rooms that take them!" and,
when told the code already searches other rooms, "it doesn't matter how many
rooms we got, it spills them right out of the parents' room to the den no
matter what".

Both true, and the reason is worth pinning. A room's `allowed_species` is fixed
when the room is BUILT and can only shrink after (load_state intersects it with
the type's compatible list). So a species invented LATER is invisible to every
room that already existed. On their real park: owls were listed by exactly one
room -- the owl roost, 100/100 full -- while two aviaries sat empty with 200
free perches, saying `bird` only, because owls did not exist when they were
raised. Every owlet went to the den, forever, and building more rooms felt like
it changed nothing.

What this pins:
  1. a litter with no listed room goes to an EMPTY room whose TYPE suits them;
  2. that room becomes theirs (the species is recorded), so siblings follow;
  3. it does NOT move into an occupied room -- mixing species is a documented
     harm for this player, so only genuinely empty rooms are used;
  4. with nowhere at all, the den still catches them (it stays the honest
     answer -- it just stops being the FIRST answer).
"""

import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402

# SPECIES_DATA is empty until the content is read, and room_type_compatible_
# species scans it -- without this the whole test quietly SKIPs, which reads
# like a pass. Load inside the sandbox, so it reads the throwaway copy.
E.load_types()
E.load_text_assets()


def _room(rid, rtype, allowed, slots, creatures=None):
    return {"id": rid, "name": rid, "type": rtype,
            "allowed_species": list(allowed), "slot_count": slots,
            "creatures": list(creatures or []),
            "meters": {"food": 1.0, "water": 1.0}, "meter_last_refilled": {}}


def _park(rooms):
    st = E.new_state()
    st["rooms"] = rooms
    st["den"] = []
    return st


def main():
    fails = []
    # Pick the cast DELIBERATELY, from shipped content only, so this never
    # depends on the keeper's own critters:
    #   newcomer -- a species that lives in TWO room types (shipped: dog and
    #               mouse are indoor+outdoor), so the same-type preference has
    #               something to get wrong;
    #   rtype    -- the first of those, the type the parents are in;
    #   other    -- the second, an equally allowed but WRONG-feeling home;
    #   lodger   -- a different species that also lives in rtype, so the spare
    #               room can list somebody who isn't the newcomer.
    #
    # The first version of this just grabbed the first room type with two
    # species and hoped. `other` came out None, so the same-type check silently
    # did nothing -- and when I deliberately broke the preference to test it,
    # the smoke still said OK. A check that skips itself reads exactly like a
    # check that passed, which is the failure CLAUDE.md warns about first.
    newcomer = rtype = other = lodger = None
    for sid, data in sorted(E.SPECIES_DATA.items()):
        compat = (data.get("spec") or {}).get("compatible_room_types") or []
        if len(compat) < 2:
            continue
        mates = [s for s in E.room_type_compatible_species(compat[0])
                 if s != sid]
        if mates:
            newcomer, rtype, other, lodger = sid, compat[0], compat[1], mates[0]
            break
    if newcomer is None:
        print("FAIL - no shipped species lives in two room types alongside "
              "another species; this smoke cannot set up its scenario, so it "
              "is NOT reporting that the game is fine.")
        return 1

    # The end-to-end case FIRST, and standing on nothing but process_expecting,
    # so this smoke states the complaint in the game's own terms and goes red on
    # the old code for the right reason -- babies in the den with an empty room
    # free -- rather than an AttributeError about a helper that doesn't exist
    # yet. A test that fails because a name is missing has not shown you the bug.
    # Breed for real via attempt_breed rather than hand-writing an `expecting`
    # record. The first attempt at this smoke did hand-write one, using a
    # plausible-looking {"size": 2} -- which the birth path ignores, because the
    # babies are pre-rolled at CONCEPTION and carried on the record as
    # `babies`. No babies were created, nothing went to the den, nothing went
    # to the spare room, and both halves of the check quietly found nothing to
    # complain about. It printed a clean pass against code that had the bug.
    now = 1_000_000.0
    full2 = _room("full2", rtype, [newcomer], 2)
    spare2 = _room("spare2", rtype, [lodger], 6)
    st = _park([full2, spare2])
    pair = E.seed_room_pair(st, newcomer, full2)
    for c in pair:
        # seed_room_pair deliberately leaves them UNpaired (bonding is its own
        # slow pleasure in this game); breeding needs a settled pair, so give
        # them one directly rather than simulating hours of courtship.
        c["pair_id"] = "p1"
        c["mature_at"] = now - 1          # old enough to be parents
        # Maturity here is WALL-CLOCK (mature_at), independent of age_seconds
        # -- so they need no age at all. Ten days of it made them elders and
        # attempt_breed answered 'all_old'.
        c["age_seconds"] = 60.0 * 60.0
    # Conception is a DICE ROLL, so a single attempt made this smoke flaky --
    # it reported "couldn't set up a litter" on a run where the roll simply
    # missed. Seed and retry until one takes: same outcome every run, and the
    # thing under test is where the babies GO, not whether they arrive.
    status, record = "fail", None
    for seed in range(40):
        random.seed(seed)
        status, record = E.attempt_breed(st, "full2", now=now)
        if status == "conceived" and (record or {}).get("babies"):
            break
    if status != "conceived" or not (record or {}).get("babies"):
        fails.append(f"couldn't set up a litter to test with (attempt_breed "
                     f"said {status!r}) -- the check below proves nothing")
    else:
        record["due_at"] = now - 1        # due immediately
        try:
            E.process_expecting(st, now)
        except Exception as exc:              # pragma: no cover
            fails.append(f"process_expecting raised: "
                         f"{type(exc).__name__}: {exc}")
        else:
            litter = len(record["babies"])
            in_den = len(st.get("den") or [])
            moved_in = len(spare2["creatures"])
            if in_den + moved_in != litter:
                fails.append(f"{litter} born but {in_den} in the den and "
                             f"{moved_in} in the spare room -- babies lost")
            elif in_den:
                fails.append(f"{in_den} of {litter} went to the den with an "
                             f"empty {rtype} room standing free")
            elif newcomer not in (spare2.get("allowed_species") or []):
                fails.append("babies moved in but the room didn't record the "
                             "species, so their siblings won't follow them")

    find = getattr(E, "find_empty_room_of_suitable_type", None)
    if find is None:
        fails.append("find_empty_room_of_suitable_type is missing")
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1

    # 1. empty suitable room beats the den
    full = _room("full", rtype, [newcomer], 1, [{"id": "c1", "species": newcomer}])
    spare = _room("spare", rtype, [lodger], 5)          # does NOT list newcomer
    st = _park([full, spare])
    got = find(st, newcomer)
    if got is None or got["id"] != "spare":
        fails.append(f"empty {rtype} room not offered for {newcomer!r} "
                     f"(got {got and got['id']!r})")

    # 2. an OCCUPIED room is never used, even when the type suits
    occupied = _room("occupied", rtype, [lodger], 5,
                     [{"id": "c2", "species": lodger}])
    st = _park([full, occupied])
    got = find(st, newcomer)
    if got is not None:
        fails.append(f"moved {newcomer!r} into an occupied room ({got['id']!r}) "
                     f"- that mixes species")

    # 3. nowhere suitable -> None, and the den still catches them
    st = _park([full])
    if find(st, newcomer) is not None:
        fails.append("offered a room when there was none")

    # 4. a room that ALREADY lists them is left to the normal search
    listed = _room("listed", rtype, [newcomer], 5)
    st = _park([full, listed])
    if find(st, newcomer) is not None:
        fails.append("re-offered a room that already allows the species; "
                     "the ordinary search owns that case")

    # 5. a room of the SAME type wins over an equally-suitable room of another
    #    type sitting earlier in the save. Found the hard way: on the keeper's park
    #    the first version sent owlets to "the front yard", an empty OUTDOOR
    #    room, because owls list outdoor as somewhere they can live and the
    #    yard came earlier in the file than two empty aviaries. Allowed, and
    #    wrong -- and it would have claimed a yard meant for the dogs.
    if other:
        wrong = _room("wrong_type", other, [lodger], 5)      # earlier in list
        right = _room("right_type", rtype, [lodger], 5)
        st = _park([full, wrong, right])
        got = find(st, newcomer, prefer_type=rtype)
        if got is None or got["id"] != "right_type":
            fails.append(f"picked {got and got['id']!r} over an empty {rtype} "
                         f"room - babies should move somewhere like the room "
                         f"they were born in")

    if fails:
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print(f"OK - empty {rtype} room taken before the den; same room type "
          f"preferred; occupied rooms left alone; den still catches a park "
          f"with nowhere to go.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
