# Time for Family (TFF)

Python cozy creature-park sim. Players adopt and care for animals across rooms (indoor / outdoor / aquatic / aviary / glade / modder-defined), watch them mature, pair, breed, age into elders, produce items.

**Two front doors:** `tff_play.command(save_path, text)` (the text adventure — Moss's primary interface, driven from the console or over the multiplayer server), and the wxPython window (`time_for_family.pyw`). As of 2026-07-14 Moss is **retiring the wxPython GUI**; new features go text-first. The GUI stays reachable and `ui_smoke` guards it from hard breakage during the transition; don't invest in GUI polish, and favour text/GUI convergence over adding text-only mechanisms.

**Where to look for what:**

- **This file (`CLAUDE.md`)** — live rules that would still bite you today.
- **`docs/MODDING.md`** — modder-facing reference. Keep in sync when species / room-type / text-pool schemas change.
- **`docs/design/`** — design docs for ongoing work. **These are Claude-written notes for the next Claude, not documents Moss authored.** Never present one back to her as her own work, or cite one at her as though it settles something — the decisions in them are hers, the prose and the recommendations are not. Confidence in Markdown is not evidence.
- **`docs/design/the-next-big-pieces.md`** — what's queued after the vocabulary
  work: navigation, species-as-text, room descriptions, per-species bond words.
  Written before the work, with the reasoning and the two open decisions. Read
  it before starting any of them.
- **`docs/private/project-history.md`** — untracked local archive of session-by-session work logs. Read when you need the reasoning behind an old decision. Not loaded per-session.

## Critical user context — read this before designing any UI

These come directly from Moss's stated needs and from sessions where ignoring them caused real harm:

- **Moss is a non-coder** — can't read the code or the tests. Every player-visible word must be plain-text editable (`park_words/` files + `announcements.txt`), and **the smoke tests are the only safety net**. Any new feature MUST ship with smoke coverage.
- **NVDA is Moss's primary navigation method.** Every UI must work via keyboard + screen reader. Numeric inputs use `wx.SpinCtrl` / `wx.SpinCtrlDouble` / `wx.TextCtrl`, not `wx.Slider` (Slider doesn't announce value changes on Windows under NVDA reliably; rapid arrow-key holds flood the announce queue). Buttons use `&Letter` mnemonics.
- **Cogacc (cognitive accessibility) is non-negotiable.** Plain language, ≤5 things per visible screen, every input field labeled, no jargon, **no pipe-formats in user-facing UI**. Symmetric add/remove. Help text in low-contrast gray below or above input groups.
- **Disability is a respectful representation feature, not a debuff.** This is design-load-bearing (see the comment at `maybe_disability()`). A creature with a disability can pair, breed, raise babies, take affection, age, and be adopted exactly like any other creature. **No mechanical penalty applies, ever.** The only place `cat["disability"]` is consulted is auto-emigration: disabled creatures stay in the village rather than auto-leaving for the wild. Modders write descriptions in `disabilities.txt`; shipped species default to `disability_chance: 0` and an empty pool. **Don't link disability to inbreeding-as-debuff framing** — the inbreeding multiplier raises the *roll rate* but doesn't change what disability *means*.
- **No more notebook tabs in the room navigator.** The room picker is now a `wx.ComboBox` (read-only, type-ahead) above a `wx.Simplebook`. Page changes flow through `MainFrame._select_book_page` which uses `book.ChangeSelection` (not `SetSelection`) so it doesn't yank focus. The combo-handler re-focuses the picker via `wx.CallAfter` after each swap so arrow-keying through rooms doesn't kick the user out. **Don't reintroduce a Notebook here** — tab-strip navigation through 12+ rooms was the cog-acc problem this redesign solved. (Small fixed tabs elsewhere — like the Settings dialog — are fine.)
- **All time is real time, no game-days.** Every age field on creatures and species is in real seconds (`age_seconds`, `elder_age_seconds`, etc.). Old saves and pre-redesign species JSONs auto-migrate via the backward-compat readers (`cat_age_seconds`, `species_elder_age_seconds`, `species_old_age_seconds`, `species_starter_age_range_seconds`). The legacy `seconds_per_game_day` setting is kept for migration only — don't expose it in Settings.
- **Aggregated NVDA announcements.** Any system that fires events about multiple creatures at once (life-stage transitions, wild emigration, sanctuary arrivals, settled, basket-ready) MUST aggregate into a single line when more than one fires in the same check. The pattern: pass a list to a `_announce_*` helper that picks `_one` vs `_many` template variants. Per-creature announcements at scale flood NVDA's UIA queue and freeze the screen-reader, just like the AppendText-per-chunk problem.
- **Don't AppendText per streaming chunk** — same NVDA flooding cascade as Hearthkin. TFF doesn't currently stream LLM output, but if it ever does, buffer and paint atomically.
- **Don't push the player toward content completionism.** No "install all" buttons, no completion counters ("X of Y species installed"), no progress bars on optional content. Show one option at a time, make pickers easy to dismiss without feeling incomplete, and don't surface counts of un-installed content. Moss has an OCD-flavored "must take them all home" pull that turns optional rosters into obligations.
- **Mixed-species rooms are bad UX for this user.** Don't design features that encourage one room to hold multiple species. Prefer narrow `compatible_room_types` per species; lean toward species-specific room subtypes ("rabbit hutch") rather than broad shared rooms. This is why the make-a-room flow exists — a species should be able to have its own home.
- **Sensitive tone.** Keep responses gentle, warm, and plain — short kind sentences, not briefing-voice. Dense/abrasive delivery lands badly. Start soft.

## Design values to preserve

- **Cozy by default — no debuffs.** Creatures live full lives, every animal you adopt thrives, and the game doesn't punish neglect catastrophically. Avoid mechanics that introduce "things go wrong if you don't engage perfectly."
- **Modder-friendly storage.** All species, room types, and text pools are plain JSON / line-per-entry text files. Modders are first-class users — every UI editor writes back to those files, and players can hand-edit if they prefer.
- **Words are Moss's; rules are code.** Any word/name/mapping a player might change goes in an editable text file BY DEFAULT — never hard-coded. `park_words/*.txt` is the pattern. Hard-coding vocabulary moves creative direction — the part Moss CAN do — out of reach. See `feedback_vocabulary_belongs_in_text_files` in user memory.

## Layout

The game is **seven modules**. Import direction is strictly one-way and acyclic:
`time_for_family.pyw` → `tff_panels` / `tff_editors` → `tff_dialogs` → `tff_sound` → `tff_engine` → `tff_announcements`.

Each UI module pulls the names it needs via `import X` + `globals().update({k:v for k,v in vars(X).items() if not k.startswith("__")})`. This copies even the single-underscore helpers a plain star-import skips, and **shared shelves come across as references to the SAME objects**, so an in-place reload anywhere is visible everywhere.

**Never rebind a shelf with `=`; mutate it** (`.clear()`/`.update()`/`[:]=`).

- `tff_engine.py` — the **game brain**: world state, creatures, breeding, aging, rooms, time, save/load, content loading (`load_types`/`load_text_assets`/`ensure_user_data_dir`), text/name helpers, and the **player-action cores** (`rename_creature`, `add_villager`, `set_auto_breeding`, `apply_settings`, `plan_room_retype`/`apply_room_retype`). **No wxPython, no sound, no NVDA** — runs fully headless. This is what a headless AI player drives.
- `tff_announcements.py` — the **words**: `DEFAULT_ANNOUNCEMENTS` (every player-visible line), `_ANNOUNCEMENT_DOCS`, the live `ANNOUNCEMENTS` shelf, `format_announcement`, load/write helpers. **Zero imports, zero engine dependency** — `load_announcements(text_dir)` takes the text directory as an argument. `ANNOUNCEMENTS` is the same dict object across engine + every UI module.
- `tff_sound.py` — **sound + NVDA**: chime synthesis (`synthesize`/`ensure_sounds`/`play_sound`) and NVDA controller client (`nvda_speak`). The mute flag (`SOUND_MUTED`) lives here with its only reader; the UI toggles it through `set_muted()`/`is_muted()`.
- `tff_dialogs.py` — **everyday pop-ups**: the gameplay dialogs plus **shared checklist helpers** used by both everyday dialogs and editors. Depends only on engine + sound.
- `tff_editors.py` — **modding editors**: heavy content-authoring dialogs (species / room type / announcements) + sub-widgets + pure state helpers (`_slugify_id`, `_purge_*`, `_in_use_count`). Depends on engine, sound, and `tff_dialogs`. MainFrame opens the three top-level ones; editors never reference panels.
- `tff_panels.py` — the **four notebook pages**: `RoomPanel`, `VillagePanel`, `ParkPanel`, `StatsPanel`. Each opens dialogs from `tff_dialogs`; none reference each other or MainFrame.
- `time_for_family.pyw` — the **window + entry point**: `MainFrame` and `main()`. Holds MainFrame-only runtime toggles `PAUSED` / `AUTO_BREEDING` / `AMBIENT_ENABLED`.

**The text/multiplayer layer (separate from the seven-module core):**

- `tff_play.py` — the **text adventure** over `tff_engine`. Front door: `command(save_path, text)` parses one plain-English line and dispatches to verb functions (`look`/`adopt`/`dig`/`build`/`move`/`care`/`breed`/`rename`/`expand`/`convert`/`autobreed`/`reset`/`reload`/`edit`/`make`/`tidy`, plus catalog verbs `species`/`rooms`/`meters`). Each loads the save, advances time, acts via the engine cores, saves, returns plain English. Forgiving parsing (articles/prepositions stripped, numbers picked out, unknown commands answered with a hint — never an error). Uses `park_words/` files for vocabulary; announcements come from `announcements.txt`.
- `tff_play_core.py` — the **plumbing `tff_play` stands on**, split out 2026-08-04 when that file reached 12,422 lines: `_say`, the editable word files, word/list shaping, matching a typed word to a real room / animal / species, paging, and the `_DidYouMean` / `_Ambiguous` signals. 149 names that 186 of the 370 remaining ones use. `tff_play` imports it back wholesale, so **no call site changed and none needs to**. **`__all__` is load-bearing** — nearly every name here starts with an underscore, which `import *` skips, and without the list the import silently brings across nothing (it failed on 39 of 57 smokes, which was the good version of that mistake). The direction is one-way: this module never reaches back into `tff_play`. **Loading/saving, the turn machinery and `command` deliberately stayed behind** — they share the mutable `_LOAD_DEPTH` and cannot be separated by moving code, only by changing it. `set_player_state` was the single thread that made every earlier attempt at this cut come out tangled.
- `tff_species_author.py` / `tff_room_author.py` — the text-side content-authoring layer. `build_and_write_species` / `build_and_write_room_type` / `update_species` are the safe editor cores.
- `tff_console.pyw` — the MUD console (one input line + scrolling transcript, drives `tff_play.command`, speaks replies via NVDA, Up/Down history). Plays local OR remote (`--server URL --password S --name N`).
- `tff_server.py` + `tff_client.py` + `tff_feed.py` + `tff_aliases.py` + `tff_carer.py` — password-gated multiplayer server, shared feed, per-player room aliases, keeper-carer opportunities.
- `play.pyw` — one launcher, pick a mode (solo / host and play / join someone). Replaces `play.bat` / `host.bat` / `join.bat` (the latter two deleted; `play.bat` survives only as fallback).

**Content layout:**

- `assets/sounds/` — Moss's own recordings (not synthesized chimes). `ensure_sounds` only writes a file if it's MISSING, so it never overwrites them.
- `assets/text/`, `assets/types/` — **factory** copies of modder-editable content. Read-only after first launch.
- `user_data/text/`, `user_data/types/` — **live** copies. On first launch `ensure_user_data_dir()` copies the assets/ trees here; from then on every read and write goes through user_data/. Path constants `TEXT_DIR`, `TYPES_DIR`, `SPECIES_DIR`, `ROOM_TYPES_DIR` all point under user_data/. `ASSETS_TEXT_DIR` / `ASSETS_TYPES_DIR` are read-only originals; only `ensure_user_data_dir()` reads them.
- `state.json` / `<save>.json` — saved game state, auto-saved as the player plays. Moss's live park is `user_data/server_park.json` (multiplayer host); solo saves live in the project root or per-kin dirs.
- `park_words/*.txt` — hand-editable vocabulary for the text parser. `_load_*_words()` helpers read them; `_DEFAULT_*` in code (and the tables in `tff_vocab`) are the seeds. ~35 files; `docs/MODDING.md` lists them all with examples. Note `critter_fields.txt` / `room_fields.txt` carry BOTH halves of a field's vocabulary — the first word listed for a key is the one the game prints back, so a translation moves the menu too. Don't reintroduce a separate label list.

**Shipped content:**

- 13+ species (cat, dog, rabbit, chicken, fish, bird, brownie, hamster, hedgehog, mossling, mouse, snail, sprite, + more added over time) each with JSON specs in `user_data/types/species/` (loads) and `assets/types/species/` (factory) plus complete 6-file text-pool dirs.
- 5 shipped room types: indoor, outdoor, aquatic, aviary, glade.
- **Empty-by-default first launch.** A brand-new save auto-opens the SpeciesDialog: list of loaded species, four actions (bring home / edit / delete / create new). Anti-completionism: no "install all," no counts, single-species detail-on-select. Re-openable any time from File → Species.
- Moss's `user_data/` is **gitignored** — its custom critters/rooms/wording are local to its park, not committed.

## Tests

Plain-Python smoke tests. All under `dev/`. Run whichever ones cover what you touched.

- `dev/headless_smoke.py` — the **engine**. Loads content, adopts, saves/reloads, ages, breeds, builds a room + decays its meters, exercises player-action cores. Asserts "names don't leak between species" + that importing the engine pulls in no wx.
- `dev/ui_smoke.py` — builds the real **windows** headlessly: MainFrame + all panels + every dialog (including the modding editors), so construction-time and file-split breakage is caught without clicking.
- `dev/console_smoke.py` — the **console** must survive a stalled park. Fakes a backend that takes seconds to answer and asserts the window still appears, still ticks, still runs a command typed mid-stall. Guards one rule: **the UI thread never calls the backend.** A park stalls legitimately — the server works under one lock and its Heartbeat takes it every 5s for a tick that can advance 48 game-hours — so any backend call on the UI thread is a frozen window. Its threshold is 75% (was 50%, which waved the bug straight through — see below).
- `dev/play_smoke.py` — drives `tff_play.command` end-to-end. Sandboxed (redirects content dirs onto an assets copy). Every new text-layer feature ships smoke coverage here.
- `dev/species_author_smoke.py` / `dev/room_author_smoke.py` — cover the text-side authoring flows.
- `dev/fumble_smoke.py` — a fuzzer with 4 moods (sharp → really-bad) that proves `command()` never raises/empties/walls.
- `dev/typo_forgiveness_smoke.py` — the parser forgiveness rules.
- `dev/did_you_mean_smoke.py` — every "did you mean" suggestion is answerable (contains "yes" AND `yes` resolves it). Pins the invariant, not the wording — lines stay freely rewordable in announcements.txt.
- `dev/question_forms_smoke.py` — the politeness-word / normalisation rules.
- `dev/announcement_drift_smoke.py` — the four paths of the announcements top-up/refresh mechanism, plus the round trip of a message with more than one line in it. **One entry occupies ONE line of `announcements.txt`** — it's read back with a per-line loop needing `key:` at the front, so a real newline inside a value orphans everything after it and the orphan is skipped in silence. Multi-line messages are stored with a literal `\n` and unfolded on read (`_flatten_template` / `_unflatten_template`). This shipped broken and hid for months: the refresh pass compared the truncated value against a baseline truncated the *same* way, concluded the line was untouched, and put the full default back — so it only lost text once somebody **edited** that line, and then permanently. If you add a multi-line default, the check that matters is the edited one.
- `dev/launcher_smoke.py` — `play.pyw` builds and each mode shows only its own fields.
- `dev/orphan_messages_smoke.py` — the **other** direction: a ratchet on messages the game can no longer *say*. **123 of 359 are stranded** — when the wxPython GUI was retired its announcement plumbing (`announce_event`) went with it, and every message it fired stayed behind, registered and unreachable. That is a third of the file a person opens to reword what the park says: editing one of those lines does nothing, with nothing to explain why. Nothing is deleted (they're the keeper's text, and some are wanted back when their events get re-announced) — the COUNT is pinned so the pile can't grow quietly again. **Lower `ALLOWED_ORPHANS` as they're wired up or removed; never raise it.** Checks its own detector against a planted orphan first, because a blind ratchet passes forever.
- `dev/announcement_registry_smoke.py` — a RATCHET on player-visible lines trapped in code. Every `_say` key must be shipped in `DEFAULT_ANNOUNCEMENTS` AND documented in `_ANNOUNCEMENT_DOCS`, or it never reaches `announcements.txt` and falls back to the code default forever — invisible from the outside. Must stay at 0.
- `dev/reworded_refusals_smoke.py` — the game must still recognise its own refusals **after you reword them**. Two things ask "was that a refusal?": the success sound (a fumble mustn't chime) and the play log's `stuck` flag. Both used to read the reply's ENGLISH for "I couldn't find" / "did you mean" — and that English lives in `announcements.txt`, the file the player is invited to rewrite. Reword one and the stuck log quietly stops recording that command: **a silent failure in the instrument used to find every other failure**, firing exactly when somebody makes the words their own. Now `_say` notes the KEY of every line it produces (`_TURN_KEYS`, cleared per turn in `command()` on the same depth rule as the load cache) and both consumers ask `turn_said_any(...)`. Which keys count is derived once at import by running the old stem lists over `DEFAULT_ANNOUNCEMENTS` — **the wording in the code, which nobody can edit** — so a new refusal in house style is classified for free. The stem match stays as a second pass for the refusals that are still plain strings in the code; a string in the code can't be reworded, so reading it is safe. The smoke rewords all 50 refusal lines, **checks the rewording really does defeat the old wording match** (else it would pass for the wrong reason), then demands the park know them anyway. Six checks fail on the old code. **Still wording-matched, deliberately: the POSITIVE half of `sound_cue_for`** ("litter arrived", "welcomed", "settles under your hand") — a wrong sound is noticed immediately, unlike a shrinking stuck list. See `docs/design/refusals-by-name-not-by-wording.md`.
- `dev/text_top_up_smoke.py` — shipped list additions reaching an existing park: first run stays silent, a later addition arrives, a deleted entry never returns, a reworded one keeps the player's words, `word = off` stays off, and every word file snapshots on the FIRST load.
- `dev/meter_draw_smoke.py` — a room's meters run down at the speed of who lives in it. Species carry `meter_draw` (a number, or `{meter: number, "default": n}`); `room_meter_load` turns that plus the headcount into a multiple of the room type's stated rate. **The scale is chosen so no existing park gets HARSHER**: 1.0 is a FULL room of ordinary appetites, which is exactly what the rate always meant, so everything below capacity now drains slower and an empty room doesn't drain at all. That's the check that matters — the failure mode is a real player opening their game to empty meters and animals that can't breed. Also pins that the engine's catch-up and the server's heartbeat (two copies of the decay loop) agree. Six checks fail on the old code.
- `dev/litter_queue_smoke.py` — a `breed` bigger than one turn answers NOW and delivers after. `attempt_breed_all(limit=)` settles `breed_batch_size` pairs (25) and puts the rest on `state["nesting"]`; `deliver_nesting` works through a batch from the server heartbeat AND from `apply_elapsed_time`, so a solo park with no heartbeat drains too. Not a cap — every litter still happens. **The check that matters goes through `command()`, not the engine**: a `look` changes nothing itself, so its write may wait, and the batch the catch-up had just settled went into memory and was dropped on the next load — the queue sat at 1,082 turn after turn while the engine-level check passed. `_WORLD_MOVED` is the fix: if a catch-up pass moved anything, the turn owes a real write. It goes in the must-land bucket rather than writing on the spot, so it still coalesces with a paged look's page marker (writing immediately made an ordinary `look` write the whole park twice).
- `dev/breeding_scale_smoke.py` — breeding a big room stays LINEAR in the pairs. `attempt_breed_all` called `attempt_breed` once per ready pair, and each of those re-derived the whole room before using the one pair it had been handed: re-found the room, re-derived every eligible pair, re-read every name in the park, and found each pair's member by scanning the room's creature list. One `breed` in a 3,044-creature room with 828 pairs was ~2 billion comparisons and **152 seconds**. Counts CALLS, not seconds — a stopwatch passes or fails on how busy the machine is, a counter says what went wrong. It also pins that no two babies conceived in ONE command share a name: newborns wait in `expecting`, not in the room, so `taken_names()` can't see them and every litter was named against a park that knew of none of the others (**55 repeats among 93 babies** on the old code). `attempt_breed` takes a `_room_ctx` from `attempt_breed_all` carrying room/pairs/members and one GROWING `taken` set; any other caller works it out itself as before.
- `dev/bonding_smoke.py` — the bonding cost must not grow with the SQUARE of the room (a room of 40 carries at most 40 clocks; doubling the room doubles the bookkeeping), bonding survives a move and survives losing your partner, a creature alone banks nothing, siblings still can't pair and a room where nobody can pair neither stalls nor churns, and pairs still form at the same bar. **The two "survives" checks are only sharp when the creature is left ALONE** — with a third creature in the room the old cross-product had a parallel timer running the whole time, so the loss looked handled and the check passed on the broken code. Measured against the wall clock, not against "at least what it had a moment ago", which reads `0 >= 0` on code that keeps nothing.

**Four rules for the smokes:**

1. **A test that passes on broken code is worse than none.** When you add a smoke for a bug you just fixed, **verify it fails on the OLD code first** — then trust the green. This has bitten multiple times: a smoke that green-lit both the bug and the fix; a 50% threshold that let a UI freeze pass. When in doubt, add a check.
2. **`dev/split_*.py` are DESTRUCTIVE refactor scripts, not tests.** Running them rewrites the working tree. Only run `dev/*_smoke.py` for verification.
3. **Every smoke calls `_sandbox.install()` before touching the engine.** Fifteen of twenty-eight used to run against the REAL `user_data/`, so running the suite reached into Moss's live park — it consumed the one-time creation of the `_shipped/` top-up baseline, which permanently swallowed five word files' worth of shipped entries (they still worked, but she could no longer see or turn them off). A smoke that forgets is *silent*: it passes, and the damage lands where the tests never look. `dev/_sandbox.py` is the one shared call; three lines after `sys.path.insert(0, str(ROOT))`. The check that it worked: snapshot `user_data` mtimes, run all 28, diff — must be identical.
4. **A smoke must never take the desktop focus.** Any smoke that imports `wx` calls `_sandbox.quiet_windows()` right after the import — it no-ops `SetFocus` and births top-level windows at (-32000, -32000). **`IsShown() == False` does not mean no window:** `LauncherDialog.__init__` calls `SetFocus()` on a control, and the dialog came up `IsShown() False` / **`IsActive() True`** at (68, 44) — a real window over Moss's work, taking the keyboard, so NVDA abandoned what she was doing to read a test dialog. `console_smoke` legitimately has to `Show()` (that a window appears during a stall is the thing under test); it positions off-screen and uses `ShowWithoutActivating()`. Tests run while the user is using their computer.

**The `stuck` replay is the highest-yield bug-finding loop.** `user_data/*.play.jsonl` records a `stuck` flag per command. `[r for r in rows if r['stuck']]` from Moss's real park is a ready-made bug list. **Replay every distinct stuck command against current code, each on a fresh copy of the real park**, and classify the reply as works / guides-you (contains "did you mean") / dead end. Start here when hunting bugs. **Careful with the classifier:** an answerable "did you mean" CONTAINS "I couldn't find", so a naive substring check reports working suggestions as failures.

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
- **Every did-you-mean must RAISE `_DidYouMean`, not return the sentence.** Returning a sentence turns the suggestion into a question you can't answer — Moss followed one such instruction literally and looped six times in one session. `_resolve_retry` splices the picked name back into the original line and re-runs.
- **Any answerable did-you-mean must contain "yes" AND `yes` must resolve it.** Pinned by `did_you_mean_smoke.py`. Wording is freely rewordable in announcements.txt; the invariant is what the smoke enforces.
- **The miss is the WORD, not the phrase.** `_resolve_retry` splices `miss`→choice into the ORIGINAL line, so `yes` re-runs the whole command with just that word fixed.
- **Room lookup is article-agnostic** (`cat house` finds `the cat house`) — via `_name_key()`. Any collision check must be as loose as the matcher it protects (a `_name_taken` compare on raw strings is stricter than the ambiguity it exists to prevent, and refuses names that would actually resolve fine).
- **Any regex that strips words needs a word boundary.** `_normalize_input`'s politeness stripper used `[\s,]*(please|thanks|…)?[\s.!?]*$` — `[\s,]*` matches ZERO characters, so `ty` came off the end of real words (`Verity`→`Veri`, `Rusty`→`Rus`, silently). Requires `[\s,]+` now. An optional separator is not a boundary.
- **Group scoping** (`_bare_group_scope`, `_resolve_collective`) only fires when EVERY word in the filter portion is known group vocabulary — otherwise `old Bessie` (a creature) gets misread as "old" the group filter + "Bessie". `_as_room_type(synonyms=False)` in group scoping so a creature named 'Wild' isn't reinterpreted as the glade type.
- **`did_you_mean`s are handled per-player.** Pending state lives under `who=`. **The console always passes `--name`** — so if a fix and its test both exercise the no-name path, they'll both miss a real bug in the named path. Always exercise the layer the way the console actually calls it.
- **Care verb picks the mode.** `pet`/`hold` = creatures only (affection); `refill`/`fill`/`top up`/`feed`/`clean`/`water` = meters only; `care`/`tend` = both.
- **Bare care/pet/refill = everyone** — the affection twin of bare `refill` → every meter. An empty target in affection/both mode → `"everyone"`.
- **Shipped LIST additions reach existing parks via `user_data/text/_shipped/`.** Same idea as the announcements baseline, generalised to every player-editable list: `tff_engine.top_up_text_file(live_path, shipped_text)` records what we last shipped and appends only what's new since. Covers the park-wide pools, every species' six text files, and every `park_words/` file. **Append-only** — never rewrites, reorders, or removes. Entries are matched by `entry_key` (the part before the first `|` or `=`), so a reworded description or a `word = off` counts as the player's edit and isn't duplicated; a deleted entry was in the baseline so it never creeps back. **The cautious branch is load-bearing** exactly as for announcements: no baseline → record one, add nothing. Word files take their snapshot for ALL of them at once in `_seed_all_word_files` (called from `_ensure_content`) — a file that snapshots lazily, on the rare turn something reads it, records a later shipment as "always been there" and silently swallows it. `tff_vocab.TOP_UP` is the hook that keeps `tff_vocab` dependency-free. **When you add an entry to a shipped list, that's all you do** — the top-up carries it to existing parks; don't hand-edit anyone's `user_data/`.
- **Wording changes reach existing parks via `announcements_baseline.txt`.** The file records what the game last shipped. A line still exactly as we wrote it → follows the game; a line changed by so much as a comma → the player's, permanently. **The cautious branch is load-bearing:** with no baseline (first run after this landed, or player deleted it) nothing is refreshed. Without proof a line is untouched, staying out of the way beats being helpful. `load_announcements` returns the list of refreshed keys.

## The world model (things worth knowing before touching state)

- **The DEN is an overflow catch, not a family nursery.** Room litters with no space overflow to `state["den"]` (not the village), tagged `den_role:"young"` + `in_den_since`. Young wait through childhood, then head to the WILD once `is_mature` (disabled young → village) unless the player welcomed them into a room. **Parents never move.** The village doesn't breed (`auto_breed_village` is a no-op).
- **The village is a PURE sanctuary** — a permanent home for those who can't return to the wild (disability) or old ones who'd rather stay. Meters frozen; nothing breeds. Every "waiting for a room" string was reworded to "a home / settled / no one needs moving."
- **Adoption is space-first.** `adopt <species>` in tff_play AND the desktop Species dialog's "Bring them home" both place the pair into a compatible room with two free slots, or REFUSE with a build-a-room nudge — neither touches the village. Shared engine helpers `find_room_for_pair` / `has_compatible_room` are the single source of truth.
- **Pairs are forever, until death.** `move_creature_to_room` and `move_creature_to_village` don't touch `pair_id` or `last_breed_per_pair`. Both halves keep their `pair_id` regardless of where they go. Only true wild emigration (death) calls `_release_partner`. (Moss has flagged lifelong monogamy for everything as misrepresentative — most animals don't. The intended shape is a per-species `pair_bond` word (`life` / `season` / `none`) in the species JSON, not a code rule. Not built; see the bonding note below for why it's much easier now than it was.)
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

**Moss plays via a running SERVER + console.** The server is a long-running process — code edits need a **`tff_server.py … --port 8765` restart** to take effect; sound edits need a **console relaunch**. `reload` re-reads content (species JSONs, park_words, announcements) but not Python.

Before diagnosing a bug from a transcript: **check commit time vs. when the server last restarted.** Multiple "my fix didn't work" scares have been stale in-memory code. Newer creatures in the same transcript acting correctly (right names, right corpus) is how you can date the restart. Their names being wrong-species-blends is the giveaway that the wrong CORPUS was in memory.

## Conventions for adding things

- **Reading or writing player-editable files:** use `TEXT_DIR`, `TYPES_DIR`, `SPECIES_DIR`, `ROOM_TYPES_DIR`. All point under `user_data/`. Never construct paths under `assets/` for writes — assets/ is read-only after first launch.
- **New tunable setting:** add to `DEFAULT_SETTINGS` with a comment. If runtime-adjustable, add to `SettingsDialog.INT_FIELDS` or `FLOAT_FIELDS` with a plain-language label. Avoid `SpinCtrl` for the dialog input; the existing `_add_int` / `_add_float` use plain `TextCtrl`.
- **New species property:** add to the species spec JSON, expose in `SpeciesEditorDialog` with a label + StaticText help below the input group, save in the editor's save handler. If it's a duration, use `add_duration` (not `add_int`) so modders can type "5 minutes". Decide whether the field belongs in the basic view (parented to `scroll`) or the Advanced collapsible (parented to `adv_window`) — default to Advanced. **Also expose it in `tff_species_author.py`** (build + update helpers) and in the text-layer edit flow (`EDITABLE_FIELDS`, `_EDIT_FIELD_LABELS`, `_edit_values_for`, `_pending_edit`) — otherwise a text-first player can't set it.
- **New player-visible string:** register a key in `DEFAULT_ANNOUNCEMENTS` (`tff_announcements.py`) AND `_ANNOUNCEMENT_DOCS`. Load via `_say(key, default, **kw)` in the text layer; use `format_announcement` in the GUI. For events about multiple creatures, ship `_one` / `_many` variants + `_offline_one` / `_offline_many` if it can fire from offline catch-up. Wire through a `_announce_*` helper that picks the variant.
- **New age field on creatures or species:** ALWAYS use `_seconds` suffix. ALWAYS read via helpers (`cat_age_seconds`, `species_*_seconds`, `species_old_age_seconds`, `_spec_seconds`) rather than `cat["age_seconds"]` directly — the helpers handle backward-compat with old `_days` saves and the elder/retire merge. Add a one-shot `*_announced` flag if you need an on-transition announcement; backfill in `load_state._migrate_age` so old saves don't flood.
- **New player-visible vocabulary:** if a word or synonym is a player-choice (not a rule), give it its own `park_words/*.txt` file BY DEFAULT with a `_DEFAULT_*` seed. Hard-coding is the exception needing a reason. See `feedback_vocabulary_belongs_in_text_files` in user memory.
- **New default species:** drop the JSON spec in `assets/types/species/<id>.json` AND `user_data/types/species/<id>.json`. Drop the text-pool directory in BOTH `assets/text/species/<id>/` AND `user_data/text/species/<id>/` with the standard files (`names_male.txt`, `names_female.txt`, `descriptions.txt`, `pet_responses.txt`, `disabilities.txt`, `colors.txt`). It appears in the SpeciesDialog automatically. **Don't add it to a village seed list** — there is no village seed any more (`new_state` is empty).
- **New tool in the text layer:** ships with a `dev/*_smoke.py` covering it (Moss's only safety net). Wire through `_say`/announcements for every player-visible string. If it's a new verb, add did-you-mean coverage.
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
