# Layout -- what is in which module, in detail

<!-- Split out of CLAUDE.md on 2026-08-26. The root file had grown to
447 lines and 10,707 words, and the single most important fact about this
project -- that the keeper cannot read code -- was line 63 of 447, one
bullet in a wall. Anthropic's own large-codebase guidance says a root file
should hold "pointers and critical gotchas" and that "everything else
becomes noise". This is the everything-else, kept in full. -->

## Layout

**The wxPython GUI is GONE, not merely deprecated.** `time_for_family.pyw`,
`tff_panels.py`, `tff_editors.py` and `tff_dialogs.py` were deleted in
`a341aa3` ("retire the wxPython GUI; keep the console-first paths"). This
section described them as live for some time afterwards, which is how a
session can plan a week of work against four files that do not exist —
**check the file is on disk before believing any layout note, including this
one.**

What survives that imports wx is **892 lines in three files**: `play.pyw`
(274), `tff_console.pyw` (450), `tff_sound.py` (168). TFF is a MUD with one
input line and a transcript. `dev/ui_smoke.py` still exists and still passes,
but it now builds only the launcher — it no longer guards a GUI, because
there isn't one.

**The shelf pattern survives in exactly two places**, not seven:
`tff_engine` pulls `tff_announcements` (line ~948), and `tff_play` pulls
`tff_play_authoring` at the very END of the file (line ~12617, via the
explicit `_AUTHORING_NAMES` list). The pattern is `import X` +
`globals().update(...)`, which copies even the single-underscore helpers a
plain star-import skips, and **shared shelves come across as references to the
SAME objects**, so an in-place reload anywhere is visible everywhere.

**Never rebind a shelf with `=`; mutate it** (`.clear()`/`.update()`/`[:]=`).

**The core three:**

- `tff_engine.py` — the **game brain**: world state, creatures, breeding, aging, rooms, time, save/load, content loading (`load_types`/`load_text_assets`/`ensure_user_data_dir`), text/name helpers, needs (`declared_needs` / `species_needs` / `decay_creature_needs`), and the **player-action cores** (`rename_creature`, `add_villager`, `set_auto_breeding`, `apply_settings`, `plan_room_retype`/`apply_room_retype`). **No wxPython, no sound, no NVDA** — runs fully headless. This is what a headless AI player drives.
- `tff_announcements.py` — the **words**: `DEFAULT_ANNOUNCEMENTS` (every player-visible line), `_ANNOUNCEMENT_DOCS`, the live `ANNOUNCEMENTS` shelf, `format_announcement`, load/write helpers. **Zero imports, zero engine dependency** — `load_announcements(text_dir)` takes the text directory as an argument. `ANNOUNCEMENTS` is the same dict object across every module that holds it.
- `tff_sound.py` — **sound + the screen reader** (NVDA; VoiceOver on a Mac, Orca on Linux, and `name_box`, which names the text boxes for those two): chime synthesis (`synthesize`/`ensure_sounds`/`play_sound`) and NVDA controller client (`nvda_speak`, a `ctypes` call straight into `nvdaControllerClient64.dll` — note this is a bare Win32 export and owes nothing to wx). The mute flag (`SOUND_MUTED`) lives here with its only reader; front-ends toggle it through `set_muted()`/`is_muted()`.

**The text/multiplayer layer:**

- `tff_play.py` — the **text adventure** over `tff_engine`. Front door: `command(save_path, text)` parses one plain-English line and dispatches to verb functions (`look`/`adopt`/`dig`/`build`/`move`/`care`/`breed`/`rename`/`expand`/`convert`/`autobreed`/`reset`/`reload`/`edit`/`make`/`tidy`, plus catalog verbs `species`/`rooms`/`meters`). Each loads the save, advances time, acts via the engine cores, saves, returns plain English. Forgiving parsing (articles/prepositions stripped, numbers picked out, unknown commands answered with a hint — never an error). Uses `park_words/` files for vocabulary; announcements come from `announcements.txt`.
- `tff_play_core.py` — the **plumbing `tff_play` stands on**, split out 2026-08-04 when that file reached 12,422 lines: `_say`, the editable word files, word/list shaping, matching a typed word to a real room / animal / species, paging, and the `_DidYouMean` / `_Ambiguous` signals. 149 names that 186 of the 370 remaining ones use. `tff_play` imports it back wholesale, so **no call site changed and none needs to**. **`__all__` is load-bearing** — nearly every name here starts with an underscore, which `import *` skips, and without the list the import silently brings across nothing (it failed on 39 of 57 smokes, which was the good version of that mistake). The direction is one-way: this module never reaches back into `tff_play`. **Loading/saving and the turn machinery came out on 2026-08-24** into `tff_play_turn.py` — this file used to say they "cannot be separated by moving code", and that reading was backwards. They do not need separating FROM EACH OTHER; they are one kind of thing and travel together, DOWNWARDS, underneath the verbs. Every earlier attempt lifted verbs out and left these above them, so every verb reached back up. `command` stays here as the front door and now ASKS (`begin_turn`/`end_turn`/`forget_parks`) instead of poking a shared counter across a module boundary.
- `tff_rules.py` — **one reader for every rule file**, added 2026-08-24. Reads the SHAPE every rule file already uses (comments, blank-line blocks, a name, `label: value` lines) and hands back plain blocks; it knows nothing about needs or relations, because that part genuinely differs. Also `ladder_key` (which rung a number sits on) and `problems()` (what `check my rules` says). **PURE** — no filesystem, no engine import, the field map passed in — so importing it cannot touch anybody's `user_data`. It replaced `_parse_needs_text` and `_parse_family_text`, which were the same parser written twice.
- `tff_play_turn.py` — **the park for the length of one turn**, and when to write it back. `_load`/`_save`/`_save_later`/`_save_time_later`/`_flush_deferred_saves`/`flush_park` plus the eight module variables they share. Sits BELOW every verb, so nothing reaches back up for it. Reach the engine through the MODULE (`tff_engine.save_state(...)`), never `from tff_engine import save_state` — a bound import takes a private copy and steps out of the door everything else watches through (caught by `play_smoke` within an hour of the module existing).
- `tff_play_where.py` — **where you're standing, and what you were in the middle of.** The second bucket (2026-08-26). Everything here belongs to the PLAYER rather than to the park: which room / village / den you're standing in (`_here_from_state`/`_here_room`/`_here_kind`/`_set_here`), the words a player may call those places (`_load_place_words`, `_resolve_place`, `_place_kind_only`), and the half-finished question the game is holding for you (`get_player_state`/`set_player_state`/`awaiting_answer`). All per-player, all read at the start of a turn and written at the end of it.
- `tff_play_who.py` — **working out who, or what, you meant.** The third bucket (2026-08-26). Every resolver and every did-you-mean: creatures, rooms, room types, groups, place-scopes, and a room's care meters. **The meter resolvers are here, not with `care`** — `care` is what *asks*, but "which meter did you mean" is the same question as "which cat did you mean", and sorting by SUBJECT rather than by caller is the entire point. Scattering that question across the verbs is how this codebase once ended up with one name-matching fault living in three separate copies.

**The order these came out in was MEASURED, and the handoff's recommendation was wrong.** `docs/design/sorting-the-marbles.md` said do `care` first because it is biggest. Care reaches up into both of the above; lifting it first would have left those reaches pointing back UP into `tff_play`, which is exactly what both earlier splits did and the reason the file is tangled rather than merely large. Before `tff_play_where` came out, `tff_play_who` reached back up nine times; afterwards, **zero**. Size is not the ordering; dependency is. **Measure before you cut.**

**A word-file reader wanted by more than one bucket goes DOWN to `tff_play_core`, not sideways.** Eight came down on 2026-08-26 (`_load_grouping_words`, `_load_view_words`, `_number_words`, `_little_words`, `_joining_words`, `_load_everywhere_words`, `_is_everyone_word`, `_meter_label`). Four that only the resolvers use travelled WITH them. Which was which was measured, not judged. Same rule sent `_session_key` down out of `tff_play_authoring` (player identity is not a walkthrough question) and `_cap` down out of the verbs.

- `tff_play_describe.py` — **one sentence about one creature** (2026-08-26). The line you see in a room list, in `look at <name>`, in a group listing and in the needs report — four places in three verb buckets, so it sits underneath all of them. Small on purpose; it is NOT "the looking bucket", which is still to come.
- `tff_play_care.py` — **looking after them** (2026-08-26): petting, refilling, and how it feels to be tended. The first VERB bucket out. The three-way fork (`affection` / `meters` / `both`) is a RULE, not a mess — room meters and creature needs are deliberately separate systems, so a care verb must declare which it touches; a design note once predicted wrongly that it would collapse into a lookup. **The rule in here that is easiest to break: you reach what is where you are.** Affection needs you in the room; refilling across the park does not. Gating only the affection-only mode once let `care for everyone in the owl roost` cuddle 187 owls two rooms away while `pet` correctly refused.

**`care` is the worked example of measuring before cutting.** The handoff said do it FIRST because it was biggest. Measured, it reached up into **18** things. After `tff_play_where` came out: 4. After `tff_play_who`: 2. After `tff_play_describe`: **0**. Size is not the ordering; dependency is, and the measurement costs ten minutes.

- `tff_play_breed.py` — **new arrivals** (2026-08-26): pairing, litters, autobreed. Measured at ZERO reaches back up before it moved. Two rules that are easy to break: a litter bigger than one turn answers NOW and delivers after (not a cap — every litter still happens), and breeding a big room must stay LINEAR in the pairs (the couple-keyed timer map once produced 171,976 timers and a 10.3 MB save).
- `tff_play_catalogs.py` — **what KINDS of thing exist** (2026-08-31): species,
  room types, meters, and the letter-by-letter browser that keeps those lists
  readable. The line that draws the bucket: `list cats` rounds up YOUR cats and is
  looking; `list species` says what a cat IS, beside gryphons you have never
  adopted. **Zero reaches up, before any preparation** — the cleanest bucket lifted
  so far — and taking it halved the next one (`looking` went 14 reaches → 7).
  `_CATALOG_MAX` travelled WITH it: all four of its users are in here, so it was
  never a shared constant, just this bucket's own marble before the bucket existed.
  **Found by nearly losing one of its marbles** — `_room_types_catalog` was drafted
  into `tff_play_build` because it lists kinds of room, and taking it back out
  raised the question of what the other three were.
- `tff_play_settings.py` — **the numbers the park runs on** (2026-08-31): showing
  them, walking you through changing one, turning "four times slower" into a value.
  A bucket only because `_settings_overview` would not leave `looking` cleanly — it
  dragged two settings helpers with it, the same signal `_room_types_catalog` gave
  an hour earlier. **Twice in one session a marble that would not come cleanly was
  the handle of an unnamed bucket.** Zero reaches, once paging had gone down.
- `tff_play_looking.py` — **every view of YOUR park** (2026-08-31): a room, the
  whole park, a group, meters, bonds, the memorial, the ambient line. The biggest
  bucket, and it went LAST on purpose. It reached up **19** times in the morning
  and **0** by the time it moved — without one line of it being touched. Catalogs
  out took it to 14, paging down to 7, settings out to 0. `is_look` stayed behind:
  it is the only thing wanting `_LOOK_VERBS`, and that constant lives in a block
  whose comment forbids splitting it. `_AMBIENT_LAST_WINDOW` came, and is safe to
  star-import only because it is mutated and never rebound — two smokes clear it
  through `tff_play`.
- `tff_play_going.py` — **moving yourself, moving them, the shape of the park**
  (2026-08-31): `go to`, `leave`, `where am I`, `where can I go`, moving a group,
  and areas. Reached up 6 in the morning — four of them looking's — and **1** by
  the time it moved, which travelled with it. `_match_area_phrase`,
  `_match_put_room_in_area` and `_match_area_making` stayed behind despite looking
  like area code: all three are called only by `_run_command`, and one wants
  `_MOVE_VERBS` out of the do-not-split constant block. Dispatcher marbles in an
  area coat.
- `tff_play_frontdoor.py` — **what was typed → something the parser can read**
  (2026-08-31): spelling fixes, politeness peeling, whole-line question forms, the
  `phrasings.txt` rewrites, multi-word verbs, and `_phrase_check` — the gate that
  makes a broad rewrite rule safe by asking the game's own resolver for each slot.
  Two helpers went down on the way: `_known_verb_tokens_now` to `tff_play_core`
  (three consumers), `_resolve_gift_item` to `tff_play_who` (which is "who — or
  WHAT — you meant", so a thing-resolver was always one of its own).
  **A real bug lived in the gate**: the `<thing>` branch called
  `_resolve_gift_item(state, p)` for a resolver taking `(phrase, stock)`, the
  AttributeError was swallowed by the function's own `except Exception: return
  False`, and so every `<thing>` rule silently never fired. Guarded by
  `dev/thing_slot_smoke.py`. **A broad `except` around a resolver turns a crash
  into a wrong answer, and a wrong answer in a gate is invisible.**
- `tff_play_switches.py` — **on and off** (2026-08-31): `mute ambient`,
  `ambient off`, `autobreed on`, and teaching the park your own word for a switch.
  The smallest bucket, and a complete idea with a clean edge: "which thing, and
  which way" is not looking, not settings (those are numbers you edit), and not
  the dispatcher. Zero reaches. Hands a switch that turns out to be a NUMBER over
  to `tff_play_settings`.
- `tff_play_sound.py` — **which cue goes with a reply** (2026-08-31): the smallest
  module after switches. `_reply_is_nonaction` is the load-bearing half — a cue that
  says "done!" over the words "I couldn't find that" is worse than silence, and on a
  screen reader worse again, because the cue lands before the sentence. Stayed in
  `tff_play` only because it wanted the verb-group frozensets, which moved to the
  floor rather than being split.
- `tff_play_verbs.py` — **the verbs with no siblings** (2026-08-31): `adopt`, `dig`,
  `give`, `let … live in …`, `convert`, `things`, `check my rules`. **Grouped by what
  they are NOT**, which is a weaker reason than any other bucket has, and is said so
  in its own header. Zero reaches — a bucket can be well-separated and still weakly
  NAMED, and only one of those two is measurable. If two of these grow a family, they
  should leave and take it with them; `adopt` is the likeliest.
- `tff_play_teaching.py` — **the park learning your words** (2026-08-31): `teach`,
  `forget`, `my words`, `vocab`, and the lists the park offers after a miss. The
  bucket closest to the project's reason for existing — it is what makes *words are
  the keeper's* true at runtime rather than only in a file. Three lead-word readers
  travelled with it (no caller outside); `_load_answer_words` went the other way,
  down to core, because the dispatcher's yes/no words wanted it too. **The test is
  who ELSE calls it, never where it happens to sit today.**
- `tff_play_news.py` — **what happened while you were away** (2026-08-31): the
  feed-line builders, `_park_news` that assembles them, and `_away_report` which
  decides whether enough time has passed to say anything. **13 functions, 614
  lines, zero reaches** — it had been written off as "residue" in the plan and was
  never measured; measured, it was bigger than three of that day's buckets and
  cleaner than any of them started. Only the dispatcher calls in, which is
  downward. **The rule in here that is easy to break: aggregate, never one line
  per creature** — `_cap_names`/`_FEED_NAME_CAP` are what stop a busy park's news
  flooding NVDA's queue. `format_announcement` is reached through
  `tff_announcements`, which defines it, not `tff_engine`, which only re-exports it.
- `tff_play_build.py` — **building rooms** (2026-08-31): making them, growing them,
  shrinking them, and deciding what you spend. Chosen next by MEASUREMENT, not size:
  it reached up into `tff_play` for **2** names against going's 6 and looking's 19,
  and both were word-file readers rather than verbs. Those two
  (`_load_amount_words`, `_load_paying_words`) went DOWN into `tff_play_core`,
  because `_parse_count_suffix` wants them too and a reader two buckets need belongs
  under both. `_room_types_catalog` deliberately stayed behind — it is a catalog,
  sharing `_CATALOG_MAX` with three others. Verified by playing build/expand/shrink
  on a park with real rooms and materials, old code against new: byte-identical.
- `tff_play_name.py` — **names** (2026-08-26): giving one, checking it's free, tidying the ones nobody chose. Also ZERO reaches. A collision check must be exactly as loose as the matcher it protects — room lookup is article-agnostic via `_name_key`, so a raw-string `_name_taken` compare refuses names that would resolve fine.

- `tff_species_author.py` / `tff_room_author.py` — the text-side content-authoring layer. `build_and_write_species` / `build_and_write_room_type` / `update_species` are the safe editor cores.
- `tff_console.pyw` — the MUD console (one input line + scrolling transcript, drives `tff_play.command`, speaks replies via NVDA, Up/Down history). Plays local OR remote (`--server URL --password S --name N`).
- `tff_server.py` + `tff_client.py` + `tff_feed.py` + `tff_aliases.py` + `tff_carer.py` — password-gated multiplayer server, shared feed, per-player room aliases, keeper-carer opportunities.
- `play.pyw` — one launcher, pick a mode (solo / host and play / join someone). Replaces `play.bat` / `host.bat` / `join.bat` (the latter two deleted; `play.bat` survives only as fallback).

**Content layout:**

- `assets/sounds/` — the keeper's own recordings (not synthesized chimes). `ensure_sounds` only writes a file if it's MISSING, so it never overwrites them.
- `assets/text/`, `assets/types/` — **factory** copies of modder-editable content. Read-only after first launch.
- `user_data/text/`, `user_data/types/` — **live** copies. On first launch `ensure_user_data_dir()` copies the assets/ trees here; from then on every read and write goes through user_data/. Path constants `TEXT_DIR`, `TYPES_DIR`, `SPECIES_DIR`, `ROOM_TYPES_DIR` all point under user_data/. `ASSETS_TEXT_DIR` / `ASSETS_TYPES_DIR` are read-only originals; only `ensure_user_data_dir()` reads them.
- `state.json` / `<save>.json` — saved game state, auto-saved as the player plays. The keeper's live park is `user_data/server_park.json` (multiplayer host); solo saves live in the project root or per-kin dirs.
- `park_words/*.txt` — hand-editable vocabulary for the text parser. `_load_*_words()` helpers read them; `_DEFAULT_*` in code (and the tables in `tff_vocab`) are the seeds. ~36 files; `docs/MODDING.md` lists them all with examples. Note `critter_fields.txt` / `room_fields.txt` carry BOTH halves of a field's vocabulary — the first word listed for a key is the one the game prints back, so a translation moves the menu too. Don't reintroduce a separate label list.

**Shipped content:**

- 13+ species (cat, dog, rabbit, chicken, fish, bird, brownie, hamster, hedgehog, mossling, mouse, snail, sprite, + more added over time) each with JSON specs in `user_data/types/species/` (loads) and `assets/types/species/` (factory) plus complete 7-file text-pool dirs. **All 13 ship a `needs.txt` as of 2026-08-21** — fish's is deliberately empty (a restful animal is a design choice, and a park where every creature wants something is a park you stop opening). There is no top-up for these; see `dev/needs_not_a_list_smoke.py`.
- 5 shipped room types: indoor, outdoor, aquatic, aviary, glade.
- **Empty-by-default first launch.** A brand-new save auto-opens the SpeciesDialog: list of loaded species, four actions (bring home / edit / delete / create new). Anti-completionism: no "install all," no counts, single-species detail-on-select. Re-openable any time from File → Species.
- The keeper's `user_data/` is **gitignored** — its custom critters/rooms/wording are local to its park, not committed.

