# Testing TFF

<!-- Split out of CLAUDE.md on 2026-08-26. The root file had grown to
447 lines and 10,707 words, and the single most important fact about this
project -- that the keeper cannot read code -- was line 63 of 447, one
bullet in a wall. Anthropic's own large-codebase guidance says a root file
should hold "pointers and critical gotchas" and that "everything else
becomes noise". This is the everything-else, kept in full. -->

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
