# Modding Time for Family

Everything in Time for Family that you can see or say — the animals, the
rooms, the names, the descriptions, the things you find while digging, the
words the game understands and the words it says back — is loaded from plain
files. Change a file, and the game changes.

**You never need to write code.** There are three ways in, and they all write
the same files, so you can mix them freely:

1. **Type it, in the game.** `make a new critter`, `edit cats colours`,
   `make a new room`, `teach fuss = pet`, `change how fast life goes`. The
   game asks plain questions and writes the files for you. This is the main
   way in now — see **[Doing it from inside the game](#doing-it-from-inside-the-game)**.
2. **Open the file and edit it.** Every one of them is plain text or plain
   JSON with a commented header explaining itself. Best for bulk edits,
   translating, or packing a mod up to share.
3. **The desktop window's Mods menu.** Still there, still works — but it is
   being retired, and new things arrive in the text game first. See
   **[The desktop window](#the-desktop-window-being-retired)**.

### When does an edit take effect?

This used to be "restart the game". It mostly isn't any more:

| What you changed | When it counts |
|---|---|
| Anything in `park_words/` | **Your very next line.** No restart, no `reload`. |
| A species' `needs.txt` | **Your very next line.** |
| A species or room-type `.json` | Say **`reload`**. |
| Name / description / colour pools, `announcements.txt` | Say **`reload`**. |
| A sound file | Relaunch the console. |
| The game's Python | Restart the game — or, if you play on a server, **restart the server**. `reload` will not do it. |
| A species or room type newly added to `assets/` | Next time the game starts — see [Installing into a park that already exists](#installing-into-a-park-that-already-exists). |

`reload` re-reads every definition from disk and tells you what it found. It
never touches your save.

> **If you play on a server** (the usual setup for more than one person):
> `reload` is per-process, so run it once and everyone gets the fresh
> content. Code is different — a code change needs the *server* stopped and
> started again, and no amount of `reload` substitutes for it.

## What's in here

- [Starting from nothing, and adding animals](#starting-from-nothing-and-adding-animals)
- [Two folders: assets/ (factory) and user_data/ (live)](#two-folders-assets-factory-and-user_data-live)
- [Doing it from inside the game](#doing-it-from-inside-the-game)
- [The desktop window (being retired)](#the-desktop-window-being-retired)
- [What lives where](#what-lives-where)
- [Colours and inheritance](#colours-and-inheritance)
- [Editing the simple text files](#editing-the-simple-text-files)
- [Words a file invents](#words-a-file-invents)
- [Teaching the game your own words (park_words/)](#teaching-the-game-your-own-words-park_words)
- [Renaming, and growing your name list](#renaming-and-growing-your-name-list)
- [Adding a new species](#adding-a-new-species)
- [Adding a new room type](#adding-a-new-room-type)
- [Adding new items, objects, or treasures](#adding-new-items-objects-or-treasures)
- [Disabilities (representational)](#disabilities-representational)
- [Elders and what they produce](#elders-and-what-they-produce)
- [The wild](#the-wild)
- [Renaming the village](#renaming-the-village)
- [Customising the announcement messages](#customising-the-announcement-messages)
- [Replacing sounds](#replacing-sounds)
- [File format gotchas](#file-format-gotchas)
- [Testing your mod](#testing-your-mod)
- [Sharing mods](#sharing-mods)

## Starting from nothing, and adding animals

A fresh save is **completely empty** — no rooms, no animals, nobody in the
village. That's deliberate: you build the place before anyone moves in.

The order the game expects is **dig → build → adopt**:

```
dig 50
build an indoor room called the parlour
go to the parlour
adopt cat
```

**Adoption is space-first.** `adopt cat` looks for a room that will take cats
and has two free slots, and welcomes a pair into it. If there's nowhere for
them it says so and points you at building, rather than parking them
somewhere. Nobody is ever adopted into the village — the village is a
sanctuary for animals who can't go back to the wild, not a waiting room.

**Thirteen species ship with the game:** cat, dog, rabbit, chicken, fish,
bird, brownie, hamster, hedgehog, mossling, mouse, snail and sprite. Say
`species` to see what's loaded, and `look cat` (or any of them) to read what
that animal actually is.

> **No completion counters, by design.** The game will not tell you "3 of 13
> installed", offer an "install all" button, or nudge you toward collecting
> the set. Optional content stays optional. If you're adding features, please
> keep it that way.

### Adding somebody else's species

Drop the JSON spec into `user_data/types/species/<id>.json` and its text pool
folder into `user_data/text/species/<id>/`, then say `reload`. It'll show up
in `species` straight away.

If you also want it to survive a `user_data/` wipe (a factory reset), put
copies in `assets/types/species/` and `assets/text/species/` too — on launch,
anything missing from `user_data/` is copied across from `assets/`.

### Removing one

Deleting a species removes its spec from `user_data/types/species/` and its
text folder from `user_data/text/species/`. **The shipped copy in `assets/`
is never touched**, so you can always copy it back to undo.

If you have animals of that species, you'll be asked whether to remove them
too (from rooms, the village, and any pending births) before the spec goes;
saying no cancels the whole thing. There's no undo on the animals, so if you
want to keep them, rename the species rather than deleting it.

## Two folders: `assets/` (factory) and `user_data/` (live)

Time for Family ships factory copies of every species, room type, name
pool, and announcement template under `assets/`. The first time you
launch the game, those are copied into a sibling `user_data/` folder
and from then on the game reads and writes only to `user_data/`. The
`assets/` tree is treated as read-only — nothing the game writes for you
(`make a new critter`, `edit`, `teach`, the desktop window's editors) ever
touches it.

What this means in practice:

- **End users** edit files under `user_data/`. To revert a species or
  room type to its shipped default, copy the file from
  `assets/types/species/cat.json` (or wherever) back into
  `user_data/types/species/`. The next launch will load the original.
- **Modders sharing a mod** put their files in `assets/` (or zip them
  for distribution as if they were `assets/` overlays). When a player
  installs the zip into their `assets/`, the next launch propagates
  it into their `user_data/`. The factory-then-live separation means
  player customisations don't get clobbered by mod updates.
- **Hand-editing while playing**: write to `user_data/` for changes
  you want active immediately, or to `assets/` if you intend it as a
  new factory default. Editing `assets/` seeds a fresh `user_data/`,
  and adds *new* entries to an existing one — see below.

### New shipped entries reaching a park you've been playing for a year

Your files are yours: the game seeds them once and never rewrites,
reorders, or removes a line you have. The catch used to be that a park
made a year ago never heard about a treasure, a word, or a name that
got added since — the file already existed, so it was left alone
forever.

So the game now remembers what it last **shipped**, in
`user_data/text/_shipped/` (one file mirroring each of yours). When a
list gains a new entry, that entry is added to the end of your file
under a comment saying where it came from:

```
# Added to the game after this file was written. Yours to keep, reword, or delete.
jar of buttons | Sounds like rain when you tilt it.
```

The rules, all of which you can rely on:

- **Only ever added to the end.** Nothing you wrote is rewritten,
  reordered, or removed.
- **Deleted stays deleted.** An entry you took out was in the shipped
  record, so it's never "new" and never comes back.
- **Your wording wins.** Entries are matched by the bit on the left —
  the name in `name | description`, or the word in `word = meaning`.
  Reword a description and the shipped version is not added alongside
  it. `word = off` counts as an edit too, so a word you switched off
  stays off.
- **Nothing happens on the first run.** With no shipped record, the
  game just writes one down and leaves your file alone. Without proof
  of what your file started from, it stays out of the way.

`_shipped/` is bookkeeping — you never need to open it. Deleting it is
harmless: the game writes a fresh record and, having lost its proof,
goes quiet again rather than re-adding anything.

This covers `treasures.txt`, `objects.txt`, `items_common.txt`,
`items_uncommon.txt`, `ambient.txt`, `closeness.txt`, the two
`names_common_*.txt` pools, every species' six text files, and every
file in `park_words/`. Announcements have their own, older version of
the same idea (`announcements_baseline.txt`) — see *Customising the
announcement messages*.

## Doing it from inside the game

Everything below can be typed. The game asks plain questions, one at a time,
and writes the same files this guide documents — so something you make by
typing can be hand-edited later, and something you hand-edit shows up in the
questions. There is no "advanced mode" you get locked out of.

`help` lists every command. `help <word>` explains one on its own.

### Making a whole new animal

```
make a new critter
```

It walks you through **everything an animal has** — what it's called, what it
looks like, its colours, its names, how it reacts to being petted, what it
needs looking after, how fast it grows, when it can breed, litter sizes, and
so on. Straight through, all of it; there's no short path that leaves things
unasked, because a half-made animal quietly keeping defaults is worse than a
few more questions.

While you're in it:

- **`back`** — redo the last question.
- **`review`** — hear what you've said so far.
- **`you pick`** — let the game choose that one.
- **`cancel`** — stop, nothing saved.

If an answer doesn't make sense it asks again with a hint, rather than storing
something odd.

### Changing an animal you already have

```
edit cats                 (lists everything you can change)
edit cats colours         (goes straight to that one)
edit cats what they need
```

The things you can change are: *what they are, description, colours, names,
reactions, babies word, care word, how they grow, what they need, when they
can breed, when they become an elder, rest between litters, how long a
pregnancy lasts, how long babies need their mother, name style, litter size,
love boost, home boost, where they live, how much they use, twins, disability
chance, disabilities, boy/girl words, their name.*

Say `done` when you're finished.

### Making and changing a kind of room

```
make a new room           (walks you through a new room type)
edit type indoor          (change one you have)
```

A room **type** is the template — its name, how many animals it holds, what it
costs to build, what needs looking after in it, and which animals live there.
A room is one actual place built from that template.

**A room follows the type it was built from.** Change what a type looks after
and every room already built from it catches up on the next command: new
meters arrive **full** (so nobody wakes up to a wall of neglect), a meter the
type dropped is removed, and anything you'd already run down stays where it
was — reconciling is not a free refill. The confirmation names what
changed, so you can see it happened.

### Saying who a room is for

```
let mice live in the mouse house
```

This is for a room type **you invented** that nobody has claimed yet. It opens
the door; it doesn't move anyone in (that's `adopt`).

It will refuse to put a fish in an aviary — if the room's type is already
claimed by other animals and yours isn't one of them, it says so and names the
kinds of room they *do* belong in. And it always writes the answer to the
**species**, never to the one room, because the room's guest list is worked
out from the species every time the game loads. A room-only change would come
undone on your very next command.

### Teaching the game your words

```
teach fuss = pet          (your word for something it already does)
forget fuss
taught                    (everything you've taught it here)
words                     (where your word files live)
words all                 (the full list of files)
```

A word you teach goes straight into `park_words/actions.txt` as an ordinary
line you can reword, turn off, or delete. Nothing is hidden.

You can also just **type your word at it**. When the game doesn't know a word
it asks what you meant, and remembers your answer.

Structural words — `the`, `a`, `and` — are refused, because they're the
scaffolding every other command is built on.

### The park's own dials

```
settings                  (the ones you're most likely to want)
settings all              (every one)
change how fast life goes
```

The names of the dials are yours too, in `park_words/settings.txt` — that file
ships one line per dial spelt out, so editing the shipped line **is** the
rename.

### Your own name for a room

```
remember Indoor 1 as the cottage
```

A private nickname — only you see it, and it's rewritten to the real room name
before the game ever sees it, so two people on one park can't collide. Renaming
a room carries your nicknames with it.

A private nickname works whether you play alone or on a shared park, and so
does `nicknames`, which lists what you've taught it (including any pointing at
a room that no longer exists — a name you can't list is a name you can't
audit). Editing `park_words/rooms.txt` by hand does the same job:
`the cottage = Indoor 1`.

### Everything else worth knowing

| Say this | For |
|---|---|
| `species` | what animals are loaded |
| `look cat` | what a cat actually is — the species' own write-up |
| `rooms` | one line per room |
| `accepts <room>` | which animals a room will take, and free slots |
| `meters` | what needs looking after, everywhere |
| `rename <creature or room> to <name>` | the real name, for everybody |
| `tidy names` | give anyone sharing a name their own |
| `reload` | re-read your files from disk |

## The desktop window (being retired)

The wxPython window still opens and still works, but **the text game is where
the game is now** — new things land there first, and the window is not being
developed further. If you're choosing, choose typing.

In the window: **File → Species** for anything to do with animals (bring a
pair home, add, edit, delete), and **Mods → Manage room types…** for room
types. Both write exactly the same files as the text commands above, into
`user_data/types/species/` and `user_data/types/room_types/`.

Two things to know about deleting there:

- **Deleting a species** removes every animal of that species from your rooms,
  your village, and any pending births. You're warned with the count first.
  There's no undo — if you want to keep them, rename the species instead.
- **Deleting a room type** removes every room of that type. The animals living
  in them move to the village and their pair bonds are cleared; they'll re-pair
  once you build somewhere they can live. Restart afterwards so the room picker
  refreshes.

## What lives where

```
time-for-family/
├── play.pyw                 # the launcher — solo, host, or join someone
├── tff_*.py                 # the game itself — don't touch unless you know Python
├── state.json               # a solo save — don't hand-edit unless you know what you're doing
├── assets/                  # SHIPPED — factory copies, never modified after first launch
│   ├── sounds/              # .wav files — replace any with your own to swap a sound
│   ├── types/
│   │   ├── species/         # factory species specs
│   │   └── room_types/      # factory room-type specs
│   └── text/                # the factory copy of everything under user_data/text/
├── user_data/               # LIVE — created on first launch, copied from assets/
│   ├── types/
│   │   ├── species/<id>.json      # what the game reads, and what the editors write
│   │   └── room_types/<id>.json
│   ├── text/
│   │   ├── species/<id>/          # everything about ONE animal that is words
│   │   │   ├── names_female.txt
│   │   │   ├── names_male.txt
│   │   │   ├── descriptions.txt
│   │   │   ├── pet_responses.txt
│   │   │   ├── colors.txt
│   │   │   ├── disabilities.txt
│   │   │   ├── closeness.txt      # how TWO OF THEM are close (empty = use the park's)
│   │   │   └── needs.txt          # what they need looking after
│   │   ├── park_words/            # ~50 files: the words you TYPE and the words it SAYS
│   │   │   └── creatures/<id>.txt # your nicknames per species
│   │   ├── new_critter/           # what a critter you invent STARTS with
│   │   ├── new_room/              # what a room type you invent starts with
│   │   ├── _shipped/              # bookkeeping: what the game last shipped (see above)
│   │   ├── items_common.txt       # park-wide: common dig finds (used in recipes too)
│   │   ├── items_uncommon.txt     # park-wide: uncommon dig finds
│   │   ├── objects.txt            # park-wide: dig-found objects (`name | description`)
│   │   ├── treasures.txt          # park-wide: dig-found treasures (`name | description`)
│   │   ├── ambient.txt            # park-wide: the park talking to itself
│   │   ├── closeness.txt          # park-wide: how any two animals are close
│   │   ├── names_common_*.txt     # names any species can draw on
│   │   ├── announcements.txt      # every line the game can say
│   │   └── announcements_baseline.txt   # bookkeeping for the line above
│   ├── <save>.json                # a multiplayer park
│   ├── <save>.feed.jsonl          # what happened, for everyone playing
│   ├── <save>.play.jsonl          # every command typed, and whether it worked
│   └── *.aliases.json             # each player's private room nicknames
├── docs/                    # this file, and the design notes
└── dev/                     # the tests — `*_smoke.py`, all runnable by hand
```

**Everything a modder touches is under `user_data/`.** Nothing needs
`assets/` except a mod you intend as a new factory default.

The park-wide text files and the per-species text files get recreated empty if
missing, so you can delete one to clear it, or copy one to use as a template.
Files in `park_words/` re-seed themselves with a fresh commented header, so
deleting one is how you get the instructions back.

The species and room-type JSON files in `user_data/types/` are **not**
auto-recreated if you delete them. If you delete one and want it back, copy it
from `assets/types/` (the factory copy is still there), or make a new one with
`make a new critter` / `make a new room`.

## Colours and inheritance

Each species has a `colors.txt` pool alongside the names and
descriptions files. Each creature is born with two colours, one
inherited from each parent:

- Most births: the baby gets one colour from each parent's colour
  list (random pick from the parent's two colours per slot).
- Mutation slot (default ~5% per colour — the `color_mutation_chance`
  dial; say `settings all` to find it): instead of inheriting that slot, the
  baby rolls a fresh colour from the species' pool. Set the chance
  to 0 for strict inheritance, or to 1 for parents-don't-matter.

Empty pool (`colors.txt` with no entries) = no colours; the detail
panel hides the "Colour:" line entirely. Old saves get a one-time
retroactive roll on first launch under this version, so existing
creatures don't suddenly look identical.

Descriptions can use `{color}` and `{color2}` to mention the
creature's colours inline:

```
A {color} cat with a {color2} blaze on their forehead.
Soft {color} fur and even softer manners.
```

The placeholders are filled in from the creature's stamped colours
at birth, so the prose stays stable across the creature's life.
Descriptions without placeholders work unchanged. If you write
`{color}` but the species' colour pool is empty, the placeholder
becomes an empty string and the engine tidies up the resulting
double-spaces and stray articles.

## Editing the simple text files

The text files (everything under `user_data/text/`) all follow the same
conventions:

- **One entry per line.**
- **Lines starting with `#` are comments** — used for headers and notes.
- **Empty lines are ignored.**
- **Trailing whitespace is trimmed**, so don't worry about extra spaces.

Two of them (`objects.txt`, `treasures.txt`, and per-species `descriptions`
files in some cases) use a `name | description` format with a pipe between
the name and its description:

```
tarnished silver locket | A small clasp marks where a photo once lived.
```

Pet responses use `{name}` as a placeholder for the creature's name:

```
{name} purrs softly.
{name} nuzzles your hand.
```

When the game picks one of those, `{name}` gets replaced with the actual
cat's name.

## Words a file invents

When you give a room meter a `verb_present`, or a species need a `you say:`,
you are not just choosing a caption. **The parser learns the word.**

```
# in a room type's meters
"verb_present": "Fork",  "verb_past": "Forked",   ->  fork the hay
# in a species' needs.txt
you say: brush                                    ->  brush the cats
```

The park says it back in the same file's own past tense — *Forked the hay* /
*Brushed Cinders and Grey* — so the word works in both directions, which is
the point. A file that says a word the game won't hear is the worst shape a
change can take: you make the edit, nothing happens, and the sane conclusion
is that the whole thing is broken.

> **This was documented as working before anybody ran it, and it wasn't.**
> Until 2026-08-19 a meter's verb reached the display only, and the park
> answered *"I don't know the word 'fork' yet"*. The claim sat in a design doc
> and a commit message first. It works now; the correction is kept in place
> rather than quietly edited out, because confident Markdown nobody has run is
> this project's most expensive recurring mistake.

**Three rules, and they matter:**

1. **A word the game already knows is not up for grabs.** Of the eighteen
   verbs the shipped content declares, seven are already commands.
   `pet` / `feed` / `clean` / `tend` / `refill` / `tidy` all already mean
   *care*, which is harmless — but `refresh` reloads your files from disk and
   `visit` walks you to a room. If content could capture those, an existing
   command would silently change meaning in a park somebody has been typing in
   for months. So the shipped word always wins, and your invented verb only
   exists for a word the game doesn't already own.
2. **A two-word phrase whose first word is taken is dropped whole.** `leave
   gifts` can never fire, because `leave` owns that line on its own.
3. **Nothing is lost by the collision** — the need or meter still exists, still
   drains, still shows, and `care` still tops it up. You just reach it by the
   word the game already had.

If your word gets swallowed, pick another one — or teach the game yours:
`teach fork = refill` puts it in `park_words/actions.txt` where you own it.

## Teaching the game your own words (`park_words/`)

If you play by typing (the text/console/server layer), there's a folder of
plain-text files — `park_words/` — where **you teach the game your own
words**, no code. Each file seeds itself with a helpful header the first
time it's used, so you're never staring at a blank. (In a Hearthkin setup
it lives at `~/.hearthkin/park_words/`; standalone, it's beside the game.)

Most files take `your word = something the game knows`, one per line. Three
things work almost everywhere:

- **Add** a word — `boops = pet`, `hutch = outdoor`, `dozen = 12`.
- **Turn one off** — `word = off` removes a word the game ships with, for when
  it gets in the way (see "yard" below).
- **Translate** — turn the English word off and add your own:
  `examine = off`, then `regarder = look`.

Lines starting with `#` are ignored; changes take effect next turn (or after
`reload`). Delete a file and it re-seeds itself with fresh, commented defaults.

### The words you type to DO things

- **`phrasings.txt`** — **what you can SAY, and what it does.** One rule per
  line: the shape on the left, the command it means on the right.

      put <creature> in <room> = move <creature> to <room>
      turn off <switch> = mute <switch>
      cuddle <creature> = pet <creature>

  Say the left, and the game runs the right. Add a line any time — no restart,
  it works next turn. Turn a shipped one off by repeating its left side
  (`<switch> off = off`). If a line is wrong nothing breaks; the sentence just
  carries on to the ordinary way of being understood.

  The words in angle brackets are the finite kinds of thing the game keeps
  track of — `<creature>` `<group>` `<room>` `<roomtype>` `<animal>` `<place>`
  `<meter>` `<thing>` `<number>` `<switch>` `<onoff>` `<text>` — and they are
  **checked**, so a rule only fires when the words really are that kind of
  thing. That's what stops a broad rule like `<switch> off` from eating
  `look at the cats off`.
- **`actions.txt`** — **every verb the game answers to**, as editable lines
  (`examine = look`, `pet = care`, …), grouped by action. Add your own
  (`boops = pet`), turn one off (`x = off`), or translate the lot. Turning a
  word off never breaks the action — the other words still reach it, and you
  can always give it a name of your own.
  **A word here can be more than one word** — `turn off = mute`,
  `shut it = mute`, `what i have = things`. Up to three words, and the longest
  match wins, so `turn off ambient` reaches *mute* even though `turn` on its own
  belongs to *change*. (Before 2026-08-18 the game read only the first word of a
  line, so a two-word verb could be taught and never fired.)
- **`emotes.txt`** — things you DO that aren't moves: `purr`, `smile`, `yawn`.
  They change nothing in the park; they just get a warm little reply. One word
  per line; add your own, or `yawn = off`.
- **`answers.txt`** — your yes/no words (`mhm = yes`, `nuh uh = no`). These are
  what answer a "did you mean…?" question. You can turn a shipped one off
  (`aye = off`), move a word to the other side (`nope = yes`), or translate the
  lot — turn the English words off and add yours (`yes = off`, then `oui = yes`).
  One quirk worth knowing: `no` on the right means the word is a NO-word, so
  `maybe not = no` teaches it. To switch the word *no* itself off, it's
  `no = off`. **If your copy of this file predates July 2026 its header won't
  mention any of that** — the top-up adds new words to a file you already have,
  but it never rewrites your comments. The words all still work; delete the file
  if you'd like the current instructions back.
- **`session_words.txt`** — words that mean done / cancel / skip / back inside
  a step-by-step walkthrough, plus `= yes` for accepting an offer
  ("shall I make them a room?").
- **`picking.txt`** — how you choose one of the guesses the game offers
  (`the first one`, `that one`). Counts from 1, like a person does.
- **`leaving.txt`** — how you say you're done (`quit`, `bye`, `ciao`). Works in
  the console *and* at a plain terminal — they read this same file.
- **`time_words.txt`** — `sec` / `min` / `hour` / `day`, for "how long should
  this take". How long an hour *is* stays fixed; what you call it is yours.
- **`growing.txt`** — `fast` / `normal` / `slow`, for how quickly a new animal
  grows up.
- **`how_close.txt`** — what the game *calls* how well an animal knows you
  (`stranger` → `met` → `warming` → `connected` → `beloved`).
- **`needs_words.txt`** — what the park *calls* how one of a species' needs
  is doing. Two sets, because there are two kinds of need: something you
  **teach** only ever goes up (`call an untaught one` → `call one coming
  along` → `call a learned one`), and something you keep **topped up** runs
  back down (`call a full one` / `call a low one` / `call an empty one`).
  A single animal's page says these, as *Grooming: gleaming*. One species can
  have its own words instead — put `when it is full: gleaming` in that
  critter's `needs.txt` and it wins over this file for that one need.
- **`plurals.txt`** — the words that don't just take an "s" (`leaf = leaves`,
  `fish = fish`). Everything else gets the ordinary rule.
- **`paging.txt`** — words for "show me more" (`next`, `back`, `all`).
- **`past_tense.txt`** — the action words that don't just take an `-ed`
  (`feed = fed`). A species' `needs.txt` says what you call *doing* something
  and the park has to say it back afterwards; most work themselves out, and
  this is where the awkward ones go. Rules stay in code, words stay here —
  the same bargain as `plurals.txt`.
- **`what_each_does.txt`** — the little note printed under each command in
  `help` (`look = with nothing after it, the room you're standing in`).
  Reword any of them, or `look = off` for no note at all.
- **`needs_fields.txt`** — the words down the left of a species' `needs.txt`
  (`you say`, `runs out after`, `when it is full`). Turn the English ones off,
  add your own, and your `needs.txt` files read in your language.

### The words for WHAT and WHERE

- **`room_types.txt`** — your names for KINDS of room (`hutch = outdoor`,
  `pool = aquatic`). Ships every built-in word as an editable line. **A room's
  own name always wins over these:** if you name a room *the front yard*, that
  phrase means that one room, even though `yard` is an outdoor word — a bare
  `yard` on its own is what means "an outdoor room". If a shipped word still
  gets in your way, `yard = off`.
- **`rooms.txt`** — your nicknames for rooms. `the cottage = Indoor 1`,
  `nursery = 4` (a real name OR just its number). Or teach one in-game:
  `remember Indoor 1 as the cottage`.
- **`places.txt`** — your words for the village / den / park
  (`the meadow = village`, `the crib = den`).
- **`areas.txt`** — which parts of the park are near each other, so the game
  can say what's nearby. `the glimmer pond = waterside`. Optional: rooms
  sharing an area count as neighbours.
- **`area_phrasings.txt`** — how you *say* which area a room is in. `phrase =
  joiner` is the bit in the middle (*the owl roost **is in** the aviaries*);
  `phrase = here` is your way of meaning the room you're standing in.
- **`directions.txt`** — compass words (`north`, `up`, `in`). The park isn't
  laid out on a compass — it's places with names — so typing one gets you the
  list of where you actually *can* go, rather than a dead end. Delete any you'd
  rather use for something else: if you name a room *north*, take the word out
  here first.
- **`paying.txt`** — how you say what you're paying **with** when you spend a
  dig find on a room: *expand the nook **with** a treasure*, *…**using** the
  old key*.
- **`looking.txt`** — what a plain `look` shows, and how you ask where you are:
  `word = park` (the whole park), `= here` (just this room), or `= whereami`
  (the question "where am I?"). Translate freely — `partout = park`.
- **`going.txt`** — the phrases for moving: `phrase = in` (stepping into
  somewhere) or `= out` (back to the park). Add `wander to = in` if you like.
- **`creatures/<species>.txt`** — nicknames per species, one per line
  (`kitty`, `kitties`). The filename says which species.
- **`meters.txt`** — your names for a room's meters (`grub = food`).
- **`critter_fields.txt`** — the words for WHICH part of an animal you're
  changing, when you say `edit the cat` (`coat colours = colors`,
  `cuddle words = pet_responses`). **The first word listed for something is
  also the one the game says back to you** in the little menu of what you can
  change — so turn the English one off, add yours, and the menu follows.
- **`room_fields.txt`** — the same for a room type (`how big = default_slots`,
  `cout = treasure_cost`). Includes **`which animals live here`**, which is how
  you say from the room's own side who it's for. That writes to the *species*
  files (a species' `compatible_room_types` is the single source of truth), so
  it does exactly what `let mice live in the mouse house` does. A species whose
  only home is this room keeps it even if you leave it out — nothing here can
  strand an animal in the village.

### The words for WHO (groups and filters)

- **`groups.txt`** — your names for KINDS of creature. `the oldies = elders`,
  `lads = males`, `wee bairns = babies`. The file opens with a **cheat-sheet of
  every built-in group word**, generated from the game so it can't go stale.
  Then `care for the oldies`, `list the wee bairns` both work, with or
  without "the".
- **`describing.txt`** — the filter words themselves: life stage (baby / adult
  / elder), sex, mood, and bond.
- **`settings.txt`** — what the park's own dials are called. Say `settings` in
  the game to see them with their values in plain words ("how fast life goes:
  4x — 4 times SLOWER than the numbers say"), `settings all` for the rest, and
  `change <the one you mean>` to turn one. Add `speed = lifecycle_pace` to use
  your own word, or `yourword = off` to drop one.
- **`little_words.txt`** — the small words the game steps over when it reads
  what you typed: `the`, `a`, `into`, `at`, `my` and about twenty more. They
  are why `pet the grey cat` and `pet grey cat` mean the same thing, and why
  `look at the memorial` finds the memorial. **This is the file to open if you
  want the game to understand another language** — turn the English ones off
  and put your own in, one per line. A room's own name always wins over
  anything on this list, so a room called `the front yard` stays findable
  whatever you do here.
- **`room_wordiness.txt`** — extra words you can put in front of a room's
  name. A room called `Indoor 1` is also found as `the indoor room Indoor 1`
  or `the room Indoor 1`. Add your own, or turn one off. The room's real name
  is always tried first, so a room you actually called `The Room Upstairs` is
  found as itself and nothing here can eat it.
- **`living_frame.txt`** — the shape of `let mice live in the barn`: the words
  it may begin with (`yourword = start`) and the word between the animal and
  the room (`yourword = middle`). Turning one off is how you get a name back —
  a word the sentence steps over is a word a room or creature can't be found by
  inside that sentence. Articles are start-words only, so a room called
  `the mouse house` still resolves.
- **`mute_targets.txt`** — the three kinds of noise you can quiet separately
  (the chimes, the park talking to itself, what other keepers are doing) and
  every word that reaches them. `hush = sounds_on` adds a word; `ambient = off`
  takes one away. **The name the game prints for each is always typeable back**,
  so `mute the ambient observations` works because that's what the game calls
  it. All of `turn off ambient`, `turn ambient off` and a bare `ambient off`
  reach the same switch.
- **`turning_on.txt`** — the words that mean "switch this on", for a dial
  that's simply on or off (`change sound cues to on`). Its twin is below.
- **`turning_off.txt`** — the words that mean "take this one away". Every
  other file lets you remove something the game ships with by writing
  `yard = off`; this is the list of words allowed on the right. Add your own,
  or swap them for your language's. **You cannot remove the last one** — if a
  change here would leave no way of turning anything off, the game keeps the
  words it ships with instead.
- **`joining_words.txt`** — the words that join two things in one command:
  `move Mittens TO Indoor 1`, `convert the pond INTO a glade`. Without one of
  these the game only sees a single thing. Along with `little_words.txt`, this
  is what has to change for the game to read sentences in another language.
  The command splits on the *last* joining word, so a room called `the room to
  the left` still works.
- **`placeholders.txt`** — the fill-in words (`name`, `other`, `color`,
  `color2`) you can write inside a reaction, description or closeness line.
  **Curly, square and angle brackets all work** — `{name}`, `[name]` and
  `<name>` mean the same thing, so it doesn't matter which is easiest for you
  to type or which your screen reader announces. Round brackets deliberately do
  not, so an aside like `(a small one)` stays exactly as written, and a
  bracketed emote like `[laughs]` is left alone because it isn't a fill-in word.
  Add `yourword = name` to use another language, or `yourword = off` to stop
  one being filled in.
- **`room_fields.txt`** — what `edit <a room type>` can change, including
  **what it takes to build** (`recipe`, `materials`, `build recipe`). Say a
  recipe as `moss 5, dewdrop 4, pinecone 2`; the number can come either side of
  the word, and a part with no number means one of it. Materials are checked
  against what's actually diggable, so a typo is caught with a suggestion
  instead of being written into a room nobody can build.
- **`everyone.txt`** — words meaning the WHOLE park (`care for the gang`).
- **`everywhere.txt`** — words meaning every room.
- **`grouping.txt`** — the "all / every / each" determiners.
- **`newcomers.txt`** — words for newly arrived creatures.

### The little words

- **`numbers.txt`** — number words (`three`, `few`, `several`), translatable;
  add your own (`dozen = 12`). Plain digits always work regardless.
- **`politeness.txt`** — words peeled off and ignored (`please`, `thanks`).
- **`spellings.txt`** — your common slips, mended automatically (`fro = for`).
- **`phrasings.txt`** / **`questions.txt`** — whole phrasings rewritten to a
  command (`where are the babies` → a look).
- **`living.txt`** — the trigger words for `let mice live in the mouse house`.
- **`create.txt`** — making things. `word = animal` / `= room` says WHAT you're
  making (`beastie = animal`); `word = start` is a word that BEGINS a make
  (`dream up = start`, so "dream up a new critter" works).
- **`views.txt`** — words that switch what a `look` shows.

### What a brand-new critter or room starts with

Two folders next to `park_words/`, holding the words anything you invent begins
with — so the starting flavour of your creations is yours, not the game's:

- **`new_critter/`** — `names_female.txt`, `names_male.txt`, `colors.txt`,
  `descriptions.txt`, `pet_responses.txt`. The same five filenames a real
  animal's folder uses, edited the same way.
- **`new_room/meters.txt`** — what a brand-new room type looks after
  (Food and Water out of the box).

Change these and every critter or room type you make from then on starts from
your words.

## Renaming, and growing your name list

`rename <creature> to <name>` changes that one animal's name, for everybody.
`tidy names` gives anyone who ended up sharing a name their own.

Renaming one animal doesn't add the name to the pool future babies draw from —
that's a separate thing, on purpose, so a one-off nickname doesn't start
turning up on strangers. To grow the pool:

```
edit cats names
```

which tells you the list as it stands and takes a new one, or open
`user_data/text/species/cat/names_female.txt` and add a line. Same file either
way.

> In the desktop window there's a checkbox on the rename dialog — *"Also add
> this name to my [doe rabbit] names list"* — which appends to the same file.

## Adding a new species

The fastest path is to type **`make a new critter`** in the game — it asks
about every field below, in plain questions, and writes the files for you.
Read on if you'd rather edit the JSON directly, if you're translating, or if
you want to know what each field means.

Say you want to add **dragons**. Four steps:

### 1. Make the species spec

Create `assets/types/species/dragon.json`:

```json
{
  "id": "dragon",
  "name": "Dragon",
  "name_plural": "Dragons",
  "description": "Enormous and unhurried, all warm scale and slow breath. Sleeps where the sun lands.",
  "sex_label_female": "queen",
  "sex_label_male": "king",
  "sex_short_female": "F",
  "sex_short_male": "M",
  "compatible_room_types": ["lair"],
  "starter_age_min_seconds": 3600,
  "starter_age_max_seconds": 18000,
  "starter_pairs": 2,
  "text_directory": "dragon",
  "care_action_label": "Honour",
  "litter_label": "brood",
  "litter_label_plural": "broods",
  "name_generation": "pool",
  "breeding_age_seconds": 86400,
  "elder_age_seconds": 72000,
  "gestation_seconds": 3600,
  "mother_dependency_seconds": 7200,
  "breed_cooldown_seconds": 86400,
  "meter_draw": 3,
  "disability_chance": 0
}
```

**Every duration ends in `_seconds` and is real, wall-clock seconds.** There
are no game-days. When you're asked one of these in the game you can answer in
plain words — "3 days", "20 hours" — and it stores the number.

What each field does:

- **`id`** — internal name, lowercase, no spaces. Must match the filename
  before `.json`.
- **`name` / `name_plural`** — what the UI says ("Dragon", "Dragons").
- **`sex_label_*`** — what the UI says when describing a creature's sex
  ("queen dragon", "king dragon"). For cats this is "female"/"male"; for
  rabbits it's "doe"/"buck".
- **`sex_short_*`** — short tags shown in the cats-list column ("F"/"M"
  by default; you can use anything short, like "Q"/"K", but most people
  expect F/M).
- **`compatible_room_types`** — list of room type IDs this species can
  live in. They have to exist (see next section).
- **`description`** — what somebody reads when they look the animal up,
  before they've ever seen one. This is what `look dragon` prints. **Write
  one.** Thirteen shipped species went without for a long time and the park
  said "No write-up for hamsters yet" about an animal it ships. There is no
  top-up for species JSON, so a `description` added in `assets/` never
  reaches a park that already exists — write it into **both**
  `assets/types/species/<id>.json` and `user_data/types/species/<id>.json`,
  and never over the top of somebody's own words.
- **`starter_age_min_seconds` / `starter_age_max_seconds`** — when a new
  creature is created, their starting age is a random number of **real
  seconds** in this range. (Old specs saying `starter_age_min` /
  `starter_age_max` are read as legacy game-days and migrated on load.)
- **`name_generation`** *(optional, default `"pool"`)* — where names come
  from. `"pool"` draws from this species' `names_female.txt` /
  `names_male.txt`. The alternative is a made-up-syllables style for
  species that shouldn't sound like pets.
- **`gestation_seconds`** *(optional)* — how long between a successful
  breeding and the babies actually arriving. While it runs, the pair shows
  up under `look expecting`, by name.
- **`mother_dependency_seconds`** *(optional)* — how long a newborn needs
  its mother nearby before it can be moved on its own.
- **`breed_cooldown_seconds`** *(optional)* — how long a pair rests between
  litters.
- **`starter_pairs`** — when the player builds a room compatible with
  this species, this many breeding pairs are spawned automatically.
- **`text_directory`** — name of the folder under `assets/text/species/`
  that holds this species' text pools. Usually matches the `id`.
- **`care_action_label`** — your word for the everyday caring-for of this
  animal. Common choices: "Pet", "Feed", "Visit", "Brush". It's what the
  park says back when you've done it, and — if the word isn't one the game
  already owns — a word you can **type**: see *[Words a file
  invents](#words-a-file-invents)*.
- **`meter_draw`** *(optional, default 1)* — how much of a room's care one
  of them uses up. `1` is an ordinary appetite. A room FULL of ordinary
  appetites runs its meters down at exactly the rate the room type
  describes, so the number is relative to the room's capacity, not an
  absolute: half-empty means half the drain, and an empty room's meters
  hold where they are.

  A snail that barely troubles the place: `0.3`. A shoal that clouds the
  water fast: `3`.

  Meters can also be given their own numbers, with an optional fallback
  for the ones you don't name:

  ```json
  "meter_draw": {"water": 4, "power": 12, "default": 1}
  ```

  This is how a species says its needs differ from another's sharing the
  same kind of room — fish and snails in the same tank draw on the water
  very differently. Omit it and your species behaves exactly as every
  species did before this existed.
- **`affection_litter_bonus` / `condition_litter_bonus`** *(optional,
  default 0)* — extra babies a well-loved pair, or a well-kept room, can
  add to a litter. Both scale with how high the thing actually is, so the
  bonus is earned rather than a flat cliff. Leave them out and litters are
  the plain size.
- **`twin_chance`** *(optional, default 0)* — probability per baby in a
  clutch of producing a fraternal twin (fresh sex, name, and description,
  same parent pair). Birds use `0.10`. Set to `0.0` (or omit) for species
  that don't twin.
- **`litter_label`** *(optional, default "litter")* — singular word for
  one group of newborns from this species, used in birth announcements
  ("A clutch arrived from pair p3…"). Cats / dogs / rabbits use
  `"litter"`; chickens / fish use `"clutch"`; mod something else if your
  species has its own word. Read with a back-compat fallback to the
  older `basket_label` field, so legacy mod JSONs keep working.
- **`litter_label_plural`** *(optional, default singular + "s")* — plural
  of `litter_label`. Used in summary lines that span multiple births of
  the same species ("Three clutches arrived…"). Same back-compat
  fallback to the older `basket_label_plural`.
- **`breeding_age_seconds`** *(optional, default 0)* — how long a baby of
  this species must wait *after they're born* before they can
  auto-pair or breed. 0 (or missing) = mature immediately. Defaults
  shipped (in real seconds): cats / fish = 86400 (24h), bird / chicken =
  64800 (18h), rabbit = 43200 (12h), hamster = 21600 (6h). Existing
  creatures with no `mature_at` timestamp on them are treated as already
  mature, so older saves don't break.
- **`elder_age_seconds`** *(optional, default 0)* — the **single
  "they're old now" milestone**. When a creature's `age_seconds`
  reaches this number, three things happen at once:
  1. The description box shows an "Elder." tag.
  2. They **retire from breeding**: pairs with them are skipped by
     both auto-pairing and breed attempts.
  3. (If **the wild** is enabled in Settings) they become eligible
     for wild emigration — see "The wild" below — unless they have
     a sanctuary disability.
  0 (or missing) = this species never becomes elder and never retires.
  All life-stage fields are in real (wall-clock) seconds; the species
  editor accepts plain language like `"3 days"` or `"60 hours"` and
  stores the parsed seconds. Defaults shipped (after the May 2026 4×
  speed-up): cat / dog = 72000 (20h), chicken = 54000 (15h),
  rabbit / fish = 45000 (12.5h).
- **`max_breeding_age_seconds`** *(legacy, deprecated)* — pre-merge
  specs split "becomes elder" from "retires from breeding" into two
  stages. The two have been merged into `elder_age_seconds`. If a
  legacy modder spec carries only `max_breeding_age_seconds` (no
  `elder_age_seconds`), the engine falls back to it via the
  `species_old_age_seconds()` helper, so the spec keeps working
  without a forced re-edit. Don't write new specs that use this key
  — open the spec in the species editor and Save once to migrate
  cleanly.
- **`min_babies` / `max_babies`** *(optional, override the global
  Settings)* — the smallest and biggest number of babies that arrive
  in a single successful breeding for this species. Same fall-back
  pattern as a meter's `decay_seconds`: omit to use the global
  Smallest / Biggest litter size dials (default 1 and 4); set either or both to give this species its own range. Both
  must be ≥ 1 and `min_babies` must be ≤ `max_babies` if both are
  set. The species editor UI exposes the same two fields with empty
  meaning "inherit". No species ships with overrides — the global
  defaults are deliberately gentle and apply uniformly until a modder
  opts in.

Old saves and old species JSONs that used the legacy game-day fields
(`elder_age_days`, `max_breeding_age_days`, `starter_age_min`,
`starter_age_max`, and `age_days` on creatures) are auto-migrated to
the new `_seconds` fields on load — multiplied by the legacy default
of 3600 seconds per game day. Modder JSONs are not rewritten on disk
until you next save them through an editor.

After the **elder/retire merge**, a legacy spec carrying both
`elder_age_seconds` and `max_breeding_age_seconds` will treat
`elder_age_seconds` as the single milestone for both becoming an
elder and retiring from breeding. Specs carrying only
`max_breeding_age_seconds` are honored as a fallback. Saving the
spec through the species editor drops the legacy key.

### 2. Make the species' text files

Create the folder `assets/text/species/dragon/`. Seven files can live there;
**none of them is required** — leave one out and that part of the animal just
doesn't happen.

| File | What it holds |
|---|---|
| `names_female.txt` | one name per line |
| `names_male.txt` | one name per line |
| `descriptions.txt` | one description per line |
| `pet_responses.txt` | what they do when you care for them |
| `colors.txt` | the colours they come in |
| `disabilities.txt` | see *[Disabilities](#disabilities-representational)* |
| `closeness.txt` | how two of THEM are close (optional) |
| `needs.txt` | what they need looking after — see below |

**All thirteen shipped species have a `needs.txt`** as of 2026-08-21 — a cat
wants somewhere to sun and can learn to come when called, a snail wants
misting, a hedgehog can learn to uncurl. Fish have one that is deliberately
empty: not every animal should want something, and a park where every creature
needs attention is a park you stop opening. Open any of them for a worked
example; delete one and that species simply has no needs.



**`names_female.txt`**
```
# Female dragon names (queens). One per line.
Vermithrax
Glaurung
Smaug-Adjacent
Fafnir's Sister
```

**`names_male.txt`**
```
# Male dragon names (kings). One per line.
Drogon
Saphira
Ancalagon
```

**`descriptions.txt`**
```
# Dragon descriptions. One per line.
Has scales the colour of polished obsidian.
Hoards copper coins, but only the shiny ones.
Breathes a single faint puff of smoke when surprised.
```

**`pet_responses.txt`**
```
# Pet responses for dragons. {name} is replaced with the dragon's name.
{name} dips their head in regal acknowledgement.
{name} blows a polite stream of warm air.
{name} stretches their wings and yawns.
```

**`closeness.txt`** *(optional — leave it empty and dragons use the park's lines)*

The park has its own `closeness.txt` of lines that fit any two animals who are
close: curling up together, keeping near each other. They're fine for most
creatures and wrong for some — a fish can't shuffle over to sit with anyone.
Write lines here and they're used for two dragons instead.

Only used when **both** creatures are this species. A dragon and a cat who are
close still get the park's lines, which are written to be true of anyone.

```
# How dragons are close to each other.
{name} and {other} have their tails wound together.
{other} shifts a coin from their hoard onto {name}'s.
```

### 3. Say what they need looking after (`needs.txt`)

A room type has always been able to invent things that need doing in it. An
animal couldn't: it got petting, with a nickname. `needs.txt` is where that
changed.

Create `assets/text/species/dragon/needs.txt`:

```
Hoard-tending
you say: polish
runs out after: 12 hours


Sitting
you say: practise
runs out after: never
```

**Three lines per need, and two blank lines between one need and the next.**
The double gap is not fussiness — NVDA runs single-spaced blocks together when
it reads them out. (Reading is forgiving: one blank line still parses. It's
what the game *writes* that follows the rule.)

The three lines:

- **the first line is its name** — what you'll see: *Hoard-tending: gleaming*.
- **`you say:`** — the word for doing it. `polish the dragons` now works —
  see *[Words a file invents](#words-a-file-invents)*.
- **`runs out after:`** — how long from full to empty. Plain words:
  `12 hours`, `2 days`, `90 minutes`.

**`runs out after: never` is the whole of training.** A need that never runs
out is a track that only ever goes up — something you teach them, not
something you keep topped up. It reads as *not started* → *coming along* →
*got it* rather than full and empty, and a bundled `care` deliberately does
**not** touch it: teaching every animal in the room to sit with one word would
empty the word of meaning.

Two optional lines:

- **`they say:`** — the past tense, if the game would get it wrong. It works
  out `polish` → `Polished` and `pet` → `Petted` on its own, so you only need
  this for a genuinely odd one. (You can also put irregular verbs in
  `park_words/past_tense.txt` and every species gets them.)
- **`when it is full:` / `when it is low:` / `when it is empty:`** — this
  need's own words for how it's doing, instead of the park-wide ones in
  `park_words/needs_words.txt`.

```
Grooming
you say: brush
runs out after: 12 hours
when it is full: gleaming
when it is low: getting scruffy
when it is empty: badly needs brushing
```

**You get told when one runs low.** *"Juniper is looking for the light."* —
in the words that need's own block gives that band, not in ours, and animals
the park would describe the same way are named together in one line. Said once,
and again only if the need properly recovers and then falls back; a small
top-up doesn't buy a second telling.

**A training need is never announced**, and that's the same rule rather than an
exception to it: a track that only goes up has no "low" to report. It starts at
nothing and stays there until you teach somebody, so a line about it would say
the same thing every day. You'll see it on the animal when you look at them.

**How it behaves.** A need runs down for animals living in rooms only — the
village is a sanctuary and the den a nursery, and draining a need for an
animal you can't reach is a chore you can't do. A need you've never touched
reads as **full** if it drains (inventing "grooming" must not retroactively
neglect every cat alive) and **empty** if it's training (you genuinely haven't
taught anyone anything yet). Nothing is gated on a need — a hungry-for-a-brush
dragon still breeds, still pairs, still ages. Cozy by default.

**It's forgiving where you'd be careless and strict where being wrong would
matter.** Comments, odd spacing, stray capitals and a trailing colon on the
name are all fine. A duration it can't read drops that one need rather than
storing a junk rate, and a label it doesn't recognise is skipped rather than
guessed at.

The words down the left (`you say`, `runs out after`) are yours too — they're
in `park_words/needs_fields.txt`, so a park playing in French turns the
English ones off, adds its own, and its `needs.txt` files read in French.

> You can do all of this by typing, too: `edit dragons what they need`, or the
> question the walkthrough asks when you `make a new critter`. Both understand
> the same words, and both write this same file.

> **A needs.txt comes along when a species first arrives, and not after
> that.** The file is copied in whole with the rest of the species. What
> doesn't happen is a LATER change to it reaching a park that already has one
> — and that is deliberate. Every other file under
> a species is a pool — one entry per line — and the game can append what it
> has started shipping since your copy was written. A need is three labelled
> lines that only mean anything together, and merging one line-wise loses
> pieces of it silently: ship a new need whose rate line matches one already in
> your file and the rate is dropped as "already there", leaving a need the game
> then ignores while you can see it sitting in the file. So a `needs.txt` added
> to a species somebody ALREADY has reaches nobody. Copy that one across by
> hand.

### 4. Make the matching room type

Dragons need somewhere to live. See **Adding a new room type** below.

That's the whole flow. Say **`reload`** and Dragons will show up in `species`
and as a buildable room type's compatible species.

## Adding a new room type

Same deal: **`make a new room`** in the game asks you all of this in plain
questions and writes the JSON. `edit type <name>` changes one you already
have. Read on for what each field means, or if you'd rather write it yourself.

Continuing the dragon example, create `assets/types/room_types/lair.json`:

```json
{
  "id": "lair",
  "name": "Lair",
  "description": "A cavern. The kind of place a dragon might call home.",
  "meters": [
    {
      "key": "food",
      "label": "Hoard",
      "verb_present": "Stock",
      "verb_past": "Stocked",
      "low_word": "depleted in",
      "empty_word": "depleted",
      "full_word": "stocked"
    },
    {
      "key": "water",
      "label": "Spring water",
      "verb_present": "Refill",
      "verb_past": "Refilled",
      "low_word": "empty in",
      "empty_word": "empty",
      "full_word": "full"
    },
    {
      "key": "warmth",
      "label": "Cavern warmth",
      "verb_present": "Stoke",
      "verb_past": "Stoked",
      "low_word": "cold in",
      "empty_word": "cold",
      "full_word": "toasty"
    }
  ],
  "build_recipe": {"stone": 8, "pebble": 8, "small bell": 1},
  "default_slots": 4
}
```

(Room-type JSONs used to also carry a `compatible_species` field
naming which species can live in this room type. That field is now
ignored — the species ↔ room-type relationship is stored entirely on
the species side as `compatible_room_types`. Both in-game editors
let you change the relationship though: ticking a species in the
room-type editor's Compatible-species checklist writes that room
type into the species' `compatible_room_types`, the same place the
species editor writes when you tick a room type there. Two views,
one source of truth. Existing JSONs that still have the legacy
`compatible_species` field keep it harmlessly; the in-game room-type
editor doesn't write it any more.)

What each field does:

- **`id` / `name` / `description`** — same idea as species.
- **`meters`** — every room type defines its own care meters. Each meter
  is a dict with:
  - `key` — the internal name; this is the key in `room["meters"]`.
  - `label` — what the user sees (and hears).
  - `verb_present` — your word for doing it ("Refill", "Clean", "Stock").
    **This is a word you can type**: `stock the hoard` works, as long as
    it isn't a word the game already owns — see *[Words a file
    invents](#words-a-file-invents)*. (The dragon example above says
    `Stock` rather than `Refresh` for exactly this reason: `refresh` is
    already how you reload your files.)
  - `verb_past` — what the park says back once you've done it ("Stocked
    the Hoard").
  - `low_word` — what the status says when the meter is partially full
    ("empty in 30 minutes", "needs cleaning in", "stale in").
  - `empty_word` — what the status says at 0% ("empty", "needs cleaning
    now").
  - `full_word` — what the status says at 100% ("full", "fresh", "clear").
  - `decay_seconds` (optional) — how long this meter takes to drop from
    full to empty, in seconds. If absent, falls back to the global
    `full_decay_seconds` setting. Lets you give different meters different
    rates (a fish tank's water can decay slower than a litter box, etc.).
    The in-game room-type editor accepts plain language here ("1 hour",
    "30 minutes", "1h 30m") and stores the parsed integer; you can also
    write the integer directly in the JSON.
- **`build_recipe`** — what items the player has to spend to build one of
  these rooms. Keys are item names from `items_common.txt` or
  `items_uncommon.txt`; values are how many of each. The game checks both
  tiers when looking up items.
- **`default_slots`** — how many animals fit in a freshly-built room of this
  type. It's a starting point, not a ceiling: `expand <room> by 2` adds slots
  for materials, `expand <room> with <a treasure>` spends a dig find instead,
  and `shrink <room>` takes slots back (never below what already lives
  there).

A new room of this type, when built, automatically gets its meters
initialised to 100% (full / fresh / etc.) — so you don't need to set
starting values.

**A room built earlier follows the type when you change it.** Change what a
type looks after and every room already built from it catches up on the next
command:

- a **new** meter arrives **full**, never empty — a park waking up to three
  empty meters and animals that can't breed is a worse thing than whatever
  you were fixing;
- a meter the type no longer declares is **dropped**, and takes its refill
  clock with it;
- a value you'd already run down is **not** reset — reconciling is not a free
  refill;
- a type that declares **no** meters leaves rooms alone, so a park whose types
  failed to load isn't blanked.

**And it tells you.** The confirmation names the rooms that gained a meter and
the ones that lost one, before it asks what else you'd like to change:

```
the parlour and the snug now look after Warmth too, starting full.
the parlour and the snug no longer look after Litter.
Lovely — changed the Indoor's what you look after. Anything else?
```

This matters because the reverse of it once cost a whole morning: a cheerful
"Lovely — changed", followed by a room that went on saying the old thing for
hours.

#### Per-instance allowed species

The species that "live in this room type" are computed from the
species side: any species whose `compatible_room_types` includes this
room type's id is in. That's the upper bound for what a built room of
this type can accept. A specific room **instance** can narrow that
further: a player can build a single Indoor room and restrict it to
"cats only" even though Indoor allows both cats and dogs. The
narrowing is set when the room is built and can be changed afterwards.

The narrowing is stored as `allowed_species` on the room dict in
`state.json` — always a subset of the species-derived compat list for
the room's type. Modders adding a species to a room type's compat
list do it on the species — `let mice live in the mouse house`,
`edit mice where they live`, the room-type editor's "which animals live here"
(which writes to the species), or `compatible_room_types` in the species JSON.
Not by touching the room-type JSON.

**Writing the room alone does nothing.** A room's guest list is worked out
afresh from the species every time the game loads, so a change written only to
the room is erased on the very next command. Every route above goes to the
species for this reason.

### Recipes — what to know

- Item names in recipes are matched against your inventory by *exact*
  string. Capitalization and spaces matter. *"Stick"* and *"stick"* are
  different items.
- You can mix common and uncommon items in a recipe. The game looks up
  each item across both tiers automatically.
- Objects and treasures aren't usable in recipes (yet). They're collected
  individually for flavour.
- If your recipe references an item that doesn't exist in either tier, the
  player will never be able to afford it. Add the item to the matching
  text file first.

### Older `default_cost` format

If you see `"default_cost": 10` in older / external mods, it means "any
10 common items" (greedy from the largest stack). The game still honours
this for backward compatibility, but new room types should prefer the
explicit `build_recipe`.

## Adding new items, objects, or treasures

Open the matching text file in `user_data/text/`:

- **`items_common.txt`** — common dig finds. Plain names, one per line.
  These are also the items recipes can require.
- **`items_uncommon.txt`** — same format, slightly rarer. Recipes can
  require these too.
- **`objects.txt`** — dig-found objects. `name | description` per line.
- **`treasures.txt`** — same format. Rarer, more flavourful.

Objects and treasures aren't only collectibles. You can spend one to make a
room bigger (`expand the parlour with the old key`), or `give <thing> to
<creature>` — they keep it, and it turns up in what the park says about
them.

Add a line to any file, save, say `reload`, and the new item will
start appearing in the dig pool.

The proportions of nothing/common/uncommon/object/treasure that come out
of digs are tunable dials — say `settings all` to see them, and
`change <the one you mean>` to set one.
They normalise at runtime, so they don't have to add up to 1.0.

## Disabilities (representational)

Each species can have a `disability_chance` (0.0 to 1.0) and an
accompanying `disabilities.txt` pool. When a creature is born — through
a room birth or as a village starter — the game rolls that chance, and
on a hit picks one entry from the pool to attach as the creature's `disability`
field. The disability text shows alongside the creature's description
in the detail panels.

**This is a representational feature, not a debuff.** A creature with
a disability:

- Pairs the same way as anyone else
- Breeds at the same rate, with the same success chance
- Receives affection the same way
- Ages, becomes elder, and produces (when elder) the same way
- Is just as adoptable and just as loved

The only mechanical effect lives in **the wild** (see its own section
below): healthy creatures past max breeding age may auto-emigrate to
the wild, but disabled creatures stay in the village. Some folks need
a home that knows them. That's the entire systemic intent — a
deliberate "I see you and I think you're capable" stitched into the
design. And disability never stops breeding: a disabled village pair
raises its litter at **the den** like anyone (see below), and its
disabled young stay in the village where healthy young go free.

### The village and the den

The **village** is a sanctuary — a permanent home for creatures who
can't return to the wild (disabled) or old ones who'd rather stay. It's
not a waiting room and **nothing breeds there** (all breeding happens in
rooms, via a bonded pair you set up). The **den** is an **overflow
nursery**: when a room litter is born with no space for the young, those
young wait in the den — a one-shot cue tells you they're waiting. Build
or expand a room and welcome one in to **keep** them; if you don't, each
youngster heads off to the wild once it **grows up** (disabled young go to
the village instead, since they can't go wild). **Parents never move** —
only the overflow young go to the den. Both places are renameable in-game;
the internal keys stay `village` / `den`. Adoption is space-first: you
build a room, THEN welcome a pair into it (a fresh, empty park digs and
builds before it adopts).

> Older builds had the den raise whole *families* (village pairs bred,
> parents came along, healthy young went to the wild on maturity). That's
> gone as of 2026-07 — the den is purely the overflow catch described
> above, and old saves migrate on load (any den family relocates safely to
> the village, no one lost).

How to enable for a species:

1. Say `edit dragons disability chance` and give it something non-zero
   (e.g. `0.05`). (Or set `disability_chance` in the species JSON.)
2. Add lines to the **Disabilities** pool — one per line, written in
   factual, neutral language: *"Born blind."*, *"Three legs."*,
   *"Doesn't see well in dim light."* Avoid pity language; these are
   descriptions, not problems to solve.
3. Save. New creatures of this species roll at birth and may carry one
   of the descriptions you wrote.

Default: every shipped species has `disability_chance: 0` and an empty
pool — the mechanic is dormant until you opt in per species. No
defaults are shipped in the pool because choosing the right wording
for a species is the modder's call, not the game's.

## Elders and what they produce

When a creature crosses its species' `elder_age_seconds` threshold,
**three** things happen at once (the elder and retire stages are
merged):

1. **Retired from breeding.** Pairs with them are skipped by both
   auto-pairing and breed attempts; the description box shows
   "Elder. Retired from breeding."
2. **Eligible for the wild.** Healthy retirees may auto-emigrate
   (see "The wild" below) unless they have a sanctuary disability.
3. **Production** — every `elder_production_seconds` of real time
   (default 3 hours, set in Settings), each elder picks one item at
   random from its **room-type's `build_recipe`** and adds it to
   your inventory. So elders in an Indoor room produce
   sticks/leaves/acorns (Indoor's recipe is
   `{"stick": 4, "leaf": 4, "acorn": 2}`); elders in an Aquatic
   room produce stones/pebbles/fabric scraps. Whatever you put in
   the recipe is what its elders make.

Tuning levers:

- **Speed it up or slow it down** with the "how often each elder produces
  one item" dial — `settings all`, then `change` it.
- **Change what a room's elders produce** by editing the room type's
  recipe (`edit type <name>`). The recipe doubles as both the
  build cost AND the elder production pool.
- **Mute the announcements** by blanking `elders_produced` and
  `elders_produced_offline` in `user_data/text/announcements.txt`. The
  items still appear in inventory; you just won't hear about each
  one. (Useful if you have lots of elders and the chatter gets old.)

When you come back to a save after being away, any production you
missed is caught up at startup and announced via the
`elders_produced_offline` event.

## The wild

When a creature crosses its `elder_age_seconds` threshold (the merged
"they're old now" milestone), two things can happen — and which one
depends on whether they have a sanctuary disability (any disability
without the `| ok` flag):

- **Healthy retirees** may auto-emigrate to the wild. Every
  `wild_emigration_check_seconds` of real time (default 1 hour),
  each one rolls `wild_emigration_chance` (default 0.05 = 5%/check)
  to leave the save. Departures fire the `wild_emigration_one` /
  `wild_emigration_many` announcements. They don't come back — the
  wild is a soft permadeath, framed as them living their own life
  out there.

  > **Not currently running, and this section describes the intent rather
  > than what happens.** The emigration roll was deliberately taken out of
  > offline catch-up (a day away compounded to a ~71% chance per elder, so
  > you came back to a park you never got to say goodbye to) and left to
  > run "during active play" — but the caller for active play was the
  > desktop window's tick, and it went when the window was retired. So no
  > animal has left for the wild in either solo or hosted play since. The
  > call site is still there, commented, in `apply_elapsed_time`. Nobody
  > has turned it back on because switching it on means animals in an
  > existing park starting to disappear, which is a decision for the person
  > whose park it is, not for whoever notices.
- **Sanctuary retirees** (creatures with a disability that doesn't
  have the `| ok` flag in their species' `disabilities.txt`) never
  emigrate. If they're still in a room when they retire, the
  emigration pass moves them into the village (announcing via
  `sanctuary_arrival_one` / `_many`). They stay there permanently —
  the village earns its "sanctuary of the world" framing literally.

Sanctuary moves DO still happen — the pass runs on every turn with the
emigration chance forced to zero, so a disabled retiree still retires to the
village. It is only the leaving-for-the-wild half that is dormant.

Tuning levers (Settings):

- **Turn it off** by setting `wild_emigration_chance` to 0. Nothing
  emigrates, nothing moves to sanctuary, retirees just sit forever.
- **Speed it up** by raising `wild_emigration_chance` (toward 1.0)
  or lowering `wild_emigration_check_seconds` (toward 60).
- **Mute the announcements** by blanking the relevant lines in
  `user_data/text/announcements.txt` (`wild_emigration_one`,
  `wild_emigration_many`, `wild_emigration_offline_one/many`,
  `sanctuary_arrival_one/many`).

## Renaming the village

The Village section is where un-adopted creatures live, where ones
you've sent away from rooms go, and where disabled retirees stay
rather than auto-emigrating to the wild. It's the sanctuary of the
world.

You can rename it:

```
rename the village to the meadow
```

Sanctuary, Home, Refuge, the meadow — whatever fits your park. Everything that
mentions the village uses the new name from then on, and **`village` keeps
working** as a word you can type, so nothing you're used to saying stops
working. The den renames the same way. (In the desktop window it's **Rename
this place…** in the Village section.)

The name is stored in `state.json` as `village_name`. Default is
`"Village"`. The internal dict key for the creatures themselves stays
`village` — that's a code identifier, not user-facing — so renaming
doesn't break any save data.

If you write your own announcement templates (see the next section),
the placeholder `{village_name}` interpolates the player's chosen
name. It's auto-passed to every event, so any template line you add
or rewrite can use it freely.

## Customising the announcement messages

Every line the game says — spoken by NVDA, printed in the console, written to
the activity log — lives in `user_data/text/announcements.txt`. It's written
for you on first launch with all the default messages in it. Edit it freely.

(The factory copy is at `assets/text/announcements.txt`. Edit `user_data/` for
your own park; edit `assets/` only if you're making a new default for
everybody.)

Each entry is `event_id: template`, one per line. Templates use
`{placeholder}` for runtime values like creature names, room names,
counts. The header inside the file lists the available placeholders
for every event in a comment line just above the template, so you
don't have to memorise them.

Examples:

```
welcome_home: Welcome home.
time_paused: Time paused.
pair_formed_one: {cat_a_name} and {cat_b_name} have become a pair in {room_name}.
birth_kept_in_room: Welcomed {names} into {room_name}.
```

A few useful tricks:

- **Re-word freely.** Change *"Welcome home."* to *"Hi! Welcome back."* —
  whatever fits the voice of your mod.
- **Drop placeholders you don't want** — `pair_formed_one: {cat_a_name}
  and {cat_b_name} are a pair now.` works (drops `{room_name}`).
- **Mute an event** by leaving its template blank: `time_paused:` (the
  game just won't announce when time pauses). The status bar still
  updates because that's tied to the announce call, not the message
  text — but NVDA will say nothing for that event.
- **Typos in placeholder names** fall back to the shipped default for
  that event, so you can't crash the game mid-announcement by
  forgetting a brace.

If you delete the file, it'll be regenerated from defaults on the next launch.
If you delete just one entry, that event uses its shipped default; other
entries you customised stay customised.

### One entry, one line

**A message occupies exactly one line of the file.** It's read back with a
per-line loop that needs `key:` at the front, so a real newline in the middle
of a message orphans everything after it — and the orphan is skipped in
silence. If you want a message with a line break in it, write a literal `
`
and the game unfolds it when it reads:

```
some_event: First line.
Second line.
```

### Turning the park's own news up or down

Some lines arrive without you asking: *"Willow and Pip have become a pair in
the parlour"*, *"Some have decided this is home"*, *"Meters getting low"*, the
den's young being ready to be welcomed. They're one-shot — each is said once
and then goes quiet — and they come from ordinary announcement keys, so they
are yours like everything else:

- **reword** any of them (`pair_formed_one`, `pair_formed_many`,
  `friendship_formed_one/_many`, `creature_became_elder_one/_many`,
  `creature_retired_one/_many`, `creature_settled_one/_many`, `meter_low_one`,
  `meter_low_many`, `need_low_one`, `need_low_many`,
  `auto_breed_conceived_one/_many`);
- **silence** one by leaving its template blank — `meter_low_many:` on its own.
  The event still happens; you just won't be told.

> These reach you whether you play alone or on a shared park. Until 2026-08-21
> they only reached a shared one — the code that put them into words lived in
> the server, so a solo park worked all of it out every turn and said nothing.

### When the game changes its own wording

`announcements_baseline.txt` next to it records what the game **last shipped**.
That's what lets a new version improve a message without stepping on yours:

- a line still **exactly** as the game wrote it follows the game and gets the
  new wording;
- a line you changed by so much as a comma is **yours, permanently**, and is
  never touched again;
- with **no** baseline — first run after this arrived, or you deleted it —
  nothing is refreshed at all. Without proof a line is untouched, staying out
  of the way beats being helpful.

A message the game stops having is retired from your file too, on the same
proof: only a line still exactly as shipped is removed. Reworded, it stays,
game or no game.

Save the file and say `reload` to pick up changes.

## Replacing sounds

The sounds in `assets/sounds/` are tone-synthesised .wav files generated the
first time the game starts. To swap one out, put a `.wav` file with the same
filename in there — **a file that already exists is never overwritten**, so
your own recordings are safe. The current sound names are:

- `welcome.wav` — opening chime when the app launches
- `care.wav` — a "ding" when you refill / clean a meter
- `pet.wav` — when you pet (or feed) a creature
- `breed_success.wav` — a litter was born
- `breed_fail.wav` — breed attempt didn't work
- `arrival.wav` — a creature arrived in a room or village
- `expecting_summary.wav` — launched into a game with pairs still expecting
- `pair_formed.wav` — two creatures became a breeding pair
- `meter_low.wav` — a care meter dropped past the warning threshold

Use any short .wav file. They play asynchronously, so longer files won't block
the game; they just keep playing. **Relaunch the console after swapping one** —
sounds are read at startup, and `reload` doesn't cover them.

You can also just turn them off: `mute sounds`, `unmute sounds`. The words for
which things can be hushed are yours, in `park_words/mute_targets.txt`.

## File format gotchas

- **JSON files are strict.** A trailing comma, a missing quote, or a
  curly-quote pasted from a Word doc will make the game silently skip
  the file (or replace it with defaults). If your mod isn't loading,
  try [jsonlint.com](https://jsonlint.com) to check the syntax.
- **Text files are forgiving.** They're just lines of text; you can't
  really break them.
- **Filenames are case-sensitive on some operating systems.** Stick to
  lowercase for safety.
- **Don't put species data in room-type files** (or vice versa). The
  loader inspects the `id` and the filename / folder; mismatched IDs are
  ignored.

## Testing your mod

The fastest way to see if it works:

1. Save your file.
2. Say **`reload`** — it lists every species and room type it found. If yours
   isn't in that list, it didn't load.
3. Say **`species`** and **`rooms`**, and `look <your species>` to see the
   write-up.
4. For a new room type, go out to the park and `build <your room type>` — it
   will tell you what it costs and whether you can afford it.
5. For a new need, `look at <one of them>` — the need should be on their line,
   and the word from `you say:` should work.
6. If something didn't load, check `crash.log` in the project folder for an
   error from the loader. A JSON file with a syntax error is skipped in
   silence, so an animal that simply never appears is nearly always that.

> **If you play on a server, and your change was to the game's Python rather
> than to content**, `reload` will not pick it up — the server is a
> long-running process holding the old code in memory. Stop it and start it
> again. More than one "my fix didn't work" has been a stale server.

## Sharing mods

Zip up your edited files preserving the folder structure, with paths
rooted at `assets/`. When a player unzips into their own `assets/`
folder, the next launch propagates your mod into their `user_data/`.
This way your mod becomes their factory default — they can still edit
on top of it via the in-game tools without losing the unmodified
version. The state file (`state.json`) is per-user and doesn't need
to ship with the mod.

If your mod adds a species, your zip should include:

- `assets/types/species/<your-species>.json`
- `assets/text/species/<your-species>/names_female.txt`
- `assets/text/species/<your-species>/names_male.txt`
- `assets/text/species/<your-species>/descriptions.txt`
- `assets/text/species/<your-species>/pet_responses.txt`
- `assets/text/species/<your-species>/disabilities.txt`
- `assets/text/species/<your-species>/colors.txt`
- `assets/text/species/<your-species>/closeness.txt` *(if you wrote any)*
- `assets/text/species/<your-species>/needs.txt` *(if it needs looking after)*

If it adds a room type, include:

- `assets/types/room_types/<your-room-type>.json`

If it tweaks an existing pool (names, items, descriptions), share just
that file.

### Installing into a park that already exists

**It just arrives.** Drop the species JSON into `assets/types/species/` and its
text folder into `assets/text/species/`, and the next time someone opens their
park it is there — spec, names, descriptions, `needs.txt` and all. Same for a
new room type. You don't have to touch `user_data/` and nor do they.

Two rules it follows, both of which matter:

- **A species you deleted never comes back.** The game keeps a note of every
  one it has handed you (`user_data/_shipped_content.json`). Something in that
  note and missing from your park was deleted on purpose, and it is left
  alone — for good. Only an id the game has never given you counts as new.
- **Nothing you already have is overwritten.** Ever. Your names, your
  wording, your edits are yours.

> **The first time this ran in an existing park it handed over nothing**, and
> that is deliberate rather than a bug. With no note yet, a species you deleted
> and a species you never had look exactly the same, and guessing wrong means
> resurrecting something you got rid of. So the first pass just writes the note
> down. Anything shipped from then on arrives by itself; anything already
> missing at that moment stays missing, and is copied in by hand as before.

> **Please don't tell anyone to delete `user_data/`.** It is the whole of their
> park's words — every name they've written, every message they've reworded,
> every word they've taught the game.

Have fun.
