# Time for Family (TFF)

Python cozy creature-park sim. Players adopt and care for animals across rooms (indoor / outdoor / aquatic / aviary / glade / modder-defined), watch them mature, pair, breed, age into elders, produce items.

**One front door:** `tff_play.command(save_path, text)` — the text adventure, the keeper's interface, driven from `tff_console.pyw` or over the multiplayer server. The wxPython GUI was retired on 2026-07-14 and **its modules were deleted in `a341aa3`**; `time_for_family.pyw`, `tff_panels.py`, `tff_editors.py` and `tff_dialogs.py` are not on disk. There is no GUI to converge with and no GUI to keep working — everything goes text-first because text is all there is.

**Where to look for what:**

- **This file (`CLAUDE.md`)** — live rules that would still bite you today.
- **`docs/MODDING.md`** — modder-facing reference. Keep in sync when species / room-type / text-pool schemas change.
- **`docs/design/`** — design docs for ongoing work. **These are Claude-written notes for the next Claude, not documents the keeper authored.** Never present one back to the keeper as their own work, or cite one at them as though it settles something — the decisions in them are the keeper's, the prose and the recommendations are not. Confidence in Markdown is not evidence.
- **`docs/design/what-survives-without-a-model.md`** — the plain inventory: what
  The keeper can still do with no Claude available, what stops being possible, and
  the order of work that moves things across that line. Part 1 is fact, Part 2
  is arguable, Part 3 is what to hand someone picking this up cold. **Read it
  before deciding what to build next** — it is the reason most of the queue is
  the shape it is.
- **`docs/design/reading-an-old-play-log.md`** — **read this before replaying
  the stuck log.** A stuck line can be a bug, a thing fixed weeks ago, another
  player's turn (the log records no `who`, and seven have played that park), or
  a word the keeper can simply teach. Also the three ways a session mismeasured
  it while getting that wrong.
- **`docs/design/what-each-smoke-guards.md`** — the long account behind every
  smoke, moved out of this file on 2026-08-21 when it had grown to 56% of it.
- **`docs/design/rooms-that-are-places.md`** — why a room is a concept and
  not a space, and what a house would be. The keeper, 2026-08-22: *"there's huge
  levels of abstraction between this is a room and this is a space."* The one
  missing brick is that **a room cannot hold anything** — everything else
  (decorating, a cat post that means something, houses per player) stands on
  it. Also: a house is not a floorplan, it is an area with an owner, so drop
  measuring entirely; and permission stopped being the wrong shape once the
  problem was named as SURPRISE rather than permission. **Withdraws piece 4 of
  the-next-big-pieces.md.** Nothing built.
- **`docs/design/parks-anyone-can-host.md`** — the horizon: a park hosted
  somewhere, an `.exe` console, https, and the security that has to come first.
  The keeper's decisions, written down 2026-08-21. **Not a plan** — read
  `the-next-big-pieces.md` for what's actually next. Carries two measurements
  worth knowing today: the server does not filter commands (the password is
  the only gate, and `reset` is behind it), and `tff_play.py` has grown back
  past the size that triggered its own split.
- **`docs/design/sorting-the-marbles.md`** — **read this before touching
  `tff_play.py`.** The handoff from 2026-08-24: what the rules work bought (and
  that it did NOT shrink the code, twice, having been promised it would), why
  the turn machinery had to come out first, the remaining verb buckets with
  measured sizes, and the verification method the keeper asked for — play the park,
  measure the noise floor, plant a bug to prove the diff bites. Also corrects
  three things earlier docs asserted and got wrong.
- **`docs/design/the-next-big-pieces.md`** — what's queued after the vocabulary
  work: navigation, species-as-text, room descriptions, per-species bond words.
  Written before the work, with the reasoning and the two open decisions. Read
  it before starting any of them.
- **`docs/private/project-history.md`** — untracked local archive of session-by-session work logs. Read when you need the reasoning behind an old decision. Not loaded per-session.

## Critical user context — read this before designing any UI

TFF has one primary keeper, and the rules below come directly from what they
have asked for and from sessions where ignoring it caused real harm. They are
requirements, not preferences. (Written generically on purpose: a repository
is a public place, and a person's access needs are theirs to disclose, not a
maintenance note's. The requirement is what a future session needs; whose it
is, is not.)

- **The keeper is a non-coder** — cannot read the code or the tests, and has no second reader to fall back on. Every player-visible word must be plain-text editable (`park_words/` files + `announcements.txt`), and **the smoke tests are the only safety net**. Any new feature MUST ship with smoke coverage.
- **A screen reader (NVDA) is the keeper's primary way of navigating.** Every UI must work via keyboard + screen reader. Numeric inputs use `wx.SpinCtrl` / `wx.SpinCtrlDouble` / `wx.TextCtrl`, not `wx.Slider` (Slider doesn't announce value changes on Windows under NVDA reliably; rapid arrow-key holds flood the announce queue). Buttons use `&Letter` mnemonics.
- **Cogacc (cognitive accessibility) is non-negotiable.** Plain language, ≤5 things per visible screen, every input field labeled, no jargon, **no pipe-formats in user-facing UI**. Symmetric add/remove. Help text in low-contrast gray below or above input groups.
- **Disability is a respectful representation feature, not a debuff.** This is design-load-bearing (see the comment at `maybe_disability()`). A creature with a disability can pair, breed, raise babies, take affection, age, and be adopted exactly like any other creature. **No mechanical penalty applies, ever.** The only place `cat["disability"]` is consulted is auto-emigration: disabled creatures stay in the village rather than auto-leaving for the wild. Modders write descriptions in `disabilities.txt`; shipped species default to `disability_chance: 0` and an empty pool. **Don't link disability to inbreeding-as-debuff framing** — the inbreeding multiplier raises the *roll rate* but doesn't change what disability *means*.
- **No more notebook tabs in the room navigator.** The room picker is now a `wx.ComboBox` (read-only, type-ahead) above a `wx.Simplebook`. Page changes flow through `MainFrame._select_book_page` which uses `book.ChangeSelection` (not `SetSelection`) so it doesn't yank focus. The combo-handler re-focuses the picker via `wx.CallAfter` after each swap so arrow-keying through rooms doesn't kick the user out. **Don't reintroduce a Notebook here** — tab-strip navigation through 12+ rooms was the cog-acc problem this redesign solved. (Small fixed tabs elsewhere — like the Settings dialog — are fine.)
- **All time is real time, no game-days.** Every age field on creatures and species is in real seconds (`age_seconds`, `elder_age_seconds`, etc.). Old saves and pre-redesign species JSONs auto-migrate via the backward-compat readers (`cat_age_seconds`, `species_elder_age_seconds`, `species_old_age_seconds`, `species_starter_age_range_seconds`). The legacy `seconds_per_game_day` setting is kept for migration only — don't expose it in Settings.
- **Aggregated NVDA announcements.** Any system that fires events about multiple creatures at once (life-stage transitions, wild emigration, sanctuary arrivals, settled, basket-ready) MUST aggregate into a single line when more than one fires in the same check. The pattern: pass a list to a `_announce_*` helper that picks `_one` vs `_many` template variants. Per-creature announcements at scale flood NVDA's UIA queue and freeze the screen-reader, just like the AppendText-per-chunk problem.
- **Don't AppendText per streaming chunk** — same NVDA flooding cascade as Hearthkin. TFF doesn't currently stream LLM output, but if it ever does, buffer and paint atomically.
- **Don't push the player toward content completionism.** No "install all" buttons, no completion counters ("X of Y species installed"), no progress bars on optional content. Show one option at a time, make pickers easy to dismiss without feeling incomplete, and don't surface counts of un-installed content. The keeper has described a strong completionist pull — optional rosters start to read as obligations. Treat that as a design constraint, not a quirk.
- **Mixed-species rooms are bad UX for this keeper.** Don't design features that encourage one room to hold multiple species. Prefer narrow `compatible_room_types` per species; lean toward species-specific room subtypes ("rabbit hutch") rather than broad shared rooms. This is why the make-a-room flow exists — a species should be able to have its own home.
- **Sensitive tone.** Keep responses gentle, warm, and plain — short kind sentences, not briefing-voice. Dense/abrasive delivery lands badly. Start soft.

## Design values to preserve

- **Cozy by default — no debuffs.** Creatures live full lives, every animal you adopt thrives, and the game doesn't punish neglect catastrophically. Avoid mechanics that introduce "things go wrong if you don't engage perfectly."
- **Modder-friendly storage.** All species, room types, and text pools are plain JSON / line-per-entry text files. Modders are first-class users — every UI editor writes back to those files, and players can hand-edit if they prefer.
- **A word file must work BOTH ways.** Taking your word IN is half a job; the park has to say it BACK. Several files ran one way for a long time and it is the worst failure shape in this project: you make the change, nothing happens, and the reasonable conclusion is that the whole system is broken. When you add a word file, ask what the park PRINTS for that thing, and make that come from the same file. `how_close.txt` and `describing.txt` are the pattern — a fixed set of tiers on the left (a rule), your word on the right. Guarded by `dev/two_way_words_smoke.py`.
- **Never hard-code a whole SENTENCE either.** The vocabulary guard only looks for bags of words; a prose sentence slips past it and past the announcement registry both. Register a key and say it through `_say`. Guarded by `dev/hardcoded_sentences_smoke.py`, which is a ratchet at 71 and may only go down.
- **Words are the keeper's; rules are code.** Any word/name/mapping a player might change goes in an editable text file BY DEFAULT — never hard-coded. `park_words/*.txt` is the pattern. Hard-coding vocabulary moves creative direction — the part the keeper CAN do — out of reach. See `feedback_vocabulary_belongs_in_text_files` in user memory.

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
- `tff_sound.py` — **sound + NVDA**: chime synthesis (`synthesize`/`ensure_sounds`/`play_sound`) and NVDA controller client (`nvda_speak`, a `ctypes` call straight into `nvdaControllerClient64.dll` — note this is a bare Win32 export and owes nothing to wx). The mute flag (`SOUND_MUTED`) lives here with its only reader; front-ends toggle it through `set_muted()`/`is_muted()`.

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

## Tests

Plain-Python smoke tests. All under `dev/`. Run whichever ones cover what you touched.

- `dev/headless_smoke.py` — the **engine**: content loads, adopt, save/reload, age, breed, build a room and decay it, and the player-action cores. Asserts no wx comes in with it.
- `dev/ui_smoke.py` — builds `play.pyw`'s launcher headlessly, so a file split can't break construction unnoticed. **It no longer guards a GUI** — the windows it was written for were deleted; it now overlaps `launcher_smoke` and is kept for the wx-import check.
- `dev/console_smoke.py` — the console survives a **stalled park**. One rule: the UI thread never calls the backend. Threshold 75%.
- `dev/play_smoke.py` — drives `tff_play.command` end to end, sandboxed. Every new text-layer feature ships coverage here.
- `dev/species_author_smoke.py` / `dev/room_author_smoke.py` — the text-side authoring flows.
- `dev/fumble_smoke.py` — a fuzzer with four moods proving `command()` never raises, empties, or walls.
- `dev/typo_forgiveness_smoke.py` — the forgiveness rules.
- `dev/did_you_mean_smoke.py` — every suggestion is answerable: contains "yes", and `yes` resolves it. Pins the invariant, not the wording.
- `dev/question_forms_smoke.py` — politeness words and normalisation.
- `dev/announcement_drift_smoke.py` — the top-up/refresh paths, and that a multi-line message survives the round trip. One entry is ONE line of `announcements.txt`.
- `dev/launcher_smoke.py` — `play.pyw` builds and each mode shows only its own fields.
- `dev/orphan_messages_smoke.py` — messages the game can no longer SAY. RATCHET: `ALLOWED_ORPHANS` is **48** of 642, and may only go DOWN.
- `dev/announcement_registry_smoke.py` — every `_say` key is shipped and documented, or it never reaches `announcements.txt`. RATCHET: must stay at **0**.
- `dev/hardcoded_sentences_smoke.py` — whole SENTENCES nobody can reword, the hole the other two ratchets can't see. RATCHET: `MAX_HARDCODED` is **71**, and may only go DOWN. Don't narrow the scan to lower it.
- `dev/lonely_absence_smoke.py` — an absence check that travels alone can't tell 'correct' from 'nothing happened'. RATCHET: **0** — a rule now, not a ratchet.
- `dev/two_way_words_smoke.py` — a word file must work in BOTH directions: taking your word in is half the job, the park has to say it back.
- `dev/name_beats_species_smoke.py` — a creature answers to their own name, even when it's also a species' name.
- `dev/species_questions_smoke.py` — making a critter asks about every one of the 24 editable fields. A field nobody is asked about is a field nobody knows exists.
- `dev/sandbox_guard_smoke.py` — every smoke calls `_sandbox.install()`, and calls it BEFORE importing the game.
- `dev/reworded_refusals_smoke.py` — the game still knows its own refusals after you reword them. Matched by message KEY, not by English.
- `dev/text_top_up_smoke.py` — shipped list additions reach an existing park without touching the player's edits; a deleted entry never returns.
- `dev/meter_draw_smoke.py` — meters run down at the speed of who lives in the room, and no existing park gets harsher.
- `dev/litter_queue_smoke.py` — a `breed` bigger than one turn answers now and delivers after. Not a cap: every litter still happens.
- `dev/breeding_scale_smoke.py` — breeding a big room stays LINEAR in the pairs, and no two babies born in one command share a name. Counts calls, not seconds.
- `dev/bonding_smoke.py` — the bonding clock is one number per creature, never a timer per couple.
- `dev/room_is_for_smoke.py` — a room you built for somebody can SAY who it's for; a room that names a species beats an open one.
- `dev/switch_words_smoke.py` — a verb may be more than one word, and a taught one must actually be able to fire.
- `dev/phrasings_smoke.py` — what you can SAY is a line in a file, and a bad rule fails safe instead of swallowing the sentence.
- `dev/home_by_room_name_smoke.py` — a room you BUILT counts as the kind of room it is.
- `dev/nickname_shadow_smoke.py` — a name you invented must never shadow a room the park really has, and the play log must record what you typed.
- `dev/age_in_your_hours_smoke.py` — a creature's age prints in the hours YOU live in, while the countdowns beside it stay wall-clock.
- `dev/plural_heads_smoke.py` — a name of several words pluralises the head noun, and `plurals.txt` reaches a compound name.
- `dev/expecting_names_smoke.py` — the expecting list says WHO is expecting.
- `dev/raw_phrase_smoke.py` — verbs that guess for themselves what a word means, so identical words get different answers. RATCHET: `MAX_GUESSING` is **10**, and may only go DOWN.
- `dev/expand_reach_smoke.py` — `expand` reaches every room, and the one you're standing in.
- `dev/ratchet_numbers_smoke.py` — a number this file quotes for a ratchet must be the number in the code.
- `dev/room_follows_its_type_smoke.py` — a room's meters follow the type it was built from; a new meter arrives FULL.
- `dev/species_needs_format_smoke.py` — what a species needs looking after is a file you can read. Forgiving where a person is careless, strict where being wrong would corrupt a park.
- `dev/needs_decay_smoke.py` — needs run down, and both clocks (command catch-up and the heartbeat) agree about it. `never` is skipped entirely.
- `dev/needs_playable_smoke.py` — a need you can see, and a need you can do something about. A bundled `care` tops up draining needs but never TRAINING.
- `dev/petting_is_a_need_smoke.py` — petting is a need like any other, in the species' own word, read and written THROUGH to `cat["affection"]` so no park migrates. Also pins that it decays ONCE: folding it in deleted a hand-written mirror of the decay loop from the server heartbeat.
- `dev/needs_words_smoke.py` — what the park CALLS how a need is doing is a word in a file. Compare the rung, print the word.
- `dev/solo_hears_it_smoke.py` — playing alone hears what playing together hears; the park's own life isn't only in the shared feed.
- `dev/needs_spoken_smoke.py` — a need running low is SAID, in the species' own words, rather than draining to empty in silence.
- `dev/needs_not_a_list_smoke.py` — a `needs.txt` is a STRUCTURE, not a list, and the top-up must leave it alone.
- `dev/new_shipped_species_smoke.py` — a species the game starts shipping reaches a park that already exists.
- `dev/one_reader_smoke.py` — one reader for every rule file, and it can say what's wrong. Carries the migration evidence (34 real files, 45 needs, 0 differences) because the code that produced it was deleted.
- `dev/recorded_session_smoke.py` + `dev/recorded_session.txt` — **a recorded session: the park plays a whole game and says the same things.** The answer to the keeper's criticism of the other 119 (2026-08-26): *"a bunch of tests held together on isolated conditions that never seem to connect up to each other... it's like taking an X-ray."* Every other smoke asks ONE question somebody thought of in advance. This one predicts nothing — it plays 87 turns from an empty park and compares **every word** against last time. **It carries its own park** (digs, builds, adopts as it goes) so it can never reference a save that no longer exists, which is why the `*.play.jsonl` logs are nearly useless. **The transcript is the only test artifact in this project that isn't Python** — the keeper can read it and say "the park shouldn't say that", and a re-record makes `git diff` show the change in the park's own voice.
  **Three rules, all load-bearing.** (1) **Never re-record until it goes quiet.** Re-recording always makes it green; that turns the best instrument here into the worst. Read the diff, confirm every change is one you MEANT, then re-record. (2) **It says CHANGED, not WRONG** — perfect for a refactor, and it goes red on purpose for a feature. (3) **Seeded PER TURN**, never once at the top: one seed for the whole session means a single extra random draw cascades into every later reply, so one wobble reports as fourteen. Seeded-once flaked once in 66 runs and never reproduced across 60 more; per-turn seeding doesn't fix that wobble, it CONTAINS it. Two clock readings are blurred at compare time (a sub-hour age, a countdown's minutes) with the exact cost written in the file; the raw text stays in the transcript.
- `dev/buckets_smoke.py` — **a marble stays in its bucket.** Every module below `tff_play` imports on its own, never imports `tff_play`, has every global it touches resolvable at home, and imports only downwards. Python will never tell you when this breaks: a function looks up its neighbours when it RUNS, so a wrong reach works fine until somebody imports that module alone. Deferred (in-function) imports are counted separately and must be written down with a reason — a real cycle-dodge is not a layering break, but an unlisted one must not slip past. **`STACK` is the order, bottom first; add a new module to it or the smoke passes without ever looking at it.** Caught three real things in its first two runs: `tff_rules` listed at the top of the stack when it is the floor, two cycle-dodging imports passing unremarked, and (via `lonely_absence_smoke`) one of its own checks that silence would have satisfied.
- `dev/ladders_smoke.py` — where a word starts is a number in `park_words/how_much.txt`. Compares all five ladders against their old if-chains at 515 values; strictness is PER RUNG because one ladder disagreed with itself at exactly 0.66.

**The long account of every one of these — the bug that got through, and why the obvious simplification is the thing that broke it — is in `docs/design/what-each-smoke-guards.md`. Read the entry there before changing or removing a smoke.**


**Seven rules for the smokes:**

1. **A test that passes on broken code is worse than none.** When you add a smoke for a bug you just fixed, **verify it fails on the OLD code first** — then trust the green. This has bitten multiple times: a smoke that green-lit both the bug and the fix; a 50% threshold that let a UI freeze pass. When in doubt, add a check.
2. **`dev/split_*.py` are DESTRUCTIVE refactor scripts, not tests.** Running them rewrites the working tree. Only run `dev/*_smoke.py` for verification.
3. **Every smoke calls `_sandbox.install()` before touching the engine.** Fifteen of twenty-eight used to run against the REAL `user_data/`, so running the suite reached into the keeper's live park — it consumed the one-time creation of the `_shipped/` top-up baseline, which permanently swallowed five word files' worth of shipped entries (they still worked, but it could no longer see or turn them off). A smoke that forgets is *silent*: it passes, and the damage lands where the tests never look. `dev/_sandbox.py` is the one shared call; three lines after `sys.path.insert(0, str(ROOT))`. The check that it worked: snapshot `user_data` mtimes, run the suite, diff — must be identical. **The rule quietly stopped being true and nothing said so: on 2026-08-09 a full run touched 167 files in the real `user_data`** (nothing lost — every shipped entry was verified still present — but six smokes were reaching in, and one more was found after those were fixed). `dev/sandbox_guard_smoke.py` now enforces it statically: every smoke that imports the game must install the sandbox, and install it *before* that import. **Two things the static guard can't see.** A smoke that spawns a CHILD process (`term_smoke` starts a real server) can't pass an in-process redirect down — it resolves paths from its own `__file__`. That's why `tff_engine.USER_DATA_DIR` honours a `TFF_USER_DATA` environment variable and `_sandbox.install()` sets it; a child inherits that. And a leak of an entirely new shape is still only found by measuring, so **run the mtime diff after touching anything in `dev/`.** A THIRD shape, found 2026-08-22, and it is not a smoke at all:
   **an ad-hoc inspection command.** `python -c "import tff_play as P;
   print(P._creation_words())"`, typed to check a hypothesis, seeds the word
   files and rewrites a `_shipped/` top-up baseline in the REAL `user_data/`
   — because importing the module is all it takes. Nothing was lost that time
   (the live file already held every shipped entry, checked entry by entry),
   but it was luck, not design. **The sandbox is not a rule about `dev/`; it
   is a rule about importing the game at all.** Reading their files is safe;
   importing is not. One such shape was found on 2026-08-18: `STATE_FILE` is not under `user_data/`, so nothing above covered it — but `state.json` in the project root is where a SOLO game lives, and twelve smokes wrote straight to `tff_engine.STATE_FILE`. Running the suite overwrote a real solo park with a test one, every time, and **the mtime check reported the suite clean while it did it** because it only ever looked inside `user_data`. `_sandbox.install()` now redirects `STATE_FILE` too.
4. **An absence check never travels alone.** `check("baby" not in line, ...)` is true when the word was correctly replaced — and equally true when the reply is empty, the command wasn't understood, the feature doesn't exist yet, or the park fell over. Silence satisfies it. Pair it with a positive assertion **from the same reply** (`check("wee one" in line, ...)` first), so the check can tell *correct* from *nothing happened*. Found by the keeper asking, twice in one session, "what were the ones that didn't fail on the old code, and were they meant to pass?" — three of seven new checks passed on code where the feature was entirely absent. `dev/lonely_absence_smoke.py` holds this at **0** and may only go DOWN; it proves both directions (it spots a planted lonely absence, and leaves a paired one alone) before believing its own number. About half of them had been fine, sitting beside a positive check on the next line; the rest genuinely stood alone. **Now that it is 0 the check has stopped being a ratchet and become a rule** — a new lonely absence fails the build, which is the right setting for a failure mode nobody can see and no longer has a backlog to hide in. **It sat at 133 from the day it was measured until 2026-08-21 and nobody ever lowered it**, which is what a ratchet does if you only ever run it: it stops the pile growing and waits for somebody to shrink it. The keeper looked at the number and said it didn't look good, which was right. All 133 came off on 2026-08-21, every one the same way — fold a positive from the same reply into the same expression. Pairing on the line ABOVE doesn't count and shouldn't: the detector can't see it, and neither can the next person reading just that check.
5. **A smoke must never take the desktop focus.** Any smoke that imports `wx` calls `_sandbox.quiet_windows()` right after the import — it no-ops `SetFocus` and births top-level windows at (-32000, -32000). **`IsShown() == False` does not mean no window:** `LauncherDialog.__init__` calls `SetFocus()` on a control, and the dialog came up `IsShown() False` / **`IsActive() True`** at (68, 44) — a real window over the keeper's work, taking the keyboard, so NVDA abandoned what it was doing to read a test dialog. `console_smoke` legitimately has to `Show()` (that a window appears during a stall is the thing under test); it positions off-screen and uses `ShowWithoutActivating()`. Tests run while the user is using their computer.

6. **Prove the instrument can fail before you believe it passed.** Rule 1 is
   about the smokes. This one is about everything you measure them WITH, and
   on 2026-08-21 that was wrong more often than the game was. A reply-classifier
   scored `look meaters` as WORKING because a confident description of the
   wrong animal contains no refusal words — it was the worst bug in the park.
   A sweep script counted a TIMED-OUT smoke as a pass (a killed process prints
   nothing) and missed two of the suite's own failure formats, so "105 of 105
   clean" had been quietly excusing `fumble_smoke` for hours. A `grep -c` for
   failures returned 0 against a run that had two. **A reply with no refusal in
   it is not the same as a correct reply**, and a checker that has never been
   seen to report a failure is not a checker. Feed it something broken first.
   Same idea as `lonely_absence_smoke`'s own positive control, and as
   `ratchet_numbers_smoke` running itself against the real mistakes — both of
   which exist because a blind check passes forever.

7. **A pass is a light, not a result — and you are the only one who can read
   it.** The keeper, 2026-08-22, on why the scripting was the problem: *"when you
   script it, you can't see why it failed, or how something passed, right?
   I've never run a test like that myself; you're the only one who knows what
   the info means."* That is the whole thing, and it has two halves.

   **A pass says a condition was true. It does not say why.** The two come
   apart constantly: `look meaters` scored WORKING because a confident
   description of the wrong animal contains no refusal words. If you cannot
   say what a green check *proves*, you have not checked anything — you have
   seen a light. Say what it proves, in the report, in words.

   **And a script does not hide the evidence; it throws it away.** That is its
   job — collapse a lot of output into a little — and the little is then all
   you read. Three from one session: a reply-diffing script reduced every
   command to "which rooms changed", so `care for everyone in Indoor 2`
   came back **NOBODY** when what the park actually said was *"They're not
   here with you. You'll find them in Indoor 2. Go there, then a plain 'pet'
   reaches everyone"* — the right answer, in words, scored as a null. A smoke
   killed at a timeout printed nothing, and nothing looked like failure. A
   suite's exit code came from `tail` at the end of a pipe rather than from
   the suite.

   **Why this is worse here than on most projects:** the keeper cannot read the
   output. There is no second reader to notice. A collapsed reading does not
   just fool you — it becomes what they are *told*, as fact, in a confident
   sentence. So: read the actual words the park says, run the smokes directly
   and read what they print, and never report a number whose provenance you
   have not looked at. **Every real bug that session was found by reading the
   code and typing at the park by hand; every wrong answer came from something
   built to do the looking.** A smoke is a deliverable — they can run it, and
   it is their only safety net. A scratch script between you and the game is a
   layer, and it costs them three times: writing it, fixing it, re-running it.

8. **For a REFACTOR, play the park — the smokes are the second opinion, not
   the first.** The keeper, 2026-08-24, and it is an instruction rather than a
   preference: *"I wouldn't rely on the smokes either because those pass for
   janky reasons as it is. I just try and load it and try and play it, and
   don't rely on my log either. Just spin up a scratch park, see what happens...
   I can't check your work."*

   The method that worked, and every part of it earned its place:

   - **Play a scratch park before AND after**, dozens of commands across every
     verb plus deliberate misses, and compare the replies word for word. Not
     "the tests are green" — *"the park said the same thing."*
   - **Measure the noise floor first: run the OLD code against ITSELF.** The
     turn extraction reported 41 of 72 replies changed and it was pure dice —
     the old code differed from itself by the same 41. The cause was the
     instrument: seeding with `hash(cmd)`, which Python salts per process, so
     "the same seed" was a different seed each run. Without the noise floor
     that number would have been reported as a finding.
   - **Then plant a real bug and confirm the comparison bites** (rule 6, applied
     to the diff itself). Dropping the park one turn too early did not produce
     a subtle difference — it hung the session.
   - **Cover the NESTED turn.** `yes` to a did-you-mean re-runs the original
     line through the front door, and that is the only thing in normal play
     that nests. The first session missed it entirely.

   **And do not conclude from this that the smokes are useless.** `play_smoke`
   caught what 101 identical replies could not: the new module had taken a
   private copy of `save_state`, so the park saved correctly every time and
   nothing watching could see it. The words were right; the wiring was not.
   Playing asks "did it say the right thing"; a smoke can ask "is it still
   going through the same door". You need both.

**The `stuck` replay is the highest-yield bug-finding loop — and it is a HISTORICAL document. Read `docs/design/reading-an-old-play-log.md` first.** `user_data/*.play.jsonl` records a `stuck` flag per command. `[r for r in rows if r['stuck']]` from the keeper's real park is a ready-made bug list. **Replay every distinct stuck command against current code, each on a fresh copy of the real park**, and classify the reply as works / guides-you (contains "did you mean") / dead end. Start here when hunting bugs. **Careful with the classifier:** an answerable "did you mean" CONTAINS "I couldn't find", so a naive substring check reports working suggestions as failures.
## The parser conventions (the text layer)

- **`tff_vocab.py` owns the WORDS; `tff_parse.py` owns the SHAPE.** Verb words,
  room-type ("kind") words, number words and emotes live in `tff_vocab` and are
  seeded into `park_words/*.txt` as **real editable lines** (add a word,
  `word = off` to remove one, translate by turning the English word off and
  adding your own). `tff_parse` reads a line into verb + object phrases and
  resolves a referent by ONE precedence: **room name > place > creature > kind
  word**. A room's own name always beats a type word buried inside it — that's
  why `the front yard` is a room, not "every outdoor room".
- **Dispatch keys on the canonical verb GROUP** (`tff_vocab.verb_word_map()`),
  not on the `_*_VERBS` frozensets (those are derived, kept for the ratchet test).
- **A verb may be MORE THAN ONE WORD** (`turn off`, `what i have`). `command()`
  probes up to three leading words via `_multiword_verb`, longest first, and only
  matches a phrase actually in the verb table — a one-word verb is untouched.
  Until 2026-08-18 the split took word one and stopped, so every multi-word verb
  in the shipped table was dead AND `teach` could write one it could never fire.
  **If you add a multi-word verb, its first word must not already own the line
  on its own** (that's why `turn off` is safe: `turn` belongs to *change*, and
  the longer match wins).
- **`park_words/phrasings.txt` is the front door: a shape you can type = a
  command the game knows.** `tff_phrases.rewrite` runs FIRST in `_run_command`
  and rewrites the line into an ordinary command; everything downstream is
  untouched, so a rule can't break a verb — at worst it doesn't fire. Adding a
  way to say something is a LINE, not a branch. **The slot check is what makes
  it safe**: `<creature>`/`<room>`/`<switch>`/… are validated against the
  game's own resolvers before a rule may fire, so a broad rule like
  `<switch> off` declines `look at the cats off` instead of swallowing it. A
  rule naming a kind the game doesn't track never fires; a rule whose right
  side uses a slot its left side never captured is dropped whole. Slot names
  match `tff_grammar.SLOT_TYPES` on purpose. Guarded by
  `dev/phrasings_smoke.py`.
- **`dev/vocab_surfacing_smoke.py` is a RATCHET** on player words trapped in
  code. Its `MAX_TODO` may only go DOWN. Surfacing a list means moving it to
  `SURFACED` and lowering the number. Currently **0**.
  **It read 4 until 2026-07-28, and that number was false** — the old scan
  regex-matched `tff_play.py` only, for a fixed list of name suffixes, assigned
  only to `frozenset(`/`(`, only at module level. Everything in `tff_vocab` /
  `tff_engine` / `tff_species_author` / `tff_room_author` / `tff_server` was
  invisible, as was any list written `= {` or `= [`, any name like
  `EDITABLE_FIELDS`, and every list written inline inside a function. It now
  walks the real syntax tree of all 15 modules, including class bodies and
  inline `x in ("a","b","c")` tests. Nothing regressed on the day it jumped;
  the debt was always there. **Don't narrow the scan to lower the number.**
  Four of the 50 are grammar FRAMES (`_KIND_MARKERS`, `_ROOM_QUALIFIERS`,
  `_LIVING_FRONT/_MID`) — moving those is a design judgement, not a surfacing.
- **Never let a structural word be taught as a verb.** Articles/joining words are
  the scaffolding of every command; `_unteachable` refuses them on write and
  filters them on read. A real park had `the` learned as a verb, dormant until
  its target became a verb token — then every command starting with "the" would
  have fired it. **When you add a new verb token, check `user_data/aliases.json`
  for old learned aliases that would suddenly activate.**
- **Don't swallow `_DidYouMean` / `_Ambiguous` in a `try/except Exception`.**
  They're answers, not failures — `command()` turns them into a question the
  player can say 'yes' to. Re-raise them explicitly in any defensive handler.

- **Every player-visible string in `tff_play` must be plain-text editable.** Load via `_say(ann_key, default, **kw)` — the parameterized twin of `_ask_prompt`, with a code-side fallback so a blanked/absent line is never empty. Register the key in `DEFAULT_ANNOUNCEMENTS` in `tff_announcements.py`. Don't ship a new hard-coded prompt string.
- **Every did-you-mean must RAISE `_DidYouMean`, not return the sentence.** Returning a sentence turns the suggestion into a question you can't answer — the keeper followed one such instruction literally and looped six times in one session. `_resolve_retry` splices the picked name back into the original line and re-runs.
- **Any answerable did-you-mean must contain "yes" AND `yes` must resolve it.** Pinned by `did_you_mean_smoke.py`. Wording is freely rewordable in announcements.txt; the invariant is what the smoke enforces.
- **The miss is the WORD, not the phrase.** `_resolve_retry` splices `miss`→choice into the ORIGINAL line, so `yes` re-runs the whole command with just that word fixed.
- **Room lookup is article-agnostic** (`cat house` finds `the cat house`) — via `_name_key()`. Any collision check must be as loose as the matcher it protects (a `_name_taken` compare on raw strings is stricter than the ambiguity it exists to prevent, and refuses names that would actually resolve fine).
- **Any regex that strips words needs a word boundary.** `_normalize_input`'s politeness stripper used `[\s,]*(please|thanks|…)?[\s.!?]*$` — `[\s,]*` matches ZERO characters, so `ty` came off the end of real words (`Verity`→`Veri`, `Rusty`→`Rus`, silently). Requires `[\s,]+` now. An optional separator is not a boundary.
- **Group scoping** (`_bare_group_scope`, `_resolve_collective`) only fires when EVERY word in the filter portion is known group vocabulary — otherwise `old Bessie` (a creature) gets misread as "old" the group filter + "Bessie". `_as_room_type(synonyms=False)` in group scoping so a creature named 'Wild' isn't reinterpreted as the glade type.
- **`did_you_mean`s are handled per-player.** Pending state lives under `who=`. **The console always passes `--name`** — so if a fix and its test both exercise the no-name path, they'll both miss a real bug in the named path. Always exercise the layer the way the console actually calls it.
- **Care verb picks the mode.** `pet`/`hold` = creatures only (affection); `refill`/`fill`/`top up`/`feed`/`clean`/`water` = meters only; `care`/`tend` = both.
- **Bare care/pet/refill = everyone** — the affection twin of bare `refill` → every meter. An empty target in affection/both mode → `"everyone"`.
- **Shipped LIST additions reach existing parks via `user_data/text/_shipped/`.** Same idea as the announcements baseline, generalised to every player-editable list: `tff_engine.top_up_text_file(live_path, shipped_text)` records what we last shipped and appends only what's new since. Covers the park-wide pools, every species' six text files, and every `park_words/` file. **Append-only** — never rewrites, reorders, or removes. Entries are matched by `entry_key` (the part before the first `|` or `=`), so a reworded description or a `word = off` counts as the player's edit and isn't duplicated; a deleted entry was in the baseline so it never creeps back. **The cautious branch is load-bearing** exactly as for announcements: no baseline → record one, add nothing. Word files take their snapshot for ALL of them at once in `_seed_all_word_files` (called from `_ensure_content`) — a file that snapshots lazily, on the rare turn something reads it, records a later shipment as "always been there" and silently swallows it. `tff_vocab.TOP_UP` is the hook that keeps `tff_vocab` dependency-free. **When you add an entry to a shipped list, that's all you do** — the top-up carries it to existing parks; don't hand-edit anyone's `user_data/`.
- **A message the game STOPS having is retired from the player's file** — added 2026-08-10, because until then nothing could ever remove a line (the top-up only adds), so consolidating two messages into one always abandoned the loser as a dead entry. Same proof as the refresh, and it must be: only a line still exactly as we last shipped it is removed. Reworded by so much as a comma and it stays, game or no game. No baseline, no proof, nothing removed. Covered in `announcement_drift_smoke`.

**Wording changes reach existing parks via `announcements_baseline.txt`.** The file records what the game last shipped. A line still exactly as we wrote it → follows the game; a line changed by so much as a comma → the player's, permanently. **The cautious branch is load-bearing:** with no baseline (first run after this landed, or player deleted it) nothing is refreshed. Without proof a line is untouched, staying out of the way beats being helpful. `load_announcements` returns the list of refreshed keys.

## The world model (things worth knowing before touching state)

- **The DEN is an overflow catch, not a family nursery.** Room litters with no space overflow to `state["den"]` (not the village), tagged `den_role:"young"` + `in_den_since`. Young wait through childhood, then head to the WILD once `is_mature` (disabled young → village) unless the player welcomed them into a room. **Parents never move.** The village doesn't breed (`auto_breed_village` is a no-op).
- **The village is a PURE sanctuary** — a permanent home for those who can't return to the wild (disability) or old ones who'd rather stay. Meters frozen; nothing breeds. Every "waiting for a room" string was reworded to "a home / settled / no one needs moving."
- **Adoption is space-first.** `adopt <species>` in tff_play AND the desktop Species dialog's "Bring them home" both place the pair into a compatible room with two free slots, or REFUSE with a build-a-room nudge — neither touches the village. Shared engine helpers `find_room_for_pair` / `has_compatible_room` are the single source of truth. **A room that NAMES the species beats an open one, always** — `find_room_for_pair` does two passes, and an open room (empty `allowed_species`, meaning a type nobody has claimed) is only used when nothing explicit will have them. Without that pass one unclaimed custom room type swallows every adoption in the park. See `dev/room_is_for_smoke.py`.
- **Saying who a room is FOR always writes to the SPECIES.** `compatible_room_types` is the single source of truth, and the room's own `allowed_species` is re-derived on every load by intersecting with it — so writing the room alone is erased on the next command. `let X live in <room>` and the room-type editor's "which animals live here" both go through `tff_room_author.add_room_type_to_species` / `remove_room_type_from_species`. Removal refuses to leave a species with no home at all.
- **Pairs are forever, until death.** `move_creature_to_room` and `move_creature_to_village` don't touch `pair_id` or `last_breed_per_pair`. Both halves keep their `pair_id` regardless of where they go. Only true wild emigration (death) calls `_release_partner`. (the keeper has flagged lifelong monogamy for everything as misrepresentative — most animals don't. The intended shape is a per-species `pair_bond` word (`life` / `season` / `none`) in the species JSON, not a code rule. Not built; see the bonding note below for why it's much easier now than it was.)
- **The bonding clock is ONE number on each creature (`bonding_seconds`), not a timer per couple.** It runs while there's somebody in the room they could actually pair with, holds where it is when there isn't, and is popped when they pair. Both halves must have waited out `pair_formation_seconds`. **Never go back to a couple-keyed map**: the park used to keep a timer for every couple who *could* form, which is the square of the room — a room of six kept nine, and one generation coming of age in a room of 837 produced **171,976 timers and a 10.3 MB save**, at 1.2s per command, on top of a heartbeat paying the same every 5s while holding the lock. They all held the same number (every couple's timer started when both became eligible and advanced by the same delta), and the matchmaking was done at the end by list order, so the cross-product distinguished nothing. Two glitches went with it: moving a creature wiped its progress *and its partner's*, and losing whoever you waited alongside reset you to zero. Because the clock now travels with the creature and dies with it, none of the purge paths (`_release_partner`, `_purge_species_from_state`, `_purge_room_type_from_state`) need to prune it. `progress_friendships` next door already worked the sampled way; this brought bonding into line. Guarded by `dev/bonding_smoke.py`.
- **Species ↔ room-type relationship is one-sided on disk, two-sided in editors.** `species.compatible_room_types` is the **single source of truth**; `room_type_compatible_species(type_id)` scans `SPECIES_DATA` on demand for the reverse view. The legacy `compatible_species` field on room-type JSONs is ignored at read time. Room-type editor's checklist writes back to species JSONs.
- **`is_mature` returns True when a creature has NO `mature_at` timestamp.** Always stamp `baby["mature_at"] = now + breeding_age*lifecycle_pace()` on newborns (like `seed_village_pair`). Maturity here is WALL-CLOCK (`mature_at`), independent of `age_seconds` aging — don't force maturity in tests via `age_seconds`.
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

## Conventions for adding things

- **A NEW MODULE has to be registered with FOUR guards, or it is invisible to them.** `dev/vocab_surfacing_smoke.py`'s `SCANNED` list (its own `MAX_TODO` ratchet is **0**), `dev/buckets_smoke.py`'s `STACK`, and — **this is the dangerous pair** — `dev/raw_phrase_smoke.py`'s and `dev/verb_leak_smoke.py`'s `TARGETS`. The first two merely go blind. The last two go blind AND THE RATCHET NUMBER FALLS, which reads as an improvement. **On 2026-08-26 both of those numbers dropped after a six-bucket split (10→7 and 2→1), both were celebrated in a commit message, and both were entirely fake** — the code being counted had walked into files the scan didn't list. Widened, they read 10 and 2 again, unchanged. `raw_phrase_smoke`'s header already carried a paragraph about this happening to it in August; it was read *while the same mistake was being made*. **If a ratchet improves right after a split, that is the likeliest explanation — disprove it before you lower anything.** Four modules in a row were missed this way — `tff_rules` and `tff_play_turn` (2026-08-24, both on the day they landed), then `tff_play_where` and `tff_play_who` (2026-08-26). **Nobody has ever remembered these lists unprompted.** It has never cost anything only because `vocab_surfacing_smoke`'s ghost check notices when a registered list changes address, which is the shape a move takes. A new module carrying NEW lists would be a silent hole. Don't rely on the ghost check; add the module.

- **Reading or writing player-editable files:** use `TEXT_DIR`, `TYPES_DIR`, `SPECIES_DIR`, `ROOM_TYPES_DIR`. All point under `user_data/`. Never construct paths under `assets/` for writes — assets/ is read-only after first launch.
- **New tunable setting:** add to `DEFAULT_SETTINGS` with a comment. If runtime-adjustable, add to `SettingsDialog.INT_FIELDS` or `FLOAT_FIELDS` with a plain-language label. Avoid `SpinCtrl` for the dialog input; the existing `_add_int` / `_add_float` use plain `TextCtrl`.
- **New shipped species, or a shipped species missing a `description`:** the species blurb is what `look <species>` prints. Thirteen of the shipped species had none, so the park said "No write-up for hamsters yet" about an animal it ships (fixed 2026-08-18). There is **no top-up for species JSON** — a field added in `assets/` never reaches an existing park — so write it in BOTH `assets/types/species/<id>.json` and `user_data/types/species/<id>.json`, and only where it's absent, never overwriting a player's own words.
- **A verb declared in DATA reaches the parser, but only if the word is FREE** (fixed 2026-08-19; it used to be display-only, and was wrongly documented as working before that). A room meter's `verb_present` and a species need's `you say:` are display-only: the park prints "Forked the hay" back, but `fork the hay` answers *"I don't know the word 'fork' yet"*. `tff_engine.data_declared_verbs()` collects them and `_data_verb_action` runs them, tried LAST, after every shipped group. **The shipped table always wins, and that is not cosmetic**: of the eighteen verbs the shipped content declares, seven are already verbs — `pet`/`feed`/`clean`/`tend`/`refill`/`tidy` all already mean `care` (harmless), but `refresh` reloads your content from disk and `visit` walks you to a room. Letting content capture those would change what an existing command does in a park somebody has been typing in for months. A multi-word phrase whose FIRST word is taken is dropped whole (`leave gifts` can never fire — `leave` owns that line). Guarded by `dev/data_verbs_smoke.py`, six checks fail on the old code. **It was documented as already working before anyone ran it**; the design doc carries that correction in place rather than a quiet edit.
- **A species' NEEDS are not in the JSON** — they live in `user_data/text/species/<id>/needs.txt`, three labelled lines per need, blocks separated by TWO blank lines (NVDA runs single-spaced blocks together). `render_needs_text` writes it and `_parse_needs_text` reads it, kept side by side in `tff_engine` so the round trip is testable. `runs out after: never` is training. The walkthrough question and `edit <critter> what they need` both go through `parse_needs_answer`, so making a critter and changing one afterwards understand the same words.
- **New species property:** add to the species spec JSON, expose in `SpeciesEditorDialog` with a label + StaticText help below the input group, save in the editor's save handler. If it's a duration, use `add_duration` (not `add_int`) so modders can type "5 minutes". Decide whether the field belongs in the basic view (parented to `scroll`) or the Advanced collapsible (parented to `adv_window`) — default to Advanced. **Also expose it in `tff_species_author.py`** (build + update helpers) and in the text-layer edit flow (`EDITABLE_FIELDS`, `_EDIT_FIELD_LABELS`, `_edit_values_for`, `_pending_edit`) — otherwise a text-first player can't set it. **And add a walkthrough question for it** (`_SPECIES_QUESTIONS` + `_SPECIES_FINE_DETAIL_FIELDS` + `_SPECIES_ANSWER_KEYS` + a `make_species_ask_*` line): `dev/species_questions_smoke.py` fails until you do. Being editable isn't enough — a field nobody is asked about is a field nobody knows exists.
- **New player-visible string:** register a key in `DEFAULT_ANNOUNCEMENTS` (`tff_announcements.py`) AND `_ANNOUNCEMENT_DOCS`. Load via `_say(key, default, **kw)` in the text layer; use `format_announcement` in the GUI. For events about multiple creatures, ship `_one` / `_many` variants + `_offline_one` / `_offline_many` if it can fire from offline catch-up. Wire through a `_announce_*` helper that picks the variant.
- **New age field on creatures or species:** ALWAYS use `_seconds` suffix. ALWAYS read via helpers (`cat_age_seconds`, `species_*_seconds`, `species_old_age_seconds`, `_spec_seconds`) rather than `cat["age_seconds"]` directly — the helpers handle backward-compat with old `_days` saves and the elder/retire merge. Add a one-shot `*_announced` flag if you need an on-transition announcement; backfill in `load_state._migrate_age` so old saves don't flood.
- **New player-visible vocabulary:** if a word or synonym is a player-choice (not a rule), give it its own `park_words/*.txt` file BY DEFAULT with a `_DEFAULT_*` seed. Hard-coding is the exception needing a reason. See `feedback_vocabulary_belongs_in_text_files` in user memory.
- **New default species:** drop the JSON spec in `assets/types/species/<id>.json` AND `user_data/types/species/<id>.json`. Drop the text-pool directory in BOTH `assets/text/species/<id>/` AND `user_data/text/species/<id>/` with the standard files (`names_male.txt`, `names_female.txt`, `descriptions.txt`, `pet_responses.txt`, `disabilities.txt`, `colors.txt`). It appears in the SpeciesDialog automatically. **Don't add it to a village seed list** — there is no village seed any more (`new_state` is empty).
- **New tool in the text layer:** ships with a `dev/*_smoke.py` covering it (the keeper's only safety net). Wire through `_say`/announcements for every player-visible string. If it's a new verb, add did-you-mean coverage.
- **Cogacc check before shipping any UI change:** would NVDA announce this clearly? Are all controls labeled? Is there a pipe-format or jargon term to replace? More than 5 distinct elements competing for attention? Could focus get stuck (especially after a Simplebook page change or dialog close)? If any answer is no, redesign before merging.

## What not to do

- Don't reintroduce a `wx.Notebook` for the room navigator.
- Don't AppendText per streaming chunk (NVDA cascade).
- Don't rebind a shared shelf with `=`; mutate it.
- Don't add mixed-species pressure to rooms.
- Don't add completion counters or "install all" affordances.
- Don't link disability to any mechanical debuff.
- Don't hard-code player-visible vocabulary in Python.
- Don't return a "did you mean" as a sentence — raise `_DidYouMean`.
- Don't ship a smoke without verifying it fails on the old code first.
- Don't run `dev/split_*.py` — those are destructive refactor scripts.
- Don't diagnose a bug from a transcript without checking the server-restart time first.
