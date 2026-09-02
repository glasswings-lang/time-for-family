# The silent-announcement audit — status, 2026-09-02

> **Read this before touching any of the messages listed below.** This is a
> live checklist, not a finished report. If you fix or confirm one, move it
> to the right section and say how you checked — the method matters as much
> as the answer, because guessing wrong here already happened once tonight
> (see "How this started").

## How this started

The keeper asked for every message `dev/orphan_messages_smoke.py` (`ALLOWED_ORPHANS` is **40**) flags as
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

## Fixed 2026-09-02 — found by playing, not by the orphan list

- **`room_edit_species_kept`** (new key). Not an orphan at all — the
  opposite. Taking an animal off a room type's guest list KEEPS it when
  that room is its only home, deliberately and rightly, and said nothing
  about it. `remove_room_type_from_species`'s own docstring has always
  said the False comes back "so the caller can say so"; no caller ever
  did. Guarded by `dev/room_guest_list_kept_smoke.py`. This is the shape
  the orphan list cannot see: the silence was in the CODE, not in an
  unused template.

## Confirmed a real, unfixed gap — do not mark safe

- **`room_type_deleted`, `room_type_deleted_with_purge`** — `remove <room>`
  removes one room instance; there is still no way to delete a whole room
  *type* definition by typing anything. `room_type_delete_impact` (the
  safety check) is built and tested; nothing calls the actual deletion.

## Checked 2026-09-02 by TYPING at a live park — all 13, none a gap

Driven over `tff_server.py` on a scratch port, one line at a time, whole
replies read. Every one turned out to be a leftover with a living
equivalent, or to have no typed route at all. **Nothing broken was hiding
among them** — the old "GUI leftovers" hunch was right; it just hadn't
been checked, and now it has.

| Key | What actually speaks, confirmed by typing |
|---|---|
| `expecting_on_launch_summary` | `rooms_overview_expecting_when` (`tff_play_looking.py:1003`). Both front doors run `look` first, so the launch view carries it — and richer: "Expecting: 1 pair is going to have babies - the first in about 18 minutes." **Seen on screen**, after breeding a pair. |
| `breed_all_resting_one` | `breed_resting_when`. Typed with exactly one resting pair — the dead one would have read "Pair p1103 is resting", a raw id. |
| `build_no_type` | `build_which`, from bare `build`. |
| `refill_no_rooms` | `care_here_park` (bare forms) / `refill_no_meters` (named meter). Tested standing in a park with **zero rooms** — the exact state it was written for — and it still can't fire. |
| `rooms_overview_header` | `rooms_overview_title` + the paginator's own `(N):`. Proved by rewording both in `announcements.txt` and restarting: one reached the screen, the other did not exist. |
| `slot_added_commons` | `expand_added`. Its siblings `slot_added_treasure`/`_object` ARE live — typed both branches. |
| `species_pair_welcomed_to_room` | `adopt_welcomed`. Walked the whole authoring → room → adopt path; the same key fires for a brand-new species as for a shipped one. |
| `room_edit_allowed_changed` | the generic `room_edit_saved` confirmation. |
| `room_edit_creatures_moved` | nothing — and it describes something the code now deliberately REFUSES to do (`tff_room_author.py:366` won't strand a species). Good that it's dead. |
| `select_creature`, `select_species` | nothing: `select`, `choose`, `pick` are not verbs the park knows. |
| `new_game_started` | nothing: `new`, `start`, `restart` are not verbs either. |
| `announcements_saved` | nothing: `edit` takes critters, rooms and settings — there is no announcements target, and the wording is hand-edited in the file. |

**One correction recorded on purpose.** `expecting_on_launch_summary` was
first written up here as a real gap, on the strength of a grep showing the
function named in its own comment does not exist. That part is true and the
comment is still wrong — but the conclusion was not. The information is
spoken at launch under a different key. **A missing producer is not the same
as a missing feature**; check what the player is actually told before
calling anything a hole.

## If you hand-test these, read this first

A park started on a scratch save file is **not** a sandbox. The save is
separate; `user_data/types/` and `user_data/text/` are **shared with the
keeper's real park**. Editing a species or a room type "in a throwaway"
edits hers — this session set cat's pregnancy to 20 minutes, took `indoor`
away from brownies (she has four living in one), and added three invented
animals to her list before noticing. All restored, but the smokes use
`dev/_sandbox.py` for exactly this reason and a live server has no such
thing. Type at a live park to READ; use a smoke to write.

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
   `ALLOWED_ORPHANS` to match — it will tell you the new number. It is **40**
   today.
