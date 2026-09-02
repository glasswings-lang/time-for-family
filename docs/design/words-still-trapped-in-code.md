# Words still trapped in code

An audit, 2026-08-10, of player-visible text in the text layer that the keeper
**cannot** reword by editing a file. Read by hand, file by file — no script,
because a regex can't tell a sentence the player hears from a key the parser
passes to itself, and that distinction is the whole audit.

This is a Claude-written note for the next Claude. The decisions in it are
The keeper's; the findings and the recommendations are mine.

---

## Part 1 — how the surfacing actually works today

There are **three** separate mechanisms, and they don't cover the same ground.

### 1. `announcements.txt` — whole sentences

`_say(key, default, **kw)` in [tff_play_core.py:425](tff_play_core.py:425).
Looks the key up in the live `ANNOUNCEMENTS` shelf; falls back to the code-side
`default` only if the file hasn't loaded. An **emptied** line means silence and
is checked first, so blanking a message turns it off rather than reverting it.

- 939 keys registered in `DEFAULT_ANNOUNCEMENTS`; 854 lines in the keeper's live
  `user_data/text/announcements.txt`.
- 353 `_say` call sites in `tff_play.py`.
- `dev/announcement_registry_smoke.py` ratchets this at **0** — every `_say`
  key is registered and documented.
- Wording changes reach existing parks through `announcements_baseline.txt`.

**What the ratchet does not see:** a string that never goes through `_say` at
all. The registry smoke checks that every key is registered — it cannot check
for sentences that were never given a key. That blind spot is Part 2.

### 2. `park_words/*.txt` — vocabulary lists

44 files under `user_data/text/park_words/`. `tff_vocab` holds the seeds; the
`_load_*_words()` helpers read the files; `top_up_text_file` carries new shipped
entries into existing parks without touching the player's edits.

`dev/vocab_surfacing_smoke.py` ratchets this at **0**, and it walks the real
syntax tree of all 15 modules — it is a good detector.

**But it only asks whether a list of words is in a file. It does not ask which
direction the words flow.** Most of these files are **input only**: they decide
what you may *type*. The word the game *says back* is still the English in the
code. See Part 3 — that is the largest single finding here.

### 3. Species / room-type content files

Names, descriptions, colours, pet responses, disabilities, closeness lines —
all per-species text pools under `user_data/text/species/<id>/`, plus the
park-wide pools. These are genuinely player-owned and work well.

### The model to copy

`park_words/how_close.txt` ([tff_vocab.py:789](tff_vocab.py:789)) is the one
place that gets it completely right, and it should be the template for
everything in Part 3:

> a table of **output labels**, keyed by a stable internal tier name
> (`beloved`, `warming`, `stranger`), seeded to a file with a header that says
> plainly: *"You can't add stages or move the thresholds — how fast a bond
> grows is a rule. What it's CALLED is yours."*

`critter_fields.txt` / `room_fields.txt` are the other right answer: one file
carries **both** halves, and "the first word listed is the one the game prints
back", so translating the file moves the menu too.

---

## Part 2 — sentences with no key at all

Every one below is player-visible and cannot be reworded from any file.
Grouped by how much it matters.

### 2a. The lines read most often

**The room description** — `_describe_room`,
[tff_play.py:968](tff_play.py:968). This is the single most-printed block in
the game.

```
{name} ({a} {type} room) - {n} of {cap} slots filled:
  (empty)
  Care: {…}.
```

**The creature line** — `_describe_creature`,
[tff_play.py:641](tff_play.py:641). Every room listing, every `list`, every
`look`. The words inside come from files; the frame around them does not.

```
{name} - a {mood} {stage} {sex} {species} ({age} old), {fuss}
(unnamed)
```

**The breeding tag on every creature row** — `_breed_tag`,
[tff_play.py:606](tff_play.py:606):

```
, can breed in {duration}
, too old to breed
under a minute
```

**The paging footer** — `_render_page`,
[tff_play_core.py:2452](tff_play_core.py:2452). Shown at the bottom of every
long list.

```
{title} ({n}), showing {a}-{b}:
{title}, {a}-{b} of {n}:
'next' for more
'back a page'
'all' for the whole list
Page {a} of {b} -- say {moves}.
```

⚠️ This one is worse than uneditable: it **quotes the English words back**.
`park_words/paging.txt` lets you rename `next` to `onwards` — and the footer
carries on telling you to say 'next'. Renaming a paging word makes the footer
lie.

### 2b. Loss and birth — the emotional beats

**The send-off** — `_departure_note`, [tff_play.py:10785](tff_play.py:10785):

```
{name} has grown up and set off into the wild to live.
{n} little ones have grown up and headed into the wild: {names}.
{name} has set off for the wild.
{n} have set off for the wild: {names}.
 (You can see everyone who's left with 'look memorial'.)
, and {n} others
```

**The memorial rows** — `_memorial_note` / `_memorial_view`,
[tff_play.py:3815](tff_play.py:3815). The title and the empty state are
`_say`; the actual entries are not.

```
  - {name} the {species}{note}
who {giver} gave the {item} to
who was given the {item}
 — 
```

**The newborn introduction** — `_meet_line`,
[tff_play.py:5864](tff_play.py:5864):

```
{name} - a {colour} {sex}
{line}, {description}
```

**Who is expecting** — `_expecting_view`,
[tff_play.py:3894](tff_play.py:3894). "No pairs are expecting right now" is
`_say`; the answer when there *are* some is not:

```
Expecting babies soon:
  - a {species} pair in {room} ({n} on the way)
```

**The multi-room breeding summary** — [tff_play.py:6124](tff_play.py:6124):

```
New litters in {rooms}.
 ({n} didn't catch, breed again)
{names} is expecting.
{names} are expecting.
{n} more pairs are expecting, on the way.
The other {n} room is resting or waiting for a pair.
The other {n} rooms are resting or waiting for a pair.
Nothing bred this time.
```

### 2c. Relationships

`_relation_to` + `_company_summary`, [tff_play.py:300](tff_play.py:300). The
sentence "Here with them: …" *is* `_say`; every relationship word inside it is
code:

```
partner / partners
friend / friends
parent / parents
child → "little one" / "little ones"
sibling / siblings
close to → "companion" / "companions"
```

Also `_gifts_summary` fragments, [tff_play.py:363](tff_play.py:363):
`{item} from {giver}` and `and {n} more`.

### 2d. Group labels — echoed back on nearly every bulk command

`_group_label`, [tff_play.py:1648](tff_play.py:1648):

```
all the {adjectives} {noun}
{label} in {location}
male / female / males / females
bonded / single
ones / creatures
```

And the refusals built on it —
[tff_play.py:4523](tff_play.py:4523) and
[tff_play.py:5152](tff_play.py:5152):

```
{Label} -- no one to move.
{Label} -- no one to care for there right now.
Move them where? Say: move <group> to <room or village>. For example: move everyone in Indoor 1 to village.
{name} is already in {village}.
You don't have any {species} to care for right now.
Gave every {species} some love: {reactions}.
You don't have any {group} right now.
  - {creature} - in {place}
```

Note `_sex_adj` here returns a flat `"male"`/`"female"` and ignores the
species' own `sex_label_male` / `sex_label_female`, which `_sex_word`
([tff_play.py:291](tff_play.py:291)) does honour. Two answers to the same
question in one file.

### 2e. Catalogs and readouts — the pattern is consistent and backwards

In every catalog, the **empty state** got a `_say` key and the **content** did
not. So the game can tell you in your own words that it has nothing to say, and
only in English when it has something.

`_meters_overview`, [tff_play.py:7520](tff_play.py:7520):
```
Care meters:
  - {room}: {meter} {level}.
Could use a top-up: {list}. (Say 'refill all' to fill every meter.)
Everything's topped up — nobody's going hungry.
```

`_single_meter_overview`, [tff_play.py:7364](tff_play.py:7364):
```
{Meter}, room by room:
  - {room}: {level}
Top it up everywhere with 'fill {word} everywhere'.
```

`_species_catalog`, [tff_play.py:7577](tff_play.py:7577):
```
Animals in your park:
  - {species} — {n}, in {places}
No animals in your park yet.
Others you could welcome, if you'd like: {names}. (Build them a home, then 'adopt <name>'.)
, and {n} more
```

`_adoptable_catalog`, [tff_play.py:7608](tff_play.py:7608):
```
No animals start with '{L}' yet. Say 'animals' to hear them all.
Animals starting with {L}: {names}. Welcome one with 'adopt {first}'.
You already keep: {list}.
{n} animals you can welcome — say 'adopt <name>', or 'animals c' for just one letter:
  {L}: {names}
```

`_room_types_catalog`, [tff_play.py:7654](tff_play.py:7654):
```
Kinds of room you can build:
  - {name} — for {who} — needs {cost}
no animals yet
  ...and {n} more kinds.
```

`_meter_kinds_catalog`, [tff_play.py:7678](tff_play.py:7678):
```
Care meters, by kind of room:
  - {name} rooms: {labels}
  ...and {n} more kinds.
```

`_settings_overview`, [tff_play.py:7416](tff_play.py:7416) — header and footer
are `_say`, the dials themselves are not:
```
  - {label}: {value}.
```
plus `_setting_value_words`, [tff_play.py:7389](tff_play.py:7389):
```
1x — life runs at the speed the numbers say
{v}x — {v} times SLOWER than the numbers say
{v}x — {v} times faster than the numbers say
```

`_species_blurb`, [tff_play.py:9198](tff_play.py:9198):
```
No write-up for {plural} yet, but one of them might be described as: {line}.
No write-up for {plural} yet.
They live in: {list}.
Say 'adopt {name}' to welcome a pair, or 'edit {name}' to change how they're written.
```

`_loaded_species_list` / `_room_type_menu` / `_loaded_room_list` /
`_recipe_words` / `_room_list_of`, scattered around
[tff_play.py:3780](tff_play.py:3780), [9238](tff_play.py:9238),
[10047](tff_play.py:10047), [10257](tff_play.py:10257),
[9651](tff_play.py:9651):
```
(none loaded)
, and {n} more (say 'animals' to hear them all)
nowhere yet -- make a room type first
none yet
nothing yet
```

Area replies, [tff_play.py:8283](tff_play.py:8283) — the lines are `_say`, the
pieces spliced into them are not:
```
{room} — {n} creatures
{n} empty rooms here too: {names}
{n} empty rooms: {names}
elsewhere in the park
nothing else here yet
none yet
```

### 2f. The teach / forget / words cluster

Ironically, the part of the game that explains that the words are yours.
[tff_play.py:1795](tff_play.py:1795) onward — note `teach_syntax` and
`forget_syntax` *are* `_say`, and every reply beside them is not:

```
Got it -- '{word}' now counts as '{canon}'.
Got it -- '{word}' now means the {species}.
I don't know '{meaning}' myself, so I can't point '{word}' at it. Use a verb or animal I already know.
Okay -- I've forgotten '{word}'. It's just words again now, not a move. (Teach it again any time with: teach {word} = <a verb or animal I know>.)
'{word}' is a word I'm built to know, not one you taught -- so there's nothing to forget. If it's doing the wrong thing, point it where you want with: teach {word} = <the verb you mean>.
I don't have '{word}' as a taught word, so there's nothing to forget.
You haven't taught me any new words here yet -- I'm running on my built-in vocabulary.
Words you've taught me here:
  {word} -> {canon} (an action)
  {word} -> {species} (a creature)
Say 'forget <word>' to remove one, or teach it again to change what it points at.
For a whole batch at once, hand-edit your word-list file (say 'vocab' for its location).
```

And the 19 file labels in `vocab_files()`,
[tff_play.py:2567](tff_play.py:2567) — the list of your editable word files,
itself uneditable: *"Actions — what a kin does (pet, feed…)"*, *"Everyone —
words that care for all"*, *"Newcomers — 'someone new' words (adopt asks
which)"*, *"Everywhere — words meaning 'in every room'"*, *"Let live — words
that welcome a species to a room"*, *"Describing — age / sex / mood / bond
words"*, *"Grouping — 'all' words and words to skip"*, *"Politeness — padding
peeled off a command"*, *"Walkthrough — your skip / cancel / done words"*,
*"Questions — your own ways of asking"*, *"Groups — your names for kinds (the
oldies…)"*, *"Rooms — nicknames for your rooms (the cottage…)"*, *"Room types —
names for KINDS of room (hutch…)"*, *"Meters — names for care meters (grub =
food)"*, *"Create — what 'make a ___' makes (pond = room)"*, *"Answers — your
yes / no words (mhm = yes)"*, *"Spellings — mend little slips (fro = for)"*,
*"Views — words for the game's own views (the fallen = memorial)"*,
*"Phrasings — natural phrasings (find = look, where is = look)"*, plus
*"{Species} — nicknames"*.

Also `_taught` / `_did_you_mean_creature` fragments,
[tff_play.py:3625](tff_play.py:3625):
```
the group "all the {phrase}"
a creature named {names}
```

### 2g. Making and editing content

The walkthrough **questions** are all `_say`. The **recap** is not —
`_species_answers_so_far`, [tff_play.py:9252](tff_play.py:9252), 25 labels:

```
Here's what we have so far:
  {label}: {value}
(Say 'back' to redo the last one, or 'cancel' to drop it.)
```
labels: `Called`, `What they are`, `Colours`, `They're like`, `They live in`,
`You`, `They grow`, `Girl names`, `Boy names`, `Babies come in a`, `Reactions`,
`Some are born with`, `Names are`, `Females are`, `Males are`, `Care they use`,
`Grown up at`, `An elder at`, `Babies stay with mum for`, `Expecting for`,
`Rest between litters`, `Chance of twins`, `Extra babies from love`,
`Extra babies from good care`, `How often that happens`.

The **"right now: …"** values in the edit flow — `_edit_field_current`,
[tff_play.py:9571](tff_play.py:9571). `edit_ask` is `_say`; everything it
splices in is code:

```
not set yet
whole names / blended names
{a} to {b}
+{n} bigger heaps the more they're loved (0 = off)
+{n} bigger heaps in a well-kept home (0 = off)
nowhere yet
an ordinary appetite (1)
{n} -- hungrier than usual
{n} -- easier than usual
{n}% chance of twins
{n} written
none written yet
{female} / {male}
```
and its room twin `_room_edit_room_field_current`,
[tff_play.py:10067](tff_play.py:10067): `not set yet`, `nothing yet`.

Plus `_life_stage_words` labels, [tff_play.py:7490](tff_play.py:7490):
`can breed at`, `becomes an elder at`, `rest between litters`,
`a pregnancy lasts`, `babies need their mother for`, `not set yet`.

And the make-a-room / make-a-critter leads and failures,
[tff_play.py:10305](tff_play.py:10305),
[10312](tff_play.py:10312),
[10379](tff_play.py:10379) and [10655](tff_play.py:10655):
```
A home just for {dwellers}. 
'{name}' it is. 
Hmm, I couldn't finish making it: {err} You can try again.
any animal you'd like to add later
```

### 2h. Expand / build

[tff_play.py:7158](tff_play.py:7158) — the *failure* branch immediately above
is `_say`; the success is not:
```
Added {n} slot{s} to {room} - it now holds {count}.
 (that used up your common items after {n}; dig for more to keep going)
a treasure ({n})
an object ({n})
```

### 2i. Other modules

**`tff_species_author.py`** — [322](tff_species_author.py:322),
[329](tff_species_author.py:329), [335](tff_species_author.py:335),
[351](tff_species_author.py:351):
```
That species has no id, so I can't save it.
Couldn't write the species file: {e}
Couldn't make the species' text folder: {e}
Couldn't write {fname}: {e}
```

**`tff_room_author.py`** — [191](tff_room_author.py:191),
[197](tff_room_author.py:197):
```
That room type has no id, so I can't save it.
Couldn't write the room type file: {e}
```

**`tff_engine.py`** — `format_duration_human`,
[4677](tff_engine.py:4677), and the recipe formatters,
[6009](tff_engine.py:6009): `day/days`, `hour/hours`, `minute/minutes`,
`second/seconds`, `0 seconds`, `have all`, `need {…}`, `{n} more {item}`,
`common item`, `treasure`. These appear in every age, every duration and every
build cost the game prints.

**`tff_aliases.py:91`** —
`Got it -- from now on "{nick}" means {room}, just for you.`

**`tff_server.py`** — mostly good (it goes through
`A.format_announcement`). The joiners are code: `{name} ({species})`,
`{a} and {b}`, `{a}, and {b}`, `{names} and {n} more`.

**`tff_console.pyw`** — the whole window, read by NVDA every session:
```
Time for Family - Console
Time for Family - Console  ({server})
Transcript:
Command:
Type a command and press Enter (look, adopt cat, dig 30, move Misy to Indoor 1, care for Indoor 1, pet Wisker). Up/Down recalls earlier commands. 'quit' closes the window.
Working...
Couldn't reach the park to do that: {exc}
Couldn't reach the park: {exc}\nCheck the address and password, or that the server is running.
a new home is ready - {rooms}
arrived: {names}
moved on: {names}
Another keeper tended the park: {parts}.
Another keeper tended the park.
```

**`tff_term.py:34`** —
`Type a command, or 'help'. Ctrl-C or 'quit' to leave.`

**`play.pyw`** — the launcher, the first thing anyone sees:
`Time for Family`, `How do you want to play?`, `&Just me`, `&Host and play`,
`J&oin someone else's park`, `&Park file:`, `B&rowse...`,
`&Address of the park:`, `Pass&word:`, `Por&t:`, `Your &name:`, `&Play`,
`&Cancel`, `Choose a park file`, `Park saves (*.json)|*.json`, and the three
mode explanations (*"Your park, on this machine…"*, *"Your park, open to
others…"*, *"Play in a park someone else is hosting…"*).

### 2j. `tff_grammar.py` — the entire help text

`help` is the command a stuck player reaches for, and **every word of its
output is in code**. The docstring says *"The WORDS stay the keeper's"* — the verb
*synonyms* are, from `actions.txt`. The English around them is not.

The sheet's own frame, [tff_grammar.py:219](tff_grammar.py:219):
```
WHAT YOU CAN SAY
One line per thing the game does. <angle brackets> are for you to fill in; [square brackets] mean you can leave it out.
The WORDS are yours -- they live in park_words/actions.txt and you can add, reword or turn off any of them. The SHAPES are the game's rules.
This sheet is written by the game from its own table, so it can't drift out of date. If a verb changes, the line here changes with it.
THE WORDS IN ANGLE BRACKETS
WHAT EACH ONE TAKES
    also: 
Type a command in plain words. <angle brackets> are yours to fill in; [square brackets] can be left out.
  you can also say: {words}
```

The 15 slot meanings, [tff_grammar.py:56](tff_grammar.py:56): `creature` /
*one animal, by name*; `group` / *several animals -- 'all the cats', 'the elder
ones'*; `room` / *a room, by name*; `place` / *the village, the den, or the
park*; `kind of animal` / *'cat', 'glimmer' -- a species, not one animal*;
`kind of room` / *'indoor', 'aviary' -- the template rooms are built from*;
`meter` / *something a room needs -- 'water', 'food'*; `thing` / *something
from your pockets*; `number` / *a number*; `your own words` / *a name or a
description, whatever you like*; `direction` / *north, south, east, west, in,
out*; `on or off` / *which way to set it*; `letter` / *a single letter, to page
through a long list*; `word I know` / *a verb or a kind of animal already in
the game*.

The 22 verb notes, [tff_grammar.py:83](tff_grammar.py:83): *"with nothing
after it, the room you're standing in"*, *"step back out to the park"*,
*"without a room, the one you're standing in"*, *"reaches only where you're
standing"*, *"the room you're standing in"*, *"out in the park, and you need
materials"*, *"give &lt;thing&gt; to &lt;creature&gt;"*, *"rename &lt;creature
or room&gt; to &lt;new name&gt;"*, *"a name only you see: remember
&lt;room&gt; as &lt;name&gt;"*, *"the server does this one; here it just
explains it"*, *"expand &lt;room&gt; by &lt;number&gt;, or expand &lt;room&gt;
with &lt;a treasure or object&gt;"*, *"shrink &lt;room&gt; to &lt;number&gt;,
or shrink &lt;room&gt; by &lt;number&gt;. Never goes below what lives there."*,
*"convert &lt;room&gt; to &lt;kind of room&gt;"*, *"either converts a room, or
opens the editor"*, *"edit &lt;animal or kind of room&gt;"*, *"which animals a
room will take"*, *"with nothing after it, tells you which way it's set. Name a
room to set just that one; add 'follow the park' to hand it back"*, *"who is
with whom. Out in the park: who is on their own, and where their people are"*,
*"the park's own dials; 'settings all' for every one"*, *"your word for
something the game already does"*, *"tidy names -- gives anyone sharing a name
their own"*, *"re-read your word and species files"*, *"asks you to confirm
first, on purpose"*, *"reset confirm -- starts the park over"*.

---

## Part 3 — the direction problem

**The biggest finding, and not one any existing ratchet can see.**

Several word files are input-only. The park will *understand* your word and
then answer in its own. Each of these should follow the `how_close.txt`
pattern — a labels table read back out of the same file.

| What | Type it | Hear it back | Where the English lives |
|---|---|---|---|
| Life stage | `describing.txt` — teach it `wee = baby` | always `baby` / `adult` / `elder` | `_stage_word`, [tff_play_core.py:186](tff_play_core.py:186) |
| Mood | `describing.txt` | always `beloved` / `happy` / `content` / `lonely` | `_mood_word_for`, [tff_play_core.py:193](tff_play_core.py:193) |
| Meter level | `meters.txt` names the meters | always `full` / `fine` / `getting low` / `needs attention` | `_meter_word`, [tff_play_core.py:247](tff_play_core.py:247) |
| Time units | `time_words.txt` — *"What you CALL it is yours"* | always `day` / `hour` / `minute` / `second` | `format_duration_human`, [tff_engine.py:4677](tff_engine.py:4677) |
| Paging | `paging.txt` — rename `next` | footer still says **'next'** | `_render_page`, [tff_play_core.py:2452](tff_play_core.py:2452) |
| Settings | `settings.txt` — rename a dial | `settings` still prints the shipped label | `SETTING_LABELS`, [tff_vocab.py:1221](tff_vocab.py:1221) read at [tff_play.py:7428](tff_play.py:7428) |
| Relationships | nowhere | `partner` / `friend` / `parent` / `little one` / `sibling` / `companion` | `_relation_to`, [tff_play.py:300](tff_play.py:300) |
| Sex, in a group label | species JSON `sex_label_*` is honoured elsewhere | `male` / `female` regardless | `_sex_adj`, [tff_play.py:1653](tff_play.py:1653) |

`critter_fields.txt` proves the fix is cheap: `tff_vocab.field_words()` already
returns `(typed, labels)` from one file. `setting_words()` returns only
`typed` — adding the labels half is a small change with a large effect.

---

## Part 4 — a stale duplicate

`_breed_status_clause`, [tff_play.py:5849](tff_play.py:5849), holds the nine
reasons a room can't breed as hard-coded English:

```
tried but no luck this time / no breeding pair yet / still too young /
too old to breed now / still bonding / still growing up /
resting after a recent litter / needs caring for first / couldn't breed ({status})
```

Commit 821e6ea surfaced those nine to `announcements.txt` (`breed_no_pairs`,
`breed_still_bonding`, `breed_all_resting_many`, …) for the single-room path at
[tff_play.py:5942](tff_play.py:5942). **This function has no callers left** —
it is dead code from before that change. Safe to delete; worth deleting, so a
future reader doesn't wire it back in and reintroduce the split.

---

## Part 5 — the comments

The comment density in this codebase is unusually high and mostly *earns its
place*: the majority record why a thing is shaped the way it is, often naming
the bug or the transcript that caused it. That is the right kind of comment for
a project where the reviewer can't read code and the next reader is a fresh
Claude. Nothing here argues for trimming them.

Three notes:

1. **[tff_grammar.py:41](tff_grammar.py:41)** — *"The WORDS stay the keeper's --
   verb synonyms live in park_words/actions.txt … and the sheet shows whatever
   they have set."* True of the synonyms, and read as a general claim it is
   wrong: the notes, the slot meanings and the sheet's own headings are all in
   code. Worth narrowing so nobody trusts it.

2. **[tff_play.py:684](tff_play.py:684)** — *"No hardcoded reactions live here
   -- the text files are the single source of truth."* Accurate and verified;
   pet responses really do come entirely from the species pools.

3. **[tff_vocab.py:1148](tff_vocab.py:1148)** and
   [tff_vocab.py:1166](tff_vocab.py:1166) — *"The first word listed is the one
   the game prints back, so translating this moves the menu too."* Accurate for
   the field files. The same sentence is *not* true of `settings.txt`, which is
   the asymmetry in Part 3.

One structural thing that is not a comment but belongs here: three player-word
lists sit inline in regexes rather than in files —
[tff_play.py:3145](tff_play.py:3145) folds `little ones` / `wee ones`,
`grown ups`, `old timers` into `babies` / `adults` / `elders`. These are input
normalisations, so the harm is smaller than Part 3, but they are player
vocabulary in code and `groups.txt` is where they belong.

---

## Part 6 — what I'd do, in order

1. **Give `_describe_creature` and `_describe_room` announcement keys.** Two
   templates, the most-read output in the game, one afternoon's work.
2. **Fix the paging footer.** It actively misleads anyone who renames a paging
   word. Small and self-contained.
3. **Add the labels half to `settings.txt`**, mirroring `field_words()`.
4. **Surface the four output-label tables** — stage, mood, meter level, time
   units — as `how_close.txt`-shaped files. This is the single largest gain in
   words-per-hour, and the pattern already exists to copy.
5. **Sweep the catalogs** (Part 2e). Mechanical: each is a header, a row
   template and a footer.
6. **Delete `_breed_status_clause`.**
7. **Then** consider a smoke that catches the *next* one. The registry ratchet
   can't, by construction. A plausible shape: for a set of representative
   commands, run them, and assert that every sentence in the reply traces to a
   key in `_TURN_KEYS` or to a content file. That is a real piece of work and
   should not block items 1–6.

Nothing above is a bug. Every one of these lines works. They are simply the
lines the keeper cannot reach, in a game whose stated rule is that they can reach
all of them.

---

## Resume ledger — READ THIS FIRST

Written 2026-08-10 at the end of the session that acted on this document, so
the next one doesn't re-derive it. **The audit above is still accurate about
WHAT is trapped; this says what has since been freed.**

### Done

| | |
|---|---|
| renaming (8 lines) | on the older stranded keys where they existed |
| moving (12) | |
| caring + meters (13) | the lines read most often |
| breeding (9) | the nine reasons a room can't breed |
| building + converting (15) | including the most-read line in the game |
| **the direction problem** | life stage, mood, meter level, time units, relationships, sex-in-a-group-label, and the paging footer all answer in the player's words now |
| `_breed_status_clause` | the dead second copy this document spotted — deleted |
| paging `word = off` | it was the only word file ignoring the convention |
| the settings labels | the last one-way file — 2026-08-11. Rename a dial in `settings.txt` and the settings list now follows. Two things fell out of doing it: `settings.txt` was seeded LAZILY (it only appeared once you'd already said 'change something', so the file naming the park's dials didn't exist for anyone who hadn't found the verb — now seeded with the rest in `_seed_all_word_files`), and one shipped label had an `=` inside it (`digs allowed per day (0 = no limit)`), which split its own line in the wrong place and cost that dial its name in the file that names it. |

### Counts, and why they went UP

`dev/hardcoded_sentences_smoke.py` reads **207**, having started at "131".
Both re-measurements were the ruler being short, not a regression:

- 123 → 149: it wanted a capital at the front, excusing every sentence
  starting with an animal's NAME.
- 126 → 207: it wanted an end-stop, excusing sentences in brackets, sentences
  ending in a placeholder, and **every heading** — including all eighteen
  descriptions of the player's own word files.

It is now over-inclusive on purpose and counts the tail-half of a joined
sentence separately, so the real figure is nearer **157**. `orphan_messages`
is at **67**, down from 87.

### Next, in the order I'd take them

1. **`next` with no list open** answers "I don't know the word 'next' yet".
   A kin hit this. A paging word with nothing to page should say so kindly.
2. **~~The creature and room lines~~** — done 2026-08-11. `creature_line`,
   `creature_age_old`, `breed_tag_soon`, `breed_tag_too_old`, `room_heading`,
   `room_empty`, `room_care`. The `{a}` in both frames is worked out from the
   word that follows it, so a mood or a room type beginning with a vowel no
   longer reads "a anxious cat". (An earlier version of this note claimed the
   at-a-glance block a big room falls back to was still hardcoded. It isn't --
   `_room_at_a_glance` was already `_say`-ing every line. Checked 2026-08-11.)

   **Part 2b — the emotional beats — done 2026-08-11.** The send-off
   (`departure_grown_one` / `_many`, `departure_and_others`,
   `departure_see_memorial`), the newborn introduction (`meet_line`,
   `meet_line_with_personality`) and the expecting list (`expecting_title`,
   `expecting_row`, `expecting_where`, `expecting_how_many`). The two
   departures for a creature who left for the WILD reuse the stranded
   `wild_emigration_one` / `_many` rather than adding a third message for the
   same event -- the process rule below, applied. The memorial rows and the multi-room
   breeding summary followed the same day (`memorial_row`, `memorial_note`,
   `memorial_gift_from`, `memorial_gift_given`, and the ten breeding-summary
   keys). **Part 2b is clear.** No stranded twins existed for these -- the
   orphaned breeding messages are per-PAIR and keyed on `pair_id`, a different
   shape and a jargon word; they want retiring, not wiring up.

   **Part 2c — done 2026-08-11.** The relationship SINGULARS turned out to be
   done already (`_relation_to` reads `describing_labels()[("kin", …)]`); what
   was still in code was the plural of each, in a second table inside
   `_company_summary`. The keeper's call: they belong in describing.txt beside the
   singulars, not in announcements.txt -- they are words, not sentences. Six
   new lines, `call two or more partners = partners` and so on.

   **And a bug sitting on top of them.** `_company_summary` grouped companions
   by the WORD `_relation_to` returned, then looked each group up by the
   English name of the tier. So renaming 'partner' in describing.txt did not
   reword that line -- it *emptied* it. Every partner silently vanished from
   "Here with them:", for the crime of being called something else. Grouping is
   by tier now (`_relation_tier`), and only the printing reads the file. Pinned
   in two_way_words_smoke; four checks fail on the old code.

   **Part 2d — done 2026-08-11**, along with `_gifts_summary`'s two fragments
   (`gift_from`, `gifts_and_more`). The `_sex_adj` inconsistency this document
   flagged had already been fixed; what was still wrong was bigger and next to
   it. `_group_label` built the phrase echoed back on nearly every bulk
   command out of the RAW TIER NAMES -- `filters["stage"]` is `"baby"`, the
   internal key, never the word for it -- so a park that calls a baby a wee
   one was still told "all the baby cats". Plus four code-side nouns:
   males/females, bonded/single, ones/creatures. Six new describing.txt lines
   and two keys (`group_label_all`, `group_label_in`); every word in the
   phrase now comes from the file. Three checks in two_way_words_smoke, all
   three fail on the old code.

   **Part 2e — done 2026-08-11.** Twenty-three keys across the seven catalogs:
   the care readout, one meter room by room, the animals you keep, the animals
   you could welcome, the kinds of room, the meters each kind has, and the row
   in the settings list. The backwards pattern this document named is gone --
   the content is worded from the file now, same as the empty state always
   was. Seven checks in play_smoke, all seven fail on the old code.

   **Part 2 of the audit is finished.** What remains of the whole document is
   Part 3 (the direction problem -- cleared 2026-08-10/11), Part 4 (the dead
   `_breed_status_clause` -- deleted), and Part 5's three comment notes, of
   which the tff_grammar:41 one is still worth narrowing. The live backlog is
   now whatever `dev/hardcoded_sentences_smoke.py` counts: 173, down from 207
   at the start of 2026-08-11.

   **help** — done 2026-08-11 too, but only half of it, and the half left is
   the bigger one. The sentence above the verb table and the four blocks under
   it are now `help_table_intro` / `help_intro_extras` / `help_groups` /
   `help_your_words` / `help_one_word`; blanking one turns that section off.
   **The 28 per-verb notes in `tff_grammar.VERBS` are still in code** — they
   are most of what `help` actually prints. Not done here because *where they
   should live* is a real decision and the keeper's, not mine: an announcement key
   each (`help_note_move`), or a `park_words/` file shaped like the two-way
   ones (`move = what it does`), which would sit beside actions.txt where the
   verb's own words already live. The second is more in keeping; it is also
   more work. Ask before building either.
3. **~~Twelve older keys whose code fallback differs from their shipped
   line~~** — done 2026-08-11, and NOT harmless. The direction varied: eight
   fallbacks were stale, but on four the CODE held the better wording and the
   player never saw it, because the shipped line is what actually prints.
   `miss_actions_hint` is the sharp one — a long comment above it explains why
   the old seven-verb list was replaced, and the replacement went into a string
   nothing prints, so the wall the keeper hit was still there. Fixed both ways, and
   `announcement_registry_smoke` now compares the two copies so they can't part
   again.

### The one process rule worth keeping

**Check for a stranded twin BEFORE freeing a sentence.** Three commits went by
before the keeper spotted that this work and the orphan pile were the same job —
by then nine new keys duplicated a stranded message for the same event, which
is the exact confusion the orphan pile IS. Every batch since has cleared both
at once.

---

## What is left, measured 2026-08-12

`dev/hardcoded_sentences_smoke.py` reads **173** (207 at the start of the day):
156 in `tff_play`, 7 in `tff_play_core`, and a handful each in `tff_server` /
`tff_carer` / `tff_aliases`. `orphan_messages_smoke` reads 65.

Grouped by where they sit, largest first:

1. **Making and editing a thing** — `_advance_species_session`,
   `_advance_room_session`, `_edit_values_for`, `_species_answers_so_far`,
   `_edit_field_current`. Roughly 40. The hints when an answer doesn't parse
   ("I couldn't make a name out of that -- try letters, like 'owl' or 'sea
   dragon'"), the collision refusals, the recap. **Take these next.** It is
   where a kin and a non-coder actually spend their time, it is the flow a kin
   was in when the park went quiet on it, and a walkthrough that answers in
   words you cannot change is a conversation you cannot have in your own
   language.
2. **The `words` command's description of each word file** — 15, one per file
   ("Walkthrough — your skip / cancel / done words"). Mechanical, and they are
   labels ABOUT the player's own files, which is its own small irony.
3. **Group refusals** — "You don't have any {} right now", "Gave every {} some
   love: {}", "{} is already in {}". Part 2d freed the group LABEL; these are
   the sentences the label sits inside.
4. **Teaching and forgetting a word** — `taught`, `forget`, 8 between them.
5. The tail: the away report, paging internals, `_setting_value_words`'
   explanation of what a dial's value means, and the top-up notices.

Nothing here is a bug. Every one of them works. They are the lines the keeper
cannot reach, in a game whose stated rule is that they can reach all of them.

---

## Resume ledger — 2026-08-12

The day the count went **207 -> 72**. Written for the next session; the
measurement above ("What is left, measured 2026-08-12") was taken mid-day and
is now stale in its numbers but right in its shape.

### Freed today

| | |
|---|---|
| the park's dials | `settings.txt` was the last one-way file; editing the shipped LINE is the rename |
| paging with nothing to page | four different wrong answers, one of them offering to LEARN 'more' as 'move' |
| the creature line, the room block | the two most-printed blocks in the game |
| help | the sentence above the verb table and the four blocks under it |
| the emotional beats | send-off, newborn, expecting, memorial, breeding summary |
| bond words, plural | and a rename that silently DELETED partners from "Here with them:" |
| the group phrase | built from raw tier names, so a renamed stage never showed |
| the catalogs | seven listings whose empty state was editable and whose content wasn't |
| the two copies of a message | twelve had drifted; on four the CODE held the better wording and nobody saw it |
| the walkthrough | hints, collision refusals, recap, step-back |
| your word files' own names | the labels on the door to every other file |
| teaching + forgetting | both functions existed and NOTHING dispatched them |
| what a place IS | the village and den describing themselves |
| teaching, name refusals, carer hints | `tff_carer` had no editable path at all |
| room nicknames, auto-breed, animals-by-letter | `tff_aliases` likewise |
| bulk replies, page foot, den nudge | the last sizeable cluster |

### Bugs that fell out of the work

Every one was the same shape: **a sentence that reads perfectly until you
change a word.**

1. **Renaming 'partner' deleted people.** `_company_summary` grouped
   companions by the WORD and looked them up by the tier's English name, so a
   rename emptied the line instead of rewording it. Silent.
2. **`forget pet` deleted a shipped line** from actions.txt — my own bug,
   caught an hour later by a check I had written for something else.
3. **A question that punished you for following it.** "Say 'items' to see
   what there is to dig up" — saying it threw the half-made room away.
4. **A name in quote marks kept the quote marks**, forever, everywhere.
5. **Renaming a room to itself-with-a-'the' was refused** as a clash with
   itself.
6. **`make` was in no list of words the game knows**, because making is
   handled before the verb parse.
7. **A renamed village was a name no kin could be seen saying.**

### The one number that is not the point

`hardcoded_sentences_smoke` reads **72**. What is left is genuinely tail: the
settings VALUE explanations ("4x — 4 times SLOWER than the numbers say"), the
away report, the console and server banners, the top-up notices, a few
walkthrough asides, and `_edit_field_current`. None of it is read often.

`orphan_messages_smoke` was at 65 that day and had not moved — that pile wants
a different kind of pass (deciding which stranded GUI messages to RETIRE, which
is the keeper's call, not a mechanical sweep). That pass happened on
2026-09-02: `ALLOWED_ORPHANS` stands at **40** now, and the reasoning behind
each retirement is in `silent-announcements-audit.md`.

### If you take one thing from this document

The process rule that keeps proving itself: **check for a stranded twin BEFORE
freeing a sentence.** Twice today the right answer was to wire up a message
that already existed in every player's file rather than register a new one.

And the newer one, learned the hard way in the same session: **an absence
check that travels alone proves nothing.** See `dev/lonely_absence_smoke.py`.
