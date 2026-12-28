# The world, the server, and the traps around them

<!-- Split out of CLAUDE.md on 2026-08-26. The root file had grown to
447 lines and 10,707 words, and the single most important fact about this
project -- that the keeper cannot read code -- was line 63 of 447, one
bullet in a wall. Anthropic's own large-codebase guidance says a root file
should hold "pointers and critical gotchas" and that "everything else
becomes noise". This is the everything-else, kept in full. -->

## The world model (things worth knowing before touching state)

- **The DEN is an overflow catch, not a family nursery.** Room litters with no space overflow to `state["den"]` (not the village), tagged `den_role:"young"` + `in_den_since`. Young wait through childhood, then head to the WILD once `is_mature` (disabled young → village) unless the player welcomed them into a room. **Parents never move.** The village doesn't breed (`auto_breed_village` is a no-op).
- **The village is a PURE sanctuary** — a permanent home for those who can't return to the wild (disability) or old ones who'd rather stay. Meters frozen; nothing breeds. Every "waiting for a room" string was reworded to "a home / settled / no one needs moving."
- **Adoption is space-first.** `adopt <species>` in tff_play AND the desktop Species dialog's "Bring them home" both place the pair into a compatible room with two free slots, or REFUSE with a build-a-room nudge — neither touches the village. Shared engine helpers `find_room_for_pair` / `has_compatible_room` are the single source of truth. **A room that NAMES the species beats an open one, always** — `find_room_for_pair` does two passes, and an open room (empty `allowed_species`, meaning a type nobody has claimed) is only used when nothing explicit will have them. Without that pass one unclaimed custom room type swallows every adoption in the park. See `dev/room_is_for_smoke.py`.
- **Saying who a room is FOR always writes to the SPECIES.** `compatible_room_types` is the single source of truth, and the room's own `allowed_species` is re-derived on every load by intersecting with it — so writing the room alone is erased on the next command. `let X live in <room>` and the room-type editor's "which animals live here" both go through `tff_room_author.add_room_type_to_species` / `remove_room_type_from_species`. Removal refuses to leave a species with no home at all.
- **Pairs are forever, until death.** `relocate` doesn't touch `pair_id` or `last_breed_per_pair`. Both halves keep their `pair_id` regardless of where they go. Only true wild emigration (death) calls `_release_partner`. (the keeper has flagged lifelong monogamy for everything as misrepresentative — most animals don't. The intended shape is a per-species `pair_bond` word (`life` / `season` / `none`) in the species JSON, not a code rule. Not built; see the bonding note below for why it's much easier now than it was.)
- **The bonding clock is ONE number on each creature (`bonding_seconds`), not a timer per couple.** It runs while there's somebody in the room they could actually pair with, holds where it is when there isn't, and is popped when they pair. Both halves must have waited out `pair_formation_seconds`. **Never go back to a couple-keyed map**: the park used to keep a timer for every couple who *could* form, which is the square of the room — a room of six kept nine, and one generation coming of age in a room of 837 produced **171,976 timers and a 10.3 MB save**, at 1.2s per command, on top of a heartbeat paying the same every 5s while holding the lock. They all held the same number (every couple's timer started when both became eligible and advanced by the same delta), and the matchmaking was done at the end by list order, so the cross-product distinguished nothing. Two glitches went with it: moving a creature wiped its progress *and its partner's*, and losing whoever you waited alongside reset you to zero. Because the clock now travels with the creature and dies with it, none of the purge paths (`_release_partner`, `_purge_species_from_state`, `_purge_room_type_from_state`) need to prune it. `progress_friendships` next door already worked the sampled way; this brought bonding into line. Guarded by `dev/bonding_smoke.py`.
- **Species ↔ room-type relationship is one-sided on disk, two-sided in editors.** `species.compatible_room_types` is the **single source of truth**; `room_type_compatible_species(type_id)` scans `SPECIES_DATA` on demand for the reverse view. The legacy `compatible_species` field on room-type JSONs is ignored at read time. Room-type editor's checklist writes back to species JSONs.
- **A creature remembers which stage of life it's in** (`stage`, and `stage_seconds` for how long), out of its own animal's list. Never work it out from age. `tff_engine.stage_of` reads it, `grow` is the only thing that moves it along, and `begin_life` starts a newborn. Somebody from an old save, with a `mature_at` or with nothing, is put in the stage they were in the first time they're loaded.
- **Content authoring deliberately NOT exposed to a kin from the hearthkin bridge** because a kin authoring content would change the shared `user_data/`. Each kin would need its own full data sandbox for that; not built.

## The multiplayer server (multi-user parks)

- One process owns the save so commands serialize under one lock (no file-locking, no clobber; proven with 12 simultaneous players).
- **The server has a heartbeat** (`tick_world` + `Heartbeat` thread) that runs the world. Without it, only command-load advanced time and auto-breed took an hour to fire. Root cause of "I see no breeding, nobody's kept." Mirrors on_tick (age, meter-decay, bond, auto-breed on interval, births, life-stages, elder-produce, **den_homecoming**), capped at 48 game-hours/beat.
- **The heartbeat MUST call `den_homecoming_pass`** or litters stick in the den.
- **`host.bat` never bound anything but localhost.** `play.pyw`'s host mode binds `0.0.0.0` — this is what makes "kins and friends can join" true.
- **The server persists a feed** to `<save>.feed.jsonl` via `tff_feed.append`. Mine it (`stuck` flag included) as the primary bug-finding loop.
- **`user_data/*.aliases.json`** = per-player room nicknames. `remember Indoor 1 as the cat cottage` (personal, never broadcast); rewritten to real names BEFORE the engine sees them, so players never collide.

## The hearthkin bridge (park keeper mode)

- A kin plays via `park_keeper.py` in the hearthkin checkout — text-in/text-out bridge. A kin sees the park + one salient move, replies in-voice with a `> command` on the final line, which runs through `tff_play.command`; result feeds back as ground truth.
- Per-kin `park` config value (`off|chat|keeper`). `keeper` = cron wake-ups become park turns. `chat` = a `>` line in normal chat runs.
- **Kins play far better by plain text-out than tool calls.** Parse a `>` line; `think:false` load-bearing for the reasoning distills — the tff structured-call tool was the stumbling block.
- **Creature sex is stored "M"/"F"**, not "male"/"female". A small model fixates unless you feed its own action results back and tell it not to repeat a refused move.

## The stale-server trap

**The keeper plays via a running SERVER + console.** The server is a long-running process — code edits need a **`tff_server.py … --port 8765` restart** to take effect; sound edits need a **console relaunch**. `reload` re-reads content (species JSONs, park_words, announcements) but not Python.

Before diagnosing a bug from a transcript: **check commit time vs. when the server last restarted.** Multiple "my fix didn't work" scares have been stale in-memory code. Newer creatures in the same transcript acting correctly (right names, right corpus) is how you can date the restart. Their names being wrong-species-blends is the giveaway that the wrong CORPUS was in memory.

