# Testing TFF

<!-- Split out of CLAUDE.md on 2026-08-26. The root file had grown to
447 lines and 10,707 words, and the single most important fact about this
project -- that the keeper cannot read code -- was line 63 of 447, one
bullet in a wall. Anthropic's own large-codebase guidance says a root file
should hold "pointers and critical gotchas" and that "everything else
becomes noise". This is the everything-else, kept in full. -->

## Tests

Plain-Python smoke tests. All under `dev/`. Run whichever ones cover what you
touched.

**The section below is a GUIDE to the ones worth knowing about, not the whole
list.** It held 53 of 122 on 2026-08-31 while the root file described this
document as "the smokes, every ratchet number" -- so the complete index now
lives at the end, and `dev/docs_current_smoke.py` fails if a smoke is missing
from it or a ratchet number here stops matching the code.

- `dev/headless_smoke.py` — the **engine**: content loads, adopt, save/reload, age, breed, build a room and decay it, and the player-action cores. Asserts no wx comes in with it.
- `dev/ui_smoke.py` — builds `play.pyw`'s launcher headlessly, so a file split can't break construction unnoticed. **It no longer guards a GUI** — the windows it was written for were deleted; it now overlaps `launcher_smoke` and is kept for the wx-import check.
- `dev/console_smoke.py` — the console survives a **stalled park**. One rule: the UI thread never calls the backend. Threshold 75%.
- `dev/play_smoke.py` — drives `tff_play.command` end to end, sandboxed. Every new text-layer feature ships coverage here.
- `dev/species_author_smoke.py` / `dev/room_author_smoke.py` — the text-side authoring flows.
- `dev/fumble_smoke.py` — a fuzzer with four moods proving `command()` never raises, empties, or walls.
- `dev/typo_forgiveness_smoke.py` — the forgiveness rules.
- `dev/did_you_mean_smoke.py` — every suggestion is answerable: contains "yes", and `yes` resolves it. Pins the invariant, not the wording.
- `dev/question_forms_smoke.py` — politeness words and normalisation.
- `dev/own_sentences_smoke.py` — what the park says is in the code; `announcements.txt` holds only the keeper's own lines.
- `dev/launcher_smoke.py` — `play.pyw` builds, each mode shows only its own fields, your sign-in is yours and not the copy's, and opening the game goes straight back to your park (29 Dec 2026).
- `dev/orphan_messages_smoke.py` — messages the game can no longer SAY. RATCHET: `ALLOWED_ORPHANS` is **40** of 703, and may only go DOWN.
- `dev/announcement_registry_smoke.py` — every `_say` key is shipped and documented, or it never reaches `announcements.txt`. RATCHET: must stay at **0**.
- `dev/hardcoded_sentences_smoke.py` — whole SENTENCES nobody can reword, the hole the other two ratchets can't see. RATCHET: `MAX_HARDCODED` is **69**, and may only go DOWN. Don't narrow the scan to lower it.
- `dev/lonely_absence_smoke.py` — an absence check that travels alone can't tell 'correct' from 'nothing happened'. RATCHET: **0** — a rule now, not a ratchet.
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
- `dev/rooms_keep_things_smoke.py` — **a room can hold something, and give it back.** The first brick under *rooms-that-are-places*: `keep <thing> in <room>` / `take <thing> from <room>`, symmetric by rule. Pins that the thing LEAVES your pockets and comes back (so "it worked" can't mean "it was copied"), that several things are named on one line, and — the pair that could not both work before — that `put <thing>` keeps while `put <creature>` still moves.
- `dev/thing_slot_smoke.py` — **a phrasing rule that says `<thing>` actually fires.** The gate answered False for every thing the player owned, because `_resolve_gift_item(phrase, stock)` was called as `(state, p)` and the resulting AttributeError was swallowed by a broad `except`. Any rule using `<thing>` silently never fired, while `phrasings.txt` offers `<thing>` as a slot you may write. Pins the yes AND the no, so it can't pass as `return True`. Verified failing on the pre-fix code.
- `dev/whole_sentence_phrasing_smoke.py` — **a short rule must not eat a long sentence.** `phrasings.txt` has TWO readers and the prefix one runs first, so `how is everyone = look` used to turn `how is everyone doing` into `look doing` — answered *"Did you mean dog?"*. Pins the short rule, the longer sentence, AND that a one-word rule still rewrites a head (the thing the fix could have broken). Verified failing on the pre-fix code.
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
- `dev/ask_for_another_smoke.py` — **every question that can have several answers asks if there's another**, for animals and rooms, typed one at a time (29 Dec 2026). A new question that takes several goes in it.
- `dev/names_with_dashes_smoke.py` — **a name is found however its dash is typed**, 'edit room' means a room, and nothing is renamed (29 Dec 2026).
- `dev/shared_park_quick_smoke.py` — **a command reads things once**: counts the files a shared park opens per command, that backups are still looked at, that anyone who leaves is still told of, and that a player keeps one connection (29 Dec 2026).
- `dev/report_smoke.py` — **"report" arrives.** From a solo game, a joined park and a kin typing into the park; everything is shown before it goes; one that can't get through is kept; the server opens an issue, against a pretend GitHub (30 Dec 2026).
- `dev/tucked_away_smoke.py` — **an egg is an egg**: laid, tucked away in its nest, not a pet, hatched when there's room; and somebody in a cocoon comes out as themselves (29 Dec 2026).
- `dev/others_moves_smoke.py` — **somebody else's move is told as theirs.** No typed command, and "you" becomes their name, in both windows (29 Dec 2026).
- `dev/server_start_smoke.py` — **a park can live on a server.** Started from one file, with an owner and no window; stopped by a signal with nothing lost; a guesser is stopped and a kin with an old password doesn't lock the house out; and the files in deploy/ agree with each other (29 Dec 2026).
- `dev/people_smoke.py` — **everybody comes in as themselves.** A real server: the owner, two kin with a password each, and the shared one. What each may do is checked on the doing (reset, bring back, remove, settings, edit), that a password never reaches the feed or a file, and that a blanked list opens its spare (29 Dec 2026).
- `dev/life_stages_smoke.py` — **an animal's stages of life are its own list.** Every row of the table in docs/design/life-stages.md: any number of stages, the four ways a life can go on (stay, the wild, round again, somebody new), and that changing the list never sends anybody backwards. Made, changed and typed about the way a player does it (28 Dec 2026).
- `dev/one_clock_smoke.py` — **a shared park and a park played alone are the same park.** The same park, hours and luck go through both, and what comes out has to match to the letter, news included. Also that the server calls none of the engine's passes itself: it used to have its own copy of the list, and the two drifted (28 Dec 2026).
- `dev/park_is_kept_smoke.py` — **the park isn't lost, and what happens in it is told.** From five people reading the code instead of trusting the checks (28 Dec 2026). A blank save opens the newest good copy and says so; one something else has hold of is left alone; the park's path with the other kind of slash loses nothing; a pause holds births and growing up; babies are told, alone or shared; a park looked in on every half hour still breeds.
- `dev/readers_found_smoke.py` — **what those five found in what you can type.** Every line in it did the wrong thing first: a new command read as the answer to an old question, `pet Ty` petting everybody, a room's nickname rewriting somebody's own writing, things kept in a room destroyed with it, `1%` meaning every time.
- `dev/did_what_was_typed_smoke.py` — **the move did what was typed, and nothing wider.** From the play record: `adopt 4 fish` brought two, `beckon mini` beckoned the whole room, `cansel` became a need's word, and `move all elders` from one room emptied another (28 Dec 2026). Also that what is typed whole stays whole (names with "to" or "and" in them, a disability with a comma, two moves on one line), and the words that used to dead-end: needs cat, needs here, babies here, train, dig 1000. And that moving one of a pair to the village says who is left behind and lets them pair again, `autobreed park`, and `breed dogs` leaving the cats alone. And picking animals out by colour and family, and a baby being born with the colours, disability and parents it was given.
- `dev/elders_dont_hide_couples_smoke.py` — **a retired pair in a room must not hide the younger ones.** `breed` said "there'll be no more litters here" in a pond that had one fifty minutes later (27 Dec 2026). Names the couple who are bonding or growing up, lets brothers and sisters pair (family only changes how often a baby has a disability), and pins that a save is on the disk before it replaces the old one.
- `dev/engine_size_smoke.py` — **how much machinery there is, and it may only go DOWN.** RATCHET: `MAX_MACHINERY` is **14807**. Sage, on the plan to grow a new model alongside the old one: *"I don't want the code to blow up in size over that. Cause you and I both know that's what claude's automaticly going to reach for."* Right, and "I'll be careful" is worthless from a maintainer who won't be the one to notice — the default instinct is an adapter layer, a compatibility shim, the old path kept just in case, and the file quietly doubles. So it enforces the bargain `what-a-file-can-say.md` set before any of this was built and which had already been forgotten once: **the feature pays for itself by deleting code rather than adding it.** Every step of moving rules into files must remove what it replaces IN THE SAME CHANGE, or it becomes a conversation with the keeper instead of a quiet commit. It counts **statements via the syntax tree, not lines** — so comments and docstrings are FREE (this codebase's comments carry the reasoning and several are the only record of why something is as it is; a guard that made explaining things expensive would be actively harmful), reflowing can't game it or trip it, and `dev/` is outside it so writing a smoke stays free. Legible to someone who can't read code: not "is it cleaner" but **did the number go down**. It would already have caught the measure layer, which grew the engine and deleted nothing because nothing was migrated onto it yet.
- `dev/time_of_day_smoke.py` — **what part of the day it is**, which the park had never known at all. Sage, noticing the absence: *"The lack of day/night/afternoon is concerning."* It had a live consequence in everybody's `ambient.txt` — the shipped line "A quiet afternoon." was said at three in the morning, because it is a string in a pool and there was nothing to check it against. No clock was built: all time here is real time, so morning means morning where the keeper is. Pins that every hour lands somewhere and **night WRAPS** (22:00 → 05:00 is one stretch, and an off-by-one there would leave the small hours nameless); that the WORD is the keeper's while the stretch is a rule (`times_of_day.txt`, the `how_close.txt` bargain); that `when: it is evening` works **against their own word**, so a park that renamed evening to teatime writes `when: it is teatime`, and a bad time is reported listing their words rather than the shipped English; and that `[time]` is the one substitution an ambient line gets — creature and room names still are not, as that file's header has always said. **And it pins the collision that was invisible:** `tff_vocab` already had a `time_words` (how long an hour IS), the first draft of this shadowed it, and `time_of_day_word()` returned a table of seconds — caught only because something asked for a word and got a number, so both tables are checked here together.
- `dev/moments_smoke.py` — **a rule the keeper can write: when this, say that.** The thing the three floors (measures, thing-state, marks) were built for, and the answer to the fear that started the arc — a mechanic living only in Python stops being extendable the day nobody with Python access is around. A block in `moments.txt` pairs `when:` lines with a `say:`; **two `when` lines mean both, and there is no "and" in the file** (Sage's rule — a joining word lives in Python; a person writes the second line). Pins, worst mistake first: it says it ONCE and re-arms only after the condition stops and returns, so a moments file has no rate limit in it and no number to keep in step with a need's decay; several animals at once is **one line** (the NVDA rule, and the reason `say many` exists); a mistake is SAYABLE — a moment that can't be read never fires, which looks exactly like one whose condition isn't true yet, the worst failure shape this project has, so `check my rules` names the moment and lists the levels that thing *does* have; a rule about a thing not yet dug up is **not** a mistake (every moment about an object is written before the object is found); and every example in the shipped file is commented out, so nobody's park starts saying new things because it updated. Required `tff_rules.read_blocks(repeatable=...)` — a repeated label used to overwrite silently, which would have read half the rule you wrote and said nothing. `vocab_surfacing_smoke` caught the file's own labels hard-coded on the first run — the one feature whose whole point is that nothing is locked in code was about to ship with its vocabulary locked in code, exactly as it once caught `NEED_FIELD_WORDS`; they live in `park_words/moment_fields.txt` now.
- `dev/marks_smoke.py` — **one idea of a mark: the park's memory of having already said something.** The park did this SEVEN times by hand in three shapes — said-once-forever (`elder_announced`, `retired_announced`, `den_announced`), said-once-but-re-arms (`no_room_warned`, cleared when a room appears so a future loss can warn afresh), and keyed-and-re-arms (`needs_low_noticed` per need, `meters_low_noticed` per meter). The third shape is the useful one and it was reinvented twice within a fortnight of itself. `speak_once` is the whole pattern in one call: say it when it BECOMES true, stay quiet while it holds, speak again after it stops and returns — which a moment written in a file needs and whose author must never have to think about it. It is the NVDA rule with teeth: a line said forty times an hour is somebody re-implementing this and getting the *clearing* subtly wrong. **The check that matters most is the boring one** — an existing park must not wake up and re-announce every elder it has, so the old field names are read THROUGH, and clearing reaches both stores or the halves disagree in silence. Also pinned: nothing grows a save it needn't (a condition that came and went takes its dict away with it), and **`settled` is deliberately NOT a mark** — it looks like one but a settled creature stays instead of drifting to the wild, so it is a fact about the animal, not a note about what's been mentioned; checked here so nobody tidies it in later. Its own control caught a real gap on the first run: an empty mark name was being stored under `""`.
- `dev/carried_things_smoke.py` — **a thing in your pocket is still a thing.** The pockets were a bare count, so "a carried thing cannot have a state" got mistaken for a fact about the world when it was a fact about a dict — Sage: *"being in a place doesn't stop nothin. you can hide a lazer pointer in your pocket just fine and have it still be on."* The fix is not a second storage shape but the rule a stack always meant: **things stack while they are IDENTICAL**, and one that has become different stands on its own. A slot keeps `count` for the alike ones and `ones` for the individuals, so a park that has never used it is byte-identical to before. Pins that the count a person means is the count they get (turning your last pointer on must not make it vanish from `things`), that it goes both ways (clear the last state and it rejoins the pile, or a permanent singleton reads as a different object forever), and the two that would be **silent**: a state has to survive the SAVE — `_migrate_collectibles` rebuilds every slot from scratch, so anything it doesn't name is dropped without a word — and it has to survive TRAVELLING, so giving someone a pointer that is on hands them one that is on, and picking one back up off a shelf returns the pointer that was on rather than a fresh one.
- `dev/thing_state_smoke.py` — **a thing can BE something, not just be somewhere.** The park had four ways for an item to exist and not one of them could hold a state, so Sage's laser pointer had nowhere to be *on* and the proof-of-concept's five words (has, set, clear, is, change) had no floor. Two things land together and both are pinned here: a gift on a creature and a thing kept in a room are ONE record now (`_take_one_from_inventory` + `_placed_record`, each previously written out twice), and a placed record can carry a `state` dict — a bare flag is a name set to True, a named value is the same dict with something else in it, so `upgrade it to brass` is the same mechanism and not a second one. The merge half is a refactor, so the bar is that nothing changed: a gift still raises a bond and a kept thing still does not, a kept thing still remembers its section and a gift still has none, both doors still refuse the same way. **A state deliberately DOES nothing** — no slot, no meter, no need — because whether an object should change anything is the keeper's open question and building the floor must not quietly answer it. The check that would be silent if it broke is the save/load round trip through the real door: **a pointer that is on has to still be on tomorrow**, and nothing else in the suite would notice. Found while writing it, and fixed separately so the merge stayed provably behaviour-free: `give_none_left` ("You've no {thing} left to give.") was registered, wired and unreachable — `giftable_items` drops a stack at zero, so a used-up thing came back as *no such item*.
- `dev/measures_smoke.py` — **one idea of a measure, and proof it says what the six said.** The park has six numbers that move (room meters, a need that runs out, a need you teach, affection, a bond, age) and had six ways of asking about them; `tff_engine.measures_on` / `measure_on` is one way, so a condition written in a FILE can ask about any of them without Python knowing which kind it is. The layer only READS — every number still lives where it always did — so the whole safety argument is that it agrees with the function that used to own each measure, and that is checked by comparison at 223 values including every ladder floor and a hair either side, not by example. Pins three things besides: a rung is a KEY and never a printed word (rename 'getting low' and no condition changes its answer), a bond is per keeper, and age is the one measure that is NOT a floor comparison — baby-ness is a `mature_at` timestamp and elder-ness is age against a species threshold, which is why a measure reports a rung rather than exposing floors.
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


---

## The ratchets, and their numbers

Every counted limit in the suite, read out of the code itself.
`dev/docs_current_smoke.py` fails if a number here stops matching the
constant it names -- so this table cannot quietly go stale, and a ratchet
cannot be loosened without the change showing up in this file too.

| constant | value | where | what it counts |
|---|---|---|---|
| `ALLOWED_ORPHANS` | **40** | `dev/orphan_messages_smoke.py` | messages the game can no longer SAY (of 703). May only go DOWN. |
| `MAX_GUESSING` | **10** | `dev/raw_phrase_smoke.py` | verbs that guess for themselves what a word means. May only go DOWN. |
| `MAX_HARDCODED` | **69** | `dev/hardcoded_sentences_smoke.py` | whole SENTENCES nobody can reword. May only go DOWN, and never by narrowing the scan. |
| `MAX_LEAKS` | **2** | `dev/verb_leak_smoke.py` | verb names written into code instead of read from the verb table. |
| `MAX_LONELY` | **0** | `dev/lonely_absence_smoke.py` | absence checks travelling alone. A RULE now, not a ratchet -- it may not rise off 0. |
| `MAX_REPLY` | **6000** | `dev/fumble_smoke.py` | characters in a single reply. A threshold, not a ratchet: a wall of text is an accessibility fault, not a debt. |
| `MAX_TODO` | **0** | `dev/vocab_surfacing_smoke.py` | player words still trapped in code with no paper trail. Held at 0. |
| `MAX_VERB_TABLES` | **2** | `dev/verb_leak_smoke.py` | places that keep their own idea of what the verbs are. Two is one too many; it is capped, not blessed. |
---

## Every smoke, in one line each

Generated from each file's own opening docstring line, so it says what the
smoke says about itself rather than what somebody remembered. Held complete by
`dev/docs_current_smoke.py` -- a new smoke that is not in this table fails the
suite, which is what stopped this list falling 69 behind a second time.

| smoke | what it holds |
|---|---|
| `dev/adopt_browse_smoke.py` | The adoption list scales -- browse by first letter, no wall. |
| `dev/age_in_your_hours_smoke.py` | A creature's age is printed in the hours the PLAYER lives in. |
| `dev/amount_words_smoke.py` | How you say HOW MANY is a word in a file. |
| `dev/announcement_registry_smoke.py` | Every player-visible line the text layer speaks is reworkable in plain text. |
| `dev/answer_words_smoke.py` | Yes and no belong to the player too. |
| `dev/areas_reachable_smoke.py` | An area the park NAMES is an area you can go to. |
| `dev/areas_smoke.py` | The park has a shape, and it costs nobody their exits. |
| `dev/autobreed_heartbeat_smoke.py` | The per-room switch works while you're PLAYING. |
| `dev/autobreed_room_smoke.py` | A room may carry its own auto-breeding answer. |
| `dev/away_report_smoke.py` | You get told what happened while you were gone. |
| `dev/blames_the_right_word_smoke.py` | The park must not say it doesn't know a word it demonstrably knows. |
| `dev/bond_countdown_smoke.py` | "soon" is not an answer; say how long. |
| `dev/bonding_smoke.py` | The bonding clock belongs to the creature, not to the couple. |
| `dev/bonds_smoke.py` | 'bonds': who is with whom, without sifting name by name. |
| `dev/breed_escape_smoke.py` | Smoke for two fixes (2026-07-24): |
| `dev/breeding_scale_smoke.py` | Breeding a big room stays linear in the pairs. |
| `dev/buckets_smoke.py` | A marble stays in its bucket -- the lower modules never reach back up. |
| `dev/care_reach_smoke.py` | You reach what is where you are, and are told what you don't. |
| `dev/catalog_verbs_smoke.py` | The 'show me what there is' verbs are the player's too. |
| `dev/console_smoke.py` | Console responsiveness smoke test: the window must survive a stalled park. |
| `dev/creation_seed_smoke.py` | 'make a room type' must not name the room type "Type". |
| `dev/data_verbs_smoke.py` | A verb declared in a file is a verb the game can hear. |
| `dev/den_overflow_smoke.py` | Babies take an empty suitable room before the den. |
| `dev/docs_current_smoke.py` | The documentation cannot quietly fall behind the code. |
| `dev/did_you_mean_smoke.py` | A "did you mean X?" always tells you how to answer it. |
| `dev/dig_finds_smoke.py` | A treasure should not read like an acorn. |
| `dev/dual_stack_smoke.py` | A park answers at BOTH kinds of address, so 'localhost' isn't the slow one. |
| `dev/empty_rooms_smoke.py` | An empty room is not an equally good answer. |
| `dev/expand_reach_smoke.py` | Expand can reach every room, and the one you're in. |
| `dev/expecting_names_smoke.py` | The expecting list says WHO is expecting. |
| `dev/expecting_when_smoke.py` | The expecting list says WHEN the babies arrive. |
| `dev/family_is_a_table_smoke.py` | Who someone can BE to someone else is a table, not an if-chain. |
| `dev/field_words_smoke.py` | The words for WHICH part you're editing are the player's. |
| `dev/fumble_smoke.py` | A 'fumbling kid at the park' fuzz test (`MAX_REPLY` **6000**) |
| `dev/give_anything_smoke.py` | Anything you can dig up can be given, by the name the park calls it. |
| `dev/help_complete_smoke.py` | Every command is on a help page, and every example on every page really works. |
| `dev/go_to_a_creature_smoke.py` | 'go to <creature>' walks you to where they are. |
| `dev/grammar_sheet_smoke.py` | The readable sheet has to stay true. |
| `dev/group_typo_smoke.py` | A mistyped word inside a group must ASK, not wall. |
| `dev/hardcoded_sentences_smoke.py` | A RATCHET on whole sentences the park says that nobody can reword (`MAX_HARDCODED` **69**) |
| `dev/headless_smoke.py` | Headless smoke test for Time for Family's game logic (the "brain"). |
| `dev/here_and_names_smoke.py` | Naming two animals, and 'here' meaning here. |
| `dev/home_by_room_name_smoke.py` | A room you BUILT counts as the kind of room it is. |
| `dev/keeper_vocab_smoke.py` | No action verb dead-ends, and the keeper's own words all land -- |
| `dev/kind_markers_smoke.py` | The words marking "a KIND of thing" are editable, boundary intact. |
| `dev/ladders_smoke.py` | Where a word starts is a number in a file -- and moving it moves nothing else. |
| `dev/launcher_smoke.py` | Launcher smoke test: the mode picker builds, and each mode shows the right |
| `dev/list_park_words_smoke.py` | The words meaning "show me the whole park" are in views.txt. |
| `dev/litter_queue_smoke.py` | A huge `breed` answers now and delivers after. |
| `dev/little_words_smoke.py` | The little words the parser steps over are yours to change. |
| `dev/lonely_absence_smoke.py` | A RATCHET on checks that only say something ISN'T there (`MAX_LONELY` **0**) |
| `dev/meter_draw_smoke.py` | A room's care runs down at the speed of who lives in it. |
| `dev/meter_scope_smoke.py` | The meter bugs the PLAY LOG caught in real play. |
| `dev/name_beats_species_smoke.py` | A creature answers to their own name, even a species' name. |
| `dev/name_collision_labels_smoke.py` | A creature is never named something the parser reads as a group. |
| `dev/name_collision_smoke.py` | Guard: the name check is as loose as the parser it protects. |
| `dev/name_fragment_smoke.py` | A creature's name must not be found inside an ordinary word. |
| `dev/name_variety_smoke.py` | Guard: breeding produces actual variety, not the same few names over and over. |
| `dev/needs_decay_smoke.py` | A species' needs actually run down -- and both clocks agree about it. |
| `dev/needs_not_a_list_smoke.py` | A needs.txt is a structure, not a list, and the top-up must leave it alone. |
| `dev/needs_playable_smoke.py` | A need you can see, and a need you can do something about. |
| `dev/needs_spoken_smoke.py` | A need running low is said out loud, in the species' own words. |
| `dev/needs_word_smoke.py` | You can ASK what wants looking after. |
| `dev/needs_words_smoke.py` | What the park CALLS how a need is doing is a word in a file. |
| `dev/new_kind_of_smoke.py` | 'make a new kind of cat' is a walkthrough, not a wall. |
| `dev/new_shipped_species_smoke.py` | A species the game starts shipping reaches a park that already exists. |
| `dev/nickname_reach_smoke.py` | Your own names for rooms shorten like real ones do. |
| `dev/nickname_shadow_smoke.py` | A name you invented must never shadow a room the park actually has. |
| `dev/no_private_strings_smoke.py` | No real person's name goes to GitHub. |
| `dev/one_reader_smoke.py` | One reader, and it gives the same answers the hand-written ones did. |
| `dev/own_sentences_smoke.py` | The park's sentences live in the game; the file holds only the keeper's own. |
| `dev/open_room_smoke.py` | A room type nobody claims yet is OPEN, not a cat room. |
| `dev/orphan_messages_smoke.py` | A RATCHET on messages the game can no longer say (`ALLOWED_ORPHANS` **40**) |
| `dev/parser_smoke.py` | Unit smoke for tff_parse -- the scoped parser core (P4), tested in isolation. |
| `dev/petting_is_a_need_smoke.py` | Petting is a need like any other -- the gate step of the needs work. |
| `dev/phrase_markers_smoke.py` | One readable line can stand for a whole family of questions. |
| `dev/phrasings_smoke.py` | What you can SAY is a line in a file you can open. |
| `dev/play_log_park_smoke.py` | A play log has to say WHICH park it was typed into. |
| `dev/play_log_who_smoke.py` | A play log has to say WHO typed each line. |
| `dev/play_notes_smoke.py` | Five things found by actually playing the game. |
| `dev/play_smoke.py` | Headless test of the play-by-typing layer (tff_play.py). |
| `dev/playlog_smoke.py` | The play log records every turn, and flags the rough ones. |
| `dev/plural_heads_smoke.py` | A name of several words pluralises the RIGHT word. |
| `dev/question_forms_smoke.py` | Asking about a room in plain words works, including the forms |
| `dev/ratchet_numbers_smoke.py` | The numbers CLAUDE.md quotes for a ratchet must be the numbers in the code. |
| `dev/raw_phrase_smoke.py` | A RATCHET on verbs that guess at what a word means (`MAX_GUESSING` **10**) |
| `dev/recorded_session_smoke.py` | A recorded session -- the park plays a whole game, and says the same things. |
| `dev/reworded_refusals_smoke.py` | The park still knows its own refusals after you reword them. |
| `dev/rooms_keep_things_smoke.py` | A room can hold something, and give it back. |
| `dev/room_author_smoke.py` | Headless test of "make a room" — inventing a new ROOM TYPE without wx. |
| `dev/room_filter_scope_smoke.py` | Guard: a room name INSIDE a phrase is a place, not the thing you asked about. |
| `dev/room_follows_its_type_smoke.py` | A room's meters follow the type it was built from. |
| `dev/room_is_for_smoke.py` | A room you built for somebody has to be able to SAY who it's for. |
| `dev/room_wordiness_smoke.py` | The extra words you can put in front of a room's name are yours. |
| `dev/said_another_way_smoke.py` | Three ways the park argued with itself. |
| `dev/sandbox_guard_smoke.py` | No smoke test is allowed to touch the real park. |
| `dev/server_address_smoke.py` | Joining a park must not require typing punctuation exactly. |
| `dev/server_body_limit_smoke.py` | A malformed or enormous request can't take the server down. |
| `dev/server_hint_smoke.py` | A served park can say what's worth doing right now. |
| `dev/settings_smoke.py` | The park's dials can be read and turned by typing. |
| `dev/shipped_questions_smoke.py` | The game's own ways of asking are in the file too, not just yours. |
| `dev/shrink_smoke.py` | A room can get smaller again. |
| `dev/remove_and_pause_smoke.py` | Removing a room refunds what it cost (build recipe + slot spend); pausing genuinely stops decay and resume doesn't dump the paused stretch as a lump catch-up. |
| `dev/sanctuary_arrival_smoke.py` | A disabled retiree's arrival at the village is written down permanently and announced the same turn, even on a read-only `look` — the exact case that silently ate it before. |
| `dev/elder_production_smoke.py` | An elder producing an item is announced, summarized — during a real absence, AND during ordinary continuous play, not just after a long gap. Both were computed and silently thrown away before, on both clocks. |
| `dev/expecting_no_room_smoke.py` | An expecting pair whose baby just lost its room is warned, live, one-shot, in real named words — not the raw internal id the never-called original template used. |
| `dev/room_guest_list_kept_smoke.py` | Taking an animal off a room type's guest list SAYS which ones stayed because that room is the only home they have — the keeping was always deliberate, the silence was the bug. Names only the ones actually kept, stays quiet when none were, and reads its wording from `announcements.txt`. |
| `dev/small_words_smoke.py` | The last of the little word lists that had no file. |
| `dev/solo_hears_it_smoke.py` | Playing alone hears what playing together hears. |
| `dev/species_author_smoke.py` | Headless test of "describe a critter" — making a new species without wx. |
| `dev/sound_by_name_smoke.py` | The cue that goes with a reply survives you rewording the reply — matched by message KEY first, wording second (the same fix `_reply_is_nonaction` already had, applied to the positive cues nobody had swept). Also: 'no pairs are expecting' no longer plays the babies chime. |
| `dev/auto_backup_smoke.py` | The park keeps copies of itself on a clock, on BOTH clocks (a solo turn and the hosted heartbeat), reading due-ness off the newest copy's own date rather than a counter. Prunes to `backup_keep` — and **never** prunes the copies made by reset, restore, or an unreadable save. Also the folder-of-your-choosing: a copy goes there, `backups` still lists the ones beside the park too, and an unusable folder falls back rather than skipping the backup. |
| `dev/restore_park_smoke.py` | `restore <date>` puts a copy back and the park on disk really is the old one — checked by reading the save, not the reply. Keeps what was there first. A bare `restore`, an unmatched date, an ambiguous one, and an unreadable copy all leave the park untouched. |
| `dev/backups_list_smoke.py` | `backups` says what copies of your park exist and what is IN each one — rooms, animals, village — so two can be told apart without opening a file. A .bak that isn't a park isn't listed as one; a copy it can't read still is. |
| `dev/unreadable_save_smoke.py` | A park the game cannot READ is copied aside before it carries on. It used to fall straight through to an empty park, which the next save wrote over the original — silently, no warning, no copy. Cost a real park on 2026-09-02. |
| `dev/species_profile_rooms_smoke.py` | Looking an animal up says where it lives in WORDS — "Chinchilla Nook", not the raw key `chinchilla_nook`. Reads the room type's own name, so renaming the room renames it here too. |
| `dev/species_edit_clobber_smoke.py` | Guard: editing one setting on an animal must not rewrite its other files. |
| `dev/species_names_smoke.py` | Guard: no species is silently shipping on placeholder / borrowed names. |
| `dev/species_needs_format_smoke.py` | What a species needs looking after is a file you can read. |
| `dev/species_questions_smoke.py` | Making a critter asks about everything you can change. |
| `dev/spoken_words_smoke.py` | The words the game SAYS BACK are the player's too. |
| `dev/switch_words_smoke.py` | A verb can be more than one word, and 'turn off' is the one people type. |
| `dev/taught_words_smoke.py` | Words you teach land in YOUR files, and 'make' tells |
| `dev/teach_capture_smoke.py` | Guard: a retry after an unknown word must never be swallowed as a lesson. |
| `dev/term_smoke.py` | The terminal client can actually reach a server and play. |
| `dev/text_top_up_smoke.py` | Shipped word lists reaching parks that already exist (top_up_text_file). |
| `dev/thing_slot_smoke.py` | A phrasing rule that says <thing> actually fires. |
| `dev/tidy_names_smoke.py` | Guard: 'tidy names' gives everyone their own name back, and nothing else. |
| `dev/treasure_spend_smoke.py` | A treasure is worth keeping for something again. |
| `dev/typo_forgiveness_smoke.py` | Guard: a near-miss gets a guess you can act on -- whatever kind of word it is. |
| `dev/unfinished_kept_smoke.py` | A half-made animal or kind of room is kept until somebody says `discard`. |
| `dev/word_taken_smoke.py` | A word that already does something can't be taught, or used for a need, as something else. |
| `dev/edit_one_smoke.py` | Editing changes the one thing you name, in every list, and nothing else. |
| `dev/ui_smoke.py` | UI smoke: build the launcher window (play.pyw) headlessly. |
| `dev/verb_leak_smoke.py` | A DESIGN ratchet: nothing but the dispatcher may know (`MAX_LEAKS` **2**; `MAX_VERB_TABLES` **2**) |
| `dev/vocab_surfacing_smoke.py` | The guard that stops player words getting trapped in code (`MAX_TODO` **0**) |
| `dev/solo_backend_smoke.py` | Playing on your own computer (the console's Solo mode) works for ordinary moves, nicknames included. |
| `dev/where_you_stand_smoke.py` | The game keeping track of where you are. |
| `dev/whole_sentence_phrasing_smoke.py` | A short rule must not eat a long sentence. |
| `dev/world_voice_smoke.py` | The park's own life reaches the shared feed, so it is heard without asking. |
