# The silent-announcement audit — status, 2026-09-02

> **Read this before touching any of the messages listed below.** This is a
> live checklist, not a finished report. If you fix or confirm one, move it
> to the right section and say how you checked — the method matters as much
> as the answer, because guessing wrong here already happened once tonight
> (see "How this started").

## How this started

The keeper asked for every message `dev/orphan_messages_smoke.py` flags as
unreachable to be checked individually — not category-guessed. One early
guess (auto-breeding) turned out to be wrong: it already worked, under a
different key, and treating the guess as fact would have wasted real work.
After that, nothing on this list gets marked safe without checking the
actual vocabulary (`tff_vocab.verb_word_map()`) and/or the real call chain,
not the shape of the key name.

**A finding is not "safe" just because a comment says it's deliberate.**
Two of the three real bugs found tonight (elder production, the expecting-
room warning) were guarded by exactly that kind of comment, and the
comment was wrong both times. Check the actual code path before trusting
an old rationale, including one written earlier in this same file.

## Fixed tonight, committed, live-tested

- **`autobreed_park_on`/`off`, `autobreed_room_*`** — turned out to already
  work. `auto_breeding_off`/`_on` (different, older keys) are genuinely
  dead debris from a smaller earlier attempt; safe.
- **`time_paused`, `time_resumed`, `time_already_paused`,
  `time_already_running`** — built from scratch (`pause`/`resume` didn't
  exist at all). Commit: shrink/remove/pause-resume session.
- **`remove_which_room`, `remove_occupied`, `remove_done`** — `remove
  <room>` built from scratch, refunds materials.
- **`sanctuary_arrival_one`, `sanctuary_arrival_many`** — wild emigration
  was never firing at all (one call site, always zeroed chance); disabled-
  retiree sanctuary arrivals were computed and thrown away. Both fixed;
  see `docs/design/the-next-big-pieces.md` for the still-open heartbeat
  question this surfaced.
- **`elders_produced`, `elders_produced_offline`** — computed on both
  clocks, discarded on both. "Shown by the inventory" (the old excuse)
  doesn't hold up: a produced item is a bare count indistinguishable from
  something dug up.
- **`expecting_no_room_one`, `expecting_no_room_many`** — the function that
  computes this had zero callers anywhere, not just a discarded result.
  Also reworded: the original template used a raw internal pair id.

## Confirmed genuinely safe (checked, not guessed)

- `species_saved`, `species_added`, `species_added_with_seed`,
  `species_deleted`, `species_deleted_with_purge` — real text-authoring
  flow exists (`tff_play_authoring.py`), uses `edit_done`/`make_species_*`
  instead.
- `settings_saved` — real flow uses `settings_changed`.
- `creature_renamed_saved` — real flow uses `creature_renamed`.
- `room_type_saved` — *converting* an existing room's type is covered by
  `room_edit_type_changed`. **Not checked: creating/naming a whole new room
  TYPE separately from converting one room.** Don't assume this covers that
  too.
- `pet_no_response`, `pet_with_response`, `pet_den_done`, `pet_den_empty` —
  real petting flow uses `pet_everyone_*` and per-species response text;
  den-petting has its own live, working (differently-worded) path.
- `birth_kept_in_room`, `birth_spilled_denies`, `birth_spilled_full`,
  `birth_to_den`, `birth_to_village_no_room`, `birth_to_village_no_space`,
  `welcome_home`, `creature_came_home`, `village_villagers_added` — all
  debris from the den/village redesign (see CLAUDE.md's project history);
  live equivalents are `den_young_ready_*`, `den_young_to_wild_*`,
  `den_young_to_village_*` in `tff_play_news.py`.
- `meter_low_returning_one`, `meter_low_returning_many` — genuinely safe,
  and for a real reason: `refill_meter()` is the *only* place a meter ever
  goes up, and it's always called directly from the player's own
  feed/clean/refill command, which already confirms it. A separate
  "it recovered" line would be pure noise.

## Confirmed a real, unfixed gap — do not mark safe

- **`room_type_deleted`, `room_type_deleted_with_purge`** — `remove <room>`
  removes one room instance; there is still no way to delete a whole room
  *type* definition by typing anything. `room_type_delete_impact` (the
  safety check) is built and tested; nothing calls the actual deletion.

## Still fully unchecked — 13 left

`expecting_on_launch_summary`, `breed_all_resting_one`, `build_no_type`,
`refill_no_rooms`, `room_edit_allowed_changed`, `room_edit_creatures_moved`,
`rooms_overview_header`, `select_creature`, `select_species`,
`slot_added_commons`, `species_pair_welcomed_to_room`, `announcements_saved`,
`new_game_started`.

`select_creature`/`select_species` and `announcements_saved`/
`new_game_started` are the most likely to turn out to be genuine GUI-only
debris (listbox selection, a menu save-confirmation) — but "likely" is not
"checked," and this file exists because that distinction mattered tonight.

## How to check one

1. `grep -rn '"<the key>"' *.py` across the live modules (not `dev/`, not
   `old-engine/`) — does anything besides `tff_announcements.py` name it?
2. If not: find what a player would actually type to reach that event, and
   check it against `tff_vocab.verb_word_map()` or the real phrasings files
   — not against what sounds like the natural phrase.
3. If there's a live equivalent under a different name, that's what makes
   it safe — name the equivalent here, don't just say "probably fine."
4. If the function that would produce this is never called at all (not
   just its result discarded), that's the `expecting_no_room` shape — worse
   than a discarded result, and worth flagging clearly as such.
5. Run `python dev/orphan_messages_smoke.py` after any fix and lower
   `ALLOWED_ORPHANS` to match — it will tell you the new number.
